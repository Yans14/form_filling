from __future__ import annotations

import io
import unittest
import zipfile

from ma_legal.docx_tools import inspect_template_docx, render_template_docx, render_tracked_changes_docx


def build_docx(parts: dict[str, str]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            """<?xml version="1.0" encoding="UTF-8"?>
            <Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
              <Default Extension="xml" ContentType="application/xml" />
              <Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml" />
              <Override PartName="/word/header1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml" />
              <Override PartName="/word/footer1.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml" />
            </Types>""",
        )
        for name, xml in parts.items():
            archive.writestr(name, xml)
    return buffer.getvalue()


class DocxToolsTests(unittest.TestCase):
    def test_inspect_template_docx_detects_placeholders_across_sections(self) -> None:
        payload = build_docx(
            {
                "word/document.xml": """
                    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:body>
                        <w:p>
                          <w:r><w:t>[Buyer Name]</w:t></w:r>
                          <w:r><w:t>[Seller Name]</w:t></w:r>
                        </w:p>
                      </w:body>
                    </w:document>
                """,
                "word/header1.xml": """
                    <w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:p><w:r><w:t>[Delaware/France]</w:t></w:r></w:p>
                    </w:hdr>
                """,
                "word/footer1.xml": """
                    <w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:p><w:r><w:t>[Signing Date]</w:t></w:r></w:p>
                    </w:ftr>
                """,
            }
        )

        result = inspect_template_docx(payload)
        self.assertEqual(
            sorted(result["token_texts"]),
            ["[Buyer Name]", "[Delaware/France]", "[Seller Name]", "[Signing Date]"],
        )

    def test_render_template_docx_replaces_split_tokens(self) -> None:
        payload = build_docx(
            {
                "word/document.xml": """
                    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:body>
                        <w:p>
                          <w:r><w:t>[Buyer</w:t></w:r>
                          <w:r><w:t> Name]</w:t></w:r>
                          <w:r><w:t>[Seller Name]</w:t></w:r>
                        </w:p>
                      </w:body>
                    </w:document>
                """,
                "word/header1.xml": """
                    <w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:p><w:r><w:t>[Delaware/France]</w:t></w:r></w:p>
                    </w:hdr>
                """,
                "word/footer1.xml": """
                    <w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:p><w:r><w:t>[Signing Date]</w:t></w:r></w:p>
                    </w:ftr>
                """,
            }
        )

        rendered = render_template_docx(
            payload,
            [
                {"key": "buyer_name", "label": "Buyer Name", "token_text": "[Buyer Name]"},
                {"key": "seller_name", "label": "Seller Name", "token_text": "[Seller Name]"},
                {"key": "governing_law", "label": "Governing law", "token_text": "[Delaware/France]"},
                {"key": "signing_date", "label": "Signing Date", "token_text": "[Signing Date]"},
            ],
            [
                {"key": "buyer_name", "value": "Acme Holdings"},
                {"key": "seller_name", "value": "Beta SAS"},
                {"key": "governing_law", "value": "Delaware"},
                {"key": "signing_date", "value": "04 March 2026"},
            ],
        )

        with zipfile.ZipFile(io.BytesIO(rendered), "r") as archive:
            document_xml = archive.read("word/document.xml").decode("utf-8")
            header_xml = archive.read("word/header1.xml").decode("utf-8")
            footer_xml = archive.read("word/footer1.xml").decode("utf-8")

        self.assertIn("Acme Holdings", document_xml)
        self.assertIn("Beta SAS", document_xml)
        self.assertIn("Delaware", header_xml)
        self.assertIn("04 March 2026", footer_xml)

    def test_render_tracked_changes_docx_creates_word_revisions_and_preserves_unresolved_tokens(self) -> None:
        payload = build_docx(
            {
                "word/document.xml": """
                    <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:body>
                        <w:p>
                          <w:r><w:t>[Buyer</w:t></w:r>
                          <w:r><w:t> Name]</w:t></w:r>
                          <w:r><w:t> and </w:t></w:r>
                          <w:r><w:t>[Seller Name]</w:t></w:r>
                        </w:p>
                      </w:body>
                    </w:document>
                """,
                "word/header1.xml": """
                    <w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:p><w:r><w:t>[Delaware/France]</w:t></w:r></w:p>
                    </w:hdr>
                """,
                "word/footer1.xml": """
                    <w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
                      <w:p><w:r><w:t>[Signing Date]</w:t></w:r></w:p>
                    </w:ftr>
                """,
            }
        )

        rendered = render_tracked_changes_docx(
            payload,
            [
                {"key": "buyer_name", "label": "Buyer Name", "token_text": "[Buyer Name]"},
                {"key": "seller_name", "label": "Seller Name", "token_text": "[Seller Name]"},
                {"key": "governing_law", "label": "Governing Law", "token_text": "[Delaware/France]"},
                {"key": "signing_date", "label": "Signing Date", "token_text": "[Signing Date]"},
            ],
            [
                {"key": "buyer_name", "value": "Acme Holdings", "status": "confirmed"},
                {"key": "seller_name", "value": "", "status": "missing"},
                {"key": "governing_law", "value": "Delaware", "status": "manual_override"},
                {"key": "signing_date", "value": "04 March 2026", "status": "ambiguous"},
            ],
            revision_author="Julian Park",
            revision_date="2026-03-25T09:30:00+00:00",
        )

        with zipfile.ZipFile(io.BytesIO(rendered), "r") as archive:
            document_xml = archive.read("word/document.xml").decode("utf-8")
            header_xml = archive.read("word/header1.xml").decode("utf-8")
            footer_xml = archive.read("word/footer1.xml").decode("utf-8")
            settings_xml = archive.read("word/settings.xml").decode("utf-8")
            rels_xml = archive.read("word/_rels/document.xml.rels").decode("utf-8")

        self.assertIn("<w:trackRevisions", settings_xml)
        self.assertIn("settings.xml", rels_xml)
        self.assertIn('<w:delText>[Buyer Name]</w:delText>', document_xml)
        self.assertIn(">Acme Holdings</w:t>", document_xml)
        self.assertIn('w:author="Julian Park"', document_xml)
        self.assertIn('<w:delText>[Delaware/France]</w:delText>', header_xml)
        self.assertIn(">Delaware</w:t>", header_xml)
        self.assertIn("[Seller Name]", document_xml)
        self.assertIn("[Signing Date]", footer_xml)
        self.assertNotIn('<w:delText>[Signing Date]</w:delText>', footer_xml)


if __name__ == "__main__":
    unittest.main()
