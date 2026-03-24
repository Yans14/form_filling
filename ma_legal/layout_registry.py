from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from docx import Document
from docx.document import Document as DocumentObject
from docx.section import Section
from docx.table import _Cell, Table

from .config import layout_dir
from .llm import request_structured_json


TOKEN_PATTERN = re.compile(r"\[[^[\]\r\n]+\]")


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _path_updated_at(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()


def ensure_layout_dir() -> Path:
    target = layout_dir()
    target.mkdir(parents=True, exist_ok=True)
    return target


def stable_template_id(docx_path: Path) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", docx_path.stem.lower()).strip("_")
    return f"layout_{slug or 'template'}"


def schema_path_for(docx_path: Path) -> Path:
    return docx_path.with_suffix(".json")


def _iter_table_text(table: Table) -> list[str]:
    values: list[str] = []
    for row in table.rows:
        for cell in row.cells:
            values.extend(_iter_cell_text(cell))
    return values


def _iter_cell_text(cell: _Cell) -> list[str]:
    values = [paragraph.text for paragraph in cell.paragraphs if paragraph.text]
    for table in cell.tables:
        values.extend(_iter_table_text(table))
    return values


def _collect_docx_texts(docx_path: Path) -> list[str]:
    document = Document(docx_path)
    values: list[str] = [paragraph.text for paragraph in document.paragraphs if paragraph.text]

    for table in document.tables:
        values.extend(_iter_table_text(table))

    seen_parts: set[int] = set()
    for section in document.sections:
        section = section  # type: Section
        for part in (
            section.header,
            section.first_page_header,
            section.even_page_header,
            section.footer,
            section.first_page_footer,
            section.even_page_footer,
        ):
            element_id = id(part._element)
            if element_id in seen_parts:
                continue
            seen_parts.add(element_id)
            values.extend(paragraph.text for paragraph in part.paragraphs if paragraph.text)
            for table in part.tables:
                values.extend(_iter_table_text(table))

    return values


def _validate_tokens(text: str) -> list[str]:
    stripped = TOKEN_PATTERN.sub("", text)
    if "[" in stripped or "]" in stripped:
        raise ValueError(
            "Unsupported or malformed bracket content detected. Use simple [Field Name] or [Option A/Option B] tokens."
        )

    tokens: list[str] = []
    for match in TOKEN_PATTERN.finditer(text):
        token = match.group(0)
        inner = token[1:-1].strip()
        if not inner:
            raise ValueError("Empty bracket placeholders are not supported.")
        if re.search(r"[{}=]", inner) or len(inner) > 80 or re.search(r"[.;:]{2,}", inner):
            raise ValueError(
                "Unsupported bracket syntax detected. Keep placeholders short and use only simple slash-separated options."
            )
        if "/" in inner:
            parts = [part.strip() for part in inner.split("/")]
            if len(parts) < 2 or any(not part for part in parts):
                raise ValueError("Choice placeholders must contain two or more non-empty options.")
        tokens.append(token)
    return tokens


def extract_placeholders_from_docx(docx_path: Path) -> dict:
    tokens: list[str] = []
    seen: set[str] = set()
    text_values = _collect_docx_texts(docx_path)
    full_text = "\n".join(text_values)

    for token in _validate_tokens(full_text):
        if token in seen:
            continue
        seen.add(token)
        tokens.append(token)

    return {
        "token_texts": tokens,
        "document_excerpt": full_text[:5000],
    }


def _infer_placeholder(token_text: str) -> dict:
    inner = token_text[1:-1].strip()
    lower = inner.lower()
    options = [item.strip() for item in inner.split("/") if item.strip()] if "/" in inner else []
    input_mode = "choose" if options else "fill"

    if options:
        kind = "enum"
    elif any(word in lower for word in ("date", "deadline", "closing", "signing")):
        kind = "date"
    elif any(word in lower for word in ("amount", "price", "purchase", "consideration", "fee")):
        kind = "currency"
    elif any(word in lower for word in ("buyer", "seller", "company", "target", "counterparty")):
        kind = "party"
    elif any(word in lower for word in ("consent", "approval", "yes", "no")):
        kind = "boolean"
    else:
        kind = "text"

    label = inner
    key = re.sub(r"[^a-z0-9]+", "_", lower).strip("_")
    description = (
        f"Select one of the approved drafting options for {label}."
        if input_mode == "choose"
        else f"Provide the value for {label}."
    )
    extraction_hint = f"Look in the inbound email for references that identify {label}."

    return {
        "token_text": token_text,
        "label": label,
        "key": key,
        "description": description,
        "input_mode": input_mode,
        "kind": kind,
        "options": options,
        "required": True,
        "format_rule": "",
        "extraction_hint": extraction_hint,
        "value": "",
        "found": False,
        "confidence": 0,
    }


def _placeholder_schema() -> dict:
    return {
        "name": "template_schema_metadata",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "placeholders": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "token_text": {"type": "string"},
                            "description": {"type": "string"},
                            "input_mode": {"type": "string", "enum": ["fill", "choose"]},
                            "kind": {
                                "type": "string",
                                "enum": ["text", "date", "enum", "party", "currency", "boolean"],
                            },
                            "options": {"type": "array", "items": {"type": "string"}},
                            "required": {"type": "boolean"},
                            "format_rule": {"type": "string"},
                            "extraction_hint": {"type": "string"},
                        },
                        "required": [
                            "token_text",
                            "description",
                            "input_mode",
                            "kind",
                            "options",
                            "required",
                            "format_rule",
                            "extraction_hint",
                        ],
                    },
                }
            },
            "required": ["placeholders"],
        },
    }


