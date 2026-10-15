"""Isolated pandapipes JSON worker.

This module is executed by the dedicated .venv-pandapipes interpreter. It uses
only JSON over stdin/stdout so pandapipes/pandapower dependency constraints do
not contaminate the main Vida runtime.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import sys
import traceback

# When this file is executed directly, Python prepends app/adapters to
# sys.path. That directory also contains Vida's pandapipes.py adapter, which
# would shadow the external pandapipes package. Remove only this script
# directory before importing the isolated solver package.
_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path = [
    entry
    for entry in sys.path
    if Path(entry or ".").resolve() != _SCRIPT_DIR
]

import pandapipes as ppipes


SUPPORTED_FLUIDS = {
    "hgas",
    "lgas",
    "hydrogen",
    "methane",
    "water",
    "biomethane_pure",
    "biomethane_treated",
    "air",
}


def finite_or_none(value):
    try:
        x = float(value)
    except Exception:
        return None
    return x if math.isfinite(x) else None


def records(frame):
    if frame is None or frame.empty:
        return []
    return [
        {str(k): finite_or_none(v) if not isinstance(v, str) else v for k, v in row.items()}
        for row in frame.to_dict(orient="records")
    ]


def solve(payload):
    fluid = str(payload["fluid"]).strip().lower()
    if fluid not in SUPPORTED_FLUIDS:
        raise ValueError(
            "UNSUPPORTED_PANDAPIPES_FLUID:"
            + fluid
            + "; supported="
            + ",".join(sorted(SUPPORTED_FLUIDS))
        )
    if payload["run_options"].get("mode") != "hydraulics":
        raise ValueError("PANDAPIPES_MODE_NOT_VALIDATED")

    net = ppipes.create_empty_network(name=payload.get("network_id", "vida_gas"))
    ppipes.create_fluid_from_lib(net, fluid)

    junction_map = {}
    for item in payload["junction_records"]:
        idx = ppipes.create_junction(
            net,
            pn_bar=float(item["pn_bar"]),
            tfluid_k=float(item["tfluid_k"]),
            height_m=float(item.get("height_m", 0.0)),
            name=item["junction_id"],
        )
        junction_map[item["junction_id"]] = int(idx)

    pipe_map = {}
    for item in payload["pipe_records"]:
        idx = ppipes.create_pipe_from_parameters(
            net,
            junction_map[item["from_junction"]],
            junction_map[item["to_junction"]],
            length_km=float(item["length_km"]),
            inner_diameter_mm=float(item["inner_diameter_mm"]),
            k_mm=float(item["roughness_mm"]),
            name=item["pipe_id"],
            in_service=bool(item.get("in_service", True)),
        )
        pipe_map[item["pipe_id"]] = int(idx)

    source_map = {}
    for item in payload["source_records"]:
        idx = ppipes.create_source(
            net,
            junction_map[item["junction_id"]],
            mdot_kg_per_s=float(item["mdot_kg_per_s"]),
            name=item["source_id"],
            in_service=bool(item.get("in_service", True)),
        )
        source_map[item["source_id"]] = int(idx)

    sink_map = {}
    for item in payload["sink_records"]:
        idx = ppipes.create_sink(
            net,
            junction_map[item["junction_id"]],
            mdot_kg_per_s=float(item["mdot_kg_per_s"]),
            name=item["sink_id"],
            in_service=bool(item.get("in_service", True)),
        )
        sink_map[item["sink_id"]] = int(idx)

    compressor_map = {}
    for item in payload["compressor_records"]:
        idx = ppipes.create_compressor(
            net,
            junction_map[item["from_junction"]],
            junction_map[item["to_junction"]],
            pressure_ratio=float(item["pressure_ratio"]),
            name=item["compressor_id"],
            in_service=bool(item.get("in_service", True)),
        )
        compressor_map[item["compressor_id"]] = int(idx)

    ext_grid_map = {}
    for item in payload["external_grid_records"]:
        idx = ppipes.create_ext_grid(
            net,
            junction_map[item["junction_id"]],
            p_bar=float(item["p_bar"]),
            t_k=float(item["t_k"]),
            name=item["external_grid_id"],
        )
        ext_grid_map[item["external_grid_id"]] = int(idx)

    ppipes.pipeflow(net, mode="hydraulics")
    converged = bool(getattr(net, "converged", False))

    result = {
        "solver": "pandapipes",
        "solver_version": getattr(ppipes, "__version__", None),
        "converged": converged,
        "junctions": [],
        "pipes": [],
        "compressors": [],
        "sources": [],
        "sinks": [],
        "external_grids": [],
    }

    for name, idx in junction_map.items():
        row = net.res_junction.loc[idx]
        result["junctions"].append(
            {
                "junction_id": name,
                "pressure_bar": finite_or_none(row.get("p_bar")),
                "temperature_k": finite_or_none(row.get("t_k")),
            }
        )

    for name, idx in pipe_map.items():
        row = net.res_pipe.loc[idx]
        result["pipes"].append(
            {
                "pipe_id": name,
                "mass_flow_kg_s": finite_or_none(row.get("mdot_from_kg_per_s")),
                "velocity_m_s": finite_or_none(row.get("v_mean_m_per_s")),
                "p_from_bar": finite_or_none(row.get("p_from_bar")),
                "p_to_bar": finite_or_none(row.get("p_to_bar")),
                "pressure_drop_bar": finite_or_none(row.get("dp_friction_loss_bar")),
            }
        )

    if hasattr(net, "res_compressor"):
        for name, idx in compressor_map.items():
            row = net.res_compressor.loc[idx]
            result["compressors"].append(
                {
                    "compressor_id": name,
                    "mass_flow_kg_s": finite_or_none(row.get("mdot_from_kg_per_s")),
                    "p_from_bar": finite_or_none(row.get("p_from_bar")),
                    "p_to_bar": finite_or_none(row.get("p_to_bar")),
                    "delta_p_bar": finite_or_none(row.get("deltap_bar")),
                    "power_mw": finite_or_none(row.get("compr_power_mw")),
                }
            )

    if hasattr(net, "res_source"):
        for name, idx in source_map.items():
            row = net.res_source.loc[idx]
            result["sources"].append(
                {"source_id": name, "mass_flow_kg_s": finite_or_none(row.get("mdot_kg_per_s"))}
            )

    if hasattr(net, "res_sink"):
        for name, idx in sink_map.items():
            row = net.res_sink.loc[idx]
            result["sinks"].append(
                {"sink_id": name, "mass_flow_kg_s": finite_or_none(row.get("mdot_kg_per_s"))}
            )

    if hasattr(net, "res_ext_grid"):
        for name, idx in ext_grid_map.items():
            row = net.res_ext_grid.loc[idx]
            result["external_grids"].append(
                {
                    "external_grid_id": name,
                    "mass_flow_kg_s": finite_or_none(row.get("mdot_kg_per_s")),
                }
            )

    return result


def main():
    try:
        payload = json.load(sys.stdin)
        result = solve(payload)
        json.dump({"ok": True, "result": result}, sys.stdout, allow_nan=False)
        return 0
    except Exception as exc:
        json.dump(
            {
                "ok": False,
                "error_type": exc.__class__.__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(limit=6),
            },
            sys.stdout,
            allow_nan=False,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
