import pytest

from app.platform.exergy import (
    ExergyBalanceRequest,
    ExergyComponentDestruction,
    PhysicalExergyRequest,
)
from app.services.exergy import (
    calculate_physical_exergy,
    evaluate_exergy_balance,
)


def test_physical_exergy_uses_reference_enthalpy_entropy_and_ambient_temperature():
    result = calculate_physical_exergy(
        PhysicalExergyRequest(
            state_id="s1",
            enthalpy_j_per_kg=500000,
            entropy_j_per_kg_k=1500,
            reference_enthalpy_j_per_kg=100000,
            reference_entropy_j_per_kg_k=500,
            ambient_temperature_k=300,
            mass_flow_kg_s=2,
            source="TEST FIXTURE",
        )
    )

    # (500-100) kJ/kg - 300 K * 1 kJ/(kg K) = 100 kJ/kg.
    assert result.specific_physical_exergy_j_per_kg == pytest.approx(100000)
    assert result.exergy_rate_kw == pytest.approx(200)


def test_negative_physical_exergy_is_warned_not_silently_clamped():
    result = calculate_physical_exergy(
        PhysicalExergyRequest(
            state_id="bad-reference",
            enthalpy_j_per_kg=100000,
            entropy_j_per_kg_k=2000,
            reference_enthalpy_j_per_kg=100000,
            reference_entropy_j_per_kg_k=500,
            ambient_temperature_k=300,
            source="TEST FIXTURE",
        )
    )
    assert result.specific_physical_exergy_j_per_kg < 0
    assert (
        "NEGATIVE_PHYSICAL_EXERGY_CHECK_REFERENCE_STATE_AND_PROPERTY_DATA"
        in result.warnings
    )


def test_exergy_balance_follows_fuel_product_loss_destruction_identity():
    result = evaluate_exergy_balance(
        ExergyBalanceRequest(
            study_id="exergy",
            fuel_exergy_kw=100,
            product_exergy_kw=60,
            loss_exergy_kw=10,
            component_destructions=[
                ExergyComponentDestruction(
                    component_id="c1",
                    exergy_destruction_kw=20,
                    source="fixture",
                ),
                ExergyComponentDestruction(
                    component_id="c2",
                    exergy_destruction_kw=10,
                    source="fixture",
                ),
            ],
            source="TEST FIXTURE",
        )
    )

    assert result.exergy_destruction_kw == pytest.approx(30)
    assert result.exergy_efficiency == pytest.approx(0.6)
    assert result.component_destruction_sum_kw == pytest.approx(30)
    assert result.component_balance_residual_kw == pytest.approx(0)


def test_perfect_exergy_system_has_unit_efficiency_and_zero_destruction():
    result = evaluate_exergy_balance(
        ExergyBalanceRequest(
            study_id="perfect",
            fuel_exergy_kw=100,
            product_exergy_kw=100,
            source="TESPy perfect-cycle reference invariant",
        )
    )
    assert result.exergy_efficiency == pytest.approx(1)
    assert result.exergy_destruction_kw == 0


def test_inconsistent_exergy_balance_is_rejected():
    with pytest.raises(ValueError, match=r"product \+ loss exceeds fuel"):
        evaluate_exergy_balance(
            ExergyBalanceRequest(
                study_id="bad",
                fuel_exergy_kw=100,
                product_exergy_kw=95,
                loss_exergy_kw=10,
                source="fixture",
            )
        )


def test_energy_loss_and_exergy_destruction_remain_separate():
    result = evaluate_exergy_balance(
        ExergyBalanceRequest(
            study_id="separate",
            fuel_exergy_kw=100,
            product_exergy_kw=70,
            loss_exergy_kw=5,
            energy_loss_kw=40,
            source="fixture",
        )
    )
    assert result.exergy_destruction_kw == pytest.approx(25)
    assert result.energy_loss_kw == pytest.approx(40)
    assert (
        "ENERGY_LOSS_REPORTED_SEPARATELY_FROM_EXERGY_DESTRUCTION"
        in result.warnings
    )
