from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from .config import DEFAULT_USERS, data_dir, database_path


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_default(value: Any) -> str:
    return json.dumps(value, ensure_ascii=True)


def _json_load(value: str | None, default: Any) -> Any:
    if not value:
        return default
    return json.loads(value)


def ensure_database() -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(database_path()) as connection:
        connection.executescript(
            """
            create table if not exists users (
                id text primary key,
                name text not null,
                email text not null,
                role text not null
            );

            create table if not exists templates (
                id text primary key,
                name text not null,
                version text not null,
                status text not null,
                docx_blob_id text not null,
                token_texts_json text not null,
                placeholders_json text not null,
                created_by text not null,
                published_at text,
                created_at text not null,
                updated_at text not null
            );

            create table if not exists matters (
                id text primary key,
                name text not null,
                template_version_id text not null,
                source_email_blob_id text not null,
                current_fields_json text not null,
                follow_up_email text not null,
                created_by text not null,
                created_at text not null,
                updated_at text not null
            );

            create table if not exists extractions (
                id text primary key,
                matter_id text not null,
                template_version_id text not null,
                source_email text not null,
                fields_json text not null,
                unresolved_keys_json text not null,
                model_name text not null,
                created_at text not null
            );

            create table if not exists drafts (
                id text primary key,
                matter_id text not null,
                template_version_id text not null,
                field_snapshot_json text not null,
                docx_blob_id text not null,
                status text not null,
                filename text not null,
                created_by text not null,
                created_at text not null
            );

            create table if not exists matter_history (
                id text primary key,
                matter_id text not null,
                role text not null,
                kind text not null,
                title text not null,
                body_markdown text not null,
                payload_json text not null,
                created_at text not null
            );

            create table if not exists audits (
                id text primary key,
                actor_id text not null,
                entity_type text not null,
                entity_id text not null,
                event_type text not null,
                metadata_json text not null,
                created_at text not null
            );
            """
        )

        existing = {
            row[0]
            for row in connection.execute("select id from users").fetchall()
        }
        for user in DEFAULT_USERS:
            if user["id"] in existing:
                continue
            connection.execute(
                "insert into users (id, name, email, role) values (?, ?, ?, ?)",
                (user["id"], user["name"], user["email"], user["role"]),
            )
        connection.commit()


@contextmanager
def get_connection():
    ensure_database()
    connection = sqlite3.connect(database_path())
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def _record_from_row(row: sqlite3.Row | None) -> dict | None:
    return dict(row) if row is not None else None


def _decode_template(row: sqlite3.Row | None) -> dict | None:
    record = _record_from_row(row)
    if not record:
        return None
    record["token_texts"] = _json_load(record.pop("token_texts_json"), [])
    record["placeholders"] = _json_load(record.pop("placeholders_json"), [])
    return record


def _decode_matter(row: sqlite3.Row | None) -> dict | None:
    record = _record_from_row(row)
    if not record:
        return None
    record["current_fields"] = _json_load(record.pop("current_fields_json"), [])
    return record


def _decode_extraction(row: sqlite3.Row | None) -> dict | None:
    record = _record_from_row(row)
    if not record:
        return None
    record["fields"] = _json_load(record.pop("fields_json"), [])
    record["unresolved_keys"] = _json_load(record.pop("unresolved_keys_json"), [])
    return record


def _decode_draft(row: sqlite3.Row | None) -> dict | None:
    record = _record_from_row(row)
    if not record:
        return None
    record["field_snapshot"] = _json_load(record.pop("field_snapshot_json"), [])
    return record


def _decode_audit(row: sqlite3.Row | None) -> dict | None:
    record = _record_from_row(row)
    if not record:
        return None
    record["metadata"] = _json_load(record.pop("metadata_json"), {})
    return record


def _decode_history(row: sqlite3.Row | None) -> dict | None:
    record = _record_from_row(row)
    if not record:
        return None
    record["payload"] = _json_load(record.pop("payload_json"), {})
    return record


def list_users() -> list[dict]:
    with get_connection() as connection:
        return [dict(row) for row in connection.execute("select * from users order by role")]


def get_user(user_id: str | None) -> dict | None:
    if not user_id:
        return None
    with get_connection() as connection:
        return _record_from_row(
            connection.execute("select * from users where id = ?", (user_id,)).fetchone()
        )


