"""Automated tests for the Quick Note backend and SQLite persistence."""

from __future__ import annotations

import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest

import app
import db


class QuickNoteTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_notes.db"
        self.server = app.QuickNoteServer(
            ("127.0.0.1", 0),
            db_path=self.db_path,
            static_dir=app.STATIC_DIR,
            quiet=True,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)
        self.tmp_dir.cleanup()

    def _request(
        self,
        method: str,
        path: str,
        body: dict | str | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[int, dict[str, str], bytes]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        req_headers = dict(headers or {})
        raw_body: bytes | None = None
        if isinstance(body, dict):
            raw_body = json.dumps(body).encode("utf-8")
            req_headers.setdefault("Content-Type", "application/json")
        elif isinstance(body, str):
            raw_body = body.encode("utf-8")
        conn.request(method, path, body=raw_body, headers=req_headers)
        resp = conn.getresponse()
        resp_bytes = resp.read()
        resp_headers = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, resp_headers, resp_bytes

    def test_serves_spa_index_and_static_assets(self) -> None:
        status, headers, body = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn("text/html", headers.get("content-type", ""))
        self.assertIn(b"Quick Note", body)

        status_js, headers_js, _ = self._request("GET", "/static/app.js")
        self.assertEqual(status_js, 200)
        self.assertIn("javascript", headers_js.get("content-type", ""))

        status_css, headers_css, _ = self._request("GET", "/static/styles.css")
        self.assertEqual(status_css, 200)
        self.assertIn("text/css", headers_css.get("content-type", ""))

    def test_static_path_traversal_is_blocked(self) -> None:
        status, _, _ = self._request("GET", "/static/../app.py")
        self.assertEqual(status, 403)

    def test_create_list_update_search_and_delete_note(self) -> None:
        # Initially empty
        status, _, body = self._request("GET", "/api/notes")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), {"notes": [], "count": 0})

        # Create a note
        status, _, body = self._request(
            "POST",
            "/api/notes",
            {"title": "Sprint Ideas", "content": "Add SQLite persistence", "color": "sage"},
        )
        self.assertEqual(status, 201)
        created = json.loads(body)["note"]
        self.assertEqual(created["title"], "Sprint Ideas")
        self.assertEqual(created["content"], "Add SQLite persistence")
        self.assertEqual(created["color"], "sage")
        self.assertFalse(created["pinned"])

        # Verify persisted directly in SQLite
        stored = db.get_note(self.db_path, created["id"])
        self.assertIsNotNone(stored)
        assert stored is not None
        self.assertEqual(stored["content"], "Add SQLite persistence")

        # Create a second pinned note
        status, _, body = self._request(
            "POST",
            "/api/notes",
            {"title": "Pinned Task", "content": "Review API response codes", "pinned": True},
        )
        self.assertEqual(status, 201)
        pinned_note = json.loads(body)["note"]
        self.assertTrue(pinned_note["pinned"])

        # List returns pinned note first
        status, _, body = self._request("GET", "/api/notes")
        self.assertEqual(status, 200)
        notes = json.loads(body)["notes"]
        self.assertEqual(len(notes), 2)
        self.assertEqual(notes[0]["id"], pinned_note["id"])

        # Search query filters notes
        status, _, body = self._request("GET", "/api/notes?q=SQLite")
        self.assertEqual(status, 200)
        filtered = json.loads(body)["notes"]
        self.assertEqual(len(filtered), 1)
        self.assertEqual(filtered[0]["id"], created["id"])

        # Update note
        status, _, body = self._request(
            "PATCH",
            f"/api/notes/{created['id']}",
            {"content": "Updated SQLite persistence", "pinned": True},
        )
        self.assertEqual(status, 200)
        updated = json.loads(body)["note"]
        self.assertEqual(updated["content"], "Updated SQLite persistence")
        self.assertTrue(updated["pinned"])

        # Delete note
        status, _, body = self._request("DELETE", f"/api/notes/{created['id']}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["deleted_id"], created["id"])
        self.assertIsNone(db.get_note(self.db_path, created["id"]))

    def test_validation_and_error_responses(self) -> None:
        # Empty content rejected
        status, _, body = self._request("POST", "/api/notes", {"title": "Empty", "content": "   "})
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(body))

        # Invalid JSON rejected
        status, _, _ = self._request(
            "POST",
            "/api/notes",
            "{not valid json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(status, 400)

        # Missing note returns 404
        status, _, _ = self._request("PATCH", "/api/notes/9999", {"content": "Nope"})
        self.assertEqual(status, 404)

        status, _, _ = self._request("DELETE", "/api/notes/9999")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
