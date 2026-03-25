from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from docx import Document
from docx.section import Section
from docx.table import _Cell, Table
from docx.text.paragraph import Paragraph

from .config import layout_dir
from .llm import request_structured_json


TOKEN_PATTERN = re.compile(r"\[[^[\]\r\n]+\]")
INSTRUCTION_KEYWORDS = (
    "insert",
    "check",
    "choose",
    "select",
    "delete",
    "omit",
    "include",
    "optional",
    "cpd",
    "tbd",
    "to be completed",
    "complete",
    "determine",
)
JOINER_KEYWORDS = (
    "or",
    "and/or",
    "subject to",
    "supported by",
    "whether to include",
    "if",
    "unless",
    "where relevant",
)
OPTIONAL_NOTE_KEYWORDS = ("include", "omit", "delete", "remove", "whether to include", "optional")
FILL_PART_KEYWORDS = (
    "insert",
    "date",
    "name",
    "amount",
    "number",
    "check",
    "specify",
    "complete",
    "credit",
    "guarantee",
    "borrower",
    "guarantor",
    "provider",
)
SCHEMA_VERSION = 2
READY_REVIEW_STATUSES = {"approved", "approved_legacy"}
FIELD_INPUT_MODES = {"fill", "choose", "choose_fill", "toggle", "party_list"}
FIELD_KINDS = {"text", "date", "enum", "party", "currency", "boolean"}
GROUP_KINDS = {"section", "clause", "clause_builder", "repeatable_party_group"}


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


def _paragraph_segments(paragraph: Paragraph) -> list[dict]:
    segments: list[dict] = []
    cursor = 0
    for run in paragraph.runs:
        text = run.text or ""
        if not text:
            continue
        segments.append(
            {
                "start": cursor,
                "end": cursor + len(text),
                "text": text,
                "highlighted": bool(getattr(run.font, "highlight_color", None)),
            }
        )
        cursor += len(text)
    if not segments and paragraph.text:
        segments.append(
            {
                "start": 0,
                "end": len(paragraph.text),
                "text": paragraph.text,
                "highlighted": False,
            }
        )
    return segments


def _append_paragraph_block(blocks: list[dict], paragraph: Paragraph, location: str) -> None:
    text = paragraph.text or ""
    if not text.strip():
        return
    blocks.append(
        {
            "block_id": f"block_{len(blocks) + 1}",
            "location": location,
            "text": text,
            "segments": _paragraph_segments(paragraph),
        }
    )


def _append_table_blocks(blocks: list[dict], table: Table, location: str) -> None:
    for row_index, row in enumerate(table.rows, start=1):
        for cell_index, cell in enumerate(row.cells, start=1):
            _append_cell_blocks(blocks, cell, f"{location}.r{row_index}c{cell_index}")


def _append_cell_blocks(blocks: list[dict], cell: _Cell, location: str) -> None:
    for paragraph_index, paragraph in enumerate(cell.paragraphs, start=1):
        _append_paragraph_block(blocks, paragraph, f"{location}.p{paragraph_index}")
    for table_index, table in enumerate(cell.tables, start=1):
        _append_table_blocks(blocks, table, f"{location}.t{table_index}")


def _collect_docx_blocks(docx_path: Path) -> list[dict]:
    document = Document(docx_path)
    blocks: list[dict] = []

    for paragraph_index, paragraph in enumerate(document.paragraphs, start=1):
        _append_paragraph_block(blocks, paragraph, f"body.p{paragraph_index}")
    for table_index, table in enumerate(document.tables, start=1):
        _append_table_blocks(blocks, table, f"body.t{table_index}")

    seen_parts: set[int] = set()
    for section_index, section in enumerate(document.sections, start=1):
        section = section  # type: Section
        for part_name, part in (
            ("header", section.header),
            ("first_header", section.first_page_header),
            ("even_header", section.even_page_header),
            ("footer", section.footer),
            ("first_footer", section.first_page_footer),
            ("even_footer", section.even_page_footer),
        ):
            element_id = id(part._element)
            if element_id in seen_parts:
                continue
            seen_parts.add(element_id)
            for paragraph_index, paragraph in enumerate(part.paragraphs, start=1):
                _append_paragraph_block(
                    blocks,
                    paragraph,
                    f"section{section_index}.{part_name}.p{paragraph_index}",
                )
            for table_index, table in enumerate(part.tables, start=1):
                _append_table_blocks(
                    blocks,
                    table,
                    f"section{section_index}.{part_name}.t{table_index}",
                )

    return blocks


def _validate_brackets(text: str) -> list[str]:
    stripped = TOKEN_PATTERN.sub("", text)
    if "[" in stripped or "]" in stripped:
        raise ValueError(
            "Unsupported or malformed bracket content detected. Fix unmatched brackets before importing the template."
        )

    tokens: list[str] = []
    for match in TOKEN_PATTERN.finditer(text):
        token = match.group(0)
        inner = token[1:-1].strip()
        if not inner:
            raise ValueError("Empty bracket placeholders are not supported.")
        if re.search(r"[{}=]", inner):
            raise ValueError("Unsupported bracket syntax detected. Curly braces and assignment markers are not allowed.")
        tokens.append(token)
    return tokens


def _find_parenthetical_instruction_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    stack: list[int] = []
    for index, char in enumerate(text):
        if char == "(":
            stack.append(index)
        elif char == ")" and stack:
            start = stack.pop()
            if stack:
                continue
            inner = text[start + 1 : index].strip().lower()
            if "/" in inner or any(keyword in inner for keyword in INSTRUCTION_KEYWORDS):
                spans.append((start, index + 1))
    return spans


def _span_is_highlighted(segments: list[dict], start: int, end: int) -> bool:
    for segment in segments:
        if segment["end"] <= start or segment["start"] >= end:
            continue
        if segment["highlighted"]:
            return True
    return False


def _context_slice(text: str, start: int, end: int, width: int = 120) -> tuple[str, str]:
    before = text[max(0, start - width) : start]
    after = text[end : min(len(text), end + width)]
    return before.strip(), after.strip()


