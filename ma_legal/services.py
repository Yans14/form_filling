from __future__ import annotations

from pathlib import Path

from .database import (
    add_draft,
    add_extraction,
    add_matter_history,
    append_audit,
    create_matter,
    get_matter,
    get_user,
    list_audits,
    list_drafts,
    list_matters,
    list_matter_history,
    set_follow_up_email,
    update_matter_fields,
)
from .docx_tools import render_template_docx, render_tracked_changes_docx
from .extraction import (
    FIELD_STATUSES,
    _clamp_confidence,
    assert_finalizable,
    build_follow_up_email,
    extract_fields_from_email,
    is_field_active,
    is_placeholder_value_complete,
    normalize_field_value,
    normalize_value_payload,
    serialize_field_value,
)
from .layout_registry import get_layout_template, get_layout_template_summary, list_layout_template_summaries
from .storage import load_blob, save_blob


def ensure_role(user: dict | None, role: str) -> dict:
    if not user:
        raise PermissionError("Authentication required.")
    if user["role"] != role:
        raise PermissionError(f"Forbidden for role {user['role']}.")
    return user


def get_user_or_none(user_id: str | None) -> dict | None:
    return get_user(user_id)


DRAFT_STATUSES = {"preview", "final", "tracked"}


def build_initial_fields(template: dict) -> list[dict]:
    return [
        {
            "key": placeholder["key"],
            "label": placeholder["label"],
            "description": placeholder.get("description", ""),
            "input_mode": placeholder.get("input_mode", "fill"),
            "options": placeholder.get("options", []),
            "fill_label": placeholder.get("fill_label", ""),
            "value_payload": normalize_value_payload(placeholder, "", placeholder.get("value_payload")),
            "value": "",
            "found": False,
            "status": "missing",
            "confidence": 0,
            "evidence_quote": "",
            "notes": "",
        }
        for placeholder in template["placeholders"]
    ]


def summarize_matter(matter: dict, template: dict | None, history: list[dict]) -> dict:
    placeholder_map = {placeholder["key"]: placeholder for placeholder in template["placeholders"]} if template else {}
    field_map = {field["key"]: field for field in matter["current_fields"]}
    unresolved_count = len(
        [
            field
            for field in matter["current_fields"]
            if (
                placeholder_map.get(field["key"])
                and is_field_active(placeholder_map[field["key"]], field_map)
                and (field.get("status") in {"missing", "ambiguous"} or not field.get("found"))
            )
        ]
    )
    last_history = history[-1] if history else None
    return {
        "id": matter["id"],
        "name": matter["name"],
        "template_version_id": matter["template_version_id"],
        "template_name": template["name"] if template else "Unavailable template",
        "template_schema_status": template["schema_status"] if template else "missing",
        "created_by": matter["created_by"],
        "created_at": matter["created_at"],
        "updated_at": matter["updated_at"],
        "unresolved_count": unresolved_count,
        "field_count": len(matter["current_fields"]),
        "follow_up_present": bool(matter.get("follow_up_email")),
        "last_history_title": last_history["title"] if last_history else "",
        "last_history_at": last_history["created_at"] if last_history else "",
    }


def list_matter_summaries() -> list[dict]:
    template_map = {item["id"]: item for item in list_layout_template_summaries()}
    summaries = []
    for matter in list_matters():
        history = list_matter_history(matter["id"])
        summaries.append(summarize_matter(matter, template_map.get(matter["template_version_id"]), history))
    return summaries


def get_matter_detail_payload(matter_id: str) -> dict:
    matter = get_matter(matter_id)
    if not matter:
        raise ValueError("Matter not found.")
    template = get_layout_template_summary(matter["template_version_id"])
    blob = load_blob(matter["source_email_blob_id"])
    source_email = blob["data"].decode("utf-8") if blob else ""
    history = list_matter_history(matter_id)
    return {
        "matter": matter,
        "template": template,
        "source_email": source_email,
        "fields": matter["current_fields"],
        "history": history,
        "drafts": list_drafts(matter_id),
        "audits": list_audits(matter_id),
        "follow_up_email": matter.get("follow_up_email", ""),
        "summary": summarize_matter(matter, template, history),
    }


def create_matter_workspace(*, user: dict, name: str, template_version_id: str, source_email: str) -> dict:
    ensure_role(user, "lawyer")
    template = get_layout_template(template_version_id)
    if not template:
        raise ValueError("Select an approved template from the layout folder.")

    source_email_blob_id = save_blob(
        data=source_email.encode("utf-8"),
        filename=f"{name}.txt",
        mime_type="text/plain",
        kind="source_email",
    )
    current_fields = build_initial_fields(template)
    matter_id = create_matter(
        name=name.strip(),
        template_version_id=template_version_id,
        source_email_blob_id=source_email_blob_id,
        current_fields=current_fields,
        created_by=user["id"],
    )
    add_matter_history(
        matter_id=matter_id,
        role="system",
        kind="matter_created",
        title="Matter created",
        body_markdown=(
            f"Matter **{name.strip()}** created with template **{template['name']}**."
        ),
        payload={"template_id": template_version_id},
    )
    add_matter_history(
        matter_id=matter_id,
        role="user",
        kind="source_email",
        title="Source email submitted",
        body_markdown=source_email.strip() or "_No source email provided._",
        payload={"char_count": len(source_email)},
    )
    append_audit(actor_id=user["id"], entity_type="matter", entity_id=matter_id, event_type="matter_created")
    return get_matter_detail_payload(matter_id)


