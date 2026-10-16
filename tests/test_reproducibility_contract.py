from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from hypothesis import given, strategies as st
from pydantic import ValidationError

from app.platform.reproducibility import (
    ArtifactReference,
    DatasetField,
    DatasetManifest,
    DatasetTransformation,
    ScenarioRecord,
    StudyManifest,
    StudyRevisionPointer,
    ValidationEvidenceReference,
    ResultReference,
    build_study_package_index,
    canonical_hash_json,
    capture_engine_snapshot,
    freeze_study_manifest,
    sha256_bytes,
    sha256_dataset,
    sha256_file,
    sha256_structured,
)


HASH_A = "a" * 64
HASH_B = "b" * 64
UTC_NOW = datetime(2026, 10, 5, 8, 0, tzinfo=timezone.utc)


def _artifact(artifact_id="input.load", value=HASH_A, storage_mode="HASH_ONLY", reference=None):
    return ArtifactReference(
        artifact_id=artifact_id,
        storage_mode=storage_mode,
        sha256=value,
        reference=reference,
    )


def _fields():
    return [
        DatasetField(
            name="timestamp",
            data_type="datetime",
            required=True,
            nullable=False,
            semantic_role="TIME",
            timezone="UTC",
        ),
        DatasetField(
            name="load_kw",
            data_type="number",
            unit="kW",
            required=True,
            nullable=False,
            semantic_role="LOAD",
            constraints={"min": 0.0},
        ),
    ]


def _rows():
    return [
        {"timestamp": UTC_NOW, "load_kw": 10.0},
        {"timestamp": UTC_NOW + timedelta(hours=1), "load_kw": 12.5},
    ]


def _dataset(version="2026.10", origin_kind="USER_UPLOADED", dataset_hash=None, **extra):
    digest = dataset_hash or sha256_dataset(_rows(), _fields())
    data = dict(
        dataset_id="load.site.a",
        name="Site A load",
        version=version,
        origin_kind=origin_kind,
        source="user upload fixture",
        provider="test",
        retrieved_at=UTC_NOW,
        effective_start=UTC_NOW,
        effective_end=UTC_NOW + timedelta(hours=2),
        timezone="UTC",
        temporal_resolution="1h",
        units={"load_kw": "kW"},
        fields=_fields(),
        resources=[_artifact("load.csv", digest)],
        dataset_hash=digest,
        row_count=2,
        quality_status="UNVERIFIED",
        provenance_references=["fixture:user-upload"],
    )
    data.update(extra)
    return DatasetManifest(**data)


def _scenario(dataset):
    return ScenarioRecord(
        scenario_id="base",
        name="Base",
        description="Explicit fixture scenario",
        parameter_overrides={"reserve_margin": 0.15},
        datasets=[dataset.reference()],
        probability=1.0,
        seed=42,
    )


def _manifest(dataset, *, revision=1, lifecycle_state="DRAFT", executed_at=None, supersedes=None):
    scenario = _scenario(dataset)
    return StudyManifest(
        study_id="adequacy.study.a",
        project_id="project.a",
        revision=revision,
        supersedes=supersedes,
        lifecycle_state=lifecycle_state,
        study_type="RESOURCE_ADEQUACY",
        study_fidelity="SCREENING",
        created_at=UTC_NOW,
        executed_at=executed_at,
        application_revision="git:fixture",
        engines=[],
        dependencies=[],
        input_references=[_artifact()],
        input_hashes={"request": sha256_structured({"peak_mw": 10.0})},
        datasets=[dataset.reference()],
        assumptions=["Explicit fixture only"],
        scenarios=[scenario],
        random_seeds={"base": 42},
        tolerance_profile={"energy_balance_abs": 1e-9},
        results=[
            ResultReference(
                artifact=_artifact("result.json", HASH_B),
                scenario_id="base",
                result_state="CALCULATED_NOT_VERIFIED",
            )
        ],
        validation_status="CALCULATED_NOT_VERIFIED",
        validation_evidence=[
            ValidationEvidenceReference(
                evidence_id="golden.adequacy.1",
                kind="GOLDEN_TEST",
                reference="tests/test_energy_adequacy.py",
            )
        ],
        maturity_status="IMPLEMENTED",
        source_references=["fixture"],
        report_references=[],
    )


def test_structured_hash_is_order_independent_unicode_preserving_and_value_sensitive():
    left = {"توان": 12.5, "nested": {"b": 2, "a": 1}, "null": None}
    right = {"null": None, "nested": {"a": 1, "b": 2}, "توان": 12.5}
    assert sha256_structured(left) == sha256_structured(right)
    assert sha256_structured(left) != sha256_structured({**left, "توان": 12.5000001})
    assert "توان" in canonical_hash_json(left)


@given(st.floats(allow_nan=False, allow_infinity=False, width=64))
def test_structured_hash_is_deterministic_for_finite_float(value):
    payload = {"engineering_value": value}
    assert sha256_structured(payload) == sha256_structured(payload)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite_structured_hash_values_are_rejected(bad):
    with pytest.raises(ValueError):
        sha256_structured({"value": bad})


def test_timestamp_hash_normalizes_equivalent_instants_to_utc():
    utc = datetime(2026, 10, 5, 8, 30, 0, 123456, tzinfo=timezone.utc)
    plus_four = utc.astimezone(timezone(timedelta(hours=4)))
    assert sha256_structured({"ts": utc}) == sha256_structured({"ts": plus_four})
    with pytest.raises(ValueError, match="Naive datetime"):
        sha256_structured({"ts": datetime(2026, 10, 5, 8, 30)})


