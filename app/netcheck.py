"""网络诊断：逐项检测本机能否正常访问 GitHub。

检测顺序与真实使用链路一致：Git 环境 → 代理配置 → DNS → TCP 端口 → HTTPS 接口 →
git 数据通道，最后给出可执行的结论。只依赖标准库，便于在客户机上直接排障。
"""
from __future__ import annotations

import os
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from .gitengine import git_version

GITHUB_HOST = "github.com"
API_HOST = "api.github.com"
LS_REMOTE_URL = "https://github.com/octocat/Hello-World.git"

STATUS_LABEL = {"ok": "通过", "warn": "注意", "fail": "失败", "skip": "跳过"}


class CheckResult:
    """单条检测结果。"""

    def __init__(self, key, title, status, detail="", advice=""):
        self.key = key
        self.title = title
        self.status = status
        self.detail = detail
        self.advice = advice

    def line(self):
        text = "[{}] {}：{}".format(STATUS_LABEL.get(self.status, self.status), self.title,
                                    self.detail or "—")
        if self.advice:
            text += "（建议：{}）".format(self.advice)
        return text


class Diagnosis:
    def __init__(self, checks, verdict_status, verdict_text):
        self.checks = checks
        self.verdict_status = verdict_status
        self.verdict_text = verdict_text

    def report(self, header=""):
        lines = [header] if header else []
        lines.append("判定：{}".format(self.verdict_text))
        lines.extend(check.line() for check in self.checks)
        return "\n".join(lines)


# ---------------------------------------------------------------- 基础工具
def parse_proxy(proxy):
    """把 ``http://127.0.0.1:7890`` 之类的代理串解析为 (host, port)。"""
    value = (proxy or "").strip()
    if not value:
        return None
    if "://" not in value:
        value = "http://" + value
    try:
        parts = urllib.parse.urlsplit(value)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return None
    if not host:
        return None
    return host, port or 8080


def is_local_host(host):
    host = (host or "").lower().strip("[]")
    return host in ("localhost", "127.0.0.1", "::1") or host.startswith("127.")


def check_port(host, port, timeout=6):
    """TCP 端口连通性，返回 (ok, detail)。"""
    started = time.time()
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
    except OSError as exc:
        return False, "{}（{}）".format(_socket_reason(exc), _elapsed(started))
    else:
        sock.close()
        return True, "已连接（{}）".format(_elapsed(started))


def check_dns(host, timeout=8):
    """域名解析，返回 (ok, detail)。"""
    started = time.time()
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        return False, "解析失败：{}".format(exc)
    except OSError as exc:
        return False, "解析失败：{}".format(exc)
    addresses = []
    for info in infos:
        addr = info[4][0]
        if addr not in addresses:
            addresses.append(addr)
    if not addresses:
        return False, "没有解析到任何地址"
    if not is_local_host(host):
        bad = [addr for addr in addresses if addr in ("0.0.0.0", "::") or is_local_host(addr)]
        if bad:
            return False, "解析到无效地址 {}，DNS 可能被污染".format(", ".join(bad[:3]))
    return True, "{}（{}）".format(", ".join(addresses[:3]), _elapsed(started))


def check_https(url, proxy="", insecure=False, timeout=12):
    """HTTPS 请求，返回 (ok, status, detail, advice)。"""
    started = time.time()
    try:
        code = _fetch(url, proxy, insecure, timeout)
    except urllib.error.HTTPError as exc:
        elapsed = _elapsed(started)
        if exc.code in (401, 403, 429):
            return True, "warn", "HTTP {}（接口可达，但被限流或需要授权） {}".format(
                exc.code, elapsed), ""
        if exc.code >= 500:
            return False, "fail", "HTTP {}（服务端异常） {}".format(exc.code, elapsed), ""
        return True, "ok", "HTTP {} {}".format(exc.code, elapsed), ""
    except urllib.error.URLError as exc:
        return _classify_url_error(exc.reason, proxy, started)
    except ssl.SSLError as exc:
        return False, "fail", "TLS 握手失败：{}".format(exc), _CERT_ADVICE
    except OSError as exc:
        return False, "fail", "{} {}".format(_socket_reason(exc), _elapsed(started)), ""
    return True, "ok", "HTTP {} {}".format(code, _elapsed(started)), ""


def _fetch(url, proxy, insecure, timeout):
    handlers = []
    if proxy:
        handlers.append(urllib.request.ProxyHandler({"http": proxy, "https": proxy}))
    if insecure:
        context = ssl._create_unverified_context()
        handlers.append(urllib.request.HTTPSHandler(context=context))
    opener = urllib.request.build_opener(*handlers)
    request = urllib.request.Request(url, headers={"User-Agent": "RepoMate-netcheck",
                                                   "Accept": "*/*"})
    with opener.open(request, timeout=timeout) as response:
        response.read(2048)
        return response.status


