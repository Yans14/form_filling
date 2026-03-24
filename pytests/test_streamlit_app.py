from __future__ import annotations

import unittest

from streamlit.testing.v1 import AppTest

from ma_legal.streamlit_ui import build_placeholder_checklist, classify_placeholder_checklist_item


class FakeClient:
    def __init__(self) -> None:
        self.current_user = None
        self.templates = [
            {
                "id": "layout_valid_template",
                "name": "Valid Template",
                "version": "layout",
                "schema_status": "ready",
                "placeholder_count": 2,
                "updated_at": "2026-03-24T10:00:00+00:00",
                "metadata_source": "heuristic_fallback",
                "docx_path": "/tmp/valid_template.docx",
                "json_path": "/tmp/valid_template.json",
                "error": "",
                "placeholders": [
                    {
                        "key": "buyer_name",
                        "label": "Buyer Name",
                        "description": "Provide the buyer name.",
                        "input_mode": "fill",
                        "kind": "party",
                        "options": [],
                    },
                    {
                        "key": "governing_law",
                        "label": "Governing law",
                        "description": "Choose the governing law.",
                        "input_mode": "choose",
                        "kind": "enum",
                        "options": ["Delaware", "France"],
                    },
                ],
            },
            {
                "id": "layout_invalid_template",
                "name": "Invalid Template",
                "version": "layout",
                "schema_status": "invalid_json",
                "placeholder_count": 0,
                "updated_at": "2026-03-24T10:00:00+00:00",
                "metadata_source": "unknown",
                "docx_path": "/tmp/invalid_template.docx",
                "json_path": "/tmp/invalid_template.json",
                "error": "Invalid JSON document.",
                "placeholders": [],
            },
        ]
        self.details = {
            "matter-1": {
                "matter": {
                    "id": "matter-1",
                    "name": "Project Cedar",
                    "template_version_id": "layout_valid_template",
                    "current_fields": [
                        {
                            "key": "buyer_name",
                            "label": "Buyer Name",
                            "value": "Cedar Buyer Ltd",
                            "found": True,
                            "status": "filled",
                            "confidence": 72,
                            "evidence_quote": "Buyer: Cedar Buyer Ltd",
                            "notes": "",
                        },
                        {
                            "key": "governing_law",
                            "label": "Governing law",
                            "value": "",
                            "found": False,
                            "status": "missing",
                            "confidence": 0,
                            "evidence_quote": "",
                            "notes": "",
                        },
                    ],
                    "follow_up_email": "",
                },
                "template": self.templates[0],
                "source_email": "Buyer: Cedar Buyer Ltd",
                "fields": [],
                "history": [
                    {
                        "id": "h1",
                        "matter_id": "matter-1",
                        "role": "system",
                        "kind": "matter_created",
                        "title": "Matter created",
                        "body_markdown": "Project Cedar created.",
                        "payload": {},
                        "created_at": "2026-03-24T10:00:00+00:00",
                    }
                ],
                "drafts": [],
                "audits": [],
                "follow_up_email": "",
                "summary": {
                    "id": "matter-1",
                    "name": "Project Cedar",
                    "template_name": "Valid Template",
                    "updated_at": "2026-03-24T10:00:00+00:00",
                    "unresolved_count": 1,
                    "follow_up_present": False,
                    "last_history_title": "Matter created",
                },
            },
            "matter-2": {
                "matter": {
                    "id": "matter-2",
                    "name": "Project Oak",
                    "template_version_id": "layout_valid_template",
                    "current_fields": [
                        {
                            "key": "buyer_name",
                            "label": "Buyer Name",
                            "value": "Oak Buyer LLC",
                            "found": True,
                            "status": "confirmed",
                            "confidence": 100,
                            "evidence_quote": "Buyer: Oak Buyer LLC",
                            "notes": "Confirmed by lawyer.",
                        },
                        {
                            "key": "governing_law",
                            "label": "Governing law",
                            "value": "France",
                            "found": True,
                            "status": "manual_override",
                            "confidence": 100,
                            "evidence_quote": "France",
                            "notes": "Internal instruction.",
                        },
                    ],
                    "follow_up_email": "",
                },
                "template": self.templates[0],
                "source_email": "Buyer: Oak Buyer LLC",
                "fields": [],
                "history": [
                    {
                        "id": "h2",
                        "matter_id": "matter-2",
                        "role": "system",
                        "kind": "matter_created",
                        "title": "Matter created",
                        "body_markdown": "Project Oak created.",
                        "payload": {},
                        "created_at": "2026-03-24T10:00:00+00:00",
                    },
                    {
                        "id": "h3",
                        "matter_id": "matter-2",
                        "role": "assistant",
                        "kind": "extraction_run",
                        "title": "Extraction complete",
                        "body_markdown": "Oak extraction complete.",
                        "payload": {"resolved": 2},
                        "created_at": "2026-03-24T10:05:00+00:00",
                    },
                ],
                "drafts": [],
                "audits": [],
                "follow_up_email": "",
                "summary": {
                    "id": "matter-2",
                    "name": "Project Oak",
                    "template_name": "Valid Template",
                    "updated_at": "2026-03-24T11:00:00+00:00",
                    "unresolved_count": 0,
                    "follow_up_present": False,
                    "last_history_title": "Extraction complete",
                },
            },
        }

    def available_users(self) -> list[dict]:
        return [
            {"id": "user-admin", "name": "Nora Stein", "email": "nora@example.com", "role": "admin"},
            {"id": "user-lawyer", "name": "Julian Park", "email": "julian@example.com", "role": "lawyer"},
        ]

    def login(self, user_id: str) -> dict:
        self.current_user = next(user for user in self.available_users() if user["id"] == user_id)
        return {"user": self.current_user}

    def logout(self) -> dict:
        self.current_user = None
        return {"ok": True}

    def me(self) -> dict | None:
        return self.current_user

    def list_layout_templates(self) -> dict:
        return {"templates": self.templates, "layout_status": {"ready_count": 1, "invalid_count": 1}}

    def get_layout_template(self, template_id: str) -> dict:
        return next(template for template in self.templates if template["id"] == template_id)

    def list_matters(self) -> list[dict]:
        return [detail["summary"] for detail in self.details.values()]

    def create_matter(self, *, name: str, template_version_id: str, source_email: str) -> dict:
        return self.details["matter-1"]

    def get_matter(self, matter_id: str) -> dict:
        detail = self.details[matter_id]
        detail["fields"] = detail["matter"]["current_fields"]
        return detail

    def get_matter_history(self, matter_id: str) -> list[dict]:
        return self.details[matter_id]["history"]

    def extract_matter(self, matter_id: str) -> dict:
        return self.get_matter(matter_id)

    def update_fields(self, matter_id: str, fields: list[dict]) -> dict:
        self.details[matter_id]["matter"]["current_fields"] = fields
        self.details[matter_id]["fields"] = fields
        return self.details[matter_id]

    def generate_draft(self, matter_id: str, status: str) -> dict:
        return self.get_matter(matter_id)

    def generate_follow_up(self, matter_id: str) -> dict:
        return self.get_matter(matter_id)

    def download_blob(self, blob_id: str) -> dict:
        return {"filename": f"{blob_id}.docx", "mime_type": "application/octet-stream", "data": b"draft"}

    def download_layout_artifact(self, template_id: str, artifact: str) -> dict:
        suffix = ".docx" if artifact == "docx" else ".json"
        mime = "application/json" if artifact == "json" else "application/octet-stream"
        return {"filename": f"{template_id}{suffix}", "mime_type": mime, "data": b"artifact"}


