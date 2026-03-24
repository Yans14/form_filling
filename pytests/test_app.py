from __future__ import annotations

import os
import tempfile
import unittest

from fastapi.testclient import TestClient


class AppSmokeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tempdir = tempfile.TemporaryDirectory()
        self.frontend_dist = tempfile.TemporaryDirectory()
        os.environ["MA_LEGAL_DATA_DIR"] = self.tempdir.name
        os.environ["MA_LEGAL_FRONTEND_DIST_DIR"] = self.frontend_dist.name
        from main import app

        self.client = TestClient(app)

    def tearDown(self) -> None:
        self.tempdir.cleanup()
        self.frontend_dist.cleanup()
        os.environ.pop("MA_LEGAL_DATA_DIR", None)
        os.environ.pop("MA_LEGAL_FRONTEND_DIST_DIR", None)

    def test_login_page_renders_seeded_users(self) -> None:
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Nora Stein", response.text)
        self.assertIn("Julian Park", response.text)

    def test_root_redirects_when_not_authenticated(self) -> None:
        response = self.client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/legacy/login")

    def test_frontend_dist_serves_spa_routes_without_breaking_api(self) -> None:
        with open(f"{self.frontend_dist.name}/index.html", "w", encoding="utf-8") as handle:
            handle.write("<!doctype html><html><body><div id='root'>spa-build</div></body></html>")
        with open(f"{self.frontend_dist.name}/entry.js", "w", encoding="utf-8") as handle:
            handle.write("console.log('asset')")

        root = self.client.get("/")
        self.assertEqual(root.status_code, 200)
        self.assertIn("spa-build", root.text)

        nested = self.client.get("/matters/matter-123")
        self.assertEqual(nested.status_code, 200)
        self.assertIn("spa-build", nested.text)

        asset = self.client.get("/entry.js")
        self.assertEqual(asset.status_code, 200)
        self.assertIn("console.log", asset.text)

        users = self.client.get("/api/session/users")
        self.assertEqual(users.status_code, 200)
        self.assertEqual(users.json()["users"][0]["id"], "user-admin")


if __name__ == "__main__":
    unittest.main()
