"""Wave 2 Part D — deterministic interpretation of Part C semantic changes.

This service consumes already-computed SemanticEngineeringDiffResult data. It
does not compare revisions, normalize semantic payloads, traverse a
KnowledgeGraph, approve changes, or infer compliance conclusions.
"""
from __future__ import annotations

import hashlib

from ..platform.engineering_change_intelligence import (
    AffectedEngineeringSubject,
    EngineeringChangeAction,
    EngineeringChangeAssessment,
    EngineeringChangeAssessmentRequest,
    EngineeringChangeProvenance,
    EngineeringChangeProvenanceItem,
    EngineeringChangeReason,
)
from ..platform.reproducibility import sha256_structured
from .change_control import required_action_for_node_type


def _stable_id(prefix: str, *parts: str) -> str:
    raw = "|".join(parts).encode("utf-8")
    return f"{prefix}.{hashlib.sha256(raw).hexdigest()[:24]}"


def _canonical_source_diff_hash(request: EngineeringChangeAssessmentRequest) -> str:
    data = request.source_diff.model_dump(mode="python")
    normalized_changes = []
    for item in data["changes"]:
        row = dict(item)
        row["direct_impact"] = sorted(set(row.get("direct_impact", [])))
        row["transitive_impact"] = sorted(set(row.get("transitive_impact", [])))
        row["stale_dependents"] = sorted(set(row.get("stale_dependents", [])))
        normalized_changes.append(row)
    data["changes"] = sorted(
        normalized_changes,
        key=lambda item: (item["subject_id"], item["change_type"]),
    )
    data["changed_reference_ids"] = sorted(set(data["changed_reference_ids"]))
    return sha256_structured(data)


def _provenance(
    request: EngineeringChangeAssessmentRequest,
    changed_subject_ids: list[str],
) -> EngineeringChangeProvenance:
    diff = request.source_diff
    return EngineeringChangeProvenance(
        source_diff_hash=_canonical_source_diff_hash(request),
        before_revision=diff.before_revision,
        after_revision=diff.after_revision,
        before_hash=diff.before_hash,
        after_hash=diff.after_hash,
        before_semantic_hash=diff.before_semantic_hash,
        after_semantic_hash=diff.after_semantic_hash,
        changed_subject_ids=changed_subject_ids,
        changes=[
            EngineeringChangeProvenanceItem(
                subject_id=item.subject_id,
                subject_type=item.subject_type,
                change_type=item.change_type,
                before_revision=item.before_revision,
                after_revision=item.after_revision,
                before_hash=item.before_hash,
                after_hash=item.after_hash,
                before_semantic_hash=item.before_semantic_hash,
                after_semantic_hash=item.after_semantic_hash,
            )
            for item in sorted(
                diff.changes,
                key=lambda change: (change.subject_id, change.change_type),
            )
        ],
    )


def _affected_subjects(
    request: EngineeringChangeAssessmentRequest,
) -> list[AffectedEngineeringSubject]:
    impact_by_id: dict[str, str] = {}
    stale_ids: set[str] = set()
    changed_subject_ids = {
        item.subject_id for item in request.source_diff.changes
    }

    for change in request.source_diff.changes:
        for subject_id in change.transitive_impact:
            if subject_id not in changed_subject_ids:
                impact_by_id.setdefault(subject_id, "TRANSITIVE")
        for subject_id in change.direct_impact:
            if subject_id not in changed_subject_ids:
                impact_by_id[subject_id] = "DIRECT"
        stale_ids.update(
            subject_id
            for subject_id in change.stale_dependents
            if subject_id not in changed_subject_ids
        )

    for subject_id in stale_ids:
        impact_by_id.setdefault(subject_id, "TRANSITIVE")

    return [
        AffectedEngineeringSubject(
            subject_id=subject_id,
            subject_type=request.affected_subject_types.get(subject_id),
            impact=impact_by_id[subject_id],
            stale=subject_id in stale_ids,
        )
        for subject_id in sorted(impact_by_id)
    ]


def _source_subjects_by_affected(
    request: EngineeringChangeAssessmentRequest,
) -> dict[str, list[str]]:
    changed_subject_ids = {
        item.subject_id for item in request.source_diff.changes
    }
    source_by_target: dict[str, set[str]] = {}

    for change in request.source_diff.changes:
        targets = (
            set(change.direct_impact)
            | set(change.transitive_impact)
            | set(change.stale_dependents)
        )
        for target_id in targets:
            if target_id in changed_subject_ids:
                continue
            source_by_target.setdefault(target_id, set()).add(change.subject_id)

    return {
        target_id: sorted(source_ids)
        for target_id, source_ids in sorted(source_by_target.items())
    }


