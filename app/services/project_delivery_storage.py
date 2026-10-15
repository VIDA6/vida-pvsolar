"""Immutable project-delivery persistence, including Digital Project Twin revisions."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ..platform.digital_twin import DigitalProjectTwin, TwinAuditEvent
from ..platform.asset_registry import AssetRegistrySnapshot, AssetRegistryAuditEvent
from ..platform.requirement_traceability import RequirementTraceabilitySnapshot, RequirementTraceAuditEvent
from ..platform.change_control import ChangeImpactAssessment, ChangeControlAuditEvent
from ..platform.cad import CADDocument, CADAuditEvent
from ..platform.visual_assets import VisualAsset, VisualAssetAuditEvent
from ..platform.reporting import EngineeringReport
from ..platform.lifecycle_records import ConstructionChangeRecord
from ..platform.project_delivery import CommissioningGateAssessment, SupportHandoffRecord
from .sqlite_common import connect as _connect

_SCHEMA_VERSION = "1.6"
_MIGRATION_VERSION = 7


def initialize_store(db_path: str | Path) -> dict:
    """Initialize the store with an atomic, version-guarded migration."""
    sql_path = Path(__file__).resolve().parents[1] / "sql" / "project_delivery.sql"
    con = _connect(db_path)
    try:
        version_table_exists = con.execute(
            "SELECT 1 FROM sqlite_master "
            "WHERE type='table' AND name='project_delivery_schema_version'"
        ).fetchone() is not None

        existing = None
        if version_table_exists:
            existing = con.execute(
                "SELECT migration_version FROM project_delivery_schema_version "
                "WHERE singleton=1"
            ).fetchone()

        if existing is not None and existing["migration_version"] > _MIGRATION_VERSION:
            raise RuntimeError("SCHEMA_VERSION_NEWER_THAN_APPLICATION")

        script = (
            "BEGIN IMMEDIATE;\n"
            + sql_path.read_text(encoding="utf-8")
            + "\n"
        )
        try:
            con.executescript(script)
            if existing is None or existing["migration_version"] < _MIGRATION_VERSION:
                con.execute(
                    """INSERT INTO project_delivery_schema_version
                       (singleton,schema_version,migration_version,updated_at)
                       VALUES (1,?,?,?)
                       ON CONFLICT(singleton) DO UPDATE SET
                         schema_version=excluded.schema_version,
                         migration_version=excluded.migration_version,
                         updated_at=excluded.updated_at""",
                    (_SCHEMA_VERSION, _MIGRATION_VERSION, datetime.now(timezone.utc).isoformat()),
                )
            con.commit()
        except BaseException:
            con.rollback()
            raise
    finally:
        con.close()

    return {
        "state": "READY",
        "schema_version": _SCHEMA_VERSION,
        "migration_version": _MIGRATION_VERSION,
    }


def _canonical(value) -> tuple[str, str]:
    data = value.model_dump(mode="json")
    payload = json.dumps(
        data,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    semantic = dict(data)
    semantic.pop("created_at", None)
    semantic_json = json.dumps(
        semantic,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return payload, hashlib.sha256(semantic_json.encode("utf-8")).hexdigest()


def save_commissioning_assessment(
    db_path: str | Path,
    value: CommissioningGateAssessment,
) -> CommissioningGateAssessment:
    initialize_store(db_path)
    payload, digest = _canonical(value)
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT payload_hash,payload_json FROM commissioning_gate_assessment
               WHERE assessment_id=?""",
            (value.assessment_id,),
        ).fetchone()
        if row:
            if row["payload_hash"] != digest:
                raise ValueError("COMMISSIONING_ASSESSMENT_CONFLICT")
            return CommissioningGateAssessment.model_validate(json.loads(row["payload_json"]))
        con.execute(
            """INSERT INTO commissioning_gate_assessment (
                assessment_id,project_id,activation_id,state,policy_hash,
                payload_hash,payload_json,created_at
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (
                value.assessment_id, value.project_id, value.activation_id, value.state,
                value.policy_hash, digest, payload, value.created_at.isoformat(),
            ),
        )
    return value


def save_support_handoff(
    db_path: str | Path,
    value: SupportHandoffRecord,
) -> SupportHandoffRecord:
    initialize_store(db_path)
    payload, digest = _canonical(value)
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT payload_hash,payload_json FROM support_handoff_record
               WHERE handoff_id=?""",
            (value.handoff_id,),
        ).fetchone()
        if row:
            if row["payload_hash"] != digest:
                raise ValueError("SUPPORT_HANDOFF_CONFLICT")
            return SupportHandoffRecord.model_validate(json.loads(row["payload_json"]))
        con.execute(
            """INSERT INTO support_handoff_record (
                handoff_id,project_id,handover_id,payload_hash,payload_json,created_at
            ) VALUES (?,?,?,?,?,?)""",
            (
                value.handoff_id, value.project_id, value.handover_id,
                digest, payload, value.created_at.isoformat(),
            ),
        )
    return value


def _twin_payload(value: DigitalProjectTwin) -> tuple[str, str]:
    payload = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return payload, value.semantic_hash()


def _audit_id(value: DigitalProjectTwin, digest: str) -> str:
    raw = (
        f"{value.tenant_id}|{value.project_id}|{value.twin_id}|"
        f"{value.revision}|{digest}"
    ).encode("utf-8")
    return f"twin-audit.{hashlib.sha256(raw).hexdigest()[:24]}"


