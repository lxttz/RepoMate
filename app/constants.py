"""全局常量与应用目录。"""
from __future__ import annotations

import os
import sys

APP_NAME_CN = "码仓管家"
APP_NAME_EN = "RepoMate"
APP_TITLE = "{} · {}".format(APP_NAME_CN, APP_NAME_EN)
APP_VERSION = "1.0.0"
APP_SLOGAN = "一站式 GitHub 仓库管理桌面工具"

GITHUB_API = "https://api.github.com"
GITHUB_WEB = "https://github.com"
GITHUB_OAUTH_CODES = "https://github.com/login/device/code"
GITHUB_OAUTH_TOKEN = "https://github.com/login/oauth/access_token"

USER_AGENT = "{}/{}".format(APP_NAME_EN, APP_VERSION)
# 只申请最小必要权限：读写仓库内容、读取用户信息
OAUTH_SCOPE = "repo read:user"
# 若在设置中心留空，则使用内置的公开客户端 ID（设备流专用，无需 client secret）
DEFAULT_OAUTH_CLIENT_ID = ""


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> str:
    """源码运行时的项目根目录 / exe 运行时的 exe 所在目录。"""
    if is_frozen():
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def resource_path(*parts) -> str:
    """兼容 PyInstaller 的资源路径。"""
    base = getattr(sys, "_MEIPASS", None) or app_root()
    return os.path.join(base, *parts)


def data_dir() -> str:
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    path = os.path.join(base, APP_NAME_EN)
    os.makedirs(path, exist_ok=True)
    return path


def logs_dir() -> str:
    path = os.path.join(data_dir(), "logs")
    os.makedirs(path, exist_ok=True)
    return path


def config_file() -> str:
    return os.path.join(data_dir(), "config.json")


def icon_file(name="repomate.png") -> str:
    return resource_path("assets", name)


def default_clone_dir() -> str:
    home = os.path.expanduser("~")
    for name in ("Documents", "文档"):
        candidate = os.path.join(home, name)
        if os.path.isdir(candidate):
            return os.path.join(candidate, "GitHub")
    return os.path.join(home, "GitHub")


def default_download_dir() -> str:
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    return os.path.join(downloads if os.path.isdir(downloads) else default_clone_dir(), "RepoMate")