def _add_candidate(
    candidates: list[dict],
    seen: set[tuple[str, int, int]],
    *,
    block: dict,
    start: int,
    end: int,
    strategy: str,
) -> None:
    text = block["text"][start:end].strip()
    if not text:
        return
    key = (block["block_id"], start, end)
    if key in seen:
        return
    seen.add(key)
    before, after = _context_slice(block["text"], start, end)
    candidates.append(
        {
            "candidate_id": f"candidate_{len(candidates) + 1}",
            "block_id": block["block_id"],
            "location": block["location"],
            "span_text": text,
            "start": start,
            "end": end,
            "strategy": strategy,
            "highlighted": _span_is_highlighted(block["segments"], start, end),
            "context_before": before,
            "context_after": after,
        }
    )


def _is_joinable_gap(gap: str) -> bool:
    stripped = gap.strip().lower()
    if not stripped:
        return True
    if len(stripped) > 160:
        return False
    if "/" in stripped:
        return True
    if re.fullmatch(r"[\s,;:().-]*", gap):
        return True
    return any(keyword in stripped for keyword in JOINER_KEYWORDS)


def _expand_optional_clause_start(text: str, start: int) -> int:
    prefix = text[:start]
    comma = prefix.rfind(",")
    semicolon = prefix.rfind(";")
    colon = prefix.rfind(":")
    boundary = max(comma, semicolon, colon)
    if boundary == -1:
        return start
    left = boundary
    while left > 0 and text[left - 1].isspace():
        left -= 1
    return left


def _extract_candidate_spans(blocks: list[dict]) -> list[dict]:
    candidates: list[dict] = []
    seen: set[tuple[str, int, int]] = set()

    for block in blocks:
        text = block["text"]
        bracket_spans = [(match.start(), match.end()) for match in TOKEN_PATTERN.finditer(text)]
        for start, end in bracket_spans:
            _add_candidate(candidates, seen, block=block, start=start, end=end, strategy="bracket_token")

        parenthetical_spans = _find_parenthetical_instruction_spans(text)
        for start, end in parenthetical_spans:
            _add_candidate(candidates, seen, block=block, start=start, end=end, strategy="parenthetical_instruction")

        grouped_spans = sorted(bracket_spans + parenthetical_spans)
        for start_index in range(len(grouped_spans)):
            current_start, current_end = grouped_spans[start_index]
            for end_index in range(start_index + 1, min(len(grouped_spans), start_index + 4)):
                next_start, next_end = grouped_spans[end_index]
                gap = text[current_end:next_start]
                if not _is_joinable_gap(gap):
                    break
                current_end = next_end
                _add_candidate(
                    candidates,
                    seen,
                    block=block,
                    start=current_start,
                    end=current_end,
                    strategy="grouped_clause",
                )

        for start, end in bracket_spans:
            inner = text[start:end].lower()
            if not any(keyword in inner for keyword in OPTIONAL_NOTE_KEYWORDS):
                continue
            expanded_start = _expand_optional_clause_start(text, start)
            if expanded_start < start:
                _add_candidate(
                    candidates,
                    seen,
                    block=block,
                    start=expanded_start,
                    end=end,
                    strategy="optional_clause",
                )

    return candidates


def _is_fill_like_bracket_part(part: str) -> bool:
    lower = part.strip().lower()
    if not lower:
        return True
    if re.fullmatch(r"[x?]+", lower):
        return True
    if any(keyword in lower for keyword in FILL_PART_KEYWORDS):
        return True
    if len(lower) >= 18 and not re.fullmatch(r"[A-Z0-9 /-]+", part.strip()):
        return True
    return False


def _derive_fill_label(fill_parts: list[str], kind: str) -> str:
    if kind == "currency":
        return "Amount"
    if not fill_parts:
        return "Value"
    part = fill_parts[0].strip()
    lower = part.lower()
    if re.fullmatch(r"[x?]+", lower):
        return "Value"
    if "date" in lower:
        return "Date"
    if "name" in lower:
        return "Name"
    if "amount" in lower:
        return "Amount"
    cleaned = re.sub(r"^(insert|cpd to insert|cpd to check with credit on whether to include)\s+", "", part, flags=re.I)
    return cleaned[:1].upper() + cleaned[1:] if cleaned else "Value"


def _derive_input_mode_and_options(token_text: str, kind: str) -> tuple[str, list[str], str]:
    if "/" not in token_text:
        return "fill", [], ""

    bracket_parts = [item.strip() for item in re.findall(r"\[([^[\]\r\n]+)\]", token_text)]
    if len(bracket_parts) >= 2:
        choose_parts = [part for part in bracket_parts if not _is_fill_like_bracket_part(part)]
        fill_parts = [part for part in bracket_parts if _is_fill_like_bracket_part(part)]
        if choose_parts and fill_parts:
            return "choose_fill", choose_parts, _derive_fill_label(fill_parts, kind)

    inner = token_text[1:-1].strip() if token_text.startswith("[") and token_text.endswith("]") else token_text
    options = [item.strip("[] ").strip() for item in inner.split("/") if item.strip()]
    if len(options) >= 2:
        return "choose", options, ""
    return "fill", [], ""


def extract_placeholders_from_docx(docx_path: Path) -> dict:
    blocks = _collect_docx_blocks(docx_path)
    raw_tokens: list[str] = []
    seen_tokens: set[str] = set()

    for block in blocks:
        for token in _validate_brackets(block["text"]):
            if token in seen_tokens:
                continue
            seen_tokens.add(token)
            raw_tokens.append(token)

    candidates = _extract_candidate_spans(blocks)
    return {
        "token_texts": raw_tokens,
        "document_excerpt": "\n".join(block["text"] for block in blocks)[:8000],
        "blocks": [
            {
                "block_id": block["block_id"],
                "location": block["location"],
                "text": block["text"],
            }
            for block in blocks
        ],
        "candidates": candidates,
    }


