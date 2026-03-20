import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
OUTPUT_DIR = BASE_DIR / "outputs"
HISTORY_FILE = OUTPUT_DIR / "history.json"

# 跨进程清理协调：所有 worker 共享这个文件的 mtime 来判断上次清理时间
CLEANUP_MARKER_FILE = BASE_DIR / ".cleanup_marker"

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

MAX_CONTENT_LENGTH = 200 * 1024 * 1024  # 200MB

PDF_COMPRESS_LEVELS = {
    "high": "/prepress",
    "medium": "/ebook",
    "low": "/screen",
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"}

OCR_MAX_PAGES = 50  # OCR PDF 最大页数限制


def _env_int(name: str, default: int, min_value: int = 0) -> int:
    raw = str(os.environ.get(name, "")).strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return default
    return max(value, min_value)


CLEANUP_UPLOAD_MAX_AGE_HOURS = _env_int("CLEANUP_UPLOAD_MAX_AGE_HOURS", 2)
CLEANUP_OUTPUT_MAX_AGE_HOURS = _env_int("CLEANUP_OUTPUT_MAX_AGE_HOURS", 24)
CLEANUP_UPLOAD_KEEP_LATEST = _env_int("CLEANUP_UPLOAD_KEEP_LATEST", 5)
CLEANUP_OUTPUT_KEEP_LATEST = _env_int("CLEANUP_OUTPUT_KEEP_LATEST", 30)
CLEANUP_INTERVAL_SECONDS = _env_int("CLEANUP_INTERVAL_SECONDS", 120, min_value=10)