def test_file_and_dataset_hash_stability(tmp_path):
    path = tmp_path / "load.csv"
    content = b"timestamp,load_kw\n2026-10-05T08:00:00Z,10\n"
    path.write_bytes(content)
    assert sha256_file(path) == sha256_bytes(content)
    assert sha256_dataset(_rows(), _fields()) == sha256_dataset(_rows(), _fields())
    changed = _rows()
    changed[1] = {**changed[1], "load_kw": 12.6}
    assert sha256_dataset(_rows(), _fields()) != sha256_dataset(changed, _fields())


def test_dataset_version_is_distinct_without_falsifying_data_hash():
    first = _dataset(version="v1")
    second = _dataset(version="v2")
    assert first.dataset_hash == second.dataset_hash
    assert sha256_structured(first) != sha256_structured(second)


def test_derived_dataset_requires_traceable_parent_and_final_output_hash():
    parent = _dataset()
    derived_rows = [{"timestamp": UTC_NOW, "load_kw": 11.0}]
    derived_hash = sha256_dataset(derived_rows, _fields())
    transform = DatasetTransformation(
        operation="hourly_resample",
        version="1",
        timestamp=UTC_NOW,
        parameters={"method": "mean"},
        parent_dataset_ids=[parent.dataset_id],
        input_hashes=[parent.dataset_hash],
        output_hash=derived_hash,
    )
    derived = _dataset(
        version="derived-v1",
        origin_kind="DERIVED",
        dataset_hash=derived_hash,
        parent_dataset_ids=[parent.dataset_id],
        transformation_history=[transform],
        row_count=1,
    )
    assert derived.transformation_history[-1].output_hash == derived.dataset_hash

    with pytest.raises(ValidationError, match="parent IDs"):
        _dataset(origin_kind="DERIVED")


def test_dataset_schema_and_time_validation_fail_closed():
    with pytest.raises(ValidationError):
        DatasetField(name="power", data_type="number", timezone="UTC")
    with pytest.raises(ValidationError, match="Naive datetime"):
        _dataset(retrieved_at=datetime(2026, 10, 5, 8, 0))


def test_scenario_and_result_linkage_is_stable():
    dataset = _dataset()
    manifest = _manifest(dataset)
    assert manifest.scenarios[0].scenario_id == "base"
    assert manifest.results[0].scenario_id == "base"
    broken = manifest.model_dump(mode="python")
    broken["results"][0]["scenario_id"] = "missing"
    with pytest.raises(ValidationError, match="unknown scenario"):
        StudyManifest.model_validate(broken)


def test_engine_version_capture_uses_installed_distribution_version():
    snapshot = capture_engine_snapshot("CoolProp", role="SOLVER", source="runtime")
    assert snapshot.engine_id == "CoolProp"
    assert snapshot.distribution == "CoolProp"
    assert snapshot.version == "8.0.0"
    assert snapshot.role == "SOLVER"


def test_manifest_round_trip_hash_and_revision_snapshot_are_immutable():
    dataset = _dataset()
    issued = _manifest(dataset, lifecycle_state="ISSUED", executed_at=UTC_NOW + timedelta(minutes=1))
    text = issued.to_json()
    restored = StudyManifest.from_json(text)
    assert restored == issued
    assert restored.content_hash() == issued.content_hash()

    snapshot = freeze_study_manifest(issued, snapshot_at=UTC_NOW + timedelta(minutes=2))
    assert snapshot.payload_hash == issued.content_hash()
    with pytest.raises(ValidationError):
        snapshot.payload_hash = HASH_A

    revised = _manifest(
        dataset,
        revision=2,
        lifecycle_state="ISSUED",
        executed_at=UTC_NOW + timedelta(minutes=3),
        supersedes=StudyRevisionPointer(study_id=issued.study_id, revision=1),
    )
    revised_snapshot = freeze_study_manifest(revised, snapshot_at=UTC_NOW + timedelta(minutes=4))
    assert revised_snapshot.supersedes.revision == 1
    assert revised_snapshot.payload_hash != snapshot.payload_hash


def test_draft_cannot_be_frozen_and_issued_requires_execution_time():
    dataset = _dataset()
    with pytest.raises(ValueError, match="Draft"):
        freeze_study_manifest(_manifest(dataset))
    with pytest.raises(ValidationError, match="executed_at"):
        _manifest(dataset, lifecycle_state="ISSUED")


@pytest.mark.parametrize(
    "payload",
    [
        {"client_secret": "never"},
        {"accessToken": "never"},
        {"DATABASE_URL": "postgres://user:password@example/db"},
        {"nested": {"privateKey": "never"}},
    ],
)
def test_secret_like_structured_fields_are_rejected(payload):
    with pytest.raises(ValueError, match="Credential"):
        sha256_structured(payload)


def test_manifest_secret_exclusion_and_missing_required_field_validation():
    dataset = _dataset()
    payload = _manifest(dataset).model_dump(mode="python")
    payload["tolerance_profile"] = {"apiKey": "never"}
    with pytest.raises(ValidationError, match="Credential"):
        StudyManifest.model_validate(payload)

    payload = _manifest(dataset).model_dump(mode="python")
    del payload["study_id"]
    with pytest.raises(ValidationError):
        StudyManifest.model_validate(payload)


def test_portable_package_index_uses_references_without_copying_raw_data():
    dataset = _dataset()
    manifest = _manifest(dataset)
    index = build_study_package_index(manifest, [dataset])
    assert index.manifest_path == "manifest.json"
    assert index.dataset_manifest_paths == {
        dataset.dataset_id: f"datasets/{dataset.dataset_id}.manifest.json"
    }
    assert index.result_artifacts[0].storage_mode == "HASH_ONLY"

    with pytest.raises(ValueError, match="Missing dataset manifest"):
        build_study_package_index(manifest, [])
