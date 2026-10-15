"""Bounded exhaustive selection and Pareto filtering; no invented objective weights."""
from typing import Literal

from pydantic import Field

from .models import Model


class Objective(Model):
    metric: str
    direction: Literal['MIN', 'MAX']


class CandidateMetric(Model):
    candidate_id: str
    feasible: bool
    metrics: dict[str, float | None]


class OptimizationInput(Model):
    candidates: list[CandidateMetric] = Field(min_length=1, max_length=200)
    objectives: list[Objective] = Field(min_length=1, max_length=10)


def optimize(data: OptimizationInput) -> dict:
    if len({c.candidate_id for c in data.candidates}) != len(data.candidates): raise ValueError('Duplicate candidate ID')
    if len({o.metric for o in data.objectives}) != len(data.objectives): raise ValueError('Duplicate objective metric')
    eligible = [c for c in data.candidates if c.feasible and all(c.metrics.get(o.metric) is not None for o in data.objectives)]
    def dominates(a, b):
        pairs = [(a.metrics[o.metric], b.metrics[o.metric], o.direction) for o in data.objectives]
        return all(x <= y if direction == 'MIN' else x >= y for x, y, direction in pairs) and any(
            x < y if direction == 'MIN' else x > y for x, y, direction in pairs)
    front = sorted(c.candidate_id for c in eligible if not any(dominates(other, c) for other in eligible))
    return {'method': 'bounded_exhaustive_pareto_v1', 'algorithm': 'exhaustive candidate comparison',
            'objectives': [o.model_dump() for o in data.objectives], 'pareto_candidate_ids': front,
            'selected_candidate_id': front[0] if len(front) == 1 else None,
            'eligible_count': len(eligible), 'candidate_count': len(data.candidates),
            'status': 'SUCCESS' if eligible else 'BLOCKED', 'seed': None,
            'stopping_criteria': 'All supplied candidates compared; maximum 200',
            'limitations': ['Optimal only within the supplied bounded candidate set.',
                            'Ties and Pareto tradeoffs require explicit human selection; no arbitrary weights.']}
