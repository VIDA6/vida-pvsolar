"""Whop onboarding retired; Auth0 OAuth and MCP remain independent."""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter(tags=["chatgpt-connect"])

@router.get("/connect/continue")
@router.get("/connect/whop/callback")
async def retired_whop_connect():
    return JSONResponse({"detail": "Whop connection has been discontinued. Sign in through VIDA Auth0."}, status_code=410, headers={"Cache-Control": "no-store"})
