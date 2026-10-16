from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.platform.engineering_change_intelligence import (
    EngineeringChangeAction,
    EngineeringChangeAssessment,
    EngineeringChangeProvenance,
)


HASH_A = "a" * 64
HASH_B = "b" * 64
HASH_C = "c" * 64
HASH_D = "d" * 64
HASH_E = "e" * 64


def _provenance() -> EngineeringChangeProvenance:
    return EngineeringChangeProvenance(
        source_diff_hash=HASH_A,
        before_revision=1,
        after_revision=2,
        before_hash=HASH_B,
        after_hash=HASH_C,
        before_semantic_hash=HASH_D,
        after_semantic_hash=HASH_E,
        changed_subject_ids=[],
    )


def test_d1_contract_reuses_existing_required_action_vocabulary():
    action = EngineeringChangeAction(
        action="RECALCULATE",
        target_id="calc.energy",
        reason_code="DEPENDENT_CALCULATION_STALE",
        source_subject_ids=["INV-01"],
        rule_id="change-control.node-type-action",
    )
    assert action.action == "RECALCULATE"

    with pytest.raises(ValidationError):
        EngineeringChangeAction(
            action="CHECK_COMPLIANCE",
            target_id="req.grid",
            reason_code="REVIEW_COMPLIANCE",
            source_subject_ids=["REQ-01"],
            rule_id="part-d.compliance-review",
        )


def test_d1_contract_no_material_state_is_strict():
    assessment = EngineeringChangeAssessment(
        assessment_id="change-intel.none",
        state="NO_MATERIAL_CHANGE",
        significance="NON_MATERIAL",
        summary="Part C reported no semantic engineering changes.",
        provenance=_provenance(),
    )
    assert assessment.state == "NO_MATERIAL_CHANGE"
    assert assessment.confidence == "UNKNOWN"

    with pytest.raises(
        ValidationError,
        match="NO_MATERIAL_CHANGE_CANNOT_CARRY_ENGINEERING_ACTIONS",
    ):
        EngineeringChangeAssessment(
            assessment_id="change-intel.bad",
            state="NO_MATERIAL_CHANGE",
            significance="NON_MATERIAL",
            summary="Part C reported no semantic engineering changes.",
            provenance=_provenance(),
            review_required=True,
        )


def test_d1_contract_unresolved_requires_explicit_unknown():
    with pytest.raises(
        ValidationError,
        match="UNRESOLVED_CHANGE_REQUIRES_UNKNOWN_REASON",
    ):
        EngineeringChangeAssessment(
            assessment_id="change-intel.unresolved",
            state="UNRESOLVED",
            summary="Change significance is unresolved.",
            provenance=_provenance(),
        )
