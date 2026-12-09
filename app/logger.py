"""轻量日志：写入 %APPDATA%/RepoMate/logs/app.log，支持旋转与读取末尾。"""
from __future__ import annotations

import os
import threading
import time
import traceback

from .constants import logs_dir

_MAX_BYTES = 1024 * 1024
_lock = threading.Lock()


def log_path() -> str:
    return os.path.join(logs_dir(), "app.log")


def _rotate(path: str) -> None:
    try:
        if os.path.getsize(path) > _MAX_BYTES:
            backup = path + ".1"
            if os.path.exists(backup):
                os.remove(backup)
            os.replace(path, backup)
    except OSError:
        pass


def write(level: str, message: str) -> None:
    line = "{} [{}] {}\n".format(time.strftime("%Y-%m-%d %H:%M:%S"), level, message)
    with _lock:
        try:
            _rotate(log_path())
            with open(log_path(), "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError:
            return
    if level in ("ERROR", "WARN") and not os.environ.get("REPOMATE_QUIET"):
        try:
            print(line, end="")
        except Exception:
            pass


def info(message: str) -> None:
    write("INFO", message)


def warn(message: str) -> None:
    write("WARN", message)


def error(message: str, exc: BaseException = None) -> None:
    if exc is not None:
        message = "{}\n{}".format(message, "".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
    write("ERROR", message)


def tail(lines: int = 200) -> str:
    try:
        with open(log_path(), "r", encoding="utf-8", errors="replace") as handle:
            content = handle.readlines()
        return "".join(content[-lines:])
    except OSError:
        return "暂无日志"
