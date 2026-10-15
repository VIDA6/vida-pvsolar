"""Canonical hashing, source conflicts and evidence-aware revision snapshots."""
import hashlib
import json
import math
from datetime import datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from ..services.engineering_common import finite_tree
from .models import Model, Evidence, Identifier

SECRET_KEYS = {'api_key', 'apikey', 'secret', 'password', 'token', 'authorization',
               'private_key', 'credentials', 'client_secret', 'access_token', 'refresh_token',
               'database_url', 'db_password', 'secret_key', 'bearer_token',
               'google_service_account_json', 'google_maps_solar_api_key', 'vida_api_token'}
SECRET_KEY_SUFFIXES = ('apikey', 'password', 'secret', 'token', 'privatekey', 'credentials')


def safe_tree(value: Any, depth: int = 0) -> None:
    if depth > 40: raise ValueError('Package nesting exceeds supported depth')
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('Non-finite package value')
    if isinstance(value, dict):
        for key, item in value.items():
            name = str(key).lower()
            collapsed = ''.join(ch for ch in name if ch.isalnum())
            if (name in SECRET_KEYS or collapsed in {''.join(ch for ch in item if ch.isalnum()) for item in SECRET_KEYS}
                    or collapsed.endswith(SECRET_KEY_SUFFIXES)):
                raise ValueError('Credential fields are forbidden in engineering packages')
            safe_tree(item, depth + 1)
    elif isinstance(value, (list, tuple)):
        for item in value: safe_tree(item, depth + 1)


def canonical_json(value: Any) -> str:
    if isinstance(value, Model): value = value.model_dump(mode='json')
    safe_tree(value)
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


def input_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode('utf-8')).hexdigest()


def evidence_conflicts(records: list[Evidence]) -> list[dict]:
    grouped = {}
    for record in records:
        # A source_reference identifies the same asserted parameter/context.
        if record.source_reference is not None:
            grouped.setdefault(record.source_reference, []).append(record)
    conflicts = []
    for reference, group in grouped.items():
        assertions = {(canonical_json(record.value), record.unit) for record in group}
        if len(assertions) > 1:
            conflicts.append({'source_reference': reference, 'evidence_ids': [r.evidence_id for r in group],
                              'status': 'UNRESOLVED', 'reason': 'Conflicting value or unit; explicit source policy required'})
    return conflicts


class Revision(Model):
    revision_id: Identifier
    revision: int = Field(ge=1, strict=True)
    kind: Literal['DESIGN', 'AS_BUILT']
    frozen: bool
    payload_json: str
    payload_hash: str

    @model_validator(mode='after')
    def verify(self):
        value = json.loads(self.payload_json)
        if input_hash(value) != self.payload_hash: raise ValueError('Revision hash does not match payload')
        return self

    model_config = {'extra': 'forbid', 'allow_inf_nan': False, 'frozen': True}


def freeze_revision(revision_id: str, revision: int, payload: dict, kind: str = 'DESIGN') -> Revision:
    return Revision(revision_id=revision_id, revision=revision, kind=kind, frozen=True,
                    payload_json=canonical_json(payload), payload_hash=input_hash(payload))


def revision_diff(before: Revision, after: Revision) -> list[dict]:
    changes = []
    def walk(a, b, path):
        if isinstance(a, dict) and isinstance(b, dict):
            for key in sorted(set(a) | set(b)):
                if key not in a: changes.append({'path': f'{path}/{key}', 'before': None, 'after': b[key], 'change': 'ADDED'})
                elif key not in b: changes.append({'path': f'{path}/{key}', 'before': a[key], 'after': None, 'change': 'REMOVED'})
                else: walk(a[key], b[key], f'{path}/{key}')
        elif a != b: changes.append({'path': path, 'before': a, 'after': b, 'change': 'CHANGED'})
    walk(json.loads(before.payload_json), json.loads(after.payload_json), '')
    return changes


