from __future__ import annotations

import os
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    raw = os.getenv("MA_LEGAL_DATA_DIR")
    return Path(raw).resolve() if raw else ROOT_DIR / ".pyapp"


def blobs_dir() -> Path:
    return data_dir() / "blobs"


def database_path() -> Path:
    return data_dir() / "ma_legal.sqlite3"


def template_dir() -> Path:
    return ROOT_DIR / "templates"


def static_dir() -> Path:
    return ROOT_DIR / "static"


def frontend_dir() -> Path:
    return ROOT_DIR / "frontend"


def frontend_dist_dir() -> Path:
    raw = os.getenv("MA_LEGAL_FRONTEND_DIST_DIR")
    return Path(raw).resolve() if raw else frontend_dir() / "dist"


def layout_dir() -> Path:
    raw = os.getenv("MA_LEGAL_LAYOUT_DIR")
    return Path(raw).resolve() if raw else ROOT_DIR / "layout"


def session_cookie_name() -> str:
    return "ma_legal_session"


def encryption_key_source() -> str:
    return os.getenv("APP_ENCRYPTION_KEY", "ma-legal-template-fill-python-default-key")


def openai_api_key() -> str:
    return os.getenv("OPENAI_API_KEY", "")


def openai_model() -> str:
    return os.getenv("OPENAI_MODEL", "gpt-5.2")


def backend_base_url() -> str:
    return os.getenv("MA_LEGAL_API_BASE_URL", "http://127.0.0.1:8000")


def llm_provider() -> str:
    explicit = os.getenv("MA_LEGAL_LLM_PROVIDER", "").strip().lower()
    if explicit:
        return explicit
    if azure_openai_endpoint() and azure_openai_deployment():
        return "azure_openai"
    if openai_api_key():
        return "openai"
    return "none"


def azure_openai_endpoint() -> str:
    return os.getenv("AZURE_OPENAI_ENDPOINT", "").rstrip("/")


def azure_openai_deployment() -> str:
    return os.getenv("AZURE_OPENAI_DEPLOYMENT", "")


def azure_openai_api_version() -> str:
    return os.getenv("AZURE_OPENAI_API_VERSION", "2024-10-21")


def azure_openai_api_key() -> str:
    return os.getenv("AZURE_OPENAI_API_KEY", "")


def azure_tenant_id() -> str:
    return os.getenv("AZURE_TENANT_ID", "")


def azure_client_id() -> str:
    return os.getenv("AZURE_CLIENT_ID", "")


def azure_client_certificate_path() -> str:
    return os.getenv("AZURE_CLIENT_CERTIFICATE_PATH", "")


def azure_client_certificate_pem() -> str:
    return os.getenv("AZURE_CLIENT_CERTIFICATE_PEM", "")


def azure_client_certificate_password() -> str:
    return os.getenv("AZURE_CLIENT_CERTIFICATE_PASSWORD", "")


def azure_cognitive_scope() -> str:
    return os.getenv("AZURE_COGNITIVE_SCOPE", "https://cognitiveservices.azure.com/.default")


DEFAULT_USERS = [
    {
        "id": "user-admin",
        "name": "Nora Stein",
        "email": "nora.stein@ma-legal.local",
        "role": "admin",
    },
    {
        "id": "user-lawyer",
        "name": "Julian Park",
        "email": "julian.park@ma-legal.local",
        "role": "lawyer",
    },
]
