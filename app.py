"""HTTP server and JSON API for the Quick Note single-page application."""

from __future__ import annotations

import argparse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import os
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import db


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_DB_PATH = BASE_DIR / "notes.db"
MAX_BODY_BYTES = 256 * 1024  # 256 KB
MAX_TITLE_LENGTH = 200
MAX_CONTENT_LENGTH = 20000


class NoteAppHandler(BaseHTTPRequestHandler):
    """Request handler serving the SPA frontend and /api/notes JSON endpoints."""

    server_version = "QuickNoteHTTP/1.0"

    @property
    def db_path(self) -> Path:
        return self.server.db_path  # type: ignore[attr-defined]

    @property
    def static_dir(self) -> Path:
        return self.server.static_dir  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if getattr(self.server, "quiet", False):
            return
        super().log_message(format, *args)

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_error_json(self, status: HTTPStatus, message: str) -> None:
        self._send_json(status, {"error": message})

    def _read_json_body(self) -> tuple[dict[str, Any] | None, tuple[HTTPStatus, str] | None]:
        content_length_raw = self.headers.get("Content-Length")
        if content_length_raw is None:
            return None, (HTTPStatus.LENGTH_REQUIRED, "Content-Length header is required.")
        try:
            content_length = int(content_length_raw)
        except ValueError:
            return None, (HTTPStatus.BAD_REQUEST, "Invalid Content-Length header.")

        if content_length < 0 or content_length > MAX_BODY_BYTES:
            return None, (HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "Request body exceeds size limit.")

        raw_bytes = self.rfile.read(content_length)
        try:
            data = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, (HTTPStatus.BAD_REQUEST, "Request body must be valid UTF-8 JSON.")

        if not isinstance(data, dict):
            return None, (HTTPStatus.BAD_REQUEST, "JSON body must be an object.")

        return data, None

    def _serve_file(self, file_path: Path) -> None:
        resolved_root = self.static_dir.resolve()
        try:
            resolved_target = file_path.resolve()
            resolved_target.relative_to(resolved_root)
        except ValueError:
            self._send_error_json(HTTPStatus.FORBIDDEN, "Forbidden path.")
            return

        if not resolved_target.is_file():
            self._send_error_json(HTTPStatus.NOT_FOUND, "Resource not found.")
            return

        mime_type, _ = mimetypes.guess_type(str(resolved_target))
        if mime_type is None:
            mime_type = "application/octet-stream"
        if mime_type.startswith("text/") or mime_type == "application/javascript":
            mime_type = f"{mime_type}; charset=utf-8"

        data = resolved_target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _parse_note_id(self, path: str) -> int | None:
        prefix = "/api/notes/"
        if not path.startswith(prefix):
            return None
        raw_id = path[len(prefix) :].strip("/")
        if not raw_id.isdigit():
            return None
        note_id = int(raw_id)
        return note_id if note_id > 0 else None

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/" or path == "/index.html":
            self._serve_file(self.static_dir / "index.html")
            return

        if path.startswith("/static/"):
            rel_path = path[len("/static/") :]
            if not rel_path:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Resource not found.")
                return
            self._serve_file(self.static_dir / rel_path)
            return

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok"})
            return

        if path == "/api/notes":
            params = parse_qs(parsed.query)
            query = params.get("q", [""])[0]
            notes = db.list_notes(self.db_path, query=query)
            self._send_json(HTTPStatus.OK, {"notes": notes, "count": len(notes)})
            return

        note_id = self._parse_note_id(path)
        if note_id is not None:
            note = db.get_note(self.db_path, note_id)
            if note is None:
                self._send_error_json(HTTPStatus.NOT_FOUND, "Note not found.")
                return
            self._send_json(HTTPStatus.OK, {"note": note})
            return

        self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/notes":
            self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")
            return

        data, err = self._read_json_body()
        if err is not None:
            self._send_error_json(*err)
            return
        assert data is not None

        content = data.get("content")
        if not isinstance(content, str) or not content.strip():
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Note content cannot be empty.")
            return
        if len(content) > MAX_CONTENT_LENGTH:
            self._send_error_json(
                HTTPStatus.BAD_REQUEST,
                f"Note content cannot exceed {MAX_CONTENT_LENGTH} characters.",
            )
            return

        title = data.get("title", "")
        if not isinstance(title, str):
            self._send_error_json(HTTPStatus.BAD_REQUEST, "Title must be a string.")
            return
        if len(title) > MAX_TITLE_LENGTH:
            self._send_error_json(
                HTTPStatus.BAD_REQUEST,
                f"Title cannot exceed {MAX_TITLE_LENGTH} characters.",
            )
            return

        color = data.get("color", "default")
        if not isinstance(color, str) or color not in db.VALID_COLORS:
            color = "default"

        pinned = bool(data.get("pinned", False))
        note = db.create_note(self.db_path, content=content, title=title, color=color, pinned=pinned)
        self._send_json(HTTPStatus.CREATED, {"note": note, "message": "Note saved."})

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        note_id = self._parse_note_id(parsed.path)
        if note_id is None:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")
            return

        data, err = self._read_json_body()
        if err is not None:
            self._send_error_json(*err)
            return
        assert data is not None

        title: str | None = None
        if "title" in data:
            if not isinstance(data["title"], str):
                self._send_error_json(HTTPStatus.BAD_REQUEST, "Title must be a string.")
                return
            if len(data["title"]) > MAX_TITLE_LENGTH:
                self._send_error_json(
                    HTTPStatus.BAD_REQUEST,
                    f"Title cannot exceed {MAX_TITLE_LENGTH} characters.",
                )
                return
            title = data["title"]

        content: str | None = None
        if "content" in data:
            if not isinstance(data["content"], str) or not data["content"].strip():
                self._send_error_json(HTTPStatus.BAD_REQUEST, "Note content cannot be empty.")
                return
            if len(data["content"]) > MAX_CONTENT_LENGTH:
                self._send_error_json(
                    HTTPStatus.BAD_REQUEST,
                    f"Note content cannot exceed {MAX_CONTENT_LENGTH} characters.",
                )
                return
            content = data["content"]

        color: str | None = None
        if "color" in data:
            if not isinstance(data["color"], str) or data["color"] not in db.VALID_COLORS:
                self._send_error_json(HTTPStatus.BAD_REQUEST, "Invalid color option.")
                return
            color = data["color"]

        pinned: bool | None = None
        if "pinned" in data:
            if not isinstance(data["pinned"], bool):
                self._send_error_json(HTTPStatus.BAD_REQUEST, "Pinned must be a boolean.")
                return
            pinned = data["pinned"]

        updated = db.update_note(
            self.db_path,
            note_id,
            title=title,
            content=content,
            color=color,
            pinned=pinned,
        )
        if updated is None:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Note not found.")
            return

        self._send_json(HTTPStatus.OK, {"note": updated, "message": "Note updated."})

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        note_id = self._parse_note_id(parsed.path)
        if note_id is None:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Endpoint not found.")
            return

        deleted = db.delete_note(self.db_path, note_id)
        if not deleted:
            self._send_error_json(HTTPStatus.NOT_FOUND, "Note not found.")
            return

        self._send_json(HTTPStatus.OK, {"deleted_id": note_id, "message": "Note deleted."})


class QuickNoteServer(ThreadingHTTPServer):
    """Threaded HTTP server carrying database and static directory configuration."""

    def __init__(
        self,
        server_address: tuple[str, int],
        db_path: str | Path = DEFAULT_DB_PATH,
        static_dir: str | Path = STATIC_DIR,
        quiet: bool = False,
    ) -> None:
        self.db_path = Path(db_path)
        self.static_dir = Path(static_dir)
        self.quiet = quiet
        db.init_db(self.db_path)
        super().__init__(server_address, NoteAppHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Quick Note single-page application.")
    parser.add_argument("--host", default=os.environ.get("HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    parser.add_argument("--db", default=os.environ.get("DB_PATH", str(DEFAULT_DB_PATH)))
    args = parser.parse_args()

    server = QuickNoteServer((args.host, args.port), db_path=args.db)
    print(f"Quick Note server running at http://{args.host}:{args.port} (DB: {args.db})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Quick Note server.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
