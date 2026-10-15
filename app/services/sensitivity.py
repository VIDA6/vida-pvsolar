"""Vida-owned deterministic one-way sensitivity orchestration."""
from __future__ import annotations

from collections.abc import Callable

from ..platform.sensitivity import (
    OneWaySensitivityPoint,
    OneWaySensitivityRequest,
    OneWaySensitivityResult,
)


def evaluate_one_way_sensitivity(
    request: OneWaySensitivityRequest,
    evaluator: Callable[[dict[str, float]], float],
) -> OneWaySensitivityResult:
    base_inputs = {parameter.name: float(parameter.base) for parameter in request.parameters}
    base_output = float(evaluator(dict(base_inputs)))
    points: list[OneWaySensitivityPoint] = []

    for parameter in request.parameters:
        low_inputs = dict(base_inputs)
        high_inputs = dict(base_inputs)
        low_inputs[parameter.name] = float(parameter.lower)
        high_inputs[parameter.name] = float(parameter.upper)
        low_output = float(evaluator(low_inputs))
        high_output = float(evaluator(high_inputs))
        span = float(parameter.upper) - float(parameter.lower)
        points.append(
            OneWaySensitivityPoint(
                parameter=parameter.name,
                lower_input=parameter.lower,
                base_input=parameter.base,
                upper_input=parameter.upper,
                lower_output=low_output,
                base_output=base_output,
                upper_output=high_output,
                output_swing=abs(high_output - low_output),
                slope_low_to_high=(high_output - low_output) / span,
            )
        )

    ranking = [
        point.parameter
        for point in sorted(
            points,
            key=lambda point: (-abs(point.output_swing), point.parameter),
        )
    ]
    return OneWaySensitivityResult(
        study_id=request.study_id,
        output_name=request.output_name,
        points=points,
        ranking_by_absolute_swing=ranking,
        limitations=[
            'One-way sensitivity changes one input at a time around the supplied base case.',
            'Interactions/correlation are not captured by one-way sensitivity.',
            'The evaluator is caller-supplied; Vida does not invent parameter distributions.',
            'Use validated global-sensitivity methods such as Morris/Sobol when interaction/global effects matter.',
        ],
    )
