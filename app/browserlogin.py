"""浏览器 OAuth 登录（基于系统 Git 凭据管理器 GCM）。

原理：Git for Windows 自带的 GCM 已经注册了 GitHub OAuth 应用，
授权通过本机回环地址回调完成。因此可以让 GCM 弹出登录界面并打开默认浏览器，
用户授权后无需输入任何验证码，也不需要自己创建 OAuth App。

流程：
1. 先尝试静默读取本机已保存的 GitHub 凭据（用户之前推送过代码的话通常已有）；
2. 没有凭据时触发 GCM 交互式登录：打开浏览器 → 授权 → GCM 保存令牌；
3. 再把令牌读出来交给上层校验并加密保存到 RepoMate 自己的配置里。
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys

from . import logger

CREATE_NO_WINDOW = 0x08000000
GITHUB_HOST = "github.com"


def _flags() -> int:
    return CREATE_NO_WINDOW if sys.platform == "win32" else 0


_HELPER_CACHE = {}


def find_helper(git_path: str = "") -> str:
    """返回 git-credential-manager 可执行文件路径，找不到返回空字符串。

    Git 可能被解析为 ``...\\Git\\cmd\\git.exe``、``...\\Git\\mingw64\\bin\\git.exe``
    或第三方包管理器的路径，因此这里逐级向上查找多个常见目录。
    """
    key = git_path or ""
    if key in _HELPER_CACHE:
        return _HELPER_CACHE[key]

    bases = []
    if git_path:
        current = os.path.dirname(os.path.abspath(git_path))
        for _ in range(4):
            bases.append(current)
            parent = os.path.dirname(current)
            if parent == current:
                break
            current = parent

    names = ("git-credential-manager.exe", "git-credential-manager-core.exe")
    candidates = []
    for base in bases:
        for sub in ("", "bin", "cmd", "mingw64", os.path.join("mingw64", "bin"),
                    os.path.join("mingw64", "libexec", "git-core"),
                    os.path.join("libexec", "git-core")):
            for name in names:
                candidates.append(os.path.join(base, sub, name) if sub else os.path.join(base, name))

    # 标准安装位置（有些安装包把 GCM 放在 Git 根目录外）
    standard = []
    for env_key in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(env_key)
        if base:
            standard.append(os.path.join(base, "Git"))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        standard.append(os.path.join(local, "Programs", "Git"))
    if sys.platform == "win32":
        try:
            import winreg
            for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\GitForWindows"),
                              (winreg.HKEY_CURRENT_USER, r"SOFTWARE\GitForWindows")):
                try:
                    with winreg.OpenKey(hive, sub) as handle:
                        install = winreg.QueryValueEx(handle, "InstallPath")[0]
                    if install:
                        standard.append(str(install).rstrip("\\/"))
                except OSError:
                    continue
        except Exception:
            pass
    for base in standard:
        candidates.append(os.path.join(base, "mingw64", "bin", names[0]))
        candidates.append(os.path.join(base, "mingw64", "bin", names[1]))
        candidates.append(os.path.join(base, "cmd", names[0]))
        candidates.append(os.path.join(base, "cmd", names[1]))

    for name in ("git-credential-manager", "git-credential-manager-core"):
        found = shutil.which(name)
        if found:
            candidates.append(found)

    result = ""
    for path in candidates:
        if path and os.path.isfile(path):
            result = path
            break
    _HELPER_CACHE[key] = result
    return result


_VERSION_CACHE = {}


def helper_version(helper: str) -> str:
    if not helper:
        return ""
    if helper in _VERSION_CACHE:
        return _VERSION_CACHE[helper]
    try:
        result = subprocess.run([helper, "--version"], capture_output=True,
                                creationflags=_flags(), timeout=20)
    except Exception:
        _VERSION_CACHE[helper] = ""
        return ""
    text = result.stdout.decode("utf-8", "replace") + "\n" + result.stderr.decode("utf-8", "replace")
    version = ""
    for line in text.splitlines():
        line = line.strip()
        if re.match(r"^\d+\.\d+", line):
            version = line
            break
    _VERSION_CACHE[helper] = version
    return version


def _helper_name(helper: str) -> str:
    if "manager-core" in os.path.basename(helper).lower():
        return "manager-core"
    return "manager"


def _run_fill(git_path: str, helper: str, interactive: bool, timeout: int):
    """调用 git credential fill，返回 (username, token)；没有凭据返回 ("", "")。"""
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    if interactive:
        env["GCM_INTERACTIVE"] = "always"
        env["GCM_GUI_PROMPT"] = "true"
    else:
        env["GCM_INTERACTIVE"] = "never"
        env["GCM_GUI_PROMPT"] = "false"
    if helper:
        env["PATH"] = os.path.dirname(helper) + os.pathsep + env.get("PATH", "")
        command = [
            git_path,
            "-c", "credential.helper=",
            "-c", "credential.helper={}".format(_helper_name(helper)),
            "credential", "fill",
        ]
    else:
        # 没找到独立文件时交给 Git 已配置的凭据管理器（通常是 manager）
        command = [git_path, "credential", "fill"]
    payload = "protocol=https\nhost={}\n\n".format(GITHUB_HOST).encode("utf-8")
    try:
        result = subprocess.run(command, input=payload, capture_output=True, env=env,
                                timeout=timeout, creationflags=_flags())
    except subprocess.TimeoutExpired:
        logger.warn("读取 GitHub 凭据超时（{} 秒）".format(timeout))
        return "", ""
    except OSError as exc:
        logger.warn("无法调用 git credential fill：{}".format(exc))
        return "", ""
    username, token = "", ""
    for line in result.stdout.decode("utf-8", "replace").splitlines():
        if line.startswith("username="):
            username = line.split("=", 1)[1].strip()
        elif line.startswith("password="):
            token = line.split("=", 1)[1].strip()
    if not token:
        detail = result.stderr.decode("utf-8", "replace").strip()
        if detail:
            logger.info("git credential fill 未返回令牌：{}".format(detail[:300]))
    return username, token


def read_stored_credential(git_path: str, helper: str) -> tuple:
    """静默读取本机已保存的 GitHub 凭据（不会弹任何窗口）。"""
    if not git_path:
        return "", ""
    return _run_fill(git_path, helper, interactive=False, timeout=40)


def open_browser_login(git_path: str, helper: str, timeout: int = 300) -> tuple:
    """触发 GCM 的交互式 GitHub 登录：弹出登录窗口并打开默认浏览器。

    返回 (username, token)；用户取消或失败时返回 ("", "")。
    """
    if not git_path:
        return "", ""
    logger.info("开始 GCM 浏览器授权登录")
    return _run_fill(git_path, helper, interactive=True, timeout=timeout)


def erase_credential(git_path: str, helper: str) -> None:
    """清除本机保存的 GitHub 凭据（令牌失效时使用）。"""
    if not git_path:
        return
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "never"
    if helper:
        env["PATH"] = os.path.dirname(helper) + os.pathsep + env.get("PATH", "")
        command = [
            git_path,
            "-c", "credential.helper=",
            "-c", "credential.helper={}".format(_helper_name(helper)),
            "credential", "reject",
        ]
    else:
        command = [git_path, "credential", "reject"]
    payload = "protocol=https\nhost={}\n\n".format(GITHUB_HOST).encode("utf-8")
    try:
        subprocess.run(command, input=payload, capture_output=True, env=env, timeout=40,
                       creationflags=_flags())
    except Exception as exc:
        logger.warn("清除凭据失败：{}".format(exc))
