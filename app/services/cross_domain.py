"""Ground-mounted PV cross-domain golden orchestration.

This module only composes already bounded Vida calculations. It does not add
new design-code coefficients, soil properties, protection devices, or approvals.
"""
from __future__ import annotations

from ..platform.cross_domain import (
    CrossDomainBOQRow,
    GroundMountCrossDomainRequest,
    GroundMountCrossDomainResult,
)
from ..platform.civil import FootingBearingRequest
from ..platform.diagram import Diagram, DiagramEdge, DiagramMetadata, DiagramNode
from ..platform.package import boq as electrical_boq
from ..platform.reproducibility import sha256_structured
from ..platform.structural import PVTableUpliftRequest
from .civil import footing_bearing_screen
from .meteorology import air_density
from .structural import pv_table_uniform_uplift


def _flow_diagram(
    req: GroundMountCrossDomainRequest,
    *,
    input_hash: str,
) -> Diagram:
    nodes = [
        DiagramNode(
            node_id="cross.weather",
            type="WEATHER_STATION",
            label="Weather Provenance",
            engineering_reference=req.weather_provenance.provenance_id,
            metadata={
                "provider": req.weather_provenance.provider,
                "dataset": req.weather_provenance.dataset,
                "dataset_version": req.weather_provenance.dataset_version,
            },
        ),
        DiagramNode(
            node_id="cross.air_density",
            type="GENERIC",
            label="Air Density",
            engineering_reference=f"CrossDomain:{req.project_id}:air-density",
        ),
        DiagramNode(
            node_id="cross.wind_pressure",
            type="GENERIC",
            label="Wind Pressure",
            engineering_reference=req.uplift_pressure_coefficient_reference,
        ),
        DiagramNode(
            node_id="cross.structure",
            type="PV_ARRAY",
            label="PV Table Uplift",
            engineering_reference=f"CrossDomain:{req.project_id}:table-uplift",
        ),
        DiagramNode(
            node_id="cross.foundation",
            type="GENERIC",
            label="Foundation Screening",
            engineering_reference=req.foundation_reference,
        ),
        DiagramNode(
            node_id="cross.boq",
            type="GENERIC",
            label="BOQ",
            engineering_reference=req.topology_reference,
        ),
        DiagramNode(
            node_id="cross.report",
            type="GENERIC",
            label="Engineering Report",
            engineering_reference=f"CrossDomain:{req.project_id}:report",
        ),
    ]
    edges = [
        DiagramEdge(
            edge_id="cross.edge.01",
            from_node="cross.weather",
            to_node="cross.air_density",
            type="DATA_FLOW",
            direction="FORWARD",
            engineering_reference=req.weather_provenance.provenance_id,
        ),
        DiagramEdge(
            edge_id="cross.edge.02",
            from_node="cross.air_density",
            to_node="cross.wind_pressure",
            type="DATA_FLOW",
            direction="FORWARD",
            engineering_reference=req.design_wind_speed_reference,
        ),
        DiagramEdge(
            edge_id="cross.edge.03",
            from_node="cross.wind_pressure",
            to_node="cross.structure",
            type="WORKFLOW",
            direction="FORWARD",
            engineering_reference=req.uplift_pressure_coefficient_reference,
        ),
        DiagramEdge(
            edge_id="cross.edge.04",
            from_node="cross.structure",
            to_node="cross.foundation",
            type="WORKFLOW",
            direction="FORWARD",
            engineering_reference=f"CrossDomain:{req.project_id}:support-reactions",
        ),
        DiagramEdge(
            edge_id="cross.edge.05",
            from_node="cross.foundation",
            to_node="cross.boq",
            type="WORKFLOW",
            direction="FORWARD",
            engineering_reference=req.foundation_reference,
        ),
        DiagramEdge(
            edge_id="cross.edge.06",
            from_node="cross.boq",
            to_node="cross.report",
            type="WORKFLOW",
            direction="FORWARD",
            engineering_reference=req.topology_reference,
        ),
    ]
    return Diagram(
        diagram_id=f"diagram.cross-domain.{req.project_id}.r{req.revision}",
        type="GENERIC_ENGINEERING_FLOW",
        title=f"Cross-Domain Engineering Flow — {req.project_id}",
        metadata=DiagramMetadata(
            source_type="GroundMountCrossDomainRequest",
            source_reference=f"input-sha256:{input_hash}",
            source_revision=req.revision,
            limitations=[
                "Golden-validation flow only; not a construction approval.",
                "Wind-speed and pressure coefficient are explicit inputs with references.",
                "Foundation screening is limited to bounded gross bearing pressure.",
                "Electrical BOQ comes only from explicit canonical topology cable lengths.",
            ],
        ),
        nodes=nodes,
        edges=edges,
    )