def _base_reasons(
    request: EngineeringChangeAssessmentRequest,
    affected: list[AffectedEngineeringSubject],
    source_subjects_by_affected: dict[str, list[str]],
) -> list[EngineeringChangeReason]:
    reasons: list[EngineeringChangeReason] = []
    evidence_ids = sorted(set(request.evidence_ids))

    for change in sorted(
        request.source_diff.changes,
        key=lambda item: (item.subject_id, item.change_type),
    ):
        reasons.append(
            EngineeringChangeReason(
                reason_code="SEMANTIC_CHANGE_DETECTED",
                kind="DETECTED_FACT",
                statement=(
                    f"{change.subject_id} has a semantic engineering change "
                    f"classified as {change.change_type}."
                ),
                subject_ids=[change.subject_id],
                source_subject_ids=[change.subject_id],
                evidence_ids=evidence_ids,
                rule_id="part-c.semantic-diff",
            )
        )

    for item in affected:
        reasons.append(
            EngineeringChangeReason(
                reason_code=(
                    "DIRECT_DEPENDENCY_AFFECTED"
                    if item.impact == "DIRECT"
                    else "TRANSITIVE_DEPENDENCY_AFFECTED"
                ),
                kind="INFERRED_IMPACT",
                statement=(
                    f"{item.subject_id} is {item.impact.lower()}ly affected by "
                    "an already-computed Part C dependency impact."
                ),
                subject_ids=[item.subject_id],
                source_subject_ids=source_subjects_by_affected.get(
                    item.subject_id,
                    [],
                ),
                evidence_ids=evidence_ids,
                rule_id="part-d.consume-part-c-impact",
            )
        )

    return reasons


def _summary(
    *,
    state: str,
    significance: str | None,
    changed_subject_ids: list[str],
    affected: list[AffectedEngineeringSubject],
    actions: list[EngineeringChangeAction],
    unknowns: list[str],
) -> str:
    if state == "NO_MATERIAL_CHANGE":
        return "Part C reported no semantic engineering changes; no engineering action is indicated."

    changed_text = ", ".join(changed_subject_ids) if changed_subject_ids else "none"
    affected_text = (
        ", ".join(item.subject_id for item in affected)
        if affected
        else "none"
    )
    action_text = (
        ", ".join(
            f"{item.action}:{item.target_id}"
            for item in actions
        )
        if actions
        else "none"
    )
    significance_text = significance or "UNRESOLVED"
    unknown_text = ", ".join(unknowns) if unknowns else "none"
    return (
        f"Engineering change assessment is {state} with significance "
        f"{significance_text}. Changed subjects: {changed_text}. "
        f"Affected subjects: {affected_text}. Recommended actions: "
        f"{action_text}. Unresolved items: {unknown_text}."
    )


