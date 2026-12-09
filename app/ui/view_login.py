"""登录授权页：浏览器 OAuth 登录 / 设备流 / 访问令牌。"""
from __future__ import annotations

import tkinter as tk
import webbrowser

from .. import browserlogin, logger
from ..api import GitHubClient, GitHubError
from ..constants import OAUTH_SCOPE
from ..gitengine import find_git
from . import theme as T
from .components import Card, FlatButton, LabeledEntry


class LoginPage(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG)
        self.app = app
        self.method = tk.StringVar(value="browser")
        self._poll_after = None
        self._device = None
        self._device_client_id = ""
        self._browser_busy = False
        self._build()

    # ------------------------------------------------------------------
    def _build(self):
        wrapper = tk.Frame(self, bg=T.BG)
        wrapper.place(relx=0.5, rely=0.5, anchor="center")

        card = Card(wrapper, padding=26, bg=T.SURFACE)
        card.configure(width=580, height=100)
        card.pack_propagate(False)
        card.pack()
        self.card = card
        body = card.body

        tk.Label(body, text="连接你的 GitHub 账号", bg=T.SURFACE, fg=T.TEXT,
                 font=T.FONT_H1, anchor="w").pack(fill="x")
        tk.Label(body, text="登录后即可浏览仓库、提交上传、回退版本与下载历史版本",
                 bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL, anchor="w").pack(fill="x", pady=(6, 18))

        tabs = tk.Frame(body, bg=T.SURFACE_ALT)
        tabs.pack(fill="x")
        self._tab_buttons = {}
        for key, label in (("browser", "浏览器登录"), ("token", "访问令牌"),
                           ("device", "设备流（高级）")):
            btn = tk.Label(tabs, text=label, bg=T.SURFACE_ALT, fg=T.MUTED, font=T.FONT_SMALL,
                           padx=14, pady=8, cursor="hand2")
            btn.pack(side="left")
            btn.bind("<Button-1>", lambda _e, k=key: self._switch_method(k))
            self._tab_buttons[key] = btn

        # 先占住底部，避免可扩展的面板把它挤出卡片
        footer = tk.Frame(body, bg=T.SURFACE)
        footer.pack(fill="x", side="bottom", pady=(12, 0))
        tk.Label(footer, text="令牌使用 DPAPI 加密保存在本机", bg=T.SURFACE, fg=T.MUTED_DIM,
                 font=T.FONT_TINY, anchor="w").pack(side="left")
        FlatButton(footer, "跳过登录", kind="link", padx=0, pady=0,
                   command=lambda: self.app.show_page("download")).pack(side="right")

        self.panel = tk.Frame(body, bg=T.SURFACE)
        self.panel.pack(fill="both", expand=True, pady=(16, 0))
        self._build_browser_panel()
        self._build_token_panel()
        self._build_device_panel()
        self._switch_method("browser")
        self._fit_card()
        self.after_idle(self._fit_card)

        tk.Label(wrapper, text="推荐「浏览器登录」：点一下按钮即可在浏览器里完成授权，无需验证码与令牌",
                 bg=T.BG, fg=T.MUTED_DIM, font=T.FONT_TINY).pack(pady=(14, 0))

    def _fit_card(self):
        """按实际内容与当前 DPI 计算卡片高度，避免大字体下内容被裁切。"""
        if not hasattr(self, "card"):
            return
        try:
            self.update_idletasks()
            panels = (self.browser_panel, self.token_panel, self.device_panel)
            height = max(panel.winfo_reqheight() for panel in panels)
            if self.panel.winfo_height() != height:
                self.panel.configure(height=height)
                self.panel.pack_propagate(False)
            self.update_idletasks()
            total = self.card.body.winfo_reqheight() + 66
            if abs(self.card.winfo_height() - total) > 1:
                self.card.configure(height=total)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    def _build_browser_panel(self):
        panel = tk.Frame(self.panel, bg=T.SURFACE)
        panel.place(x=0, y=0, relwidth=1, relheight=1)
        self.browser_panel = panel

        tk.Label(panel, text="点击下方按钮会打开默认浏览器，在 GitHub 页面点击「Authorize」即可完成授权，"
                             "随后自动返回本程序并读取账号信息。",
                 bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL, anchor="w", wraplength=490,
                 justify="left").pack(fill="x")

        row = tk.Frame(panel, bg=T.SURFACE)
        row.pack(fill="x", pady=(16, 0))
        self.browser_button = FlatButton(row, "打开浏览器登录 GitHub", kind="primary", padx=20,
                                         pady=9, command=lambda: self._start_browser_login(True))
        self.browser_button.pack(side="left")
        self.stored_button = FlatButton(row, "使用本机已保存凭据", kind="secondary", padx=14,
                                        pady=9,
                                        command=lambda: self._start_browser_login(False))
        self.stored_button.pack(side="left", padx=(10, 0))

        box = tk.Frame(panel, bg=T.SURFACE_ALT, highlightthickness=1,
                       highlightbackground=T.BORDER)
        box.pack(fill="x", pady=(16, 0))
        inner = tk.Frame(box, bg=T.SURFACE_ALT)
        inner.pack(fill="x", padx=14, pady=12)
        tk.Label(inner, text="登录方式说明", bg=T.SURFACE_ALT, fg=T.TEXT_DIM, font=T.FONT_SMALL,
                 anchor="w").pack(fill="x")
        tk.Label(inner, text="1. 由本机 Git 凭据管理器（GCM）打开浏览器完成 OAuth 授权\n"
                             "2. 浏览器回调到本机回环地址，无需输入验证码\n"
                             "3. 授权成功后自动登录并加密保存令牌",
                 bg=T.SURFACE_ALT, fg=T.MUTED_DIM, font=T.FONT_TINY, anchor="w",
                 justify="left").pack(fill="x", pady=(6, 0))

        self.browser_status = tk.Label(panel, text="", bg=T.SURFACE, fg=T.MUTED,
                                       font=T.FONT_SMALL, anchor="w", wraplength=490,
                                       justify="left")
        self.browser_status.pack(fill="x", pady=(12, 0))
        self.browser_helper_label = tk.Label(panel, text="", bg=T.SURFACE, fg=T.MUTED_DIM,
                                             font=T.FONT_TINY, anchor="w", wraplength=490,
                                             justify="left")
        self.browser_helper_label.pack(fill="x", pady=(6, 0))

    # ------------------------------------------------------------------
    def _build_token_panel(self):
        panel = tk.Frame(self.panel, bg=T.SURFACE)
        panel.place(x=0, y=0, relwidth=1, relheight=1)
        self.token_panel = panel

        self.token_field = LabeledEntry(panel, "个人访问令牌（PAT）", "ghp_xxxxxxxxxxxxxxxxxxxx",
                                        width=52, bg=T.SURFACE)
        self.token_field.pack(fill="x")
        row = tk.Frame(panel, bg=T.SURFACE)
        row.pack(fill="x", pady=(12, 0))
        FlatButton(row, "生成令牌", kind="link", padx=0, pady=0,
                   command=self._open_token_page).pack(side="left")
        FlatButton(row, "粘贴", kind="link", padx=0, pady=0, command=self._paste_token).pack(
            side="left", padx=(14, 0))
        self.remember = tk.BooleanVar(value=True)
        tk.Checkbutton(row, text="记住授权", variable=self.remember, bg=T.SURFACE, fg=T.MUTED,
                       activebackground=T.SURFACE, activeforeground=T.TEXT, selectcolor=T.SURFACE_ALT,
                       font=T.FONT_SMALL, bd=0, highlightthickness=0,
                       command=lambda: None).pack(side="right")

        self.token_error = tk.Label(panel, text="", bg=T.SURFACE, fg=T.RED, font=T.FONT_SMALL,
                                    anchor="w", wraplength=480, justify="left")
        self.token_error.pack(fill="x", pady=(10, 0))

        self.login_button = FlatButton(panel, "验证并登录", kind="primary", padx=24, pady=9,
                                       command=self._login_with_token)
        self.login_button.pack(anchor="w", pady=(16, 0))

        hint = tk.Frame(panel, bg=T.SURFACE)
        hint.pack(fill="x", pady=(18, 0))
        tk.Label(hint, text="所需权限：repo（读写仓库）· read:user（读取账号信息）",
                 bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY, anchor="w").pack(fill="x")
        tk.Label(hint, text="提示：粘贴后按 Enter 可直接提交验证",
                 bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY, anchor="w").pack(fill="x", pady=(4, 0))
        self.token_field.entry.bind("<Return>", lambda _e: self._login_with_token())

    def _build_device_panel(self):
        panel = tk.Frame(self.panel, bg=T.SURFACE)
        panel.place(x=0, y=0, relwidth=1, relheight=1)
        self.device_panel = panel

        tk.Label(panel, text="备用登录方式：需要先自行创建 OAuth App 并填写 Client ID，"
                             "然后在浏览器中输入一次性验证码完成授权。",
                 bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL, anchor="w", wraplength=490,
                 justify="left").pack(fill="x")

        self.client_field = LabeledEntry(panel, "OAuth App Client ID（可选，留空则读取设置中心配置）",
                                         "例如：Iv1.0123456789abcdef", width=52, bg=T.SURFACE)
        self.client_field.pack(fill="x", pady=(14, 0))
        self.client_field.set(self.app.config_store.get("oauth_client_id", ""))

        row = tk.Frame(panel, bg=T.SURFACE)
        row.pack(fill="x", pady=(14, 0))
        self.device_button = FlatButton(row, "获取验证码", kind="primary", padx=22, pady=9,
                                        command=self._start_device)
        self.device_button.pack(side="left")
        self.device_cancel = FlatButton(row, "取消登录", kind="secondary", padx=16, pady=9,
                                        command=self._cancel_device)
        self.device_cancel.pack(side="left", padx=(10, 0))
        self.device_cancel.set_enabled(False)

        code_box = tk.Frame(panel, bg=T.SURFACE_ALT, highlightthickness=1,
                            highlightbackground=T.BORDER)
        code_box.pack(fill="x", pady=(16, 0))
        self.device_code = tk.Label(code_box, text="— — — —", bg=T.SURFACE_ALT, fg=T.TEXT,
                                    font=(T.FONT_MONO, 22, "bold"), pady=12)
        self.device_code.pack()
        self.device_hint = tk.Label(code_box, text="点击「获取验证码」后在浏览器中登录并输入验证码",
                                    bg=T.SURFACE_ALT, fg=T.MUTED, font=T.FONT_TINY)
        self.device_hint.pack(pady=(0, 10))

        self.device_status = tk.Label(panel, text="", bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL,
                                      anchor="w", wraplength=490, justify="left")
        self.device_status.pack(fill="x", pady=(12, 0))

    # ------------------------------------------------------------------
    def _switch_method(self, method):
        self.method.set(method)
        for key, btn in self._tab_buttons.items():
            if key == method:
                btn.configure(bg=T.SURFACE, fg=T.TEXT, font=T.FONT_BOLD)
            else:
                btn.configure(bg=T.SURFACE_ALT, fg=T.MUTED, font=T.FONT_SMALL)
        panels = {"browser": self.browser_panel, "token": self.token_panel,
                  "device": self.device_panel}
        for panel in panels.values():
            panel.place_forget()
        target = panels.get(method, self.browser_panel)
        target.place(x=0, y=0, relwidth=1, relheight=1)
        target.lift()
        if method == "browser":
            self._refresh_browser_state()
        self.after_idle(self._fit_card)

    # ------------------------------------------------------------------ 浏览器登录
    def _git_and_helper(self):
        git_path = self.app.git.git_path or find_git(self.app.config_store.get("git_path", ""))
        return git_path, browserlogin.find_helper(git_path)

    def _refresh_browser_state(self):
        git_path, helper = self._git_and_helper()
        if not git_path:
            self.browser_status.configure(text="", fg=T.MUTED)
            self.browser_helper_label.configure(
                text="未检测到 Git：浏览器登录依赖 Git 自带的凭据管理器，"
                     "请先安装 Git for Windows，或改用「访问令牌」。", fg=T.YELLOW)
            self.browser_button.set_enabled(False)
            self.stored_button.set_enabled(False)
            return
        version = browserlogin.helper_version(helper) if helper else ""
        if helper:
            self.browser_helper_label.configure(
                text="已检测到 Git 凭据管理器 {}，可直接使用浏览器授权。".format(version or ""),
                fg=T.MUTED_DIM)
        else:
            self.browser_helper_label.configure(
                text="未在 Git 安装目录中找到独立的凭据管理器文件，将尝试使用 Git 当前配置的凭据管理器；"
                     "若仍无法登录，请改用「访问令牌」。", fg=T.YELLOW)
        # 即使没找到独立文件也允许尝试：Git 可能已通过其它路径注册凭据管理器
        self.browser_button.set_enabled(True)
        self.stored_button.set_enabled(True)

    def _set_browser_busy(self, busy):
        self._browser_busy = busy
        self.browser_button.set_enabled(not busy)
        self.stored_button.set_enabled(not busy)

    def _start_browser_login(self, interactive):
        if self._browser_busy:
            return
        git_path, helper = self._git_and_helper()
        if not git_path:
            self._refresh_browser_state()
            self.browser_status.configure(
                text="未检测到 Git，无法进行浏览器授权登录", fg=T.RED)
            return
        proxy = self.app.config_store.get("proxy", "")
        insecure = self.app.config_store.get("insecure_ssl", False)
        self._set_browser_busy(True)
        self.browser_status.configure(text="正在检查本机已保存的 GitHub 凭据…", fg=T.MUTED)

        def status(text, color=T.MUTED):
            self.app.post(lambda: self.browser_status.configure(text=text, fg=color))

        def work():
            _user, token = browserlogin.read_stored_credential(git_path, helper)
            if token:
                client = GitHubClient(token, proxy, insecure)
                try:
                    return client, client.validate(), token, "stored"
                except GitHubError as exc:
                    if exc.status != 401:
                        raise
                    logger.info("本机 Git 凭据已失效，改为浏览器重新授权")
                    browserlogin.erase_credential(git_path, helper)
            if not interactive:
                raise GitHubError(0, "本机没有可用的 GitHub 凭据，请点击「打开浏览器登录 GitHub」")
            status("已发起 GitHub 授权，请在弹出的浏览器窗口中点击 Authorize…", T.ACCENT)
            _user, token = browserlogin.open_browser_login(git_path, helper)
            if not token:
                raise GitHubError(
                    0, "浏览器登录未完成（可能取消了授权，或浏览器没有返回结果）。"
                       "可重试，或先在命令行执行一次 git ls-remote "
                       "https://github.com/用户名/仓库.git 完成 Git 登录，也可改用「访问令牌」。")
            client = GitHubClient(token, proxy, insecure)
            return client, client.validate(), token, "browser"

        def done(result):
            client, user, token, source = result
            self._set_browser_busy(False)
            self.app.client = client
            self.app.git.token = token
            self.app.downloader.api = client
            self.app.config_store.token = token
            self.app.config_store.set("auth_method", "browser")
            self.app._on_login_success(user)
            text = "已使用本机已保存的 Git 凭据登录" if source == "stored" else "浏览器授权登录成功"
            self.browser_status.configure(
                text="{}：@{}".format(text, user.get("login", "")), fg=T.GREEN)

        def failed(exc):
            self._set_browser_busy(False)
            self.browser_status.configure(text=str(exc), fg=T.RED)
            self.app.set_status("登录失败", "error")

        self.app.run_task(work, done=done, error=failed, busy="正在登录 GitHub…")

    def _open_token_page(self):
        self.app.open_in_browser(
            "https://github.com/settings/tokens/new?scopes=repo,read:user&description=RepoMate")

    def _paste_token(self):
        try:
            text = self.clipboard_get()
        except tk.TclError:
            self.token_error.configure(text="剪贴板为空")
            return
        self.token_field.set(text.strip())
        self.token_field.focus()

    # ------------------------------------------------------------------ 登录
    def _login_with_token(self):
        token = self.token_field.get()
        self.token_error.configure(text="")
        if not token:
            self.token_error.configure(text="请先填写个人访问令牌")
            return
        if not token.startswith(("ghp_", "github_pat_", "gho_", "ghu_", "ghs_")):
            self.token_error.configure(text="令牌格式看起来不正确（通常以 ghp_ 或 github_pat_ 开头）")
        self.login_button.set_enabled(False)
        self.login_button.set_text("验证中…")

        def work():
            client = GitHubClient(token, self.app.config_store.get("proxy", ""),
                                    self.app.config_store.get("insecure_ssl", False))
            return client, client.validate()

        def done(result):
            self.login_button.set_enabled(True)
            self.login_button.set_text("验证并登录")
            client, user = result
            self.app.client = client
            self.app.git.token = token
            self.app.downloader.api = client
            self.app.config_store.set("auth_method", "token")
            if self.remember.get():
                self.app.config_store.token = token
            else:
                self.app.config_store.clear_token()
            self.app._on_login_success(user)
            self.token_field.set("")

        def failed(exc):
            self.login_button.set_enabled(True)
            self.login_button.set_text("验证并登录")
            message = str(exc)
            if isinstance(exc, GitHubError) and exc.status == 401:
                message = "令牌无效或已过期，请重新生成后再试"
            self.token_error.configure(text=message)
            self.app.set_status("登录失败", "error")

        self.app.run_task(work, done=done, error=failed, busy="正在验证令牌…")

    def _start_device(self):
        client_id = self.client_field.get() or self.app.config_store.get("oauth_client_id", "")
        if not client_id:
            self.device_status.configure(
                text="需要先填写 OAuth App Client ID。可在 GitHub → Settings → Developer settings → "
                     "OAuth Apps 新建一个应用（回调地址可留空），把 Client ID 填到这里。")
            return
        self._device_client_id = client_id
        self.app.config_store.set("oauth_client_id", client_id)
        self.device_button.set_enabled(False)
        self.device_button.set_text("请求中…")
        self.device_status.configure(text="正在向 GitHub 申请设备码…", fg=T.MUTED)

        def work():
            return GitHubClient.start_device_flow(client_id, OAUTH_SCOPE)

        def done(payload):
            self._device = payload
            code = payload.get("user_code", "")
            self.device_code.configure(text=" ".join(code))
            self.device_hint.configure(text="已复制验证码，浏览器已打开：{}".format(
                payload.get("verification_uri", "https://github.com/login/device")))
            self.device_button.set_text("重新获取")
            self.device_button.set_enabled(True)
            self.device_cancel.set_enabled(True)
            try:
                self.clipboard_clear()
                self.clipboard_append(code)
            except tk.TclError:
                pass
            webbrowser.open(payload.get("verification_uri", "https://github.com/login/device"))
            self.device_status.configure(text="等待浏览器授权…验证码已复制到剪贴板", fg=T.ACCENT)
            self._schedule_poll(payload.get("interval", 5) or 5)

        def failed(exc):
            self.device_button.set_enabled(True)
            self.device_button.set_text("获取验证码")
            self.device_status.configure(text=str(exc), fg=T.RED)

        self.app.run_task(work, done=done, error=failed, busy="申请设备码…")

    def _schedule_poll(self, interval):
        self._cancel_poll()
        self._poll_after = self.after(int(interval) * 1000, self._poll_device)

    def _poll_device(self):
        if not self._device:
            return
        device_code = self._device.get("device_code")
        client_id = self._device_client_id

        def work():
            return GitHubClient.poll_device_flow(client_id, device_code)

        def done(payload):
            error = payload.get("error")
            if not error and payload.get("access_token"):
                self._finish_device_login(payload["access_token"])
                return
            if error == "authorization_pending":
                self.device_status.configure(text="等待你在浏览器中确认授权…", fg=T.ACCENT)
                self._schedule_poll(self._device.get("interval", 5) or 5)
            elif error == "slow_down":
                self._schedule_poll((self._device.get("interval", 5) or 5) + 5)
            elif error == "expired_token":
                self._stop_device("验证码已过期，请重新获取", T.RED)
            elif error == "access_denied":
                self._stop_device("你取消了授权", T.RED)
            elif error in ("network", "http_error"):
                self.device_status.configure(text=payload.get("error_description", "网络异常，重试中…"),
                                             fg=T.YELLOW)
                self._schedule_poll(6)
            else:
                self._stop_device(payload.get("error_description") or "授权失败：{}".format(error), T.RED)

        def failed(exc):
            self.device_status.configure(text="轮询失败：{}".format(exc), fg=T.RED)
            self._schedule_poll(8)

        self.app.run_task(work, done=done, error=failed)

    def _finish_device_login(self, token):
        self._cancel_poll()
        self._device = None
        self.device_button.set_enabled(True)
        self.device_cancel.set_enabled(False)
        self.device_status.configure(text="授权成功，正在获取账号信息…", fg=T.GREEN)

        def work():
            client = GitHubClient(token, self.app.config_store.get("proxy", ""),
                                    self.app.config_store.get("insecure_ssl", False))
            return client, client.validate()

        def done(result):
            client, user = result
            self.app.client = client
            self.app.git.token = token
            self.app.downloader.api = client
            self.app.config_store.token = token
            self.app.config_store.set("auth_method", "device")
            self.app._on_login_success(user)

        def failed(exc):
            self.device_status.configure(text="获取账号失败：{}".format(exc), fg=T.RED)

        self.app.run_task(work, done=done, error=failed, busy="读取账号信息…")

    def _stop_device(self, message, color=T.MUTED):
        self._cancel_poll()
        self._device = None
        self.device_button.set_enabled(True)
        self.device_button.set_text("重新获取")
        self.device_cancel.set_enabled(False)
        self.device_status.configure(text=message, fg=color)

    def _cancel_device(self):
        self._stop_device("已取消设备流登录")
        self.device_code.configure(text="— — — —")

    def _cancel_poll(self):
        if self._poll_after:
            try:
                self.after_cancel(self._poll_after)
            except Exception:
                pass
            self._poll_after = None

    # ------------------------------------------------------------------
    def on_show(self):
        self._switch_method(self.method.get())
        self.client_field.set(self.app.config_store.get("oauth_client_id", ""))
        token = self.app.config_store.token
        if token:
            self.token_field.set(token)
        if self.app.is_authenticated:
            self.app.show_page("repos")

    def on_hide(self):
        self._cancel_poll()

    def on_logout(self):
        self.token_field.set("")
        self._cancel_device()
        self.browser_status.configure(text="", fg=T.MUTED)
        self._refresh_browser_state()