def create_template(*, name: str, version: str, docx_blob_id: str, token_texts: list[str], placeholders: list[dict], created_by: str) -> str:
    template_id = f"template_{uuid4()}"
    now = utcnow()
    with get_connection() as connection:
        connection.execute(
            """
            insert into templates (
                id, name, version, status, docx_blob_id, token_texts_json, placeholders_json,
                created_by, published_at, created_at, updated_at
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                template_id,
                name,
                version,
                "draft",
                docx_blob_id,
                _json_default(token_texts),
                _json_default(placeholders),
                created_by,
                None,
                now,
                now,
            ),
        )
    return template_id


def list_templates() -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            "select * from templates order by datetime(created_at) desc"
        ).fetchall()
    return [_decode_template(row) for row in rows]


def list_published_templates() -> list[dict]:
    return [template for template in list_templates() if template["status"] == "published"]


def get_template(template_id: str | None) -> dict | None:
    if not template_id:
        return None
    with get_connection() as connection:
        row = connection.execute("select * from templates where id = ?", (template_id,)).fetchone()
    return _decode_template(row)


def update_template_placeholders(template_id: str, placeholders: list[dict]) -> None:
    with get_connection() as connection:
        connection.execute(
            "update templates set placeholders_json = ?, updated_at = ? where id = ?",
            (_json_default(placeholders), utcnow(), template_id),
        )


def publish_template(template_id: str) -> None:
    now = utcnow()
    with get_connection() as connection:
        connection.execute(
            "update templates set status = ?, published_at = ?, updated_at = ? where id = ?",
            ("published", now, now, template_id),
        )


def create_matter(*, name: str, template_version_id: str, source_email_blob_id: str, current_fields: list[dict], created_by: str) -> str:
    matter_id = f"matter_{uuid4()}"
    now = utcnow()
    with get_connection() as connection:
        connection.execute(
            """
            insert into matters (
                id, name, template_version_id, source_email_blob_id, current_fields_json,
                follow_up_email, created_by, created_at, updated_at
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                matter_id,
                name,
                template_version_id,
                source_email_blob_id,
                _json_default(current_fields),
                "",
                created_by,
                now,
                now,
            ),
        )
    return matter_id


def list_matters() -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            "select * from matters order by datetime(updated_at) desc"
        ).fetchall()
    return [_decode_matter(row) for row in rows]


def get_matter(matter_id: str | None) -> dict | None:
    if not matter_id:
        return None
    with get_connection() as connection:
        row = connection.execute("select * from matters where id = ?", (matter_id,)).fetchone()
    return _decode_matter(row)


def update_matter_fields(matter_id: str, fields: list[dict]) -> None:
    with get_connection() as connection:
        connection.execute(
            "update matters set current_fields_json = ?, updated_at = ? where id = ?",
            (_json_default(fields), utcnow(), matter_id),
            )


def set_follow_up_email(matter_id: str, follow_up_email: str) -> None:
    with get_connection() as connection:
        connection.execute(
            "update matters set follow_up_email = ?, updated_at = ? where id = ?",
            (follow_up_email, utcnow(), matter_id),
        )


def add_extraction(*, matter_id: str, template_version_id: str, source_email: str, fields: list[dict], unresolved_keys: list[str], model_name: str) -> str:
    extraction_id = f"extract_{uuid4()}"
    with get_connection() as connection:
        connection.execute(
            """
            insert into extractions (
                id, matter_id, template_version_id, source_email, fields_json,
                unresolved_keys_json, model_name, created_at
            ) values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                extraction_id,
                matter_id,
                template_version_id,
                source_email,
                _json_default(fields),
                _json_default(unresolved_keys),
                model_name,
                utcnow(),
            ),
        )
    return extraction_id


def list_extractions(matter_id: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            "select * from extractions where matter_id = ? order by datetime(created_at) desc",
            (matter_id,),
        ).fetchall()
    return [_decode_extraction(row) for row in rows]


def add_draft(*, matter_id: str, template_version_id: str, field_snapshot: list[dict], docx_blob_id: str, status: str, filename: str, created_by: str) -> str:
    draft_id = f"draft_{uuid4()}"
    with get_connection() as connection:
        connection.execute(
            """
            insert into drafts (
                id, matter_id, template_version_id, field_snapshot_json, docx_blob_id,
                status, filename, created_by, created_at
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                draft_id,
                matter_id,
                template_version_id,
                _json_default(field_snapshot),
                docx_blob_id,
                status,
                filename,
                created_by,
                utcnow(),
            ),
        )
    return draft_id


def add_matter_history(*, matter_id: str, role: str, kind: str, title: str, body_markdown: str, payload: dict | None = None) -> str:
    history_id = f"history_{uuid4()}"
    with get_connection() as connection:
        connection.execute(
            """
            insert into matter_history (
                id, matter_id, role, kind, title, body_markdown, payload_json, created_at
            ) values (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                history_id,
                matter_id,
                role,
                kind,
                title,
                body_markdown,
                _json_default(payload or {}),
                utcnow(),
            ),
        )
    return history_id


def list_matter_history(matter_id: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            select * from matter_history
            where matter_id = ?
            order by created_at asc, id asc
            """,
            (matter_id,),
        ).fetchall()
    return [_decode_history(row) for row in rows]


def list_drafts(matter_id: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            "select * from drafts where matter_id = ? order by datetime(created_at) desc",
            (matter_id,),
        ).fetchall()
    return [_decode_draft(row) for row in rows]


def append_audit(*, actor_id: str, entity_type: str, entity_id: str, event_type: str, metadata: dict | None = None) -> None:
    with get_connection() as connection:
        connection.execute(
            """
            insert into audits (id, actor_id, entity_type, entity_id, event_type, metadata_json, created_at)
            values (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"audit_{uuid4()}",
                actor_id,
                entity_type,
                entity_id,
                event_type,
                _json_default(metadata or {}),
                utcnow(),
            ),
        )


def list_audits(matter_id: str) -> list[dict]:
    with get_connection() as connection:
        rows = connection.execute(
            """
            select * from audits
            where entity_id = ?
               or json_extract(metadata_json, '$.matter_id') = ?
            order by datetime(created_at) desc
            """,
            (matter_id, matter_id),
        ).fetchall()
    return [_decode_audit(row) for row in rows]
