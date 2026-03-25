from __future__ import annotations

from contextlib import asynccontextmanager
import json
from pathlib import Path
from urllib.parse import urlencode

from fastapi import Body, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from ma_legal.config import frontend_dist_dir, layout_dir, session_cookie_name, static_dir, template_dir
from ma_legal.database import (
    create_template,
    ensure_database,
    get_template,
    list_audits,
    list_drafts,
    list_matters,
    list_users,
    publish_template,
    update_template_placeholders,
)
from ma_legal.docx_tools import inspect_template_docx
from ma_legal.layout_registry import (
    approve_layout_template,
    ensure_layout_schemas,
    get_layout_template,
    get_layout_template_summary,
    layout_status,
    list_layout_template_summaries,
    list_layout_templates,
    save_layout_template_schema,
)
from ma_legal.services import (
    create_matter_workspace,
    ensure_role,
    generate_draft_for_matter,
    generate_follow_up_for_matter,
    get_blob_download,
    get_matter_detail_payload,
    get_user_or_none,
    list_matter_summaries,
    run_matter_extraction,
    save_matter_fields,
)
from ma_legal.storage import ensure_storage, save_blob


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_storage()
    ensure_database()
    ensure_layout_schemas()
    yield


app = FastAPI(title="M&A Legal Template-Fill Python MVP", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=static_dir()), name="static")
templates = Jinja2Templates(directory=str(template_dir()))


def _redirect(path: str, **params: str) -> RedirectResponse:
    target = path
    if params:
        target = f"{path}?{urlencode(params)}"
    return RedirectResponse(target, status_code=303)


def current_user(request: Request) -> dict | None:
    return get_user_or_none(request.cookies.get(session_cookie_name()))


def require_role(request: Request, role: str) -> dict:
    return ensure_role(current_user(request), role)


def _api_user(request: Request) -> dict:
    user = current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required.")
    return user


def _api_role(request: Request, role: str) -> dict:
    user = _api_user(request)
    if user["role"] != role:
        raise HTTPException(status_code=403, detail=f"Forbidden for role {user['role']}.")
    return user


def _translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, PermissionError):
        message = str(exc) or "Authentication required."
        status_code = 403 if "Forbidden" in message else 401
        return HTTPException(status_code=status_code, detail=message)
    if isinstance(exc, ValueError):
        message = str(exc)
        if "not found" in message.lower():
            return HTTPException(status_code=404, detail=message)
        return HTTPException(status_code=400, detail=message)
    return HTTPException(status_code=500, detail=str(exc) or "Internal server error.")


def _frontend_index_path() -> Path:
    return frontend_dist_dir() / "index.html"


def frontend_build_available() -> bool:
    return _frontend_index_path().exists()


def _frontend_response() -> Response:
    index_path = _frontend_index_path()
    if index_path.exists():
        return FileResponse(index_path)
    return HTMLResponse(
        (
            "<h1>Frontend build not found</h1>"
            "<p>Run <code>npm --prefix frontend install</code> and "
            "<code>npm --prefix frontend run build</code> to serve the React app.</p>"
        ),
        status_code=503,
    )


def _frontend_file_response(full_path: str) -> Response:
    dist_dir = frontend_dist_dir().resolve()
    candidate = (dist_dir / full_path).resolve()
    try:
        candidate.relative_to(dist_dir)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Asset not found.") from exc

    if not candidate.exists() or not candidate.is_file():
        raise HTTPException(status_code=404, detail="Asset not found.")
    return FileResponse(candidate)


def _combine_field_rows(template: dict | None, matter: dict | None) -> list[dict]:
    if not template or not matter:
        return []
    field_map = {field["key"]: field for field in matter["current_fields"]}
    rows = []
    for placeholder in template["placeholders"]:
        rows.append(
            {
                "placeholder": placeholder,
                "field": field_map.get(
                    placeholder["key"],
                    {
                        "key": placeholder["key"],
                        "value": "",
                        "found": False,
                        "status": "missing",
                        "confidence": 0,
                        "evidence_quote": "",
                        "notes": "",
                    },
                ),
            }
        )
    return rows


