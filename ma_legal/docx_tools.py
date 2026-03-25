from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import html
import io
import re
import zipfile
import xml.etree.ElementTree as ET


WORD_PART_PATTERN = re.compile(r"^word/(document|header\d+|footer\d+)\.xml$")
VALID_TOKEN_PATTERN = re.compile(r"\[[^[\]\r\n]+\]")
TEXT_NODE_PATTERN = re.compile(r"<w:t(?:\s[^>]*)?>(.*?)</w:t>", re.DOTALL)

WORD_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
PACKAGE_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
XML_NS = "http://www.w3.org/XML/1998/namespace"
SETTINGS_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/settings"
SETTINGS_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.settings+xml"

W = f"{{{WORD_NS}}}"
REL = f"{{{PACKAGE_REL_NS}}}"
CT = f"{{{CONTENT_TYPES_NS}}}"

ET.register_namespace("w", WORD_NS)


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
    parts = [item.strip() for item in inner.split("/") if item.strip()] if "/" in inner else []
    fill_like_parts = [
        part
        for part in parts
        if re.fullmatch(r"[x?]+", part.lower()) or any(keyword in part.lower() for keyword in ("insert", "date", "name", "amount", "check"))
    ]
    choose_like_parts = [part for part in parts if part not in fill_like_parts]
    if choose_like_parts and fill_like_parts:
        kind = "currency" if any(part.upper() in {"USD", "EUR", "GBP", "SGD"} for part in choose_like_parts) else "text"
        options = choose_like_parts
        input_mode = "choose_fill"
        fill_label = "Amount" if kind == "currency" else "Value"
    elif "/" in inner:
        kind = "enum"
        options = parts
        input_mode = "choose"
        fill_label = ""
    elif any(word in lower for word in ("date", "deadline", "closing", "signing")):
        kind = "date"
        options = []
        input_mode = "fill"
        fill_label = ""
    elif any(word in lower for word in ("amount", "price", "purchase", "consideration", "fee")):
        kind = "currency"
        options = []
        input_mode = "fill"
        fill_label = ""
    elif any(word in lower for word in ("buyer", "seller", "company", "target", "counterparty")):
        kind = "party"
        options = []
        input_mode = "fill"
        fill_label = ""
    elif any(word in lower for word in ("consent", "approval", "yes", "no")):
        kind = "boolean"
        options = []
        input_mode = "fill"
        fill_label = ""
    else:
        kind = "text"
        options = []
        input_mode = "fill"
        fill_label = ""

    key = re.sub(r"[^a-z0-9]+", "_", inner.lower()).strip("_")
    return {
        "token_text": token_text,
        "label": inner,
        "input_mode": input_mode,
        "kind": kind,
        "options": options,
        "fill_label": fill_label,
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
        if re.search(r"[{}=]", inner):
            raise ValueError(
                "Unsupported bracket syntax detected. Curly braces and assignment markers are not allowed."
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


def _needs_preserved_space(text: str) -> bool:
    return bool(text) and (text[0].isspace() or text[-1].isspace())


def _append_text_node(parent: ET.Element, tag: str, text: str) -> None:
    node = ET.SubElement(parent, tag)
    if _needs_preserved_space(text):
        node.set(f"{{{XML_NS}}}space", "preserve")
    node.text = text


def _run_visible_text(run: ET.Element) -> str:
    return "".join(node.text or "" for node in run.findall(f".//{W}t"))


def _clone_run_with_text(source_run: ET.Element, text: str) -> ET.Element:
    cloned = ET.Element(f"{W}r")
    properties = source_run.find(f"{W}rPr")
    if properties is not None:
        cloned.append(deepcopy(properties))
    _append_text_node(cloned, f"{W}t", text)
    return cloned


def _build_revision(tag: str, source_run: ET.Element, text: str, author: str, revision_date: str, revision_id: int) -> ET.Element:
    revision = ET.Element(
        f"{W}{tag}",
        {
            f"{W}id": str(revision_id),
            f"{W}author": author,
            f"{W}date": revision_date,
        },
    )
    run = ET.SubElement(revision, f"{W}r")
    properties = source_run.find(f"{W}rPr")
    if properties is not None:
        run.append(deepcopy(properties))
    _append_text_node(run, f"{W}delText" if tag == "del" else f"{W}t", text)
    return revision


def _collect_plain_runs(container: ET.Element) -> tuple[list[dict], str]:
    runs: list[dict] = []
    cursor = 0

    def visit(parent: ET.Element) -> None:
        nonlocal cursor
        for child in list(parent):
            if child.tag in {f"{W}del", f"{W}ins"}:
                continue
            if child.tag == f"{W}r":
                text = _run_visible_text(child)
                if not text:
                    continue
                runs.append(
                    {
                        "run": child,
                        "parent": parent,
                        "text": text,
                        "start": cursor,
                        "end": cursor + len(text),
                    }
                )
                cursor += len(text)
                continue
            visit(child)

    visit(container)
    return runs, "".join(run["text"] for run in runs)


def _find_rightmost_tracked_match(run_infos: list[dict], text: str, replacements: dict[str, str]) -> dict | None:
    best_match: dict | None = None
    for token_text, replacement in replacements.items():
        cursor = 0
        while True:
            start = text.find(token_text, cursor)
            if start == -1:
                break
            end = start + len(token_text)
            affected = [run for run in run_infos if run["end"] > start and run["start"] < end]
            same_parent = affected and len({id(run["parent"]) for run in affected}) == 1
            if same_parent and (best_match is None or start > best_match["start"]):
                best_match = {
                    "start": start,
                    "end": end,
                    "token_text": token_text,
                    "replacement": replacement,
                    "affected": affected,
                }
            cursor = start + len(token_text)
    return best_match


def _apply_tracked_replacement(match: dict, author: str, revision_date: str, counter: list[int]) -> None:
    affected = match["affected"]
    first = affected[0]
    last = affected[-1]
    parent = first["parent"]

    local_start = match["start"] - first["start"]
    local_end = match["end"] - last["start"]
    prefix = first["text"][:local_start]
    suffix = last["text"][local_end:]

    children = list(parent)
    insert_at = children.index(first["run"])
    new_nodes: list[ET.Element] = []
    if prefix:
        new_nodes.append(_clone_run_with_text(first["run"], prefix))
    new_nodes.append(
        _build_revision("del", first["run"], match["token_text"], author, revision_date, counter[0])
    )
    counter[0] += 1
    new_nodes.append(
        _build_revision("ins", first["run"], match["replacement"], author, revision_date, counter[0])
    )
    counter[0] += 1
    if suffix:
        new_nodes.append(_clone_run_with_text(last["run"], suffix))

    for run_info in affected:
        parent.remove(run_info["run"])
    for offset, node in enumerate(new_nodes):
        parent.insert(insert_at + offset, node)


def _render_tracked_xml_part(xml: str, replacements: dict[str, str], author: str, revision_date: str, counter: list[int]) -> str:
    root = ET.fromstring(xml)
    for paragraph in root.iter(f"{W}p"):
        while True:
            run_infos, text = _collect_plain_runs(paragraph)
            if not run_infos or not text:
                break
            match = _find_rightmost_tracked_match(run_infos, text, replacements)
            if not match:
                break
            _apply_tracked_replacement(match, author, revision_date, counter)
    return ET.tostring(root, encoding="unicode")


def _ensure_track_revisions_settings_xml(xml: str | None) -> str:
    if xml:
        root = ET.fromstring(xml)
    else:
        root = ET.Element(f"{W}settings")
    if root.find(f"{W}trackRevisions") is None:
        root.append(ET.Element(f"{W}trackRevisions"))
    return ET.tostring(root, encoding="unicode")


def _ensure_content_types_settings_override(xml: str) -> str:
    root = ET.fromstring(xml)
    exists = any(
        node.get("PartName") == "/word/settings.xml"
        for node in root.findall(f"{CT}Override")
    )
    if not exists:
        ET.SubElement(
            root,
            f"{CT}Override",
            {
                "PartName": "/word/settings.xml",
                "ContentType": SETTINGS_CONTENT_TYPE,
            },
        )
    return ET.tostring(root, encoding="unicode")


def _next_relationship_id(root: ET.Element) -> str:
    existing = {
        node.get("Id", "")
        for node in root.findall(f"{REL}Relationship")
        if node.get("Id")
    }
    index = 1
    while f"rId{index}" in existing:
        index += 1
    return f"rId{index}"


def _ensure_document_settings_relationship(xml: str | None) -> str:
    if xml:
        root = ET.fromstring(xml)
    else:
        root = ET.Element(f"{REL}Relationships")
    exists = any(
        node.get("Type") == SETTINGS_REL_TYPE and node.get("Target") == "settings.xml"
        for node in root.findall(f"{REL}Relationship")
    )
    if not exists:
        ET.SubElement(
            root,
            f"{REL}Relationship",
            {
                "Id": _next_relationship_id(root),
                "Type": SETTINGS_REL_TYPE,
                "Target": "settings.xml",
            },
        )
    return ET.tostring(root, encoding="unicode")


def render_template_docx(buffer: bytes, placeholder_definitions: list[dict], field_results: list[dict], unresolved_marker: str = "[UNRESOLVED]") -> bytes:
    field_map = {field["key"]: field for field in field_results}
    replacements = {}
    for placeholder in placeholder_definitions:
        token_text = str(placeholder.get("token_text", "") or "").strip()
        if not token_text:
            continue
        field = field_map.get(placeholder["key"], {})
        value = str(field.get("value", "") or "").strip()
        replacement = value if value else f"{unresolved_marker}:{placeholder['label']}"
        replacements[token_text] = replacement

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


def render_tracked_changes_docx(
    buffer: bytes,
    placeholder_definitions: list[dict],
    field_results: list[dict],
    revision_author: str = "M&A Assistant",
    revision_date: str | None = None,
) -> bytes:
    field_map = {field["key"]: field for field in field_results}
    replacements = {}
    for placeholder in placeholder_definitions:
        token_text = str(placeholder.get("token_text", "") or "").strip()
        if not token_text:
            continue
        field = field_map.get(placeholder["key"], {})
        value = str(field.get("value", "") or "").strip()
        status = str(field.get("status", "") or "").strip()
        if value and status not in {"missing", "ambiguous"}:
            replacements[token_text] = value

    revision_date = revision_date or datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    revision_counter = [1]
    source = io.BytesIO(buffer)
    target = io.BytesIO()
    existing_files: set[str] = set()

    with zipfile.ZipFile(source, "r") as archive, zipfile.ZipFile(target, "w") as out:
        for item in archive.infolist():
            payload = archive.read(item.filename)
            existing_files.add(item.filename)
            if WORD_PART_PATTERN.match(item.filename):
                xml = payload.decode("utf-8")
                payload = _render_tracked_xml_part(
                    xml,
                    replacements,
                    revision_author,
                    revision_date,
                    revision_counter,
                ).encode("utf-8")
            elif item.filename == "word/settings.xml":
                payload = _ensure_track_revisions_settings_xml(payload.decode("utf-8")).encode("utf-8")
            elif item.filename == "word/_rels/document.xml.rels":
                payload = _ensure_document_settings_relationship(payload.decode("utf-8")).encode("utf-8")
            elif item.filename == "[Content_Types].xml":
                payload = _ensure_content_types_settings_override(payload.decode("utf-8")).encode("utf-8")
            out.writestr(item, payload)

        if "word/settings.xml" not in existing_files:
            out.writestr("word/settings.xml", _ensure_track_revisions_settings_xml(None).encode("utf-8"))
        if "word/_rels/document.xml.rels" not in existing_files:
            out.writestr("word/_rels/document.xml.rels", _ensure_document_settings_relationship(None).encode("utf-8"))
    return target.getvalue()
