from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from docx import Document

from ma_legal.layout_registry import (
    approve_layout_template,
    ensure_layout_schemas,
    extract_placeholders_from_docx,
    generate_schema_for_template,
    get_layout_template,
    get_layout_template_summary,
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

    def _write_complex_template(self) -> Path:
        path = Path(self.tempdir.name) / "facility_offer.docx"
        document = Document()
        document.add_paragraph('The Borrower(s): [Insert full legal name of the/each Borrower]')
        document.add_paragraph('Limit: the aggregate principal amount outstanding shall not exceed [SGD]/[USD]/[xxx] (the "Limit").')
        document.add_paragraph(
            "Final Maturity Date: [CPD to insert a date], subject to annual review, [CPD to check with Credit on whether to include.]"
        )
        document.add_paragraph(
            "Security / Credit Support: [The Facility shall be unsecured, subject to the terms and conditions in the GTA.] / [The Facility is secured]/supported by a guarantee to be granted by the Guarantor [CPD to insert if there is a Guarantee]."
        )
        document.save(path)
        return path

    def test_generates_missing_json_once_and_reuses_existing_schema(self) -> None:
        docx_path = self._write_template()

        first = ensure_layout_schemas()
        self.assertEqual(first["generated"], [docx_path.name])
        json_path = docx_path.with_suffix(".json")
        self.assertTrue(json_path.exists())

        payload = json.loads(json_path.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema_version"], 2)
        self.assertEqual(payload["review_status"], "draft_detected")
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

        template_summary = get_layout_template_summary("layout_nda_template")
        self.assertIsNotNone(template_summary)
        self.assertEqual(template_summary["review_status"], "draft_detected")
        self.assertEqual(template_summary["schema_status"], "review_required")
        approved = approve_layout_template("layout_nda_template")
        self.assertEqual(approved["review_status"], "approved")

        template = get_layout_template("layout_nda_template")
        self.assertIsNotNone(template)
        self.assertEqual(template["status"], "published")
        self.assertEqual(template["version"], "layout")
        self.assertEqual(template["placeholders"][0]["confidence"], 0)
        self.assertTrue(template["groups"])
        self.assertTrue(template["fields"])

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

    def test_complex_legal_template_detection_exposes_grouped_candidates(self) -> None:
        docx_path = self._write_complex_template()

        inspection = extract_placeholders_from_docx(docx_path)
        candidate_texts = {candidate["span_text"] for candidate in inspection["candidates"]}

        self.assertIn("[SGD]/[USD]/[xxx]", candidate_texts)
        self.assertTrue(
            any("subject to annual review" in candidate["span_text"] for candidate in inspection["candidates"])
        )
        self.assertTrue(
            any(
                candidate["strategy"] == "grouped_clause"
                and "The Facility shall be unsecured" in candidate["span_text"]
                for candidate in inspection["candidates"]
            )
        )

    def test_generate_schema_can_use_llm_selected_grouped_candidates(self) -> None:
        docx_path = self._write_complex_template()
        inspection = extract_placeholders_from_docx(docx_path)

        amount_candidate = next(
            candidate for candidate in inspection["candidates"] if candidate["span_text"] == "[SGD]/[USD]/[xxx]"
        )
        optional_clause_candidate = next(
            candidate
            for candidate in inspection["candidates"]
            if "subject to annual review" in candidate["span_text"]
        )
        security_candidate = next(
            candidate
            for candidate in inspection["candidates"]
            if candidate["strategy"] == "grouped_clause"
            and "The Facility shall be unsecured" in candidate["span_text"]
        )

        llm_payload = {
            "placeholders": [
                {
                    "candidate_id": amount_candidate["candidate_id"],
                    "label": "Limit Currency and Amount",
                    "description": "Insert the agreed currency and amount for the facility limit.",
                    "input_mode": "choose_fill",
                    "kind": "currency",
                    "options": ["SGD", "USD"],
                    "fill_label": "Amount",
                    "required": True,
                    "format_rule": "Use the agreed currency code and numeric amount.",
                    "extraction_hint": "Look for the committed limit and currency in the source email.",
                    "review_required": False,
                    "detection_confidence": 94,
                },
                {
                    "candidate_id": optional_clause_candidate["candidate_id"],
                    "label": "Annual Review Clause",
                    "description": "Choose whether the annual review wording should appear in the final maturity sentence.",
                    "input_mode": "choose",
                    "kind": "enum",
                    "options": ["subject to annual review", ""],
                    "fill_label": "",
                    "required": False,
                    "format_rule": "",
                    "extraction_hint": "Look for internal direction on whether annual review wording should be included.",
                    "review_required": True,
                    "detection_confidence": 88,
                },
                {
                    "candidate_id": security_candidate["candidate_id"],
                    "label": "Security or Credit Support Clause",
                    "description": "Select the applicable security or guarantee drafting for the facility.",
                    "input_mode": "choose",
                    "kind": "enum",
                    "options": [
                        "The Facility shall be unsecured, subject to the terms and conditions in the GTA.",
                        "The Facility is secured/supported by a guarantee to be granted by the Guarantor.",
                    ],
                    "fill_label": "",
                    "required": True,
                    "format_rule": "",
                    "extraction_hint": "Look for whether the facility is unsecured or supported by security or a guarantee.",
                    "review_required": True,
                    "detection_confidence": 90,
                },
            ]
        }

        with patch("ma_legal.layout_registry.request_structured_json", return_value=json.dumps(llm_payload)):
            schema = generate_schema_for_template(docx_path)

        self.assertEqual(schema["schema_version"], 2)
        self.assertEqual(schema["review_status"], "draft_detected")
        self.assertEqual(schema["metadata_source"], "llm_detection")
        by_label = {placeholder["label"]: placeholder for placeholder in schema["placeholders"]}
        self.assertEqual(by_label["Limit Currency and Amount"]["token_text"], "[SGD]/[USD]/[xxx]")
        self.assertEqual(by_label["Limit Currency and Amount"]["input_mode"], "choose_fill")
        self.assertEqual(by_label["Limit Currency and Amount"]["options"], ["SGD", "USD"])
        self.assertEqual(by_label["Limit Currency and Amount"]["fill_label"], "Amount")
        self.assertIn("subject to annual review", by_label["Annual Review Clause"]["token_text"])
        self.assertEqual(by_label["Annual Review Clause"]["options"], ["subject to annual review", ""])
        self.assertIn("The Facility shall be unsecured", by_label["Security or Credit Support Clause"]["token_text"])
        self.assertTrue(by_label["Security or Credit Support Clause"]["review_required"])


if __name__ == "__main__":
    unittest.main()