def _status_class(status: str) -> str:
    if status in {"published", "confirmed", "filled", "final", "ready"}:
        return "pill success"
    if status in {"ambiguous", "draft", "preview"}:
        return "pill warning"
    if status in {"missing", "invalid_json"}:
        return "pill danger"
    return "pill"


templates.env.globals["status_class"] = _status_class


def _render_legacy_login(request: Request, notice: str | None = None) -> Response:
    if current_user(request):
        return _redirect("/")
    return templates.TemplateResponse(
        name="login.html",
        request=request,
        context={"users": list_users(), "notice": notice},
    )


def _render_legacy_dashboard(
    request: Request,
    template_id: str | None = None,
    matter_id: str | None = None,
    notice: str | None = None,
    error: str | None = None,
) -> Response:
    user = current_user(request)
    if not user:
        return _redirect("/legacy/login")

    all_templates = list_layout_templates()
    matters = list_matters()
    selected_template = (
        next((template for template in all_templates if template["id"] == template_id), None)
        if template_id
        else (all_templates[0] if all_templates else None)
    )
    selected_matter = (
        next((matter for matter in matters if matter["id"] == matter_id), None)
        if matter_id
        else (matters[0] if matters else None)
    )
    selected_matter_template = (
        get_layout_template(selected_matter["template_version_id"]) if selected_matter else None
    )
    detail = get_matter_detail_payload(selected_matter["id"]) if selected_matter else None

    return templates.TemplateResponse(
        name="dashboard.html",
        request=request,
        context={
            "user": user,
            "notice": notice,
            "error": error,
            "templates": all_templates,
            "published_templates": all_templates,
            "selected_template": selected_template,
            "matters": matters,
            "selected_matter": selected_matter,
            "selected_matter_template": selected_matter_template,
            "selected_matter_email": detail["source_email"] if detail else "",
            "matter_field_rows": _combine_field_rows(selected_matter_template, selected_matter),
            "matter_drafts": detail["drafts"] if detail else [],
            "matter_audits": detail["audits"] if detail else [],
            "layout_status": layout_status(),
            "layout_directory": str(layout_dir()),
        },
    )


@app.get("/legacy/login", response_class=HTMLResponse)
def legacy_login_page(request: Request, notice: str | None = None) -> Response:
    return _render_legacy_login(request, notice)


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, notice: str | None = None) -> Response:
    if frontend_build_available():
        return _frontend_response()
    return _render_legacy_login(request, notice)


@app.post("/session")
def session_handler(intent: str = Form(default="login"), user_id: str = Form(default="")) -> Response:
    if intent == "logout":
        response = _redirect("/login", notice="Signed out.")
        response.delete_cookie(session_cookie_name(), path="/")
        return response

    user = get_user_or_none(user_id)
    if not user:
        return _redirect("/login", notice="Unknown user.")

    response = _redirect("/")
    response.set_cookie(session_cookie_name(), user["id"], httponly=True, samesite="lax", path="/")
    return response


@app.get("/legacy", response_class=HTMLResponse)
def legacy_dashboard(
    request: Request,
    template_id: str | None = None,
    matter_id: str | None = None,
    notice: str | None = None,
    error: str | None = None,
) -> Response:
    return _render_legacy_dashboard(request, template_id, matter_id, notice, error)


@app.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    template_id: str | None = None,
    matter_id: str | None = None,
    notice: str | None = None,
    error: str | None = None,
) -> Response:
    if frontend_build_available():
        return _frontend_response()
    return _render_legacy_dashboard(request, template_id, matter_id, notice, error)


