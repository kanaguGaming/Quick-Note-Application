"""SQLite database layer for the Quick Note application."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sqlite3
from typing import Any


VALID_COLORS = frozenset({"default", "amber", "sage", "sky", "lavender", "rose"})

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT '',
    content TEXT NOT NULL,
    color TEXT NOT NULL DEFAULT 'default',
    pinned INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """Open a SQLite connection configured with row factory and foreign keys."""
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: str | Path) -> None:
    """Ensure the database file and notes table exist."""
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    with get_connection(db_path) as conn:
        conn.execute(SCHEMA_SQL)
        conn.commit()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "color": row["color"],
        "pinned": bool(row["pinned"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_notes(db_path: str | Path, query: str = "") -> list[dict[str, Any]]:
    """Return all notes ordered by pinned status and most recent update."""
    cleaned = query.strip()
    with get_connection(db_path) as conn:
        if cleaned:
            like = f"%{cleaned}%"
            rows = conn.execute(
                """
                SELECT id, title, content, color, pinned, created_at, updated_at
                FROM notes
                WHERE title LIKE ? OR content LIKE ?
                ORDER BY pinned DESC, updated_at DESC, id DESC
                """,
                (like, like),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, title, content, color, pinned, created_at, updated_at
                FROM notes
                ORDER BY pinned DESC, updated_at DESC, id DESC
                """
            ).fetchall()
    return [_row_to_dict(row) for row in rows]


def get_note(db_path: str | Path, note_id: int) -> dict[str, Any] | None:
    """Fetch a single note by ID, or None if not found."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, title, content, color, pinned, created_at, updated_at
            FROM notes
            WHERE id = ?
            """,
            (note_id,),
        ).fetchone()
    return _row_to_dict(row) if row else None


def create_note(
    db_path: str | Path,
    content: str,
    title: str = "",
    color: str = "default",
    pinned: bool = False,
) -> dict[str, Any]:
    """Insert a new note and return the stored record."""
    normalized_color = color if color in VALID_COLORS else "default"
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO notes (title, content, color, pinned, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (title.strip(), content.strip(), normalized_color, int(bool(pinned)), now, now),
        )
        conn.commit()
        note_id = cursor.lastrowid
    created = get_note(db_path, int(note_id))
    assert created is not None
    return created


def update_note(
    db_path: str | Path,
    note_id: int,
    *,
    title: str | None = None,
    content: str | None = None,
    color: str | None = None,
    pinned: bool | None = None,
) -> dict[str, Any] | None:
    """Update fields on an existing note and return it, or None if missing."""
    existing = get_note(db_path, note_id)
    if existing is None:
        return None

    new_title = existing["title"] if title is None else title.strip()
    new_content = existing["content"] if content is None else content.strip()
    new_color = existing["color"] if color is None else (color if color in VALID_COLORS else existing["color"])
    new_pinned = existing["pinned"] if pinned is None else bool(pinned)
    now = utc_now_iso()

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE notes
            SET title = ?, content = ?, color = ?, pinned = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_title, new_content, new_color, int(new_pinned), now, note_id),
        )
        conn.commit()
    return get_note(db_path, note_id)


def delete_note(db_path: str | Path, note_id: int) -> bool:
    """Delete a note by ID. Returns True if a row was removed."""
    with get_connection(db_path) as conn:
        cursor = conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
        conn.commit()
        return cursor.rowcount > 0
