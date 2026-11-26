"""HTTP surface for the independent VIDA AI panel."""
from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from . import (
    assistant_files,
    auth_service,
    chat_service,
    connector,
    llm_provider,
    payments,
    project_record,
    project_loads,
    project_views,
    records,
    settings,
    stage3_import,
    solarsanj_transfer,
    web_sources,
)
from .db import read
from .engineering import tool_catalog
from .errors import PanelError
from .frontend import FrontendSiteMiddleware, router as frontend_router
from .security import (
    SESSION_COOKIE,
    client_ip,
    is_admin,
    issue_session,
    origin_allowed,
    public_user,
    require_csrf,
    require_panel_header,
    revoke_session,
    revoke_user_sessions,
    user_from_session,
)
from .subscriptions import (
    cancel_subscription,
    extend_subscription,
    grant_trial,
    plans,
    subscription_view,
    update_plan,
)
from .tool_registry import equipment_catalog_diagnostic, equipment_catalog_state, list_registry

router = APIRouter(tags=["vida-ai-panel"])
STATIC = Path(__file__).with_name("static")
ASSET_NAMES = {
    "panel.css": "text/css; charset=utf-8",
    "panel.js": "text/javascript; charset=utf-8",
    "i18n.js": "text/javascript; charset=utf-8",
    "locales.json": "application/json",
    "vida-logo.png": "image/png",
}

_CSP = (
    "default-src 'self'; "
    "style-src 'self' https://fonts.bunny.net; "
    "font-src https://fonts.bunny.net; "
    "script-src 'self'; "
    "img-src 'self' data:; "
    "connect-src 'self'; "
    "base-uri 'none'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)


class EmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)


class EmailVerify(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str
    code: str = Field(min_length=6, max_length=6)


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    display_name: str | None = None
    theme: str | None = None
    ui_language: str | None = None


class ProjectWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str
    description: str = ""
    location_note: str = ""


class ProjectPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = None
    description: str | None = None
    location_note: str | None = None
    archived: bool | None = None


class ConversationWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str
    project_id: str | None = None


class ConversationPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str


class RecordFact(BaseModel):
    model_config = ConfigDict(extra="forbid")
    section: str
    key: str
    value: str | int | float


class RecordWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    facts: list[RecordFact]
    replace_solarsanj: bool = False


class RecordRestore(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)


class MessageWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = ""
    tool: str | None = None
    inputs: dict | None = None
    project_id: str | None = None
    language: str | None = None


class Stage3Import(BaseModel):
    model_config = ConfigDict(extra="forbid")
    conversation_id: str = Field(min_length=8, max_length=80)
    project_id: str | None = None
    data_version: str | None = Field(default=None, max_length=40)
    summary: dict | None = None
    items: list | None = None


class SolarSanjTransfer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account_id: str = Field(min_length=8, max_length=80)
    schema_version: str = Field(alias="schema", max_length=40)
    transfer_id: str = Field(pattern=r"^[a-f0-9]{32}$")
    step1: dict
    step2: dict
    step3: dict


class ChatTurnWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=1, max_length=8000)
    conversation_id: str | None = None
    title: str | None = None
    tool: str | None = None
    inputs: dict | None = None
    project_id: str | None = None
    language: str | None = None
    client_turn_id: str | None = Field(default=None, max_length=80)
    file_id: str | None = Field(default=None, max_length=80)
    workflow: dict | None = None


class AnalysisWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tool: str
    inputs: dict
    project_id: str | None = None
    conversation_id: str | None = None
    content: str | None = None


class CheckoutWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    plan: str
    gateway: str
    idempotency_key: str
    billing: dict | None = None


class PlanUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    price_irr: int | None = None
    quota_limit: int | None = None


class GrantWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    plan: str


class ExtendWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    days: int


class ApproveWrite(BaseModel):
    model_config = ConfigDict(extra="forbid")
    project_id: str


def panel_error_handler(request: Request, exc: PanelError):
    path = request.url.path
    code = exc.code if exc.code.replace("_", "").isalnum() else "LOGIN_FAILED"
    if "/auth/google/" in path:
        return RedirectResponse(f"/login?notice={code}", status_code=302)
    if path.endswith("/callback"):
        return RedirectResponse(f"/panel/app?notice={code}#/pay", status_code=302)
    return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status)


def register(app: FastAPI) -> None:
    # Serve the corrected SPA at the public VIDA AI domain root. Legacy /panel remains.
    app.add_middleware(FrontendSiteMiddleware)
    app.include_router(frontend_router)
    app.include_router(router)
    app.add_exception_handler(PanelError, panel_error_handler)


