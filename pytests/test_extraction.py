from __future__ import annotations

import unittest

from ma_legal.extraction import (
    assert_finalizable,
    build_follow_up_email,
    extract_fields_from_email,
    normalize_field_value,
)


PLACEHOLDERS = [
    {
        "key": "buyer_name",
        "label": "Buyer Name",
        "kind": "party",
        "required": True,
        "options": [],
        "token_text": "[Buyer Name]",
    },
    {
        "key": "seller_name",
        "label": "Seller Name",
        "kind": "party",
        "required": True,
        "options": [],
        "token_text": "[Seller Name]",
    },
    {
        "key": "signing_date",
        "label": "Signing Date",
        "kind": "date",
        "required": True,
        "options": [],
        "token_text": "[Signing Date]",
    },
    {
        "key": "governing_law",
        "label": "Governing law",
        "kind": "enum",
        "input_mode": "choose",
        "required": True,
        "options": ["Delaware", "France"],
        "token_text": "[Delaware/France]",
    },
    {
        "key": "limit_currency_amount",
        "label": "Limit Currency and Amount",
        "kind": "currency",
        "input_mode": "choose_fill",
        "fill_label": "Amount",
        "required": True,
        "options": ["SGD", "USD"],
        "token_text": "[SGD]/[USD]/[xxx]",
    },
]


class ExtractionTests(unittest.TestCase):
    def test_extract_fields_from_email_fills_supported_facts(self) -> None:
        email = """
        Buyer: Acme Holdings Ltd
        Seller: Beta SAS
        Signing date: March 4, 2026
        The parties expect Delaware law to govern.
        """

        result = extract_fields_from_email(email_text=email, placeholders=PLACEHOLDERS[:4])

        by_key = {field["key"]: field for field in result["fields"]}
        self.assertEqual(by_key["buyer_name"]["value"], "Acme Holdings Ltd")
        self.assertTrue(by_key["buyer_name"]["found"])
        self.assertEqual(by_key["seller_name"]["value"], "Beta SAS")
        self.assertEqual(by_key["seller_name"]["confidence"], 61)
        self.assertEqual(by_key["governing_law"]["value"], "Delaware")
        self.assertEqual(result["unresolved_keys"], [])

    def test_choose_fill_currency_placeholder_extracts_option_and_amount(self) -> None:
        email = "The facility limit should be USD 25,000,000 and reflected in the offer letter."

        result = extract_fields_from_email(email_text=email, placeholders=[PLACEHOLDERS[-1]])

        field = result["fields"][0]
        self.assertEqual(field["value"], "USD 25,000,000")
        self.assertTrue(field["found"])
        self.assertEqual(field["status"], "filled")
        self.assertEqual(result["unresolved_keys"], [])

    def test_follow_up_and_finalization_block_unresolved_required_fields(self) -> None:
        fields = [
            {"key": "buyer_name", "value": "Acme Holdings Ltd", "status": "confirmed"},
            {"key": "seller_name", "value": "", "status": "missing"},
            {
                "key": "signing_date",
                "value": normalize_field_value(PLACEHOLDERS[2], "2026-03-04"),
                "status": "filled",
            },
            {"key": "governing_law", "value": "", "status": "missing"},
        ]
        follow_up = build_follow_up_email(
            matter_name="Project Juniper NDA",
            template_name="Acquisition NDA v1.0",
            placeholders=PLACEHOLDERS,
            fields=fields,
        )

        self.assertIn("Seller Name", follow_up)
        self.assertIn("Governing law", follow_up)
        with self.assertRaisesRegex(ValueError, "Final export is blocked"):
            assert_finalizable(PLACEHOLDERS, fields)


if __name__ == "__main__":
    unittest.main()
