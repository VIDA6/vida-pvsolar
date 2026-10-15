"""Site intelligence and suitability engines for Phase 9."""
from __future__ import annotations

import math
from statistics import fmean

from ..platform.site_intelligence import (
    CriterionResult,
    SiteIntelligenceRequest,
    SiteIntelligenceResult,
    SiteObservation,
    SiteSuitabilityRequest,
    SiteSuitabilityResult,
    TerrainSummary,
)
from .gis import geometry_metrics
from .solar_resource import design_conditions_from_resource

_CORE_METRICS = (
    "MEAN_ELEVATION_M",
    "SLOPE_DEG",
    "ASPECT_DEG",
    "GHI_KWH_M2_YEAR",
    "DNI_KWH_M2_YEAR",
    "DHI_KWH_M2_YEAR",
)


def _circular_mean_degrees(values: list[float]) -> float | None:
    if not values:
        return None
    xs = [math.cos(math.radians(v)) for v in values]
    ys = [math.sin(math.radians(v)) for v in values]
    x = fmean(xs)
    y = fmean(ys)
    if math.isclose(x, 0.0, abs_tol=1e-12) and math.isclose(y, 0.0, abs_tol=1e-12):
        return None
    angle = math.degrees(math.atan2(y, x)) % 360.0
    return 0.0 if math.isclose(angle, 360.0, abs_tol=1e-10) else angle


def summarize_terrain(req: SiteIntelligenceRequest) -> TerrainSummary | None:
    if not req.terrain_samples:
        return None
    elevations = [x.elevation_m for x in req.terrain_samples]
    slopes = [x.slope_deg for x in req.terrain_samples if x.slope_deg is not None]
    aspects = [x.aspect_deg for x in req.terrain_samples if x.aspect_deg is not None]
    return TerrainSummary(
        minimum_elevation_m=min(elevations),
        maximum_elevation_m=max(elevations),
        mean_elevation_m=fmean(elevations),
        mean_slope_deg=fmean(slopes) if slopes else None,
        mean_aspect_deg=_circular_mean_degrees(aspects),
        terrain_variability_m=max(elevations) - min(elevations),
        sample_count=len(req.terrain_samples),
        source=req.source,
        confidence=req.confidence,
    )
def _resource_observations(req: SiteIntelligenceRequest) -> list[SiteObservation]:
    resource = req.solar_resource
    if resource is None:
        return []
    source_type = (
        "MEASURED" if resource.provider == "MEASURED_WEATHER"
        else "USER_INPUT" if resource.provider == "USER_WEATHER"
        else "PROVIDER"
    )
    quality = (
        "MEASURED" if resource.quality == "MEASURED"
        else "VERIFIED" if resource.quality == "PROVIDER"
        else "UNVERIFIED"
    )
    values = [
        ("GHI_KWH_M2_YEAR", resource.annual_ghi_kwh_m2, "kWh/m2/year"),
        ("DNI_KWH_M2_YEAR", resource.annual_dni_kwh_m2, "kWh/m2/year"),
        ("DHI_KWH_M2_YEAR", resource.annual_dhi_kwh_m2, "kWh/m2/year"),
    ]
    return [
        SiteObservation(
            metric=metric,
            value=value,
            unit=unit,
            source_type=source_type,
            source=resource.source,
            confidence=resource.confidence,
            quality=quality,
        )
        for metric, value, unit in values
        if value is not None
    ]


def _terrain_observations(req: SiteIntelligenceRequest, terrain: TerrainSummary | None) -> list[SiteObservation]:
    if terrain is None:
        return []
    values = [
        ("MIN_ELEVATION_M", terrain.minimum_elevation_m, "m"),
        ("MAX_ELEVATION_M", terrain.maximum_elevation_m, "m"),
        ("MEAN_ELEVATION_M", terrain.mean_elevation_m, "m"),
        ("SLOPE_DEG", terrain.mean_slope_deg, "deg"),
        ("ASPECT_DEG", terrain.mean_aspect_deg, "deg"),
        ("TERRAIN_VARIABILITY_M", terrain.terrain_variability_m, "m"),
    ]
    return [
        SiteObservation(
            metric=metric,
            value=value,
            unit=unit,
            source_type=req.source_type,
            source=req.source,
            confidence=terrain.confidence,
            quality="MEASURED" if req.source_type == "MEASURED" else "UNVERIFIED",
        )
        for metric, value, unit in values
        if value is not None
    ]
