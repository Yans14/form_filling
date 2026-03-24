from __future__ import annotations

import json
import re
from datetime import datetime

from .llm import configured_model_name, request_structured_json


FIELD_STATUSES = {"filled", "ambiguous", "missing", "confirmed", "manual_override"}


def _clamp_confidence(value: int | float) -> int:
    return max(0, min(100, int(round(value))))


def collapse_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def title_case(value: str) -> str:
    return " ".join(
        word if word.isupper() else f"{word[:1].upper()}{word[1:]}"
        for word in collapse_whitespace(value).split(" ")
        if word
    )


def normalize_field_value(placeholder: dict, value: str) -> str:
    if not value:
        return ""
    value = collapse_whitespace(value)
    kind = placeholder.get("kind")
    if kind == "date":
        for parser in ("%Y-%m-%d", "%B %d, %Y", "%b %d, %Y", "%d/%m/%Y", "%m/%d/%Y"):
            try:
                parsed = datetime.strptime(value, parser)
                if placeholder.get("format_rule") == "iso":
                    return parsed.strftime("%Y-%m-%d")
                return parsed.strftime("%d %B %Y")
            except ValueError:
                continue
        return value
    if kind == "currency":
        match = re.search(r"(USD|EUR|GBP|\$|€|£)\s?([\d,]+(?:\.\d+)?(?:\s?(?:million|billion|m))?)", value, re.I)
        if match:
            return f"{match.group(1).upper()} {match.group(2)}".strip()
        return value
    if kind == "party":
        return title_case(value)
    if kind == "enum":
        for option in placeholder.get("options", []):
            if option.lower() == value.lower():
                return option
        return value
    return value


def _heuristic_extract(email_text: str, placeholder: dict) -> dict:
    lower_email = email_text.lower()
    label = placeholder["label"].lower()
    key = placeholder["key"].lower()
    descriptor = f"{label} {key}"

    if placeholder.get("kind") == "enum":
        matches = [option for option in placeholder.get("options", []) if option.lower() in lower_email]
        if len(matches) == 1:
            return {
                "value": matches[0],
                "found": True,
                "status": "filled",
                "confidence": 72,
                "evidence_quote": matches[0],
                "notes": "Matched a configured enum option directly in the email.",
            }
        if len(matches) > 1:
            return {
                "value": "",
                "found": False,
                "status": "ambiguous",
                "confidence": 33,
                "evidence_quote": ", ".join(matches),
                "notes": "Multiple configured options appeared in the email.",
            }
        return {
            "value": "",
            "found": False,
            "status": "missing",
            "confidence": 5,
            "evidence_quote": "",
            "notes": "No configured option appeared in the email.",
        }

    label_words = list({word for word in re.split(r"[^a-z0-9]+", label) if len(word) > 2})
    key_words = list({word for word in re.split(r"[^a-z0-9]+", key) if len(word) > 2})
    anchor = next(iter(label_words + key_words), "")
    patterns = []
    if anchor:
        patterns.extend(
            [
                re.compile(rf"{anchor}[\s\w-]*[:\-]\s*([^\n.;]+)", re.I),
                re.compile(rf"{anchor}[\s\w-]*is\s+([^\n.;]+)", re.I),
            ]
        )

    if placeholder.get("kind") == "date":
        patterns.extend(
            [
                re.compile(r"(?:signing|closing|effective|date)[:\s-]+([A-Z][a-z]+ \d{{1,2}}, \d{{4}})", re.I),
                re.compile(r"(?:signing|closing|effective|date)[:\s-]+(\d{4}-\d{2}-\d{2})", re.I),
                re.compile(r"(?:signing|closing|effective|date)[:\s-]+(\d{1,2}/\d{1,2}/\d{4})", re.I),
            ]
        )
    elif placeholder.get("kind") == "currency":
        patterns.extend(
            [
                re.compile(r"(?:purchase price|consideration|amount|fee)[:\s-]+((?:USD|EUR|GBP|\$|€|£)\s?[\d,]+(?:\.\d+)?(?:\s?(?:million|billion|m))?)", re.I),
                re.compile(r"((?:USD|EUR|GBP|\$|€|£)\s?[\d,]+(?:\.\d+)?(?:\s?(?:million|billion|m))?)", re.I),
            ]
        )
    elif placeholder.get("kind") == "party":
        if re.search(r"(seller|vendor|target)", descriptor):
            patterns.extend(
                [
                    re.compile(r"(?:seller|vendor|target)[:\s-]+([^,\n.;]+)", re.I),
                    re.compile(r"between\s+([^,\n.;]+)\s+and\s+([^,\n.;]+)", re.I),
                ]
            )
        elif re.search(r"(buyer|purchaser|acquirer)", descriptor):
            patterns.extend(
                [
                    re.compile(r"(?:buyer|purchaser|acquirer)[:\s-]+([^,\n.;]+)", re.I),
                    re.compile(r"between\s+([^,\n.;]+)\s+and\s+([^,\n.;]+)", re.I),
                ]
            )
        else:
            patterns.extend(
                [
                    re.compile(r"(?:buyer|purchaser|acquirer)[:\s-]+([^,\n.;]+)", re.I),
                    re.compile(r"(?:seller|vendor|target)[:\s-]+([^,\n.;]+)", re.I),
                    re.compile(r"between\s+([^,\n.;]+)\s+and\s+([^,\n.;]+)", re.I),
                ]
            )

    match = None
    for pattern in patterns:
        match = pattern.search(email_text)
        if match:
            break

    if not match:
        return {
            "value": "",
            "found": False,
            "status": "missing",
            "confidence": 12,
            "evidence_quote": "",
            "notes": "No reliable extraction heuristic matched this field.",
        }

    raw_value = match.group(1)
    if match.lastindex and match.lastindex >= 2 and re.search(r"(seller|vendor|target)", descriptor):
        raw_value = match.group(2)

    value = normalize_field_value(placeholder, raw_value)
    return {
        "value": value,
        "found": bool(value),
        "status": "filled" if value else "missing",
        "confidence": 61 if value else 12,
        "evidence_quote": collapse_whitespace(match.group(0))[:180],
        "notes": "Filled by deterministic email heuristics.",
    }