TEST_CLIENT: FakeClient | None = None


def build_app_test() -> AppTest:
    at = AppTest.from_file("/Users/yannishadjoudj/Desktop/template_filling/streamlit_app.py")
    at.session_state["service_client"] = TEST_CLIENT
    return at


class StreamlitAppTests(unittest.TestCase):
    def setUp(self) -> None:
        global TEST_CLIENT
        TEST_CLIENT = FakeClient()

    def test_lawyer_sidebar_selection_restores_matter_fields_and_timeline(self) -> None:
        at = build_app_test()
        at.run()
        at.sidebar.selectbox[0].set_value("Julian Park (lawyer)")
        at.sidebar.button[0].click()
        at.run()

        markdown_values = [item.value for item in at.markdown]
        checklist_index = markdown_values.index("### Placeholder Checklist")
        buyer_editor_index = markdown_values.index("### Buyer Name")
        self.assertLess(checklist_index, buyer_editor_index)
        self.assertTrue(any(":orange[Buyer Name]" in item for item in markdown_values))
        self.assertTrue(any(":red[Governing law]" in item for item in markdown_values))
        metrics = {item.label: item.value for item in at.metric}
        self.assertEqual(metrics["Resolved"], "0")
        self.assertEqual(metrics["Needs review"], "1")
        self.assertEqual(metrics["Missing"], "1")

        second_option = at.sidebar.radio[0].options[1]
        at.sidebar.radio[0].set_value(second_option)
        at.run()

        self.assertEqual(at.session_state["active_matter_id"], "matter-2")
        self.assertEqual(at.session_state["value::matter-2::buyer_name"], "Oak Buyer LLC")
        self.assertEqual(at.session_state["value::matter-2::governing_law"], "France")
        self.assertTrue(any("Oak extraction complete." in item.value for item in at.markdown))
        switched_metrics = {item.label: item.value for item in at.metric}
        self.assertEqual(switched_metrics["Resolved"], "2")
        self.assertEqual(switched_metrics["Needs review"], "0")
        self.assertEqual(switched_metrics["Missing"], "0")
        switched_markdown = [item.value for item in at.markdown]
        self.assertTrue(any(":green[Buyer Name]" in item for item in switched_markdown))
        self.assertTrue(any(":green[Governing law]" in item for item in switched_markdown))

    def test_admin_view_shows_layout_registry_without_matter_sidebar(self) -> None:
        at = build_app_test()
        at.run()
        at.sidebar.selectbox[0].set_value("Nora Stein (admin)")
        at.sidebar.button[0].click()
        at.run()

        self.assertEqual(at.title[0].value, "Layout Registry")
        self.assertEqual(len(at.sidebar.radio), 0)
        self.assertGreaterEqual(len(at.dataframe), 1)
        self.assertNotIn("Create matter", [button.label for button in at.button])


