"""Isolated pandapipes runtime adapter for Vida gas-network models.

pandapipes 0.15.0 requires pandapower 3.3.3 while Vida's electrical-grid
runtime is validated on pandapower 3.5.5. The gas solver therefore executes in
its own project-local interpreter and communicates through JSON only.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
from typing import Any, Literal

from pydantic import Field

from ..platform.gas import (
    GasCompressorResult,
    GasJunctionResult,
    GasNetworkStudyRequest,
    GasNetworkStudyResult,
    GasPipeResult,
)
from ..platform.models import Model


class GasSolverError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


class PandapipesPayload(Model):
    adapter: Literal["pandapipes"] = "pandapipes"
    adapter_version: Literal["isolated_runtime_v1"] = "isolated_runtime_v1"
    source_license: Literal["BSD-3-Clause"] = "BSD-3-Clause"
    executable: bool = True
    network_id: str
    fluid: str
    junction_records: list[dict[str, Any]]
    pipe_records: list[dict[str, Any]]
    source_records: list[dict[str, Any]]
    sink_records: list[dict[str, Any]]
    compressor_records: list[dict[str, Any]]
    external_grid_records: list[dict[str, Any]]
    run_options: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _isolated_python() -> Path:
    override = os.getenv("VIDA_PANDAPIPES_PYTHON")
    if override:
        return Path(override)
    root = _project_root()
    windows = root / ".venv-pandapipes" / "Scripts" / "python.exe"
    if windows.exists():
        return windows
    return root / ".venv-pandapipes" / "bin" / "python"


def pandapipes_dependency_available() -> bool:
    python = _isolated_python()
    if not python.is_file():
        return False
    try:
        probe = subprocess.run(
            [str(python), "-c", "import sys; print(sys.executable)"],
            text=True,
            capture_output=True,
            timeout=5,
            cwd=str(_project_root()),
            env={**os.environ, "PYTHONNOUSERSITE": "1"},
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return probe.returncode == 0 and bool(probe.stdout.strip())


def build_pandapipes_payload(request: GasNetworkStudyRequest) -> PandapipesPayload:
    net = request.network
    warnings: list[str] = []
    if not pandapipes_dependency_available():
        warnings.append("PANDAPIPES_ISOLATED_RUNTIME_UNAVAILABLE")
    return PandapipesPayload(
        network_id=net.network_id,
        fluid=net.fluid,
        junction_records=[
            {
                "junction_id": j.junction_id,
                "pn_bar": float(j.nominal_pressure_bar),
                "tfluid_k": float(j.temperature_k),
                "height_m": float(j.height_m),
            }
            for j in net.junctions
        ],
        pipe_records=[
            {
                "pipe_id": p.pipe_id,
                "from_junction": p.from_junction,
                "to_junction": p.to_junction,
                "length_km": float(p.length_km),
                "inner_diameter_mm": float(p.inner_diameter_mm),
                "roughness_mm": float(p.roughness_mm),
                "in_service": p.in_service,
            }
            for p in net.pipes
        ],
        source_records=[
            {
                "source_id": s.source_id,
                "junction_id": s.junction_id,
                "mdot_kg_per_s": float(s.mass_flow_kg_s),
                "in_service": s.in_service,
            }
            for s in net.sources
        ],
        sink_records=[
            {
                "sink_id": s.sink_id,
                "junction_id": s.junction_id,
                "mdot_kg_per_s": float(s.mass_flow_kg_s),
                "in_service": s.in_service,
            }
            for s in net.sinks
        ],
        compressor_records=[
            {
                "compressor_id": c.compressor_id,
                "from_junction": c.from_junction,
                "to_junction": c.to_junction,
                "pressure_ratio": float(c.pressure_ratio),
                "in_service": c.in_service,
            }
            for c in net.compressors
        ],
        external_grid_records=[
            {
                "external_grid_id": e.external_grid_id,
                "junction_id": e.junction_id,
                "p_bar": float(e.pressure_bar),
                "t_k": float(e.temperature_k),
            }
            for e in net.external_grids
        ],
        run_options={"mode": request.mode.lower()},
        warnings=warnings,
        limitations=[
            "pandapipes executes in an isolated runtime because its required "
            "pandapower version differs from Vida's electrical-grid runtime.",
            "Gas energy availability and hydraulic gas-network deliverability are separate concepts.",
            "A converged operating point does not establish maximum network deliverability.",
            "No gas composition beyond the selected pandapipes library fluid, linepack dynamics, "
            "transient flow, compressor fuel consumption or gas-market model is inferred.",
            "GasModels.jl remains validation/reference only.",
        ],
    )


def _reachable_boundary_problem(request: GasNetworkStudyRequest) -> list[str]:
    net = request.network
    adjacency: dict[str, set[str]] = {j.junction_id: set() for j in net.junctions}
    for pipe in net.pipes:
        if pipe.in_service:
            adjacency[pipe.from_junction].add(pipe.to_junction)
            adjacency[pipe.to_junction].add(pipe.from_junction)
    for comp in net.compressors:
        if comp.in_service:
            adjacency[comp.from_junction].add(comp.to_junction)
            adjacency[comp.to_junction].add(comp.from_junction)

    boundary = {x.junction_id for x in net.external_grids}
    reachable = set(boundary)
    stack = list(boundary)
    while stack:
        node = stack.pop()
        for nxt in adjacency[node]:
            if nxt not in reachable:
                reachable.add(nxt)
                stack.append(nxt)

    blocked: list[str] = []
    for sink in net.sinks:
        if sink.in_service and sink.mass_flow_kg_s > 0 and sink.junction_id not in reachable:
            blocked.append(f"SINK:{sink.sink_id}")
    for source in net.sources:
        if source.in_service and source.mass_flow_kg_s > 0 and source.junction_id not in reachable:
            blocked.append(f"SOURCE:{source.source_id}")
    return blocked


def _failure_result(
    request: GasNetworkStudyRequest,
    status: str,
    warning: str,
    solver_version: str | None = None,
) -> GasNetworkStudyResult:
    return GasNetworkStudyResult(
        study_id=request.study_id,
        solver="pandapipes",
        solver_version=solver_version,
        status=status,
        converged=False,
        junctions=[],
        pipes=[],
        compressors=[],
        source=request.network.source,
        warnings=[warning],
        limitations=[
            "No partial hydraulic results are returned for an invalid or failed study.",
            "Gas energy availability is not inferred from hydraulic solver status.",
        ],
    )


def _invoke_worker(payload: PandapipesPayload) -> dict[str, Any]:
    python = _isolated_python()
    if not pandapipes_dependency_available():
        raise RuntimeError("PANDAPIPES_ISOLATED_RUNTIME_UNAVAILABLE")
    worker = Path(__file__).with_name("pandapipes_worker.py")
    env = os.environ.copy()
    env["PYTHONNOUSERSITE"] = "1"
    proc = subprocess.run(
        [str(python), str(worker)],
        input=json.dumps(payload.model_dump(mode="json"), allow_nan=False),
        text=True,
        capture_output=True,
        timeout=60,
        cwd=str(_project_root()),
        env=env,
        check=False,
    )
    stdout = proc.stdout.strip()
    if not stdout:
        raise GasSolverError(
            "PANDAPIPES_WORKER_NO_OUTPUT",
            proc.stderr.strip() or f"exit_code={proc.returncode}",
        )
    try:
        response = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise GasSolverError(
            "PANDAPIPES_WORKER_INVALID_JSON",
            stdout[-1000:],
        ) from exc
    if not response.get("ok"):
        message = str(response.get("error", "unknown worker failure"))
        if "UNSUPPORTED_PANDAPIPES_FLUID" in message:
            raise GasSolverError("OUT_OF_DOMAIN", message)
        if "PANDAPIPES_MODE_NOT_VALIDATED" in message:
            raise GasSolverError("MODE_NOT_VALIDATED", message)
        raise GasSolverError("SOLVER_FAILED", message)
    return response["result"]


def run_pandapipes_pipeflow(
    request: GasNetworkStudyRequest,
) -> GasNetworkStudyResult:
    if request.mode != "HYDRAULICS":
        return _failure_result(
            request,
            "MODE_NOT_VALIDATED",
            f"PANDAPIPES_MODE_NOT_VALIDATED:{request.mode}",
        )

    blocked = _reachable_boundary_problem(request)
    if blocked:
        return _failure_result(
            request,
            "INVALID_TOPOLOGY",
            "UNSUPPLIED_GAS_ELEMENTS:" + ",".join(sorted(blocked)),
        )

    payload = build_pandapipes_payload(request)
    raw = _invoke_worker(payload)
    if not bool(raw.get("converged")):
        return _failure_result(
            request,
            "NON_CONVERGED",
            "PANDAPIPES_NON_CONVERGED",
            raw.get("solver_version"),
        )

    junctions = [GasJunctionResult(**item) for item in raw.get("junctions", [])]
    pipes = [GasPipeResult(**item) for item in raw.get("pipes", [])]
    compressors = [
        GasCompressorResult(**item)
        for item in raw.get("compressors", [])
    ]

    requested_sink = sum(
        float(s.mass_flow_kg_s)
        for s in request.network.sinks
        if s.in_service
    )
    solved_sink = sum(
        max(0.0, float(x.get("mass_flow_kg_s") or 0.0))
        for x in raw.get("sinks", [])
    )
    explicit_source = sum(
        max(0.0, float(x.get("mass_flow_kg_s") or 0.0))
        for x in raw.get("sources", [])
    )
    ext_values = [
        float(x.get("mass_flow_kg_s") or 0.0)
        for x in raw.get("external_grids", [])
    ]
    external_supply = sum(max(0.0, -x) for x in ext_values)
    external_withdrawal = sum(max(0.0, x) for x in ext_values)
    residual = (
        external_supply
        + explicit_source
        - solved_sink
        - external_withdrawal
    )
    scale = max(
        1.0,
        external_supply + explicit_source,
        solved_sink + external_withdrawal,
    )
    warnings: list[str] = []
    if abs(residual) > 1e-8 * scale:
        warnings.append("GAS_MASS_BALANCE_RESIDUAL_EXCEEDS_TOLERANCE")

    return GasNetworkStudyResult(
        study_id=request.study_id,
        solver="pandapipes",
        solver_version=raw.get("solver_version"),
        status="CONVERGED",
        converged=True,
        junctions=junctions,
        pipes=pipes,
        compressors=compressors,
        requested_sink_mass_flow_kg_s=requested_sink,
        solved_sink_mass_flow_kg_s=solved_sink,
        explicit_source_mass_flow_kg_s=explicit_source,
        external_grid_supply_mass_flow_kg_s=external_supply,
        external_grid_withdrawal_mass_flow_kg_s=external_withdrawal,
        mass_balance_residual_kg_s=residual,
        source=request.network.source,
        warnings=warnings,
        limitations=payload.limitations + [
            "solved_sink_mass_flow_kg_s reports the requested fixed-sink operating point "
            "when converged; it is not a computed maximum deliverability limit."
        ],
    )