@app.post("/templates/import")
async def import_template(
    request: Request,
    name: str = Form(...),
    version: str = Form(...),
    template_file: UploadFile = File(...),
) -> Response:
    try:
        user = require_role(request, "admin")
        if not template_file.filename or not template_file.filename.endswith(".docx"):
            raise ValueError("Only DOCX templates are supported.")
        payload = await template_file.read()
        inspection = inspect_template_docx(payload)
        docx_blob_id = save_blob(
            data=payload,
            filename=template_file.filename,
            mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            kind="template",
        )
        placeholders = []
        from uuid import uuid4

        for placeholder in inspection["placeholders"]:
            placeholders.append({"id": f"placeholder_{uuid4()}", **placeholder})
        template_id = create_template(
            name=name.strip(),
            version=version.strip(),
            docx_blob_id=docx_blob_id,
            token_texts=inspection["token_texts"],
            placeholders=placeholders,
            created_by=user["id"],
        )
        return _redirect("/", template_id=template_id, notice="Template imported. Review every placeholder before publish.")
    except Exception as exc:
        return _redirect("/", error=str(exc))


@app.post("/templates/{template_id}/placeholders")
async def save_template_placeholders(request: Request, template_id: str) -> Response:
    try:
        require_role(request, "admin")
        template = get_template(template_id)
        if not template:
            raise ValueError("Template not found.")
        form = await request.form()
        placeholders = []
        for placeholder in template["placeholders"]:
            placeholders.append(
                {
                    **placeholder,
                    "label": str(form.get(f"label::{placeholder['id']}", "")).strip(),
                    "key": str(form.get(f"key::{placeholder['id']}", "")).strip(),
                    "kind": str(form.get(f"kind::{placeholder['id']}", "text")).strip(),
                    "format_rule": str(form.get(f"format_rule::{placeholder['id']}", "")).strip(),
                    "extraction_hint": str(form.get(f"extraction_hint::{placeholder['id']}", "")).strip(),
                    "required": str(form.get(f"required::{placeholder['id']}", "true")) == "true",
                    "mapped": str(form.get(f"mapped::{placeholder['id']}", "false")) == "true",
                    "options": [
                        item.strip()
                        for item in str(form.get(f"options::{placeholder['id']}", "")).split("|")
                        if item.strip()
                    ],
                }
            )
        update_template_placeholders(template_id, placeholders)
        return _redirect("/", template_id=template_id, notice="Placeholder mappings saved.")
    except Exception as exc:
        return _redirect("/", error=str(exc))


@app.post("/templates/{template_id}/publish")
def publish_template_route(request: Request, template_id: str) -> Response:
    try:
        require_role(request, "admin")
        template = get_template(template_id)
        if not template:
            raise ValueError("Template not found.")
        seen_keys = set()
        for placeholder in template["placeholders"]:
            if not placeholder.get("mapped"):
                raise ValueError(f"Placeholder {placeholder['token_text']} still needs review.")
            if not placeholder.get("key") or not placeholder.get("label"):
                raise ValueError(f"Placeholder {placeholder['token_text']} is missing a key or label.")
            if placeholder["key"] in seen_keys:
                raise ValueError(f"Duplicate placeholder key: {placeholder['key']}")
            seen_keys.add(placeholder["key"])
            if placeholder.get("kind") == "enum" and len(placeholder.get("options", [])) < 2:
                raise ValueError(f"Enum placeholder {placeholder['token_text']} must define at least two options.")
        publish_template(template_id)
        return _redirect("/", template_id=template_id, notice="Template published.")
    except Exception as exc:
        return _redirect("/", error=str(exc))


@app.post("/matters")
def create_matter_route(
    request: Request,
    name: str = Form(...),
    template_version_id: str = Form(...),
    source_email: str = Form(...),
) -> Response:
    try:
        user = require_role(request, "lawyer")
        detail = create_matter_workspace(
            user=user,
            name=name,
            template_version_id=template_version_id,
            source_email=source_email,
        )
        return _redirect("/", matter_id=detail["matter"]["id"], notice="Matter workspace created.")
    except Exception as exc:
        return _redirect("/", error=str(exc))


