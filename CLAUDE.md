# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**FileForge** is a Flask-based web application for document conversion and processing (Word/PDF/image manipulation, OCR). UI is in Chinese (zh-CN). No database — file-based history only.

## Development Commands

```bash
# Set up local environment
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run locally (http://127.0.0.1:8088)
python app.py

# Run with Docker (basic)
docker compose up -d --build

# Run with Docker + Nginx + HTTPS (production)
cp .env.example .env   # configure DOMAIN and EMAIL
./deploy/certbot/init-letsencrypt.sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

There is no test suite. Testing is done manually through the web interface.

## Architecture

### Module Structure

```
config.py                    # Global constants, env var parsing
utils/
  file_utils.py             # Upload saving, zip building, shutil.which wrapper
  cleanup.py                # Timed file cleanup (background thread + fcntl lock)
  history.py                # history.json read/write (fcntl for multi-process safety)
services/
  convert_service.py        # Word↔PDF (calls soffice via subprocess)
  pdf_service.py            # merge / split / compress / watermark / encrypt / decrypt / pages
  image_service.py          # image→PDF, format conversion, compression
  ocr_service.py            # Tesseract OCR, text extraction from PDF/Word
routes/
  convert.py                # All routes as a Flask Blueprint (bp)
app.py                      # App factory + blueprint registration (~20 lines)
```

### System Dependencies (required, installed in Docker)
- `soffice` (LibreOffice) — Word↔PDF conversion
- `gs` (Ghostscript) — PDF compression
- `tesseract` — OCR

Local development without these binaries will cause those specific features to fail with a clear error message.

### File Lifecycle
1. Upload → `uploads/` (UUID filename, max 200MB), cleaned up in `finally` block after each request
2. Process → temp files (e.g. `soffice_tmp_*/`, `ocr_tmp_*/`)
3. Output → `outputs/`
4. Auto-cleanup: background daemon thread runs every 120s, uses marker file mtime for cross-process timing and `fcntl.flock` so only one gunicorn worker executes at a time

### Frontend (`templates/index.html`, `static/style.css`)
Single-page app with tab navigation. No framework — vanilla JS. Features drag-and-drop upload, history table, favorites, search, and form loading state. All UI text is Chinese.

### Production Deployment
`docker-compose.prod.yml` adds `fileforge-nginx` and `fileforge-certbot` services. Nginx templates rendered at container start by `deploy/nginx/start-nginx.sh`.

## Environment Variables (`.env`)

| Variable | Purpose |
|----------|---------|
| `DOMAIN` | Domain name for HTTPS/Nginx |
| `EMAIL` | Email for Let's Encrypt |
| `TZ` | Timezone (default: Asia/Shanghai) |
| `CLEANUP_UPLOAD_MAX_AGE_HOURS` | Upload retention (default: 2) |
| `CLEANUP_OUTPUT_MAX_AGE_HOURS` | Output retention (default: 24) |
| `CLEANUP_UPLOAD_KEEP_LATEST` | Max uploads to keep (default: 5) |
| `CLEANUP_OUTPUT_KEEP_LATEST` | Max outputs to keep (default: 30) |
| `CLEANUP_INTERVAL_SECONDS` | Cleanup frequency (default: 120) |

## Key Design Decisions

- **No authentication** — intended for internal/trusted network use.
- **Max upload: 200MB** (`app.config["MAX_CONTENT_LENGTH"]`).
- **Gunicorn config** (`gunicorn.conf.py`): 2 workers × 4 threads, 300s timeout, `post_fork` hook starts cleanup scheduler.
- **Blueprint url_for** inside `routes/convert.py` must use `"convert.index"` prefix, not `"index"`.
- **Error messages** are in Chinese. Exceptions logged via `bp.logger`.