def _enrich_with_llm(template_name: str, excerpt: str, placeholders: list[dict]) -> tuple[list[dict], str]:
    content = request_structured_json(
        messages=[
            {
                "role": "system",
                "content": (
                    "You create placeholder metadata for internal M&A legal DOCX templates. "
                    "Preserve the detected token_text values. "
                    "Describe each placeholder in business/legal language. "
                    "Use input_mode=choose only for explicit option choices."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "template_name": template_name,
                        "document_excerpt": excerpt,
                        "detected_placeholders": placeholders,
                    },
                    indent=2,
                ),
            },
        ],
        schema=_placeholder_schema(),
        timeout=45.0,
    )

    try:
        if not content:
            return placeholders, "heuristic_fallback"
        llm_payload = json.loads(content)
        llm_map = {
            item["token_text"]: item
            for item in llm_payload.get("placeholders", [])
            if item.get("token_text")
        }
        enriched = []
        for placeholder in placeholders:
            candidate = llm_map.get(placeholder["token_text"], {})
            input_mode = candidate.get("input_mode", placeholder["input_mode"])
            options = candidate.get("options", placeholder["options"])
            if input_mode == "choose" and not options:
                options = placeholder["options"]
            enriched.append(
                {
                    **placeholder,
                    "description": candidate.get("description", placeholder["description"]).strip()
                    or placeholder["description"],
                    "input_mode": input_mode if input_mode in {"fill", "choose"} else placeholder["input_mode"],
                    "kind": candidate.get("kind", placeholder["kind"]),
                    "options": options,
                    "required": bool(candidate.get("required", placeholder["required"])),
                    "format_rule": candidate.get("format_rule", placeholder["format_rule"]).strip(),
                    "extraction_hint": candidate.get("extraction_hint", placeholder["extraction_hint"]).strip()
                    or placeholder["extraction_hint"],
                }
            )
        return enriched, "llm"
    except Exception:
        return placeholders, "heuristic_fallback"


def generate_schema_for_template(docx_path: Path) -> dict:
    inspection = extract_placeholders_from_docx(docx_path)
    inferred = [_infer_placeholder(token_text) for token_text in inspection["token_texts"]]
    placeholders, metadata_source = _enrich_with_llm(
        template_name=docx_path.stem,
        excerpt=inspection["document_excerpt"],
        placeholders=inferred,
    )
    return {
        "template_id": stable_template_id(docx_path),
        "template_name": docx_path.stem.replace("_", " ").strip() or docx_path.stem,
        "version": "layout",
        "source_docx": docx_path.name,
        "source_json": schema_path_for(docx_path).name,
        "generated_at": utcnow(),
        "metadata_source": metadata_source,
        "token_texts": inspection["token_texts"],
        "placeholders": placeholders,
    }


