"""Provider-neutral CAD presentation/export contracts for Vida.

Engineering truth remains upstream in canonical Vida records.
ControlledDocument remains the canonical drawing/document lifecycle record.
CAD may render canonical engineering references but must not invent engineering truth.
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from typing import Literal, Union

from pydantic import Field, model_validator

from .models import Identifier, Model


CADUnit = Literal["MM", "CM", "M", "IN", "FT"]
CADCoordinateKind = Literal[
    "LOCAL_METRIC",
    "PROJECT_COORDINATE",
    "EPSG",
    "UTM",
    "GEOGRAPHIC_SOURCE",
]
EntityKind = Literal[
    "LINE",
    "POLYLINE",
    "POLYGON",
    "CIRCLE",
    "TEXT",
    "BLOCK_REFERENCE",
]
EngineeringRole = Literal[
    "GENERIC",
    "SITE_BOUNDARY",
    "ROOF_BOUNDARY",
    "PV_MODULE",
    "PV_STRING",
    "DC_CABLE",
    "AC_CABLE",
    "INVERTER",
    "TRANSFORMER",
    "PANEL",
    "PROTECTION",
    "EARTHING",
    "STRUCTURAL_MEMBER",
    "FOUNDATION",
    "CIVIL_ROAD",
    "CIVIL_DRAINAGE",
    "CONTOUR",
    "ANNOTATION",
    "DIMENSION",
    "TITLEBLOCK",
]
CADReferenceKind = Literal[
    "PROJECT",
    "SITE",
    "STUDY",
    "ASSET",
    "DOCUMENT",
    "DRAWING",
    "REPORT",
    "CALCULATION",
    "RESULT",
    "REQUIREMENT",
    "TEST",
    "EVIDENCE",
    "TOPOLOGY",
]


def _finite(value: float) -> float:
    if not math.isfinite(value):
        raise ValueError("NON_FINITE_COORDINATE")
    if abs(value) > 1e9:
        raise ValueError("EXTREME_COORDINATE")
    return float(value)


class CanonicalCADReference(Model):
    reference_id: Identifier
    kind: CADReferenceKind
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    study_id: Identifier | None = None
    revision: int | None = Field(default=None, ge=1, strict=True)
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class CanonicalCADReferenceIndex(Model):
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    study_id: Identifier | None = None
    references: list[CanonicalCADReference] = Field(default_factory=list, max_length=100000)

    @model_validator(mode="after")
    def consistent(self):
        ids = [item.reference_id for item in self.references]
        if len(ids) != len(set(ids)):
            raise ValueError("DUPLICATE_CANONICAL_CAD_REFERENCE")
        for item in self.references:
            if item.tenant_id != self.tenant_id:
                raise ValueError("CAD_REFERENCE_TENANT_CONTEXT_MISMATCH")
            if item.project_id != self.project_id:
                raise ValueError("CAD_REFERENCE_PROJECT_CONTEXT_MISMATCH")
            if item.site_id != self.site_id:
                raise ValueError("CAD_REFERENCE_SITE_CONTEXT_MISMATCH")
            if (
                self.study_id is not None
                and item.study_id is not None
                and item.study_id != self.study_id
            ):
                raise ValueError("CAD_REFERENCE_STUDY_CONTEXT_MISMATCH")
        return self

    def by_id(self) -> dict[str, CanonicalCADReference]:
        return {item.reference_id: item for item in self.references}

    def require(
        self,
        reference_id: str,
        *,
        kind: str | None = None,
    ) -> CanonicalCADReference:
        item = self.by_id().get(reference_id)
        if item is None:
            raise ValueError("UNKNOWN_CANONICAL_CAD_REFERENCE")
        if kind is not None and item.kind != kind:
            raise ValueError("CANONICAL_CAD_REFERENCE_KIND_MISMATCH")
        return item


class CADPoint(Model):
    x: float
    y: float
    z: float = 0.0

    @model_validator(mode="after")
    def valid_point(self):
        _finite(self.x)
        _finite(self.y)
        _finite(self.z)
        return self


class CADCoordinateSystem(Model):
    kind: CADCoordinateKind
    drawing_unit: CADUnit
    epsg: int | None = Field(default=None, ge=1000, le=999999)
    utm_zone: int | None = Field(default=None, ge=1, le=60)
    hemisphere: Literal["N", "S"] | None = None
    source_reference_id: Identifier | None = None

    @model_validator(mode="after")
    def consistent(self):
        if self.kind == "EPSG" and self.epsg is None:
            raise ValueError("EPSG_COORDINATE_SYSTEM_REQUIRES_EPSG")
        if self.kind == "UTM" and (
            self.utm_zone is None or self.hemisphere is None
        ):
            raise ValueError("UTM_COORDINATE_SYSTEM_REQUIRES_ZONE_AND_HEMISPHERE")
        return self


class CADLayer(Model):
    name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_.-]+$",
    )
    role: EngineeringRole
    visible: bool = True
    printable: bool = True
    lineweight_mm: float | None = Field(default=None, ge=0, le=5)


class CADEntityBase(Model):
    entity_id: Identifier
    kind: EntityKind
    layer: str = Field(min_length=1, max_length=128)
    engineering_role: EngineeringRole = "GENERIC"
    engineering_reference_id: Identifier | None = None

    @model_validator(mode="after")
    def semantic_identity(self):
        presentation_only = {
            "GENERIC",
            "ANNOTATION",
            "TITLEBLOCK",
        }
        if (
            self.engineering_role not in presentation_only
            and self.engineering_reference_id is None
        ):
            raise ValueError("ENGINEERING_CAD_ENTITY_REQUIRES_REFERENCE")
        return self


class CADLine(CADEntityBase):
    kind: Literal["LINE"] = "LINE"
    start: CADPoint
    end: CADPoint

    @model_validator(mode="after")
    def nonzero(self):
        if self.start == self.end:
            raise ValueError("ZERO_LENGTH_LINE")
        return self


class CADPolyline(CADEntityBase):
    kind: Literal["POLYLINE"] = "POLYLINE"
    points: list[CADPoint] = Field(min_length=2, max_length=200000)
    closed: bool = False


class CADPolygon(CADEntityBase):
    kind: Literal["POLYGON"] = "POLYGON"
    points: list[CADPoint] = Field(min_length=3, max_length=200000)


class CADCircle(CADEntityBase):
    kind: Literal["CIRCLE"] = "CIRCLE"
    center: CADPoint
    radius: float = Field(gt=0, le=1e9)


class CADText(CADEntityBase):
    kind: Literal["TEXT"] = "TEXT"
    insert: CADPoint
    text: str = Field(min_length=1, max_length=4000)
    height: float = Field(gt=0, le=1e6)
    rotation_deg: float = Field(default=0.0, ge=-3600, le=3600)


class CADBlockReference(CADEntityBase):
    kind: Literal["BLOCK_REFERENCE"] = "BLOCK_REFERENCE"
    block_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_.-]+$",
    )
    insert: CADPoint
    rotation_deg: float = Field(default=0.0, ge=-3600, le=3600)
    scale_x: float = Field(default=1.0, gt=0, le=1e6)
    scale_y: float = Field(default=1.0, gt=0, le=1e6)
    attributes: dict[str, str] = Field(default_factory=dict, max_length=100)


CADEntity = Union[
    CADLine,
    CADPolyline,
    CADPolygon,
    CADCircle,
    CADText,
    CADBlockReference,
]


class CADBlock(Model):
    block_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9_.-]+$",
    )
    base_point: CADPoint = Field(
        default_factory=lambda: CADPoint(x=0, y=0, z=0)
    )
    entities: list[CADEntity] = Field(default_factory=list, max_length=10000)


class CADTitleBlock(Model):
    drawing_number: str = Field(min_length=1, max_length=256)
    drawing_title: str = Field(min_length=1, max_length=512)
    scale: str | None = Field(default=None, max_length=64)
    units: CADUnit


class CADDocument(Model):
    cad_document_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    site_id: Identifier
    study_id: Identifier | None = None
    controlled_document_id: Identifier
    controlled_document_revision: str = Field(min_length=1, max_length=128)
    revision: int = Field(ge=1, strict=True)
    supersedes_revision: int | None = Field(default=None, ge=1, strict=True)
    coordinate_system: CADCoordinateSystem
    layers: list[CADLayer] = Field(min_length=1, max_length=1000)
    entities: list[CADEntity] = Field(default_factory=list, max_length=500000)
    blocks: list[CADBlock] = Field(default_factory=list, max_length=10000)
    title_block: CADTitleBlock | None = None
    source_reference_ids: list[Identifier] = Field(min_length=1, max_length=10000)
    metadata: dict[str, str] = Field(default_factory=dict, max_length=1000)
    created_at: datetime
    updated_at: datetime

    @model_validator(mode="after")
    def integrity(self):
        for value in (self.created_at, self.updated_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("CAD_TIMESTAMPS_MUST_BE_TIMEZONE_AWARE")
        if self.updated_at < self.created_at:
            raise ValueError("CAD_UPDATED_AT_PRECEDES_CREATED_AT")
        if self.revision == 1 and self.supersedes_revision is not None:
            raise ValueError("FIRST_CAD_REVISION_CANNOT_SUPERSEDE")
        if (
            self.revision > 1
            and self.supersedes_revision != self.revision - 1
        ):
            raise ValueError("CAD_MUST_SUPERSEDE_IMMEDIATE_PREDECESSOR")

        layer_names = [item.name for item in self.layers]
        if len(layer_names) != len(set(layer_names)):
            raise ValueError("DUPLICATE_CAD_LAYER")

        entity_ids = [item.entity_id for item in self.entities]
        if len(entity_ids) != len(set(entity_ids)):
            raise ValueError("DUPLICATE_CAD_ENTITY_ID")

        known_layers = set(layer_names)
        if any(item.layer not in known_layers for item in self.entities):
            raise ValueError("CAD_ENTITY_REFERENCES_UNKNOWN_LAYER")

        block_names = [item.block_name for item in self.blocks]
        if len(block_names) != len(set(block_names)):
            raise ValueError("DUPLICATE_CAD_BLOCK")
        known_blocks = set(block_names)
        if any(
            isinstance(item, CADBlockReference)
            and item.block_name not in known_blocks
            for item in self.entities
        ):
            raise ValueError("UNKNOWN_CAD_BLOCK_REFERENCE")

        for block in self.blocks:
            if any(item.layer not in known_layers for item in block.entities):
                raise ValueError("CAD_BLOCK_ENTITY_REFERENCES_UNKNOWN_LAYER")

        if (
            self.title_block is not None
            and self.title_block.units != self.coordinate_system.drawing_unit
        ):
            raise ValueError("CAD_TITLEBLOCK_UNIT_MISMATCH")

        if len(self.source_reference_ids) != len(set(self.source_reference_ids)):
            raise ValueError("DUPLICATE_CAD_SOURCE_REFERENCE")
        return self

    def geometry_payload(self) -> dict:
        return {
            "coordinate_system": self.coordinate_system.model_dump(mode="json"),
            "layers": [
                item.model_dump(mode="json")
                for item in sorted(self.layers, key=lambda row: row.name)
            ],
            "entities": [
                item.model_dump(mode="json")
                for item in sorted(self.entities, key=lambda row: row.entity_id)
            ],
            "blocks": [
                item.model_dump(mode="json")
                for item in sorted(self.blocks, key=lambda row: row.block_name)
            ],
        }

    def geometry_hash(self) -> str:
        payload = json.dumps(
            self.geometry_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def semantic_payload(self) -> dict:
        data = self.model_dump(mode="json")
        data.pop("created_at", None)
        data.pop("updated_at", None)
        data["source_reference_ids"] = sorted(data["source_reference_ids"])
        data["layers"] = sorted(data["layers"], key=lambda row: row["name"])
        data["entities"] = sorted(
            data["entities"],
            key=lambda row: row["entity_id"],
        )
        data["blocks"] = sorted(
            data["blocks"],
            key=lambda row: row["block_name"],
        )
        return data

    def semantic_hash(self) -> str:
        payload = json.dumps(
            self.semantic_payload(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()



class CADAuditEvent(Model):
    event_id: Identifier
    tenant_id: Identifier
    project_id: Identifier
    cad_document_id: Identifier
    revision: int = Field(ge=1, strict=True)
    actor_id: str = Field(min_length=1, max_length=256)
    geometry_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    semantic_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    occurred_at: datetime

    @model_validator(mode="after")
    def aware(self):
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("CAD_AUDIT_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
        return self


def default_layer_registry() -> list[CADLayer]:
    rows = [
        ("VIDA-SITE-BOUNDARY", "SITE_BOUNDARY"),
        ("VIDA-PV-MODULE", "PV_MODULE"),
        ("VIDA-PV-STRING", "PV_STRING"),
        ("VIDA-ELEC-DC-CABLE", "DC_CABLE"),
        ("VIDA-ELEC-AC-CABLE", "AC_CABLE"),
        ("VIDA-ELEC-INVERTER", "INVERTER"),
        ("VIDA-ELEC-TRANSFORMER", "TRANSFORMER"),
        ("VIDA-ELEC-PANEL", "PANEL"),
        ("VIDA-ELEC-PROTECTION", "PROTECTION"),
        ("VIDA-ELEC-EARTHING", "EARTHING"),
        ("VIDA-STRUCT-MEMBER", "STRUCTURAL_MEMBER"),
        ("VIDA-STRUCT-FOUNDATION", "FOUNDATION"),
        ("VIDA-CIVIL-ROAD", "CIVIL_ROAD"),
        ("VIDA-CIVIL-DRAINAGE", "CIVIL_DRAINAGE"),
        ("VIDA-CIVIL-CONTOUR", "CONTOUR"),
        ("VIDA-ANNOTATION", "ANNOTATION"),
        ("VIDA-DIMENSION", "DIMENSION"),
        ("VIDA-TITLEBLOCK", "TITLEBLOCK"),
    ]
    return [
        CADLayer(name=name, role=role)
        for name, role in rows
    ]