def _html(name: str) -> HTMLResponse:
    return HTMLResponse(
        (STATIC / name).read_text(encoding="utf-8"),
        headers={
            "Content-Security-Policy": _CSP,
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Cache-Control": "no-store",
        },
    )


def _cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=14 * 24 * 3600,
        httponly=True,
        secure=settings.cookie_secure(),
        samesite="lax",
        path="/",
    )


def _actor(request: Request, *, mutate: bool):
    if mutate:
        require_panel_header(request)
        origin_allowed(request)
    found = user_from_session(request.cookies.get(SESSION_COOKIE))
    if found is None:
        raise PanelError(401, "AUTH_REQUIRED", "برای ادامه وارد حساب VIDA AI شوید.")
    user, session = found
    if mutate:
        require_csrf(request, session)
    return user


def _admin(request: Request):
    user = _actor(request, mutate=request.method not in {"GET", "HEAD"})
    if not is_admin(user):
        from .security import audit

        audit("admin", "deny", actor_user_id=user["id"], ip=client_ip(request))
        raise PanelError(403, "ADMIN_REQUIRED", "دسترسی مدیریت ندارید.")
    return user


@router.get("/panel")
@router.get("/panel/")
@router.get("/panel/app")
def panel_page():
    return _html("panel.html")


@router.get("/panel/assets/{name}")
def panel_asset(name: str):
    media = ASSET_NAMES.get(name)
    if media is None:
        raise PanelError(404, "ASSET_NOT_FOUND", "پرونده پیدا نشد.")
    return FileResponse(STATIC / name, media_type=media, headers={"Cache-Control": "no-store"})


@router.get("/panel/api/status")
def status():
    return {
        "product": "VIDA AI",
        "independent_of_solarsanj": True,
        "email_login": auth_service.email_delivery_enabled(),
        "google_login": auth_service.google_enabled(),
        "payments": payments.payment_status(),
        "connector_ingest": bool(settings.connector_secret()),
        "connector_pull": settings.connector_api_base().startswith("https://") and bool(settings.connector_api_token()),
        "engineering_tools": [item["key"] for item in tool_catalog()],
        "tool_registry": [row["tool_id"] for row in list_registry()],
        "llm": llm_provider.provider_status(),
        "web_search": web_sources.public_status(),
        "files": assistant_files.capability(),
        "equipment_catalog": equipment_catalog_state(),
        "ui": {
            "corrected_spa": "/vida-ui",
            "legacy_panel": "/panel",
            "plans": [], "access_mode": "free",
            "trial_offer_in_ui": False,
            "one_time_project_sku_in_ui": False,
        },
        "unavailable_notice_fa": "قابلیت‌هایی که به موتور واقعی VIDA متصل نیستند در این پنل به‌عنوان ابزار فعال نمایش داده نمی‌شوند.",
    }


@router.post("/panel/api/auth/email/request")
def email_request(body: EmailRequest, request: Request):
    require_panel_header(request)
    origin_allowed(request)
    auth_service.request_email_code(body.email, client_ip(request))
    return JSONResponse(
        {"ok": True, "message": "کد شش‌رقمی ورود ارسال شد."},
        status_code=202,
    )


@router.post("/panel/api/auth/email/verify")
def email_verify(body: EmailVerify, request: Request):
    require_panel_header(request)
    origin_allowed(request)
    user_id = auth_service.verify_email_code(body.email, body.code, client_ip(request))
    token, csrf = issue_session(user_id, request.headers.get("user-agent"))
    with read() as connection:
        user = connection.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    response = JSONResponse({"ok": True, "csrf_token": csrf, "user": public_user(user)})
    _cookie(response, token)
    return response


@router.get("/panel/api/auth/google/start")
def google_start():
    state = auth_service.create_google_state()
    return RedirectResponse(auth_service.google_start_url(state), status_code=302)


@router.get("/panel/api/auth/google/callback")
def google_callback(request: Request, code: str | None = None, state: str | None = None):
    if not code or not state:
        raise PanelError(401, "GOOGLE_CALLBACK_INCOMPLETE", "بازگشت از گوگل کامل نبود. دوباره وارد شوید.")
    user_id = auth_service.finish_google_login(code, state, client_ip(request))
    token, _csrf = issue_session(user_id, request.headers.get("user-agent"))
    response = RedirectResponse("/dashboard", status_code=302)
    _cookie(response, token)
    return response