def save_twin_revision(
    db_path: str | Path,
    value: DigitalProjectTwin,
    *,
    actor_id: str,
) -> DigitalProjectTwin:
    """Persist one immutable Twin revision inside the project-delivery store."""
    if not actor_id.strip():
        raise ValueError("TWIN_AUDIT_ACTOR_REQUIRED")
    initialize_store(db_path)
    payload, digest = _twin_payload(value)

    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT payload_hash,payload_json
               FROM digital_project_twin_revision
               WHERE tenant_id=? AND project_id=? AND twin_id=? AND revision=?""",
            (value.tenant_id, value.project_id, value.twin_id, value.revision),
        ).fetchone()
        if existing:
            if existing["payload_hash"] != digest:
                raise ValueError("DIGITAL_TWIN_REVISION_CONFLICT")
            return DigitalProjectTwin.model_validate(json.loads(existing["payload_json"]))

        previous = None
        if value.revision == 1:
            count = con.execute(
                """SELECT COUNT(*) AS n FROM digital_project_twin_revision
                   WHERE tenant_id=? AND project_id=? AND twin_id=?""",
                (value.tenant_id, value.project_id, value.twin_id),
            ).fetchone()["n"]
            if count:
                raise ValueError("DIGITAL_TWIN_REVISION_SEQUENCE_CONFLICT")
        else:
            previous = con.execute(
                """SELECT payload_hash,payload_json
                   FROM digital_project_twin_revision
                   WHERE tenant_id=? AND project_id=? AND twin_id=? AND revision=?""",
                (
                    value.tenant_id,
                    value.project_id,
                    value.twin_id,
                    value.revision - 1,
                ),
            ).fetchone()
            if previous is None:
                raise ValueError("DIGITAL_TWIN_PREVIOUS_REVISION_REQUIRED")

        con.execute(
            """INSERT INTO digital_project_twin_revision (
                tenant_id,project_id,twin_id,revision,site_id,study_id,
                activation_id,lifecycle_state,payload_hash,payload_json,
                created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                value.tenant_id,
                value.project_id,
                value.twin_id,
                value.revision,
                value.site_id,
                value.study_id,
                value.activation_id,
                value.lifecycle_state,
                digest,
                payload,
                value.created_at.isoformat(),
                value.updated_at.isoformat(),
            ),
        )

        previous_value = (
            DigitalProjectTwin.model_validate(json.loads(previous["payload_json"]))
            if previous is not None
            else None
        )
        if previous_value is None:
            if value.lifecycle_state != "DESIGN":
                raise ValueError("DIGITAL_TWIN_FIRST_REVISION_MUST_BE_DESIGN")
        else:
            if (
                value.site_id != previous_value.site_id
                or value.study_id != previous_value.study_id
                or value.activation_id != previous_value.activation_id
            ):
                raise ValueError("DIGITAL_TWIN_CANONICAL_CONTEXT_IMMUTABLE")
            next_state = {
                "DESIGN": "APPROVED_DESIGN",
                "APPROVED_DESIGN": "ISSUED_FOR_CONSTRUCTION",
                "ISSUED_FOR_CONSTRUCTION": "AS_BUILT",
                "AS_BUILT": "CURRENT_OPERATIONAL_STATE",
                "CURRENT_OPERATIONAL_STATE": None,
            }[previous_value.lifecycle_state]
            if value.lifecycle_state != next_state:
                raise ValueError("DIGITAL_TWIN_PERSISTED_STATE_SEQUENCE_INVALID")

        event = TwinAuditEvent(
            event_id=_audit_id(value, digest),
            tenant_id=value.tenant_id,
            project_id=value.project_id,
            twin_id=value.twin_id,
            revision=value.revision,
            action="CREATE" if previous_value is None else "TRANSITION",
            actor_id=actor_id.strip(),
            from_state=previous_value.lifecycle_state if previous_value is not None else None,
            to_state=value.lifecycle_state,
            before_hash=previous["payload_hash"] if previous is not None else None,
            after_hash=digest,
            occurred_at=value.updated_at,
        )
        con.execute(
            """INSERT INTO digital_project_twin_audit (
                event_id,tenant_id,project_id,twin_id,revision,action,actor_id,
                from_state,to_state,before_hash,after_hash,occurred_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                event.event_id,
                event.tenant_id,
                event.project_id,
                event.twin_id,
                event.revision,
                event.action,
                event.actor_id,
                event.from_state,
                event.to_state,
                event.before_hash,
                event.after_hash,
                event.occurred_at.isoformat(),
            ),
        )
    return value


def get_twin_revision(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    twin_id: str,
    revision: int,
) -> DigitalProjectTwin | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM digital_project_twin_revision
               WHERE tenant_id=? AND project_id=? AND twin_id=? AND revision=?""",
            (tenant_id, project_id, twin_id, revision),
        ).fetchone()
    return DigitalProjectTwin.model_validate(json.loads(row["payload_json"])) if row else None


def list_twin_revisions(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    twin_id: str,
) -> list[DigitalProjectTwin]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM digital_project_twin_revision
               WHERE tenant_id=? AND project_id=? AND twin_id=?
               ORDER BY revision ASC""",
            (tenant_id, project_id, twin_id),
        ).fetchall()
    return [
        DigitalProjectTwin.model_validate(json.loads(row["payload_json"]))
        for row in rows
    ]


def latest_twin_revision(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    twin_id: str,
) -> DigitalProjectTwin | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM digital_project_twin_revision
               WHERE tenant_id=? AND project_id=? AND twin_id=?
               ORDER BY revision DESC LIMIT 1""",
            (tenant_id, project_id, twin_id),
        ).fetchone()
    return DigitalProjectTwin.model_validate(json.loads(row["payload_json"])) if row else None


