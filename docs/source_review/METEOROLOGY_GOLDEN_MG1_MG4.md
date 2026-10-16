# Meteorology Golden M-G1 to M-G4

Date: 2026-10-06
Status: GREEN_COMPLETE

## Scope

Vida-native bounded meteorology calculations and provenance.

Added:
- app/platform/meteorology.py
- app/services/meteorology.py
- tests/test_meteorology_golden.py

No external meteorology runtime dependency is added in this stage.

## M-G1 Wind rose

Method:
- equal direction bins over [0, 360)
- explicit calm threshold
- calm observations excluded from directional bins
- bin frequencies are fractions of all observations
- closure = calm fraction + directional-bin fractions

Golden fixture has known exact counts/frequencies.

## M-G2 Weibull

Method:
WEIBULL_PLOT_LINEAR_REGRESSION_V1

Plotting positions:
(i - 0.5) / n

Golden fixture is generated from exact Weibull quantiles with:
- k = 2
- lambda = 8 m/s

The fit must recover the known parameters and report R-squared.

Boundary:
- strictly positive finite speeds only
- zero/calm speeds are not silently modified
- fit does not imply Weibull is always preferable to the empirical distribution

## M-G3 Air density

Vida-native method:
- ideal-gas mixture of dry air and water vapor
- Buck 1981 saturation vapor pressure over liquid water
- explicit temperature, static pressure and RH

Independent cross-check:
- existing CoolProp/HAPropsSI psychrometric runtime
- CoolProp humidity ratio and specific volume are converted to moist-air density

Also checks the known dry-air reference near 15 C / 1 atm.

## M-G4 Provider provenance

WeatherDatasetProvenance retains:
- provider
- dataset
- dataset version
- latitude/longitude
- timezone
- period start/end
- resolution
- retrieved_at
- transformations
- SHA-256 of raw payload
- SHA-256 of normalized payload

Dict hashing uses Vida canonical JSON so semantically equal mappings hash identically despite key order.

## Promotion boundary

No REST/MCP exposure.
No capability-registry promotion before targeted regression is green.
No Meteostat/ERA5CLI/MetPy/windrose runtime dependency is adopted by this stage.

Required gate:
0 failed / 0 errors.
