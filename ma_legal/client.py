from __future__ import annotations

import re

import httpx

from .config import DEFAULT_USERS, backend_base_url


class BackendError(RuntimeError):
    pass


class LegalServiceClient:
    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = (base_url or backend_base_url()).rstrip("/")
        self._client = httpx.Client(base_url=self.base_url, follow_redirects=True, timeout=60.0)

    def close(self) -> None:
        self._client.close()

    def _extract_error(self, response: httpx.Response) -> str:
        try:
            payload = response.json()
        except Exception:
            payload = None
        if isinstance(payload, dict) and payload.get("detail"):
            return str(payload["detail"])
        return response.text or f"Backend request failed with status {response.status_code}."

    def _json(self, method: str, path: str, **kwargs) -> dict:
        response = self._client.request(method, path, **kwargs)
        if response.status_code >= 400:
            raise BackendError(self._extract_error(response))
        return response.json()

    def _download(self, path: str) -> dict:
        response = self._client.get(path)
        if response.status_code >= 400:
            raise BackendError(self._extract_error(response))
        disposition = response.headers.get("content-disposition", "")
        match = re.search(r'filename="([^"]+)"', disposition)
        return {
            "filename": match.group(1) if match else "download.bin",
            "mime_type": response.headers.get("content-type", "application/octet-stream"),
            "data": response.content,
        }

    def available_users(self) -> list[dict]:
        return DEFAULT_USERS

    def login(self, user_id: str) -> dict:
        return self._json("POST", "/api/session/login", json={"user_id": user_id})

    def logout(self) -> dict:
        return self._json("POST", "/api/session/logout")

    def me(self) -> dict | None:
        try:
            return self._json("GET", "/api/session/me")["user"]
        except BackendError:
            return None

    def list_layout_templates(self) -> dict:
        return self._json("GET", "/api/layout/templates")

    def get_layout_template(self, template_id: str) -> dict:
        return self._json("GET", f"/api/layout/templates/{template_id}")["template"]

    def list_matters(self) -> list[dict]:
        return self._json("GET", "/api/matters")["matters"]

    def create_matter(self, *, name: str, template_version_id: str, source_email: str) -> dict:
        return self._json(
            "POST",
            "/api/matters",
            json={
                "name": name,
                "template_version_id": template_version_id,
                "source_email": source_email,
            },
        )

    def get_matter(self, matter_id: str) -> dict:
        return self._json("GET", f"/api/matters/{matter_id}")

    def get_matter_history(self, matter_id: str) -> list[dict]:
        return self._json("GET", f"/api/matters/{matter_id}/history")["history"]

    def extract_matter(self, matter_id: str) -> dict:
        return self._json("POST", f"/api/matters/{matter_id}/extract")

    def update_fields(self, matter_id: str, fields: list[dict]) -> dict:
        return self._json("PATCH", f"/api/matters/{matter_id}/fields", json={"fields": fields})

    def generate_draft(self, matter_id: str, status: str) -> dict:
        return self._json("POST", f"/api/matters/{matter_id}/drafts", json={"status": status})

    def generate_follow_up(self, matter_id: str) -> dict:
        return self._json("POST", f"/api/matters/{matter_id}/follow-up")

    def download_blob(self, blob_id: str) -> dict:
        return self._download(f"/download/{blob_id}")

    def download_layout_artifact(self, template_id: str, artifact: str) -> dict:
        return self._download(f"/layout-files/{template_id}/{artifact}")
