from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.datasheets import (
    DatasetSource, DatasheetDocument, DatasheetExtraction,
    ExtractedParameter, ImportBatchSpec, source_priority,
)
from app.services.equipment_catalog import catalog_status, get_equipment
from app.services.equipment_ingestion import (
    add_manufacturer_alias, add_model_alias, finalize_import_batch,
    ingest_record, list_open_conflicts, register_dataset_source,
    resolve_spec_conflict, start_import_batch,
)
from test_equipment_catalog import module_record


def test_datasheet_contract_tracks_document_revision_and_source_priority():
    document = DatasheetDocument(
        document_id='doc.module.demo', equipment_type='PV_MODULE',
        manufacturer='Demo Solar', model='D-620', document_type='DATASHEET',
        source_type='MANUFACTURER_DATASHEET',
        source_reference='https://manufacturer.example/D-620.pdf',
        source_url='https://manufacturer.example/D-620.pdf',
        revision='R2', sha256='a' * 64,
        downloaded_at=datetime(2026, 10, 2, tzinfo=timezone.utc),
        page_count=2, pages=['page one', 'page two'],
    )
    assert document.page_count == 2
    assert source_priority(document.source_type) == 2
    extraction = DatasheetExtraction(
        document_id='doc.thirdparty.demo', equipment_type='PV_MODULE',
        manufacturer='Demo Solar', model='D-620', document_type='DATASHEET',
        source_type='THIRD_PARTY', source_reference='https://example.invalid/spec',
        sha256='b' * 64, parser_version='native-text-v1',
        text_content_sha256='c' * 64, exact_model_found=True,
        manufacturer_found=True, status='EXTRACTED',
        parameters=[ExtractedParameter(
            parameter_name='pmax_w', value=620, normalized_value='620',
            unit='W', page=1, raw_label='Maximum Power',
            raw_value='620 W', extraction_method='NATIVE_TEXT_REGEX_V1',
        )],
        source_priority=6,
    )
    assert extraction.warnings
    assert 'Third-party source' in extraction.warnings[0]

    with pytest.raises(ValidationError, match='page_count'):
        DatasheetDocument(
            document_id='doc.bad', equipment_type='PV_MODULE',
            manufacturer='Demo', model='X', source_type='USER_SUPPLIED',
            source_reference='fixture', sha256='d' * 64,
            downloaded_at=datetime.now(timezone.utc),
            page_count=2, pages=['only one page'],
        )


def test_controlled_ingestion_records_conflicts_and_batch_metrics(tmp_path):
    db = tmp_path / 'equipment.sqlite3'
    source = DatasetSource(
        dataset_source_id='cec.legacy.2025', source_type='CEC',
        source_name='CEC module snapshot', source_version='2025.1',
        source_reference='local verified snapshot',
        freshness_status='LEGACY_VERIFIED_SOURCE',
    )
    register_dataset_source(db, source)
    start_import_batch(
        db, ImportBatchSpec(
            import_batch_id='batch.cec.001',
            dataset_source_id=source.dataset_source_id,
        ),
    )
    first = ingest_record(
        db, import_batch_id='batch.cec.001',
        record=module_record(revision=1, pmax=620),
        source_item_reference='row:1',
    )
    assert first['conflicts'] == 0
    assert first['record']['ingestion_timestamp'] is not None

    second = ingest_record(
        db, import_batch_id='batch.cec.001',
        record=module_record(revision=2, pmax=625),
        source_item_reference='row:2',
    )
    assert second['conflicts'] == 1

    latest = get_equipment(db, 'module.acme.x620')
    assert latest['revision'] == 2
    assert latest['superseded_revision'] == 1
    assert latest['conflict_status'] == 'OPEN'
    assert latest['verification_status'] == 'CONFLICTING'

    conflicts = list_open_conflicts(db, 'module.acme.x620')
    assert len(conflicts) == 1
    assert conflicts[0]['parameter_name'] == 'pmax_w'
    assert float(conflicts[0]['value_a']) == 620
    assert float(conflicts[0]['value_b']) == 625

    resolved = resolve_spec_conflict(
        db, conflict_id=conflicts[0]['conflict_id'], selected_value='625',
        selection_reason='Newer verified revision selected', confidence='HIGH',
    )
    assert resolved['status'] == 'RESOLVED'
    latest = get_equipment(db, 'module.acme.x620')
    assert latest['conflict_status'] == 'RESOLVED'
    assert latest['verification_status'] == 'UNVERIFIED'

    batch = finalize_import_batch(db, 'batch.cec.001')
    assert batch['status'] == 'SUCCEEDED'
    assert batch['record_count'] == 2
    assert batch['conflict_count'] == 1
    assert catalog_status(db)['open_conflict_count'] == 0
def test_alias_registry_and_schema_version_are_local_catalog_features(tmp_path):
    db = tmp_path / 'equipment.sqlite3'
    status = catalog_status(db)
    assert status['schema_version'] == '2.2'
    assert status['migration_version'] == 6

    register_dataset_source(db, DatasetSource(
        dataset_source_id='manual.fixture', source_type='USER_SUPPLIED',
        source_name='Fixture', source_reference='unit test',
    ))
    add_manufacturer_alias(
        db, 'ACME Solar Co.', 'ACME Solar', source_reference='curated alias'
    )
    add_model_alias(
        db, equipment_type='PV_MODULE', manufacturer='ACME Solar',
        alias='X620', canonical_model='X-620', source_reference='curated alias',
    )

    import sqlite3
    con = sqlite3.connect(db)
    try:
        manufacturer = con.execute(
            'SELECT canonical_manufacturer FROM manufacturer_alias'
        ).fetchone()[0]
        model = con.execute(
            'SELECT canonical_model FROM model_alias'
        ).fetchone()[0]
    finally:
        con.close()
    assert manufacturer == 'ACME Solar'
    assert model == 'X-620'
