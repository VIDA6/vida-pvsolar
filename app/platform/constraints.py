"""Reusable unit-labelled constraints; missing values never satisfy a constraint."""
import operator
from typing import Literal

from pydantic import Field, model_validator

from .models import Model, Identifier

OPERATORS = {'<': operator.lt, '<=': operator.le, '>': operator.gt, '>=': operator.ge, '==': operator.eq}


class Constraint(Model):
    constraint_id: Identifier
    domain: str
    description: str
    hard_or_soft: Literal['HARD', 'SOFT']
    severity: Literal['ERROR', 'WARNING', 'INFO']
    actual: float | None = None
    operator: Literal['<', '<=', '>', '>=', '==']
    limit: float | None = None
    unit: str
    source: str
    affected_component: str | None = None
    applicable: bool = True
    correction_categories: list[str] = Field(default_factory=list)

    def evaluate(self) -> dict:
        if not self.applicable:
            status, reason = 'NOT_APPLICABLE', 'Constraint explicitly marked inapplicable'
        elif self.actual is None or self.limit is None:
            status, reason = 'NOT_EVALUATED', 'Required actual value or limit is missing'
        elif OPERATORS[self.operator](self.actual, self.limit):
            status, reason = 'SATISFIED', f'{self.actual} {self.operator} {self.limit} {self.unit}'
        else:
            status, reason = 'VIOLATED', f'{self.description}: actual {self.actual} {self.unit}; required {self.operator} {self.limit} {self.unit}'
        return {**self.model_dump(), 'status': status, 'reason': reason,
                'consequence': 'Design infeasible' if status == 'VIOLATED' and self.hard_or_soft == 'HARD' else
                               'Preference unmet' if status == 'VIOLATED' else None}


def evaluate_constraints(constraints: list[Constraint]) -> dict:
    ids = [c.constraint_id for c in constraints]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate constraint IDs')
    results = [c.evaluate() for c in constraints]
    blockers = [c for c in results if c['hard_or_soft'] == 'HARD' and c['status'] == 'VIOLATED']
    unknown = [c for c in results if c['hard_or_soft'] == 'HARD' and c['status'] == 'NOT_EVALUATED']
    return {'status': 'INFEASIBLE' if blockers else 'NOT_CHECKED' if unknown or not constraints else 'FEASIBLE',
            'constraints': results, 'blockers': blockers,
            'warnings': [c for c in results if c['hard_or_soft'] == 'SOFT' and c['status'] == 'VIOLATED']}