def list_twin_audit_events(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    twin_id: str,
) -> list[TwinAuditEvent]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM digital_project_twin_audit
               WHERE tenant_id=? AND project_id=? AND twin_id=?
               ORDER BY revision ASC, occurred_at ASC, event_id ASC""",
            (tenant_id, project_id, twin_id),
        ).fetchall()
    return [
        TwinAuditEvent(
            event_id=row["event_id"],
            tenant_id=row["tenant_id"],
            project_id=row["project_id"],
            twin_id=row["twin_id"],
            revision=row["revision"],
            action=row["action"],
            actor_id=row["actor_id"],
            from_state=row["from_state"],
            to_state=row["to_state"],
            before_hash=row["before_hash"],
            after_hash=row["after_hash"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        )
        for row in rows
    ]


def _asset_registry_payload(value: AssetRegistrySnapshot) -> tuple[str, str]:
    payload = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return payload, value.semantic_hash()


def _asset_registry_audit_id(value: AssetRegistrySnapshot, digest: str) -> str:
    raw = (
        f"{value.tenant_id}|{value.project_id}|{value.registry_id}|"
        f"{value.revision}|{digest}"
    ).encode("utf-8")
    return f"asset-registry-audit.{hashlib.sha256(raw).hexdigest()[:24]}"


def save_asset_registry_revision(
    db_path: str | Path,
    value: AssetRegistrySnapshot,
    *,
    actor_id: str,
) -> AssetRegistrySnapshot:
    if not actor_id.strip():
        raise ValueError("ASSET_REGISTRY_AUDIT_ACTOR_REQUIRED")
    initialize_store(db_path)
    payload, digest = _asset_registry_payload(value)

    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT payload_hash,payload_json
               FROM asset_registry_revision
               WHERE tenant_id=? AND project_id=? AND registry_id=? AND revision=?""",
            (value.tenant_id, value.project_id, value.registry_id, value.revision),
        ).fetchone()
        if existing:
            if existing["payload_hash"] != digest:
                raise ValueError("ASSET_REGISTRY_REVISION_CONFLICT")
            return AssetRegistrySnapshot.model_validate(
                json.loads(existing["payload_json"])
            )

        previous = None
        if value.revision == 1:
            count = con.execute(
                """SELECT COUNT(*) AS n FROM asset_registry_revision
                   WHERE tenant_id=? AND project_id=? AND registry_id=?""",
                (value.tenant_id, value.project_id, value.registry_id),
            ).fetchone()["n"]
            if count:
                raise ValueError("ASSET_REGISTRY_REVISION_SEQUENCE_CONFLICT")
        else:
            previous = con.execute(
                """SELECT payload_hash,payload_json
                   FROM asset_registry_revision
                   WHERE tenant_id=? AND project_id=? AND registry_id=? AND revision=?""",
                (
                    value.tenant_id,
                    value.project_id,
                    value.registry_id,
                    value.revision - 1,
                ),
            ).fetchone()
            if previous is None:
                raise ValueError("ASSET_REGISTRY_PREVIOUS_REVISION_REQUIRED")

        previous_value = (
            AssetRegistrySnapshot.model_validate(json.loads(previous["payload_json"]))
            if previous is not None
            else None
        )
        if previous_value is not None:
            if (
                value.site_id != previous_value.site_id
                or value.twin_id != previous_value.twin_id
            ):
                raise ValueError("ASSET_REGISTRY_CANONICAL_CONTEXT_IMMUTABLE")

        con.execute(
            """INSERT INTO asset_registry_revision (
                tenant_id,project_id,registry_id,revision,site_id,twin_id,
                payload_hash,payload_json,created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                value.tenant_id,
                value.project_id,
                value.registry_id,
                value.revision,
                value.site_id,
                value.twin_id,
                digest,
                payload,
                value.created_at.isoformat(),
                value.updated_at.isoformat(),
            ),
        )

        event = AssetRegistryAuditEvent(
            event_id=_asset_registry_audit_id(value, digest),
            tenant_id=value.tenant_id,
            project_id=value.project_id,
            registry_id=value.registry_id,
            revision=value.revision,
            actor_id=actor_id.strip(),
            before_hash=previous["payload_hash"] if previous is not None else None,
            after_hash=digest,
            occurred_at=value.updated_at,
        )
        con.execute(
            """INSERT INTO asset_registry_audit (
                event_id,tenant_id,project_id,registry_id,revision,actor_id,
                before_hash,after_hash,occurred_at
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                event.event_id,
                event.tenant_id,
                event.project_id,
                event.registry_id,
                event.revision,
                event.actor_id,
                event.before_hash,
                event.after_hash,
                event.occurred_at.isoformat(),
            ),
        )
    return value


def get_asset_registry_revision(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    registry_id: str,
    revision: int,
) -> AssetRegistrySnapshot | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM asset_registry_revision
               WHERE tenant_id=? AND project_id=? AND registry_id=? AND revision=?""",
            (tenant_id, project_id, registry_id, revision),
        ).fetchone()
    return (
        AssetRegistrySnapshot.model_validate(json.loads(row["payload_json"]))
        if row else None
    )


def list_asset_registry_revisions(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    registry_id: str,
) -> list[AssetRegistrySnapshot]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM asset_registry_revision
               WHERE tenant_id=? AND project_id=? AND registry_id=?
               ORDER BY revision ASC""",
            (tenant_id, project_id, registry_id),
        ).fetchall()
    return [
        AssetRegistrySnapshot.model_validate(json.loads(row["payload_json"]))
        for row in rows
    ]


