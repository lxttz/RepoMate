"""下载与解压服务：ZIP 归档下载（无需 git）、git clone、仓库地址解析。"""
from __future__ import annotations

import os
import re
import threading
import zipfile

from . import logger
from .api import GitHubError
from .constants import GITHUB_WEB

_REPO_RE = re.compile(r"^(?:https?://|git@)([^/:]+)[/:]([^/]+)/([^/#?]+?)(?:\.git)?/?$", re.I)
_OWNER_REPO_RE = re.compile(r"^([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def parse_repo_reference(text: str):
    """解析 https / ssh / owner/repo 形式的仓库地址，返回 (owner, repo)。

    无法识别时抛出 ValueError。
    """
    value = (text or "").strip()
    if not value:
        raise ValueError("请填写仓库地址")
    value = value.split("#", 1)[0].split("?", 1)[0]
    match = _REPO_RE.match(value)
    if match:
        host, owner, repo = match.groups()
        if host.lower() in ("github.com", "www.github.com"):
            return owner, repo
    match = _OWNER_REPO_RE.match(value)
    if match:
        return match.group(1), match.group(2)
    raise ValueError("无法识别的仓库地址：{}".format(text))


def web_url(owner: str, repo: str) -> str:
    return "{}/{}".format(GITHUB_WEB, owner) if not repo else "{}/{}/{}".format(GITHUB_WEB, owner, repo)


def clone_url(owner: str, repo: str) -> str:
    return "{}/{}/{}.git".format(GITHUB_WEB, owner, repo)


def safe_name(text: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "-", (text or "").strip())
    return cleaned.strip("-.") or "repo"


def unique_dir(parent: str, name: str) -> str:
    candidate = os.path.join(parent, name)
    if not os.path.exists(candidate):
        return candidate
    index = 2
    while True:
        candidate = os.path.join(parent, "{} ({})".format(name, index))
        if not os.path.exists(candidate):
            return candidate
        index += 1


def short_ref(ref: str) -> str:
    ref = (ref or "").strip()
    if not ref:
        return "default"
    if re.fullmatch(r"[0-9a-f]{7,40}", ref):
        return ref[:7]
    return safe_name(ref)


def extract_zip(zip_path: str, dest_parent: str, folder_name: str, progress=None,
                cancel_event: threading.Event = None) -> str:
    """解压 GitHub 归档，去掉自带的顶层目录，落到 dest_parent/folder_name。"""
    target = unique_dir(dest_parent, folder_name)
    os.makedirs(target, exist_ok=True)
    with zipfile.ZipFile(zip_path) as archive:
        members = archive.infolist()
        total = len(members) or 1
        prefix = ""
        if members:
            first = members[0].filename
            prefix = first.split("/", 1)[0] + "/" if "/" in first else ""
        for index, member in enumerate(members):
            if cancel_event is not None and cancel_event.is_set():
                raise GitHubError(0, "已取消解压", kind="cancel")
            name = member.filename
            if prefix and name.startswith(prefix):
                name = name[len(prefix):]
            name = name.rstrip("/")
            if not name:
                continue
            destination = os.path.join(target, name.replace("/", os.sep))
            if member.is_dir():
                os.makedirs(destination, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(destination), exist_ok=True)
                with archive.open(member) as src, open(destination, "wb") as dst:
                    while True:
                        chunk = src.read(256 * 1024)
                        if not chunk:
                            break
                        dst.write(chunk)
            if progress and index % 5 == 0:
                progress(int((index + 1) * 100 / total), index + 1, total)
    if progress:
        progress(100, total, total)
    logger.info("解压完成：{}".format(target))
    return target


class DownloadService:
    """把「下载/克隆」的完整流程封装起来，方便 UI 在后台线程调用。"""

    def __init__(self, api, git) -> None:
        self.api = api
        self.git = git

    def download_archive(self, owner: str, repo: str, ref: str, parent: str, folder_name: str,
                         progress=None, on_line=None, cancel_event=None) -> str:
        os.makedirs(parent, exist_ok=True)
        archive_path = os.path.join(parent, "{}.zip".format(safe_name(folder_name)))
        if on_line:
            on_line("正在从 GitHub 下载版本归档：{} @ {}".format(repo, ref or "默认分支"))
        self.api.download_zipball(owner, repo, ref, archive_path, progress=progress,
                                  cancel_event=cancel_event)
        size_mb = os.path.getsize(archive_path) / 1024 / 1024
        if on_line:
            on_line("下载完成，共 {:.1f} MB，正在解压…".format(size_mb))
        target = extract_zip(archive_path, parent, folder_name, progress=progress,
                             cancel_event=cancel_event)
        try:
            os.remove(archive_path)
        except OSError:
            pass
        return target

    def clone(self, owner: str, repo: str, parent: str, branch: str = "", depth: int = 0,
              on_line=None, cancel_event=None) -> str:
        if not self.git or not self.git.available:
            raise GitHubError(0, "未检测到 Git，已改用 ZIP 归档方式下载", kind="no_git")
        os.makedirs(parent, exist_ok=True)
        target = os.path.join(parent, repo)
        if os.path.exists(target) and os.listdir(target):
            raise GitHubError(0, "目标目录已存在且不为空：{}".format(target), kind="exists")
        url = clone_url(owner, repo)
        result = self.git.clone(url, target, branch=branch, depth=depth, on_line=on_line)
        if not result.ok:
            raise GitHubError(0, "克隆失败：{}".format(result.text or "未知错误"))
        return target
