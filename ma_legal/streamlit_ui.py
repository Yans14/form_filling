from __future__ import annotations

from datetime import date, datetime
from typing import Callable

import streamlit as st

from .client import BackendError, LegalServiceClient


LOW_CONFIDENCE_THRESHOLD = 80


def filter_matters(matters: list[dict], query: str) -> list[dict]:
    needle = query.strip().lower()
    if not needle:
        return matters
    return [
        matter
        for matter in matters
        if needle in matter["name"].lower() or needle in matter.get("template_name", "").lower()
    ]


def resolve_active_matter_id(active_matter_id: str | None, matters: list[dict]) -> str | None:
    matter_ids = [matter["id"] for matter in matters]
    if active_matter_id in matter_ids:
        return active_matter_id
    return matter_ids[0] if matter_ids else None


def chat_role(role: str) -> str:
    if role == "user":
        return "user"
    return "assistant"


def classify_placeholder_checklist_item(placeholder: dict, field: dict | None) -> dict:
    current = field or {}
    value = str(current.get("value", "") or "").strip()
    status = str(current.get("status", "missing") or "missing")
    confidence = int(current.get("confidence", 0) or 0)

    if not value or status == "missing":
        return {
            "key": placeholder["key"],
            "label": placeholder["label"],
            "value_preview": "Missing",
            "confidence": confidence,
            "status": status,
            "tone": "red",
            "tone_label": "Missing",
            "color_markup": "red",
        }
    if status == "ambiguous" or confidence < LOW_CONFIDENCE_THRESHOLD:
        return {
            "key": placeholder["key"],
            "label": placeholder["label"],
            "value_preview": value,
            "confidence": confidence,
            "status": status,
            "tone": "yellow",
            "tone_label": "Needs review",
            "color_markup": "orange",
        }
    return {
        "key": placeholder["key"],
        "label": placeholder["label"],
        "value_preview": value,
        "confidence": confidence,
        "status": status,
        "tone": "green",
        "tone_label": "Resolved",
        "color_markup": "green",
    }


def build_placeholder_checklist(detail: dict) -> list[dict]:
    template = detail.get("template") or {}
    field_map = {field["key"]: field for field in detail.get("fields", [])}
    return [
        classify_placeholder_checklist_item(placeholder, field_map.get(placeholder["key"]))
        for placeholder in template.get("placeholders", [])
    ]


def _render_placeholder_checklist(detail: dict) -> None:
    checklist = build_placeholder_checklist(detail)
    if not checklist:
        return

    counts = {
        "green": len([item for item in checklist if item["tone"] == "green"]),
        "yellow": len([item for item in checklist if item["tone"] == "yellow"]),
        "red": len([item for item in checklist if item["tone"] == "red"]),
    }

    st.markdown("### Placeholder Checklist")
    summary_left, summary_mid, summary_right = st.columns(3)
    summary_left.metric("Resolved", counts["green"])
    summary_mid.metric("Needs review", counts["yellow"])
    summary_right.metric("Missing", counts["red"])

    for item in checklist:
        title_col, meta_col = st.columns([4, 2])
        title_col.markdown(
            f":{item['color_markup']}[{item['label']}]  \n"
            f"`{item['value_preview']}`"
        )
        meta_col.markdown(
            f":{item['color_markup']}[{item['tone_label']}]  \n"
            f"Confidence: `{item['confidence']}%`"
        )
        st.divider()


