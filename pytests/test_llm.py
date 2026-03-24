from __future__ import annotations

import base64
import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

import ma_legal.llm as llm


class _FakeResponse:
    def __init__(self, payload: dict, status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = json.dumps(payload)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict:
        return self._payload


def _decode_b64url(value: str) -> dict:
    padding = "=" * (-len(value) % 4)
    return json.loads(base64.urlsafe_b64decode(f"{value}{padding}").decode("utf-8"))


def _generate_test_certificate_pem() -> str:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = issuer = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "GB"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Template Fill Tests"),
            x509.NameAttribute(NameOID.COMMON_NAME, "template-fill.local"),
        ]
    )
    certificate = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(datetime.now(timezone.utc) - timedelta(days=1))
        .not_valid_after(datetime.now(timezone.utc) + timedelta(days=30))
        .sign(private_key, hashes.SHA256())
    )
    private_key_pem = private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    certificate_pem = certificate.public_bytes(serialization.Encoding.PEM)
    return (private_key_pem + certificate_pem).decode("utf-8")


class AzureLlmTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_env = os.environ.copy()
        os.environ["MA_LEGAL_LLM_PROVIDER"] = "azure_openai"
        os.environ["AZURE_OPENAI_ENDPOINT"] = "https://example-resource.openai.azure.com"
        os.environ["AZURE_OPENAI_DEPLOYMENT"] = "gpt-legal"
        os.environ["AZURE_TENANT_ID"] = "tenant-123"
        os.environ["AZURE_CLIENT_ID"] = "client-456"
        os.environ["AZURE_CLIENT_CERTIFICATE_PEM"] = _generate_test_certificate_pem()
        llm._TOKEN_CACHE["access_token"] = ""
        llm._TOKEN_CACHE["expires_at"] = 0

    def tearDown(self) -> None:
        os.environ.clear()
        os.environ.update(self.previous_env)
        llm._TOKEN_CACHE["access_token"] = ""
        llm._TOKEN_CACHE["expires_at"] = 0

    def test_build_client_assertion_uses_client_identity_and_token_audience(self) -> None:
        token_url = "https://login.microsoftonline.com/tenant-123/oauth2/v2.0/token"
        assertion = llm._build_client_assertion(token_url)
        header_b64, payload_b64, signature_b64 = assertion.split(".")
        header = _decode_b64url(header_b64)
        payload = _decode_b64url(payload_b64)

        self.assertEqual(header["alg"], "RS256")
        self.assertTrue(header["x5t"])
        self.assertEqual(payload["aud"], token_url)
        self.assertEqual(payload["iss"], "client-456")
        self.assertEqual(payload["sub"], "client-456")
        self.assertTrue(signature_b64)

    def test_request_structured_json_uses_certificate_bearer_token_for_azure_openai(self) -> None:
        calls: list[tuple[str, dict]] = []

        def fake_post(url: str, **kwargs):
            calls.append((url, kwargs))
            if "login.microsoftonline.com" in url:
                self.assertIn("client_assertion", kwargs["data"])
                return _FakeResponse({"access_token": "azure-token", "expires_in": 3600})
            self.assertEqual(kwargs["headers"]["Authorization"], "Bearer azure-token")
            self.assertEqual(kwargs["params"]["api-version"], "2024-10-21")
            return _FakeResponse(
                {
                    "choices": [
                        {
                            "message": {
                                "content": json.dumps({"answer": "ok"})
                            }
                        }
                    ]
                }
            )

        with patch("ma_legal.llm.httpx.post", side_effect=fake_post):
            content = llm.request_structured_json(
                messages=[
                    {"role": "system", "content": "Return JSON."},
                    {"role": "user", "content": "Test"},
                ],
                schema={
                    "name": "azure_test",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "additionalProperties": False,
                        "properties": {"answer": {"type": "string"}},
                        "required": ["answer"],
                    },
                },
            )

        self.assertEqual(json.loads(content), {"answer": "ok"})
        self.assertEqual(len(calls), 2)
        self.assertTrue(calls[1][0].endswith("/openai/deployments/gpt-legal/chat/completions"))


if __name__ == "__main__":
    unittest.main()
