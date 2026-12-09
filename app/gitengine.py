"""Git 命令行封装。

设计要点：
* 自动探测 git.exe，未安装时上层自动降级为 ZIP 归档方式；
* 令牌通过 ``-c http.extraheader`` 临时注入，不写入 remote 地址与配置文件；
* 统一隐藏子进程控制台窗口，输出统一 UTF-8 解码。
"""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import sys

from . import logger

CREATE_NO_WINDOW = 0x08000000

STATUS_LABEL = {
    "??": "未跟踪",
    "M ": ("已暂存", "修改"),
    " M": "已修改",
    "MM": "已修改/已暂存",
    "A ": "新增",
    "AM": "新增/已修改",
    "D ": "已删除",
    " D": "已删除",
    "R ": "重命名",
    "RM": "重命名/已修改",
    "UU": "冲突",
    "AA": "冲突",
    "DD": "冲突",
}


class GitResult:
    def __init__(self, code: int, out: str, err: str, args=None) -> None:
        self.code = code
        self.out = out
        self.err = err
        self.args = args or []

    @property
    def ok(self) -> bool:
        return self.code == 0

    @property
    def text(self) -> str:
        return (self.out + "\n" + self.err).strip()

    def __str__(self) -> str:
        return self.text


def find_git(configured: str = "") -> str:
    """返回可用的 git 路径，找不到返回空字符串。"""
    candidates = []
    if configured:
        candidates.append(configured)
    found = shutil.which("git")
    if found:
        candidates.append(found)
    for env_key in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(env_key)
        if base:
            candidates.append(os.path.join(base, "Git", "cmd", "git.exe"))
            candidates.append(os.path.join(base, "Git", "bin", "git.exe"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(os.path.join(local, "Programs", "Git", "cmd", "git.exe"))
    candidates.append(os.path.join(os.environ.get("SystemDrive", "C:") + "\\", "Program Files", "Git", "cmd", "git.exe"))
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return ""


def git_version(git_path: str) -> str:
    if not git_path:
        return ""
    try:
        result = subprocess.run([git_path, "--version"], capture_output=True,
                                creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                                timeout=15)
        return result.stdout.decode("utf-8", "replace").strip()
    except Exception:
        return ""


def _decode(raw: bytes) -> str:
    for codec in ("utf-8", "gbk"):
        try:
            return raw.decode(codec)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", "replace")


def safe_url(url: str) -> str:
    """去掉 URL 中可能存在的账号密码，用于界面展示。"""
    if not url:
        return ""
    return re.sub(r"//[^/@]+@", "//", url)


def looks_like_proxy_failure(text: str) -> bool:
    """判断 git 输出是否属于「代理连不上」这类网络错误（直连 GitHub 失败不算）。"""
    value = (text or "").lower()
    if ("proxy connect aborted" in value or "could not resolve proxy" in value
            or "proxy error" in value):
        return True
    match = re.search(r"failed to connect to (\S+) port", value)
    if match:
        host = match.group(1)
        if _is_github_host(host):
            return False
        return True
    return "couldn't connect to server" in value


def _is_github_host(host: str) -> bool:
    host = (host or "").lower().strip("[]")
    return host.endswith("github.com") or "githubusercontent" in host or "githubassets" in host


class GitEngine:
    def __init__(self, git_path: str = "", token: str = "", proxy: str = "") -> None:
        self.git_path = git_path or find_git()
        self.token = (token or "").strip()
        self.proxy = (proxy or "").strip()

    # ------------------------------------------------------------ 基础
    @property
    def available(self) -> bool:
        return bool(self.git_path and os.path.isfile(self.git_path))

    def _base_args(self) -> list:
        return [self.git_path, "-c", "core.quotepath=false", "-c", "i18n.logOutputEncoding=utf-8"]

    def _auth_args(self) -> list:
        if not self.token:
            return []
        credential = base64.b64encode("x-access-token:{}".format(self.token).encode("utf-8")).decode("ascii")
        return ["-c", "credential.helper=", "-c",
                "http.extraheader=AUTHORIZATION: basic {}".format(credential)]

    def _env(self) -> dict:
        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GCM_INTERACTIVE"] = "never"
        env["LANG"] = "en_US.UTF-8"
        env["GIT_PAGER"] = "cat"
        if self.proxy:
            env["HTTPS_PROXY"] = self.proxy
            env["HTTP_PROXY"] = self.proxy
        return env

    def run(self, args, cwd: str = "", auth: bool = False, timeout: int = 180,
            quiet: bool = False) -> GitResult:
        if not self.available:
            return GitResult(127, "", "未找到 git 可执行文件，请到设置中心配置 git 路径")
        command = self._base_args() + (self._auth_args() if auth else []) + list(args)
        try:
            completed = subprocess.run(
                command, cwd=cwd or None, env=self._env(), capture_output=True,
                creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
                timeout=timeout, stdin=subprocess.DEVNULL,
            )
            out, err = _decode(completed.stdout), _decode(completed.stderr)
            result = GitResult(completed.returncode, out, err, args)
            logger.info("git {} -> {} (cwd={})".format(" ".join(args), result.code, cwd or "-"))
            if not result.ok and not quiet:
                logger.warn(result.text[:2000])
            return result
        except subprocess.TimeoutExpired:
            return GitResult(-1, "", "git 命令执行超时（{} 秒）".format(timeout), args)
        except OSError as exc:
            return GitResult(127, "", "无法执行 git：{}".format(exc), args)

    def _proxy_args(self, bypass: bool = False) -> list:
        if bypass:
            return ["-c", "http.proxy=", "-c", "https.proxy="]
        if self.proxy:
            return ["-c", "http.proxy={}".format(self.proxy), "-c", "https.proxy={}".format(self.proxy)]
        return []

    def _stream_env(self, bypass_proxy: bool = False) -> dict:
        env = self._env()
        if bypass_proxy:
            for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy",
                        "all_proxy"):
                env.pop(key, None)
        return env

    def run_stream(self, args, cwd: str = "", auth: bool = False, on_line=None,
                   timeout: int = 1800) -> GitResult:
        """实时输出（用于 clone / push 进度）；代理不可用时自动直连重试一次。"""
        if not self.available:
            return GitResult(127, "", "未找到 git 可执行文件，请到设置中心配置 git 路径")
        command = (self._base_args() + self._proxy_args()
                   + (self._auth_args() if auth else []) + list(args))
        result = self._stream_once(command, cwd, self._stream_env(), timeout, on_line, args)
        if (not result.ok and not self.proxy and looks_like_proxy_failure(result.text)):
            if on_line:
                on_line("本机 Git 代理无法连接，正在尝试直连重试…")
            logger.warn("代理不可用，改为直连重试：{}".format(result.text[:200]))
            retry_command = (self._base_args() + self._proxy_args(bypass=True)
                             + (self._auth_args() if auth else []) + list(args))
            retry = self._stream_once(retry_command, cwd, self._stream_env(True), timeout,
                                      on_line, args)
            if retry.ok:
                return retry
            return GitResult(retry.code, "\n".join(filter(None, [result.out, retry.out])),
                             retry.err, args)
        return result

    def _stream_once(self, command, cwd: str, env: dict, timeout: int, on_line, args) -> GitResult:
        try:
            process = subprocess.Popen(
                command, cwd=cwd or None, env=env, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, bufsize=0,
                creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
            )
        except OSError as exc:
            return GitResult(127, "", "无法执行 git：{}".format(exc), args)
        lines = []
        buffer = b""
        try:
            while True:
                chunk = process.stdout.read(4096)
                if not chunk:
                    break
                buffer += chunk
                while True:
                    positions = [pos for pos in (buffer.find(b"\r"), buffer.find(b"\n")) if pos >= 0]
                    if not positions:
                        break
                    index = min(positions)
                    line = _decode(buffer[:index]).strip()
                    buffer = buffer[index + 1:]
                    if not line:
                        continue
                    lines.append(line)
                    if on_line:
                        on_line(line)
            if buffer.strip():
                line = _decode(buffer).strip()
                lines.append(line)
                if on_line:
                    on_line(line)
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            return GitResult(-1, "\n".join(lines), "git 命令执行超时", args)
        finally:
            try:
                process.stdout.close()
            except Exception:
                pass
        output = "\n".join(lines)
        logger.info("git {} -> {}".format(" ".join(args), process.returncode))
        return GitResult(process.returncode, output, "", args)

    # ------------------------------------------------------------ 仓库状态
    def is_repo(self, path: str) -> bool:
        if not path or not os.path.isdir(path):
            return False
        result = self.run(["rev-parse", "--is-inside-work-tree"], cwd=path, timeout=30, quiet=True)
        return result.ok and result.out.strip() == "true"

    def repo_root(self, path: str) -> str:
        result = self.run(["rev-parse", "--show-toplevel"], cwd=path, timeout=30)
        return result.out.strip() if result.ok else path

    def current_branch(self, path: str) -> str:
        result = self.run(["rev-parse", "--abbrev-ref", "HEAD"], cwd=path, timeout=30)
        branch = result.out.strip()
        return "" if branch == "HEAD" else branch

    def remotes(self, path: str) -> dict:
        result = self.run(["remote", "-v"], cwd=path, timeout=30)
        remotes = {}
        for line in result.out.splitlines():
            parts = line.split()
            if len(parts) >= 2:
                remotes.setdefault(parts[0], parts[1])
        return remotes

    def remote_url(self, path: str, name: str = "origin") -> str:
        result = self.run(["remote", "get-url", name], cwd=path, timeout=30, quiet=True)
        return result.out.strip() if result.ok else ""

    def set_remote(self, path: str, url: str, name: str = "origin") -> GitResult:
        if self.remote_url(path, name):
            return self.run(["remote", "set-url", name, url], cwd=path)
        return self.run(["remote", "add", name, url], cwd=path)

    def init(self, path: str, branch: str = "main") -> GitResult:
        os.makedirs(path, exist_ok=True)
        result = self.run(["init", "-b", branch], cwd=path, timeout=60)
        if not result.ok and "unknown option" in result.err.lower():
            self.run(["init"], cwd=path, timeout=60)
            result = self.run(["symbolic-ref", "HEAD", "refs/heads/{}".format(branch)], cwd=path, timeout=30)
        return result

    def status(self, path: str) -> list:
        result = self.run(["status", "--porcelain"], cwd=path, timeout=60)
        entries = []
        for line in result.out.splitlines():
            if len(line) < 4:
                continue
            code, rel = line[:2], line[3:]
            if " -> " in rel:
                rel = rel.split(" -> ", 1)[1]
            entries.append({"code": code, "path": rel, "label": STATUS_LABEL.get(code, code)})
        return entries

    def has_commits(self, path: str) -> bool:
        return self.run(["rev-parse", "--verify", "HEAD"], cwd=path, timeout=30, quiet=True).ok

    def config_value(self, path: str, key: str) -> str:
        result = self.run(["config", "--get", key], cwd=path, timeout=30, quiet=True)
        return result.out.strip() if result.ok else ""

    def global_config(self, key: str) -> str:
        result = self.run(["config", "--global", "--get", key], timeout=30, quiet=True)
        return result.out.strip() if result.ok else ""

    def unset_global_config(self, key: str) -> None:
        self.run(["config", "--global", "--unset-all", key], timeout=30, quiet=True)

    def has_upstream(self, path: str) -> bool:
        result = self.run(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"],
                          cwd=path, timeout=30, quiet=True)
        return result.ok and bool(result.out.strip())

    def set_upstream(self, path: str, branch: str) -> None:
        self.run(["branch", "--set-upstream-to=origin/{}".format(branch), branch],
                 cwd=path, timeout=30, quiet=True)

    def set_local_identity(self, path: str, name: str, email: str) -> None:
        """当前仓库缺少 user.name/user.email 时写入本地配置，避免首次提交失败。"""
        if name:
            self.run(["config", "user.name", name], cwd=path, timeout=30, quiet=True)
        if email:
            self.run(["config", "user.email", email], cwd=path, timeout=30, quiet=True)

    def ahead_behind(self, path: str) -> tuple:
        result = self.run(["rev-list", "--left-right", "--count", "@{u}...HEAD"], cwd=path,
                          timeout=30, quiet=True)
        if not result.ok:
            return (0, 0)
        parts = result.out.split()
        if len(parts) != 2:
            return (0, 0)
        return int(parts[0]), int(parts[1])

    # ------------------------------------------------------------ 操作
    def add_all(self, path: str) -> GitResult:
        return self.run(["add", "-A"], cwd=path, timeout=180)

    def commit(self, path: str, message: str, all_files: bool = True, author: str = "") -> GitResult:
        args = ["commit", "-m", message]
        if all_files:
            args.insert(1, "-a")
        if author:
            args += ["--author", author]
        return self.run(args, cwd=path, timeout=300)

    def push(self, path: str, branch: str = "", on_line=None) -> GitResult:
        branch = branch or self.current_branch(path)
        args = ["push", "-u", "origin", branch] if branch else ["push"]
        return self.run_stream(args, cwd=path, auth=True, on_line=on_line, timeout=900)

    def pull(self, path: str, on_line=None) -> GitResult:
        return self.run_stream(["pull", "--no-rebase", "--progress"], cwd=path, auth=True,
                              on_line=on_line, timeout=900)

    def fetch(self, path: str, on_line=None) -> GitResult:
        return self.run_stream(["fetch", "--all", "--prune", "--progress"], cwd=path, auth=True,
                              on_line=on_line, timeout=600)

    def clone(self, url: str, dest: str, branch: str = "", depth: int = 0, on_line=None) -> GitResult:
        args = ["clone", "--progress"]
        if branch:
            args += ["--branch", branch]
        if depth > 0:
            args += ["--depth", str(depth)]
        args += [url, dest]
        return self.run_stream(args, auth=True, on_line=on_line, timeout=3600)

    def log(self, path: str, limit: int = 60) -> list:
        fmt = "%H%x1f%h%x1f%an%x1f%ae%x1f%ad%x1f%s%x1f%D"
        result = self.run(["log", "-n", str(limit), "--date=format:%Y-%m-%d %H:%M", "--pretty=format:" + fmt],
                          cwd=path, timeout=60, quiet=True)
        if not result.ok:
            return []
        commits = []
        for line in result.out.splitlines():
            fields = line.split("\x1f")
            if len(fields) < 7:
                continue
            refs = [ref.strip() for ref in fields[6].split(",") if ref.strip()]
            branches = []
            for ref in refs:
                if ref.startswith("HEAD -> "):
                    branches.append(ref[8:])
                elif ref.startswith("tag: "):
                    branches.append(ref[5:])
                else:
                    branches.append(ref)
            commits.append({
                "sha": fields[0], "short": fields[1], "author": fields[2], "email": fields[3],
                "date": fields[4], "subject": fields[5], "refs": branches,
            })
        return commits

    def reset_hard(self, path: str, sha: str) -> GitResult:
        return self.run(["reset", "--hard", sha], cwd=path, timeout=300)

    def revert(self, path: str, sha: str, no_edit: bool = True) -> GitResult:
        args = ["revert", "--no-edit" if no_edit else "--edit", sha]
        return self.run(args, cwd=path, timeout=300)

    def create_branch(self, path: str, name: str, ref: str = "HEAD") -> GitResult:
        return self.run(["branch", name, ref], cwd=path, timeout=60)

    def checkout(self, path: str, ref: str) -> GitResult:
        return self.run(["checkout", ref], cwd=path, timeout=120)

    def branch_list(self, path: str) -> list:
        result = self.run(["branch", "-a", "--no-color"], cwd=path, timeout=30)
        branches = []
        for line in result.out.splitlines():
            name = line.replace("*", "").strip()
            if name:
                branches.append(name)
        return branches

    def diff_stat(self, path: str, staged: bool = False) -> str:
        args = ["diff", "--stat"]
        if staged:
            args.append("--cached")
        return self.run(args, cwd=path, timeout=30).out.strip()