def list_asset_registry_audit_events(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    registry_id: str,
) -> list[AssetRegistryAuditEvent]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM asset_registry_audit
               WHERE tenant_id=? AND project_id=? AND registry_id=?
               ORDER BY revision ASC, occurred_at ASC, event_id ASC""",
            (tenant_id, project_id, registry_id),
        ).fetchall()
    return [
        AssetRegistryAuditEvent(
            event_id=row["event_id"],
            tenant_id=row["tenant_id"],
            project_id=row["project_id"],
            registry_id=row["registry_id"],
            revision=row["revision"],
            actor_id=row["actor_id"],
            before_hash=row["before_hash"],
            after_hash=row["after_hash"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        )
        for row in rows
    ]


def _requirement_trace_payload(value: RequirementTraceabilitySnapshot) -> tuple[str, str]:
    payload = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return payload, value.semantic_hash()


def _requirement_trace_audit_id(
    value: RequirementTraceabilitySnapshot,
    digest: str,
) -> str:
    raw = (
        f"{value.tenant_id}|{value.project_id}|{value.traceability_id}|"
        f"{value.revision}|{digest}"
    ).encode("utf-8")
    return f"requirement-trace-audit.{hashlib.sha256(raw).hexdigest()[:24]}"


def save_requirement_trace_revision(
    db_path: str | Path,
    value: RequirementTraceabilitySnapshot,
    *,
    actor_id: str,
) -> RequirementTraceabilitySnapshot:
    if not actor_id.strip():
        raise ValueError("REQUIREMENT_TRACE_AUDIT_ACTOR_REQUIRED")
    initialize_store(db_path)
    payload, digest = _requirement_trace_payload(value)

    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT payload_hash,payload_json
               FROM requirement_traceability_revision
               WHERE tenant_id=? AND project_id=? AND traceability_id=? AND revision=?""",
            (
                value.tenant_id,
                value.project_id,
                value.traceability_id,
                value.revision,
            ),
        ).fetchone()
        if existing:
            if existing["payload_hash"] != digest:
                raise ValueError("REQUIREMENT_TRACE_REVISION_CONFLICT")
            return RequirementTraceabilitySnapshot.model_validate(
                json.loads(existing["payload_json"])
            )

        previous = None
        if value.revision == 1:
            count = con.execute(
                """SELECT COUNT(*) AS n FROM requirement_traceability_revision
                   WHERE tenant_id=? AND project_id=? AND traceability_id=?""",
                (value.tenant_id, value.project_id, value.traceability_id),
            ).fetchone()["n"]
            if count:
                raise ValueError("REQUIREMENT_TRACE_REVISION_SEQUENCE_CONFLICT")
        else:
            previous = con.execute(
                """SELECT payload_hash,payload_json
                   FROM requirement_traceability_revision
                   WHERE tenant_id=? AND project_id=? AND traceability_id=? AND revision=?""",
                (
                    value.tenant_id,
                    value.project_id,
                    value.traceability_id,
                    value.revision - 1,
                ),
            ).fetchone()
            if previous is None:
                raise ValueError("REQUIREMENT_TRACE_PREVIOUS_REVISION_REQUIRED")

        previous_value = (
            RequirementTraceabilitySnapshot.model_validate(
                json.loads(previous["payload_json"])
            )
            if previous is not None
            else None
        )
        if previous_value is not None:
            if (
                value.site_id != previous_value.site_id
                or value.twin_id != previous_value.twin_id
            ):
                raise ValueError("REQUIREMENT_TRACE_CANONICAL_CONTEXT_IMMUTABLE")

        con.execute(
            """INSERT INTO requirement_traceability_revision (
                tenant_id,project_id,traceability_id,revision,site_id,twin_id,
                payload_hash,payload_json,created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                value.tenant_id,
                value.project_id,
                value.traceability_id,
                value.revision,
                value.site_id,
                value.twin_id,
                digest,
                payload,
                value.created_at.isoformat(),
                value.updated_at.isoformat(),
            ),
        )

        event = RequirementTraceAuditEvent(
            event_id=_requirement_trace_audit_id(value, digest),
            tenant_id=value.tenant_id,
            project_id=value.project_id,
            traceability_id=value.traceability_id,
            revision=value.revision,
            actor_id=actor_id.strip(),
            before_hash=previous["payload_hash"] if previous is not None else None,
            after_hash=digest,
            occurred_at=value.updated_at,
        )
        con.execute(
            """INSERT INTO requirement_traceability_audit (
                event_id,tenant_id,project_id,traceability_id,revision,actor_id,
                before_hash,after_hash,occurred_at
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                event.event_id,
                event.tenant_id,
                event.project_id,
                event.traceability_id,
                event.revision,
                event.actor_id,
                event.before_hash,
                event.after_hash,
                event.occurred_at.isoformat(),
            ),
        )
    return value


def get_requirement_trace_revision(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    traceability_id: str,
    revision: int,
) -> RequirementTraceabilitySnapshot | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM requirement_traceability_revision
               WHERE tenant_id=? AND project_id=? AND traceability_id=? AND revision=?""",
            (tenant_id, project_id, traceability_id, revision),
        ).fetchone()
    return (
        RequirementTraceabilitySnapshot.model_validate(json.loads(row["payload_json"]))
        if row else None
    )


def list_requirement_trace_revisions(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    traceability_id: str,
) -> list[RequirementTraceabilitySnapshot]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM requirement_traceability_revision
               WHERE tenant_id=? AND project_id=? AND traceability_id=?
               ORDER BY revision ASC""",
            (tenant_id, project_id, traceability_id),
        ).fetchall()
    return [
        RequirementTraceabilitySnapshot.model_validate(json.loads(row["payload_json"]))
        for row in rows
    ]


def list_requirement_trace_audit_events(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    traceability_id: str,
) -> list[RequirementTraceAuditEvent]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM requirement_traceability_audit
               WHERE tenant_id=? AND project_id=? AND traceability_id=?
               ORDER BY revision ASC, occurred_at ASC, event_id ASC""",
            (tenant_id, project_id, traceability_id),
        ).fetchall()
    return [
        RequirementTraceAuditEvent(
            event_id=row["event_id"],
            tenant_id=row["tenant_id"],
            project_id=row["project_id"],
            traceability_id=row["traceability_id"],
            revision=row["revision"],
            actor_id=row["actor_id"],
            before_hash=row["before_hash"],
            after_hash=row["after_hash"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        )
        for row in rows
    ]


def save_change_impact_assessment(
    db_path: str | Path,
    value: ChangeImpactAssessment,
) -> ChangeImpactAssessment:
    initialize_store(db_path)
    payload = json.dumps(value.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = value.semantic_hash()
    with _connect(db_path) as con:
        row = con.execute(
            """SELECT payload_hash,payload_json FROM change_impact_assessment
               WHERE tenant_id=? AND project_id=? AND assessment_id=?""",
            (value.tenant_id, value.project_id, value.assessment_id),
        ).fetchone()
        if row:
            if row["payload_hash"] != digest:
                raise ValueError("CHANGE_IMPACT_ASSESSMENT_CONFLICT")
            return ChangeImpactAssessment.model_validate(json.loads(row["payload_json"]))
        con.execute(
            """INSERT INTO change_impact_assessment (
               tenant_id,project_id,assessment_id,change_id,site_id,
               payload_hash,payload_json,created_at
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (
                value.tenant_id, value.project_id, value.assessment_id, value.change_id,
                value.site_id, digest, payload, value.created_at.isoformat(),
            ),
        )
    return value


