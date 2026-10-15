"""Explicit project commissioning and support-handoff gates."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from ..platform.commercial_lifecycle import ProjectActivation
from ..platform.foundations import CommissioningCheck
from ..platform.lifecycle_records import HandoverRecord
from ..platform.project_delivery import (
    CommissioningGateAssessment,
    CommissioningGateResult,
    CommissioningPolicy,
    SupportHandoffRecord,
)


def _canonical_policy(policy: CommissioningPolicy) -> str:
    payload = policy.model_dump(mode="json")
    payload["requirements"] = sorted(
        payload["requirements"], key=lambda item: item["check_id"]
    )
    return json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )


def _policy_hash(policy: CommissioningPolicy) -> str:
    return hashlib.sha256(_canonical_policy(policy).encode("utf-8")).hexdigest()


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def evaluate_commissioning(
    activation: ProjectActivation,
    checks: list[CommissioningCheck],
    policy: CommissioningPolicy,
    *,
    now: datetime | None = None,
) -> CommissioningGateAssessment:
    timestamp = now or datetime.now(timezone.utc)
    digest = _policy_hash(policy)
    assessment_id = _stable_id(
        "commissioning-gate",
        activation.project_id,
        activation.activation_id,
        policy.policy_id,
        str(policy.revision),
        digest,
    )
    blockers: list[str] = []
    if activation.state != "ACTIVE":
        blockers.append("PROJECT_NOT_ACTIVE")

    by_id: dict[str, CommissioningCheck] = {}
    for check in checks:
        if check.check_id in by_id:
            raise ValueError(f"DUPLICATE_COMMISSIONING_CHECK:{check.check_id}")
        by_id[check.check_id] = check

    results: list[CommissioningGateResult] = []
    for requirement in policy.requirements:
        check = by_id.get(requirement.check_id)
        if check is None:
            results.append(
                CommissioningGateResult(
                    check_id=requirement.check_id,
                    state="MISSING",
                )
            )
            blockers.append(f"COMMISSIONING_CHECK_MISSING:{requirement.check_id}")
            continue
        if check.status not in requirement.acceptable_statuses:
            results.append(
                CommissioningGateResult(
                    check_id=check.check_id,
                    state="UNACCEPTABLE",
                    observed_status=check.status,
                    evidence_ids=list(check.evidence_ids),
                )
            )
            blockers.append(
                f"COMMISSIONING_STATUS_UNACCEPTABLE:{check.check_id}:{check.status}"
            )
            continue
        if requirement.evidence_required and not check.evidence_ids:
            results.append(
                CommissioningGateResult(
                    check_id=check.check_id,
                    state="MISSING_EVIDENCE",
                    observed_status=check.status,
                )
            )
            blockers.append(f"COMMISSIONING_EVIDENCE_REQUIRED:{check.check_id}")
            continue
        results.append(
            CommissioningGateResult(
                check_id=check.check_id,
                state="SATISFIED",
                observed_status=check.status,
                evidence_ids=list(check.evidence_ids),
            )
        )

    blockers = list(dict.fromkeys(blockers))
    return CommissioningGateAssessment(
        assessment_id=assessment_id,
        project_id=activation.project_id,
        activation_id=activation.activation_id,
        policy_id=policy.policy_id,
        policy_revision=policy.revision,
        policy_hash=digest,
        state="BLOCKED" if blockers else "READY_FOR_HANDOVER",
        blockers=blockers,
        results=results,
        created_at=timestamp,
    )


def prepare_support_handoff(
    activation: ProjectActivation,
    assessment: CommissioningGateAssessment,
    handover: HandoverRecord,
    *,
    now: datetime | None = None,
) -> SupportHandoffRecord:
    if activation.state != "ACTIVE":
        raise ValueError("ACTIVE_PROJECT_REQUIRED")
    if assessment.project_id != activation.project_id:
        raise ValueError("COMMISSIONING_PROJECT_MISMATCH")
    if assessment.activation_id != activation.activation_id:
        raise ValueError("COMMISSIONING_ACTIVATION_MISMATCH")
    if assessment.state != "READY_FOR_HANDOVER":
        raise ValueError("COMMISSIONING_NOT_READY_FOR_HANDOVER")
    if not handover.accepted or not handover.acceptance_evidence_ids:
        raise ValueError("ACCEPTED_EVIDENCED_HANDOVER_REQUIRED")
    timestamp = now or datetime.now(timezone.utc)
    return SupportHandoffRecord(
        handoff_id=_stable_id(
            "support-handoff",
            activation.project_id,
            activation.activation_id,
            handover.handover_id,
        ),
        project_id=activation.project_id,
        activation_id=activation.activation_id,
        commissioning_assessment_id=assessment.assessment_id,
        handover_id=handover.handover_id,
        support_subject_id=activation.project_id,
        source_references=[
            f"ProjectActivation:{activation.activation_id}:r{activation.revision}",
            f"CommissioningGate:{assessment.assessment_id}",
            f"HandoverRecord:{handover.handover_id}",
        ],
        created_at=timestamp,
    )
