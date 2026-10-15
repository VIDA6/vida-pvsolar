"""SALib 1.6.0 runtime adapter.

Vida owns engineering model evaluation and interpretation. SALib owns sampling
and sensitivity estimators only.
"""
from __future__ import annotations

from collections.abc import Callable
import importlib
import importlib.metadata
import importlib.util
import math
from typing import Any, Literal

from pydantic import Field

from ..platform.models import Model
from ..platform.sensitivity import (
    GlobalSensitivityIndex,
    GlobalSensitivityProblem,
    GlobalSensitivityResult,
    SobolSecondOrderIndex,
)


class SensitivityRuntimeError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code


class SALibProblemPayload(Model):
    adapter: Literal["SALib"] = "SALib"
    source_license: Literal["MIT"] = "MIT"
    executable: bool = True
    method: Literal["MORRIS", "SOBOL"]
    problem: dict
    sample_size: int
    seed: int | None = None
    options: dict = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


def salib_dependency_available() -> bool:
    return importlib.util.find_spec("SALib") is not None


def build_salib_problem(problem: GlobalSensitivityProblem) -> SALibProblemPayload:
    warnings: list[str] = []
    if not salib_dependency_available():
        warnings.append("SALIB_DEPENDENCY_UNAVAILABLE")
    if problem.method == "SOBOL" and problem.sample_size < 128:
        warnings.append("LOW_SOBOL_BASE_SAMPLE_SIZE")
    if problem.method == "MORRIS" and problem.sample_size < 20:
        warnings.append("LOW_MORRIS_TRAJECTORY_COUNT")
    options = (
        {"num_levels": 4}
        if problem.method == "MORRIS"
        else {
            "calc_second_order": problem.calc_second_order,
            "scramble": True,
        }
    )
    return SALibProblemPayload(
        method=problem.method,
        problem={
            "num_vars": len(problem.parameters),
            "names": [p.name for p in problem.parameters],
            "bounds": [
                [float(p.lower), float(p.upper)]
                for p in problem.parameters
            ],
        },
        sample_size=problem.sample_size,
        seed=problem.seed,
        options=options,
        warnings=warnings,
        limitations=[
            "SALib sampling assumes uniform bounded parameters because no other "
            "distribution is declared by the current Vida contract.",
            "Model evaluation remains Vida-owned/caller-controlled.",
            "Sensitivity indices describe the supplied model and parameter ranges; "
            "they are not engineering conclusions by themselves.",
            "Morris is a screening method; Sobol estimates are sample-size dependent.",
        ],
    )


def _evaluate_rows(
    names: list[str],
    samples,
    evaluator: Callable[[dict[str, float]], float],
):
    np = importlib.import_module("numpy")
    outputs: list[float] = []
    for index, row in enumerate(samples):
        values = {
            name: float(value)
            for name, value in zip(names, row, strict=True)
        }
        try:
            raw = evaluator(dict(values))
        except Exception as exc:
            raise SensitivityRuntimeError(
                "MODEL_EVALUATION_FAILED",
                f"row={index}; {exc.__class__.__name__}: {exc}",
            ) from exc
        if isinstance(raw, bool):
            raise SensitivityRuntimeError(
                "MODEL_OUTPUT_NOT_NUMERIC",
                f"row={index}; boolean output is not accepted",
            )
        try:
            value = float(raw)
        except Exception as exc:
            raise SensitivityRuntimeError(
                "MODEL_OUTPUT_NOT_NUMERIC",
                f"row={index}; value={raw!r}",
            ) from exc
        if not math.isfinite(value):
            raise SensitivityRuntimeError(
                "MODEL_OUTPUT_NON_FINITE",
                f"row={index}; value={value!r}",
            )
        outputs.append(value)
    result = np.asarray(outputs, dtype=float)
    if result.size != len(samples):
        raise SensitivityRuntimeError(
            "MODEL_EVALUATION_SHAPE_MISMATCH",
            f"expected={len(samples)} got={result.size}",
        )
    if float(np.ptp(result)) == 0.0:
        raise SensitivityRuntimeError(
            "ZERO_OUTPUT_VARIANCE",
            "global sensitivity analysis requires varying model output",
        )
    return result


