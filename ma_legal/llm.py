from __future__ import annotations

import base64
import json
import re
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import pkcs12

from .config import (
    azure_client_certificate_password,
    azure_client_certificate_path,
    azure_client_certificate_pem,
    azure_client_id,
    azure_cognitive_scope,
    azure_openai_api_key,
    azure_openai_api_version,
    azure_openai_deployment,
    azure_openai_endpoint,
    azure_tenant_id,
    llm_provider,
    openai_api_key,
    openai_model,
)


_TOKEN_CACHE: dict[str, Any] = {"access_token": "", "expires_at": 0}
_CERTIFICATE_PATTERN = re.compile(
    rb"-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----",
    re.DOTALL,
)
_PRIVATE_KEY_PATTERN = re.compile(
    rb"-----BEGIN (?:RSA |EC |ENCRYPTED )?PRIVATE KEY-----.*?-----END (?:RSA |EC |ENCRYPTED )?PRIVATE KEY-----",
    re.DOTALL,
)


def _base64url_encode(payload: bytes) -> str:
    return base64.urlsafe_b64encode(payload).rstrip(b"=").decode("ascii")


def _parse_message_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(item.get("text", "") for item in content if isinstance(item, dict))
    return ""


def configured_model_name() -> str:
    provider = llm_provider()
    if provider == "azure_openai":
        return f"azure_openai:{azure_openai_deployment()}"
    if provider == "openai":
        return openai_model()
    return "deterministic-fallback"


def _load_certificate_material() -> tuple[Any, x509.Certificate]:
    pem_text = azure_client_certificate_pem().strip()
    path = azure_client_certificate_path().strip()
    password = azure_client_certificate_password().encode("utf-8") or None

    if pem_text:
        raw = pem_text.encode("utf-8")
        cert_match = _CERTIFICATE_PATTERN.search(raw)
        key_match = _PRIVATE_KEY_PATTERN.search(raw)
        if not cert_match:
            raise ValueError("AZURE_CLIENT_CERTIFICATE_PEM must include a CERTIFICATE block.")
        if not key_match:
            raise ValueError("AZURE_CLIENT_CERTIFICATE_PEM must include a PRIVATE KEY block.")
        certificate = x509.load_pem_x509_certificate(cert_match.group(0))
        private_key = serialization.load_pem_private_key(key_match.group(0), password=password)
        return private_key, certificate

    if not path:
        raise ValueError(
            "Azure certificate authentication requires AZURE_CLIENT_CERTIFICATE_PATH or AZURE_CLIENT_CERTIFICATE_PEM."
        )

    raw = Path(path).read_bytes()
    suffix = Path(path).suffix.lower()
    if suffix in {".pfx", ".p12"}:
        private_key, certificate, _ = pkcs12.load_key_and_certificates(raw, password=password)
        if not private_key or not certificate:
            raise ValueError("The Azure certificate bundle must include a private key and certificate.")
        return private_key, certificate

    cert_match = _CERTIFICATE_PATTERN.search(raw)
    key_match = _PRIVATE_KEY_PATTERN.search(raw)
    if not cert_match:
        raise ValueError("The Azure certificate file must include a CERTIFICATE block.")
    if not key_match:
        raise ValueError("The Azure certificate file must include a PRIVATE KEY block.")
    certificate = x509.load_pem_x509_certificate(cert_match.group(0))
    private_key = serialization.load_pem_private_key(key_match.group(0), password=password)
    return private_key, certificate


def _build_client_assertion(token_url: str) -> str:
    client_id = azure_client_id().strip()
    if not client_id:
        raise ValueError("AZURE_CLIENT_ID is required for Azure certificate authentication.")

    private_key, certificate = _load_certificate_material()
    thumbprint = certificate.fingerprint(hashes.SHA1())
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT", "x5t": _base64url_encode(thumbprint)}
    payload = {
        "aud": token_url,
        "iss": client_id,
        "sub": client_id,
        "jti": str(uuid4()),
        "nbf": now - 30,
        "exp": now + 600,
    }
    signing_input = (
        f"{_base64url_encode(json.dumps(header, separators=(',', ':')).encode('utf-8'))}."
        f"{_base64url_encode(json.dumps(payload, separators=(',', ':')).encode('utf-8'))}"
    )
    signature = private_key.sign(
        signing_input.encode("ascii"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return f"{signing_input}.{_base64url_encode(signature)}"


def _azure_access_token() -> str:
    api_key = azure_openai_api_key().strip()
    if api_key:
        return api_key

    now = int(time.time())
    if _TOKEN_CACHE["access_token"] and _TOKEN_CACHE["expires_at"] > now + 60:
        return _TOKEN_CACHE["access_token"]

    tenant_id = azure_tenant_id().strip()
    client_id = azure_client_id().strip()
    if not tenant_id or not client_id:
        raise ValueError("AZURE_TENANT_ID and AZURE_CLIENT_ID are required for Azure certificate authentication.")

    token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    response = httpx.post(
        token_url,
        data={
            "grant_type": "client_credentials",
            "client_id": client_id,
            "scope": azure_cognitive_scope(),
            "client_assertion_type": "urn:ietf:params:oauth:client-assertion-type:jwt-bearer",
            "client_assertion": _build_client_assertion(token_url),
        },
        timeout=30.0,
    )
    response.raise_for_status()
    payload = response.json()
    token = payload["access_token"]
    _TOKEN_CACHE["access_token"] = token
    _TOKEN_CACHE["expires_at"] = now + int(payload.get("expires_in", 3600))
    return token


def _openai_chat_completion(*, messages: list[dict], schema: dict, timeout: float) -> dict | None:
    api_key = openai_api_key()
    if not api_key:
        return None
    response = httpx.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": openai_model(),
            "messages": messages,
            "response_format": {"type": "json_schema", "json_schema": schema},
        },
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def _azure_chat_completion(*, messages: list[dict], schema: dict, timeout: float) -> dict | None:
    endpoint = azure_openai_endpoint().strip()
    deployment = azure_openai_deployment().strip()
    if not endpoint or not deployment:
        return None

    headers = {"Content-Type": "application/json"}
    api_key = azure_openai_api_key().strip()
    if api_key:
        headers["api-key"] = api_key
    else:
        headers["Authorization"] = f"Bearer {_azure_access_token()}"

    response = httpx.post(
        f"{endpoint}/openai/deployments/{deployment}/chat/completions",
        params={"api-version": azure_openai_api_version()},
        headers=headers,
        json={
            "messages": messages,
            "response_format": {"type": "json_schema", "json_schema": schema},
        },
        timeout=timeout,
    )
    response.raise_for_status()
    return response.json()


def request_structured_json(*, messages: list[dict], schema: dict, timeout: float = 30.0) -> str | None:
    provider = llm_provider()
    try:
        if provider == "azure_openai":
            body = _azure_chat_completion(messages=messages, schema=schema, timeout=timeout)
        elif provider == "openai":
            body = _openai_chat_completion(messages=messages, schema=schema, timeout=timeout)
        else:
            body = None
        if not body:
            return None
        return _parse_message_content(body["choices"][0]["message"]["content"])
    except Exception:
        return None