def save_construction_change_revision(
    db_path: str | Path,
    value: ConstructionChangeRecord,
    *,
    revision: int,
    actor_id: str,
    occurred_at: datetime,
) -> ConstructionChangeRecord:
    if revision < 1:
        raise ValueError("CONSTRUCTION_CHANGE_REVISION_MUST_BE_POSITIVE")
    if not actor_id.strip():
        raise ValueError("CHANGE_CONTROL_AUDIT_ACTOR_REQUIRED")
    if occurred_at.tzinfo is None or occurred_at.utcoffset() is None:
        raise ValueError("CHANGE_CONTROL_TIMESTAMP_MUST_BE_TIMEZONE_AWARE")
    if not value.tenant_id or not value.project_id or not value.site_id:
        raise ValueError("CHANGE_CONTROL_CONTEXT_REQUIRED")

    initialize_store(db_path)
    payload = json.dumps(value.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()

    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT payload_hash,payload_json FROM construction_change_revision
               WHERE tenant_id=? AND project_id=? AND change_id=? AND revision=?""",
            (value.tenant_id, value.project_id, value.change_id, revision),
        ).fetchone()
        if existing:
            if existing["payload_hash"] != digest:
                raise ValueError("CONSTRUCTION_CHANGE_REVISION_CONFLICT")
            return ConstructionChangeRecord.model_validate(json.loads(existing["payload_json"]))

        previous = None
        if revision > 1:
            previous = con.execute(
                """SELECT payload_json FROM construction_change_revision
                   WHERE tenant_id=? AND project_id=? AND change_id=? AND revision=?""",
                (value.tenant_id, value.project_id, value.change_id, revision - 1),
            ).fetchone()
            if previous is None:
                raise ValueError("CONSTRUCTION_CHANGE_PREVIOUS_REVISION_REQUIRED")
        else:
            count = con.execute(
                """SELECT COUNT(*) AS n FROM construction_change_revision
                   WHERE tenant_id=? AND project_id=? AND change_id=?""",
                (value.tenant_id, value.project_id, value.change_id),
            ).fetchone()["n"]
            if count:
                raise ValueError("CONSTRUCTION_CHANGE_REVISION_SEQUENCE_CONFLICT")

        previous_value = (
            ConstructionChangeRecord.model_validate(json.loads(previous["payload_json"]))
            if previous else None
        )
        if previous_value is not None:
            if value.site_id != previous_value.site_id:
                raise ValueError("CONSTRUCTION_CHANGE_SITE_CONTEXT_IMMUTABLE")
            allowed = {
                "PROPOSED": {"IMPACT_REVIEWED", "REJECTED"},
                "IMPACT_REVIEWED": {"APPROVED", "REJECTED"},
                "APPROVED": {"APPLIED"},
                "REJECTED": set(),
                "APPLIED": set(),
            }[previous_value.status]
            if value.status not in allowed:
                raise ValueError("CONSTRUCTION_CHANGE_PERSISTED_STATE_SEQUENCE_INVALID")

        con.execute(
            """INSERT INTO construction_change_revision (
               tenant_id,project_id,change_id,revision,site_id,status,
               payload_hash,payload_json,occurred_at
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                value.tenant_id, value.project_id, value.change_id, revision,
                value.site_id, value.status, digest, payload, occurred_at.isoformat(),
            ),
        )

        action = value.status
        evidence_ids = (
            value.application_evidence_ids if value.status == "APPLIED"
            else value.approval_evidence_ids if value.status == "APPROVED"
            else value.impact_analysis_evidence_ids if value.status == "IMPACT_REVIEWED"
            else []
        )
        event_id = "change-audit." + hashlib.sha256(
            f"{value.tenant_id}|{value.project_id}|{value.change_id}|{revision}|{value.status}|{digest}".encode("utf-8")
        ).hexdigest()[:24]
        event = ChangeControlAuditEvent(
            event_id=event_id,
            tenant_id=value.tenant_id,
            project_id=value.project_id,
            change_id=value.change_id,
            action=value.status,
            actor_id=actor_id.strip(),
            assessment_id=value.impact_assessment_id,
            evidence_ids=evidence_ids,
            occurred_at=occurred_at,
        )
        con.execute(
            """INSERT INTO change_control_audit (
               event_id,tenant_id,project_id,change_id,revision,action,actor_id,
               assessment_id,evidence_json,occurred_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                event.event_id,event.tenant_id,event.project_id,event.change_id,revision,
                event.action,event.actor_id,event.assessment_id,
                json.dumps(event.evidence_ids, ensure_ascii=False, sort_keys=True),
                event.occurred_at.isoformat(),
            ),
        )
    return value


def get_construction_change_revision(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    change_id: str,
    revision: int,
) -> ConstructionChangeRecord | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM construction_change_revision
               WHERE tenant_id=? AND project_id=? AND change_id=? AND revision=?""",
            (tenant_id, project_id, change_id, revision),
        ).fetchone()
    return ConstructionChangeRecord.model_validate(json.loads(row["payload_json"])) if row else None


