"""Vida-native reproducibility contracts for engineering studies and datasets.

RO-Crate and Frictionless inform the architecture only.  This module deliberately
keeps Vida's canonical schema small, typed, deterministic, and independent of
those runtimes.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, model_validator

from .. import __version__
from .evidence import CanonicalEvidence, safe_tree
from .models import Identifier, Model


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
NonEmpty = Annotated[str, Field(min_length=1, max_length=512)]


def _aware_utc(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Naive datetime cannot be canonically hashed")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _canonicalize(value: Any, depth: int = 0) -> Any:
    if depth > 40:
        raise ValueError("Canonical value nesting exceeds supported depth")
    if isinstance(value, Model):
        value = value.model_dump(mode="python")
    safe_tree(value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Non-finite values cannot be canonically hashed")
        return value
    if isinstance(value, datetime):
        return _aware_utc(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        normalized: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError("Canonical structured objects require string dictionary keys")
            normalized[key] = _canonicalize(item, depth + 1)
        return normalized
    if isinstance(value, (list, tuple)):
        return [_canonicalize(item, depth + 1) for item in value]
    raise TypeError(f"Unsupported canonical hash type: {type(value).__name__}")


def canonical_hash_json(value: Any) -> str:
    """Serialize a structured value deterministically without engineering rounding."""
    normalized = _canonicalize(value)
    return json.dumps(
        normalized,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def sha256_structured(value: Any) -> str:
    return hashlib.sha256(canonical_hash_json(value).encode("utf-8")).hexdigest()


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class ArtifactReference(Model):
    artifact_id: Identifier
    storage_mode: Literal["EMBEDDED", "EXTERNAL_REFERENCE", "HASH_ONLY"]
    sha256: Sha256
    reference: str | None = Field(default=None, max_length=2048)
    media_type: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def reference_boundary(self):
        if self.storage_mode != "HASH_ONLY" and not self.reference:
            raise ValueError("Embedded/external artifacts require a reference")
        return self


class DatasetField(Model):
    name: Annotated[str, Field(min_length=1, max_length=128)]
    data_type: Literal["string", "integer", "number", "boolean", "datetime", "date"]
    unit: str | None = Field(default=None, max_length=64)
    required: bool = True
    nullable: bool = False
    semantic_role: str | None = Field(default=None, max_length=128)
    timezone: str | None = Field(default=None, max_length=128)
    constraints: dict[str, Any] = Field(default_factory=dict)
    description: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def schema_safety(self):
        safe_tree(self.constraints)
        if self.timezone is not None and self.data_type != "datetime":
            raise ValueError("Timezone expectation is only valid for datetime fields")
        if self.required and self.nullable:
            # Required means the field must exist; nullable may still be intentional.
            return self
        return self


class DatasetTransformation(Model):
    operation: NonEmpty
    version: NonEmpty
    timestamp: datetime
    parameters: dict[str, Any] = Field(default_factory=dict)
    parent_dataset_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    input_hashes: list[Sha256] = Field(default_factory=list, max_length=100)
    output_hash: Sha256

    @model_validator(mode="after")
    def transformation_safety(self):
        _aware_utc(self.timestamp)
        safe_tree(self.parameters)
        if len(set(self.parent_dataset_ids)) != len(self.parent_dataset_ids):
            raise ValueError("Duplicate parent dataset ID in transformation")
        return self


class DatasetReference(Model):
    dataset_id: Identifier
    version: NonEmpty
    dataset_hash: Sha256


class DatasetManifest(Model):
    contract_version: Literal["1.0"] = "1.0"
    dataset_id: Identifier
    name: Annotated[str, Field(min_length=1, max_length=256)]
    version: NonEmpty
    origin_kind: Literal[
        "SINGLE_FILE",
        "MULTI_FILE",
        "GENERATED",
        "API_DERIVED",
        "USER_UPLOADED",
        "DERIVED",
    ]
    source: NonEmpty
    provider: str | None = Field(default=None, max_length=256)
    license: str | None = Field(default=None, max_length=256)
    retrieved_at: datetime | None = None
    effective_start: datetime | None = None
    effective_end: datetime | None = None
    geography: str | None = Field(default=None, max_length=512)
    timezone: str | None = Field(default=None, max_length=128)
    temporal_resolution: str | None = Field(default=None, max_length=128)
    units: dict[str, str] = Field(default_factory=dict)
    data_schema_version: NonEmpty = "1.0"
    fields: list[DatasetField] = Field(default_factory=list, max_length=1000)
    resources: list[ArtifactReference] = Field(default_factory=list, max_length=1000)
    dataset_hash: Sha256
    row_count: int | None = Field(default=None, ge=0, strict=True)
    sample_count: int | None = Field(default=None, ge=0, strict=True)
    quality_status: Literal["MEASURED", "VERIFIED", "DERIVED", "UNVERIFIED", "UNKNOWN"] = "UNKNOWN"
    provenance_references: list[str] = Field(default_factory=list, max_length=500)
    parent_dataset_ids: list[Identifier] = Field(default_factory=list, max_length=100)
    transformation_history: list[DatasetTransformation] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def lineage_and_time(self):
        for value in (self.retrieved_at, self.effective_start, self.effective_end):
            if value is not None:
                _aware_utc(value)
        if (self.effective_start is None) != (self.effective_end is None):
            raise ValueError("Effective period requires both start and end")
        if self.effective_start is not None and self.effective_start >= self.effective_end:
            raise ValueError("Dataset effective period must increase")
        field_names = [field.name for field in self.fields]
        if len(field_names) != len(set(field_names)):
            raise ValueError("Duplicate dataset field name")
        resource_ids = [resource.artifact_id for resource in self.resources]
        if len(resource_ids) != len(set(resource_ids)):
            raise ValueError("Duplicate dataset artifact ID")
        if len(set(self.parent_dataset_ids)) != len(self.parent_dataset_ids):
            raise ValueError("Duplicate parent dataset ID")
        if self.origin_kind == "DERIVED":
            if not self.parent_dataset_ids or not self.transformation_history:
                raise ValueError("Derived datasets require parent IDs and transformation history")
            if self.transformation_history[-1].output_hash != self.dataset_hash:
                raise ValueError("Final transformation output hash must match dataset_hash")
        return self

    def reference(self) -> DatasetReference:
        return DatasetReference(
            dataset_id=self.dataset_id,
            version=self.version,
            dataset_hash=self.dataset_hash,
        )


def sha256_dataset(rows: list[dict[str, Any]], fields: list[DatasetField] | None = None) -> str:
    """Hash ordered normalized rows plus an optional explicit schema."""
    payload: dict[str, Any] = {"rows": rows}
    if fields is not None:
        payload["fields"] = [field.model_dump(mode="python") for field in fields]
    return sha256_structured(payload)


class ScenarioRecord(Model):
    scenario_id: Identifier
    name: Annotated[str, Field(min_length=1, max_length=256)]
    description: str | None = Field(default=None, max_length=2000)
    parameter_overrides: dict[str, Any] = Field(default_factory=dict)
    datasets: list[DatasetReference] = Field(default_factory=list, max_length=100)
    probability: float | None = Field(default=None, ge=0, le=1)
    parent_scenario_id: Identifier | None = None
    seed: int | None = None

    @model_validator(mode="after")
    def scenario_safety(self):
        safe_tree(self.parameter_overrides)
        if self.parent_scenario_id == self.scenario_id:
            raise ValueError("Scenario cannot be its own parent")
        ids = [dataset.dataset_id for dataset in self.datasets]
        if len(ids) != len(set(ids)):
            raise ValueError("Duplicate dataset reference in scenario")
        return self


class EngineSnapshot(Model):
    engine_id: Identifier
    distribution: NonEmpty
    version: NonEmpty
    role: Literal["SOLVER", "DEPENDENCY", "TEST_TOOL"]
    source: str | None = Field(default=None, max_length=512)


def capture_engine_snapshot(
    engine_id: str,
    *,
    distribution: str | None = None,
    role: Literal["SOLVER", "DEPENDENCY", "TEST_TOOL"] = "SOLVER",
    source: str | None = None,
) -> EngineSnapshot:
    package = distribution or engine_id
    version = importlib.metadata.version(package)
    return EngineSnapshot(
        engine_id=engine_id,
        distribution=package,
        version=version,
        role=role,
        source=source,
    )


class ValidationEvidenceReference(Model):
    evidence_id: Identifier
    kind: Literal["GOLDEN_TEST", "ANALYTICAL_BENCHMARK", "CROSS_SOLVER", "REFERENCE_DATASET", "ENGINEERING_REVIEW", "INDEPENDENT_VERIFICATION"]
    reference: NonEmpty


class ResultReference(Model):
    artifact: ArtifactReference
    scenario_id: Identifier | None = None
    result_state: str | None = Field(default=None, max_length=128)


class StudyRevisionPointer(Model):
    study_id: Identifier
    revision: int = Field(ge=1, strict=True)


class StudyManifest(Model):
    schema_version: Literal["1.0"] = "1.0"
    study_id: Identifier
    project_id: Identifier | None = None
    revision: int = Field(ge=1, strict=True)
    supersedes: StudyRevisionPointer | None = None
    lifecycle_state: Literal["DRAFT", "ISSUED", "APPROVED"] = "DRAFT"
    study_type: NonEmpty
    study_fidelity: NonEmpty
    created_at: datetime
    executed_at: datetime | None = None
    vida_version: NonEmpty = __version__
    application_revision: str | None = Field(default=None, max_length=128)
    engines: list[EngineSnapshot] = Field(default_factory=list, max_length=100)
    dependencies: list[EngineSnapshot] = Field(default_factory=list, max_length=100)
    input_references: list[ArtifactReference] = Field(default_factory=list, max_length=1000)
    input_hashes: dict[str, Sha256] = Field(default_factory=dict)
    datasets: list[DatasetReference] = Field(default_factory=list, max_length=500)
    assumptions: list[str] = Field(default_factory=list, max_length=1000)
    scenarios: list[ScenarioRecord] = Field(default_factory=list, max_length=1000)
    random_seeds: dict[Identifier, int] = Field(default_factory=dict)
    tolerance_profile: dict[str, Any] | None = None
    results: list[ResultReference] = Field(default_factory=list, max_length=1000)
    validation_status: str = Field(min_length=1, max_length=128)
    validation_evidence: list[ValidationEvidenceReference] = Field(default_factory=list, max_length=500)
    maturity_status: str | None = Field(default=None, max_length=128)
    source_references: list[str] = Field(default_factory=list, max_length=1000)
    report_references: list[ArtifactReference] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def traceability(self):
        _aware_utc(self.created_at)
        if self.executed_at is not None:
            _aware_utc(self.executed_at)
        if self.lifecycle_state in {"ISSUED", "APPROVED"} and self.executed_at is None:
            raise ValueError("Issued/approved manifests require executed_at")
        if self.supersedes is not None:
            if self.supersedes.study_id != self.study_id:
                raise ValueError("A study revision can supersede only the same study_id")
            if self.supersedes.revision >= self.revision:
                raise ValueError("Superseded revision must precede current revision")
        scenario_ids = [scenario.scenario_id for scenario in self.scenarios]
        if len(scenario_ids) != len(set(scenario_ids)):
            raise ValueError("Duplicate scenario ID")
        known_scenarios = set(scenario_ids)
        for result in self.results:
            if result.scenario_id is not None and result.scenario_id not in known_scenarios:
                raise ValueError("Result references an unknown scenario_id")
        dataset_keys = [(dataset.dataset_id, dataset.version) for dataset in self.datasets]
        if len(dataset_keys) != len(set(dataset_keys)):
            raise ValueError("Duplicate study dataset reference")
        engine_keys = [(engine.engine_id, engine.role) for engine in self.engines + self.dependencies]
        if len(engine_keys) != len(set(engine_keys)):
            raise ValueError("Duplicate engine/dependency snapshot")
        safe_tree(self.tolerance_profile)
        safe_tree(self.input_hashes)
        return self

    def to_json(self) -> str:
        return canonical_hash_json(self)

    @classmethod
    def from_json(cls, text: str) -> "StudyManifest":
        if len(text.encode("utf-8")) > 16 * 1024 * 1024:
            raise ValueError("Study manifest exceeds 16 MiB")

        def no_duplicates(pairs):
            output = {}
            for key, value in pairs:
                if key in output:
                    raise ValueError("Duplicate JSON field")
                output[key] = value
            return output

        value = json.loads(text, object_pairs_hook=no_duplicates)
        return cls.model_validate(value)

    def content_hash(self) -> str:
        return sha256_structured(self)


class StudyManifestSnapshot(Model):
    schema_version: Literal["1.0"] = "1.0"
    study_id: Identifier
    revision: int = Field(ge=1, strict=True)
    supersedes: StudyRevisionPointer | None = None
    frozen: Literal[True] = True
    payload_json: str
    payload_hash: Sha256
    snapshot_at: datetime

    @model_validator(mode="after")
    def verify_snapshot(self):
        _aware_utc(self.snapshot_at)
        manifest = StudyManifest.from_json(self.payload_json)
        if manifest.study_id != self.study_id or manifest.revision != self.revision:
            raise ValueError("Snapshot identity does not match manifest")
        if manifest.lifecycle_state not in {"ISSUED", "APPROVED"}:
            raise ValueError("Only issued/approved manifests can be frozen")
        if sha256_structured(manifest) != self.payload_hash:
            raise ValueError("Study manifest snapshot hash mismatch")
        return self

    model_config = {"extra": "forbid", "allow_inf_nan": False, "frozen": True}


def freeze_study_manifest(manifest: StudyManifest, *, snapshot_at: datetime | None = None) -> StudyManifestSnapshot:
    if manifest.lifecycle_state not in {"ISSUED", "APPROVED"}:
        raise ValueError("Draft study manifests remain editable and cannot be issued snapshots")
    timestamp = snapshot_at or datetime.now(timezone.utc)
    return StudyManifestSnapshot(
        study_id=manifest.study_id,
        revision=manifest.revision,
        supersedes=manifest.supersedes,
        payload_json=manifest.to_json(),
        payload_hash=manifest.content_hash(),
        snapshot_at=timestamp,
    )


class StudyPackageIndex(Model):
    package_version: Literal["1.0"] = "1.0"
    manifest_path: Literal["manifest.json"] = "manifest.json"
    manifest_hash: Sha256
    dataset_manifest_paths: dict[Identifier, str] = Field(default_factory=dict)
    result_artifacts: list[ArtifactReference] = Field(default_factory=list)
    evidence_artifacts: list[ArtifactReference] = Field(default_factory=list)
    report_artifacts: list[ArtifactReference] = Field(default_factory=list)


def build_study_package_index(
    manifest: StudyManifest,
    datasets: list[DatasetManifest],
    *,
    evidence_artifacts: list[ArtifactReference] | None = None,
) -> StudyPackageIndex:
    referenced = {item.dataset_id for item in manifest.datasets}
    supplied = {item.dataset_id for item in datasets}
    missing = referenced - supplied
    if missing:
        raise ValueError(f"Missing dataset manifest for {sorted(missing)[0]}")
    return StudyPackageIndex(
        manifest_hash=manifest.content_hash(),
        dataset_manifest_paths={
            dataset.dataset_id: f"datasets/{dataset.dataset_id}.manifest.json"
            for dataset in sorted(datasets, key=lambda item: item.dataset_id)
            if dataset.dataset_id in referenced
        },
        result_artifacts=[result.artifact for result in manifest.results],
        evidence_artifacts=evidence_artifacts or [],
        report_artifacts=manifest.report_references,
    )


def canonical_validation_evidence(
    reference: ValidationEvidenceReference,
) -> CanonicalEvidence:
    origin = (
        "DERIVED"
        if reference.kind in {"GOLDEN_TEST", "ANALYTICAL_BENCHMARK", "CROSS_SOLVER", "INDEPENDENT_VERIFICATION"}
        else "EXTERNAL_SOURCE"
        if reference.kind == "REFERENCE_DATASET"
        else "NOT_CHECKED"
    )
    return CanonicalEvidence(
        origin=origin,
        evidence_type=reference.kind,
        source=reference.kind,
        source_reference=reference.reference,
        quality="VALIDATION_EVIDENCE",
        method="study_manifest_validation_reference_v1",
        limitations=(
            ["Engineering review origin is ambiguous without a more specific source record."]
            if reference.kind == "ENGINEERING_REVIEW"
            else []
        ),
    )


def study_manifest_evidence(manifest: "StudyManifest") -> list[CanonicalEvidence]:
    records = [
        canonical_validation_evidence(reference)
        for reference in manifest.validation_evidence
    ]
    records.extend(
        CanonicalEvidence(
            origin="ASSUMED",
            evidence_type="ASSUMPTION",
            source=f"StudyManifest:{manifest.study_id}",
            source_reference=f"revision:{manifest.revision}",
            value=assumption,
            method="declared_study_assumption_v1",
            limitations=["Declared assumption; not promoted to measured or verified evidence."],
        )
        for assumption in manifest.assumptions
    )
    return records
