"""GitHub REST 客户端（仅标准库 urllib，便于打包成 exe）。

包含：仓库 / 分支 / 标签 / 提交 / 文件内容 / 归档下载 / 设备流登录。
"""
from __future__ import annotations

import base64
import json
import os
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

from . import logger
from .constants import (
    DEFAULT_OAUTH_CLIENT_ID,
    GITHUB_API,
    GITHUB_OAUTH_CODES,
    GITHUB_OAUTH_TOKEN,
    OAUTH_SCOPE,
    USER_AGENT,
)


class GitHubError(Exception):
    """统一的 API 异常，status 为 0 表示网络层错误。"""

    def __init__(self, status: int, message: str, kind: str = "http", url: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.kind = kind
        self.url = url

    def __str__(self) -> str:
        return self.message


_STATUS_TEXT = {
    400: "请求参数有误",
    401: "令牌无效或已过期，请重新授权",
    403: "没有访问权限（或触发了频率限制）",
    404: "资源不存在，或当前账号无权访问",
    409: "仓库为空，暂无提交记录",
    422: "提交内容无法处理（可能是仓库为空或引用不存在）",
    429: "请求过于频繁，请稍后再试",
    500: "GitHub 服务器内部错误",
    502: "GitHub 网关错误",
    503: "GitHub 服务暂时不可用",
}


class _AuthStripRedirect(urllib.request.HTTPRedirectHandler):
    """跨域重定向时移除 Authorization，避免令牌被带到第三方域名。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        new_request = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_request is not None:
            old_host = urllib.parse.urlsplit(req.full_url).netloc
            new_host = urllib.parse.urlsplit(newurl).netloc
            if old_host != new_host:
                new_request.remove_header("Authorization")
        return new_request


def _parse_github_time(value: str):
    if not value:
        return None
    try:
        return time.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return None


def _network_message(reason) -> str:
    text = str(reason)
    if "CERTIFICATE_VERIFY_FAILED" in text or "certificate verify failed" in text.lower():
        return ("HTTPS 证书校验失败（常见于公司代理、抓包或加速软件）。"
                "可在「设置中心 → 网络」开启「跳过 HTTPS 证书校验」后重试。")
    return "网络连接失败：{}".format(reason)


class GitHubClient:
    def __init__(self, token: str = "", proxy: str = "", insecure: bool = False) -> None:
        self.token = (token or "").strip()
        self.proxy = (proxy or "").strip()
        self.insecure = bool(insecure)
        self.user = None
        self.rate_limit_remaining = None
        self.rate_limit_reset = None

    # ------------------------------------------------------------------ HTTP
    def _opener(self):
        handlers = [_AuthStripRedirect()]
        if self.proxy:
            handlers.append(urllib.request.ProxyHandler({"http": self.proxy, "https": self.proxy}))
        else:
            handlers.append(urllib.request.ProxyHandler())
        if self.insecure:
            context = ssl._create_unverified_context()
        else:
            context = ssl.create_default_context()
        handlers.append(urllib.request.HTTPSHandler(context=context))
        return urllib.request.build_opener(*handlers)

    def _headers(self, extra=None) -> dict:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        }
        if self.token:
            headers["Authorization"] = "Bearer {}".format(self.token)
        if extra:
            headers.update(extra)
        return headers

    def _raw_request(self, url: str, method: str = "GET", params=None, data: bytes = None,
                     headers=None, timeout: int = 30):
        if params:
            separator = "&" if urllib.parse.urlsplit(url).query else "?"
            url = url + separator + urllib.parse.urlencode(params)
        request = urllib.request.Request(url, data=data, headers=self._headers(headers), method=method)
        response = self._opener().open(request, timeout=timeout)
        self._remember_limits(response.headers)
        return response

    def _remember_limits(self, headers) -> None:
        try:
            remaining = headers.get("X-RateLimit-Remaining")
            reset = headers.get("X-RateLimit-Reset")
            if remaining is not None:
                self.rate_limit_remaining = int(remaining)
            if reset is not None:
                self.rate_limit_reset = int(reset)
        except (TypeError, ValueError):
            pass

    def request(self, path: str, method: str = "GET", params=None, json_body=None, retries: int = 2):
        url = path if path.startswith("http") else GITHUB_API + path
        body = None
        headers = {}
        if json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        attempt = 0
        while True:
            attempt += 1
            try:
                response = self._raw_request(url, method=method, params=params, data=body, headers=headers)
                with response:
                    payload = response.read()
                if not payload:
                    return None
                return json.loads(payload.decode("utf-8"))
            except urllib.error.HTTPError as exc:
                detail = self._error_detail(exc)
                if exc.code == 403 and self.rate_limit_remaining == 0:
                    when = ""
                    if self.rate_limit_reset:
                        when = "，约 {}".format(time.strftime("%H:%M:%S", time.localtime(self.rate_limit_reset)))
                    raise GitHubError(403, "接口频率已用尽{0}，请稍后重试或配置令牌".format(when),
                                     kind="rate_limit", url=url)
                message = detail or _STATUS_TEXT.get(exc.code, "请求失败（HTTP {}）".format(exc.code))
                if exc.code == 401:
                    message = _STATUS_TEXT[401]
                raise GitHubError(exc.code, message, url=url)
            except (urllib.error.URLError, socket.timeout, ssl.SSLError, OSError) as exc:
                reason = getattr(exc, "reason", exc)
                if attempt <= retries and method == "GET":
                    time.sleep(1.2 * attempt)
                    continue
                raise GitHubError(0, _network_message(reason), kind="network", url=url)

    @staticmethod
    def _error_detail(exc) -> str:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
        except Exception:
            return ""
        if isinstance(payload, dict):
            message = payload.get("message") or ""
            errors = payload.get("errors")
            if errors:
                parts = []
                for item in errors:
                    if isinstance(item, dict):
                        parts.append(item.get("message") or item.get("code") or "")
                    else:
                        parts.append(str(item))
                joined = "；".join(part for part in parts if part)
                if joined:
                    message = "{}（{}）".format(message, joined) if message else joined
            return message
        return ""

    def _paged(self, path: str, params: dict, per_page: int = 50, page: int = 1):
        query = dict(params or {})
        query.update({"per_page": max(1, min(100, per_page)), "page": max(1, page)})
        url = path if path.startswith("http") else GITHUB_API + path
        try:
            response = self._raw_request(url, params=query)
        except urllib.error.HTTPError as exc:
            detail = self._error_detail(exc)
            message = detail or _STATUS_TEXT.get(exc.code, "请求失败（HTTP {}）".format(exc.code))
            if exc.code == 401:
                message = _STATUS_TEXT[401]
            raise GitHubError(exc.code, message, url=url)
        except (urllib.error.URLError, socket.timeout, ssl.SSLError, OSError) as exc:
            raise GitHubError(0, _network_message(getattr(exc, "reason", exc)),
                              kind="network", url=url)
        with response:
            payload = response.read()
            has_next = 'rel="next"' in (response.headers.get("Link") or "")
        items = json.loads(payload.decode("utf-8")) if payload else []
        return items if isinstance(items, list) else [], has_next

    # --------------------------------------------------------------- 账号
    def fetch_user(self) -> dict:
        user = self.request("/user") or {}
        self.user = user
        return user

    def validate(self) -> dict:
        user = self.fetch_user()
        if not user.get("login"):
            raise GitHubError(401, "无法获取账号信息，请检查令牌")
        return user

    # --------------------------------------------------------------- 仓库
    def list_repos(self, page: int = 1, per_page: int = 30, sort: str = "updated",
                   scope: str = "all", query: str = "") -> dict:
        if scope == "starred":
            items, has_next = self._paged("/user/starred", {"sort": "created", "direction": "desc"},
                                          per_page=per_page, page=page)
            return {"items": items, "has_next": has_next, "page": page}
        if scope == "public":
            params = {"affiliation": "owner", "visibility": "public", "sort": sort, "direction": "desc"}
        elif scope == "private":
            params = {"affiliation": "owner,collaborator,organization_member",
                      "visibility": "private", "sort": sort, "direction": "desc"}
        else:
            params = {"affiliation": "owner,collaborator,organization_member",
                      "sort": sort, "direction": "desc"}
        if query:
            login = self.user.get("login") if self.user else ""
            q = "{} user:{}".format(query, login) if login else query
            items, has_next, total = self._search(q, page, per_page)
            return {"items": items, "has_next": has_next, "page": page, "total": total}
        items, has_next = self._paged("/user/repos", params, per_page=per_page, page=page)
        return {"items": items, "has_next": has_next, "page": page}

    def _search(self, query: str, page: int, per_page: int):
        params = {"q": query, "per_page": max(1, min(100, per_page)), "page": max(1, page)}
        url = GITHUB_API + "/search/repositories"
        try:
            response = self._raw_request(url, params=params)
        except urllib.error.HTTPError as exc:
            detail = self._error_detail(exc)
            message = detail or _STATUS_TEXT.get(exc.code, "搜索失败（HTTP {}）".format(exc.code))
            if exc.code == 422:
                message = "搜索条件无效，请检查关键字"
            raise GitHubError(exc.code, message, url=url)
        except (urllib.error.URLError, socket.timeout, OSError) as exc:
            raise GitHubError(0, _network_message(getattr(exc, "reason", exc)), kind="network", url=url)
        with response:
            payload = json.loads(response.read().decode("utf-8"))
            has_next = 'rel="next"' in (response.headers.get("Link") or "")
        return payload.get("items", []), has_next, payload.get("total_count", 0)

    def get_repo(self, owner: str, repo: str) -> dict:
        return self.request("/repos/{}/{}".format(owner, repo)) or {}

    def list_branches(self, owner: str, repo: str, per_page: int = 100) -> list:
        items, _ = self._paged("/repos/{}/{}/branches".format(owner, repo), {}, per_page=per_page)
        return items

    def list_tags(self, owner: str, repo: str, per_page: int = 100) -> list:
        items, _ = self._paged("/repos/{}/{}/tags".format(owner, repo), {}, per_page=per_page)
        return items

    def list_commits(self, owner: str, repo: str, ref: str = "", page: int = 1,
                     per_page: int = 30) -> dict:
        params = {"per_page": per_page, "page": page}
        if ref:
            params["sha"] = ref
        items, has_next = self._paged("/repos/{}/{}/commits".format(owner, repo), params,
                                      per_page=per_page, page=page)
        return {"items": items, "has_next": has_next, "page": page}

    def get_commit(self, owner: str, repo: str, sha: str) -> dict:
        return self.request("/repos/{}/{}/commits/{}".format(owner, repo, sha)) or {}

    def commit_files(self, owner: str, repo: str, sha: str) -> list:
        commit = self.get_commit(owner, repo, sha)
        return commit.get("files", []) or []

    # --------------------------------------------------------------- 文件
    def list_contents(self, owner: str, repo: str, path: str = "", ref: str = "") -> list:
        params = {}
        if ref:
            params["ref"] = ref
        path = (path or "").strip("/")
        data = self.request("/repos/{}/{}/contents/{}".format(owner, repo, path), params=params)
        if isinstance(data, dict):
            return [data]
        return data or []

    def get_file_text(self, owner: str, repo: str, path: str, ref: str = "") -> str:
        params = {"ref": ref} if ref else None
        data = self.request("/repos/{}/{}/contents/{}".format(owner, repo, path), params=params) or {}
        if isinstance(data, list):
            raise GitHubError(400, "该路径是目录，无法预览")
        content = data.get("content") or ""
        encoding = data.get("encoding")
        if encoding == "base64" and content:
            raw = base64.b64decode(content)
        elif not content and data.get("size"):
            raise GitHubError(400, "文件较大（{} 字节），GitHub 不支持在线预览，下载后可本地查看".format(
                data.get("size")))
        else:
            raw = content.encode("utf-8")
        for codec in ("utf-8", "gbk", "latin-1"):
            try:
                return raw.decode(codec)
            except UnicodeDecodeError:
                continue
        return "（二进制文件，无法以文本方式预览）"

    # --------------------------------------------------------------- 版本
    def download_zipball(self, owner: str, repo: str, ref: str, target_path: str,
                         progress=None, cancel_event=None) -> str:
        """下载仓库指定版本的 ZIP 归档。progress(percent, done, total)。"""
        url = "{}/repos/{}/{}/zipball/{}".format(GITHUB_API, owner, repo, urllib.parse.quote(ref or ""))
        try:
            response = self._raw_request(url, timeout=90)
        except urllib.error.HTTPError as exc:
            detail = self._error_detail(exc)
            raise GitHubError(exc.code, detail or _STATUS_TEXT.get(exc.code, "下载失败"))
        except (urllib.error.URLError, socket.timeout, OSError) as exc:
            raise GitHubError(0, _network_message(getattr(exc, "reason", exc)), kind="network")
        total = int(response.headers.get("Content-Length") or 0)
        done = 0
        tmp_path = target_path + ".part"
        try:
            with response, open(tmp_path, "wb") as handle:
                while True:
                    if cancel_event is not None and cancel_event.is_set():
                        raise GitHubError(0, "已取消下载", kind="cancel")
                    chunk = response.read(128 * 1024)
                    if not chunk:
                        break
                    handle.write(chunk)
                    done += len(chunk)
                    if progress:
                        percent = int(done * 100 / total) if total else 0
                        progress(percent, done, total)
            os.replace(tmp_path, target_path)
            return target_path
        except Exception:
            try:
                if os.path.exists(tmp_path):
                    os.remove(tmp_path)
            except OSError:
                pass
            raise

    def rollback_branch(self, owner: str, repo: str, branch: str, sha: str, force: bool = True) -> dict:
        """把远程分支指针移动到指定提交（远程版本回退）。"""
        logger.info("远程回退 {}/{} {} -> {}".format(owner, repo, branch, sha))
        return self.request(
            "/repos/{}/{}/git/refs/heads/{}".format(owner, repo, urllib.parse.quote(branch)),
            method="PATCH", json_body={"sha": sha, "force": force},
        ) or {}

    def create_branch_ref(self, owner: str, repo: str, branch: str, sha: str) -> dict:
        return self.request(
            "/repos/{}/{}/git/refs".format(owner, repo), method="POST",
            json_body={"ref": "refs/heads/{}".format(branch), "sha": sha},
        ) or {}

    def delete_branch(self, owner: str, repo: str, branch: str) -> None:
        self.request("/repos/{}/{}/git/refs/heads/{}".format(
            owner, repo, urllib.parse.quote(branch)), method="DELETE")

    # --------------------------------------------------------------- 设备流
    @staticmethod
    def start_device_flow(client_id: str, scope: str = OAUTH_SCOPE) -> dict:
        client_id = (client_id or DEFAULT_OAUTH_CLIENT_ID).strip()
        if not client_id:
            raise GitHubError(0, "未配置 OAuth App Client ID，请到设置中心填写，或改用访问令牌登录")
        body = urllib.parse.urlencode({"client_id": client_id, "scope": scope}).encode("utf-8")
        request = urllib.request.Request(
            GITHUB_OAUTH_CODES, data=body,
            headers={"Accept": "application/json", "User-Agent": USER_AGENT,
                     "Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raise GitHubError(exc.code, "设备码申请失败：HTTP {}".format(exc.code))
        except (urllib.error.URLError, socket.timeout, OSError) as exc:
            raise GitHubError(0, _network_message(getattr(exc, "reason", exc)), kind="network")
        if "error" in payload:
            raise GitHubError(0, payload.get("error_description") or payload["error"])
        return payload

    @staticmethod
    def poll_device_flow(client_id: str, device_code: str) -> dict:
        body = urllib.parse.urlencode({
            "client_id": client_id,
            "device_code": device_code,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        }).encode("utf-8")
        request = urllib.request.Request(
            GITHUB_OAUTH_TOKEN, data=body,
            headers={"Accept": "application/json", "User-Agent": USER_AGENT,
                     "Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return {"error": "http_error", "error_description": "HTTP {}".format(exc.code)}
        except (urllib.error.URLError, socket.timeout, OSError) as exc:
            return {"error": "network", "error_description": str(getattr(exc, "reason", exc))}