_CERT_ADVICE = "可在设置中心勾选「跳过 HTTPS 证书校验」后重试（会降低安全性）"


def _classify_url_error(reason, proxy, started):
    text = str(reason)
    elapsed = _elapsed(started)
    lowered = text.lower()
    if isinstance(reason, ssl.SSLCertVerificationError) or "certificate" in lowered:
        return False, "fail", "证书校验失败：{}".format(text[:120]), _CERT_ADVICE
    if isinstance(reason, ssl.SSLError) or "ssl" in lowered:
        return False, "fail", "TLS 握手失败：{}".format(text[:120]), _CERT_ADVICE
    if "tunnel connection failed" in lowered:
        return (False, "fail",
                "代理隧道建立失败：{}".format(text[:120]),
                "代理指向的服务器无法到达目标，请检查代理是否可用或改用直连")
    if isinstance(reason, socket.gaierror) or "name or service not known" in lowered:
        return False, "fail", "域名解析失败：{}".format(text[:120]), ""
    if "timed out" in lowered or "timeout" in lowered:
        return False, "fail", "连接超时 {}".format(elapsed), _NETWORK_ADVICE
    if isinstance(reason, ConnectionResetError) or "reset" in lowered:
        return False, "fail", "连接被重置 {}".format(elapsed), _NETWORK_ADVICE
    if isinstance(reason, OSError):
        return False, "fail", "{} {}".format(_socket_reason(reason), elapsed), _NETWORK_ADVICE
    return False, "fail", "{} {}".format(text[:120], elapsed), _NETWORK_ADVICE


_NETWORK_ADVICE = "确认本机能直接访问 github.com；如需代理，请在设置中心填写可用的代理地址"


def _socket_reason(exc):
    if isinstance(exc, ConnectionRefusedError):
        return "连接被拒绝（端口没有程序监听）"
    if isinstance(exc, socket.timeout):
        return "连接超时"
    if isinstance(exc, ConnectionResetError):
        return "连接被重置"
    if isinstance(exc, socket.gaierror):
        return "域名解析失败"
    return "{}".format(exc)


def _elapsed(started):
    return "{:.1f}s".format(max(0.0, time.time() - started))


def system_proxy():
    """读取环境变量与 Windows 系统代理，返回 (显示文本, 代理串)。"""
    env_proxy = (os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
                 or os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy") or "")
    items = []
    if env_proxy:
        items.append("环境变量 {}".format(env_proxy))
    system = ""
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                 r"Software\Microsoft\Windows\CurrentVersion\Internet Settings")
            try:
                enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
            finally:
                winreg.CloseKey(key)
            if enabled and server:
                system = server if "://" in server else "http://" + server
                items.append("系统代理 {}".format(server))
            elif server:
                items.append("系统代理未启用（残留配置 {}）".format(server))
        except OSError:
            pass
    return ("；".join(items) or "未配置代理（直连）"), (env_proxy or system)


COMMON_PROXY_PORTS = (10809, 10808, 7890, 7891, 7897, 2080, 8889, 1080, 33210, 8080)


def local_proxy_candidates():
    """候选代理列表：优先系统代理里记录过的端口，再补常见客户端默认端口。"""
    ports = []
    _text, configured = system_proxy()
    target = parse_proxy(configured)
    if target and is_local_host(target[0]):
        ports.append(target[1])
    for port in COMMON_PROXY_PORTS:
        if port not in ports:
            ports.append(port)
    return ["http://127.0.0.1:{}".format(port) for port in ports]


def find_working_proxy(candidates, insecure=True, timeout=8, progress=None):
    """依次测试候选代理，返回第一个能访问 GitHub 接口的 (代理串, 说明)。"""
    emit = progress or (lambda _text: None)
    for proxy in candidates:
        target = parse_proxy(proxy)
        if target is None:
            continue
        emit("测试 {}".format(proxy))
        ok, _detail = check_port(target[0], target[1], timeout=1.5)
        if not ok:
            continue
        ok, _status, detail, _advice = check_https("https://{}/rate_limit".format(API_HOST),
                                                   proxy, insecure, timeout=timeout)
        if ok:
            return proxy, detail
    return "", ""


