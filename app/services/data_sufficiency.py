"""Deterministic Data Sufficiency evaluation over Technical Intake."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

from ..platform.data_sufficiency import (
    DataSufficiencyAssessment,
    DataSufficiencyCheck,
    StudyRequirementSet,
    StudySufficiencySummary,
)
from ..platform.technical_intake import TechnicalIntake


def _normalized_rules(requirement_sets: list[StudyRequirementSet]) -> list[dict]:
    rows = []
    for rule_set in sorted(requirement_sets, key=lambda item: item.study_type):
        row = rule_set.model_dump(mode="json")
        row["requirements"] = sorted(
            row["requirements"], key=lambda item: item["requirement_key"]
        )
        rows.append(row)
    return rows


def _rules_hash(requirement_sets: list[StudyRequirementSet]) -> str:
    payload = json.dumps(
        _normalized_rules(requirement_sets),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _assessment_id(
    intake: TechnicalIntake,
    requirement_set_hash: str,
) -> str:
    raw = (
        f"{intake.intake_id}|{intake.revision}|{requirement_set_hash}|"
        + "|".join(sorted(intake.requested_studies))
    )
    return "data-sufficiency." + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:24]


def evaluate(
    intake: TechnicalIntake,
    requirement_sets: list[StudyRequirementSet],
) -> DataSufficiencyAssessment:
    rules_hash = _rules_hash(requirement_sets)
    assessment_id = _assessment_id(intake, rules_hash)
    blockers = list(dict.fromkeys(intake.blockers))
    requested = list(intake.requested_studies)

    if intake.readiness == "INVALID":
        if "TECHNICAL_INTAKE_INVALID" not in blockers:
            blockers.append("TECHNICAL_INTAKE_INVALID")
        return DataSufficiencyAssessment(
            assessment_id=assessment_id,
            intake_id=intake.intake_id,
            intake_revision=intake.revision,
            requirement_set_hash=rules_hash,
            requested_studies=requested,
            blockers=blockers,
            readiness="INVALID",
            created_at=datetime.now(timezone.utc),
        )

    if not requested:
        if "STUDY_SELECTION_REQUIRED" not in blockers:
            blockers.append("STUDY_SELECTION_REQUIRED")
        return DataSufficiencyAssessment(
            assessment_id=assessment_id,
            intake_id=intake.intake_id,
            intake_revision=intake.revision,
            requirement_set_hash=rules_hash,
            requested_studies=[],
            blockers=blockers,
            readiness="NOT_CHECKED",
            created_at=datetime.now(timezone.utc),
        )

    item_by_key = {item.item_key: item for item in intake.items}
    rule_by_study = {item.study_type: item for item in requirement_sets}
    checks: list[DataSufficiencyCheck] = []
    summaries: list[StudySufficiencySummary] = []
    undefined_rules = False
    missing_required = False

    for study_type in requested:
        rule_set = rule_by_study.get(study_type)
        if rule_set is None:
            undefined_rules = True
            blockers.append(f"STUDY_REQUIREMENTS_NOT_DEFINED:{study_type}")
            summaries.append(
                StudySufficiencySummary(
                    study_type=study_type,
                    readiness="NOT_CHECKED",
                    required_total=0,
                    required_satisfied=0,
                    required_completeness=0.0,
                )
            )
            continue

        required_total = 0
        required_satisfied = 0
        study_missing = False
        for requirement in rule_set.requirements:
            intake_item = item_by_key.get(requirement.intake_item_key)
            if intake_item is None:
                raise ValueError(
                    f"UNKNOWN_INTAKE_ITEM:{requirement.intake_item_key}"
                )

            if intake_item.state == "PROVIDED":
                state = "SATISFIED"
            elif requirement.blocking:
                state = "MISSING"
            else:
                state = "NOT_CHECKED"

            if requirement.blocking:
                required_total += 1
                if state == "SATISFIED":
                    required_satisfied += 1
                else:
                    study_missing = True
                    missing_required = True
                    blockers.append(
                        f"DATA_REQUIRED:{study_type}:{requirement.requirement_key}"
                    )

            checks.append(
                DataSufficiencyCheck(
                    study_type=study_type,
                    requirement_key=requirement.requirement_key,
                    intake_item_key=requirement.intake_item_key,
                    blocking=requirement.blocking,
                    state=state,
                    source_reference=intake_item.source_reference,
                )
            )

        completeness = (
            required_satisfied / required_total
            if required_total
            else 1.0
        )
        summaries.append(
            StudySufficiencySummary(
                study_type=study_type,
                readiness="NEEDS_INFORMATION" if study_missing else "READY",
                required_total=required_total,
                required_satisfied=required_satisfied,
                required_completeness=completeness,
            )
        )

    blockers = list(dict.fromkeys(blockers))
    if undefined_rules:
        readiness = "NOT_CHECKED"
    elif intake.readiness == "NEEDS_INFORMATION" or missing_required:
        readiness = "NEEDS_INFORMATION"
    else:
        readiness = "READY_FOR_ORCHESTRATION"

    return DataSufficiencyAssessment(
        assessment_id=assessment_id,
        intake_id=intake.intake_id,
        intake_revision=intake.revision,
        requirement_set_hash=rules_hash,
        requested_studies=requested,
        study_summaries=summaries,
        checks=checks,
        blockers=blockers,
        readiness=readiness,
        created_at=datetime.now(timezone.utc),
    )