def _infer_placeholder(token_text: str) -> dict:
    inner = token_text[1:-1].strip() if token_text.startswith("[") and token_text.endswith("]") else token_text.strip()
    lower = inner.lower()
    if any(word in lower for word in ("date", "deadline", "closing", "signing", "maturity")):
        kind = "date"
    elif any(word in lower for word in ("amount", "price", "purchase", "consideration", "fee", "limit", "usd", "sgd")):
        kind = "currency"
    elif any(word in lower for word in ("buyer", "seller", "company", "target", "counterparty", "borrower", "guarantor")):
        kind = "party"
    elif any(word in lower for word in ("consent", "approval", "yes", "no")):
        kind = "boolean"
    else:
        kind = "text"

    input_mode, options, fill_label = _derive_input_mode_and_options(token_text, kind)

    if input_mode == "choose":
        kind = "enum"

    label_seed = re.sub(r"[\[\]()]", "", inner).strip()
    key = re.sub(r"[^a-z0-9]+", "_", label_seed.lower()).strip("_") or "placeholder"
    description = {
        "choose": f"Select the approved drafting option for {label_seed or 'this clause'}.",
        "choose_fill": f"Select the approved drafting option and provide the linked {fill_label.lower() or 'value'} for {label_seed or 'this clause'}.",
        "fill": f"Provide the value for {label_seed or 'this placeholder'}.",
    }[input_mode]
    extraction_hint = f"Look in the inbound email for references that identify {label_seed or 'this value'}."

    return {
        "token_text": token_text,
        "label": label_seed or inner or "Placeholder",
        "key": key,
        "description": description,
        "input_mode": input_mode,
        "kind": kind,
        "options": options if input_mode in {"choose", "choose_fill"} else [],
        "fill_label": fill_label,
        "required": True,
        "format_rule": "",
        "extraction_hint": extraction_hint,
        "value": "",
        "found": False,
        "confidence": 0,
    }


def _llm_detection_schema() -> dict:
    return {
        "name": "template_placeholder_detection",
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
                            "candidate_id": {"type": "string"},
                            "label": {"type": "string"},
                            "description": {"type": "string"},
                            "input_mode": {"type": "string", "enum": ["fill", "choose", "choose_fill"]},
                            "kind": {
                                "type": "string",
                                "enum": ["text", "date", "enum", "party", "currency", "boolean"],
                            },
                            "options": {"type": "array", "items": {"type": "string"}},
                            "fill_label": {"type": "string"},
                            "required": {"type": "boolean"},
                            "format_rule": {"type": "string"},
                            "extraction_hint": {"type": "string"},
                            "review_required": {"type": "boolean"},
                            "detection_confidence": {
                                "type": "integer",
                                "minimum": 0,
                                "maximum": 100,
                            },
                        },
                        "required": [
                            "candidate_id",
                            "label",
                            "description",
                            "input_mode",
                            "kind",
                            "options",
                            "fill_label",
                            "required",
                            "format_rule",
                            "extraction_hint",
                            "review_required",
                            "detection_confidence",
                        ],
                    },
                }
            },
            "required": ["placeholders"],
        },
    }


def _detect_placeholders_with_llm(template_name: str, inspection: dict) -> tuple[list[dict] | None, str]:
    if not inspection["candidates"]:
        return [], "heuristic_fallback"

    content = request_structured_json(
        messages=[
            {
                "role": "system",
                "content": (
                    "You analyze DOCX legal templates and identify replaceable drafting placeholders. "
                    "Use only the provided candidate_id values. "
                    "Prefer the widest exact candidate span that corresponds to one drafting decision. "
                    "Detect fill-in values, choose-one alternatives, choose-one-plus-fill constructs, and optional clauses controlled by CPD or drafting notes. "
                    "If a CPD or drafting note governs nearby text, prefer a candidate that includes the governed clause, not only the note. "
                    "Return only placeholders that should appear in the user workflow. "
                    "For choose placeholders, provide clean option strings without bracket characters when possible. "
                    "For choose_fill placeholders, provide the discrete choice options plus a short fill_label such as Amount or Date. "
                    "For fill placeholders, options must be an empty array and fill_label must be empty."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "template_name": template_name,
                        "document_blocks": inspection["blocks"],
                        "candidate_spans": inspection["candidates"],
                    },
                    indent=2,
                ),
            },
        ],
        schema=_llm_detection_schema(),
        timeout=60.0,
    )

    try:
        if not content:
            return None, "heuristic_fallback"
        payload = json.loads(content)
        candidate_map = {
            candidate["candidate_id"]: candidate
            for candidate in inspection["candidates"]
        }
        placeholders: list[dict] = []
        seen_token_texts: set[str] = set()
        for item in payload.get("placeholders", []):
            candidate = candidate_map.get(item.get("candidate_id", ""))
            if not candidate:
                continue
            token_text = candidate["span_text"]
            if token_text in seen_token_texts:
                continue
            seen_token_texts.add(token_text)
            base = _infer_placeholder(token_text)
            input_mode = item.get("input_mode", base["input_mode"])
            options = []
            for option in item.get("options", []):
                text = str(option).strip()
                if text or option == "":
                    options.append(text)
            if input_mode in {"choose", "choose_fill"} and not options:
                options = base["options"]
            fill_label = str(item.get("fill_label", base.get("fill_label", ""))).strip()
            placeholders.append(
                {
                    **base,
                    "token_text": token_text,
                    "label": str(item.get("label", base["label"])).strip() or base["label"],
                    "description": str(item.get("description", base["description"])).strip() or base["description"],
                    "input_mode": input_mode if input_mode in {"fill", "choose", "choose_fill"} else base["input_mode"],
                    "kind": str(item.get("kind", base["kind"])),
                    "options": options if input_mode in {"choose", "choose_fill"} else [],
                    "fill_label": fill_label if input_mode == "choose_fill" else "",
                    "required": bool(item.get("required", base["required"])),
                    "format_rule": str(item.get("format_rule", base["format_rule"])).strip(),
                    "extraction_hint": str(item.get("extraction_hint", base["extraction_hint"])).strip()
                    or base["extraction_hint"],
                    "source_candidate_id": candidate["candidate_id"],
                    "source_location": candidate["location"],
                    "review_required": bool(item.get("review_required", False)),
                    "detection_confidence": int(item.get("detection_confidence", 0) or 0),
                    "highlighted": candidate["highlighted"],
                }
            )
        return placeholders, "llm_detection" if placeholders else "heuristic_fallback"
    except Exception:
        return None, "heuristic_fallback"


