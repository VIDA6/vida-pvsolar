"""Common engineering result contract. No transport or provider dependencies."""
import math

from ..engineering_models import Check, InputModel


def check(category, status, value=None, limit=None, reason='', source='caller-supplied'):
    return Check(category=category, status=status, calculated_value=value, limit=limit,
                 reason=reason, source=source).model_dump()


def compare(category, value, limit, *, minimum=False, source='caller-supplied'):
    if value is None or limit is None:
        return check(category, 'NOT_CHECKED', value, limit, 'Required value or limit is missing', source)
    passed = value >= limit if minimum else value <= limit
    return check(category, 'PASS' if passed else 'FAIL', value, limit,
                 'Value is within limit (equality allowed)' if passed else 'Value violates supplied limit', source)


def overall(checks):
    statuses = {c['status'] for c in checks}
    return next((s for s in ('FAIL', 'WARNING', 'NOT_CHECKED', 'PASS') if s in statuses), 'NOT_CHECKED')


def finite_tree(value):
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError('Non-finite input or calculation result')
    if isinstance(value, dict):
        for item in value.values():
            finite_tree(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            finite_tree(item)


def report(inputs: InputModel, result, checks, equations, assumptions=(), warnings=(), limitations=()):
    output = {
        'inputs': inputs.model_dump(exclude_unset=True),
        'normalized_inputs': inputs.model_dump(),
        'result': result, 'status': overall(checks), 'checks': checks,
        'assumptions': list(assumptions), 'equations': list(equations),
        'warnings': list(warnings),
        'limitations': ['Preliminary design assistance; not construction-ready or an engineering approval.', *limitations],
    }
    finite_tree(output)
    return output