def _parse_date_value(value: str) -> date | None:
    if not value:
        return None
    for parser in ("%Y-%m-%d", "%d %B %Y", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(value, parser).date()
        except ValueError:
            continue
    return None


def _parse_choose_fill_value(placeholder: dict, value: str) -> tuple[str, str]:
    normalized = str(value or "").strip()
    for option in sorted([str(item).strip() for item in placeholder.get("options", []) if str(item).strip()], key=len, reverse=True):
        if normalized.lower() == option.lower():
            return option, ""
        prefix = f"{option.lower()} "
        if normalized.lower().startswith(prefix):
            return option, normalized[len(option) :].strip()
    return "", normalized


def _build_choose_fill_value(option: str, fill_value: str) -> str:
    return " ".join(part for part in [option.strip(), fill_value.strip()] if part).strip()


def _format_matter_choice(matter: dict) -> str:
    return f"{matter['name']} · {matter['template_name']} · {matter['updated_at'][:10]}"


def _get_client(client_factory: Callable[[], LegalServiceClient] | None) -> LegalServiceClient:
    if "service_client" not in st.session_state:
        st.session_state["service_client"] = client_factory() if client_factory else LegalServiceClient()
    return st.session_state["service_client"]


def _load_user(client: LegalServiceClient) -> dict | None:
    if "current_user" not in st.session_state:
        st.session_state["current_user"] = client.me()
    return st.session_state["current_user"]


def _reset_session(client: LegalServiceClient) -> None:
    try:
        client.logout()
    except Exception:
        pass
    st.session_state["current_user"] = None
    st.session_state["active_matter_id"] = None


def _render_login_sidebar(client: LegalServiceClient) -> None:
    users = client.available_users()
    user_options = {f"{user['name']} ({user['role']})": user["id"] for user in users}
    selected_label = st.sidebar.selectbox("User", list(user_options.keys()), key="login_user_id")
    if st.sidebar.button("Sign in", width="stretch"):
        payload = client.login(user_options[selected_label])
        st.session_state["current_user"] = payload["user"]
        st.rerun()


def _render_sidebar_for_lawyer(client: LegalServiceClient, user: dict) -> tuple[list[dict], str | None]:
    st.sidebar.caption(f"{user['name']} · {user['role']}")
    if st.sidebar.button("Sign out", width="stretch"):
        _reset_session(client)
        st.rerun()

    layout_response = client.list_layout_templates()
    ready_templates = [
        template
        for template in layout_response["templates"]
        if template["schema_status"] == "ready"
    ]
    matters = client.list_matters()

    with st.sidebar.expander("New matter", expanded=not matters):
        with st.form("new_matter_form", clear_on_submit=True):
            matter_name = st.text_input("Matter name")
            template_options = {f"{item['name']} ({item['version']})": item["id"] for item in ready_templates}
            template_label = st.selectbox("Template", list(template_options.keys()) if template_options else ["No valid templates"])
            source_email = st.text_area("Source email", height=180)
            submitted = st.form_submit_button("Create matter", width="stretch")
            if submitted:
                if not ready_templates:
                    st.error("No valid layout templates are available.")
                else:
                    detail = client.create_matter(
                        name=matter_name,
                        template_version_id=template_options[template_label],
                        source_email=source_email,
                    )
                    st.session_state["active_matter_id"] = detail["matter"]["id"]
                    st.rerun()

    search = st.sidebar.text_input("Search matters", key="matter_search")
    filtered = filter_matters(matters, search)
    active_matter_id = resolve_active_matter_id(st.session_state.get("active_matter_id"), filtered or matters)
    st.session_state["active_matter_id"] = active_matter_id

    if filtered:
        options = {_format_matter_choice(matter): matter["id"] for matter in filtered}
        current_label = next((label for label, value in options.items() if value == active_matter_id), list(options.keys())[0])
        selected_label = st.sidebar.radio("Matter history", list(options.keys()), index=list(options.keys()).index(current_label))
        st.session_state["active_matter_id"] = options[selected_label]
    else:
        st.sidebar.info("No matter matches the current search.")

    return matters, st.session_state.get("active_matter_id")


def _render_sidebar_for_admin(client: LegalServiceClient, user: dict) -> None:
    st.sidebar.caption(f"{user['name']} · {user['role']}")
    if st.sidebar.button("Sign out", width="stretch"):
        _reset_session(client)
        st.rerun()
    st.sidebar.info("Admins inspect the layout registry here. Templates remain file-managed in `layout/`.")


def _render_history(detail: dict) -> None:
    for item in detail["history"]:
        with st.chat_message(chat_role(item["role"])):
            st.markdown(f"**{item['title']}**")
            st.markdown(item["body_markdown"] or "_No details._")
            if item.get("payload"):
                with st.expander("Structured payload"):
                    st.json(item["payload"])


def _render_field_editor(detail: dict, client: LegalServiceClient) -> None:
    template = detail["template"]
    if not template or template.get("schema_status") != "ready":
        st.error("The linked template is unavailable or has an invalid schema.")
        return

    field_map = {field["key"]: field for field in detail["fields"]}
    status_options = ["filled", "ambiguous", "missing", "confirmed", "manual_override"]
    _render_placeholder_checklist(detail)
    with st.form(f"field_editor_{detail['matter']['id']}"):
        submitted_fields: list[dict] = []
        for placeholder in template["placeholders"]:
            field = field_map.get(placeholder["key"], {})
            st.markdown(f"### {placeholder['label']}")
            st.caption(placeholder.get("description", ""))
            widget_prefix = f"{detail['matter']['id']}::{placeholder['key']}"

            if placeholder.get("input_mode") == "choose":
                options = [""] + list(placeholder.get("options", []))
                current_value = str(field.get("value", ""))
                if current_value and current_value not in options:
                    options.append(current_value)
                value = st.selectbox(
                    "Value",
                    options,
                    index=options.index(current_value) if current_value in options else 0,
                    key=f"value::{widget_prefix}",
                )
            elif placeholder.get("input_mode") == "choose_fill":
                current_option, current_fill = _parse_choose_fill_value(placeholder, str(field.get("value", "")))
                select_col, fill_col = st.columns([2, 3])
                options = [""] + list(placeholder.get("options", []))
                if current_option and current_option not in options:
                    options.append(current_option)
                selected_option = select_col.selectbox(
                    "Choice",
                    options,
                    index=options.index(current_option) if current_option in options else 0,
                    key=f"choice::{widget_prefix}",
                )
                fill_value = fill_col.text_input(
                    placeholder.get("fill_label") or "Value",
                    value=current_fill,
                    key=f"fill::{widget_prefix}",
                )
                value = _build_choose_fill_value(selected_option, fill_value)
            elif placeholder.get("kind") == "date":
                current_date = _parse_date_value(str(field.get("value", "")))
                selected_date = st.date_input(
                    "Value",
                    value=current_date,
                    format="YYYY-MM-DD",
                    key=f"value::{widget_prefix}",
                )
                value = selected_date.isoformat() if selected_date else ""
            else:
                value = st.text_input(
                    "Value",
                    value=str(field.get("value", "")),
                    key=f"value::{widget_prefix}",
                )

            status = st.selectbox(
                "Status",
                status_options,
                index=status_options.index(field.get("status", "missing")) if field.get("status", "missing") in status_options else 0,
                key=f"status::{widget_prefix}",
            )
            evidence_quote = st.text_area(
                "Evidence quote",
                value=str(field.get("evidence_quote", "")),
                height=80,
                key=f"evidence::{widget_prefix}",
            )
            notes = st.text_area(
                "Notes",
                value=str(field.get("notes", "")),
                height=80,
                key=f"notes::{widget_prefix}",
            )
            left, right = st.columns(2)
            left.metric("Found", "Yes" if field.get("found") else "No")
            right.metric("Confidence", f"{field.get('confidence', 0)}%")
            submitted_fields.append(
                {
                    "key": placeholder["key"],
                    "label": placeholder["label"],
                    "value": value,
                    "status": status,
                    "evidence_quote": evidence_quote,
                    "notes": notes,
                    "confidence": field.get("confidence", 0),
                }
            )
            st.divider()

        if st.form_submit_button("Save field decisions", width="stretch"):
            client.update_fields(detail["matter"]["id"], submitted_fields)
            st.rerun()


def _render_documents(detail: dict, client: LegalServiceClient) -> None:
    action_left, action_mid, action_right, action_four, action_five = st.columns(5)
    if action_left.button("Run extraction", width="stretch"):
        client.extract_matter(detail["matter"]["id"])
        st.rerun()
    if action_mid.button("Draft follow-up", width="stretch"):
        client.generate_follow_up(detail["matter"]["id"])
        st.rerun()
    if action_right.button("Generate preview", width="stretch"):
        client.generate_draft(detail["matter"]["id"], "preview")
        st.rerun()
    if action_four.button("Generate tracked changes", width="stretch"):
        client.generate_draft(detail["matter"]["id"], "tracked")
        st.rerun()
    if action_five.button("Generate final", width="stretch"):
        client.generate_draft(detail["matter"]["id"], "final")
        st.rerun()

    if detail.get("follow_up_email"):
        with st.expander("Internal follow-up email", expanded=True):
            st.code(detail["follow_up_email"])

    st.markdown("### Draft versions")
    if not detail["drafts"]:
        st.info("No drafts generated yet.")
    for draft in detail["drafts"]:
        with st.container(border=True):
            st.markdown(f"**{draft['filename']}**")
            label = "tracked changes" if draft["status"] == "tracked" else draft["status"]
            st.caption(f"{label} · {draft['created_at']}")
            artifact = client.download_blob(draft["docx_blob_id"])
            st.download_button(
                "Download draft",
                data=artifact["data"],
                file_name=artifact["filename"],
                mime=artifact["mime_type"],
                key=f"draft::{draft['id']}",
                width="stretch",
            )


def _render_lawyer_view(client: LegalServiceClient) -> None:
    matters, active_matter_id = _render_sidebar_for_lawyer(client, st.session_state["current_user"])
    st.title("M&A Matter Workspace")
    if not matters:
        st.info("Create a matter from the sidebar to begin.")
        return
    if not active_matter_id:
        st.info("Select a matter from the sidebar.")
        return

    detail = client.get_matter(active_matter_id)
    summary = detail["summary"]

    meta_left, meta_mid, meta_right = st.columns(3)
    meta_left.metric("Template", summary["template_name"])
    meta_mid.metric("Unresolved fields", summary["unresolved_count"])
    meta_right.metric("Follow-up drafted", "Yes" if summary["follow_up_present"] else "No")

    with st.sidebar.expander("Matter metadata", expanded=True):
        st.write(f"Name: {summary['name']}")
        st.write(f"Template: {summary['template_name']}")
        st.write(f"Updated: {summary['updated_at']}")
        st.write(f"Last event: {summary['last_history_title'] or 'None'}")

    conversation_tab, fields_tab, documents_tab = st.tabs(["Conversation", "Fields", "Documents"])
    with conversation_tab:
        _render_history(detail)
    with fields_tab:
        _render_field_editor(detail, client)
    with documents_tab:
        _render_documents(detail, client)


def _render_admin_view(client: LegalServiceClient) -> None:
    _render_sidebar_for_admin(client, st.session_state["current_user"])
    st.title("Layout Registry")
    layout_response = client.list_layout_templates()
    templates = layout_response["templates"]
    if not templates:
        st.info("Drop `.docx` templates into `layout/` and restart the backend.")
        return

    st.dataframe(
        [
            {
                "name": template["name"],
                "schema_status": template["schema_status"],
                "placeholder_count": template["placeholder_count"],
                "updated_at": template["updated_at"],
            }
            for template in templates
        ],
        width="stretch",
        hide_index=True,
    )

    template_options = {f"{template['name']} · {template['schema_status']}": template["id"] for template in templates}
    selected_label = st.selectbox("Template detail", list(template_options.keys()))
    template = client.get_layout_template(template_options[selected_label])

    meta_left, meta_mid, meta_right = st.columns(3)
    meta_left.metric("Schema status", template["schema_status"])
    meta_mid.metric("Placeholders", template["placeholder_count"])
    meta_right.metric("Metadata source", template.get("metadata_source", "unknown"))

    if template.get("error"):
        st.error(template["error"])

    if template.get("placeholders"):
        st.markdown("### Placeholder preview")
        st.dataframe(
            [
                {
                    "label": item["label"],
                    "input_mode": item["input_mode"],
                    "kind": item["kind"],
                    "options": " | ".join(item.get("options", [])),
                    "description": item.get("description", ""),
                }
                for item in template["placeholders"]
            ],
            width="stretch",
            hide_index=True,
        )

    artifact_left, artifact_right = st.columns(2)
    docx_artifact = client.download_layout_artifact(template["id"], "docx")
    artifact_left.download_button(
        "Download DOCX",
        data=docx_artifact["data"],
        file_name=docx_artifact["filename"],
        mime=docx_artifact["mime_type"],
        key=f"layout-docx::{template['id']}",
        width="stretch",
    )
    if template["schema_status"] in {"ready", "invalid_json"}:
        json_artifact = client.download_layout_artifact(template["id"], "json")
        artifact_right.download_button(
            "Download JSON",
            data=json_artifact["data"],
            file_name=json_artifact["filename"],
            mime=json_artifact["mime_type"],
            key=f"layout-json::{template['id']}",
            width="stretch",
        )


def run_app(client_factory: Callable[[], LegalServiceClient] | None = None) -> None:
    st.set_page_config(page_title="M&A Legal Template Fill", layout="wide")
    client = _get_client(client_factory)

    try:
        user = _load_user(client)
    except BackendError as exc:
        st.error(str(exc))
        return

    if not user:
        st.title("M&A Legal Template Fill")
        st.write("Sign in from the sidebar to access the workspace.")
        _render_login_sidebar(client)
        return

    if user["role"] == "admin":
        _render_admin_view(client)
        return
    _render_lawyer_view(client)
