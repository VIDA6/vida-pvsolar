"""Unlevered end-of-year cash flows; no tariffs, currencies or rates fetched."""
import math

from ..engineering_models import FinancialInput
from .engineering_common import check, report


def _irr(cashflows):
    signs = [math.copysign(1, value) for value in cashflows if value]
    changes = sum(a != b for a, b in zip(signs, signs[1:]))
    if changes == 0:
        return None, 'No sign change; no valid IRR'
    if changes > 1:
        return None, 'Non-conventional cash flows may have multiple IRRs; a unique IRR is not asserted'

    # Solve in log(1+r), scaling exponentials to avoid overflow for negative IRR.
    def signed_value(log_rate):
        exponents = [-year * log_rate for year in range(len(cashflows))]
        offset = max(exponents)
        scale = max(abs(x) for x in cashflows)
        return math.fsum(value / scale * math.exp(exponent - offset) for value, exponent in zip(cashflows, exponents))

    lo, hi = -30.0, 30.0
    if signed_value(lo) * signed_value(hi) > 0:
        return None, 'IRR outside numerical search range'
    for _ in range(200):
        mid = (lo + hi) / 2
        if signed_value(mid) > 0:
            lo = mid
        else:
            hi = mid
    return math.expm1((lo + hi) / 2), 'Unique IRR for cash flows with one sign change'


def _payback(flows):
    cumulative = flows[0]
    for year, flow in enumerate(flows[1:], start=1):
        if cumulative < 0 and cumulative + flow >= 0 and flow > 0:
            return year - 1 + (-cumulative / flow)
        cumulative += flow
    return None


def financial_model(data: FinancialInput):
    flows = [-data.capex]
    discounted = [-data.capex]
    rows = [{'year': 0, 'energy_kwh': 0.0, 'revenue': 0.0, 'opex': 0.0,
             'replacement_cost': 0.0, 'tax': 0.0, 'residual_value': 0.0,
             'net_cash_flow': -data.capex, 'cumulative_cash_flow': -data.capex,
             'discounted_cash_flow': -data.capex, 'cumulative_discounted_cash_flow': -data.capex}]
    cost_pv, energy_pv = data.capex, 0.0
    for year in range(1, data.project_life_years + 1):
        energy = data.annual_generation_kwh * (1 - data.degradation_fraction) ** (year - 1)
        revenue = energy * data.electricity_value_per_kwh * (1 + data.revenue_escalation_fraction) ** (year - 1)
        opex = data.annual_opex * (1 + data.opex_escalation_fraction) ** (year - 1)
        replacement = data.replacement_cost if year == data.replacement_year else 0.0
        residual = (data.residual_value or 0.0) if year == data.project_life_years else 0.0
        tax = max(revenue - opex, 0) * (data.tax_fraction or 0.0)
        flow = revenue - opex - replacement - tax + residual
        discount = (1 + data.discount_rate) ** year
        flows.append(flow)
        discounted.append(flow / discount)
        cost_pv += (opex + replacement - residual) / discount
        energy_pv += energy / discount
        rows.append({'year': year, 'energy_kwh': energy, 'revenue': revenue, 'opex': opex,
                     'replacement_cost': replacement, 'tax': tax, 'residual_value': residual,
                     'net_cash_flow': flow, 'cumulative_cash_flow': math.fsum(flows),
                     'discounted_cash_flow': flow / discount,
                     'cumulative_discounted_cash_flow': math.fsum(discounted)})
    irr, irr_reason = _irr(flows)
    return report(data, {'currency': data.currency, 'cash_flows': rows, 'npv': math.fsum(discounted),
                         'irr': irr, 'irr_diagnostic': irr_reason,
                         'simple_payback_years': _payback(flows),
                         'discounted_payback_years': _payback(discounted),
                         'lcoe_per_kwh': cost_pv / energy_pv if energy_pv > 0 else None,
                         'lcoe_diagnostic': 'Discounted lifecycle cost / discounted energy; excludes tax and financing' if energy_pv > 0 else 'No generated energy; LCOE undefined'},
                  [check('financial_cash_flow', 'PASS', reason='Deterministic caller-supplied financial assumptions'),
                   check('financial_irr', 'PASS' if irr is not None else 'NOT_CHECKED', irr, reason=irr_reason)],
                  ['E_y = E_1 * (1-degradation)^(y-1)',
                   'Revenue_y = E_y * value_per_kWh * (1+revenue_escalation)^(y-1)',
                   'OPEX_y = OPEX_1 * (1+opex_escalation)^(y-1)',
                   'NPV = -CAPEX + sum(net_cash_flow_y/(1+discount_rate)^y)',
                   'IRR solves NPV(r)=0', 'LCOE = discounted(CAPEX+OPEX+replacement-residual) / discounted(energy)'],
                  ['Unlevered model: year-zero CAPEX; operating cash flows at year end.',
                   'Currency is an opaque caller-supplied unit: IRR (Rial) and TOMAN are never converted or mixed.',
                   'Absent optional tax/residual/replacement inputs exclude those cash flows; no implicit tax regime.',
                   'Optional tax applies to positive revenue minus OPEX; no depreciation, carry-forward or tax on residual modeled.',
                   'Replacement cost and residual value are explicit nominal amounts in their event years.',
                   'Payback is the first cumulative crossing, interpolated within a year; later replacements can reverse recovery.'],
                  limitations=['No financing, inflation-consistency validation, currency conversion or jurisdictional tax advice.',
                               'NPV uses the caller discount rate; results do not predict tariffs or future production.'])
