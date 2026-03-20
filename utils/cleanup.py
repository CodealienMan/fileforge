"""
文件清理模块

设计要点：
1. 跨进程计时：用 CLEANUP_MARKER_FILE 的 mtime 记录全局上次清理时间，
   替代进程内字典，确保多个 gunicorn worker 共享同一个计时基准。

2. 互斥执行：用 fcntl.flock(LOCK_EX | LOCK_NB) 非阻塞排他锁，
   保证多个 worker 同时触发时只有一个真正执行清理，其他立即跳过。

3. 定时后台线程：start_cleanup_scheduler() 启动一个守护线程，
   每 CLEANUP_INTERVAL_SECONDS 触发一次，无需依赖用户请求。
   由 gunicorn 的 post_fork 钩子在每个 worker 中各启动一个。
"""

import fcntl
import logging
import shutil
import threading
import time
from pathlib import Path

from config import (
    BASE_DIR,
    CLEANUP_MARKER_FILE,
    CLEANUP_INTERVAL_SECONDS,
    CLEANUP_UPLOAD_MAX_AGE_HOURS,
    CLEANUP_UPLOAD_KEEP_LATEST,
    CLEANUP_OUTPUT_MAX_AGE_HOURS,
    CLEANUP_OUTPUT_KEEP_LATEST,
    HISTORY_FILE,
    OUTPUT_DIR,
    UPLOAD_DIR,
)

logger = logging.getLogger(__name__)

# 清理锁文件：用于 fcntl 跨进程互斥，与 marker 文件分开
_LOCK_FILE = BASE_DIR / ".cleanup_lock"

# 确保锁文件存在
_LOCK_FILE.touch(exist_ok=True)


def _is_cleanup_due() -> bool:
    """根据 marker 文件的 mtime 判断是否到了下次清理时间（跨进程共享状态）。"""
    try:
        last_ts = CLEANUP_MARKER_FILE.stat().st_mtime
    except FileNotFoundError:
        return True  # 从未清理过
    return (time.time() - last_ts) >= CLEANUP_INTERVAL_SECONDS


def _touch_marker() -> None:
    """更新 marker 文件 mtime，广播给所有 worker：清理刚刚完成。"""
    CLEANUP_MARKER_FILE.touch(exist_ok=True)


def _do_cleanup_folder(
    folder: Path,
    keep_latest: int,
    max_age_hours: int,
) -> None:
    """对单个目录执行文件清理。"""
    age_limit_enabled = max_age_hours > 0
    now_ts = time.time()

    def _safe_mtime(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except FileNotFoundError:
            return 0.0

    # 按修改时间降序（最新在前）
    candidates = [
        p for p in sorted(folder.glob("*"), key=_safe_mtime, reverse=True)
        if p.name not in {".gitkeep", HISTORY_FILE.name}
    ]

    deleted_count = 0
    for idx, p in enumerate(candidates):
        try:
            age_hours = (now_ts - p.stat().st_mtime) / 3600
        except FileNotFoundError:
            continue

        over_count = idx >= keep_latest
        over_age = age_limit_enabled and age_hours >= max_age_hours

        if not (over_count or over_age):
            continue

        try:
            if p.is_file():
                p.unlink(missing_ok=True)
                deleted_count += 1
            elif p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
                deleted_count += 1
        except Exception as ex:
            logger.warning("清理文件失败：%s — %s", p, ex)

    if deleted_count:
        logger.info("已清理 %s：删除 %d 项（保留最近 %d 个 / 超过 %dh 删除）",
                    folder.name, deleted_count, keep_latest, max_age_hours)


def run_cleanup(force: bool = False) -> None:
    """
    执行一次清理。
    - force=True：跳过时间间隔检查，立即执行（用于启动时）。
    - 使用 fcntl 非阻塞排他锁，多进程并发时只有一个执行，其他立即返回。
    """
    if not force and not _is_cleanup_due():
        return

    # 尝试获取非阻塞排他锁；获取失败说明另一个 worker 正在清理，直接返回
    try:
        lock_fd = open(_LOCK_FILE, "w")
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        # 另一个 worker 正在清理，跳过
        return
    except Exception as ex:
        logger.warning("获取清理锁失败：%s", ex)
        return

    try:
        # 二次检查（拿到锁后再确认是否仍需清理，避免刚刚被其他 worker 执行过）
        if not force and not _is_cleanup_due():
            return

        _do_cleanup_folder(UPLOAD_DIR, CLEANUP_UPLOAD_KEEP_LATEST, CLEANUP_UPLOAD_MAX_AGE_HOURS)
        _do_cleanup_folder(OUTPUT_DIR, CLEANUP_OUTPUT_KEEP_LATEST, CLEANUP_OUTPUT_MAX_AGE_HOURS)
        _touch_marker()

    except Exception as ex:
        logger.exception("清理过程中发生异常：%s", ex)
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        lock_fd.close()


# ─────────────────────────────────────────────
# 后台守护线程：独立于请求，定时触发清理
# ─────────────────────────────────────────────

_scheduler_started = threading.Event()


def start_cleanup_scheduler() -> None:
    """
    启动后台清理守护线程（每个进程只启动一次）。
    应在 gunicorn post_fork 钩子或开发模式启动时调用。

    线程特性：
    - daemon=True：随主进程退出，无需手动停止
    - 首次延迟 10s 再执行（避免 worker 刚启动时争抢锁）
    - 之后每 CLEANUP_INTERVAL_SECONDS 执行一次
    - 多 worker 场景下靠 fcntl 锁保证只有一个真正执行
    """
    if _scheduler_started.is_set():
        return  # 同一进程只启动一次
    _scheduler_started.set()

    def _loop():
        # 首次延迟，让 worker 完全就绪后再开始
        time.sleep(10)
        logger.info("清理调度器已启动（间隔 %ds）", CLEANUP_INTERVAL_SECONDS)
        while True:
            try:
                run_cleanup()
            except Exception as ex:
                logger.exception("调度器清理异常：%s", ex)
            time.sleep(CLEANUP_INTERVAL_SECONDS)

    t = threading.Thread(target=_loop, name="cleanup-scheduler", daemon=True)
    t.start()