def ensure_layout_schemas() -> dict:
    directory = ensure_layout_dir()
    generated: list[str] = []
    existing: list[str] = []
    invalid: list[dict] = []
    for docx_path in sorted(directory.glob("*.docx")):
        json_path = schema_path_for(docx_path)
        if json_path.exists():
            existing.append(docx_path.name)
            continue
        try:
            schema = generate_schema_for_template(docx_path)
            json_path.write_text(json.dumps(schema, indent=2, ensure_ascii=True), encoding="utf-8")
            generated.append(docx_path.name)
        except Exception as exc:
            invalid.append({"file": docx_path.name, "error": str(exc)})
    return {"generated": generated, "existing": existing, "invalid": invalid}


def _load_schema(json_path: Path) -> dict:
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    placeholders = []
    for placeholder in payload.get("placeholders", []):
        base = _infer_placeholder(placeholder["token_text"])
        merged = {**base, **placeholder}
        merged["value"] = merged.get("value", "")
        merged["found"] = bool(merged.get("found", False))
        merged["confidence"] = int(merged.get("confidence", 0) or 0)
        placeholders.append(merged)
    return {
        "template_id": payload.get("template_id") or stable_template_id(json_path.with_suffix(".docx")),
        "template_name": payload.get("template_name") or json_path.stem.replace("_", " "),
        "version": payload.get("version", "layout"),
        "metadata_source": payload.get("metadata_source", "heuristic_fallback"),
        "token_texts": payload.get("token_texts", [item["token_text"] for item in placeholders]),
        "placeholders": placeholders,
    }


def _entry_from_docx(docx_path: Path) -> dict:
    json_path = schema_path_for(docx_path)
    entry = {
        "id": stable_template_id(docx_path),
        "name": docx_path.stem.replace("_", " ").strip() or docx_path.stem,
        "version": "layout",
        "status": "published",
        "metadata_source": "unknown",
        "token_texts": [],
        "placeholders": [],
        "docx_path": str(docx_path),
        "json_path": str(json_path),
        "schema_status": "json_missing",
        "placeholder_count": 0,
        "updated_at": _path_updated_at(docx_path),
        "error": "",
    }
    if not json_path.exists():
        return entry
    entry["updated_at"] = _path_updated_at(json_path)
    try:
        schema = _load_schema(json_path)
    except Exception as exc:
        entry["schema_status"] = "invalid_json"
        entry["error"] = str(exc)
        return entry
    entry.update(
        {
            "id": schema["template_id"],
            "name": schema["template_name"],
            "version": schema["version"],
            "metadata_source": schema["metadata_source"],
            "token_texts": schema["token_texts"],
            "placeholders": schema["placeholders"],
            "schema_status": "ready",
            "placeholder_count": len(schema["placeholders"]),
        }
    )
    return entry


def list_layout_template_summaries() -> list[dict]:
    directory = ensure_layout_dir()
    return [_entry_from_docx(docx_path) for docx_path in sorted(directory.glob("*.docx"))]


def list_layout_templates() -> list[dict]:
    return [
        template
        for template in list_layout_template_summaries()
        if template["schema_status"] == "ready"
    ]


def get_layout_template_summary(template_id: str | None) -> dict | None:
    if not template_id:
        return None
    for template in list_layout_template_summaries():
        if template["id"] == template_id:
            return template
    return None


def get_layout_template(template_id: str | None) -> dict | None:
    template = get_layout_template_summary(template_id)
    if not template or template["schema_status"] != "ready":
        return None
    return template


def layout_status() -> dict:
    directory = ensure_layout_dir()
    docx_files = sorted(directory.glob("*.docx"))
    json_files = sorted(directory.glob("*.json"))
    entries = list_layout_template_summaries()
    return {
        "directory": str(directory),
        "docx_count": len(docx_files),
        "json_count": len(json_files),
        "docx_files": [path.name for path in docx_files],
        "json_files": [path.name for path in json_files],
        "ready_count": len([entry for entry in entries if entry["schema_status"] == "ready"]),
        "invalid_count": len([entry for entry in entries if entry["schema_status"] == "invalid_json"]),
        "entries": entries,
    }
