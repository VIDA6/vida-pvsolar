"""Transparent optional analyses driven exclusively by supplied values."""
import math
import random
from statistics import NormalDist
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import Model, NonNegative, Fraction, Positive, LossFactor, LossInput


def loss_tree(data: LossInput) -> dict:
    categories = [f.category for f in data.ordered_factors]
    if len(set(categories)) != len(categories): raise ValueError('Duplicate loss category would double count')
    energy, rows = data.gross_energy_kwh, []
    for f in data.ordered_factors:
        lost = energy * f.fraction
        rows.append({'category': f.category, 'basis_energy_kwh': energy, 'fraction': f.fraction,
                     'loss_kwh': lost, 'output_energy_kwh': energy - lost, 'source': f.source})
        energy -= lost
    return {'method': 'ordered_multiplicative_losses_v1', 'gross_energy_kwh': data.gross_energy_kwh,
            'net_energy_kwh': energy, 'total_loss_kwh': data.gross_energy_kwh - energy, 'waterfall': rows,
            'limitations': ['Factors are explicit assumptions; no site-specific loss model is inferred.',
                            'Already-net yield/PVGIS/AC simulation inputs must not pass through this engine.']}


class UncertaintyContributor(Model):
    name: str
    standard_deviation_fraction: NonNegative
    source: str


class UncertaintyInput(Model):
    p50_energy_kwh: Positive
    contributors: list[UncertaintyContributor] = Field(min_length=1, max_length=30)
    independent: Literal[True]
    distribution: Literal['NORMAL_ENERGY']


def energy_percentiles(data: UncertaintyInput) -> dict:
    names = [c.name for c in data.contributors]
    if len(names) != len(set(names)): raise ValueError('Duplicate uncertainty contributor')
    sigma = data.p50_energy_kwh * math.sqrt(math.fsum(c.standard_deviation_fraction ** 2 for c in data.contributors))
    values = {f'p{p}_energy_kwh': data.p50_energy_kwh + NormalDist().inv_cdf(1 - p / 100) * sigma for p in (50, 75, 90)}
    if min(values.values()) < 0: raise ValueError('Normal approximation produces negative energy percentile; model is inapplicable')
    return {'method': 'independent_normal_energy_v1', **values, 'standard_deviation_kwh': sigma,
            'inputs': data.model_dump(), 'limitations': ['Exceedance percentiles; supplied P50 is the normal mean/median.',
              'Independent zero-mean relative contributors combined in quadrature. No correlated or multi-year weather model.',
              'Normal distribution is an approximation with unbounded tails; no bank approval implied.']}


class MonteCarloInput(Model):
    base_energy_kwh: NonNegative
    multiplier_min: NonNegative
    multiplier_max: NonNegative
    distribution: Literal['UNIFORM_MULTIPLIER']
    seed: int = Field(strict=True)
    samples: int = Field(ge=100, le=10000, strict=True)
    source: str

    @model_validator(mode='after')
    def ordered(self):
        if self.multiplier_min > self.multiplier_max: raise ValueError('Reversed distribution bounds')
        return self


def monte_carlo(data: MonteCarloInput) -> dict:
    rng = random.Random(data.seed)
    values = sorted(data.base_energy_kwh * rng.uniform(data.multiplier_min, data.multiplier_max) for _ in range(data.samples))
    def quantile(q):
        position = (len(values) - 1) * q
        lo = math.floor(position)
        hi = math.ceil(position)
        return values[lo] + (values[hi] - values[lo]) * (position - lo)
    return {'method': 'bounded_uniform_energy_monte_carlo_v1', 'inputs': data.model_dump(),
            'p50_energy_kwh': quantile(.5), 'p75_energy_kwh': quantile(.25), 'p90_energy_kwh': quantile(.1),
            'mean_energy_kwh': math.fsum(values) / len(values),
            'limitations': ['One explicitly supplied uniform energy multiplier; not a bankability distribution by default.']}


class PerformanceInput(Model):
    actual_energy_kwh: list[NonNegative] = Field(min_length=1, max_length=8784)
    expected_energy_kwh: list[NonNegative] = Field(min_length=1, max_length=8784)
    absolute_tolerance_kwh: NonNegative
    source: str
    installed_dc_kwp: Positive | None = None
    poa_irradiation_kwh_m2: Positive | None = None

    @model_validator(mode='after')
    def aligned(self):
        if len(self.actual_energy_kwh) != len(self.expected_energy_kwh): raise ValueError('Aligned observed and expected intervals required')
        return self


def performance(data: PerformanceInput) -> dict:
    errors = [actual - expected for actual, expected in zip(data.actual_energy_kwh, data.expected_energy_kwh)]
    actual, expected = math.fsum(data.actual_energy_kwh), math.fsum(data.expected_energy_kwh)
    return {'method': 'aligned_energy_residuals_v1', 'production_type': 'MEASURED',
            'actual_energy_kwh': actual, 'expected_energy_kwh': expected,
            'mae_kwh': math.fsum(abs(e) for e in errors) / len(errors),
            'rmse_kwh': math.sqrt(math.fsum(e * e for e in errors) / len(errors)),
            'bias_kwh': math.fsum(errors) / len(errors),
            'specific_yield_kwh_per_kwp': actual / data.installed_dc_kwp if data.installed_dc_kwp else None,
            'performance_ratio': actual / (data.installed_dc_kwp * data.poa_irradiation_kwh_m2) if data.installed_dc_kwp and data.poa_irradiation_kwh_m2 else None,
            'anomalies': [{'interval_index': i, 'metric': 'energy_kwh', 'observed': a, 'expected': e,
                           'expected_range_kwh': [max(0, e - data.absolute_tolerance_kwh), e + data.absolute_tolerance_kwh],
                           'evidence': data.source} for i, (a, e) in enumerate(zip(data.actual_energy_kwh, data.expected_energy_kwh))
                          if abs(a - e) > data.absolute_tolerance_kwh],
            'limitations': ['Caller must supply aligned measured and expected intervals on the same basis.',
                            'Residuals indicate deviations, not a hardware diagnosis or contractual acceptance.',
                            'PR uses 1 kW/m2 reference irradiance and supplied period POA. Availability is not inferred.']}