def _build_schema() -> dict:
    return {
        "name": "template_extraction",
        "strict": True,
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "fields": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {
                            "key": {"type": "string"},
                            "value": {"type": "string"},
                            "found": {"type": "boolean"},
                            "status": {"type": "string", "enum": sorted(FIELD_STATUSES)},
                            "confidence": {"type": "integer", "minimum": 0, "maximum": 100},
                            "evidence_quote": {"type": "string"},
                            "notes": {"type": "string"},
                        },
                        "required": [
                            "key",
                            "value",
                            "found",
                            "status",
                            "confidence",
                            "evidence_quote",
                            "notes",
                        ],
                    },
                }
            },
            "required": ["fields"],
        },
    }


def _run_openai_extraction(email_text: str, placeholders: list[dict]) -> list[dict] | None:
    content = request_structured_json(
        messages=[
            {
                "role": "system",
                "content": (
                    "You extract structured template fields from inbound M&A legal emails. "
                    "Fill only when the email explicitly supports the value. "
                    "Do not infer negotiation positions or legal conclusions."
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "email": email_text,
                        "placeholders": [
                            {
                                "key": placeholder["key"],
                                "label": placeholder["label"],
                                "kind": placeholder["kind"],
                                "required": placeholder.get("required", True),
                                "options": placeholder.get("options", []),
                                "extraction_hint": placeholder.get("extraction_hint", ""),
                                "format_rule": placeholder.get("format_rule", ""),
                            }
                            for placeholder in placeholders
                        ],
                    },
                    indent=2,
                ),
            },
        ],
        schema=_build_schema(),
        timeout=30.0,
    )

    try:
        if not content:
            return None
        return json.loads(content)["fields"]
    except Exception:
        return None