def build_site_intelligence(req: SiteIntelligenceRequest) -> SiteIntelligenceResult:
    boundary = geometry_metrics(req.geometry, req.crs) if req.geometry else None
    terrain = summarize_terrain(req)
    observations = list(req.observations)
    existing = {x.metric for x in observations}

    for item in _terrain_observations(req, terrain) + _resource_observations(req):
        if item.metric not in existing:
            observations.append(item)
            existing.add(item.metric)

    # Gross boundary area is deliberately not relabelled as usable area.
    missing = [metric for metric in _CORE_METRICS if metric not in existing]
    completeness = (len(_CORE_METRICS) - len(missing)) / len(_CORE_METRICS)
    observation_confidences = [x.confidence for x in observations]
    base_confidence = min(
        req.confidence,
        fmean(observation_confidences) if observation_confidences else req.confidence,
    )
    confidence = max(0.0, min(1.0, base_confidence * (0.5 + 0.5 * completeness)))

    altitude = terrain.mean_elevation_m if terrain else None
    design_conditions = (
        design_conditions_from_resource(req.solar_resource, altitude_m=altitude)
        if req.solar_resource is not None
        else None
    )

    warnings: list[str] = []
    limitations: list[str] = [
        "Site intelligence is screening/engineering support, not cadastral survey certification."
    ]
    if boundary and boundary.crosses_utm_zone:
        warnings.append("CROSS_UTM_ZONE_LOCAL_PROJECTION")
    if missing:
        warnings.append("SITE_DATA_INCOMPLETE")
    if req.geometry is None:
        limitations.append("No boundary geometry supplied; area/perimeter and usable-area geometry are unavailable.")
    if terrain is None:
        limitations.append("No terrain samples supplied; terrain metrics remain unknown.")
    if req.solar_resource is None:
        limitations.append("No solar resource supplied; irradiance/weather design conditions remain unknown.")

    return SiteIntelligenceResult(
        site_id=req.site_id,
        project_id=req.project_id,
        latitude_deg=req.latitude_deg,
        longitude_deg=req.longitude_deg,
        site_type=req.site_type,
        geometry=req.geometry,
        crs=req.crs,
        area_m2=boundary.area_m2 if boundary else None,
        perimeter_m=boundary.perimeter_m if boundary else None,
        boundary_metrics=boundary,
        terrain=terrain,
        design_conditions=design_conditions,
        observations=observations,
        source_type=req.source_type,
        source=req.source,
        completeness_fraction=completeness,
        confidence=confidence,
        missing_metrics=missing,
        warnings=warnings,
        limitations=limitations,
    )