def _report(
    req: GroundMountCrossDomainRequest,
    *,
    state: str,
    input_hash: str,
    density_kg_m3: float,
    velocity_pressure_pa: float,
    uplift_pressure_pa: float,
    total_uplift_n: float,
    left_reaction_n: float,
    right_reaction_n: float,
    net_left_n: float,
    net_right_n: float,
    left_status: str,
    right_status: str,
    boq_rows: list[CrossDomainBOQRow],
    blockers: list[str],
    warnings: list[str],
) -> str:
    lines = [
        f"# Cross-Domain Golden Report — {req.project_id}",
        "",
        f"- Revision: {req.revision}",
        f"- State: **{state}**",
        f"- Input SHA-256: {input_hash}",
        "- Construction ready: **false**",
        "",
        "## Weather / Wind",
        "",
        f"- Weather provenance: {req.weather_provenance.provenance_id}",
        f"- Provider: {req.weather_provenance.provider}",
        f"- Dataset: {req.weather_provenance.dataset} {req.weather_provenance.dataset_version}",
        f"- Air density: {density_kg_m3:.9f} kg/m3",
        f"- Design wind speed: {req.design_wind_speed_m_s:.6f} m/s",
        f"- Velocity pressure: {velocity_pressure_pa:.6f} Pa",
        f"- Uplift pressure coefficient: {req.uplift_pressure_coefficient:.6f}",
        f"- Uplift pressure: {uplift_pressure_pa:.6f} Pa",
        "",
        "## Structure",
        "",
        f"- Table count: {req.table_count}",
        f"- Uplift per table: {total_uplift_n:.6f} N",
        f"- Left support uplift demand: {left_reaction_n:.6f} N",
        f"- Right support uplift demand: {right_reaction_n:.6f} N",
        "",
        "## Foundation screening",
        "",
        f"- Net left compression: {net_left_n:.6f} N",
        f"- Net right compression: {net_right_n:.6f} N",
        f"- Left footing status: **{left_status}**",
        f"- Right footing status: **{right_status}**",
        "",
        "## BOQ",
        "",
    ]
    for row in boq_rows:
        lines.append(
            f"- {row.instance_id}: {row.quantity:g} {row.unit} "
            f"({row.category}; source={row.source_reference})"
        )
    lines.extend(["", "## Blockers", ""])
    lines.extend([f"- {item}" for item in blockers] or ["- None"])
    lines.extend(["", "## Warnings", ""])
    lines.extend([f"- {item}" for item in warnings] or ["- None"])
    lines.extend([
        "",
        "## Limitations",
        "",
        "- Golden-validation chain only.",
        "- No structural-code coefficient, geotechnical property, protection setting, manufacturer value, or approval is inferred.",
        "- Uplift support reactions are statics demands, not connection capacities.",
        "- Bearing screening does not establish settlement, uplift anchorage, or construction suitability.",
        "",
    ])
    return "\n".join(lines)