def run_matter_extraction(*, user: dict, matter_id: str) -> dict:
    ensure_role(user, "lawyer")
    matter = get_matter(matter_id)
    if not matter:
        raise ValueError("Matter not found.")
    template = get_layout_template(matter["template_version_id"])
    if not template:
        raise ValueError("Linked template is unavailable or has invalid schema.")
    blob = load_blob(matter["source_email_blob_id"])
    if not blob:
        raise ValueError("Matter source email is missing.")

    email_text = blob["data"].decode("utf-8")
    extraction = extract_fields_from_email(
        email_text=email_text,
        placeholders=template["placeholders"],
        existing_fields=matter["current_fields"],
    )
    update_matter_fields(matter_id, extraction["fields"])
    extraction_id = add_extraction(
        matter_id=matter_id,
        template_version_id=template["id"],
        source_email=email_text,
        fields=extraction["fields"],
        unresolved_keys=extraction["unresolved_keys"],
        model_name=extraction["model_name"],
    )
    add_matter_history(
        matter_id=matter_id,
        role="assistant",
        kind="extraction_run",
        title="Extraction complete",
        body_markdown=(
            f"Model: **{extraction['model_name']}**\n\n"
            f"Resolved fields: **{len(extraction['fields']) - len(extraction['unresolved_keys'])}**\n\n"
            f"Unresolved keys: {', '.join(extraction['unresolved_keys']) if extraction['unresolved_keys'] else 'none'}"
        ),
        payload={
            "extraction_id": extraction_id,
            "model_name": extraction["model_name"],
            "unresolved_keys": extraction["unresolved_keys"],
        },
    )
    append_audit(
        actor_id=user["id"],
        entity_type="matter",
        entity_id=matter_id,
        event_type="extraction_run",
        metadata={"matter_id": matter_id, "extraction_id": extraction_id, "model_name": extraction["model_name"]},
    )
    detail = get_matter_detail_payload(matter_id)
    detail["extraction"] = extraction
    return detail


def save_matter_fields(*, user: dict, matter_id: str, submitted_fields: list[dict]) -> dict:
    ensure_role(user, "lawyer")
    matter = get_matter(matter_id)
    if not matter:
        raise ValueError("Matter not found.")
    template = get_layout_template(matter["template_version_id"])
    if not template:
        raise ValueError("Linked template is unavailable or has invalid schema.")

    previous_map = {field["key"]: field for field in matter["current_fields"]}
    submitted_map = {field["key"]: field for field in submitted_fields}
    fields: list[dict] = []
    updated_keys: list[str] = []
    updated_labels: list[str] = []
    for placeholder in template["placeholders"]:
        previous = previous_map.get(
            placeholder["key"],
            {
                "key": placeholder["key"],
                "label": placeholder["label"],
                "description": placeholder.get("description", ""),
                "input_mode": placeholder.get("input_mode", "fill"),
                "options": placeholder.get("options", []),
                "fill_label": placeholder.get("fill_label", ""),
                "value_payload": normalize_value_payload(placeholder, "", placeholder.get("value_payload")),
                "value": "",
                "found": False,
                "status": "missing",
                "confidence": 0,
                "evidence_quote": "",
                "notes": "",
            },
        )
        incoming = submitted_map.get(placeholder["key"], previous)
        payload = normalize_value_payload(placeholder, str(incoming.get("value", "")), incoming.get("value_payload"))
        value = normalize_field_value(placeholder, serialize_field_value(placeholder, str(incoming.get("value", "")), payload))
        status = str(incoming.get("status", previous.get("status", "missing")))
        if status not in FIELD_STATUSES:
            status = previous.get("status", "missing")
        evidence = str(incoming.get("evidence_quote", previous.get("evidence_quote", ""))).strip()
        notes = str(incoming.get("notes", previous.get("notes", ""))).strip()
        if not is_placeholder_value_complete(placeholder, value, payload):
            status = "missing"
        manually_changed = value != str(previous.get("value", "")) or status in {"confirmed", "manual_override"}
        if not is_placeholder_value_complete(placeholder, value, payload):
            confidence = 0
        elif manually_changed:
            confidence = 100
        else:
            confidence = _clamp_confidence(incoming.get("confidence", previous.get("confidence", 100)))
        current = {
            **previous,
            "key": placeholder["key"],
            "label": placeholder["label"],
            "description": placeholder.get("description", ""),
            "input_mode": placeholder.get("input_mode", "fill"),
            "options": placeholder.get("options", []),
            "fill_label": placeholder.get("fill_label", ""),
            "value_payload": payload,
            "value": value,
            "found": is_placeholder_value_complete(placeholder, value, payload) and status != "ambiguous",
            "status": status,
            "confidence": confidence,
            "evidence_quote": evidence,
            "notes": notes,
        }
        if current != previous:
            updated_keys.append(placeholder["key"])
            updated_labels.append(placeholder["label"])
        fields.append(current)

    update_matter_fields(matter_id, fields)
    add_matter_history(
        matter_id=matter_id,
        role="user",
        kind="field_update",
        title="Field decisions saved",
        body_markdown=(
            "Updated fields: "
            + (", ".join(updated_labels) if updated_labels else "none")
        ),
        payload={"updated_keys": updated_keys},
    )
    append_audit(
        actor_id=user["id"],
        entity_type="matter",
        entity_id=matter_id,
        event_type="field_override",
        metadata={"matter_id": matter_id, "updated_keys": updated_keys},
    )
    return get_matter_detail_payload(matter_id)