def _numeric(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    value = float(value)
    return value if math.isfinite(value) else None


def _soft_score(value: float, mode: str, low: float, high: float) -> float:
    raw = (value - low) / (high - low)
    score = raw if mode == "MAXIMIZE" else 1.0 - raw
    return max(0.0, min(1.0, score))


def evaluate_suitability(req: SiteSuitabilityRequest) -> SiteSuitabilityResult:
    facts = {x.metric: x for x in req.site.observations}
    criteria_results: list[CriterionResult] = []
    blockers: list[str] = []
    warnings: list[str] = []
    missing_required = False
    total_weight = sum(c.weight for c in req.criteria)
    evaluated_weight = 0.0
    soft_weight = 0.0
    soft_weighted = 0.0
    checked_confidences: list[float] = []

    for criterion in req.criteria:
        fact = facts.get(criterion.metric)
        if fact is None:
            if criterion.required:
                missing_required = True
                warnings.append(f"MISSING_REQUIRED_METRIC:{criterion.metric}")
            criteria_results.append(CriterionResult(
                criterion_id=criterion.criterion_id,
                metric=criterion.metric,
                criterion_type=criterion.criterion_type,
                status="NOT_CHECKED",
                weight=criterion.weight,
                reason="Required site metric is unavailable" if criterion.required else "Optional site metric is unavailable",
            ))
            continue

        evaluated_weight += criterion.weight
        checked_confidences.append(fact.confidence)

        if criterion.criterion_type == "HARD_CONSTRAINT":
            blocked = False
            reason = "Hard constraint passed"
            if criterion.mode == "EXCLUDE_IF_TRUE":
                if not isinstance(fact.value, bool):
                    missing_required = True
                    reason = "Boolean metric required for EXCLUDE_IF_TRUE"
                    status = "NOT_CHECKED"
                else:
                    blocked = fact.value is True
                    status = "BLOCKED" if blocked else "PASS"
            elif criterion.mode == "EXCLUDE_IF_FALSE":
                if not isinstance(fact.value, bool):
                    missing_required = True
                    reason = "Boolean metric required for EXCLUDE_IF_FALSE"
                    status = "NOT_CHECKED"
                else:
                    blocked = fact.value is False
                    status = "BLOCKED" if blocked else "PASS"
            else:
                number = _numeric(fact.value)
                if number is None:
                    missing_required = True
                    status = "NOT_CHECKED"
                    reason = "Numeric metric required for hard range constraint"
                else:
                    blocked = (
                        (criterion.hard_min is not None and number < criterion.hard_min)
                        or (criterion.hard_max is not None and number > criterion.hard_max)
                    )
                    status = "BLOCKED" if blocked else "PASS"
            if blocked:
                blockers.append(f"HARD_CONSTRAINT:{criterion.criterion_id}")
                reason = "Hard constraint excluded the site"
            criteria_results.append(CriterionResult(
                criterion_id=criterion.criterion_id,
                metric=criterion.metric,
                criterion_type=criterion.criterion_type,
                status=status,
                raw_value=fact.value,
                weight=criterion.weight,
                confidence=fact.confidence,
                reason=reason,
            ))
            continue

        number = _numeric(fact.value)
        if number is None:
            if criterion.required:
                missing_required = True
            criteria_results.append(CriterionResult(
                criterion_id=criterion.criterion_id,
                metric=criterion.metric,
                criterion_type=criterion.criterion_type,
                status="NOT_CHECKED",
                raw_value=fact.value,
                weight=criterion.weight,
                confidence=fact.confidence,
                reason="Soft criterion requires numeric metric",
            ))
            continue

        score = _soft_score(
            number,
            criterion.mode,
            float(criterion.score_min),
            float(criterion.score_max),
        )
        weighted = score * criterion.weight
        soft_weight += criterion.weight
        soft_weighted += weighted
        criteria_results.append(CriterionResult(
            criterion_id=criterion.criterion_id,
            metric=criterion.metric,
            criterion_type=criterion.criterion_type,
            status="PASS",
            raw_value=number,
            normalized_score=score,
            weighted_score=weighted,
            weight=criterion.weight,
            confidence=fact.confidence,
            reason="Soft criterion evaluated",
        ))

    evaluated_fraction = evaluated_weight / total_weight if total_weight else 0.0
    score = soft_weighted / soft_weight if soft_weight else None
    confidence = min(
        req.site.confidence,
        min(checked_confidences) if checked_confidences else 0.0,
    ) * evaluated_fraction

    if blockers:
        classification = "EXCLUDED"
    elif missing_required or score is None:
        classification = "UNVERIFIED"
    elif score >= req.suitable_score_min:
        classification = "SUITABLE"
    elif score >= req.conditional_score_min:
        classification = "CONDITIONALLY_SUITABLE"
    else:
        classification = "EXCLUDED"
        blockers.append("SOFT_SCORE_BELOW_CONDITIONAL_MINIMUM")

    return SiteSuitabilityResult(
        site_id=req.site.site_id,
        classification=classification,
        score=score,
        confidence=max(0.0, min(1.0, confidence)),
        evaluated_weight_fraction=max(0.0, min(1.0, evaluated_fraction)),
        criteria=criteria_results,
        blockers=blockers,
        warnings=list(dict.fromkeys(warnings)),
        limitations=[
            "Suitability is an engineering screening result based only on supplied/evidenced criteria.",
            "Missing source layers are not assumed favourable.",
        ],
    )
