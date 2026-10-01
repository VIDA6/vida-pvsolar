import math

from ..engineering_models import YieldInput
from .engineering_common import check, report
from .pvgis import ENDPOINT, validate_payload


def estimate_yield(data: YieldInput):
    monthly = annual = None
    source, kind = 'caller-supplied', 'ESTIMATED'
    assumptions = ['365-day (8760-hour) year.', 'Specific yield is net AC energy per installed DC kWp; no additional losses are applied to net yield.']
    warnings = []
    factor = (1 - data.degradation_fraction) ** (data.operating_year - 1)
    if data.pvgis_result is not None:
        envelope = data.pvgis_result
        result = envelope.get('result', {})
        if (result.get('source') != 'PVGIS' or result.get('endpoint') != ENDPOINT or
                result.get('response_validated') is not True or result.get('production_type') != 'SIMULATED' or
                not result.get('request_timestamp')):
            raise ValueError('Expected a validated pvgis_solar_resource result')
        try:
            rows, provider_annual, peak = validate_payload(result['provider_response'])
        except (ValueError, KeyError, TypeError):
            raise ValueError('Invalid PVGIS result payload') from None
        if not math.isclose(data.installed_dc_kwp, peak, rel_tol=1e-6):
            warnings.append('PVGIS output linearly scaled from reference capacity; clipping and equipment changes are not remodeled.')
        monthly = [row.E_m / peak * data.installed_dc_kwp * factor for row in rows]
        source, kind = 'PVGIS', 'SIMULATED'
        assumptions.append('PVGIS response structure revalidated; a caller-transferred result is not cryptographically authenticated.')
    elif data.annual_specific_yield_kwh_per_kwp is not None:
        annual = data.installed_dc_kwp * data.annual_specific_yield_kwh_per_kwp * factor
    elif data.monthly_specific_yield_kwh_per_kwp is not None:
        monthly = [x * data.installed_dc_kwp * factor for x in data.monthly_specific_yield_kwh_per_kwp]
    elif data.monthly_poa_irradiation_kwh_m2 is not None:
        efficiency = data.performance_ratio if data.performance_ratio is not None else 1 - data.total_system_loss_fraction if data.total_system_loss_fraction is not None else None
        if efficiency is not None:
            monthly = [x * data.installed_dc_kwp * efficiency * factor for x in data.monthly_poa_irradiation_kwh_m2]
    if monthly is not None:
        annual = sum(monthly)
    capacity_factor = annual / (data.installed_dc_kwp * 8760) if annual is not None else None
    if capacity_factor is not None and capacity_factor > 1:
        raise ValueError('Energy exceeds installed DC capacity multiplied by all annual hours')
    checks = [check('yield_data_availability', 'PASS' if annual is not None else 'NOT_CHECKED', annual,
                    reason='Energy basis available' if annual is not None else 'Supply net specific yield, validated PVGIS output, or plane-of-array irradiation and explicit loss/PR assumptions', source=source)]
    if warnings:
        checks.append(check('yield_scaling', 'WARNING', reason=warnings[0], source=source))
    return report(data, {'monthly_energy_kwh': monthly, 'annual_energy_kwh': annual,
                         'specific_yield_kwh_per_kwp': annual / data.installed_dc_kwp if annual is not None else None,
                         'capacity_factor': capacity_factor, 'source': source, 'production_type': kind,
                         'confidence': 'Model estimate; uncertainty not quantified',
                         'loss_breakdown': {'performance_ratio': data.performance_ratio,
                                            'total_system_loss_fraction': data.total_system_loss_fraction,
                                            'degradation_multiplier': factor,
                                            'net_yield_includes_source_losses': data.monthly_poa_irradiation_kwh_m2 is None}},
                  checks, ['E = Pdc * net_specific_yield', 'E = Pdc * H_POA / (1 kW/m2) * PR',
                           'Eyear = Eyear1 * (1-degradation)^(year-1)', 'CF = Eannual / (Pdc * 8760)'],
                  assumptions, warnings, ['No measured-production inputs are accepted; measurements are never mixed with simulated or estimated production.',
                                          'This is not a PVsyst simulation; losses, shading and uncertainty require site-specific assessment.'])