def run_ground_mount_cross_domain_golden(
    req: GroundMountCrossDomainRequest,
) -> GroundMountCrossDomainResult:
    input_hash = sha256_structured(req)
    blockers: list[str] = []
    warnings: list[str] = []

    density = air_density(req.air_density_input)
    velocity_pressure = (
        0.5
        * density.density_kg_m3
        * req.design_wind_speed_m_s**2
    )
    uplift_pressure = velocity_pressure * req.uplift_pressure_coefficient

    uplift = pv_table_uniform_uplift(
        PVTableUpliftRequest(
            calculation_id=f"{req.project_id}.cross.uplift",
            table_width_m=req.table_width_m,
            table_length_m=req.table_length_m,
            uplift_pressure_pa=uplift_pressure,
            left_support_x_m=req.left_support_x_m,
            right_support_x_m=req.right_support_x_m,
            source_reference_ids=[
                req.weather_provenance.provenance_id,
                req.design_wind_speed_reference,
                req.uplift_pressure_coefficient_reference,
            ],
        )
    )

    net_left = req.dead_weight_per_support_n - uplift.left_support_uplift_demand_n
    net_right = req.dead_weight_per_support_n - uplift.right_support_uplift_demand_n

    left_foundation = None
    right_foundation = None
    if net_left <= 0 or net_right <= 0:
        blockers.append(
            "FOUNDATION_UPLIFT_MODEL_REQUIRED:"
            "UPLIFT_REACTION_EXCEEDS_OR_EQUALS_DEAD_WEIGHT"
        )
    else:
        left_foundation = footing_bearing_screen(
            FootingBearingRequest(
                calculation_id=f"{req.project_id}.cross.foundation.left",
                vertical_load_n=net_left,
                footing_width_m=req.footing_width_m,
                footing_length_m=req.footing_length_m,
                allowable_bearing_pressure_pa=req.allowable_bearing_pressure_pa,
                design_basis=req.foundation_design_basis,
                source_reference_ids=[
                    req.foundation_reference,
                    req.dead_weight_reference,
                    f"{req.project_id}.cross.uplift",
                ],
            )
        )
        right_foundation = footing_bearing_screen(
            FootingBearingRequest(
                calculation_id=f"{req.project_id}.cross.foundation.right",
                vertical_load_n=net_right,
                footing_width_m=req.footing_width_m,
                footing_length_m=req.footing_length_m,
                allowable_bearing_pressure_pa=req.allowable_bearing_pressure_pa,
                design_basis=req.foundation_design_basis,
                source_reference_ids=[
                    req.foundation_reference,
                    req.dead_weight_reference,
                    f"{req.project_id}.cross.uplift",
                ],
            )
        )
        if left_foundation.status == "NOT_CHECKED" or right_foundation.status == "NOT_CHECKED":
            warnings.append("FOUNDATION_BEARING_NOT_CHECKED")
        if left_foundation.status == "FAIL" or right_foundation.status == "FAIL":
            blockers.append("FOUNDATION_BEARING_SCREEN_FAILED")

    boq_rows = [
        CrossDomainBOQRow(
            instance_id="foundation.left",
            category="FOUNDATION",
            quantity=float(req.table_count),
            unit="each",
            source_reference=req.foundation_reference,
        ),
        CrossDomainBOQRow(
            instance_id="foundation.right",
            category="FOUNDATION",
            quantity=float(req.table_count),
            unit="each",
            source_reference=req.foundation_reference,
        ),
        CrossDomainBOQRow(
            instance_id="pv.table",
            category="STRUCTURE",
            quantity=float(req.table_count),
            unit="each",
            source_reference=f"{req.project_id}.cross.uplift",
        ),
    ]
    for row in electrical_boq(req.topology):
        boq_rows.append(
            CrossDomainBOQRow(
                instance_id=row["instance_id"],
                category="ELECTRICAL",
                quantity=float(row["quantity"]),
                unit="m",
                source_reference=req.topology_reference,
            )
        )
    boq_rows = sorted(boq_rows, key=lambda row: row.instance_id)

    if blockers:
        state = "BLOCKED"
    elif warnings:
        state = "PARTIAL"
    else:
        state = "GOLDEN_COMPLETE"

    diagram = _flow_diagram(req, input_hash=input_hash)

    left_status = left_foundation.status if left_foundation is not None else "NOT_CHECKED"
    right_status = right_foundation.status if right_foundation is not None else "NOT_CHECKED"

    report = _report(
        req,
        state=state,
        input_hash=input_hash,
        density_kg_m3=density.density_kg_m3,
        velocity_pressure_pa=velocity_pressure,
        uplift_pressure_pa=uplift_pressure,
        total_uplift_n=uplift.total_uplift_n,
        left_reaction_n=uplift.left_support_uplift_demand_n,
        right_reaction_n=uplift.right_support_uplift_demand_n,
        net_left_n=net_left,
        net_right_n=net_right,
        left_status=left_status,
        right_status=right_status,
        boq_rows=boq_rows,
        blockers=blockers,
        warnings=warnings,
    )

    refs = sorted({
        req.weather_provenance.provenance_id,
        req.design_wind_speed_reference,
        req.uplift_pressure_coefficient_reference,
        req.dead_weight_reference,
        req.foundation_reference,
        req.topology_reference,
    })

    return GroundMountCrossDomainResult(
        project_id=req.project_id,
        revision=req.revision,
        input_hash=input_hash,
        state=state,
        blockers=blockers,
        warnings=warnings,
        air_density=density,
        velocity_pressure_pa=velocity_pressure,
        uplift_pressure_pa=uplift_pressure,
        table_uplift=uplift,
        net_left_support_compression_n=net_left,
        net_right_support_compression_n=net_right,
        left_foundation=left_foundation,
        right_foundation=right_foundation,
        boq=boq_rows,
        engineering_flow_diagram=diagram,
        report_markdown=report,
        source_references=refs,
    )