@router.post("/panel/api/auth/logout")
def logout(request: Request):
    require_panel_header(request)
    origin_allowed(request)
    found = user_from_session(request.cookies.get(SESSION_COOKIE))
    if found is not None:
        require_csrf(request, found[1])
    revoke_session(request.cookies.get(SESSION_COOKIE))
    response = JSONResponse({"ok": True})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/panel/api/session")
def session(request: Request):
    user = _actor(request, mutate=False)
    return {"user": public_user(user), "subscription": subscription_view(user), "csrf_token": user_from_session(request.cookies.get(SESSION_COOKIE))[1]["csrf_token"]}


@router.patch("/panel/api/account")
def account(body: ProfileUpdate, request: Request):
    user = _actor(request, mutate=True)
    auth_service.update_profile(
        user["id"],
        display_name=body.display_name,
        theme=body.theme,
        ui_language=body.ui_language,
    )
    with read() as connection:
        fresh = connection.execute("SELECT * FROM users WHERE id = ?", (user["id"],)).fetchone()
    return {"user": public_user(fresh)}


@router.get("/panel/api/dashboard")
def dashboard(request: Request):
    return records.dashboard(_actor(request, mutate=False))


@router.get("/panel/api/projects")
def projects(request: Request):
    user = _actor(request, mutate=False)
    return {"projects": records.list_projects(user["id"])}


@router.post("/panel/api/projects")
def project_create(body: ProjectWrite, request: Request):
    user = _actor(request, mutate=True)
    return records.create_project(user["id"], body.name, body.description, body.location_note)


@router.get("/panel/api/projects/{project_id}")
def project_get(project_id: str, request: Request):
    user = _actor(request, mutate=False)
    return records.get_project(user["id"], project_id)


@router.patch("/panel/api/projects/{project_id}")
def project_patch(project_id: str, body: ProjectPatch, request: Request):
    user = _actor(request, mutate=True)
    return records.update_project(user["id"], project_id, body.model_dump(exclude_unset=True))


@router.get("/panel/api/projects/{project_id}/record")
def project_record_get(project_id: str, request: Request):
    user = _actor(request, mutate=False)
    return project_record.get_record(user["id"], project_id)


@router.put("/panel/api/projects/{project_id}/record")
def project_record_put(project_id: str, body: RecordWrite, request: Request):
    user = _actor(request, mutate=True)
    return project_record.put_facts(
        user["id"],
        project_id,
        [item.model_dump() for item in body.facts],
        replace_solarsanj=body.replace_solarsanj,
    )


@router.post("/panel/api/projects/{project_id}/record/restore")
def project_record_restore(project_id: str, body: RecordRestore, request: Request):
    user = _actor(request, mutate=True)
    return project_record.restore(user["id"], project_id, body.revision)


@router.get("/panel/api/conversations")
def conversations(request: Request, q: str | None = None):
    user = _actor(request, mutate=False)
    return {"conversations": records.list_conversations(user["id"], q)}


@router.patch("/panel/api/conversations/{conversation_id}")
def conversation_rename(conversation_id: str, body: ConversationPatch, request: Request):
    user = _actor(request, mutate=True)
    saved = records.rename_conversation(user["id"], conversation_id, body.title)
    return {"id": saved["id"], "title": saved["title"], "project_id": saved["project_id"]}


@router.delete("/panel/api/conversations/{conversation_id}")
def conversation_delete(conversation_id: str, request: Request):
    user = _actor(request, mutate=True)
    return records.delete_conversation(user["id"], conversation_id)


@router.post("/panel/api/conversations")
def conversation_create(body: ConversationWrite, request: Request):
    user = _actor(request, mutate=True)
    return records.create_conversation(user["id"], body.title, body.project_id)


@router.get("/panel/api/conversations/{conversation_id}")
def conversation_get(conversation_id: str, request: Request):
    user = _actor(request, mutate=False)
    return records.get_conversation(user["id"], conversation_id)


@router.post("/panel/api/conversations/{conversation_id}/messages")
def conversation_message(conversation_id: str, body: MessageWrite, request: Request):
    user = _actor(request, mutate=True)
    if body.tool and body.inputs is not None:
        return records.execute_analysis(
            user,
            tool_key=body.tool,
            inputs=body.inputs or {},
            project_id=body.project_id,
            conversation_id=conversation_id,
            user_message=body.content,
        )
    result = chat_service.chat_turn(
        user,
        conversation_id=conversation_id,
        content=body.content,
        preferred_tool=body.tool,
        project_id=body.project_id,
        language=body.language,
        inputs=body.inputs,
    )
    return result["conversation"] if body.tool is None and body.inputs is None else result