class PlaceholderChecklistTests(unittest.TestCase):
    def test_classifies_green_yellow_and_red_states(self) -> None:
        placeholder = {"key": "buyer_name", "label": "Buyer Name"}

        self.assertEqual(
            classify_placeholder_checklist_item(
                placeholder,
                {"value": "Acme Holdings", "status": "confirmed", "confidence": 100},
            )["tone"],
            "green",
        )
        self.assertEqual(
            classify_placeholder_checklist_item(
                placeholder,
                {"value": "Acme Holdings", "status": "filled", "confidence": 72},
            )["tone"],
            "yellow",
        )
        ambiguous = classify_placeholder_checklist_item(
            placeholder,
            {"value": "Acme Holdings", "status": "ambiguous", "confidence": 91},
        )
        self.assertEqual(ambiguous["tone"], "yellow")
        self.assertEqual(ambiguous["tone_label"], "Needs review")
        self.assertEqual(
            classify_placeholder_checklist_item(
                placeholder,
                {"value": "", "status": "missing", "confidence": 0},
            )["tone"],
            "red",
        )

    def test_builds_checklist_for_all_placeholders(self) -> None:
        detail = {
            "template": {
                "placeholders": [
                    {"key": "buyer_name", "label": "Buyer Name"},
                    {"key": "governing_law", "label": "Governing law"},
                ]
            },
            "fields": [
                {"key": "buyer_name", "value": "Acme Holdings", "status": "filled", "confidence": 72},
                {"key": "governing_law", "value": "", "status": "missing", "confidence": 0},
            ],
        }

        checklist = build_placeholder_checklist(detail)
        self.assertEqual([item["label"] for item in checklist], ["Buyer Name", "Governing law"])
        self.assertEqual([item["tone"] for item in checklist], ["yellow", "red"])


if __name__ == "__main__":
    unittest.main()
