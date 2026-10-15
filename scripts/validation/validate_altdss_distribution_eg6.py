"""Generate independent AltDSS E-G6 validation evidence.

Run only inside the isolated validation environment.
This script does not import Vida runtime modules.
"""
from __future__ import annotations

import importlib.metadata as metadata
import json
import math
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "artifacts" / "validation" / "EG6_ALTDSS_RESULT.json"


def main() -> None:
    from altdss import altdss

    altdss.ClearAll()
    altdss("Set DefaultBaseFrequency=50")
    altdss(
        """
        New Circuit.eg6 basekv=20 pu=1.0 phases=3 bus1=sourcebus frequency=50
        Edit Vsource.source bus1=sourcebus phases=3 basekv=20 pu=1.0 angle=0 frequency=50 R1=0.0001 X1=0.0001 R0=0.0001 X0=0.0001
        New Line.eg6_line bus1=sourcebus bus2=loadbus phases=3 length=1 units=km r1=0.4 x1=0.08 r0=0.4 x0=0.08 c1=0 c0=0
        New Load.eg6_load bus1=loadbus phases=3 conn=wye kV=20 kW=100 kvar=20 model=1
        """
    )
    altdss.Settings.VoltageBases = [20.0]
    altdss("CalcV")
    altdss.Solution.Frequency = 50.0
    altdss.Solution.Solve()

    if not bool(altdss.Solution.Converged):
        raise RuntimeError("ALTDSS_EG6_NON_CONVERGED")

    source = altdss.Vsource["source"]
    source_bus = altdss.Bus["sourcebus"]
    print("E-G6 source diagnostics:")
    print(f"  solution_frequency_hz={float(altdss.Solution.Frequency)}")
    print(f"  source_enabled={bool(source.Enabled)}")
    print(f"  source_bus1={source.Bus1}")
    print(f"  source_bus2={source.Bus2}")
    print(f"  source_basekv_ll={float(source.BasekV)}")
    print(f"  source_pu={float(source.pu)}")
    print(f"  source_frequency_hz={float(source.Frequency)}")
    print(f"  source_r1_ohm={float(source.R1)}")
    print(f"  source_x1_ohm={float(source.X1)}")
    print(f"  source_kVBase_LN={float(source_bus.kVBase)}")
    print(f"  source_VMagAngle={[float(x) for x in source_bus.VMagAngle]}")
    print(f"  source_puVMagAngle={[float(x) for x in source_bus.puVMagAngle]}")
    print(f"  line_enabled={bool(altdss.Line['eg6_line'].Enabled)}")
    print(f"  load_enabled={bool(altdss.Load['eg6_load'].Enabled)}")

    bus = altdss.Bus["loadbus"]
    pu_mag_angle = bus.puVMagAngle
    if callable(pu_mag_angle):
        pu_mag_angle = pu_mag_angle()
    pu_pairs = [float(x) for x in pu_mag_angle]
    pu_magnitudes = pu_pairs[0::2]

    raw_vmag_angle = [float(x) for x in bus.VMagAngle]
    raw_v_magnitudes = raw_vmag_angle[0::2]
    kv_base_ln = float(bus.kVBase)

    print("E-G6 AltDSS diagnostics:")
    print(f"  bus={bus.Name}")
    print(f"  kVBase_LN={kv_base_ln}")
    print(f"  VMagAngle={raw_vmag_angle}")
    print(f"  puVMagAngle={pu_pairs}")

    if len(pu_magnitudes) != 3:
        raise RuntimeError("ALTDSS_EG6_EXPECTED_THREE_PHASE_BUS")
    if not all(math.isfinite(value) and value > 0 for value in pu_magnitudes):
        raise RuntimeError(
            "ALTDSS_EG6_INVALID_BUS_VOLTAGE:"
            f"kVBase_LN={kv_base_ln};"
            f"VMagAngle={raw_vmag_angle};"
            f"puVMagAngle={pu_pairs}"
        )

    line = altdss.Line["eg6_line"]
    losses_va = complex(line.Losses())
    total_power_kva = complex(altdss.TotalPower())

    payload = {
        "case_id": "E-G6",
        "engine": "AltDSS",
        "fixture": {
            "base_voltage_kv_ll": 20.0,
            "frequency_hz": 50.0,
            "line_length_km": 1.0,
            "line_r1_ohm_per_km": 0.4,
            "line_x1_ohm_per_km": 0.08,
            "line_c1_nf_per_km": 0.0,
            "load_p_kw": 100.0,
            "load_q_kvar": 20.0,
            "source_mvasc3": 1000000.0,
            "source_mvasc1": 1000000.0,
        },
        "result": {
            "converged": True,
            "iterations": int(altdss.Solution.Iterations),
            "loadbus_phase_pu": pu_magnitudes,
            "loadbus_mean_pu": sum(pu_magnitudes) / len(pu_magnitudes),
            "line_active_loss_kw": losses_va.real / 1000.0,
            "line_reactive_loss_kvar": losses_va.imag / 1000.0,
            "circuit_total_power_kw": total_power_kva.real,
            "circuit_total_power_kvar": total_power_kva.imag,
        },
        "runtime": {
            "python_package_altdss": metadata.version("altdss"),
            "python_package_dss_python": metadata.version("dss-python"),
            "python_package_dss_python_backend": metadata.version("dss-python-backend"),
        },
        "provenance": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "script": "scripts/validation/validate_altdss_distribution_eg6.py",
            "purpose": "Independent distribution power-flow cross-check only",
            "vida_runtime_imported": False,
        },
        "limitations": [
            "AltDSS is an independent validation engine, not the primary Vida runtime.",
            "The source is configured extremely stiff to approximate the ideal pandapower slack bus.",
            "Only the bounded balanced three-phase E-G6 fixture is validated.",
            "No short-circuit, protection, coordination or code-compliance claim is made.",
        ],
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    print(f"E-G6 evidence written: {OUT}")
    print(f"E-G6 evidence exists: {OUT.exists()}")


if __name__ == "__main__":
    main()
