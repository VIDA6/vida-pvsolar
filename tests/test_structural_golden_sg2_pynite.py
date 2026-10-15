from __future__ import annotations

import json
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "artifacts" / "validation" / "SG2_PYNITE_FRAME_RESULT.json"


def _evidence() -> dict:
    assert EVIDENCE.exists(), (
        "S-G2 PyNite evidence missing. Run "
        "scripts/validation/validate_pynite_frame_sg2.py "
        "inside the isolated structural validation environment first."
    )
    return json.loads(EVIDENCE.read_text(encoding="utf-8"))


def test_s_g2_pynite_dependency_stays_out_of_main_runtime():
    main = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    validation = (
        ROOT / "requirements-structural-validation.txt"
    ).read_text(encoding="utf-8").lower()

    assert "pynitefea" not in main
    assert "pynite" not in main
    assert "pynitefea==3.2.0" in validation


def test_s_g2_validation_script_does_not_import_vida_runtime():
    script = (
        ROOT / "scripts" / "validation" / "validate_pynite_frame_sg2.py"
    ).read_text(encoding="utf-8")

    assert "from app." not in script
    assert "import app." not in script
    assert '"vida_runtime_imported": False' in script


def test_s_g2_evidence_is_pinned_independent_and_within_benchmark_tolerance():
    payload = _evidence()

    assert payload["case_id"] == "S-G2"
    assert payload["engine"] == "PyNiteFEA"
    assert payload["runtime"]["pynitefea"] == "3.2.0"
    assert payload["provenance"]["vida_runtime_imported"] is False
    assert payload["provenance"]["curated_source_pack_commit"] == (
        "4afc9f1719c03de0e1e5879e4ac2ef0321d6c073"
    )

    benchmark = payload["benchmark"]
    result = payload["result"]

    assert "Logan" in benchmark["reference"]
    assert benchmark["acceptance_max_relative_error"] == pytest.approx(0.005)
    assert result["benchmark_within_tolerance"] is True
    assert result["max_relative_error"] <= benchmark["acceptance_max_relative_error"]


@pytest.mark.parametrize(
    ("node", "field", "expected"),
    [
        ("N1", "RxnFX_kip", 11.6877),
        ("N1", "RxnFY_kip", 30.0),
        ("N1", "RxnMZ_kip_in", -1810.0745),
        ("N6", "RxnFX_kip", -11.6877),
        ("N6", "RxnFY_kip", 30.0),
        ("N6", "RxnMZ_kip_in", 1810.0745),
    ],
)
def test_s_g2_reactions_match_independent_published_benchmark(
    node,
    field,
    expected,
):
    payload = _evidence()
    actual = payload["result"]["actual_reactions"][node][field]

    assert actual == pytest.approx(expected, rel=0.005)


def test_s_g2_global_force_balance_closes():
    payload = _evidence()
    result = payload["result"]

    assert abs(result["force_balance_x_kip"]) < 1e-9
    assert abs(result["force_balance_y_kip"]) < 1e-9


def test_s_g2_scope_does_not_promote_capacity_or_code_compliance():
    payload = _evidence()
    limitations = " ".join(payload["limitations"]).lower()

    assert "code compliance" in limitations
    assert "member capacity" in limitations
    assert "construction approval" in limitations