def list_construction_change_revisions(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    change_id: str,
) -> list[ConstructionChangeRecord]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM construction_change_revision
               WHERE tenant_id=? AND project_id=? AND change_id=?
               ORDER BY revision ASC""",
            (tenant_id, project_id, change_id),
        ).fetchall()
    return [
        ConstructionChangeRecord.model_validate(json.loads(row["payload_json"]))
        for row in rows
    ]


def list_change_control_audit_events(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    change_id: str,
) -> list[ChangeControlAuditEvent]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM change_control_audit
               WHERE tenant_id=? AND project_id=? AND change_id=?
               ORDER BY revision ASC, occurred_at ASC, event_id ASC""",
            (tenant_id, project_id, change_id),
        ).fetchall()
    return [
        ChangeControlAuditEvent(
            event_id=row["event_id"],
            tenant_id=row["tenant_id"],
            project_id=row["project_id"],
            change_id=row["change_id"],
            action=row["action"],
            actor_id=row["actor_id"],
            assessment_id=row["assessment_id"],
            evidence_ids=json.loads(row["evidence_json"]),
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        )
        for row in rows
    ]


def save_cad_revision(
    db_path: str | Path,
    value: CADDocument,
    *,
    actor_id: str,
) -> CADDocument:
    if not actor_id.strip():
        raise ValueError("CAD_AUDIT_ACTOR_REQUIRED")
    initialize_store(db_path)

    payload = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    geometry_hash = value.geometry_hash()
    semantic_hash = value.semantic_hash()

    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT semantic_hash,payload_json
               FROM cad_document_revision
               WHERE tenant_id=? AND project_id=? AND cad_document_id=? AND revision=?""",
            (
                value.tenant_id,
                value.project_id,
                value.cad_document_id,
                value.revision,
            ),
        ).fetchone()
        if existing:
            if existing["semantic_hash"] != semantic_hash:
                raise ValueError("CAD_REVISION_CONFLICT")
            return CADDocument.model_validate(json.loads(existing["payload_json"]))

        previous = None
        if value.revision == 1:
            count = con.execute(
                """SELECT COUNT(*) AS n FROM cad_document_revision
                   WHERE tenant_id=? AND project_id=? AND cad_document_id=?""",
                (value.tenant_id, value.project_id, value.cad_document_id),
            ).fetchone()["n"]
            if count:
                raise ValueError("CAD_REVISION_SEQUENCE_CONFLICT")
        else:
            previous = con.execute(
                """SELECT payload_json FROM cad_document_revision
                   WHERE tenant_id=? AND project_id=? AND cad_document_id=? AND revision=?""",
                (
                    value.tenant_id,
                    value.project_id,
                    value.cad_document_id,
                    value.revision - 1,
                ),
            ).fetchone()
            if previous is None:
                raise ValueError("CAD_PREVIOUS_REVISION_REQUIRED")

        previous_value = (
            CADDocument.model_validate(json.loads(previous["payload_json"]))
            if previous is not None
            else None
        )
        if previous_value is not None:
            if (
                value.site_id != previous_value.site_id
                or value.study_id != previous_value.study_id
                or value.controlled_document_id != previous_value.controlled_document_id
            ):
                raise ValueError("CAD_CANONICAL_CONTEXT_IMMUTABLE")

        con.execute(
            """INSERT INTO cad_document_revision (
                tenant_id,project_id,cad_document_id,revision,site_id,study_id,
                controlled_document_id,controlled_document_revision,
                geometry_hash,semantic_hash,payload_json,created_at,updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                value.tenant_id,
                value.project_id,
                value.cad_document_id,
                value.revision,
                value.site_id,
                value.study_id,
                value.controlled_document_id,
                value.controlled_document_revision,
                geometry_hash,
                semantic_hash,
                payload,
                value.created_at.isoformat(),
                value.updated_at.isoformat(),
            ),
        )

        raw = (
            f"{value.tenant_id}|{value.project_id}|{value.cad_document_id}|"
            f"{value.revision}|{semantic_hash}"
        ).encode("utf-8")
        event = CADAuditEvent(
            event_id=f"cad-audit.{hashlib.sha256(raw).hexdigest()[:24]}",
            tenant_id=value.tenant_id,
            project_id=value.project_id,
            cad_document_id=value.cad_document_id,
            revision=value.revision,
            actor_id=actor_id.strip(),
            geometry_hash=geometry_hash,
            semantic_hash=semantic_hash,
            occurred_at=value.updated_at,
        )
        con.execute(
            """INSERT INTO cad_document_audit (
                event_id,tenant_id,project_id,cad_document_id,revision,actor_id,
                geometry_hash,semantic_hash,occurred_at
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                event.event_id,
                event.tenant_id,
                event.project_id,
                event.cad_document_id,
                event.revision,
                event.actor_id,
                event.geometry_hash,
                event.semantic_hash,
                event.occurred_at.isoformat(),
            ),
        )
    return value


def get_cad_revision(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    cad_document_id: str,
    revision: int,
) -> CADDocument | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM cad_document_revision
               WHERE tenant_id=? AND project_id=? AND cad_document_id=? AND revision=?""",
            (tenant_id, project_id, cad_document_id, revision),
        ).fetchone()
    return CADDocument.model_validate(json.loads(row["payload_json"])) if row else None