class Project(Model):
    schema_version: Literal['1.0'] = '1.0'
    project_id: Identifier
    requirements_reference: str
    revisions: list[Revision] = Field(default_factory=list)
    scenario_ids: list[Identifier] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def unique(self):
        if len({r.revision for r in self.revisions}) != len(self.revisions): raise ValueError('Duplicate project revision')
        if len(set(self.scenario_ids)) != len(self.scenario_ids): raise ValueError('Duplicate project scenario')
        return self


EvidenceOrigin = Literal[
    'MEASURED',
    'DERIVED',
    'ASSUMED',
    'USER_PROVIDED',
    'EXTERNAL_SOURCE',
    'NOT_CHECKED',
]


class CanonicalEvidence(Model):
    """High-level evidence interpretation without replacing domain provenance."""

    origin: EvidenceOrigin
    evidence_type: str
    source: str
    source_reference: str | None = None
    quality: str | None = None
    confidence: str | float | None = None
    timestamp: datetime | None = None
    revision: str | int | None = None
    value: Any = None
    unit: str | None = None
    method: str | None = None
    limitations: list[str] = Field(default_factory=list, max_length=100)
    notes: str | None = None

    @model_validator(mode='after')
    def canonical_safety(self):
        from datetime import datetime

        if isinstance(self.timestamp, datetime):
            if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
                raise ValueError('Evidence timestamp must be timezone-aware')
        if isinstance(self.confidence, float):
            if not 0 <= self.confidence <= 1:
                raise ValueError('Numeric confidence must be between 0 and 1')
        safe_tree(self.value)
        return self


# Exact requested mappings plus only unambiguous aliases from existing Vida models.
_ORIGIN_MAP: dict[str, EvidenceOrigin] = {
    'MEASURED_DATA': 'MEASURED',
    'MEASURED': 'MEASURED',
    'USER_INPUT': 'USER_PROVIDED',
    'USER_PROVIDED': 'USER_PROVIDED',
    'USER_SUPPLIED': 'USER_PROVIDED',
    'USER_DRAWN': 'USER_PROVIDED',
    'COORDINATE_LIST': 'USER_PROVIDED',
    'GEOJSON_UPLOAD': 'USER_PROVIDED',
    'ASSUMPTION': 'ASSUMED',
    'ENGINEERING_DEFAULT': 'ASSUMED',
    'DERIVED_VALUE': 'DERIVED',
    'CALCULATION': 'DERIVED',
    'DERIVED': 'DERIVED',
    'SIMULATION': 'DERIVED',
    'EXTERNAL_PROVIDER': 'EXTERNAL_SOURCE',
    'REMOTE_PROVIDER': 'EXTERNAL_SOURCE',
    'MANUFACTURER_DATASHEET': 'EXTERNAL_SOURCE',
    'OFFICIAL_MANUFACTURER': 'EXTERNAL_SOURCE',
    'MANUFACTURER_MANUAL': 'EXTERNAL_SOURCE',
    'CERTIFICATION': 'EXTERNAL_SOURCE',
    'OFFICIAL_DISTRIBUTOR': 'EXTERNAL_SOURCE',
    'THIRD_PARTY': 'EXTERNAL_SOURCE',
    'CEC': 'EXTERNAL_SOURCE',
    'SAM': 'EXTERNAL_SOURCE',
    'PVSYST_PAN': 'EXTERNAL_SOURCE',
    'PVSYST_OND': 'EXTERNAL_SOURCE',
    'REFERENCE_DATASET': 'EXTERNAL_SOURCE',
    'STANDARD': 'EXTERNAL_SOURCE',
    'SURVEY': 'MEASURED',
}


def map_evidence_origin(evidence_type: str | None) -> EvidenceOrigin:
    if evidence_type is None:
        return 'NOT_CHECKED'
    key = str(evidence_type).strip().upper()
    return _ORIGIN_MAP.get(key, 'NOT_CHECKED')


def canonical_from_evidence(record: Evidence) -> CanonicalEvidence:
    return CanonicalEvidence(
        origin=map_evidence_origin(record.type),
        evidence_type=record.type,
        source=record.source,
        source_reference=record.source_reference,
        quality=record.quality,
        timestamp=record.timestamp,
        revision=record.revision,
        value=record.value,
        unit=record.unit,
        notes=record.notes,
    )