def generate_schema_for_template(docx_path: Path) -> dict:
    inspection = extract_placeholders_from_docx(docx_path)
    placeholders, metadata_source = _detect_placeholders_with_llm(
        template_name=docx_path.stem,
        inspection=inspection,
    )
    if placeholders is None:
        placeholders = [_infer_placeholder(token_text) for token_text in inspection["token_texts"]]
        metadata_source = "heuristic_fallback"
    return _build_schema_v2(
        docx_path=docx_path,
        placeholders=placeholders,
        inspection=inspection,
        metadata_source=metadata_source,
        review_status="draft_detected",
    )


def _clean_slug(value: str, fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or fallback


def _field_defaults() -> dict:
    return {
        "options": [],
        "fill_label": "",
        "depends_on": [],
        "exclusive_with": [],
        "default_rule": "",
        "render_target": "replace_span",
        "source_candidate_ids": [],
        "source_locations": [],
        "review_required": False,
        "detection_confidence": 0,
        "instruction_text": "",
        "value": "",
        "value_payload": {},
        "found": False,
        "confidence": 0,
    }


def _candidate_map(inspection: dict) -> dict[str, dict]:
    return {
        item["candidate_id"]: item
        for item in inspection.get("candidates", [])
    }


def _location_map(inspection: dict) -> dict[str, dict]:
    return {
        item["location"]: item
        for item in inspection.get("blocks", [])
    }


def _clause_label_from_context(text: str) -> str:
    prefix = text.split(":", 1)[0].strip()
    prefix = re.sub(r"^[a-z0-9().\s]+", "", prefix, count=1, flags=re.I) if len(prefix) <= 4 else prefix
    if ":" in text:
        candidate = text.split(":", 1)[0].strip()
    else:
        candidate = prefix
    candidate = re.sub(r"^[a-z0-9().\s]+", "", candidate, flags=re.I).strip() or candidate.strip()
    return candidate[:120] or "Clause"


def _find_group_label_for_placeholder(placeholder: dict, inspection: dict) -> str:
    candidate_id = placeholder.get("source_candidate_id")
    candidate = _candidate_map(inspection).get(candidate_id or "")
    if candidate:
        block = _location_map(inspection).get(candidate["location"])
        if block:
            label = _clause_label_from_context(block["text"])
            if label:
                return label
    token = placeholder.get("token_text", "")
    return placeholder.get("label") or token or "Clause"


def _group_kind_from_fields(fields: list[dict], label: str) -> str:
    lower_label = label.lower()
    if any(field.get("input_mode") == "party_list" for field in fields) or "borrower" in lower_label:
        return "repeatable_party_group"
    if "security" in lower_label or "credit support" in lower_label:
        return "clause_builder"
    return "clause"


def _build_group_entry(group_id: str, label: str, fields: list[dict], inspection: dict) -> dict:
    candidate_ids = [candidate_id for field in fields for candidate_id in field.get("source_candidate_ids", [])]
    locations = [location for field in fields for location in field.get("source_locations", [])]
    previews: list[str] = []
    location_lookup = _location_map(inspection)
    for location in locations:
        block = location_lookup.get(location)
        if block and block["text"] not in previews:
            previews.append(block["text"])
    return {
        "id": group_id,
        "label": label,
        "kind": _group_kind_from_fields(fields, label),
        "description": f"{label} drafting controls",
        "parent_group_id": "group_root",
        "order": 0,
        "field_keys": [field["key"] for field in fields],
        "child_group_ids": [],
        "source_candidate_ids": list(dict.fromkeys(candidate_ids)),
        "source_locations": list(dict.fromkeys(locations)),
        "clause_preview": "\n\n".join(previews[:2]),
    }


def _maybe_build_security_credit_support_group(
    groups: list[dict],
    fields: list[dict],
    inspection: dict,
) -> tuple[list[dict], list[dict]]:
    locations = _location_map(inspection)
    security_block = next(
        (
            block
            for block in inspection.get("blocks", [])
            if "security / credit support" in block["text"].lower()
        ),
        None,
    )
    if not security_block:
        return groups, fields

    existing = {field["key"] for field in fields}
    related_fields = [field for field in fields if security_block["location"] in field.get("source_locations", [])]
    related_keys = {field["key"] for field in related_fields}
    group_id = "group_security_credit_support"

    def append_field(field: dict) -> None:
        if field["key"] in existing:
            return
        existing.add(field["key"])
        fields.append(field)
        related_fields.append(field)
        related_keys.add(field["key"])

    append_field(
        {
            **_field_defaults(),
            "key": "security_unsecured",
            "label": "Unsecured Structure",
            "description": "Toggle this if the facility remains unsecured.",
            "group_id": group_id,
            "order": len(related_fields) + 1,
            "required": False,
            "input_mode": "toggle",
            "kind": "boolean",
            "render_target": "toggle_clause",
            "instruction_text": "The Facility shall be unsecured, subject to the terms and conditions in the GTA.",
            "exclusive_with": ["security_interest_enabled", "guarantee_enabled"],
            "source_candidate_ids": [field.get("source_candidate_ids", [""])[0] for field in related_fields if field.get("source_candidate_ids")][:1],
            "source_locations": [security_block["location"]],
            "review_required": True,
            "detection_confidence": 72,
            "value_payload": {"enabled": False},
        }
    )
    append_field(
        {
            **_field_defaults(),
            "key": "security_interest_enabled",
            "label": "Security Interest",
            "description": "Toggle this if the facility is secured.",
            "group_id": group_id,
            "order": len(related_fields) + 1,
            "required": False,
            "input_mode": "toggle",
            "kind": "boolean",
            "render_target": "toggle_clause",
            "instruction_text": "The Facility is secured.",
            "exclusive_with": ["security_unsecured"],
            "source_locations": [security_block["location"]],
            "review_required": True,
            "detection_confidence": 72,
            "value_payload": {"enabled": False},
        }
    )
    append_field(
        {
            **_field_defaults(),
            "key": "guarantee_enabled",
            "label": "Guarantee Support",
            "description": "Toggle this if a guarantee or third-party credit support applies.",
            "group_id": group_id,
            "order": len(related_fields) + 1,
            "required": False,
            "input_mode": "toggle",
            "kind": "boolean",
            "render_target": "toggle_clause",
            "instruction_text": "Supported by a guarantee to be granted by the Guarantor.",
            "exclusive_with": ["security_unsecured"],
            "source_locations": [security_block["location"]],
            "review_required": True,
            "detection_confidence": 72,
            "value_payload": {"enabled": False},
        }
    )
    append_field(
        {
            **_field_defaults(),
            "key": "credit_support_type",
            "label": "Type of Credit Support",
            "description": "Describe the nature of the security interest or guarantee.",
            "group_id": group_id,
            "order": len(related_fields) + 1,
            "required": False,
            "input_mode": "fill",
            "kind": "text",
            "depends_on": [{"field": "security_interest_enabled", "equals": True}, {"field": "guarantee_enabled", "equals": True}],
            "render_target": "replace_clause",
            "instruction_text": "Insert description of nature of security interest(s)/guarantee.",
            "source_locations": [security_block["location"]],
            "review_required": True,
            "detection_confidence": 65,
        }
    )
    append_field(
        {
            **_field_defaults(),
            "key": "guarantors_or_providers",
            "label": "Guarantors or Credit Providers",
            "description": "List the guarantor(s) or third-party credit provider(s).",
            "group_id": group_id,
            "order": len(related_fields) + 1,
            "required": False,
            "input_mode": "party_list",
            "kind": "party",
            "depends_on": [{"field": "guarantee_enabled", "equals": True}],
            "render_target": "repeatable_party_list",
            "instruction_text": "Insert full legal name of the guarantor(s) or third-party credit provider(s).",
            "source_locations": [security_block["location"]],
            "review_required": True,
            "detection_confidence": 66,
            "value_payload": {"parties": []},
        }
    )

    groups = [group for group in groups if group["id"] != group_id]
    groups.append(
        {
            "id": group_id,
            "label": "Security / Credit Support",
            "kind": "clause_builder",
            "description": "Compound drafting decisions for unsecured, secured, and guarantee-backed structures.",
            "parent_group_id": "group_root",
            "order": len(groups) + 1,
            "field_keys": [field["key"] for field in related_fields],
            "child_group_ids": [],
            "source_candidate_ids": [],
            "source_locations": [security_block["location"]],
            "clause_preview": locations[security_block["location"]]["text"],
        }
    )
    return groups, fields


def _maybe_build_borrower_companion_fields(
    groups: list[dict],
    fields: list[dict],
    inspection: dict,
) -> tuple[list[dict], list[dict]]:
    borrower_field = next(
        (
            field
            for field in fields
            if "borrower" in field["label"].lower() and field.get("input_mode") in {"fill", "party_list"}
        ),
        None,
    )
    if not borrower_field:
        return groups, fields
    borrower_field["input_mode"] = "party_list"
    borrower_field["kind"] = "party"
    borrower_field["render_target"] = "repeatable_party_list"
    borrower_field["value_payload"] = borrower_field.get("value_payload") or {"parties": []}
    borrower_field["label"] = "Borrowers"
    borrower_field["key"] = "borrowers"
    group_id = borrower_field.get("group_id") or "group_borrowers"
    borrower_field["group_id"] = group_id

    if not any(group["id"] == group_id for group in groups):
        groups.append(
            {
                "id": group_id,
                "label": "Borrower Terms",
                "kind": "repeatable_party_group",
                "description": "Borrower names and related defined-term drafting choices.",
                "parent_group_id": "group_root",
                "order": len(groups) + 1,
                "field_keys": [borrower_field["key"]],
                "child_group_ids": [],
                "source_candidate_ids": borrower_field.get("source_candidate_ids", []),
                "source_locations": borrower_field.get("source_locations", []),
                "clause_preview": "",
            }
        )
    if not any(field["key"] == "borrower_reference_variant" for field in fields):
        fields.append(
            {
                **_field_defaults(),
                "key": "borrower_reference_variant",
                "label": "Borrower Reference Variant",
                "description": "Choose whether the drafting should use the singular Borrower definition or the plural each Borrower formulation.",
                "group_id": group_id,
                "order": borrower_field.get("order", 0) + 1,
                "required": False,
                "input_mode": "choose",
                "kind": "enum",
                "options": ["Borrower", "each Borrower"],
                "default_rule": "borrower_count=1 -> Borrower; borrower_count>1 -> each Borrower",
                "render_target": "defined_term_variant",
                "instruction_text": 'Controls the defined term wording for "Borrower".',
                "source_candidate_ids": borrower_field.get("source_candidate_ids", []),
                "source_locations": borrower_field.get("source_locations", []),
                "review_required": True,
                "detection_confidence": 68,
            }
        )
        for group in groups:
            if group["id"] == group_id and "borrower_reference_variant" not in group["field_keys"]:
                group["field_keys"].append("borrower_reference_variant")
    return groups, fields


def _maybe_build_optional_clause_toggles(
    groups: list[dict],
    fields: list[dict],
    inspection: dict,
) -> tuple[list[dict], list[dict]]:
    existing = {field["key"] for field in fields}
    existing_labels = {str(field.get("label") or "").strip().lower() for field in fields}
    candidate_lookup = _candidate_map(inspection)
    for candidate in inspection.get("candidates", []):
        span_lower = candidate["span_text"].lower()
        if candidate["strategy"] not in {"optional_clause", "grouped_clause"}:
            continue
        if "cpd" not in span_lower and not any(keyword in span_lower for keyword in OPTIONAL_NOTE_KEYWORDS):
            continue
        location_block = _location_map(inspection).get(candidate["location"])
        if not location_block:
            continue
        group_label = _clause_label_from_context(location_block["text"])
        group_id = f"group_{_clean_slug(group_label, 'clause')}"
        clause_text = candidate["span_text"]
        if "subject to annual review" in location_block["text"].lower():
            key = "annual_review_clause"
            label = "Annual Review Clause"
            instruction = "Toggle whether the subject to annual review wording stays in the clause."
            clause_text = "subject to annual review"
        else:
            key = f"{_clean_slug(group_label, 'optional')}_optional_clause"
            label = f"{group_label} Optional Clause"
            instruction = "Toggle whether the governed optional clause should be included."
        if key in existing or label.lower() in existing_labels:
            continue
        existing.add(key)
        existing_labels.add(label.lower())
        fields.append(
            {
                **_field_defaults(),
                "key": key,
                "label": label,
                "description": instruction,
                "group_id": group_id,
                "order": len([field for field in fields if field.get("group_id") == group_id]) + 1,
                "required": False,
                "input_mode": "toggle",
                "kind": "boolean",
                "render_target": "toggle_clause",
                "instruction_text": clause_text,
                "source_candidate_ids": [candidate["candidate_id"]],
                "source_locations": [candidate["location"]],
                "review_required": True,
                "detection_confidence": 60 if candidate["highlighted"] else 48,
                "value_payload": {"enabled": False},
            }
        )
        if not any(group["id"] == group_id for group in groups):
            groups.append(
                {
                    "id": group_id,
                    "label": group_label,
                    "kind": "clause",
                    "description": f"{group_label} drafting controls",
                    "parent_group_id": "group_root",
                    "order": len(groups) + 1,
                    "field_keys": [key],
                    "child_group_ids": [],
                    "source_candidate_ids": [candidate["candidate_id"]],
                    "source_locations": [candidate["location"]],
                    "clause_preview": location_block["text"],
                }
            )
        else:
            for group in groups:
                if group["id"] == group_id and key not in group["field_keys"]:
                    group["field_keys"].append(key)
    return groups, fields


def _convert_placeholder_to_field(placeholder: dict, inspection: dict, order: int) -> dict:
    group_label = _find_group_label_for_placeholder(placeholder, inspection)
    group_id = f"group_{_clean_slug(group_label, 'clause')}"
    key = placeholder["key"]
    field = {
        **_field_defaults(),
        "key": key,
        "label": placeholder["label"],
        "description": placeholder.get("description", ""),
        "group_id": group_id,
        "order": order,
        "required": bool(placeholder.get("required", True)),
        "input_mode": placeholder.get("input_mode", "fill"),
        "kind": placeholder.get("kind", "text"),
        "options": list(placeholder.get("options", [])),
        "fill_label": placeholder.get("fill_label", ""),
        "default_rule": placeholder.get("default_rule", ""),
        "render_target": placeholder.get("render_target", "replace_span"),
        "source_candidate_ids": [placeholder["source_candidate_id"]] if placeholder.get("source_candidate_id") else [],
        "source_locations": [placeholder["source_location"]] if placeholder.get("source_location") else [],
        "review_required": bool(placeholder.get("review_required", False)),
        "detection_confidence": int(placeholder.get("detection_confidence", 0) or 0),
        "instruction_text": placeholder.get("token_text", ""),
        "value": placeholder.get("value", ""),
        "found": bool(placeholder.get("found", False)),
        "confidence": int(placeholder.get("confidence", 0) or 0),
    }
    if field["input_mode"] == "toggle":
        field["kind"] = "boolean"
        field["value_payload"] = {"enabled": False}
    elif field["input_mode"] == "party_list":
        field["kind"] = "party"
        field["value_payload"] = {"parties": []}
    elif field["input_mode"] == "choose_fill":
        field["value_payload"] = {"option": "", "fill": ""}
    else:
        field["value_payload"] = {}
    return field


def _build_groups_and_fields(placeholders: list[dict], inspection: dict) -> tuple[list[dict], list[dict]]:
    fields = [_convert_placeholder_to_field(placeholder, inspection, index + 1) for index, placeholder in enumerate(placeholders)]
    grouped: dict[str, list[dict]] = {}
    for field in fields:
        grouped.setdefault(field["group_id"], []).append(field)

    groups = [
        {
            "id": "group_root",
            "label": "Template Root",
            "kind": "section",
            "description": "Root layout group.",
            "parent_group_id": None,
            "order": 0,
            "field_keys": [],
            "child_group_ids": list(grouped.keys()),
            "source_candidate_ids": [],
            "source_locations": [],
            "clause_preview": "",
        }
    ]
    ordered_group_ids: list[str] = []
    for group_id, group_fields in grouped.items():
        label = next((field["label"] for field in group_fields if field["label"]), "Clause")
        group_label = _find_group_label_for_placeholder(
            {
                "label": label,
                "source_candidate_id": next(
                    (candidate_id for field in group_fields for candidate_id in field.get("source_candidate_ids", []) if candidate_id),
                    "",
                ),
            },
            inspection,
        )
        groups.append(_build_group_entry(group_id, group_label, group_fields, inspection))
        ordered_group_ids.append(group_id)

    groups[0]["child_group_ids"] = ordered_group_ids
    groups, fields = _maybe_build_borrower_companion_fields(groups, fields, inspection)
    groups, fields = _maybe_build_security_credit_support_group(groups, fields, inspection)
    groups, fields = _maybe_build_optional_clause_toggles(groups, fields, inspection)

    root = next(group for group in groups if group["id"] == "group_root")
    child_ids = [group["id"] for group in groups if group["id"] != "group_root"]
    root["child_group_ids"] = list(dict.fromkeys(child_ids))
    for index, group in enumerate(groups):
        if group["id"] == "group_root":
            continue
        group["order"] = index
    return groups, fields


def _field_to_placeholder(field: dict) -> dict:
    options = []
    for option in field.get("options", []):
        text = str(option).strip()
        if text or option == "":
            options.append(text)
    return {
        "key": field["key"],
        "label": field["label"],
        "description": field.get("description", ""),
        "input_mode": field.get("input_mode", "fill"),
        "kind": field.get("kind", "text"),
        "options": options if field.get("input_mode") in {"choose", "choose_fill"} else [],
        "fill_label": field.get("fill_label", "") if field.get("input_mode") == "choose_fill" else "",
        "required": bool(field.get("required", True)),
        "format_rule": field.get("format_rule", ""),
        "extraction_hint": field.get("extraction_hint", ""),
        "token_text": field.get("token_text", field.get("instruction_text", "")),
        "render_target": field.get("render_target", "replace_span"),
        "depends_on": field.get("depends_on", []),
        "exclusive_with": field.get("exclusive_with", []),
        "default_rule": field.get("default_rule", ""),
        "source_candidate_ids": field.get("source_candidate_ids", []),
        "source_locations": field.get("source_locations", []),
        "review_required": bool(field.get("review_required", False)),
        "detection_confidence": int(field.get("detection_confidence", 0) or 0),
        "instruction_text": field.get("instruction_text", ""),
        "value": field.get("value", ""),
        "value_payload": field.get("value_payload", {}),
        "found": bool(field.get("found", False)),
        "confidence": int(field.get("confidence", 0) or 0),
    }


def _build_schema_v2(
    *,
    docx_path: Path,
    placeholders: list[dict],
    inspection: dict,
    metadata_source: str,
    review_status: str,
) -> dict:
    groups, fields = _build_groups_and_fields(placeholders, inspection)
    return {
        "schema_version": SCHEMA_VERSION,
        "review_status": review_status,
        "template_id": stable_template_id(docx_path),
        "template_name": docx_path.stem.replace("_", " ").strip() or docx_path.stem,
        "version": "layout",
        "source_docx": docx_path.name,
        "source_json": schema_path_for(docx_path).name,
        "generated_at": utcnow(),
        "updated_at": utcnow(),
        "metadata_source": metadata_source,
        "token_texts": [placeholder["token_text"] for placeholder in placeholders],
        "groups": groups,
        "fields": fields,
        "placeholders": [_field_to_placeholder(field) for field in fields],
        "detection_candidates": inspection["candidates"],
    }


def _normalize_group(group: dict, index: int) -> dict:
    return {
        "id": str(group.get("id") or f"group_{index}"),
        "label": str(group.get("label") or f"Group {index}").strip(),
        "kind": str(group.get("kind") or "clause") if str(group.get("kind") or "clause") in GROUP_KINDS else "clause",
        "description": str(group.get("description") or "").strip(),
        "parent_group_id": group.get("parent_group_id"),
        "order": int(group.get("order", index) or index),
        "field_keys": [str(item).strip() for item in group.get("field_keys", []) if str(item).strip()],
        "child_group_ids": [str(item).strip() for item in group.get("child_group_ids", []) if str(item).strip()],
        "source_candidate_ids": [str(item).strip() for item in group.get("source_candidate_ids", []) if str(item).strip()],
        "source_locations": [str(item).strip() for item in group.get("source_locations", []) if str(item).strip()],
        "clause_preview": str(group.get("clause_preview") or "").strip(),
    }


def _normalize_dependency_list(value: Any) -> list[dict]:
    result: list[dict] = []
    for item in value or []:
        if isinstance(item, dict):
            field_key = str(item.get("field") or "").strip()
            if field_key:
                result.append({"field": field_key, "equals": item.get("equals", True)})
        elif item:
            result.append({"field": str(item).strip(), "equals": True})
    return result


def _normalize_field(field: dict, index: int) -> dict:
    merged = {**_field_defaults(), **field}
    input_mode = str(merged.get("input_mode") or "fill")
    if input_mode not in FIELD_INPUT_MODES:
        input_mode = "fill"
    kind = str(merged.get("kind") or "text")
    if kind not in FIELD_KINDS:
        kind = "text"
    options = []
    for item in merged.get("options", []):
        text = str(item).strip()
        if text or item == "":
            options.append(text)
    fill_label = str(merged.get("fill_label") or "").strip()
    if input_mode == "toggle":
        kind = "boolean"
        value_payload = merged.get("value_payload") or {"enabled": False}
    elif input_mode == "party_list":
        kind = "party"
        value_payload = merged.get("value_payload") or {"parties": []}
    elif input_mode == "choose_fill":
        value_payload = merged.get("value_payload") or {"option": "", "fill": ""}
    else:
        value_payload = merged.get("value_payload") or {}
    return {
        **_field_defaults(),
        **merged,
        "key": str(merged.get("key") or f"field_{index}").strip(),
        "label": str(merged.get("label") or f"Field {index}").strip(),
        "description": str(merged.get("description") or "").strip(),
        "group_id": str(merged.get("group_id") or "group_root").strip(),
        "order": int(merged.get("order", index) or index),
        "required": bool(merged.get("required", True)),
        "input_mode": input_mode,
        "kind": kind,
        "options": options if input_mode in {"choose", "choose_fill"} else [],
        "fill_label": fill_label if input_mode == "choose_fill" else "",
        "depends_on": _normalize_dependency_list(merged.get("depends_on")),
        "exclusive_with": [str(item).strip() for item in merged.get("exclusive_with", []) if str(item).strip()],
        "default_rule": str(merged.get("default_rule") or "").strip(),
        "render_target": str(merged.get("render_target") or "replace_span").strip(),
        "source_candidate_ids": [str(item).strip() for item in merged.get("source_candidate_ids", []) if str(item).strip()],
        "source_locations": [str(item).strip() for item in merged.get("source_locations", []) if str(item).strip()],
        "review_required": bool(merged.get("review_required", False)),
        "detection_confidence": int(merged.get("detection_confidence", 0) or 0),
        "instruction_text": str(merged.get("instruction_text") or "").strip(),
        "value": str(merged.get("value") or ""),
        "value_payload": value_payload,
        "found": bool(merged.get("found", False)),
        "confidence": int(merged.get("confidence", 0) or 0),
    }


def validate_schema_payload(payload: dict) -> dict:
    schema_version = int(payload.get("schema_version", SCHEMA_VERSION) or SCHEMA_VERSION)
    review_status = str(payload.get("review_status") or "draft_detected")
    groups = [_normalize_group(group, index + 1) for index, group in enumerate(payload.get("groups", []))]
    fields = [_normalize_field(field, index + 1) for index, field in enumerate(payload.get("fields", []))]

    if not any(group["id"] == "group_root" for group in groups):
        groups.insert(
            0,
            {
                "id": "group_root",
                "label": "Template Root",
                "kind": "section",
                "description": "Root layout group.",
                "parent_group_id": None,
                "order": 0,
                "field_keys": [],
                "child_group_ids": [group["id"] for group in groups],
                "source_candidate_ids": [],
                "source_locations": [],
                "clause_preview": "",
            },
        )

    group_ids = [group["id"] for group in groups]
    if len(group_ids) != len(set(group_ids)):
        raise ValueError("Schema validation failed: duplicate group ids are not allowed.")
    field_keys = [field["key"] for field in fields]
    if len(field_keys) != len(set(field_keys)):
        raise ValueError("Schema validation failed: duplicate field keys are not allowed.")

    group_map = {group["id"]: group for group in groups}
    field_map = {field["key"]: field for field in fields}
    for field in fields:
        if field["group_id"] not in group_map:
            raise ValueError(f"Schema validation failed: unknown group_id {field['group_id']} for field {field['key']}.")
        if field["input_mode"] == "choose_fill" and (not field["options"] or not field["fill_label"]):
            raise ValueError(f"Schema validation failed: choose_fill field {field['key']} needs options and fill_label.")
        if field["input_mode"] == "choose" and len(field["options"]) < 2:
            raise ValueError(f"Schema validation failed: choose field {field['key']} needs at least two options.")
        for dependency in field["depends_on"]:
            if dependency["field"] not in field_map and dependency["field"] != field["key"]:
                raise ValueError(
                    f"Schema validation failed: field {field['key']} depends on unknown field {dependency['field']}."
                )
        for key in field["exclusive_with"]:
            if key not in field_map:
                raise ValueError(
                    f"Schema validation failed: field {field['key']} excludes unknown field {key}."
                )

    dependency_graph = {field["key"]: [dependency["field"] for dependency in field["depends_on"]] for field in fields}
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(node: str) -> None:
        if node in visited:
            return
        if node in visiting:
            raise ValueError("Schema validation failed: cyclic activation rules are not allowed.")
        visiting.add(node)
        for child in dependency_graph.get(node, []):
            if child == node:
                raise ValueError("Schema validation failed: a field cannot depend on itself.")
            visit(child)
        visiting.remove(node)
        visited.add(node)

    for key in dependency_graph:
        visit(key)

    for group in groups:
        if group["id"] == "group_root":
            continue
        if group["parent_group_id"] and group["parent_group_id"] not in group_map:
            raise ValueError(f"Schema validation failed: unknown parent group {group['parent_group_id']}.")
        if not group["field_keys"]:
            group["field_keys"] = [field["key"] for field in fields if field["group_id"] == group["id"]]

    normalized = {
        **payload,
        "schema_version": schema_version,
        "review_status": review_status,
        "groups": sorted(groups, key=lambda item: (item["order"], item["label"])),
        "fields": sorted(fields, key=lambda item: (item["group_id"], item["order"], item["label"])),
    }
    normalized["placeholders"] = [_field_to_placeholder(field) for field in normalized["fields"]]
    normalized["token_texts"] = payload.get(
        "token_texts",
        [field.get("instruction_text", "") for field in normalized["fields"] if field.get("instruction_text")],
    )
    return normalized


def _load_schema(json_path: Path) -> dict:
    payload = json.loads(json_path.read_text(encoding="utf-8"))
    if "schema_version" not in payload:
        placeholders = []
        for placeholder in payload.get("placeholders", []):
            base = _infer_placeholder(placeholder["token_text"])
            merged = {**base, **placeholder}
            merged["value"] = merged.get("value", "")
            merged["found"] = bool(merged.get("found", False))
            merged["confidence"] = int(merged.get("confidence", 0) or 0)
            placeholders.append(merged)
        groups, fields = _build_groups_and_fields(placeholders, {"blocks": [], "candidates": []})
        normalized = {
            "schema_version": SCHEMA_VERSION,
            "review_status": "approved_legacy",
            "template_id": payload.get("template_id") or stable_template_id(json_path.with_suffix(".docx")),
            "template_name": payload.get("template_name") or json_path.stem.replace("_", " "),
            "version": payload.get("version", "layout"),
            "metadata_source": payload.get("metadata_source", "heuristic_fallback"),
            "token_texts": payload.get("token_texts", [item["token_text"] for item in placeholders]),
            "groups": groups,
            "fields": fields,
            "placeholders": [_field_to_placeholder(field) for field in fields],
            "detection_candidates": payload.get("detection_candidates", []),
            "source_docx": payload.get("source_docx", json_path.with_suffix(".docx").name),
            "source_json": payload.get("source_json", json_path.name),
            "generated_at": payload.get("generated_at", utcnow()),
            "updated_at": payload.get("updated_at", utcnow()),
        }
        return validate_schema_payload(normalized)

    normalized = validate_schema_payload(payload)
    normalized.setdefault("template_id", stable_template_id(json_path.with_suffix(".docx")))
    normalized.setdefault("template_name", json_path.stem.replace("_", " "))
    normalized.setdefault("version", "layout")
    normalized.setdefault("metadata_source", "heuristic_fallback")
    normalized.setdefault("detection_candidates", [])
    normalized.setdefault("source_docx", json_path.with_suffix(".docx").name)
    normalized.setdefault("source_json", json_path.name)
    normalized.setdefault("generated_at", utcnow())
    normalized.setdefault("updated_at", utcnow())
    return normalized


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
        "fields": [],
        "groups": [],
        "schema_version": None,
        "review_status": "missing_json",
        "detection_candidates": [],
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
            "fields": schema["fields"],
            "groups": schema["groups"],
            "schema_version": schema["schema_version"],
            "review_status": schema["review_status"],
            "detection_candidates": schema.get("detection_candidates", []),
            "schema_status": "ready" if schema["review_status"] in READY_REVIEW_STATUSES else "review_required",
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
        if template["schema_status"] == "ready" and template.get("review_status") in READY_REVIEW_STATUSES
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
    if not template or template["schema_status"] != "ready" or template.get("review_status") not in READY_REVIEW_STATUSES:
        return None
    return template


def save_layout_template_schema(template_id: str, schema_patch: dict) -> dict:
    summary = get_layout_template_summary(template_id)
    if not summary:
        raise ValueError("Template not found.")
    json_path = Path(summary["json_path"])
    existing = _load_schema(json_path)
    merged = {
        **existing,
        **schema_patch,
        "template_id": existing["template_id"],
        "template_name": schema_patch.get("template_name", existing["template_name"]),
        "source_docx": existing.get("source_docx", json_path.with_suffix(".docx").name),
        "source_json": existing.get("source_json", json_path.name),
        "updated_at": utcnow(),
    }
    validated = validate_schema_payload(merged)
    json_path.write_text(json.dumps(validated, indent=2, ensure_ascii=True), encoding="utf-8")
    refreshed = get_layout_template_summary(template_id)
    if not refreshed:
        raise ValueError("Template not found after schema save.")
    return refreshed


def approve_layout_template(template_id: str) -> dict:
    summary = get_layout_template_summary(template_id)
    if not summary:
        raise ValueError("Template not found.")
    if summary["schema_status"] == "invalid_json":
        raise ValueError("Invalid template JSON cannot be approved.")
    return save_layout_template_schema(template_id, {"review_status": "approved"})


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
