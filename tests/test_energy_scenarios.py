import pytest

from app.platform.scenarios import (
    EnergyScenarioDefinition,
    EnergyScenarioOverlay,
)
from app.services.scenarios import (
    compose_energy_scenario,
    scenario_changed_inputs,
    to_foundation_scenario,
)


def base():
    return EnergyScenarioDefinition(
        scenario_id='base',
        base_revision_id='rev1',
        source='BASELINE',
    )


def test_energy_scenario_defaults_match_master_program_baseline():
    scenario = base()
    assert scenario.demand == 'BASE'
    assert scenario.weather == 'NORMAL'
    assert scenario.hydro == 'NORMAL'
    assert scenario.gas == 'NORMAL'
    assert scenario.availability == 'NORMAL'
    assert scenario.renewable == 'BASE'
    assert scenario.storage == 'NONE'
    assert scenario.grid == 'CURRENT'


def test_scenario_overlays_are_composable_and_do_not_mutate_base():
    original = base()
    composed = compose_energy_scenario(
        original,
        EnergyScenarioOverlay(
            demand='HIGH',
            weather='EXTREME_HOT',
            custom_parameters={'load_multiplier': 1.15},
            assumptions=['High demand sensitivity supplied by analyst'],
            source='DEMAND STUDY',
        ),
        EnergyScenarioOverlay(
            gas='SEVERE_CONSTRAINT',
            availability='HIGH_OUTAGE',
            source='STRESS TEST',
        ),
        scenario_id='stress',
    )

    assert original.scenario_id == 'base'
    assert original.demand == 'BASE'
    assert composed.scenario_id == 'stress'
    assert composed.demand == 'HIGH'
    assert composed.weather == 'EXTREME_HOT'
    assert composed.gas == 'SEVERE_CONSTRAINT'
    assert composed.availability == 'HIGH_OUTAGE'
    assert composed.custom_parameters['load_multiplier'] == pytest.approx(1.15)
    assert len(composed.assumptions) == 1


def test_custom_overlay_uses_last_explicit_value_without_hidden_math():
    composed = compose_energy_scenario(
        base(),
        EnergyScenarioOverlay(
            custom_parameters={'load_multiplier': 1.10},
            source='A',
        ),
        EnergyScenarioOverlay(
            custom_parameters={'load_multiplier': 1.20},
            source='B',
        ),
        scenario_id='custom',
    )
    assert composed.custom_parameters['load_multiplier'] == pytest.approx(1.20)


def test_changed_inputs_are_explicit_and_convert_to_existing_foundation_scenario():
    original = base()
    scenario = compose_energy_scenario(
        original,
        EnergyScenarioOverlay(
            renewable='AGGRESSIVE',
            storage='HIGH',
            custom_parameters={'renewable_capacity_multiplier': 1.5},
            source='POLICY CASE',
        ),
        scenario_id='green',
    )
    changed = scenario_changed_inputs(original, scenario)

    assert changed == [
        'energy_scenario.renewable',
        'energy_scenario.storage',
        'energy_scenario.custom.renewable_capacity_multiplier',
    ]
    record = to_foundation_scenario(original, scenario)
    assert record.scenario_id == 'green'
    assert record.base_revision_id == 'rev1'
    assert record.changed_input_references == changed
    assert record.method == 'typed_energy_scenario_overlay_v1'


def test_lineage_conversion_rejects_revision_drift():
    original = base()
    changed_revision = EnergyScenarioDefinition(
        scenario_id='bad',
        base_revision_id='rev2',
        source='OTHER',
    )
    with pytest.raises(ValueError, match='base_revision_id'):
        to_foundation_scenario(original, changed_revision)
