"""Generate isolated PyNite S-G2 frame validation evidence.

Benchmark basis:
Daryl L. Logan, A First Course in the Finite Element Method,
4th edition, Problem 5.30, as also referenced by the curated PyNite 3.2.0
upstream test suite.

This script imports no Vida runtime modules.
"""
from __future__ import annotations

import importlib.metadata as metadata
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts" / "validation" / "SG2_PYNITE_FRAME_RESULT.json"


def relative_error(actual: float, expected: float) -> float:
    return abs(actual / expected - 1.0)


def main() -> None:
    from Pynite import FEModel3D

    frame = FEModel3D()

    # XY plane frame, units: kip and inch.
    frame.add_node("N1", 0.0, 0.0, 0.0)
    frame.add_node("N2", 0.0, 30.0 * 12.0, 0.0)
    frame.add_node("N3", 15.0 * 12.0, 40.0 * 12.0, 0.0)
    frame.add_node("N4", 35.0 * 12.0, 40.0 * 12.0, 0.0)
    frame.add_node("N5", 50.0 * 12.0, 30.0 * 12.0, 0.0)
    frame.add_node("N6", 50.0 * 12.0, 0.0, 0.0)

    frame.def_support("N1", True, True, True, True, True, True)
    frame.def_support("N6", True, True, True, True, True, True)

    # Same bounded benchmark properties as the curated upstream reference.
    frame.add_material(
        "BenchmarkMaterial",
        30000.0,
        250.0,
        0.5,
        490.0 / 1000.0 / 12.0**3,
    )
    frame.add_section(
        "BenchmarkSection",
        12.0,
        250.0,
        200.0,
        250.0,
    )

    frame.add_member("M1", "N1", "N2", "BenchmarkMaterial", "BenchmarkSection")
    frame.add_member("M2", "N2", "N3", "BenchmarkMaterial", "BenchmarkSection")
    frame.add_member("M3", "N3", "N4", "BenchmarkMaterial", "BenchmarkSection")
    frame.add_member("M4", "N4", "N5", "BenchmarkMaterial", "BenchmarkSection")
    frame.add_member("M5", "N5", "N6", "BenchmarkMaterial", "BenchmarkSection")

    frame.add_node_load("N3", "FY", -30.0)
    frame.add_node_load("N4", "FY", -30.0)

    frame.analyze()

    actual = {
        "N1": {
            "RxnFX_kip": float(frame.nodes["N1"].RxnFX["Combo 1"]),
            "RxnFY_kip": float(frame.nodes["N1"].RxnFY["Combo 1"]),
            "RxnMZ_kip_in": float(frame.nodes["N1"].RxnMZ["Combo 1"]),
        },
        "N6": {
            "RxnFX_kip": float(frame.nodes["N6"].RxnFX["Combo 1"]),
            "RxnFY_kip": float(frame.nodes["N6"].RxnFY["Combo 1"]),
            "RxnMZ_kip_in": float(frame.nodes["N6"].RxnMZ["Combo 1"]),
        },
    }

    benchmark = {
        "N1": {
            "RxnFX_kip": 11.6877,
            "RxnFY_kip": 30.0,
            "RxnMZ_kip_in": -1810.0745,
        },
        "N6": {
            "RxnFX_kip": -11.6877,
            "RxnFY_kip": 30.0,
            "RxnMZ_kip_in": 1810.0745,
        },
    }

    errors = {
        node: {
            key: relative_error(actual[node][key], benchmark[node][key])
            for key in benchmark[node]
        }
        for node in benchmark
    }

    max_relative_error = max(
        value
        for node in errors.values()
        for value in node.values()
    )

    force_balance_x = actual["N1"]["RxnFX_kip"] + actual["N6"]["RxnFX_kip"]
    force_balance_y = (
        actual["N1"]["RxnFY_kip"]
        + actual["N6"]["RxnFY_kip"]
        - 60.0
    )

    payload = {
        "case_id": "S-G2",
        "engine": "PyNiteFEA",
        "benchmark": {
            "reference": (
                "Daryl L. Logan, A First Course in the Finite Element Method, "
                "4th ed., Problem 5.30"
            ),
            "expected_reactions": benchmark,
            "acceptance_max_relative_error": 0.005,
        },
        "result": {
            "actual_reactions": actual,
            "relative_errors": errors,
            "max_relative_error": max_relative_error,
            "force_balance_x_kip": force_balance_x,
            "force_balance_y_kip": force_balance_y,
            "benchmark_within_tolerance": max_relative_error <= 0.005,
        },
        "runtime": {
            "pynitefea": metadata.version("PyNiteFEA"),
            "numpy": metadata.version("numpy"),
            "scipy": metadata.version("scipy"),
        },
        "provenance": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "script": "scripts/validation/validate_pynite_frame_sg2.py",
            "vida_runtime_imported": False,
            "curated_source_pack_commit": (
                "4afc9f1719c03de0e1e5879e4ac2ef0321d6c073"
            ),
        },
        "limitations": [
            "PyNite is used only as an isolated validation solver in S-G2.",
            "The benchmark validates this bounded linear-elastic frame case only.",
            "No code compliance, member capacity, connection design, buckling, seismic, wind-code or construction approval is claimed.",
            "Units are kip and inch exactly as defined by the benchmark fixture.",
        ],
    }

    if not payload["result"]["benchmark_within_tolerance"]:
        raise RuntimeError(
            "PYNITE_SG2_BENCHMARK_OUTSIDE_TOLERANCE:"
            + json.dumps(payload["result"], sort_keys=True)
        )

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print(f"S-G2 evidence written: {OUT}")
    print(f"S-G2 evidence exists: {OUT.exists()}")


if __name__ == "__main__":
    main()
