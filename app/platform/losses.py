"""Explicit loss-boundary routing for the Vida PV physics chain."""
from __future__ import annotations

from .models import LossFactor

PRE_INVERTER_DC = {
    'soiling', 'snow', 'horizon', 'near_shading', 'near_shading_loss',
    'row_shading', 'shading', 'iam', 'spectral', 'reflection',
    'low_irradiance', 'module_quality', 'lid', 'letid', 'pid',
    'mismatch', 'partial_shading', 'dc_wiring', 'wiring',
    'connectors', 'combiner', 'mppt', 'degradation',
}

POST_INVERTER_AC = {
    'ac_wiring', 'power_factor', 'transformer', 'mv_collection',
    'auxiliaries', 'availability', 'grid_outage', 'curtailment',
    'startup', 'standby',
}

ALREADY_MODELED = {
    'orientation', 'tilt', 'temperature', 'temperature_loss',
    'inverter', 'inverter_efficiency', 'clipping',
}


def _normal(category: str) -> str:
    return category.strip().lower().replace('-', '_').replace(' ', '_')
def resolve_boundary(factor: LossFactor) -> str:
    """Resolve a factor to a physical boundary without guessing unknown categories."""
    category = _normal(factor.category)
    if category in ALREADY_MODELED:
        raise ValueError(
            f"Loss category {factor.category!r} is already modeled and would double count"
        )
    if factor.boundary != 'AUTO':
        return factor.boundary
    if category in PRE_INVERTER_DC:
        return 'PRE_INVERTER_DC'
    if category in POST_INVERTER_AC:
        return 'POST_INVERTER_AC'
    raise ValueError(
        f"Unknown loss category {factor.category!r}; set boundary explicitly"
    )


def split_factors(factors: list[LossFactor]) -> tuple[list[LossFactor], list[LossFactor]]:
    categories = [_normal(f.category) for f in factors]
    if len(categories) != len(set(categories)):
        raise ValueError("Duplicate loss category would double count")
    pre: list[LossFactor] = []
    post: list[LossFactor] = []
    for factor in factors:
        boundary = resolve_boundary(factor)
        (pre if boundary == 'PRE_INVERTER_DC' else post).append(factor)
    return pre, post
def factor_multiplier(factors: list[LossFactor]) -> float:
    value = 1.0
    for factor in factors:
        value *= 1.0 - factor.fraction
    return value


def canonical_factor_rows(factors: list[LossFactor]) -> list[dict]:
    rows = []
    for factor in factors:
        rows.append({
            'category': factor.category,
            'fraction': factor.fraction,
            'source': factor.source,
            'boundary': resolve_boundary(factor),
        })
    return rows
