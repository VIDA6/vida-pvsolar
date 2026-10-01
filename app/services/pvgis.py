"""Public PVGIS 5.3 PVcalc adapter; no credentials and no caller-controlled URL."""
from datetime import datetime, timezone
import math

import httpx
from pydantic import ValidationError

from ..config import settings
from ..engineering_models import PVGISInput, PVGISMonthly
from .engineering_common import check, finite_tree, report

ENDPOINT = 'https://re.jrc.ec.europa.eu/api/v5_3/PVcalc'


def validate_payload(payload):
    """Reject schema drift, duplicate months and contradictory annual/monthly totals."""
    finite_tree(payload)
    if not isinstance(payload, dict) or not isinstance(payload.get('inputs'), dict) or not isinstance(payload.get('meta'), dict):
        raise ValueError('Missing PVGIS metadata')
    rows = [PVGISMonthly.model_validate(x) for x in payload['outputs']['monthly']['fixed']]
    if len(rows) != 12 or {x.month for x in rows} != set(range(1, 13)):
        raise ValueError('PVGIS must return all twelve distinct months')
    annual = payload['outputs']['totals']['fixed']['E_y']
    peak = payload['inputs']['pv_module']['peak_power']
    for value in (annual, peak):
        if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
            raise ValueError('Invalid PVGIS energy or peak power')
    if annual < 0 or peak <= 0 or not math.isclose(sum(r.E_m for r in rows), annual, rel_tol=0.01, abs_tol=0.2):
        raise ValueError('Inconsistent PVGIS totals')
    return sorted(rows, key=lambda row: row.month), float(annual), float(peak)


async def solar_resource(data: PVGISInput):
    params = {'lat': data.latitude, 'lon': data.longitude, 'angle': data.tilt_deg,
              'aspect': data.azimuth_deg, 'peakpower': data.peak_power_kwp,
              'loss': data.system_loss_percent, 'outputformat': 'json',
              'pvtechchoice': 'crystSi', 'mountingplace': 'free', 'usehorizon': 1}
    if data.radiation_database:
        params['raddatabase'] = data.radiation_database
    timestamp = datetime.now(timezone.utc).isoformat()
    try:
        async with httpx.AsyncClient(timeout=settings.http_timeout_seconds, follow_redirects=False) as client:
            response = await client.get(ENDPOINT, params=params)
        if response.status_code != 200:
            raise RuntimeError(f'PVGIS returned HTTP {response.status_code}; resource data unavailable')
        payload = response.json()
        rows, annual, peak = validate_payload(payload)
        if not math.isclose(peak, data.peak_power_kwp, rel_tol=1e-6):
            raise ValueError('PVGIS returned a different peak power')
    except httpx.TimeoutException:
        raise RuntimeError('PVGIS request timed out; retry later') from None
    except httpx.RequestError:
        raise RuntimeError('PVGIS network request failed; retry later') from None
    except (ValueError, KeyError, TypeError, ValidationError):
        raise RuntimeError('PVGIS returned an invalid or unsupported response') from None
    return report(data, {'source': 'PVGIS', 'production_type': 'SIMULATED',
                         'provider': 'European Commission Joint Research Centre', 'api_version': '5.3',
                         'endpoint': ENDPOINT, 'request_timestamp': timestamp,
                         'response_validated': True, 'monthly_energy_kwh': [x.E_m for x in rows],
                         'annual_energy_kwh': annual, 'reference_peak_power_kwp': peak,
                         'provider_inputs': payload['inputs'], 'provider_meta': payload['meta'],
                         'provider_response': payload},
                  [check('yield_data_availability', 'PASS', annual, reason='Current PVGIS response passed schema and consistency validation', source='PVGIS')],
                  ['Provider PVcalc model; monthly E_m and annual E_y in kWh'],
                  ['PVGIS azimuth: 0 south, -90 east, +90 west.',
                   'Crystalline-silicon, free-standing, fixed-tilt system with provider horizon enabled.',
                   'Radiation database is selected by PVGIS unless explicitly supplied; returned provider inputs are retained.'],
                  limitations=['Solar-resource and simulated yield data only; not survey, structural or site-specific shading approval.'])
