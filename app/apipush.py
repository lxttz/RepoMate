"""通过 GitHub API 上传本地提交内容。

用途：当本机只能访问 ``api.github.com``、git 的 ``github.com`` 通道被代理或 DNS 拦截时，
用 Git Data API 把本地 HEAD 的内容直接写成远端提交，绕开 git 传输层。

注意：一次上传会把本地自上次同步以来的改动合并成远端的一个提交（不保留逐条提交历史）。
"""
from __future__ import annotations

import base64
import subprocess
import sys

from .api import GitHubError
from .gitengine import CREATE_NO_WINDOW

MAX_FILE_BYTES = 90 * 1024 * 1024


class ApiPushError(Exception):
    pass


def _git(repo_dir, args, binary=False, timeout=120):
    try:
        result = subprocess.run(
            ["git"] + list(args), cwd=repo_dir, capture_output=True, timeout=timeout,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )
    except OSError as exc:
        raise ApiPushError("无法执行 git：{}".format(exc))
    except subprocess.TimeoutExpired:
        raise ApiPushError("git 命令超时")
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", "replace").strip()
        raise ApiPushError(detail[:300] or "git 命令执行失败")
    return result.stdout if binary else result.stdout.decode("utf-8", "replace")


def head_files(repo_dir):
    """返回 HEAD 中的文件列表 [(mode, blob_sha, path)]。"""
    raw = _git(repo_dir, ["ls-tree", "-r", "-z", "HEAD"])
    items = []
    for chunk in raw.split("\0"):
        if not chunk.strip():
            continue
        meta, path = chunk.split("\t", 1)
        mode, kind, sha = meta.split()
        if kind == "blob":
            items.append((mode, sha, path))
    return items


def _blob_bytes(repo_dir, sha):
    return _git(repo_dir, ["cat-file", "blob", sha], binary=True)


def last_commit_message(repo_dir):
    try:
        return _git(repo_dir, ["log", "-1", "--pretty=%s"]).strip()
    except ApiPushError:
        return ""


def upload_head(client, owner, repo, branch, repo_dir, message, author=None, on_progress=None):
    """把 HEAD 内容上传为远端提交，返回统计信息。"""
    emit = on_progress or (lambda _text: None)

    head_sha = ""
    try:
        ref = client.request("/repos/{}/{}/git/ref/heads/{}".format(owner, repo, branch))
        head_sha = ref["object"]["sha"]
    except GitHubError as exc:
        if exc.status not in (404, 409):
            raise
        emit("远程分支 {} 还不存在，将创建首个提交".format(branch))

    base_tree = ""
    remote_blobs = {}
    if head_sha:
        commit = client.request("/repos/{}/{}/git/commits/{}".format(owner, repo, head_sha))
        base_tree = commit["tree"]["sha"]
        tree = client.request("/repos/{}/{}/git/trees/{}?recursive=1".format(
            owner, repo, base_tree))
        remote_blobs = {item["path"]: item["sha"] for item in tree.get("tree", [])
                        if item.get("type") == "blob"}

    files = head_files(repo_dir)
    if not files:
        raise ApiPushError("本地还没有提交内容，请先提交一次")

    emit("本地共 {} 个文件，开始比对差异".format(len(files)))
    entries = []
    local_paths = set()
    uploaded = 0
    for mode, sha, path in files:
        local_paths.add(path)
        if remote_blobs.get(path) == sha:
            continue
        content = _blob_bytes(repo_dir, sha)
        if len(content) > MAX_FILE_BYTES:
            raise ApiPushError("{} 超过 90 MB，GitHub 拒绝接收".format(path))
        blob = client.request("/repos/{}/{}/git/blobs".format(owner, repo), method="POST",
                              json_body={"content": base64.b64encode(content).decode("ascii"),
                                         "encoding": "base64"})
        entries.append({"path": path, "mode": mode, "type": "blob", "sha": blob["sha"]})
        uploaded += 1
        emit("已上传 {}".format(path))

    deleted = sorted(set(remote_blobs) - local_paths)
    for path in deleted:
        entries.append({"path": path, "mode": "100644", "type": "blob", "sha": None})

    if not entries:
        return {"changed": False, "commit": head_sha, "uploaded": 0, "deleted": 0}

    tree_body = {"tree": entries}
    if base_tree:
        tree_body["base_tree"] = base_tree
    tree = client.request("/repos/{}/{}/git/trees".format(owner, repo), method="POST",
                          json_body=tree_body)

    payload = {"message": message or "通过 RepoMate 上传",
               "tree": tree["sha"],
               "parents": [head_sha] if head_sha else []}
    if author:
        payload["author"] = author
        payload["committer"] = author
    commit = client.request("/repos/{}/{}/git/commits".format(owner, repo), method="POST",
                            json_body=payload)

    if head_sha:
        client.request("/repos/{}/{}/git/refs/heads/{}".format(owner, repo, branch),
                       method="PATCH", json_body={"sha": commit["sha"], "force": False})
    else:
        client.request("/repos/{}/{}/git/refs".format(owner, repo), method="POST",
                       json_body={"ref": "refs/heads/{}".format(branch), "sha": commit["sha"]})

    emit("远端提交完成：{}".format(commit["sha"][:8]))
    return {"changed": True, "commit": commit["sha"], "uploaded": uploaded,
            "deleted": len(deleted), "tree": tree["sha"]}


def aligned_tree(client, owner, repo, branch, repo_dir):
    """校验远端分支内容与本地 HEAD 是否一致（返回 (是否一致, 说明)）。"""
    try:
        ref = client.request("/repos/{}/{}/git/ref/heads/{}".format(owner, repo, branch))
        sha = ref["object"]["sha"]
        tree = client.request("/repos/{}/{}/git/trees/{}?recursive=1".format(owner, repo, sha))
    except GitHubError as exc:
        return False, str(exc)
    remote = {item["path"]: item["sha"] for item in tree.get("tree", [])
              if item.get("type") == "blob"}
    local = {path: sha for _mode, sha, path in head_files(repo_dir)}
    if remote == local:
        return True, "远端与本地 HEAD 一致"
    missing = sorted(set(local) - set(remote))[:3]
    return False, "仍有差异：{}".format(", ".join(missing) or "文件内容不同")