def _finite(value: Any, label: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise SensitivityRuntimeError(
            "ANALYSIS_NON_FINITE",
            f"{label}={result!r}",
        )
    return result


def run_salib_analysis(
    problem: GlobalSensitivityProblem,
    evaluator: Callable[[dict[str, float]], float],
) -> GlobalSensitivityResult:
    if not salib_dependency_available():
        raise RuntimeError("SALIB_DEPENDENCY_UNAVAILABLE")
    if not callable(evaluator):
        raise SensitivityRuntimeError(
            "EVALUATOR_REQUIRED",
            "a callable engineering-model evaluator is required",
        )

    np = importlib.import_module("numpy")
    payload = build_salib_problem(problem)
    names = list(payload.problem["names"])

    if problem.method == "MORRIS":
        sample_module = importlib.import_module("SALib.sample.morris")
        analyze_module = importlib.import_module("SALib.analyze.morris")
        samples = sample_module.sample(
            payload.problem,
            N=problem.sample_size,
            num_levels=payload.options["num_levels"],
            seed=problem.seed,
        )
        outputs = _evaluate_rows(names, samples, evaluator)
        analysis = analyze_module.analyze(
            payload.problem,
            samples,
            outputs,
            num_levels=payload.options["num_levels"],
            print_to_console=False,
            seed=problem.seed,
        )
        indices = []
        for i, name in enumerate(names):
            indices.append(
                GlobalSensitivityIndex(
                    parameter=name,
                    morris_mu=_finite(analysis["mu"][i], f"{name}.mu"),
                    morris_mu_star=_finite(
                        analysis["mu_star"][i],
                        f"{name}.mu_star",
                    ),
                    morris_mu_star_conf=_finite(
                        analysis["mu_star_conf"][i],
                        f"{name}.mu_star_conf",
                    ),
                    morris_sigma=_finite(
                        analysis["sigma"][i],
                        f"{name}.sigma",
                    ),
                )
            )
        second_order: list[SobolSecondOrderIndex] = []
    else:
        sample_module = importlib.import_module("SALib.sample.sobol")
        analyze_module = importlib.import_module("SALib.analyze.sobol")
        samples = sample_module.sample(
            payload.problem,
            N=problem.sample_size,
            calc_second_order=problem.calc_second_order,
            scramble=True,
            seed=problem.seed,
        )
        outputs = _evaluate_rows(names, samples, evaluator)
        analysis = analyze_module.analyze(
            payload.problem,
            outputs,
            calc_second_order=problem.calc_second_order,
            print_to_console=False,
            seed=problem.seed,
        )
        indices = []
        for i, name in enumerate(names):
            indices.append(
                GlobalSensitivityIndex(
                    parameter=name,
                    first_order=_finite(
                        analysis["S1"][i],
                        f"{name}.S1",
                    ),
                    first_order_conf=_finite(
                        analysis["S1_conf"][i],
                        f"{name}.S1_conf",
                    ),
                    total_order=_finite(
                        analysis["ST"][i],
                        f"{name}.ST",
                    ),
                    total_order_conf=_finite(
                        analysis["ST_conf"][i],
                        f"{name}.ST_conf",
                    ),
                )
            )
        second_order = []
        if problem.calc_second_order:
            s2 = analysis["S2"]
            s2_conf = analysis["S2_conf"]
            for i in range(len(names)):
                for j in range(i + 1, len(names)):
                    second_order.append(
                        SobolSecondOrderIndex(
                            parameter_i=names[i],
                            parameter_j=names[j],
                            second_order=_finite(
                                s2[i, j],
                                f"{names[i]}:{names[j]}.S2",
                            ),
                            second_order_conf=_finite(
                                s2_conf[i, j],
                                f"{names[i]}:{names[j]}.S2_conf",
                            ),
                        )
                    )

    return GlobalSensitivityResult(
        study_id=problem.study_id,
        method=problem.method,
        solver_version=importlib.metadata.version("SALib"),
        sample_rows=int(np.asarray(samples).shape[0]),
        evaluated_rows=int(np.asarray(outputs).shape[0]),
        indices=indices,
        second_order_indices=second_order,
        seed=problem.seed,
        warnings=list(payload.warnings),
        limitations=list(payload.limitations),
    )
