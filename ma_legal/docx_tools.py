from __future__ import annotations

import html
import io
import re
import zipfile


WORD_PART_PATTERN = re.compile(r"^word/(document|header\d+|footer\d+)\.xml$")
VALID_TOKEN_PATTERN = re.compile(r"\[[^[\]\r\n]+\]")
TEXT_NODE_PATTERN = re.compile(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", re.DOTALL)


def _collect_text_nodes(xml: str) -> tuple[list[dict], str]:
    nodes = []
    cursor = 0
    for index, match in enumerate(TEXT_NODE_PATTERN.finditer(xml)):
        raw = match.group(1)
        text = html.unescape(raw)
        nodes.append(
            {
                "index": index,
                "match_start": match.start(),
                "match_end": match.end(),
                "raw": raw,
                "text": text,
                "concat_start": cursor,
                "concat_end": cursor + len(text),
            }
        )
        cursor += len(text)
    return nodes, "".join(node["text"] for node in nodes)


def _classify_token(token_text: str) -> dict:
    inner = token_text[1:-1].strip()
    lower = inner.lower()
    if "/" in inner:
        kind = "enum"
        options = [item.strip() for item in inner.split("/") if item.strip()]
    elif any(word in lower for word in ("date", "deadline", "closing", "signing")):
        kind = "date"
        options = []
    elif any(word in lower for word in ("amount", "price", "purchase", "consideration", "fee")):
        kind = "currency"
        options = []
    elif any(word in lower for word in ("buyer", "seller", "company", "target", "counterparty")):
        kind = "party"
        options = []
    elif any(word in lower for word in ("consent", "approval", "yes", "no")):
        kind = "boolean"
        options = []
    else:
        kind = "text"
        options = []

    key = re.sub(r"[^a-z0-9]+", "_", inner.lower()).strip("_")
    return {
        "token_text": token_text,
        "label": inner,
        "kind": kind,
        "options": options,
        "required": True,
        "extraction_hint": "",
        "format_rule": "",
        "key": key,
        "mapped": False,
    }


def _validate_text(text: str) -> list[str]:
    stripped = VALID_TOKEN_PATTERN.sub("", text)
    if "[" in stripped or "]" in stripped:
        raise ValueError(
            "Unsupported or malformed bracket content detected. Use simple [Field Name] or [Option A/Option B] tokens."
        )

    tokens = []
    for match in VALID_TOKEN_PATTERN.finditer(text):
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


def inspect_template_docx(buffer: bytes) -> dict:
    token_map: dict[str, dict] = {}
    with zipfile.ZipFile(io.BytesIO(buffer), "r") as archive:
        for name in archive.namelist():
            if not WORD_PART_PATTERN.match(name):
                continue
            xml = archive.read(name).decode("utf-8")
            _, text = _collect_text_nodes(xml)
            for token in _validate_text(text):
                token_map.setdefault(token, _classify_token(token))
    return {"token_texts": list(token_map.keys()), "placeholders": list(token_map.values())}


def _refresh_positions(nodes: list[dict]) -> None:
    cursor = 0
    for node in nodes:
        node["concat_start"] = cursor
        node["concat_end"] = cursor + len(node["text"])
        cursor = node["concat_end"]


def _replace_across_nodes(nodes: list[dict], replacement: str, start: int, end: int) -> None:
    inserted = False
    for node in nodes:
        if node["concat_end"] <= start or node["concat_start"] >= end:
            continue
        local_start = max(0, start - node["concat_start"])
        local_end = min(len(node["text"]), end - node["concat_start"])
        prefix = node["text"][:local_start]
        suffix = node["text"][local_end:]
        if not inserted:
            node["text"] = f"{prefix}{replacement}{suffix if node['concat_end'] >= end else ''}"
            inserted = True
        else:
            node["text"] = suffix if node["concat_end"] >= end else ""


def _render_xml_part(xml: str, replacements: dict[str, str]) -> str:
    nodes, text = _collect_text_nodes(xml)
    matches = []
    for token_text, replacement in replacements.items():
        cursor = 0
        while True:
            index = text.find(token_text, cursor)
            if index == -1:
                break
            matches.append((index, index + len(token_text), replacement))
            cursor = index + len(token_text)

    for start, end, replacement in sorted(matches, reverse=True):
        _refresh_positions(nodes)
        _replace_across_nodes(nodes, replacement, start, end)

    rendered = xml
    for node in reversed(nodes):
        replacement = html.escape(node["text"], quote=True)
        rendered = (
            rendered[: node["match_start"]]
            + rendered[node["match_start"] : node["match_end"]].replace(node["raw"], replacement, 1)
            + rendered[node["match_end"] :]
        )
    return rendered


def render_template_docx(buffer: bytes, placeholder_definitions: list[dict], field_results: list[dict], unresolved_marker: str = "[UNRESOLVED]") -> bytes:
    field_map = {field["key"]: field for field in field_results}
    replacements = {}
    for placeholder in placeholder_definitions:
        field = field_map.get(placeholder["key"], {})
        value = str(field.get("value", "") or "").strip()
        replacement = value if value else f"{unresolved_marker}:{placeholder['label']}"
        replacements[placeholder["token_text"]] = replacement

    source = io.BytesIO(buffer)
    target = io.BytesIO()
    with zipfile.ZipFile(source, "r") as archive, zipfile.ZipFile(target, "w") as out:
        for item in archive.infolist():
            payload = archive.read(item.filename)
            if WORD_PART_PATTERN.match(item.filename):
                xml = payload.decode("utf-8")
                payload = _render_xml_part(xml, replacements).encode("utf-8")
            out.writestr(item, payload)
    return target.getvalue()
