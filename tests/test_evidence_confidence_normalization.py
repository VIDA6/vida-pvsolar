from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.platform.compatibility import CompatibilityEvidence
from app.platform.datasheets import DatasheetExtraction, ExtractedParameter
from app.platform.equipment import EquipmentProvenance
from app.platform.evidence import (
    CanonicalEvidence,
    EvidenceBackedValue,
    canonical_from_compatibility_evidence,
    canonical_from_equipment_provenance,
    canonical_from_evidence,
    canonical_from_extracted_parameter,
    canonical_from_geometry_source,
    map_evidence_origin,
)
from app.platform.gis import GeometrySource
from app.platform.models import Evidence
from app.platform.reproducibility import (
    StudyManifest,
    ValidationEvidenceReference,
    canonical_validation_evidence,
    study_manifest_evidence,
)
from app.platform.rooftop import ExplicitRooftopModule, RooftopStudyRequest, RooftopXYZPoint
from app.services.rooftop_intelligence import analyze_rooftop


@pytest.mark.parametrize(
    ("evidence_type", "origin"),
    [
        ("MEASURED_DATA", "MEASURED"),
        ("USER_INPUT", "USER_PROVIDED"),
        ("ASSUMPTION", "ASSUMED"),
        ("DERIVED_VALUE", "DERIVED"),
        ("CALCULATION", "DERIVED"),
        ("EXTERNAL_PROVIDER", "EXTERNAL_SOURCE"),
        ("MANUFACTURER_DATASHEET", "EXTERNAL_SOURCE"),
    ],
)
def test_required_origin_mapping(evidence_type, origin):
    assert map_evidence_origin(evidence_type) == origin


@pytest.mark.parametrize("ambiguous", ["DATABASE", "CATALOG", "ESTIMATED", None, ""])
def test_ambiguous_origin_is_not_checked(ambiguous):
    assert map_evidence_origin(ambiguous) == "NOT_CHECKED"


def test_existing_evidence_is_adapted_without_losing_source_value_or_unit():
    record = Evidence(
        evidence_id="e.1",
        type="MEASURED_DATA",
        source="meter",
        source_reference="meter:abc",
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        value=123.4,
        unit="kWh",
        revision=2,
        quality="MEASURED",
    )
    normalized = canonical_from_evidence(record)
    assert normalized.origin == "MEASURED"
    assert normalized.source_reference == "meter:abc"
    assert normalized.value == pytest.approx(123.4)
    assert normalized.unit == "kWh"
    assert normalized.revision == 2


def test_canonical_evidence_rejects_naive_timestamp_and_bad_numeric_confidence():
    with pytest.raises(ValidationError):
        CanonicalEvidence(
            origin="MEASURED",
            evidence_type="MEASURED_DATA",
            source="meter",
            timestamp=datetime(2026, 1, 1),
        )
    with pytest.raises(ValidationError):
        CanonicalEvidence(
            origin="MEASURED",
            evidence_type="MEASURED_DATA",
            source="meter",
            confidence=1.5,
        )


def test_geometry_source_mapping_is_explicit():
    user = canonical_from_geometry_source(
        GeometrySource(source_type="USER_DRAWN", source="user", confidence=0.8)
    )
    survey = canonical_from_geometry_source(
        GeometrySource(source_type="SURVEY", source="surveyor", confidence=0.95)
    )
    provider = canonical_from_geometry_source(
        GeometrySource(source_type="REMOTE_PROVIDER", source="provider", confidence=0.7)
    )
    unknown = canonical_from_geometry_source(
        GeometrySource(source_type="UNKNOWN", source="unknown", confidence=0.0)
    )
    assert user.origin == "USER_PROVIDED"
    assert survey.origin == "MEASURED"
    assert provider.origin == "EXTERNAL_SOURCE"
    assert unknown.origin == "NOT_CHECKED"


def test_equipment_and_compatibility_provenance_map_without_erasing_quality():
    provenance = EquipmentProvenance(
        source_id="src.1",
        source_type="MANUFACTURER_DATASHEET",
        source_reference="datasheet.pdf",
        verification_status="UNVERIFIED",
        confidence="MEDIUM",
    )
    equipment = canonical_from_equipment_provenance(
        provenance, value=550, unit="W", method="catalog parameter"
    )
    assert equipment.origin == "EXTERNAL_SOURCE"
    assert equipment.quality == "UNVERIFIED"
    assert equipment.confidence == "MEDIUM"
    assert equipment.value == 550

    compatibility = CompatibilityEvidence(
        parameter_name="voc_v",
        source_type="USER_INPUT",
        source_reference="project input",
        verification_status="UNVERIFIED",
        confidence="LOW",
    )
    normalized = canonical_from_compatibility_evidence(
        compatibility, value=50, unit="V", method="compatibility input"
    )
    assert normalized.origin == "USER_PROVIDED"
    assert normalized.confidence == "LOW"