def assess_engineering_change(
    request: EngineeringChangeAssessmentRequest,
) -> EngineeringChangeAssessment:
    diff = request.source_diff
    changed_subject_ids = sorted(
        {item.subject_id for item in diff.changes}
    )
    provenance = _provenance(request, changed_subject_ids)
    evidence_ids = sorted(set(request.evidence_ids))

    if not changed_subject_ids:
        return EngineeringChangeAssessment(
            assessment_id=_stable_id(
                "engineering-change-assessment",
                provenance.source_diff_hash,
                "NO_MATERIAL_CHANGE",
            ),
            state="NO_MATERIAL_CHANGE",
            significance="NON_MATERIAL",
            summary=_summary(
                state="NO_MATERIAL_CHANGE",
                significance="NON_MATERIAL",
                changed_subject_ids=[],
                affected=[],
                actions=[],
                unknowns=[],
            ),
            provenance=provenance,
            confidence="HIGH",
            reasons=[
                EngineeringChangeReason(
                    reason_code="NO_SEMANTIC_ENGINEERING_CHANGE",
                    kind="DETECTED_FACT",
                    statement="Part C reported no semantic engineering changes.",
                    source_subject_ids=[],
                    rule_id="part-c.semantic-diff",
                )
            ],
            evidence_ids=evidence_ids,
        )

    affected = _affected_subjects(request)
    stale_artifacts = sorted(
        item.subject_id for item in affected if item.stale
    )
    actions: list[EngineeringChangeAction] = []
    source_subjects_by_affected = _source_subjects_by_affected(request)
    reasons = _base_reasons(
        request,
        affected,
        source_subjects_by_affected,
    )

    # A semantic change always warrants engineering review, but review is not
    # approval and does not imply a particular engineering conclusion.
    for subject_id in changed_subject_ids:
        actions.append(
            EngineeringChangeAction(
                action="REVIEW",
                target_id=subject_id,
                reason_code="SEMANTIC_CHANGE_REQUIRES_REVIEW",
                source_subject_ids=[subject_id],
                evidence_ids=evidence_ids,
                rule_id="part-d.semantic-change-review",
            )
        )

    unknowns: set[str] = set()
    known_stale_action = False

    for item in affected:
        if item.subject_type is None:
            unknowns.add(f"AFFECTED_SUBJECT_TYPE_UNKNOWN:{item.subject_id}")
            continue

        if not item.stale:
            continue

        action = required_action_for_node_type(item.subject_type)
        actions.append(
            EngineeringChangeAction(
                action=action,
                target_id=item.subject_id,
                reason_code=f"STALE_{item.subject_type}_REQUIRES_{action}",
                source_subject_ids=source_subjects_by_affected[item.subject_id],
                evidence_ids=evidence_ids,
                rule_id="change-control.node-type-action",
            )
        )
        known_stale_action = True

    # Deduplicate actions deterministically.
    dedup: dict[tuple[str, str], EngineeringChangeAction] = {}
    for action in actions:
        dedup[(action.action, action.target_id)] = action
    actions = [
        dedup[key]
        for key in sorted(dedup, key=lambda item: (item[1], item[0]))
    ]

    recalculation_required = any(
        item.action == "RECALCULATE" for item in actions
    )
    revalidation_required = any(
        item.action == "REVERIFY" for item in actions
    )

    changed_subject_types = {
        item.subject_type for item in diff.changes
    }
    affected_subject_types = {
        item.subject_type for item in affected if item.subject_type is not None
    }
    compliance_review_required = bool(
        {"REQUIREMENT", "REQUIREMENT_TRACEABILITY"}
        & (changed_subject_types | affected_subject_types)
    )

    if unknowns:
        unknowns.add("SIGNIFICANCE_EVIDENCE_NOT_AVAILABLE")
        state = "UNRESOLVED"
        significance = None
        confidence = "UNKNOWN"
    elif known_stale_action:
        state = "ASSESSED"
        significance = "MEDIUM"
        confidence = "MEDIUM"
    else:
        unknowns.add("SIGNIFICANCE_EVIDENCE_NOT_AVAILABLE")
        state = "UNRESOLVED"
        significance = None
        confidence = "UNKNOWN"

    for action in actions:
        reasons.append(
            EngineeringChangeReason(
                reason_code=action.reason_code,
                kind="RECOMMENDED_ACTION",
                statement=(
                    f"{action.action} is recommended for {action.target_id} "
                    "under existing change-control action semantics."
                ),
                subject_ids=[action.target_id],
                source_subject_ids=action.source_subject_ids,
                evidence_ids=action.evidence_ids,
                rule_id=action.rule_id,
            )
        )

    for code in sorted(unknowns):
        reasons.append(
            EngineeringChangeReason(
                reason_code=code,
                kind="UNRESOLVED",
                statement=(
                    "Available semantic-change and impact metadata are "
                    f"insufficient to resolve {code}."
                ),
                source_subject_ids=changed_subject_ids,
                evidence_ids=evidence_ids,
                rule_id="part-d.fail-closed",
            )
        )

    reasons = sorted(
        reasons,
        key=lambda item: (
            item.kind,
            item.reason_code,
            tuple(item.subject_ids),
            tuple(item.source_subject_ids),
            item.rule_id or "",
        ),
    )

    return EngineeringChangeAssessment(
        assessment_id=_stable_id(
            "engineering-change-assessment",
            provenance.source_diff_hash,
            state,
            *(changed_subject_ids),
        ),
        state=state,
        significance=significance,
        summary=_summary(
            state=state,
            significance=significance,
            changed_subject_ids=changed_subject_ids,
            affected=affected,
            actions=actions,
            unknowns=sorted(unknowns),
        ),
        provenance=provenance,
        changed_subject_ids=changed_subject_ids,
        affected_subjects=affected,
        stale_artifacts=stale_artifacts,
        recalculation_required=recalculation_required,
        revalidation_required=revalidation_required,
        review_required=True,
        compliance_review_required=compliance_review_required,
        recommended_actions=actions,
        reasons=reasons,
        evidence_ids=evidence_ids,
        confidence=confidence,
        unknowns=sorted(unknowns),
        limitations=[
            "Assessment interprets Part C semantic/impact output only.",
            "No engineering approval or compliance conclusion is inferred.",
        ],
    )