@app.post("/matters/{matter_id}/extract")
def extract_matter_route(request: Request, matter_id: str) -> Response:
    try:
        user = require_role(request, "lawyer")
        run_matter_extraction(user=user, matter_id=matter_id)
        return _redirect("/", matter_id=matter_id, notice="Extraction complete.")
    except Exception as exc:
        return _redirect("/", error=str(exc))


@app.post("/matters/{matter_id}/fields")
async def save_matter_fields_route(request: Request, matter_id: str) -> Response:
    try:
        user = require_role(request, "lawyer")
        detail = get_matter_detail_payload(matter_id)
        template = get_layout_template(detail["matter"]["template_version_id"])
        if not template:
            raise ValueError("Linked template is unavailable or has invalid schema.")
        form = await request.form()
        submitted_fields = []
        for placeholder in template["placeholders"]:
            submitted_fields.append(
                {
                    "key": placeholder["key"],
                    "value": str(form.get(f"value::{placeholder['key']}", "")),
                    "status": str(form.get(f"status::{placeholder['key']}", "missing")),
                    "evidence_quote": str(form.get(f"evidence::{placeholder['key']}", "")),
                    "notes": str(form.get(f"notes::{placeholder['key']}", "")),
                }
            )
        save_matter_fields(user=user, matter_id=matter_id, submitted_fields=submitted_fields)
        return _redirect("/", matter_id=matter_id, notice="Field decisions saved.")
    except Exception as exc:
        return _redirect("/", error=str(exc))


@app.post("/matters/{matter_id}/drafts")
def generate_draft_route(request: Request, matter_id: str, status: str = Form(...)) -> Response:
    try:
        user = require_role(request, "lawyer")
        generate_draft_for_matter(user=user, matter_id=matter_id, status=status)
        return _redirect("/", matter_id=matter_id, notice=f"{status.title()} draft generated.")
    except Exception as exc:
        return _redirect("/", error=str(exc))


@app.post("/matters/{matter_id}/follow-up")
def follow_up_route(request: Request, matter_id: str) -> Response:
    try:
        user = require_role(request, "lawyer")
        generate_follow_up_for_matter(user=user, matter_id=matter_id)
        return _redirect("/", matter_id=matter_id, notice="Internal follow-up email drafted.")
    except Exception as exc:
        return _redirect("/", error=str(exc))


@app.get("/layout-files/{template_id}/{artifact}")
def download_layout_artifact(request: Request, template_id: str, artifact: str) -> Response:
    if not current_user(request):
        return _redirect("/login")

    template = get_layout_template_summary(template_id)
    if not template:
        return Response("Template not found.", status_code=404)

    if artifact == "docx":
        path = Path(template["docx_path"])
        media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif artifact == "json":
        path = Path(template["json_path"])
        media_type = "application/json"
    else:
        return Response("Artifact not found.", status_code=404)

    if not path.exists():
        return Response("Artifact not found.", status_code=404)

    return Response(
        content=path.read_bytes(),
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{path.name}"'},
    )


@app.get("/download/{blob_id}")
def download_blob_route(request: Request, blob_id: str) -> Response:
    if not current_user(request):
        return _redirect("/login")
    try:
        blob = get_blob_download(blob_id)
    except Exception:
        return Response("Blob not found.", status_code=404)
    return Response(
        content=blob["data"],
        media_type=blob["mime_type"],
        headers={"Content-Disposition": f'attachment; filename="{blob["filename"]}"'},
    )