def test_datasheet_parameter_adapter_preserves_page_raw_value_method_and_unit():
    parameter = ExtractedParameter(
        parameter_name="voc_v",
        value=50.2,
        normalized_value="50.2",
        unit="V",
        page=2,
        raw_label="Open Circuit Voltage",
        raw_value="50.2 V",
        extraction_method="NATIVE_TEXT_REGEX_V1",
        verification_status="UNVERIFIED",
        confidence="MEDIUM",
    )
    extraction = DatasheetExtraction(
        document_id="doc.1",
        equipment_type="PV_MODULE",
        manufacturer="Example",
        model="M-550",
        document_type="DATASHEET",
        source_type="MANUFACTURER_DATASHEET",
        source_reference="manufacturer.example/m550.pdf",
        sha256="a" * 64,
        parser_version="1",
        text_content_sha256="b" * 64,
        exact_model_found=True,
        manufacturer_found=True,
        status="EXTRACTED",
        parameters=[parameter],
        source_priority=2,
    )
    normalized = canonical_from_extracted_parameter(extraction, parameter)
    assert normalized.origin == "EXTERNAL_SOURCE"
    assert normalized.value == pytest.approx(50.2)
    assert normalized.unit == "V"
    assert normalized.method == "NATIVE_TEXT_REGEX_V1"
    assert "page=2" in normalized.notes
    assert "50.2 V" in normalized.notes


def test_study_manifest_validation_and_assumptions_get_separate_origins():
    manifest = StudyManifest(
        study_id="study.1",
        revision=1,
        study_type="ROOFTOP",
        study_fidelity="SCREENING",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        assumptions=["No snow load screening requested"],
        validation_status="VALIDATED",
        validation_evidence=[
            ValidationEvidenceReference(
                evidence_id="golden.1",
                kind="GOLDEN_TEST",
                reference="tests/test_rooftop.py",
            ),
            ValidationEvidenceReference(
                evidence_id="review.1",
                kind="ENGINEERING_REVIEW",
                reference="review:42",
            ),
            ValidationEvidenceReference(
                evidence_id="dataset.1",
                kind="REFERENCE_DATASET",
                reference="dataset:v1",
            ),
        ],
    )
    records = study_manifest_evidence(manifest)
    origins = [record.origin for record in records]
    assert origins == ["DERIVED", "NOT_CHECKED", "EXTERNAL_SOURCE", "ASSUMED"]
    assert canonical_validation_evidence(manifest.validation_evidence[1]).origin == "NOT_CHECKED"


def _roof() -> dict:
    return {
        "type": "Polygon",
        "coordinates": [[
            [500000, 3900000],
            [500010, 3900000],
            [500010, 3900010],
            [500000, 3900010],
            [500000, 3900000],
        ]],
    }


def test_rooftop_result_exposes_canonical_evidence_for_inputs_and_derived_outputs():
    source = GeometrySource(
        source_type="USER_DRAWN",
        source="roof-user",
        confidence=0.9,
    )
    plane_source = GeometrySource(
        source_type="SURVEY",
        source="survey",
        confidence=0.95,
    )
    module_source = GeometrySource(
        source_type="USER_DRAWN",
        source="module-user",
        confidence=0.8,
    )
    result = analyze_rooftop(
        RooftopStudyRequest(
            rooftop_study_id="roof.ev.1",
            roof_geometry=_roof(),
            roof_crs="EPSG:32639",
            roof_source=source,
            edge_setback_m=0,
            explicit_module=ExplicitRooftopModule(
                width_m=1,
                height_m=2,
                pmax_w=500,
                source=module_source,
                confidence="MEDIUM",
            ),
            layout_reference_deg=0,
            plane_points=[
                RooftopXYZPoint(x=500000, y=3900000, z=10),
                RooftopXYZPoint(x=500010, y=3900000, z=11),
                RooftopXYZPoint(x=500000, y=3900010, z=10),
            ],
            plane_source=plane_source,
        )
    )
    origins = {record.origin for record in result.canonical_evidence}
    assert {"USER_PROVIDED", "MEASURED", "DERIVED"} <= origins
    dc = [
        record
        for record in result.canonical_evidence
        if record.unit == "kW" and record.evidence_type == "CALCULATION"
    ]
    assert len(dc) == 1
    assert dc[0].value == pytest.approx(result.selected_dc_capacity_kw)
    assert "module_pmax_w" in dc[0].method


def test_evidence_backed_value_requires_method_and_preserves_limitations():
    result = EvidenceBackedValue(
        value=42.0,
        unit="kW",
        origin="DERIVED",
        confidence="MEDIUM",
        evidence_reference="calc:42",
        method="explicit calculation",
        limitations=["screening only"],
    )
    assert result.origin == "DERIVED"
    assert result.limitations == ["screening only"]
