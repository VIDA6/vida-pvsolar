"""Unified Master Catalog search/selection contracts."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from .models import Model, Identifier

CatalogKind = Literal["LOAD", "PV_MODULE", "INVERTER", "BATTERY"]
SortDirection = Literal["asc", "desc"]
CatalogStatus = Literal[
    "VERIFIED", "LEGACY_VERIFIED_SOURCE", "UNVERIFIED", "CONFLICTED",
    "DISCONTINUED", "OBSOLETE", "UNKNOWN",
]


class CatalogSearchRequest(Model):
    query: str | None = None
    manufacturer: str | None = None
    model: str | None = None
    status: CatalogStatus | None = None
    verified_only: bool = False
    source_type: str | None = None
    sort_by: str = "manufacturer"
    sort_direction: SortDirection = "asc"
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)

class ModuleSearchRequest(CatalogSearchRequest):
    series: str | None = None
    min_power_w: float | None = Field(default=None, ge=0)
    max_power_w: float | None = Field(default=None, ge=0)
    technology: str | None = None
    cell_type: str | None = None
    min_efficiency: float | None = Field(default=None, ge=0, le=1)
    max_efficiency: float | None = Field(default=None, ge=0, le=1)
    bifacial: bool | None = None
    min_voc: float | None = Field(default=None, ge=0)
    max_voc: float | None = Field(default=None, ge=0)
    min_vmp: float | None = Field(default=None, ge=0)
    max_vmp: float | None = Field(default=None, ge=0)
    min_isc: float | None = Field(default=None, ge=0)
    max_isc: float | None = Field(default=None, ge=0)
    max_system_voltage: float | None = Field(default=None, ge=0)


class InverterSearchRequest(CatalogSearchRequest):
    series: str | None = None
    inverter_type: str | None = None
    min_ac_power_kw: float | None = Field(default=None, ge=0)
    max_ac_power_kw: float | None = Field(default=None, ge=0)
    max_dc_voltage: float | None = Field(default=None, ge=0)
    phase: str | None = None
    mppt_count: int | None = Field(default=None, ge=1)
    battery_supported: bool | None = None
    grid_tied: bool | None = None
    off_grid: bool | None = None
    hybrid: bool | None = None


class BatterySearchRequest(CatalogSearchRequest):
    series: str | None = None
    chemistry: str | None = None
    min_nominal_kwh: float | None = Field(default=None, ge=0)
    max_nominal_kwh: float | None = Field(default=None, ge=0)
    min_usable_kwh: float | None = Field(default=None, ge=0)
    max_usable_kwh: float | None = Field(default=None, ge=0)
    voltage_class: str | None = None
    min_voltage: float | None = Field(default=None, ge=0)
    max_voltage: float | None = Field(default=None, ge=0)
    min_continuous_power_kw: float | None = Field(default=None, ge=0)
    max_continuous_power_kw: float | None = Field(default=None, ge=0)
    continuous_power: float | None = Field(
        default=None, ge=0,
        description="Backward-compatible minimum continuous power filter; prefer min_continuous_power_kw.",
    )
    bms_protocol: str | None = None


class LoadSearchRequest(CatalogSearchRequest):
    sector: str | None = None
    category: str | None = None
    subcategory: str | None = None
    device: str | None = None
    generic_name: str | None = None
    load_type: str | None = None
    min_power_w: float | None = Field(default=None, ge=0)
    max_power_w: float | None = Field(default=None, ge=0)
    voltage: float | None = Field(default=None, ge=0)
    phase: str | None = None
    motor_only: bool | None = None
    critical_only: bool | None = None


class CatalogSearchItem(Model):
    id: Identifier
    catalog_id: Identifier
    revision: int = Field(ge=1)
    kind: CatalogKind
    label: str
    subtitle: str | None = None
    badges: list[str] = Field(default_factory=list)
    key_specs: dict[str, Any] = Field(default_factory=dict)
    verification: str
    status: str
    confidence: str | None = None
    source_type: str | None = None
    source_reference: str | None = None
    source_document_hash: str | None = None
    source_document_revision: str | None = None
    source_confidence: str | None = None
    source_last_verified: datetime | None = None
    last_verified: datetime | None = None


class CatalogSearchResult(Model):
    items: list[CatalogSearchItem]
    total: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    has_more: bool
    custom_option: dict[str, str] = Field(
        default_factory=lambda: {
            "id": "CUSTOM",
            "label": "Custom / User Defined",
            "mode": "USER_DEFINED",
        }
    )


class CatalogSelectionRequest(Model):
    kind: CatalogKind
    catalog_id: Identifier
    revision: int = Field(ge=1)


class CatalogSelectionPin(Model):
    kind: CatalogKind
    catalog_id: Identifier
    revision: int = Field(ge=1)
    source_type: str | None = None
    verification: str
    selected_at: datetime
    snapshot: dict[str, Any]


class CustomProjectSelection(Model):
    kind: CatalogKind
    mode: Literal["USER_DEFINED"] = "USER_DEFINED"
    name: str
    specification: dict[str, Any]
    source_type: Literal["USER_INPUT"] = "USER_INPUT"
    verification: Literal["UNVERIFIED"] = "UNVERIFIED"