@router.get("/panel/api/projects/{project_id}/views")
def project_view_state(project_id: str, request: Request):
    user = _actor(request, mutate=False)
    return project_views.get(user["id"],project_id)


@router.get("/panel/api/projects/{project_id}/views/roof-preview")
async def project_roof_preview(project_id: str, request: Request):
    user = _actor(request, mutate=False)
    return await project_views.preview(user["id"], project_id)


@router.post("/panel/api/projects/{project_id}/views/layout")
def project_layout_save(project_id: str, body: dict, request: Request):
    user = _actor(request, mutate=True)
    return project_views.save(user["id"],project_id,body)


@router.get("/panel/api/projects/{project_id}/views/layout.obj")
def project_layout_obj(project_id: str, request: Request):
    user = _actor(request, mutate=False)
    return Response(project_views.obj(user["id"],project_id),media_type="text/plain",headers={"Content-Disposition":'attachment; filename="vida-project-layout.obj"',"Cache-Control":"no-store"})


@router.get("/panel/api/projects/{project_id}/loads")
def project_load_page(project_id: str, request: Request, offset: int = 0, limit: int = 50):
    user = _actor(request, mutate=False)
    return project_loads.page(user["id"],project_id,offset=offset,limit=limit)


@router.post("/panel/api/solarsanj/project-transfer")
def solarsanj_project_transfer(body: SolarSanjTransfer, request: Request):
    user = _actor(request, mutate=True)
    return solarsanj_transfer.receive(user, body.model_dump(by_alias=True))


@router.post("/panel/api/solarsanj/stage3")
def stage3_import_endpoint(body: Stage3Import, request: Request):
    """Store one calculator3 snapshot for the signed-in user's conversation."""
    user = _actor(request, mutate=True)
    return stage3_import.attach_stage3(
        user,
        conversation_id=body.conversation_id,
        project_id=body.project_id,
        payload=body.model_dump(),
    )