def merge_field_results(placeholders: list[dict], existing_fields: list[dict], extracted_fields: list[dict]) -> list[dict]:
    existing_map = {field["key"]: field for field in existing_fields}
    extracted_map = {field["key"]: field for field in extracted_fields}
    merged = []
    for placeholder in placeholders:
        existing = existing_map.get(placeholder["key"])
        extracted = extracted_map.get(
            placeholder["key"],
            {
                "key": placeholder["key"],
                "value": "",
                "found": False,
                "status": "missing",
                "confidence": 0,
                "evidence_quote": "",
                "notes": "No extraction result was returned.",
            },
        )
        if existing and existing.get("status") in {"confirmed", "manual_override"}:
            merged.append(
                {
                    **existing,
                    "value": normalize_field_value(placeholder, existing.get("value", "")),
                    "found": bool(str(existing.get("value", "")).strip()),
                    "confidence": _clamp_confidence(existing.get("confidence", 100 if existing.get("value") else 0)),
                }
            )
            continue
        merged.append(
            {
                **extracted,
                "key": placeholder["key"],
                "value": normalize_field_value(placeholder, extracted.get("value", "")),
                "found": bool(str(extracted.get("value", "")).strip()) and extracted.get("status") != "ambiguous",
                "confidence": _clamp_confidence(extracted.get("confidence", 0)),
            }
        )
    return merged


def extract_fields_from_email(*, email_text: str, placeholders: list[dict], existing_fields: list[dict] | None = None) -> dict:
    remote_fields = _run_openai_extraction(email_text, placeholders)
    extracted_fields = (
        [
            {
                **field,
                "value": normalize_field_value(
                    next(item for item in placeholders if item["key"] == field["key"]),
                    field.get("value", ""),
                ),
            }
            for field in remote_fields
        ]
        if remote_fields
        else [
            {"key": placeholder["key"], **_heuristic_extract(email_text, placeholder)}
            for placeholder in placeholders
        ]
    )
    merged = merge_field_results(placeholders, existing_fields or [], extracted_fields)
    unresolved_keys = [
        field["key"]
        for field in merged
        if field.get("status") in {"missing", "ambiguous"} or not field.get("found")
    ]
    return {
        "model_name": configured_model_name() if remote_fields else "deterministic-fallback",
        "fields": merged,
        "unresolved_keys": unresolved_keys,
    }


def build_follow_up_email(*, matter_name: str, template_name: str, placeholders: list[dict], fields: list[dict]) -> str:
    field_map = {field["key"]: field for field in fields}
    unresolved = [
        placeholder
        for placeholder in placeholders
        if placeholder.get("required", True)
        and (
            not str(field_map.get(placeholder["key"], {}).get("value", "")).strip()
            or field_map.get(placeholder["key"], {}).get("status") in {"missing", "ambiguous"}
        )
    ]
    if not unresolved:
        return (
            f"Subject: {matter_name} | No follow-up needed\n\n"
            f"All required inputs for {template_name} are already populated and confirmed."
        )
    items = "\n".join(f"- {placeholder['label']}" for placeholder in unresolved)
    return (
        f"Subject: {matter_name} | Missing inputs for {template_name}\n\n"
        "Team,\n\n"
        "I have a first-pass draft in progress, but the following items are still missing or unclear:\n"
        f"{items}\n\n"
        "Please reply with the missing details so the document can be finalized.\n\n"
        "Thanks,"
    )


def assert_finalizable(placeholders: list[dict], fields: list[dict]) -> None:
    field_map = {field["key"]: field for field in fields}
    unresolved = [
        placeholder["label"]
        for placeholder in placeholders
        if placeholder.get("required", True)
        and not str(field_map.get(placeholder["key"], {}).get("value", "")).strip()
    ]
    if unresolved:
        raise ValueError(
            "Final export is blocked until required fields are resolved: " + ", ".join(unresolved)
        )
