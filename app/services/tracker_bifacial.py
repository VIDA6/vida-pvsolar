"""Bounded pvlib tracker and bifacial irradiance adapters."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pvlib

from ..platform.tracker_bifacial import (
    BifacialIrradianceInput,
    NearShadingAdjustmentInput,
    SingleAxisTrackerInput,
    TrackerBifacialInput,
)


TRACKER_METHOD = "pvlib.tracking.singleaxis_v0.16.1"
BIFACIAL_METHOD = "pvlib.bifacial.infinite_sheds_v0.16.1"


def _scalar(value) -> float:
    array = np.asarray(value, dtype=float).reshape(-1)
    if array.size != 1:
        raise ValueError("Expected scalar pvlib output")
    result = float(array[0])
    if not math.isfinite(result):
        raise ValueError("pvlib returned non-finite scalar")
    return result


def single_axis_tracker(data: SingleAxisTrackerInput) -> dict:
    if data.apparent_zenith_deg >= 90:
        return {
            "status": "SUN_BELOW_HORIZON",
            "method": TRACKER_METHOD,
            "pvlib_version": pvlib.__version__,
            "tracker_theta_deg": None,
            "surface_tilt_deg": None,
            "surface_azimuth_deg": None,
            "aoi_deg": None,
            "backtrack": data.backtrack,
            "gcr": data.gcr,
        }

    output = pvlib.tracking.singleaxis(
        apparent_zenith=data.apparent_zenith_deg,
        solar_azimuth=data.solar_azimuth_deg,
        axis_tilt=data.axis_tilt_deg,
        axis_azimuth=data.axis_azimuth_deg,
        max_angle=data.max_angle_deg,
        backtrack=data.backtrack,
        gcr=data.gcr,
        cross_axis_tilt=data.cross_axis_tilt_deg,
    )
    return {
        "status": "PASS",
        "method": TRACKER_METHOD,
        "pvlib_version": pvlib.__version__,
        "tracker_theta_deg": _scalar(output["tracker_theta"]),
        "surface_tilt_deg": _scalar(output["surface_tilt"]),
        "surface_azimuth_deg": _scalar(output["surface_azimuth"]) % 360.0,
        "aoi_deg": _scalar(output["aoi"]),
        "backtrack": data.backtrack,
        "gcr": data.gcr,
        "axis_tilt_deg": data.axis_tilt_deg,
        "axis_azimuth_deg": data.axis_azimuth_deg,
        "cross_axis_tilt_deg": data.cross_axis_tilt_deg,
    }


def _dni_extra(data: BifacialIrradianceInput) -> float | None:
    if data.model != "haydavies":
        return data.dni_extra_w_m2
    if data.dni_extra_w_m2 is not None:
        return data.dni_extra_w_m2
    if data.timestamp is None:
        raise ValueError("haydavies DNI extra basis missing")
    value = pvlib.irradiance.get_extra_radiation(
        pd.DatetimeIndex([data.timestamp])
    ).iloc[0]
    return float(value)


def bifacial_infinite_sheds(data: BifacialIrradianceInput) -> dict:
    if data.solar_zenith_deg >= 90:
        return {
            "status": "SUN_BELOW_HORIZON",
            "method": BIFACIAL_METHOD,
            "pvlib_version": pvlib.__version__,
            "model": data.model,
            "albedo": data.albedo,
            "albedo_source": data.albedo_source,
            "poa_global_effective_w_m2": 0.0,
            "poa_front_incident_w_m2": 0.0,
            "poa_back_incident_w_m2": 0.0,
            "poa_back_effective_contribution_w_m2": 0.0,
            "poa_front_direct_incident_w_m2": 0.0,
            "poa_front_diffuse_incident_w_m2": 0.0,
            "poa_back_direct_incident_w_m2": 0.0,
            "poa_back_diffuse_incident_w_m2": 0.0,
            "shaded_fraction_front": 0.0,
            "shaded_fraction_back": 0.0,
        }

    output = pvlib.bifacial.infinite_sheds.get_irradiance(
        surface_tilt=data.surface_tilt_deg,
        surface_azimuth=data.surface_azimuth_deg,
        solar_zenith=data.solar_zenith_deg,
        solar_azimuth=data.solar_azimuth_deg,
        gcr=data.gcr,
        height=data.row_center_height_m,
        pitch=data.pitch_m,
        ghi=data.ghi_w_m2,
        dhi=data.dhi_w_m2,
        dni=data.dni_w_m2,
        albedo=data.albedo,
        model=data.model,
        dni_extra=_dni_extra(data),
        iam_front=data.iam_front,
        iam_back=data.iam_back,
        bifaciality=data.bifaciality,
        shade_factor=data.rear_structure_shade_factor,
        transmission_factor=data.rear_transmission_factor,
    )

    mapping = {
        "poa_global_effective_w_m2": "poa_global",
        "poa_front_incident_w_m2": "poa_front",
        "poa_back_incident_w_m2": "poa_back",
        "poa_front_direct_incident_w_m2": "poa_front_direct",
        "poa_front_diffuse_incident_w_m2": "poa_front_diffuse",
        "poa_front_sky_diffuse_incident_w_m2": "poa_front_sky_diffuse",
        "poa_front_ground_diffuse_incident_w_m2": "poa_front_ground_diffuse",
        "poa_back_direct_incident_w_m2": "poa_back_direct",
        "poa_back_diffuse_incident_w_m2": "poa_back_diffuse",
        "poa_back_sky_diffuse_incident_w_m2": "poa_back_sky_diffuse",
        "poa_back_ground_diffuse_incident_w_m2": "poa_back_ground_diffuse",
        "shaded_fraction_front": "shaded_fraction_front",
        "shaded_fraction_back": "shaded_fraction_back",
    }
    result = {
        name: max(0.0, _scalar(output[key]))
        for name, key in mapping.items()
    }
    # Fractions are bounded by definition; numerical noise is clipped.
    result["shaded_fraction_front"] = min(1.0, result["shaded_fraction_front"])
    result["shaded_fraction_back"] = min(1.0, result["shaded_fraction_back"])
    # pvlib poa_back is incident rear-side irradiance. poa_global applies
    # bifaciality and the configured rear structure/transmission factors.
    result["poa_back_effective_contribution_w_m2"] = max(
        0.0,
        result["poa_global_effective_w_m2"]
        - result["poa_front_incident_w_m2"],
    )

    return {
        "status": "PASS",
        "method": BIFACIAL_METHOD,
        "pvlib_version": pvlib.__version__,
        "model": data.model,
        "albedo": data.albedo,
        "albedo_source": data.albedo_source,
        "bifaciality": data.bifaciality,
        "gcr": data.gcr,
        "row_center_height_m": data.row_center_height_m,
        "pitch_m": data.pitch_m,
        "assumptions": [
            "Infinite-sheds assumes parallel, evenly spaced long rows and neglects end effects.",
            "Ground is level/horizontal in this adapter.",
            "poa_back_incident_w_m2 is incident rear irradiance; poa_global_effective_w_m2 applies bifaciality and configured rear factors.",
            "Adjacent-row shading is already represented; do not apply 3D ARRAY_ROW shading again.",
        ],
        **result,
    }


def tracker_bifacial(data: TrackerBifacialInput) -> dict:
    tracker = single_axis_tracker(data.tracker)
    if tracker["status"] != "PASS":
        base = data.irradiance.model_copy(
            update={
                "surface_tilt_deg": 0.0,
                "surface_azimuth_deg": data.tracker.axis_azimuth_deg,
            }
        )
        return {
            "tracker": tracker,
            "bifacial": bifacial_infinite_sheds(base),
        }

    base = data.irradiance.model_copy(
        update={
            "surface_tilt_deg": tracker["surface_tilt_deg"],
            "surface_azimuth_deg": tracker["surface_azimuth_deg"],
        }
    )
    return {
        "tracker": tracker,
        "bifacial": bifacial_infinite_sheds(base),
    }


def apply_near_shading(data: NearShadingAdjustmentInput) -> dict:
    base = bifacial_infinite_sheds(data.bifacial)
    fraction = data.front_direct_near_shade_fraction
    if base["status"] != "PASS":
        return {
            "base": base,
            "near_shading": {
                "front_direct_near_shade_fraction": fraction,
                "occluder_categories": data.occluder_categories,
                "adjusted_poa_global_w_m2": 0.0,
                "adjusted_poa_front_w_m2": 0.0,
                "direct_beam_loss_w_m2": 0.0,
            },
        }

    direct_loss = base["poa_front_direct_incident_w_m2"] * fraction
    adjusted_front = max(0.0, base["poa_front_incident_w_m2"] - direct_loss)
    adjusted_global = max(
        0.0,
        base["poa_global_effective_w_m2"] - direct_loss,
    )

    return {
        "base": base,
        "near_shading": {
            "method": "direct_front_obstacle_adjustment_v1",
            "front_direct_near_shade_fraction": fraction,
            "occluder_categories": sorted(set(data.occluder_categories)),
            "direct_beam_loss_w_m2": direct_loss,
            "adjusted_poa_front_w_m2": adjusted_front,
            "adjusted_poa_global_w_m2": adjusted_global,
            "rear_irradiance_unchanged": True,
            "diffuse_irradiance_unchanged": True,
            "double_count_guard": "ARRAY_ROW_FORBIDDEN",
        },
    }