def generate_follow_up_for_matter(*, user: dict, matter_id: str) -> dict:
    ensure_role(user, "lawyer")
    matter = get_matter(matter_id)
    if not matter:
        raise ValueError("Matter not found.")
    template = get_layout_template(matter["template_version_id"])
    if not template:
        raise ValueError("Linked template is unavailable or has invalid schema.")

    follow_up = build_follow_up_email(
        matter_name=matter["name"],
        template_name=f"{template['name']} {template['version']}",
        placeholders=template["placeholders"],
        fields=matter["current_fields"],
    )
    set_follow_up_email(matter_id, follow_up)
    add_matter_history(
        matter_id=matter_id,
        role="assistant",
        kind="follow_up_email",
        title="Internal follow-up drafted",
        body_markdown=follow_up,
        payload={"length": len(follow_up)},
    )
    append_audit(
        actor_id=user["id"],
        entity_type="matter",
        entity_id=matter_id,
        event_type="email_draft_generated",
        metadata={"matter_id": matter_id},
    )
    return get_matter_detail_payload(matter_id)


def generate_draft_for_matter(*, user: dict, matter_id: str, status: str) -> dict:
    ensure_role(user, "lawyer")
    if status not in DRAFT_STATUSES:
        raise ValueError("Draft status must be one of: preview, final, tracked.")
    matter = get_matter(matter_id)
    if not matter:
        raise ValueError("Matter not found.")
    template = get_layout_template(matter["template_version_id"])
    if not template:
        raise ValueError("Linked template is unavailable or has invalid schema.")
    template_path = Path(template["docx_path"])
    if not template_path.exists():
        raise ValueError("Template source file is unavailable.")
    if status == "final":
        assert_finalizable(template["placeholders"], matter["current_fields"])

    template_bytes = template_path.read_bytes()
    if status == "tracked":
        draft_buffer = render_tracked_changes_docx(
            template_bytes,
            template["placeholders"],
            matter["current_fields"],
            revision_author=str(user.get("name") or "").strip() or "M&A Assistant",
        )
    else:
        draft_buffer = render_template_docx(
            template_bytes,
            template["placeholders"],
            matter["current_fields"],
            unresolved_marker="[MISSING]" if status == "preview" else "[BLOCKED]",
        )
    filename = f"{matter['name'].replace(' ', '-').lower()}-{status}.docx"
    draft_blob_id = save_blob(
        data=draft_buffer,
        filename=filename,
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        kind="draft",
    )
    draft_id = add_draft(
        matter_id=matter_id,
        template_version_id=template["id"],
        field_snapshot=matter["current_fields"],
        docx_blob_id=draft_blob_id,
        status=status,
        filename=filename,
        created_by=user["id"],
    )
    history_kind = {
        "preview": "draft_generated",
        "final": "final_export",
        "tracked": "tracked_changes_generated",
    }[status]
    history_title = {
        "preview": "Preview draft generated",
        "final": "Final export generated",
        "tracked": "Tracked changes export generated",
    }[status]
    history_body = (
        f"Generated **{filename}** with Word tracked changes."
        if status == "tracked"
        else f"Generated **{filename}**."
    )
    audit_event = {
        "preview": "draft_generated",
        "final": "final_export",
        "tracked": "tracked_export_generated",
    }[status]
    add_matter_history(
        matter_id=matter_id,
        role="assistant",
        kind=history_kind,
        title=history_title,
        body_markdown=history_body,
        payload={"draft_id": draft_id, "status": status, "filename": filename},
    )
    append_audit(
        actor_id=user["id"],
        entity_type="matter",
        entity_id=matter_id,
        event_type=audit_event,
        metadata={"matter_id": matter_id, "draft_id": draft_id},
    )
    detail = get_matter_detail_payload(matter_id)
    detail["draft_id"] = draft_id
    return detail


def get_blob_download(blob_id: str) -> dict:
    blob = load_blob(blob_id)
    if not blob:
        raise ValueError("Blob not found.")
    return blob