def list_cad_revisions(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    cad_document_id: str,
) -> list[CADDocument]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM cad_document_revision
               WHERE tenant_id=? AND project_id=? AND cad_document_id=?
               ORDER BY revision ASC""",
            (tenant_id, project_id, cad_document_id),
        ).fetchall()
    return [
        CADDocument.model_validate(json.loads(row["payload_json"]))
        for row in rows
    ]


def list_cad_audit_events(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    cad_document_id: str,
) -> list[CADAuditEvent]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM cad_document_audit
               WHERE tenant_id=? AND project_id=? AND cad_document_id=?
               ORDER BY revision ASC, occurred_at ASC, event_id ASC""",
            (tenant_id, project_id, cad_document_id),
        ).fetchall()
    return [
        CADAuditEvent(
            event_id=row["event_id"],
            tenant_id=row["tenant_id"],
            project_id=row["project_id"],
            cad_document_id=row["cad_document_id"],
            revision=row["revision"],
            actor_id=row["actor_id"],
            geometry_hash=row["geometry_hash"],
            semantic_hash=row["semantic_hash"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        )
        for row in rows
    ]


def save_visual_asset_revision(
    db_path: str | Path,
    value: VisualAsset,
    *,
    actor_id: str,
) -> VisualAsset:
    if not actor_id.strip():
        raise ValueError("VISUAL_ASSET_AUDIT_ACTOR_REQUIRED")
    initialize_store(db_path)

    payload = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    semantic_hash = value.semantic_hash()

    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT semantic_hash,payload_json
               FROM visual_asset_revision
               WHERE tenant_id=? AND project_id=? AND asset_id=? AND revision=?""",
            (
                value.tenant_id,
                value.project_id,
                value.asset_id,
                value.revision,
            ),
        ).fetchone()
        if existing:
            if existing["semantic_hash"] != semantic_hash:
                raise ValueError("VISUAL_ASSET_REVISION_CONFLICT")
            return VisualAsset.model_validate(json.loads(existing["payload_json"]))

        previous = None
        if value.revision == 1:
            count = con.execute(
                """SELECT COUNT(*) AS n FROM visual_asset_revision
                   WHERE tenant_id=? AND project_id=? AND asset_id=?""",
                (value.tenant_id, value.project_id, value.asset_id),
            ).fetchone()["n"]
            if count:
                raise ValueError("VISUAL_ASSET_REVISION_SEQUENCE_CONFLICT")
        else:
            previous = con.execute(
                """SELECT payload_json FROM visual_asset_revision
                   WHERE tenant_id=? AND project_id=? AND asset_id=? AND revision=?""",
                (
                    value.tenant_id,
                    value.project_id,
                    value.asset_id,
                    value.revision - 1,
                ),
            ).fetchone()
            if previous is None:
                raise ValueError("VISUAL_ASSET_PREVIOUS_REVISION_REQUIRED")

        previous_value = (
            VisualAsset.model_validate(json.loads(previous["payload_json"]))
            if previous is not None
            else None
        )
        if previous_value is not None:
            if (
                value.site_id != previous_value.site_id
                or value.study_id != previous_value.study_id
                or value.source_type != previous_value.source_type
                or value.source_reference_id != previous_value.source_reference_id
                or value.original_asset_id != previous_value.original_asset_id
                or value.parent_asset_id != previous_value.parent_asset_id
            ):
                raise ValueError("VISUAL_ASSET_CANONICAL_CONTEXT_IMMUTABLE")
            if value.file_hash != previous_value.file_hash:
                raise ValueError("VISUAL_ASSET_REVISION_CANNOT_REPLACE_FILE_BYTES")

        con.execute(
            """INSERT INTO visual_asset_revision (
                tenant_id,project_id,asset_id,revision,site_id,study_id,
                source_type,evidence_role,source_reference_id,parent_asset_id,
                original_asset_id,file_hash,semantic_hash,payload_json,created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                value.tenant_id,
                value.project_id,
                value.asset_id,
                value.revision,
                value.site_id,
                value.study_id,
                value.source_type,
                value.evidence_role,
                value.source_reference_id,
                value.parent_asset_id,
                value.original_asset_id,
                value.file_hash,
                semantic_hash,
                payload,
                value.created_at.isoformat(),
            ),
        )

        raw = (
            f"{value.tenant_id}|{value.project_id}|{value.asset_id}|"
            f"{value.revision}|{semantic_hash}"
        ).encode("utf-8")
        event = VisualAssetAuditEvent(
            event_id=f"visual-audit.{hashlib.sha256(raw).hexdigest()[:24]}",
            tenant_id=value.tenant_id,
            project_id=value.project_id,
            asset_id=value.asset_id,
            revision=value.revision,
            actor_id=actor_id.strip(),
            semantic_hash=semantic_hash,
            occurred_at=value.created_at,
        )
        con.execute(
            """INSERT INTO visual_asset_audit (
                event_id,tenant_id,project_id,asset_id,revision,actor_id,
                semantic_hash,occurred_at
            ) VALUES (?,?,?,?,?,?,?,?)""",
            (
                event.event_id,
                event.tenant_id,
                event.project_id,
                event.asset_id,
                event.revision,
                event.actor_id,
                event.semantic_hash,
                event.occurred_at.isoformat(),
            ),
        )
    return value


def get_visual_asset_revision(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    asset_id: str,
    revision: int,
) -> VisualAsset | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM visual_asset_revision
               WHERE tenant_id=? AND project_id=? AND asset_id=? AND revision=?""",
            (tenant_id, project_id, asset_id, revision),
        ).fetchone()
    return VisualAsset.model_validate(json.loads(row["payload_json"])) if row else None


def list_visual_asset_revisions(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    asset_id: str,
) -> list[VisualAsset]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM visual_asset_revision
               WHERE tenant_id=? AND project_id=? AND asset_id=?
               ORDER BY revision ASC""",
            (tenant_id, project_id, asset_id),
        ).fetchall()
    return [
        VisualAsset.model_validate(json.loads(row["payload_json"]))
        for row in rows
    ]


