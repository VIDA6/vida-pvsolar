"""Shared deterministic finance math used by Vida financial services."""
from __future__ import annotations

import math


def irr(cashflows: list[float]) -> tuple[float | None, str]:
    signs = [math.copysign(1, value) for value in cashflows if value]
    changes = sum(a != b for a, b in zip(signs, signs[1:]))
    if changes == 0:
        return None, "No sign change; no valid IRR"
    if changes > 1:
        return None, (
            "Non-conventional cash flows may have multiple IRRs; "
            "a unique IRR is not asserted"
        )

    def signed_value(log_rate: float) -> float:
        exponents = [-year * log_rate for year in range(len(cashflows))]
        offset = max(exponents)
        scale = max(abs(x) for x in cashflows)
        return math.fsum(
            value / scale * math.exp(exponent - offset)
            for value, exponent in zip(cashflows, exponents)
        )

    lo, hi = -30.0, 30.0
    if signed_value(lo) * signed_value(hi) > 0:
        return None, "IRR outside numerical search range"
    for _ in range(200):
        mid = (lo + hi) / 2
        if signed_value(mid) > 0:
            lo = mid
        else:
            hi = mid
    return math.expm1((lo + hi) / 2), (
        "Unique IRR for cash flows with one sign change"
    )


def payback(flows: list[float]) -> float | None:
    cumulative = flows[0]
    for year, flow in enumerate(flows[1:], start=1):
        if cumulative < 0 and cumulative + flow >= 0 and flow > 0:
            return year - 1 + (-cumulative / flow)
        cumulative += flow
    return None