# ---------------------------------------------------------------- 诊断流程
def diagnose(git, proxy="", insecure=False, progress=None):
    """执行完整诊断，返回 :class:`Diagnosis`。

    :param git: :class:`app.gitengine.GitEngine` 实例
    :param proxy: 应用内配置的代理地址
    :param insecure: 是否跳过证书校验
    :param progress: 回调 ``progress(text)``，可用来刷新界面提示
    """
    checks = []
    emit = progress or (lambda _text: None)

    def add(key, title, status, detail, advice=""):
        check = CheckResult(key, title, status, detail, advice)
        checks.append(check)
        emit("{}：{}".format(title, detail))
        return check

    emit("正在检查 Git 环境…")
    if git is not None and git.available:
        add("git", "Git 环境", "ok", "{} · {}".format(git_version(git.git_path) or "已安装",
                                                     git.git_path))
    else:
        add("git", "Git 环境", "fail", "未找到 git.exe",
            "安装 Git for Windows 后到设置中心点击「自动检测」")

    emit("正在检查代理配置…")
    git_http = git.global_config("http.proxy") if git is not None and git.available else ""
    git_https = git.global_config("https.proxy") if git is not None and git.available else ""
    git_proxy = git_http or git_https
    git_proxy_ok = True
    if git_proxy:
        target = parse_proxy(git_proxy)
        if target is None:
            git_proxy_ok = False
            add("git_proxy", "Git 全局代理", "warn", "无法识别的地址 {}".format(git_proxy),
                "在设置中心清除或改为 host:port 形式")
        else:
            ok, detail = check_port(target[0], target[1])
            if ok:
                add("git_proxy", "Git 全局代理", "ok",
                    "{} · 端口可连接（{}）".format(git_proxy, detail))
            else:
                git_proxy_ok = False
                add("git_proxy", "Git 全局代理", "fail",
                    "{} · {}".format(git_proxy, detail),
                    "这是个已失效的代理，点设置中心「清除 Git 代理」即可，"
                    "或改为正在运行的代理端口")
    else:
        add("git_proxy", "Git 全局代理", "ok", "未配置（git 直连）")

    sys_text, sys_value = system_proxy()
    sys_status = "ok"
    sys_advice = ""
    target = parse_proxy(sys_value)
    if target is not None and not is_local_host(target[0]):
        sys_status = "warn"
        sys_advice = "系统代理指向外部地址，git 不会自动使用，需在设置中心单独填写"
    elif target is not None and is_local_host(target[0]):
        ok, detail = check_port(target[0], target[1], timeout=4)
        if not ok:
            sys_status = "warn"
            sys_advice = "系统代理端口没有监听，若已关闭请关闭系统代理或更换端口"
    add("system_proxy", "系统 / 环境代理", sys_status, sys_text, sys_advice)

    if proxy:
        target = parse_proxy(proxy)
        if target is None:
            add("app_proxy", "应用代理", "warn", "无法识别 {}".format(proxy), "改为 host:port 形式")
        else:
            ok, detail = check_port(target[0], target[1], timeout=4)
            add("app_proxy", "应用代理", "ok" if ok else "fail",
                "{} · {}".format(proxy, detail),
                "" if ok else "代理端口不可用，请在设置中心修改或清空")
    else:
        add("app_proxy", "应用代理", "ok", "未配置（直连）")

    emit("正在解析域名…")
    ok, detail = check_dns(GITHUB_HOST)
    add("dns", "DNS 解析 {}".format(GITHUB_HOST), "ok" if ok else "fail", detail,
        "" if ok else "检查网络连接，或在系统设置中更换 DNS")

    emit("正在测试端口…")
    ok, detail = check_port(GITHUB_HOST, 443, timeout=8)
    add("tcp", "TCP {}".format(GITHUB_HOST), "ok" if ok else "fail",
        "{}:443 {}".format(GITHUB_HOST, detail),
        "" if ok else _NETWORK_ADVICE)
    tcp_ok = ok

    emit("正在请求 GitHub 接口…")
    ok, status, detail, advice = check_https("https://{}/rate_limit".format(API_HOST),
                                             proxy, insecure, timeout=12)
    add("api", "HTTPS {}".format(API_HOST), status, detail, advice)
    api_ok = ok

    emit("正在访问 github.com…")
    ok, status, detail, advice = check_https("https://{}/".format(GITHUB_HOST),
                                             proxy, insecure, timeout=12)
    add("web", "HTTPS {}".format(GITHUB_HOST), status, detail, advice)
    web_ok = ok

    emit("正在测试 git 通道…")
    if git is None or not git.available:
        add("git_remote", "git 数据通道", "skip", "未安装 Git，未测试")
        remote_ok = None
    elif not git_proxy_ok:
        add("git_remote", "git 数据通道", "skip", "Git 代理不可用，已跳过",
            "先处理上面的 Git 代理问题，再重新检测")
        remote_ok = None
    else:
        result = git.run_stream(["ls-remote", "--heads", LS_REMOTE_URL], timeout=20)
        if result.ok:
            add("git_remote", "git 数据通道", "ok", "ls-remote 成功")
            remote_ok = True
        else:
            text = (result.text or "").strip().splitlines()
            tail = text[-1] if text else "未知错误"
            add("git_remote", "git 数据通道", "fail", tail[:160], _git_remote_advice(tail))
            remote_ok = False

    status, text = _verdict(checks, git_proxy, proxy, tcp_ok, api_ok, web_ok, remote_ok)
    return Diagnosis(checks, status, text)


