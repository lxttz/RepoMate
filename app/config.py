"""配置中心：JSON 持久化到 %APPDATA%/RepoMate/config.json。"""
from __future__ import annotations

import copy
import json
import os
import threading

from . import logger, secure
from .constants import APP_VERSION, config_file, default_clone_dir, default_download_dir

DEFAULTS = {
    "version": APP_VERSION,
    "auth_method": "token",
    "token_protected": "",
    "oauth_client_id": "",
    "last_user": "",
    "git_path": "",
    "clone_dir": default_clone_dir(),
    "download_dir": default_download_dir(),
    "last_local_path": "",
    "preferred_branch": "main",
    "proxy": "",
    "insecure_ssl": False,
    "confirm_before_push": True,
    "auto_fetch": False,
    "window_geometry": "1280x820",
    "last_page": "repos",
    "recent": [],
}


class Config:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data = copy.deepcopy(DEFAULTS)
        self.load()

    # ---------- 持久化 ----------
    def load(self) -> None:
        path = config_file()
        if not os.path.exists(path):
            return
        try:
            with open(path, "r", encoding="utf-8") as handle:
                stored = json.load(handle)
            if isinstance(stored, dict):
                self._data.update(stored)
        except Exception as exc:  # 配置损坏时使用默认值
            logger.error("读取配置失败，已回退到默认配置", exc)

    def save(self) -> None:
        path = config_file()
        tmp = path + ".tmp"
        with self._lock:
            self._data["version"] = APP_VERSION
            payload = json.dumps(self._data, ensure_ascii=False, indent=2)
            try:
                with open(tmp, "w", encoding="utf-8") as handle:
                    handle.write(payload)
                os.replace(tmp, path)
            except OSError as exc:
                logger.error("保存配置失败", exc)

    # ---------- 访问 ----------
    def get(self, key: str, default=None):
        return self._data.get(key, DEFAULTS.get(key, default))

    def set(self, key: str, value, save: bool = True) -> None:
        self._data[key] = value
        if save:
            self.save()

    def update(self, values: dict, save: bool = True) -> None:
        self._data.update(values)
        if save:
            self.save()

    def as_dict(self) -> dict:
        return dict(self._data)

    # ---------- 令牌 ----------
    @property
    def token(self) -> str:
        return secure.unprotect(self._data.get("token_protected", ""))

    @token.setter
    def token(self, value: str) -> None:
        self._data["token_protected"] = secure.protect((value or "").strip())
        self.save()

    @property
    def has_token(self) -> bool:
        return bool(self.token)

    def clear_token(self) -> None:
        self._data["token_protected"] = ""
        self.save()

    # ---------- 最近打开 ----------
    def add_recent(self, full_name: str, path: str = "") -> None:
        recent = [item for item in self._data.get("recent", []) if item.get("full_name") != full_name]
        recent.insert(0, {"full_name": full_name, "path": path})
        self._data["recent"] = recent[:20]
        self.save()
