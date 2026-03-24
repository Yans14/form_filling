from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path

from docx import Document

from ma_legal.layout_registry import (
    ensure_layout_schemas,
    get_layout_template,
    layout_status,
    list_layout_template_summaries,
)


class LayoutRegistryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        os.environ["MA_LEGAL_LAYOUT_DIR"] = self.tempdir.name

    def tearDown(self) -> None:
        self.tempdir.cleanup()
        os.environ.pop("MA_LEGAL_LAYOUT_DIR", None)

    def _write_template(self) -> Path:
        path = Path(self.tempdir.name) / "nda_template.docx"
        document = Document()
        document.add_paragraph("Buyer: [Buyer Name]")
        document.add_paragraph("Seller: [Seller Name]")
        document.add_paragraph("Governing law: [Delaware/France]")
        document.save(path)
        return path

    def test_generates_missing_json_once_and_reuses_existing_schema(self) -> None:
        docx_path = self._write_template()

        first = ensure_layout_schemas()
        self.assertEqual(first["generated"], [docx_path.name])
        json_path = docx_path.with_suffix(".json")
        self.assertTrue(json_path.exists())

        payload = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(len(payload["placeholders"]), 3)
        self.assertIn("description", payload["placeholders"][0])
        self.assertIn("input_mode", payload["placeholders"][0])
        self.assertIn("value", payload["placeholders"][0])
        self.assertIn("found", payload["placeholders"][0])
        self.assertIn("confidence", payload["placeholders"][0])

        original = json_path.read_text(encoding="utf-8")
        second = ensure_layout_schemas()
        self.assertEqual(second["generated"], [])
        self.assertEqual(second["existing"], [docx_path.name])
        self.assertEqual(original, json_path.read_text(encoding="utf-8"))

    def test_loaded_template_exposes_layout_metadata(self) -> None:
        self._write_template()
        ensure_layout_schemas()

        template = get_layout_template("layout_nda_template")
        self.assertIsNotNone(template)
        self.assertEqual(template["status"], "published")
        self.assertEqual(template["version"], "layout")
        self.assertEqual(template["placeholders"][0]["confidence"], 0)

        status = layout_status()
        self.assertEqual(status["docx_count"], 1)
        self.assertEqual(status["json_count"], 1)

    def test_invalid_existing_json_is_reported_without_regeneration(self) -> None:
        docx_path = self._write_template()
        json_path = docx_path.with_suffix(".json")
        json_path.write_text("{ invalid json", encoding="utf-8")

        result = ensure_layout_schemas()
        self.assertEqual(result["generated"], [])
        self.assertEqual(result["existing"], [docx_path.name])
        self.assertEqual(json_path.read_text(encoding="utf-8"), "{ invalid json")

        entries = list_layout_template_summaries()
        self.assertEqual(entries[0]["schema_status"], "invalid_json")
        self.assertTrue(entries[0]["error"])


if __name__ == "__main__":
    unittest.main()