@app.post("/api/session/login")
def api_login(payload: dict = Body(...)) -> Response:
    user_id = str(payload.get("user_id", "")).strip()
    user = get_user_or_none(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Unknown user.")
    response = Response(content=json.dumps({"user": user}), media_type="application/json")
    response.set_cookie(session_cookie_name(), user["id"], httponly=True, samesite="lax", path="/")
    return response


@app.post("/api/session/logout")
def api_logout() -> Response:
    response = Response(content='{"ok": true}', media_type="application/json")
    response.delete_cookie(session_cookie_name(), path="/")
    return response


@app.get("/api/session/users")
def api_session_users() -> dict:
    return {"users": list_users()}


@app.get("/api/session/me")
def api_me(request: Request) -> dict:
    return {"user": _api_user(request)}


@app.get("/api/layout/templates")
def api_layout_templates(request: Request) -> dict:
    _api_user(request)
    return {"templates": list_layout_template_summaries(), "layout_status": layout_status()}


@app.get("/api/layout/templates/{template_id}")
def api_layout_template_detail(request: Request, template_id: str) -> dict:
    _api_user(request)
    template = get_layout_template_summary(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found.")
    return {"template": template}


@app.patch("/api/layout/templates/{template_id}/schema")
def api_save_layout_template_schema(request: Request, template_id: str, payload: dict = Body(...)) -> dict:
    _api_role(request, "admin")
    try:
        return {"template": save_layout_template_schema(template_id, payload)}
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.post("/api/layout/templates/{template_id}/approve")
def api_approve_layout_template(request: Request, template_id: str) -> dict:
    _api_role(request, "admin")
    try:
        return {"template": approve_layout_template(template_id)}
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.get("/api/matters")
def api_list_matters(request: Request) -> dict:
    _api_role(request, "lawyer")
    return {"matters": list_matter_summaries()}


@app.post("/api/matters")
def api_create_matter(request: Request, payload: dict = Body(...)) -> dict:
    user = _api_role(request, "lawyer")
    try:
        return create_matter_workspace(
            user=user,
            name=str(payload.get("name", "")),
            template_version_id=str(payload.get("template_version_id", "")),
            source_email=str(payload.get("source_email", "")),
        )
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.get("/api/matters/{matter_id}")
def api_get_matter(request: Request, matter_id: str) -> dict:
    _api_role(request, "lawyer")
    try:
        return get_matter_detail_payload(matter_id)
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.get("/api/matters/{matter_id}/history")
def api_get_matter_history(request: Request, matter_id: str) -> dict:
    _api_role(request, "lawyer")
    try:
        detail = get_matter_detail_payload(matter_id)
        return {"history": detail["history"]}
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.post("/api/matters/{matter_id}/extract")
def api_extract_matter(request: Request, matter_id: str) -> dict:
    user = _api_role(request, "lawyer")
    try:
        return run_matter_extraction(user=user, matter_id=matter_id)
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.patch("/api/matters/{matter_id}/fields")
def api_save_fields(request: Request, matter_id: str, payload: dict = Body(...)) -> dict:
    user = _api_role(request, "lawyer")
    try:
        return save_matter_fields(
            user=user,
            matter_id=matter_id,
            submitted_fields=list(payload.get("fields", [])),
        )
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.post("/api/matters/{matter_id}/drafts")
def api_generate_draft(request: Request, matter_id: str, payload: dict = Body(...)) -> dict:
    user = _api_role(request, "lawyer")
    try:
        return generate_draft_for_matter(
            user=user,
            matter_id=matter_id,
            status=str(payload.get("status", "")),
        )
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.post("/api/matters/{matter_id}/follow-up")
def api_follow_up(request: Request, matter_id: str) -> dict:
    user = _api_role(request, "lawyer")
    try:
        return generate_follow_up_for_matter(user=user, matter_id=matter_id)
    except Exception as exc:
        raise _translate_error(exc) from exc


@app.get("/{full_path:path}", response_class=HTMLResponse, include_in_schema=False)
def frontend_routes(full_path: str) -> Response:
    if not full_path:
        raise HTTPException(status_code=404, detail="Not found.")
    if not frontend_build_available():
        raise HTTPException(status_code=404, detail="Not found.")
    if full_path.startswith(("api/", "download/", "layout-files/", "static/", "legacy/", "docs", "redoc", "openapi.json")):
        raise HTTPException(status_code=404, detail="Not found.")
    if "." in Path(full_path).name:
        return _frontend_file_response(full_path)
    return _frontend_response()
