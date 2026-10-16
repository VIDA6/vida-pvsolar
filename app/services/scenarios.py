"""Composable Energy Intelligence scenarios preserving existing Vida lineage."""
from __future__ import annotations

from ..platform.foundations import Scenario
from ..platform.scenarios import EnergyScenarioDefinition, EnergyScenarioOverlay


_DIMENSIONS = (
    'demand',
    'weather',
    'hydro',
    'gas',
    'availability',
    'renewable',
    'storage',
    'grid',
)


def compose_energy_scenario(
    base: EnergyScenarioDefinition,
    *overlays: EnergyScenarioOverlay,
    scenario_id: str | None = None,
) -> EnergyScenarioDefinition:
    values = base.model_dump()
    assumptions = list(base.assumptions)
    custom = dict(base.custom_parameters)
    sources = [base.source]

    for overlay in overlays:
        for dimension in _DIMENSIONS:
            value = getattr(overlay, dimension)
            if value is not None:
                values[dimension] = value
        custom.update(overlay.custom_parameters)
        assumptions.extend(overlay.assumptions)
        sources.append(overlay.source)

    values['scenario_id'] = scenario_id or base.scenario_id
    values['custom_parameters'] = custom
    values['assumptions'] = assumptions
    values['source'] = ' | '.join(sources)
    return EnergyScenarioDefinition(**values)


def scenario_changed_inputs(
    base: EnergyScenarioDefinition,
    scenario: EnergyScenarioDefinition,
) -> list[str]:
    changed: list[str] = []
    for dimension in _DIMENSIONS:
        if getattr(base, dimension) != getattr(scenario, dimension):
            changed.append(f'energy_scenario.{dimension}')
    keys = sorted(
        set(base.custom_parameters) | set(scenario.custom_parameters)
    )
    for key in keys:
        if base.custom_parameters.get(key) != scenario.custom_parameters.get(key):
            changed.append(f'energy_scenario.custom.{key}')
    return changed


def to_foundation_scenario(
    base: EnergyScenarioDefinition,
    scenario: EnergyScenarioDefinition,
    *,
    method: str = 'typed_energy_scenario_overlay_v1',
    seed: int | None = None,
) -> Scenario:
    if base.base_revision_id != scenario.base_revision_id:
        raise ValueError('Scenario base_revision_id must remain stable for lineage conversion')
    return Scenario(
        scenario_id=scenario.scenario_id,
        base_revision_id=scenario.base_revision_id,
        changed_input_references=scenario_changed_inputs(base, scenario),
        method=method,
        seed=seed,
    )
