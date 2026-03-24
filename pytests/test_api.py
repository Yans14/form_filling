from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient


class ApiWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data_dir = tempfile.TemporaryDirectory()
        self.layout_dir = tempfile.TemporaryDirectory()
        os.environ["MA_LEGAL_DATA_DIR"] = self.data_dir.name
        os.environ["MA_LEGAL_LAYOUT_DIR"] = self.layout_dir.name
        self._write_valid_template()
        self._write_invalid_template()

        from main import app

        self.client = TestClient(app)
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.data_dir.cleanup()
        self.layout_dir.cleanup()
        os.environ.pop("MA_LEGAL_DATA_DIR", None)
        os.environ.pop("MA_LEGAL_LAYOUT_DIR", None)

    def _write_valid_template(self) -> None:
        path = Path(self.layout_dir.name) / "nda_template.docx"
        document = Document()
        document.add_paragraph("Buyer: [Buyer Name]")
        document.add_paragraph("Seller: [Seller Name]")
        document.add_paragraph("Signing date: [Signing Date]")
        document.add_paragraph("Governing law: [Delaware/France]")
        document.save(path)

    def _write_invalid_template(self) -> None:
        path = Path(self.layout_dir.name) / "broken_template.docx"
        document = Document()
        document.add_paragraph("Buyer: [Buyer Name]")
        document.save(path)
        path.with_suffix(".json").write_text("{ invalid json", encoding="utf-8")

    def _login(self, user_id: str) -> dict:
        response = self.client.post("/api/session/login", json={"user_id": user_id})
        self.assertEqual(response.status_code, 200)
        return response.json()["user"]

    def test_api_session_login_me_and_logout(self) -> None:
        users_response = self.client.get("/api/session/users")
        self.assertEqual(users_response.status_code, 200)
        self.assertEqual([user["id"] for user in users_response.json()["users"]], ["user-admin", "user-lawyer"])

        user = self._login("user-lawyer")
        self.assertEqual(user["role"], "lawyer")

        response = self.client.get("/api/session/me")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["email"], "julian.park@ma-legal.local")

        logout = self.client.post("/api/session/logout")
        self.assertEqual(logout.status_code, 200)

        me_after_logout = self.client.get("/api/session/me")
        self.assertEqual(me_after_logout.status_code, 401)

    def test_layout_api_reports_ready_and_invalid_templates(self) -> None:
        self._login("user-admin")
        response = self.client.get("/api/layout/templates")
        self.assertEqual(response.status_code, 200)

        templates = {item["id"]: item for item in response.json()["templates"]}
        self.assertEqual(templates["layout_nda_template"]["schema_status"], "ready")
        self.assertEqual(templates["layout_nda_template"]["placeholder_count"], 4)
        self.assertEqual(templates["layout_broken_template"]["schema_status"], "invalid_json")
        self.assertTrue(templates["layout_broken_template"]["error"])

    def test_matter_workflow_records_ordered_history_and_blocks_final_until_resolved(self) -> None:
        self._login("user-lawyer")

        templates = self.client.get("/api/layout/templates").json()["templates"]
        template_payload = next(item for item in templates if item["schema_status"] == "ready")
        template_id = template_payload["id"]
        law_placeholder = next(item for item in template_payload["placeholders"] if item["input_mode"] == "choose")
        law_key = law_placeholder["key"]
        law_label = law_placeholder["label"]
        email = (
            "Buyer: Acme Holdings Ltd\n"
            "Seller: Beta SAS\n"
            "Signing date: March 4, 2026\n"
            "Please prepare the first pass."
        )

        created = self.client.post(
            "/api/matters",
            json={
                "name": "Project Juniper NDA",
                "template_version_id": template_id,
                "source_email": email,
            },
        )
        self.assertEqual(created.status_code, 200)
        matter_id = created.json()["matter"]["id"]
        self.assertEqual([item["kind"] for item in created.json()["history"]], ["matter_created", "source_email"])

        extracted = self.client.post(f"/api/matters/{matter_id}/extract")
        self.assertEqual(extracted.status_code, 200)
        by_key = {field["key"]: field for field in extracted.json()["fields"]}
        self.assertEqual(by_key["buyer_name"]["value"], "Acme Holdings Ltd")
        self.assertEqual(by_key["signing_date"]["value"], "04 March 2026")
        self.assertFalse(by_key[law_key]["found"])

        follow_up = self.client.post(f"/api/matters/{matter_id}/follow-up")
        self.assertEqual(follow_up.status_code, 200)
        self.assertIn(law_label, follow_up.json()["follow_up_email"])

        blocked_final = self.client.post(f"/api/matters/{matter_id}/drafts", json={"status": "final"})
        self.assertEqual(blocked_final.status_code, 400)
        self.assertIn("Final export is blocked", blocked_final.json()["detail"])

        edited_fields = follow_up.json()["fields"]
        for field in edited_fields:
            if field["key"] == law_key:
                field["value"] = "Delaware"
                field["status"] = "manual_override"
                field["notes"] = "Lawyer confirmed governing law from internal context."

        saved = self.client.patch(f"/api/matters/{matter_id}/fields", json={"fields": edited_fields})
        self.assertEqual(saved.status_code, 200)
        saved_law = next(field for field in saved.json()["fields"] if field["key"] == law_key)
        self.assertEqual(saved_law["confidence"], 100)
        self.assertTrue(saved_law["found"])

        preview = self.client.post(f"/api/matters/{matter_id}/drafts", json={"status": "preview"})
        self.assertEqual(preview.status_code, 200)
        self.assertTrue(preview.json()["drafts"])

        final = self.client.post(f"/api/matters/{matter_id}/drafts", json={"status": "final"})
        self.assertEqual(final.status_code, 200)

        history_response = self.client.get(f"/api/matters/{matter_id}/history")
        self.assertEqual(history_response.status_code, 200)
        self.assertEqual(
            [item["kind"] for item in history_response.json()["history"]],
            [
                "matter_created",
                "source_email",
                "extraction_run",
                "follow_up_email",
                "field_update",
                "draft_generated",
                "final_export",
            ],
        )


if __name__ == "__main__":
    unittest.main()
