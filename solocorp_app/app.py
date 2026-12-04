"""FastAPI application for the local AXIS shell (Phase 1).

Pages: CEO chat (placeholder), Modules, Task history, Settings.
Mutations: enable/disable a module, health check, save provider settings.

Everything here is server-rendered with Jinja and shipped with two small
static files; there is no SPA build step (design note §7). All mutations are
POST + redirect + GET, so a reload never re-submits a toggle.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, FastAPI, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

from . import APP_VERSION
from .ceo_loop import redact_brief_for_api
from .cost import estimate_from_store
from .live import live_status
from .provider import ProviderError
from .runtime import AppRuntime, UnknownModuleError
from .security import (
    CSRF_COOKIE,
    DEFAULT_HEADERS,
    check_origin,
    host_is_loopback,
    new_csrf_token,
    require_csrf,
)

PACKAGE_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = PACKAGE_DIR / "templates"
STATIC_DIR = PACKAGE_DIR / "static"

MODULE_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _endpoint_preview(provider: str, base_url: str) -> str | None:
    """Best-effort "where will this call go" for the Settings form."""

    from .llm import preview_endpoint

    try:
        return preview_endpoint(
            (provider or "").strip().lower(), (base_url or "").strip() or None
        )
    except Exception:  # noqa: BLE001 - a preview must not break the page
        return None


NAV_ITEMS = (
    {"key": "home", "href": "/", "label": "Home"},
    {"key": "chat", "href": "/chat", "label": "Chat"},
    {"key": "mcp", "href": "/mcp", "label": "MCP Catalog"},
    {"key": "tools", "href": "/tools", "label": "Tools"},
    {"key": "settings", "href": "/settings", "label": "Settings"},
)

# Fixed notice vocabulary: query strings never inject free text into a page.
NOTICES: dict[str, dict[str, str]] = {
    "module-enabled": {
        "kind": "ok",
        "text": "Module enabled — the app is starting its process now.",
    },
    "module-disabled": {
        "kind": "ok",
        "text": "Module disabled — the connection was closed and the config updated.",
    },
    "module-checked": {
        "kind": "ok",
        "text": "Health check finished — see the module status below.",
    },
    "module-unknown": {
        "kind": "error",
        "text": "That module is not declared in the registry config.",
    },
    "module-failed": {
        "kind": "error",
        "text": "The module could not be changed — see the status detail below.",
    },
    "provider-saved": {
        "kind": "ok",
        "text": "Provider settings saved. The credential is stored outside git.",
    },
    "provider-cleared": {
        "kind": "ok",
        "text": "Stored credential removed from the local credentials file.",
    },
    "provider-nothing": {
        "kind": "ok",
        "text": "No stored credential to remove — nothing changed.",
    },
    "provider-error": {
        "kind": "error",
        "text": "Provider settings were not saved — see the errors on the form.",
    },
}

templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def _short_ts(value: Any) -> str:
    """Render an ISO timestamp without the microseconds, or a dash."""

    if not isinstance(value, str) or not value:
        return "—"
    return value[:19].replace("T", " ")


templates.env.filters["short_ts"] = _short_ts


class LoopbackBoundary(BaseHTTPMiddleware):
    """Refuse non-loopback ``Host`` values and cross-site origins.

    Runs outside the router so a DNS-rebinding request is rejected before any
    handler touches the registry. The CSRF token is enforced separately as a
    per-route dependency (``require_csrf``).
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if not host_is_loopback(request.headers.get("host")):
            return JSONResponse(
                {
                    "detail": (
                        "AXIS only answers loopback Host headers "
                        "(127.0.0.1, localhost, ::1)."
                    )
                },
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        try:
            check_origin(request)
        except Exception:  # noqa: BLE001 - converted to an explicit 403 below
            return JSONResponse(
                {"detail": "cross-origin request refused"},
                status_code=status.HTTP_403_FORBIDDEN,
            )

        # Issue the token before the handler renders, so the first page load
        # already carries a usable hidden field (the cookie is only stored by
        # the browser once this response returns).
        existing_token = request.cookies.get(CSRF_COOKIE)
        token = existing_token or new_csrf_token()
        request.state.csrf_token = token

        response = await call_next(request)
        for name, value in DEFAULT_HEADERS.items():
            response.headers.setdefault(name, value)
        if existing_token != token:
            response.set_cookie(
                CSRF_COOKIE,
                token,
                httponly=True,
                samesite="strict",
                path="/",
            )
        return response


def create_app(
    runtime: AppRuntime | None = None,
    *,
    install_lifespan: bool = True,
    static_dir: Path | None = None,
) -> FastAPI:
    """Build the app. The app owns the runtime it is given.

    ``install_lifespan=False`` is for tests that drive the runtime themselves;
    the default lifespan starts the health poller and closes every module
    connection on shutdown.
    """

    app_runtime = runtime or AppRuntime()

    lifespan = None
    if install_lifespan:

        @asynccontextmanager
        async def lifespan(_app: FastAPI):
            app_runtime.start()
            try:
                yield
            finally:
                app_runtime.close()

    app = FastAPI(
        title="AXIS",
        version=APP_VERSION,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.runtime = app_runtime
    app.add_middleware(LoopbackBoundary)
    app.mount(
        "/static",
        StaticFiles(directory=str(static_dir or STATIC_DIR)),
        name="static",
    )

    _register_routes(app, app_runtime)
    return app


def _base_context(request: Request, active_page: str) -> dict[str, Any]:
    return {
        "request": request,
        "active_page": active_page,
        "nav": NAV_ITEMS,
        "app_version": APP_VERSION,
        "csrf_token": getattr(request.state, "csrf_token", "")
        or request.cookies.get(CSRF_COOKIE, ""),
    }


def _notice(request: Request) -> dict[str, str] | None:
    code = request.query_params.get("notice", "")
    return NOTICES.get(code)


def _task_view(task: dict[str, Any]) -> dict[str, Any]:
    task_id = str(task.get("task_id") or "")
    kind = str(
        task.get("task_type") or task.get("module") or task.get("dept") or "task"
    )
    when = str(task.get("completed_at") or task.get("created_at") or "")
    return {
        "task_id": task_id,
        "label": f"{kind} · {task_id[-6:]}" if task_id else kind,
        "status": str(task.get("status") or "unknown"),
        "when": when,
        "result_ref": task.get("result_ref"),
        "artifact_refs": list(task.get("artifact_refs") or []),
        "error_detail": task.get("error_detail"),
    }


def _orphan_pid_for_port(port: int) -> str | None:
    """Best-effort orphan PID holding *port* (health chip warning).

    Mirrors ``solocorp_app.__main__._find_pid_holding_port`` but lives in the
    app process so ``live_status``/``_home_context`` can surface a warning
    without starting a new server. Returns ``None`` when no orphan is found
    or the holder is this process itself.
    """

    me = str(os.getpid())
    if shutil.which("lsof"):
        try:
            proc = subprocess.run(
                ["lsof", "-i", f":{port}", "-sTCP:LISTEN", "-t"],
                capture_output=True,
                text=True,
                timeout=1.0,
            )
            if proc.returncode == 0:
                for line in proc.stdout.strip().splitlines():
                    pid = line.strip()
                    if pid.isdigit() and pid != me:
                        return pid
        except Exception:
            pass
    if shutil.which("ss"):
        try:
            proc = subprocess.run(
                ["ss", "-lptn", f"sport = :{port}"],
                capture_output=True,
                text=True,
                timeout=1.0,
            )
            m = re.search(r"pid=(\d+)", proc.stdout)
            if m and m.group(1) != me:
                return m.group(1)
        except Exception:
            pass
    return None


def _home_context(runtime: AppRuntime) -> dict[str, Any]:
    modules = runtime.modules()
    counts = runtime.counts()
    provider = runtime.provider.status()
    registry = runtime.registry_health()
    tasks = runtime.tasks()
    tasks = sorted(
        tasks,
        key=lambda task: str(task.get("completed_at") or task.get("created_at") or ""),
        reverse=True,
    )

    today = datetime.now().astimezone().date()
    groups: dict[str, list[dict[str, Any]]] = {}
    for task in tasks[:60]:
        view = _task_view(task)
        try:
            day = datetime.fromisoformat(view["when"]).astimezone().date()
        except (TypeError, ValueError):
            day = None
        if day == today:
            label = "วันนี้"
        elif day == today - timedelta(days=1):
            label = "เมื่อวาน"
        elif day is not None and day >= today - timedelta(days=7):
            label = "7 วันก่อน"
        else:
            label = "เก่ากว่า"
        groups.setdefault(label, []).append(view)

    order = ("วันนี้", "เมื่อวาน", "7 วันก่อน", "เก่ากว่า")
    task_groups = [
        {"label": label, "tasks": groups[label][:8]}
        for label in order
        if groups.get(label)
    ]

    artifacts: list[dict[str, str]] = []
    seen: set[str] = set()
    for task in tasks[:30]:
        refs = list(task.get("artifact_refs") or [])
        if task.get("result_ref"):
            refs.append(task["result_ref"])
        for ref in refs:
            path = str(ref)
            if path and path not in seen:
                seen.add(path)
                artifacts.append({"path": path, "name": Path(path).name or path})
    artifacts = artifacts[:6]

    connected_names = [
        str(module.get("name") or module.get("id"))
        for module in modules
        if module.get("observation") == "connected"
    ]
    provider_state = str(provider.get("state") or "unknown")

    if not registry.get("valid"):
        status_tone, status_label = "bad", "Registry ผิดพลาด"
    elif counts["error"]:
        status_tone, status_label = "warn", f"MCP ผิดพลาด {counts['error']}"
    elif provider_state != "configured":
        status_tone, status_label = "warn", "ยังไม่ตั้งค่า provider"
    elif counts["connected"] == 0:
        status_tone, status_label = "warn", "ยังไม่มี MCP เชื่อมต่อ"
    else:
        status_tone, status_label = "ok", "พร้อมใช้งาน"

    if not registry.get("valid") or counts["error"]:
        mcp_label = "MCP มีปัญหา"
    elif counts["connected"] == 0:
        mcp_label = "ยังไม่พร้อม"
    else:
        mcp_label = "MCP พร้อมใช้งาน"

    # F04 orphan guard: surface warning on health chip when another PID holds the app port
    orphan_pid: str | None = None
    orphan_warning: str | None = None
    try:
        env_port = int(os.environ.get("SOLOCORP_APP_PORT", "8766"))
    except ValueError:
        env_port = 8766
    try:
        orphan_pid = _orphan_pid_for_port(env_port)
    except Exception:
        orphan_pid = None
    if orphan_pid:
        orphan_warning = f"port {env_port} ถูกถือโดย PID {orphan_pid} — อาจเป็น orphan หลัง pipx uninstall"
        if status_tone != "bad":
            status_tone = "warn"
        status_label = f"{status_label} · {orphan_warning}"

    latest_task = _task_view(tasks[0]) if tasks else None
    pending_count = sum(
        1
        for task in tasks
        if str(task.get("status") or "") in {"pending", "running", "routed"}
    )
    return {
        "modules": modules,
        "counts": counts,
        "provider": provider,
        "registry": registry,
        "home": {
            "status_tone": status_tone,
            "status_label": status_label,
            "mcp_label": mcp_label,
            "connected_names": connected_names,
            "task_groups": task_groups,
            "latest_task": latest_task,
            "artifacts": artifacts,
            "task_count": len(tasks),
            "pending_count": pending_count,
            "provider_state": provider_state,
            "registry_ok": bool(registry.get("valid")),
            "orphan_pid": orphan_pid,
            "orphan_warning": orphan_warning,
        },
    }


def _render(
    request: Request,
    template: str,
    *,
    active_page: str,
    extra: dict[str, Any] | None = None,
    status_code: int = 200,
):
    context = _base_context(request, active_page)
    context["notice"] = _notice(request)
    context.update(extra or {})
    return templates.TemplateResponse(
        request=request,
        name=template,
        context=context,
        status_code=status_code,
    )


def _module_id_or_error(module_id: str) -> str:
    """Reject ids outside the registry's vocabulary before touching any file."""

    if not MODULE_ID_PATTERN.fullmatch(module_id or ""):
        raise UnknownModuleError(module_id)
    return module_id


def _redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=status.HTTP_303_SEE_OTHER)


def _register_routes(app: FastAPI, runtime: AppRuntime) -> None:
    reads = APIRouter()
    writes = APIRouter(dependencies=[Depends(require_csrf)])

    # ------------------------------------------------------------- CEO chat

    @reads.get("/", include_in_schema=False)
    def index(request: Request):
        ctx = _home_context(runtime)
        # Provide both the new `_home_context` shape and the legacy Phase-A
        # keys (status/tasks) so either template version renders. This keeps
        # the Phase-A light hero and the newer sidebar template working during
        # the rebrand transition.
        payload = live_status(runtime)
        extra = dict(ctx)
        extra.update(
            {
                "status": payload,
                "tasks": runtime.tasks()[:3],
            }
        )
        return _render(
            request,
            "home.html",
            active_page="home",
            extra=extra,
        )

    @reads.get("/chat", include_in_schema=False)
    def chat_page(request: Request):
        modules = runtime.modules()
        return _render(
            request,
            "chat.html",
            active_page="chat",
            extra={
                "modules": modules,
                "counts": runtime.counts(),
                "provider": runtime.provider.status(),
                "estimate": estimate_from_store(runtime.provider, ""),
                "turn": None,
                "brief": "",
                "chat_error": None,
            },
        )

    @writes.post("/chat", include_in_schema=False)
    async def submit_chat(request: Request):
        content_type = request.headers.get("content-type", "")
        accept = request.headers.get("accept", "")
        wants_json = "application/json" in accept and "text/html" not in accept
        brief_raw: Any = ""
        if "application/json" in content_type:
            wants_json = True
            try:
                data = await request.json()
            except Exception:  # noqa: BLE001 - malformed JSON is a 400, not a 500
                data = None
            if isinstance(data, dict):
                brief_raw = data.get("brief", "")
            else:
                brief_raw = ""
        else:
            form = await request.form()
            value = form.get("brief", "")
            brief_raw = value if isinstance(value, str) else ""
        trimmed = brief_raw.strip() if isinstance(brief_raw, str) else ""
        if not trimmed or len(trimmed) > 2000:
            err = {
                "code": "BRIEF_INVALID",
                "message": "brief must be 1-2000 characters",
                "hint": "พิมพ์ brief 1–2000 ตัวอักษรแล้วส่งใหม่",
            }
            if wants_json:
                return JSONResponse({"error": err}, status_code=400)
            return _render(
                request,
                "chat.html",
                active_page="chat",
                status_code=status.HTTP_400_BAD_REQUEST,
                extra={
                    "modules": runtime.modules(),
                    "counts": runtime.counts(),
                    "provider": runtime.provider.status(),
                    "estimate": estimate_from_store(runtime.provider, ""),
                    "turn": {
                        "task": None,
                        "route_reason": None,
                        "result": None,
                        "error": err,
                    },
                    "brief": redact_brief_for_api(trimmed),
                    "chat_error": "brief must be 1-2000 characters",
                },
            )
        try:
            turn = runtime.run_ceo_turn(trimmed)
        except ValueError:
            err = {
                "code": "BRIEF_INVALID",
                "message": "brief must be 1-2000 characters",
                "hint": "พิมพ์ brief 1–2000 ตัวอักษรแล้วส่งใหม่",
            }
            if wants_json:
                return JSONResponse({"error": err}, status_code=400)
            return _render(
                request,
                "chat.html",
                active_page="chat",
                status_code=status.HTTP_400_BAD_REQUEST,
                extra={
                    "modules": runtime.modules(),
                    "counts": runtime.counts(),
                    "provider": runtime.provider.status(),
                    "estimate": estimate_from_store(runtime.provider, ""),
                    "turn": {
                        "task": None,
                        "route_reason": None,
                        "result": None,
                        "error": err,
                    },
                    "brief": redact_brief_for_api(trimmed),
                    "chat_error": "brief must be 1-2000 characters",
                },
            )
        except OSError:
            if wants_json:
                return JSONResponse(
                    {"detail": "cannot write task record"},
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )
            return _render(
                request,
                "chat.html",
                active_page="chat",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                extra={
                    "modules": runtime.modules(),
                    "counts": runtime.counts(),
                    "provider": runtime.provider.status(),
                    "estimate": estimate_from_store(runtime.provider, ""),
                    "turn": None,
                    "brief": redact_brief_for_api(trimmed),
                    "chat_error": "cannot write task record",
                },
            )
        if wants_json:
            # P2-08: single-task echo must never carry the full brief.
            # Runtime already redacts, but re-apply here so a future
            # runtime change cannot re-open the leak. Raw stays on disk.
            task = turn.get("task") or {}
            if isinstance(task, dict) and "brief" in task:
                task = dict(task)
                task["brief"] = redact_brief_for_api(task.get("brief"))
            payload = dict(task) if isinstance(task, dict) else {}
            # Additive: the verified artifact detail and the provider turn are
            # part of the answer, not an implementation detail.
            payload["artifacts"] = turn.get("artifacts") or []
            payload["provider"] = turn.get("provider")
            payload["estimate"] = (turn.get("provider") or {}).get("estimate")
            return JSONResponse(payload, status_code=200)
        return _render(
            request,
            "chat.html",
            active_page="chat",
            extra={
                "modules": runtime.modules(),
                "counts": runtime.counts(),
                "provider": runtime.provider.status(),
                "estimate": (
                    (turn.get("provider") or {}).get("estimate")
                    or estimate_from_store(runtime.provider, "")
                ),
                "turn": turn,
                "brief": redact_brief_for_api(trimmed),
                "chat_error": None,
            },
        )

    # -------------------------------------------------------------- modules

    @reads.get("/modules", include_in_schema=False)
    def modules_page(request: Request):
        return _render(
            request,
            "modules.html",
            active_page="mcp",
            extra={
                "modules": runtime.modules(),
                "counts": runtime.counts(),
                "registry": runtime.registry_health(),
            },
        )

    @reads.get("/mcp", include_in_schema=False)
    def mcp_page(request: Request):
        return _render(
            request,
            "modules.html",
            active_page="mcp",
            extra={
                "modules": runtime.modules(),
                "counts": runtime.counts(),
                "registry": runtime.registry_health(),
            },
        )

    @writes.post("/modules/{module_id}/toggle", include_in_schema=False)
    async def toggle_module(request: Request, module_id: str):
        try:
            _module_id_or_error(module_id)
        except UnknownModuleError:
            return _redirect("/modules?notice=module-unknown")

        current = runtime.registry.module_config(module_id)
        if current is None:
            return _redirect("/modules?notice=module-unknown")

        enable = current.get("status") != "enabled"
        try:
            runtime.set_enabled(module_id, enable)
        except (UnknownModuleError, ProviderError, OSError, ValueError):
            return _redirect("/modules?notice=module-failed")

        code = "module-enabled" if enable else "module-disabled"
        return _redirect(f"/modules?notice={code}&module={module_id}")

    @writes.post("/modules/{module_id}/check", include_in_schema=False)
    async def check_module(request: Request, module_id: str):
        try:
            _module_id_or_error(module_id)
            runtime.check_health(module_id)
        except (UnknownModuleError, ValueError, OSError):
            return _redirect("/modules?notice=module-failed")
        return _redirect(f"/modules?notice=module-checked&module={module_id}")

    @writes.post("/modules/check-all", include_in_schema=False)
    async def check_all_modules(request: Request):
        runtime.check_all()
        return _redirect("/modules?notice=module-checked")

    @writes.post("/mcp/{module_id}/toggle", include_in_schema=False)
    async def toggle_module_mcp(request: Request, module_id: str):
        try:
            _module_id_or_error(module_id)
        except UnknownModuleError:
            return _redirect("/mcp?notice=module-unknown")
        current = runtime.registry.module_config(module_id)
        if current is None:
            return _redirect("/mcp?notice=module-unknown")
        enable = current.get("status") != "enabled"
        try:
            runtime.set_enabled(module_id, enable)
        except (UnknownModuleError, ProviderError, OSError, ValueError):
            return _redirect("/mcp?notice=module-failed")
        code = "module-enabled" if enable else "module-disabled"
        return _redirect(f"/mcp?notice={code}&module={module_id}")

    @writes.post("/mcp/{module_id}/check", include_in_schema=False)
    async def check_module_mcp(request: Request, module_id: str):
        try:
            _module_id_or_error(module_id)
            runtime.check_health(module_id)
        except (UnknownModuleError, ValueError, OSError):
            return _redirect("/mcp?notice=module-failed")
        return _redirect(f"/mcp?notice=module-checked&module={module_id}")

    @writes.post("/mcp/check-all", include_in_schema=False)
    async def check_all_modules_mcp(request: Request):
        runtime.check_all()
        return _redirect("/mcp?notice=module-checked")

    @reads.post("/api/chat/estimate", include_in_schema=False)
    async def api_chat_estimate(request: Request) -> JSONResponse:
        """Pre-run cost estimate for a brief (E7). Read-only, no provider call."""

        content_type = request.headers.get("content-type", "")
        brief: Any = ""
        if "application/json" in content_type:
            try:
                document = await request.json()
            except Exception:  # noqa: BLE001 - malformed body is a 400
                return JSONResponse(
                    {
                        "error": {
                            "code": "BRIEF_INVALID",
                            "message": "invalid JSON body",
                        }
                    },
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            if isinstance(document, dict):
                brief = document.get("brief", "")
        else:
            form = await request.form()
            brief = form.get("brief", "")
        if not isinstance(brief, str):
            return JSONResponse(
                {"error": {"code": "BRIEF_INVALID", "message": "brief must be text"}},
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if len(brief.strip()) > 2000:
            return JSONResponse(
                {
                    "error": {
                        "code": "BRIEF_INVALID",
                        "message": "brief must be 1-2000 characters",
                    }
                },
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        return JSONResponse(estimate_from_store(runtime.provider, brief.strip()))

    @reads.get("/api/modules", include_in_schema=False)
    def api_modules() -> JSONResponse:
        return JSONResponse(
            {
                "modules": runtime.modules(),
                "counts": runtime.counts(),
                "registry": runtime.registry_health(),
            }
        )

    @reads.get("/api/tools", include_in_schema=False)
    def api_tools() -> JSONResponse:
        """Read-only Tools catalog — ``GET /api/tools`` (Phase B B1).

        Loops ``runtime.modules()`` where ``observation == "connected"`` and
        asks the existing host client for ``tools/list`` with ``timeout=5.0``.
        Per-module ``try/except`` keeps one failing MCP from hiding the rest
        (fail-open). Never creates a new connection, never leaks
        ``command / api_key / brief`` — only ``id, name, status_text,
        tools[{name,description}], error`` leaves the process.

        Contract: ``{"modules": [{"id","name","status_text",
        "tools":[{"name","description"}],"error"}]}``
        """

        try:
            modules = runtime.tools_catalog()
        except Exception as exc:  # noqa: BLE001 - never 500 the poller
            return JSONResponse(
                {"modules": [], "error": f"{type(exc).__name__}: {exc}"[:200]}
            )
        safe: list[dict[str, Any]] = []
        for entry in modules:
            tools = entry.get("tools") if isinstance(entry.get("tools"), list) else []
            clean_tools: list[dict[str, str]] = []
            for tool in tools:  # type: ignore[union-attr]
                if not isinstance(tool, dict):
                    continue
                name = tool.get("name")
                if not isinstance(name, str) or not name:
                    continue
                desc = tool.get("description")
                if not isinstance(desc, str):
                    desc = ""
                clean_tools.append({"name": name, "description": desc})
            safe.append(
                {
                    "id": entry.get("id"),
                    "name": entry.get("name"),
                    "status_text": entry.get("status_text"),
                    "tools": clean_tools,
                    "error": entry.get("error"),
                }
            )
        return JSONResponse({"modules": safe})

    @reads.get("/api/home/summary", include_in_schema=False)
    def api_home_summary() -> JSONResponse:
        context = _home_context(runtime)
        home = context["home"]
        return JSONResponse(
            {
                "status_tone": home["status_tone"],
                "status_label": home["status_label"],
                "mcp_label": home["mcp_label"],
                "connected_names": home["connected_names"],
                "counts": context["counts"],
                "provider_state": home["provider_state"],
                "registry_ok": home["registry_ok"],
                "task_count": home["task_count"],
                "pending_count": home["pending_count"],
                "latest_task": home["latest_task"],
                "generated_at": datetime.now(timezone.utc).isoformat(
                    timespec="seconds"
                ),
            }
        )

    @reads.get("/api/home/terminal", include_in_schema=False)
    def api_home_terminal() -> JSONResponse:
        context = _home_context(runtime)
        home = context["home"]
        counts = context["counts"]
        provider = context["provider"]
        lines = [
            {"kind": "cmd", "text": "$ axis status --short"},
            {"kind": "info", "text": f"app        {APP_VERSION}"},
            {
                "kind": "ok" if home["registry_ok"] else "bad",
                "text": f"registry   {'valid' if home['registry_ok'] else 'invalid'}",
            },
            {
                "kind": "ok" if counts["connected"] else "warn",
                "text": (
                    f"modules    {counts['total']} total · "
                    f"{counts['connected']} connected · {counts['error']} error"
                ),
            },
            {
                "kind": "ok" if home["provider_state"] == "configured" else "warn",
                "text": f"provider   {home['provider_state']}",
            },
            {
                "kind": "ok" if not counts["error"] else "bad",
                "text": (
                    f"tasks      {home['task_count']} total · "
                    f"{home['pending_count']} pending"
                ),
            },
            {
                "kind": "info",
                "text": f"updated    {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            },
        ]
        return JSONResponse(
            {
                "generated_at": datetime.now(timezone.utc).isoformat(
                    timespec="seconds"
                ),
                "lines": lines,
            }
        )

    # ------------------------------------------------------------ live (PR2 Beta)

    @reads.get("/live", include_in_schema=False)
    def live_page(request: Request):
        payload = live_status(runtime)
        return _render(
            request,
            "live.html",
            active_page="live",
            extra={
                "status": payload,
                "modules": runtime.modules(),
            },
        )

    # PR2.1 D6: Beta เปิดแค่ 2 routes — /live + /api/live/status เท่านั้น
    # /api/sessions + /api/bus/queue ตัดออกจาก router (ลด surface ×3)
    # ฟังก์ชัน list_sessions / queue_depths ยังอยู่ให้ test ใช้ภายใน

    @reads.get("/api/live/status", include_in_schema=False)
    def api_live_status() -> JSONResponse:
        payload = live_status(runtime)
        response = JSONResponse(payload)
        response.headers["Cache-Control"] = "private, max-age=3"
        return response

    # ---------------------------------------------------------------- tasks

    @reads.get("/tasks", include_in_schema=False)
    def tasks_page(request: Request):
        tasks = runtime.tasks()
        return _render(
            request,
            "tasks.html",
            active_page="tasks",
            extra={"tasks": tasks, "task_count": len(tasks)},
        )

    @reads.get("/tools", include_in_schema=False)
    def tools_page(request: Request):
        return _render(
            request,
            "tools.html",
            active_page="tools",
            extra={
                "modules": runtime.modules(),
                "counts": runtime.counts(),
            },
        )

    # ------------------------------------------------------------- settings

    @reads.get("/settings", include_in_schema=False)
    def settings_page(request: Request, notice: str | None = None):
        return _render(
            request,
            "settings.html",
            active_page="settings",
            extra={
                "provider": runtime.provider.status(),
                "form": {
                    "errors": [],
                    "provider": "",
                    "model": "",
                    "base_url": "",
                    "preview": None,
                },
            },
        )

    @writes.post("/settings/provider", include_in_schema=False)
    async def save_provider(request: Request):
        form = await request.form()
        provider = str(form.get("provider", ""))
        model = str(form.get("model", ""))
        base_url = str(form.get("base_url", ""))
        api_key = str(form.get("api_key", ""))
        api_key_ref = str(form.get("api_key_ref", "") or "")
        preview = _endpoint_preview(provider, base_url)

        try:
            runtime.provider.save(
                provider=provider,
                model=model,
                base_url=base_url,
                api_key=api_key,
                api_key_ref=api_key_ref or None,
            )
        except ProviderError as exc:
            return _render(
                request,
                "settings.html",
                active_page="settings",
                status_code=status.HTTP_400_BAD_REQUEST,
                extra={
                    "provider": runtime.provider.status(),
                    "form": {
                        "errors": [str(exc)],
                        "provider": provider,
                        "model": model,
                        "base_url": base_url,
                        "preview": preview,
                    },
                },
            )
        except OSError as exc:
            return _render(
                request,
                "settings.html",
                active_page="settings",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                extra={
                    "provider": runtime.provider.status(),
                    "form": {
                        "errors": [f"cannot write provider config: {exc}"],
                        "provider": provider,
                        "model": model,
                        "base_url": base_url,
                        "preview": preview,
                    },
                },
            )

        return _redirect("/settings?notice=provider-saved")

    @writes.post("/settings/provider/clear-credential", include_in_schema=False)
    async def clear_credential(request: Request):
        # BUG-1 fix (QA 2026-11-12): load() raises ProviderError on a corrupt
        # config. Every other mutation in this file guards that; this route did
        # not, so a corrupt provider.json produced a bare 500 (PRD §9
        # violation). A broken config is a structured failure: render the
        # settings page with the error (400), never a 500.
        try:
            settings = runtime.provider.load()
        except ProviderError as exc:
            return _render(
                request,
                "settings.html",
                active_page="settings",
                status_code=status.HTTP_400_BAD_REQUEST,
                extra={
                    "provider": runtime.provider.status(),
                    "form": {
                        "errors": [str(exc)],
                        "provider": "",
                        "model": "",
                        "base_url": "",
                    },
                },
            )
        except OSError as exc:
            return _render(
                request,
                "settings.html",
                active_page="settings",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                extra={
                    "provider": runtime.provider.status(),
                    "form": {
                        "errors": [f"cannot clear credential: {exc}"],
                        "provider": "",
                        "model": "",
                        "base_url": "",
                    },
                },
            )
        ref = settings.api_key_ref if settings else None
        # BUG-2 fix: clear_credential() returns False when nothing was
        # removed (missing/corrupt credentials file, unknown slot). The old
        # code discarded the bool and always claimed "removed" — a success
        # reported for a no-op (PRD §9). Choose the notice from the bool.
        try:
            removed = runtime.provider.clear_credential(ref)
        except OSError as exc:
            return _render(
                request,
                "settings.html",
                active_page="settings",
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                extra={
                    "provider": runtime.provider.status(),
                    "form": {
                        "errors": [f"cannot clear credential: {exc}"],
                        "provider": "",
                        "model": "",
                        "base_url": "",
                    },
                },
            )
        if removed:
            return _redirect("/settings?notice=provider-cleared")
        return _redirect("/settings?notice=provider-nothing")

    # ---------------------------------------------------------------- health

    @reads.get("/healthz", include_in_schema=False)
    def healthz() -> JSONResponse:
        provider = runtime.provider.status()
        registry = runtime.registry_health()
        payload = {
            "status": "ok" if registry["valid"] else "degraded",
            "app_version": APP_VERSION,
            "provider_state": provider["state"],
            "registry_valid": registry["valid"],
            "modules": runtime.counts(),
        }
        return JSONResponse(payload, status_code=status.HTTP_200_OK)

    app.include_router(reads)
    app.include_router(writes)
