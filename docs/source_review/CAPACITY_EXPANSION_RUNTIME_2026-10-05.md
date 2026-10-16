# Capacity Expansion Runtime — Single-Period + Transfer Investment

Date: 2026-10-05

## Scope

Vida keeps `app/platform/planning.py` as the canonical solver-neutral planning contract.
Validated execution uses `oemof.solph==0.6.5`, `highspy==1.15.1` and `Pyomo==6.10.1` through
`app/adapters/oemof_solph.py`.

The validated runtime is one full UTC calendar year at hourly resolution. It supports:
- existing generation;
- candidate generation investment;
- candidate storage power/energy investment;
- directional inter-regional transfer capacity and transfer expansion;
- explicit availability, retirement-at-year and deterministic chronology;
- explicit investment/fixed/variable/fuel-through-efficiency economics;
- explicit infeasibility when available/buildable capacity cannot serve demand.

## Transfer investment formulation

A `PlanningTransfer` is directional from `from_region` to `to_region`.
Existing transfer MW and incremental build MW are represented separately.

For incremental transfer capacity, Vida requires:
- `maximum_new_capacity_mw > 0`;
- explicit `capex_per_mw`;
- explicit `lifetime_years`.

Missing investment economics fail validation. Vida does not invent a transmission lifetime.

The runtime uses an oemof.solph Converter between region/carrier buses.
Delivered-side transfer flow is capacity limited. Transfer efficiency is explicit:

`delivered_MWh = sent_MWh * efficiency`

The result field `transfer_energy_mwh` reports delivered energy. Sending-side energy remains visible
through upstream generator dispatch and therefore preserves loss reconciliation.

## Objective cost terms

Candidate generation/storage and transfer investments use equivalent annual cost.
For transfer expansion:

`annualized_transfer_cost_per_mw = annuity(capex_per_mw, lifetime_years, discount_rate) + fixed_opex_per_mw_year`

At zero discount rate the annuity reduces to:

`capex_per_mw / lifetime_years`

Existing transfer fixed OPEX is a constant and is added outside the solver objective:

`existing_transfer_capacity_mw * fixed_opex_per_mw_year`

Transfer variable OPEX is charged on delivered MWh.

The reported objective therefore preserves a single annual cost basis and does not mix total CAPEX
with annual operating cost.

## Existing vs incremental capacity

`existing_capacity_mw` is available without an investment decision.
`maximum_new_capacity_mw` is the upper bound for new investment.

Result:
- `transfer_builds_mw`: optimized incremental MW only;
- `transfer_energy_mwh`: delivered energy from existing + incremental transfer paths;
- `annualized_transfer_cost_per_mw`: annualized cost of the incremental transfer option.

## Infeasible semantics

Vida does not inject a hidden unserved-energy/VOLL slack into this planning runtime.
If demand cannot be served with existing plus allowed new capacity, the result is `INFEASIBLE`.
This prevents a solver optimum from masquerading as a physically served plan.

## Validated tests

- `tests/test_capacity_expansion_foundation.py`
- `tests/test_oemof_solph_runtime_validation.py`
- `tests/test_oemof_solph_storage_investment.py`
- `tests/test_oemof_solph_transfer_expansion.py`

Transfer golden cases validate exact incremental build, efficiency reconciliation, delivered energy,
annualized CAPEX, existing/future fixed OPEX, variable OPEX and infeasibility.

## Explicit limitations

The following remain fail-closed / not implemented:
- true multi-period investment optimization;
- year-indexed demand growth and cost/profile trajectories;
- construction lead-time optimization;
- policy constraints such as renewable share, emissions and firm capacity;
- existing-storage chronological operation inside capacity expansion;
- bidirectional inference from one directional transfer record;
- N-1/security-constrained transmission expansion;
- AC power-flow transmission planning;
- representative-period approximation;
- stochastic or uncertainty-aware expansion.

No claim is made beyond the tested annual deterministic scope.
