# Quick Note Application

A lightweight single-page application (SPA) built with vanilla HTML/CSS/JavaScript on the frontend and a Python standard-library HTTP server + SQLite database on the backend.

## Architecture & Request–Response Flow

1. **Frontend (`static/index.html`, `static/styles.css`, `static/app.js`)**
   - Renders the note composer and saved notes gallery on a single page without page reloads.
   - Uses `fetch()` to send JSON requests (`GET`, `POST`, `PATCH`, `DELETE`) to `/api/notes`.
   - Updates the DOM immediately from the backend response and shows connection/sync feedback.

2. **Backend (`app.py`)**
   - `ThreadingHTTPServer` serving static files at `/` and `/static/*`.
   - JSON REST endpoints:
     - `GET /api/health` — backend health check
     - `GET /api/notes` (optional `?q=` search query) — list stored notes
     - `POST /api/notes` — validate and store a new note (`201 Created`)
     - `PATCH /api/notes/<id>` — update title, content, color, or pinned state
     - `DELETE /api/notes/<id>` — delete a note from the database

3. **Database (`db.py`, `notes.db`)**
   - Uses Python's built-in `sqlite3` module.
   - Automatically initializes the `notes` table on startup.

## Running the App

No external Python packages are required (Python 3.10+ standard library only).

```bash
python app.py
```

Then open `http://127.0.0.1:8000` in your browser.

Optional flags / environment variables:
- `--host` / `HOST` (default: `127.0.0.1`)
- `--port` / `PORT` (default: `8000`)
- `--db` / `DB_PATH` (default: `./notes.db`)

## Running Tests

```bash
python -m unittest discover -s tests -v
```
