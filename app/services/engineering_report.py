"""Deterministic EngineeringPackage -> Markdown report renderer.

The renderer performs no engineering calculations. It only presents canonical
package content and preserves NOT_CHECKED/blocker/limitation semantics.
"""
from __future__ import annotations

from typing import Any

from ..platform.evidence import canonical_json
from ..platform.package import EngineeringPackage


def _value_markdown(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return "~~~json\n" + canonical_json(value) + "\n~~~"
    if value is None:
        return "NOT_CHECKED"
    return str(value)


def engineering_package_markdown(
    package: EngineeringPackage | dict[str, Any],
) -> str:
    value = (
        package
        if isinstance(package, EngineeringPackage)
        else EngineeringPackage.model_validate(package)
    )
    value.safe()

    lines = [
        f"# Engineering Report — {value.project_id}",
        "",
        f"- Revision: {value.revision}",
        f"- Package status: **{value.status}**",
        f"- Software version: {value.software_version}",
        f"- Input SHA-256: {value.input_hash}",
        f"- Construction ready: **{str(value.construction_ready).lower()}**",
        "",
        "> This report is a deterministic presentation of the canonical "
        "EngineeringPackage. It performs no additional engineering calculations.",
        "",
    ]

    for section_id in sorted(value.sections):
        lines.extend([
            f"## {section_id}",
            "",
            _value_markdown(value.sections[section_id]),
            "",
        ])

    lines.extend(["## QA / Validation", ""])
    if value.qa:
        lines.append(_value_markdown(value.qa))
    else:
        lines.append("NOT_CHECKED")
    lines.append("")

    lines.extend(["## Blockers", ""])
    if value.blockers:
        lines.append(_value_markdown(value.blockers))
    else:
        lines.append("None recorded.")
    lines.append("")

    lines.extend(["## Limitations", ""])
    if value.limitations:
        for item in value.limitations:
            lines.append(f"- {item}")
    else:
        lines.append("None recorded.")
    lines.append("")

    lines.extend([
        "## Provenance",
        "",
        f"- Evidence records: {len(value.evidence)}",
        f"- Calculation-register records: {len(value.calculation_register)}",
        f"- Knowledge-graph nodes: {len(value.graph.nodes)}",
        f"- Topology components: {len(value.topology.components)}",
        "",
    ])
    return "\n".join(lines).rstrip() + "\n"
