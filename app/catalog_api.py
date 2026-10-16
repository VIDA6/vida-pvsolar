"""Frontend-ready Master Catalog search and selection API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from .config import settings
from .platform.catalog_search import (
    BatterySearchRequest,
    CatalogSelectionRequest,
    CustomProjectSelection,
    InverterSearchRequest,
    LoadSearchRequest,
    ModuleSearchRequest,
)
from .services import catalog_search

router = APIRouter(prefix="/v1/catalog", tags=["catalog"])


def _request_error(exc: Exception) -> HTTPException:
    detail = str(exc) if isinstance(exc, (ValueError, TypeError)) else "Catalog request failed"
    return HTTPException(status_code=400, detail=detail)


@router.get("/health")
def catalog_health():
    return catalog_search.health(
        settings.equipment_db_path, settings.load_db_path
    )

@router.get("/modules/search")
def modules_search(req: ModuleSearchRequest = Depends()):
    try:
        return catalog_search.search_modules(
            settings.equipment_db_path, req
        ).model_dump(mode="json")
    except Exception as exc:
        raise _request_error(exc) from None


@router.get("/inverters/search")
def inverters_search(req: InverterSearchRequest = Depends()):
    try:
        return catalog_search.search_inverters(
            settings.equipment_db_path, req
        ).model_dump(mode="json")
    except Exception as exc:
        raise _request_error(exc) from None


@router.get("/batteries/search")
def batteries_search(req: BatterySearchRequest = Depends()):
    try:
        return catalog_search.search_batteries(
            settings.equipment_db_path, req
        ).model_dump(mode="json")
    except Exception as exc:
        raise _request_error(exc) from None

@router.get("/loads/search")
def loads_search(req: LoadSearchRequest = Depends()):
    try:
        return catalog_search.search_loads(
            settings.load_db_path, req
        ).model_dump(mode="json")
    except Exception as exc:
        raise _request_error(exc) from None


@router.get("/loads/taxonomy")
def loads_taxonomy(
    sector: str | None = None,
    category: str | None = None,
    subcategory: str | None = None,
):
    return catalog_search.load_taxonomy(
        settings.load_db_path,
        sector=sector,
        category=category,
        subcategory=subcategory,
    )


def _equipment_detail(
    expected_type: str,
    catalog_id: str,
    revision: int | None,
):
    result = catalog_search.resolve_equipment(
        settings.equipment_db_path, catalog_id, revision
    )
    if result is None or result.get("equipment_type") != expected_type:
        raise HTTPException(status_code=404, detail="Catalog record not found")
    return result

@router.get("/modules/{catalog_id}")
def module_detail(catalog_id: str, revision: int | None = None):
    return _equipment_detail("PV_MODULE", catalog_id, revision)


@router.get("/inverters/{catalog_id}")
def inverter_detail(catalog_id: str, revision: int | None = None):
    return _equipment_detail("INVERTER", catalog_id, revision)


@router.get("/batteries/{catalog_id}")
def battery_detail(catalog_id: str, revision: int | None = None):
    return _equipment_detail("BATTERY", catalog_id, revision)


@router.get("/loads/{catalog_id}")
def load_detail(catalog_id: str, revision: int | None = None):
    result = catalog_search.resolve_load(
        settings.load_db_path, catalog_id, revision
    )
    if result is None:
        raise HTTPException(status_code=404, detail="Load catalog record not found")
    return result


@router.post("/selection/pin")
def selection_pin(req: CatalogSelectionRequest):
    try:
        return catalog_search.pin_selection(
            settings.equipment_db_path,
            settings.load_db_path,
            kind=req.kind,
            catalog_id=req.catalog_id,
            revision=req.revision,
        ).model_dump(mode="json")
    except Exception as exc:
        raise _request_error(exc) from None

@router.post("/custom/validate")
def custom_validate(req: CustomProjectSelection):
    try:
        return catalog_search.validate_custom(req).model_dump(mode="json")
    except Exception as exc:
        raise _request_error(exc) from None
