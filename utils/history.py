import fcntl
import json
import logging
from datetime import datetime
from pathlib import Path

from config import OUTPUT_DIR, HISTORY_FILE

logger = logging.getLogger(__name__)


def _load_history_raw() -> list[dict]:
    if not HISTORY_FILE.exists():
        return []
    try:
        data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []
    return data if isinstance(data, list) else []


def _read_history(limit: int = 20) -> list[dict]:
    history = []
    for item in _load_history_raw():
        if not isinstance(item, dict):
            continue
        filename = str(item.get("filename") or "").strip()
        if not filename:
            continue
        try:
            size_kb = float(item.get("size_kb") or 0)
        except (TypeError, ValueError):
            size_kb = 0.0
        history.append(
            {
                "operation": str(item.get("operation") or "未知操作"),
                "filename": filename,
                "created_at": str(item.get("created_at") or ""),
                "size_kb": size_kb,
                "available": (OUTPUT_DIR / filename).is_file(),
            }
        )
        if len(history) >= limit:
            break
    return history


def _append_history(operation: str, output_path: Path) -> None:
    """线程/进程安全的历史记录追加，使用 fcntl.flock 文件锁防止多 worker 竞态。"""
    try:
        new_item = {
            "operation": operation,
            "filename": output_path.name,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "size_kb": round(output_path.stat().st_size / 1024, 2),
        }

        # 以读写模式打开，获取排他锁，确保多进程下原子读-改-写
        with open(HISTORY_FILE, "a+", encoding="utf-8") as fh:
            fcntl.flock(fh, fcntl.LOCK_EX)
            try:
                fh.seek(0)
                content = fh.read().strip()
                try:
                    old = json.loads(content) if content else []
                    if not isinstance(old, list):
                        old = []
                except json.JSONDecodeError:
                    old = []

                dedup = [x for x in old if isinstance(x, dict) and x.get("filename") != output_path.name]
                final = [new_item] + dedup[:99]

                fh.seek(0)
                fh.truncate()
                fh.write(json.dumps(final, ensure_ascii=False, indent=2))
            finally:
                fcntl.flock(fh, fcntl.LOCK_UN)
    except Exception as ex:
        logger.warning("历史记录写入失败，已跳过：%s", ex, exc_info=True)