def list_visual_asset_audit_events(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    asset_id: str,
) -> list[VisualAssetAuditEvent]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT * FROM visual_asset_audit
               WHERE tenant_id=? AND project_id=? AND asset_id=?
               ORDER BY revision ASC, occurred_at ASC, event_id ASC""",
            (tenant_id, project_id, asset_id),
        ).fetchall()
    return [
        VisualAssetAuditEvent(
            event_id=row["event_id"],
            tenant_id=row["tenant_id"],
            project_id=row["project_id"],
            asset_id=row["asset_id"],
            revision=row["revision"],
            actor_id=row["actor_id"],
            semantic_hash=row["semantic_hash"],
            occurred_at=datetime.fromisoformat(row["occurred_at"]),
        )
        for row in rows
    ]



def _report_payload(value: EngineeringReport) -> tuple[str, str]:
    payload = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return payload, hashlib.sha256(payload.encode("utf-8")).hexdigest()


def save_report_revision(
    db_path: str | Path,
    value: EngineeringReport,
    *,
    tenant_id: str,
    actor_id: str,
) -> EngineeringReport:
    """Persist one immutable report revision inside the project-delivery store."""
    if not tenant_id.strip():
        raise ValueError("REPORT_TENANT_CONTEXT_REQUIRED")
    if not actor_id.strip():
        raise ValueError("REPORT_AUDIT_ACTOR_REQUIRED")

    initialize_store(db_path)
    payload, payload_hash = _report_payload(value)
    metadata = value.metadata

    with _connect(db_path) as con:
        existing = con.execute(
            """SELECT payload_hash,payload_json
               FROM engineering_report_revision
               WHERE tenant_id=? AND project_id=? AND report_id=? AND revision=?""",
            (
                tenant_id,
                metadata.project_id,
                metadata.report_id,
                metadata.revision,
            ),
        ).fetchone()
        if existing:
            if existing["payload_hash"] != payload_hash:
                raise ValueError("REPORT_REVISION_CONFLICT")
            return EngineeringReport.model_validate(
                json.loads(existing["payload_json"])
            )

        previous = None
        if metadata.revision == 1:
            count = con.execute(
                """SELECT COUNT(*) AS n
                   FROM engineering_report_revision
                   WHERE tenant_id=? AND project_id=? AND report_id=?""",
                (tenant_id, metadata.project_id, metadata.report_id),
            ).fetchone()["n"]
            if count:
                raise ValueError("REPORT_REVISION_SEQUENCE_CONFLICT")
        else:
            previous = con.execute(
                """SELECT payload_json
                   FROM engineering_report_revision
                   WHERE tenant_id=? AND project_id=? AND report_id=? AND revision=?""",
                (
                    tenant_id,
                    metadata.project_id,
                    metadata.report_id,
                    metadata.revision - 1,
                ),
            ).fetchone()
            if previous is None:
                raise ValueError("REPORT_PREVIOUS_REVISION_REQUIRED")
            if metadata.supersedes_revision != metadata.revision - 1:
                raise ValueError("REPORT_SUPERSEDES_PREVIOUS_REVISION_REQUIRED")

        previous_value = (
            EngineeringReport.model_validate(json.loads(previous["payload_json"]))
            if previous is not None
            else None
        )
        if previous_value is not None:
            previous_meta = previous_value.metadata
            if (
                metadata.project_id != previous_meta.project_id
                or metadata.report_id != previous_meta.report_id
                or metadata.report_type != previous_meta.report_type
                or metadata.study_id != previous_meta.study_id
                or metadata.site_id != previous_meta.site_id
            ):
                raise ValueError("REPORT_CANONICAL_CONTEXT_IMMUTABLE")

        con.execute(
            """INSERT INTO engineering_report_revision (
                tenant_id,project_id,report_id,revision,supersedes_revision,
                study_id,site_id,report_type,status,payload_hash,payload_json,
                created_at,issued_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                tenant_id,
                metadata.project_id,
                metadata.report_id,
                metadata.revision,
                metadata.supersedes_revision,
                metadata.study_id,
                metadata.site_id,
                metadata.report_type,
                metadata.status,
                payload_hash,
                payload,
                metadata.created_at.isoformat(),
                metadata.issued_at.isoformat() if metadata.issued_at is not None else None,
            ),
        )

        raw = (
            f"{tenant_id}|{metadata.project_id}|{metadata.report_id}|"
            f"{metadata.revision}|{payload_hash}"
        ).encode("utf-8")
        event_id = f"report-audit.{hashlib.sha256(raw).hexdigest()[:24]}"
        occurred_at = metadata.issued_at or metadata.created_at
        con.execute(
            """INSERT INTO engineering_report_audit (
                event_id,tenant_id,project_id,report_id,revision,actor_id,
                status,payload_hash,occurred_at
            ) VALUES (?,?,?,?,?,?,?,?,?)""",
            (
                event_id,
                tenant_id,
                metadata.project_id,
                metadata.report_id,
                metadata.revision,
                actor_id.strip(),
                metadata.status,
                payload_hash,
                occurred_at.isoformat(),
            ),
        )

    return value


def get_report_revision(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    report_id: str,
    revision: int,
) -> EngineeringReport | None:
    path = Path(db_path)
    if not path.exists():
        return None
    with _connect(path) as con:
        row = con.execute(
            """SELECT payload_json FROM engineering_report_revision
               WHERE tenant_id=? AND project_id=? AND report_id=? AND revision=?""",
            (tenant_id, project_id, report_id, revision),
        ).fetchone()
    return (
        EngineeringReport.model_validate(json.loads(row["payload_json"]))
        if row
        else None
    )


def list_report_revisions(
    db_path: str | Path,
    *,
    tenant_id: str,
    project_id: str,
    report_id: str,
) -> list[EngineeringReport]:
    path = Path(db_path)
    if not path.exists():
        return []
    with _connect(path) as con:
        rows = con.execute(
            """SELECT payload_json FROM engineering_report_revision
               WHERE tenant_id=? AND project_id=? AND report_id=?
               ORDER BY revision ASC""",
            (tenant_id, project_id, report_id),
        ).fetchall()
    return [
        EngineeringReport.model_validate(json.loads(row["payload_json"]))
        for row in rows
    ]