def _git_remote_advice(text):
    lowered = (text or "").lower()
    if "proxy" in lowered or "failed to connect to 127" in lowered:
        return "代理不可用，请在设置中心清除或更换 Git 代理"
    if "reset" in lowered or "timed out" in lowered:
        return _NETWORK_ADVICE
    if "could not resolve host" in lowered:
        return "域名解析失败，请检查 DNS 或代理"
    if "authentication" in lowered or "403" in lowered:
        return "认证失败，请重新登录并确认令牌具备 repo 权限"
    return ""


def _verdict(checks, git_proxy, app_proxy, tcp_ok, api_ok, web_ok, remote_ok):
    by_key = {check.key: check for check in checks}

    git_proxy_check = by_key.get("git_proxy")
    if git_proxy and git_proxy_check is not None and git_proxy_check.status == "fail":
        return "fail", ("Git 全局代理 {} 指向的端口没有程序在监听，这就是推送/拉取失败的"
                        "直接原因。请到「设置中心 → 网络」点「清除 Git 代理」，"
                        "或改成正在运行的代理端口。".format(git_proxy))
    if git_proxy and git_proxy_check is not None and git_proxy_check.status == "warn":
        return "warn", ("Git 全局代理 {} 的格式无法识别，git 可能无法连接。"
                        "请到「设置中心 → 网络」清除或改为 host:port 形式。".format(git_proxy))

    app_proxy_check = by_key.get("app_proxy")
    if app_proxy and app_proxy_check is not None and app_proxy_check.status == "fail":
        return "fail", ("应用内配置的代理 {} 无法连接。请到「设置中心 → 网络」清空或修改"
                        "代理地址后重试。".format(app_proxy))

    cert_checks = [check for check in checks
                   if check.key in ("api", "web") and "证书校验失败" in (check.detail or "")]
    if cert_checks:
        return "warn", ("HTTPS 证书校验失败（常见于公司代理、抓包或加速软件）。"
                        "网络本身是通的，可在「设置中心 → 网络」勾选「跳过 HTTPS 证书校验」"
                        "后重新检测；若正在使用代理，也可以让代理改为直连 github.com。")

    if not tcp_ok and api_ok:
        return "warn", ("GitHub 接口（api.github.com）可用，但 github.com:443 连接失败："
                        "可以浏览仓库，但推送、克隆、拉取会失败。请检查代理的分流规则，"
                        "或改用能同时访问两个域名的代理。")

    dns_check = by_key.get("dns")
    if dns_check is not None and dns_check.status == "fail":
        return "fail", ("无法解析 github.com：{}。常见原因是 DNS 被污染或网络被拦截，"
                        "可把系统 DNS 改为 223.5.5.5 / 119.29.29.29，或开启代理后在"
                        "「设置中心 → 网络」填写代理地址。".format(dns_check.detail))

    if not tcp_ok and not api_ok:
        return "fail", ("本机无法访问 GitHub（DNS/端口/HTTPS 均失败）。请确认网络已连接；"
                        "若所在网络需要代理，请先开启代理，再把地址填入「设置中心 → 网络」。")

    if tcp_ok and api_ok and not web_ok:
        return "warn", ("github.com:443 端口能连上，但访问 github.com 的 HTTPS 请求失败"
                        "（常见于代理隧道异常或证书拦截）。接口可用，推送/克隆仍可能失败，"
                        "请查看「HTTPS github.com」一行的提示。")

    if tcp_ok and not api_ok:
        return "warn", ("github.com 可以连接，但 api.github.com 请求失败，"
                        "登录与仓库列表可能不可用；可尝试在设置中心勾选跳过证书校验，"
                        "或稍后重试。")

    if remote_ok is False:
        return "warn", ("网络与接口可以访问，但 git 数据通道失败。常见原因是 Git 代理与"
                        "应用代理不一致，或令牌无效；请查看「git 数据通道」一行的输出。")

    if remote_ok:
        return "ok", "网络正常：DNS、端口、接口与 git 数据通道全部可用，可以正常推送和克隆。"

    return "warn", "GitHub 网络看起来正常，但本机未安装 Git，无法完成推送/克隆测试。"