@router.post("/panel/api/chat")
async def chat_endpoint(body: ChatTurnWrite, request: Request):
    """Intelligent chat entry: orchestrator → tool registry → engineering engines."""
    user = _actor(request, mutate=True)
    conversation_id = body.conversation_id
    if not conversation_id:
        created = records.create_conversation(
            user["id"],
            body.title or (body.content[:80] if body.content else "VIDA chat"),
            body.project_id,
            initial_turn_id=chat_service._normalize_turn_id(body.client_turn_id),
        )
        conversation_id = created["id"]
    arguments = {
        "conversation_id": conversation_id,
        "content": body.content,
        "preferred_tool": body.tool,
        "project_id": body.project_id,
        "language": body.language,
        "inputs": body.inputs,
        "client_turn_id": body.client_turn_id,
        "file_id": body.file_id,
        "workflow": body.workflow,
    }
    if "text/event-stream" in (request.headers.get("accept") or ""):
        return StreamingResponse(
            chat_service.stream_turn(user, **arguments),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    return chat_service.chat_turn(user, **arguments)


@router.post("/panel/api/files")
def upload_assistant_file(request: Request, file: UploadFile = File(...)):
    """Store one chat file for the signed-in user. Another user's id cannot read it."""
    user = _actor(request, mutate=True)
    return assistant_files.store(user["id"], file.filename or "", file.file.read(assistant_files.max_bytes() + 1))


@router.get("/panel/api/files/{file_id}")
def download_assistant_file(file_id: str, request: Request):
    user = _actor(request, mutate=False)
    filename, media_type, payload = assistant_files.read_bytes(user["id"], file_id)
    return Response(
        content=payload,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.delete("/panel/api/files/{file_id}")
def delete_assistant_file(file_id: str, request: Request):
    user = _actor(request, mutate=True)
    return assistant_files.delete_owned(user["id"], file_id)


@router.get("/panel/api/engineering/tools")
def engineering_tools(request: Request):
    _actor(request, mutate=False)
    return {"tools": tool_catalog(), "registry": list_registry()}


@router.get("/panel/api/tools/registry")
def tools_registry(request: Request):
    _actor(request, mutate=False)
    from .workflows import capabilities
    return {"tools": list_registry(), "workflow": capabilities()}


@router.post("/panel/api/engineering/run")
def engineering_run(body: AnalysisWrite, request: Request):
    user = _actor(request, mutate=True)
    return records.execute_analysis(
        user,
        tool_key=body.tool,
        inputs=body.inputs,
        project_id=body.project_id,
        conversation_id=body.conversation_id,
        user_message=body.content,
    )


@router.get("/panel/api/analyses")
def analyses(request: Request):
    user = _actor(request, mutate=False)
    return {"analyses": records.list_analyses(user["id"])}


@router.get("/panel/api/analyses/{analysis_id}")
def analysis_get(analysis_id: str, request: Request):
    user = _actor(request, mutate=False)
    return records.get_analysis(user["id"], analysis_id)


@router.get("/panel/api/analyses/{analysis_id}/report")
def analysis_report(analysis_id: str, request: Request):
    user = _actor(request, mutate=False)
    item = records.get_analysis(user["id"], analysis_id)
    return Response(
        item["report_markdown"],
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="vida-analysis-{analysis_id[:12]}.md"'},
    )


@router.get("/panel/api/plans")
def plan_list(request: Request):
    _actor(request, mutate=False)
    return {"plans": plans(), "payments": payments.payment_status()}


@router.get("/panel/api/plans/public")
def plan_list_public():
    """Public catalog for the corrected pricing UI. No one-time $79 SKU. No trial offer."""
    catalog = plans()
    return {
        "currency": "USD",
        "trial_days": 0,
        "plans": catalog,
        "excluded_skus": ["one_time", "one_time_project"],
        "payments": payments.payment_status(),
        "note": "VIDA is free. No purchase or subscription is required.",
    }


@router.get("/panel/api/subscription")
def subscription(request: Request):
    user = _actor(request, mutate=False)
    return subscription_view(user)


@router.post("/panel/api/payments/checkout")
def checkout(body: CheckoutWrite, request: Request):
    user = _actor(request, mutate=True)
    return payments.start_checkout(
        user,
        plan_key=body.plan,
        gateway=body.gateway,
        idempotency_key=body.idempotency_key,
        billing=body.billing,
        callback_base=settings.public_base_url(),
    )


@router.get("/panel/api/payments/{gateway}/callback")
def payment_callback(gateway: str, request: Request):
    authority = request.query_params.get("Authority") or request.query_params.get("authority") or ""
    status = (request.query_params.get("Status") or request.query_params.get("status") or "").upper()
    success = request.query_params.get("success")
    if gateway == "zarinpal":
        reported_ok = status == "OK"
    else:
        reported_ok = status not in {"NOK", "FAILED", "CANCELLED"} and (status in {"", "OK", "SUCCESS", "100"} or success in {"1", "true"})
    result = payments.handle_callback(gateway, authority, reported_ok)
    code = "activated" if result.get("created_subscription") else result["status"]
    return RedirectResponse(f"/panel/app?notice={code}#/transactions", status_code=302)


@router.get("/panel/api/transactions")
def transactions(request: Request):
    user = _actor(request, mutate=False)
    return {"transactions": payments.list_transactions(user["id"])}


@router.post("/panel/api/connectors/solarsanj/requests")
async def connector_ingest(request: Request):
    raw = await request.body()
    return JSONResponse(
        connector.ingest(
            raw,
            request.headers.get("x-vida-timestamp"),
            request.headers.get("x-vida-signature"),
            client_ip(request),
        ),
        status_code=202,
    )


@router.get("/panel/api/connectors/solarsanj")
def connector_list(request: Request):
    return connector.list_requests(_actor(request, mutate=False))


@router.post("/panel/api/connectors/solarsanj/{request_id}/approve")
def connector_approve(request_id: str, body: ApproveWrite, request: Request):
    return connector.approve(_actor(request, mutate=True), request_id, body.project_id)


@router.post("/panel/api/connectors/solarsanj/grants/{grant_id}/revoke")
def connector_revoke(grant_id: str, request: Request):
    return connector.revoke(_actor(request, mutate=True), grant_id)


@router.post("/panel/api/connectors/solarsanj/grants/{grant_id}/pull")
def connector_pull(grant_id: str, request: Request):
    return connector.pull(_actor(request, mutate=True), grant_id)


@router.get("/panel/api/admin/overview")
def admin_overview(request: Request):
    _admin(request)
    with read() as connection:
        users = connection.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        active = connection.execute(
            "SELECT COUNT(*) AS n FROM subscriptions WHERE status = 'active'"
        ).fetchone()["n"]
        runs = connection.execute("SELECT COUNT(*) AS n FROM usage_events").fetchone()["n"]
        tx = connection.execute("SELECT COUNT(*) AS n FROM transactions").fetchone()["n"]
    services = status()
    services["web_search"] = web_sources.status()
    services["files"] = assistant_files.capability_diagnostic()
    services["equipment_catalog"] = equipment_catalog_diagnostic()
    return {
        "users": users,
        "active_subscriptions": active,
        "engineering_runs": runs,
        "transactions": tx,
        "services": services,
    }


@router.get("/panel/api/admin/users")
def admin_users(request: Request):
    _admin(request)
    with read() as connection:
        rows = connection.execute(
            "SELECT id, email, display_name, role, disabled, created_at FROM users ORDER BY created_at DESC LIMIT 200"
        ).fetchall()
    return {"users": [dict(row) for row in rows]}


@router.post("/panel/api/admin/users/{user_id}/disable")
def admin_disable(user_id: str, request: Request):
    actor = _admin(request)
    if actor["id"] == user_id:
        raise PanelError(409, "CANNOT_DISABLE_SELF", "نمی‌توانید حساب خودتان را غیرفعال کنید.")
    with read() as connection:
        row = connection.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise PanelError(404, "USER_NOT_FOUND", "کاربر پیدا نشد.")
    from .db import iso, transaction

    with transaction() as connection:
        connection.execute(
            "UPDATE users SET disabled = 1, updated_at = ? WHERE id = ?",
            (iso(), user_id),
        )
        revoke_user_sessions(user_id, connection)
    return {"ok": True}


@router.post("/panel/api/admin/users/{user_id}/enable")
def admin_enable(user_id: str, request: Request):
    _admin(request)
    from .db import iso, transaction

    with transaction() as connection:
        updated = connection.execute(
            "UPDATE users SET disabled = 0, updated_at = ? WHERE id = ?",
            (iso(), user_id),
        )
        if updated.rowcount != 1:
            raise PanelError(404, "USER_NOT_FOUND", "کاربر پیدا نشد.")
    return {"ok": True}


@router.get("/panel/api/admin/subscriptions")
def admin_subscriptions(request: Request):
    _admin(request)
    with read() as connection:
        rows = connection.execute(
            """
            SELECT s.id, s.user_id, u.email, s.plan_key, s.status, s.activated_at, s.expires_at,
                   s.quota_used, s.source, s.created_at
            FROM subscriptions s JOIN users u ON u.id = s.user_id
            ORDER BY s.created_at DESC LIMIT 200
            """
        ).fetchall()
    return {"subscriptions": [dict(row) for row in rows]}


@router.post("/panel/api/admin/subscriptions/grant")
def admin_grant(body: GrantWrite, request: Request):
    actor = _admin(request)
    subscription_id = grant_trial(actor["id"], body.user_id, body.plan)
    return {"subscription_id": subscription_id, "source": "trial"}


@router.post("/panel/api/admin/subscriptions/{subscription_id}/cancel")
def admin_cancel(subscription_id: str, request: Request):
    actor = _admin(request)
    cancel_subscription(actor["id"], subscription_id)
    return {"ok": True}


@router.post("/panel/api/admin/subscriptions/{subscription_id}/extend")
def admin_extend(subscription_id: str, body: ExtendWrite, request: Request):
    actor = _admin(request)
    extend_subscription(actor["id"], subscription_id, body.days)
    return {"ok": True}


@router.get("/panel/api/admin/transactions")
def admin_transactions(request: Request):
    _admin(request)
    with read() as connection:
        rows = connection.execute(
            """
            SELECT id, user_id, plan_key, gateway, amount_minor, currency, status,
                   settlement_mode, subscription_id, created_at, failure_reason
            FROM transactions ORDER BY created_at DESC LIMIT 200
            """
        ).fetchall()
    return {"transactions": [dict(row) for row in rows]}


@router.put("/panel/api/admin/plans/{plan_key}")
def admin_plan(plan_key: str, body: PlanUpdate, request: Request):
    actor = _admin(request)
    return update_plan(plan_key, price_irr=body.price_irr, quota_limit=body.quota_limit, actor_id=actor["id"])


@router.get("/panel/api/admin/security-events")
def admin_events(request: Request):
    _admin(request)
    with read() as connection:
        rows = connection.execute(
            """
            SELECT id, created_at, event, outcome, actor_user_id, ip
            FROM security_events ORDER BY created_at DESC LIMIT 100
            """
        ).fetchall()
    return {"events": [dict(row) for row in rows]}