def canonical_from_geometry_source(
    source,
    *,
    value: Any = None,
    unit: str | None = None,
    method: str | None = None,
    limitations: list[str] | None = None,
) -> CanonicalEvidence:
    """Adapt app.platform.gis.GeometrySource without changing its domain contract."""
    return CanonicalEvidence(
        origin=map_evidence_origin(getattr(source, 'source_type', None)),
        evidence_type=str(getattr(source, 'source_type', 'UNKNOWN')),
        source=str(getattr(source, 'source', 'unknown')),
        source_reference=getattr(source, 'source_reference', None),
        confidence=getattr(source, 'confidence', None),
        timestamp=getattr(source, 'retrieved_at', None),
        value=value,
        unit=unit,
        method=method,
        limitations=limitations or [],
    )


def canonical_from_equipment_provenance(
    record,
    *,
    value: Any = None,
    unit: str | None = None,
    method: str | None = None,
    limitations: list[str] | None = None,
) -> CanonicalEvidence:
    source_type = str(getattr(record, 'source_type', 'UNKNOWN'))
    return CanonicalEvidence(
        origin=map_evidence_origin(source_type),
        evidence_type=source_type,
        source=source_type,
        source_reference=getattr(record, 'source_reference', None),
        quality=getattr(record, 'verification_status', None),
        confidence=getattr(record, 'confidence', None),
        timestamp=getattr(record, 'last_verified', None),
        revision=getattr(record, 'document_revision', None),
        value=value,
        unit=unit,
        method=method,
        limitations=limitations or [],
        notes=getattr(record, 'notes', None),
    )


def canonical_from_compatibility_evidence(
    record,
    *,
    value: Any = None,
    unit: str | None = None,
    method: str | None = None,
    limitations: list[str] | None = None,
) -> CanonicalEvidence:
    source_type = str(getattr(record, 'source_type', 'UNKNOWN'))
    return CanonicalEvidence(
        origin=map_evidence_origin(source_type),
        evidence_type=source_type,
        source=source_type,
        source_reference=getattr(record, 'source_reference', None),
        quality=getattr(record, 'verification_status', None),
        confidence=getattr(record, 'confidence', None),
        revision=getattr(record, 'revision', None),
        value=value,
        unit=unit,
        method=method,
        limitations=limitations or [],
    )


def canonical_from_extracted_parameter(extraction, parameter) -> CanonicalEvidence:
    source_type = str(getattr(extraction, 'source_type', 'UNKNOWN'))
    return CanonicalEvidence(
        origin=map_evidence_origin(source_type),
        evidence_type=source_type,
        source=f"{getattr(extraction, 'manufacturer', '')} {getattr(extraction, 'model', '')}".strip() or source_type,
        source_reference=getattr(extraction, 'source_reference', None),
        quality=getattr(parameter, 'verification_status', None),
        confidence=getattr(parameter, 'confidence', None),
        revision=getattr(extraction, 'revision', None),
        value=getattr(parameter, 'value', None),
        unit=getattr(parameter, 'unit', None),
        method=getattr(parameter, 'extraction_method', None),
        limitations=[],
        notes=(
            f"page={getattr(parameter, 'page', None)}; "
            f"raw_label={getattr(parameter, 'raw_label', None)}; "
            f"raw_value={getattr(parameter, 'raw_value', None)}"
        ),
    )


class EvidenceBackedValue(Model):
    """Reusable public-result envelope for high-value engineering outputs."""

    value: Any
    unit: str | None = None
    origin: EvidenceOrigin
    confidence: str | float | None = None
    evidence_reference: str | None = None
    method: str
    limitations: list[str] = Field(default_factory=list, max_length=100)

    @model_validator(mode='after')
    def result_safety(self):
        if isinstance(self.confidence, float) and not 0 <= self.confidence <= 1:
            raise ValueError('Numeric confidence must be between 0 and 1')
        safe_tree(self.value)
        return self
