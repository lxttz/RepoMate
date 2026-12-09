"""设置中心：授权方式、Git 环境、目录、代理、日志。"""
from __future__ import annotations

import os
import tkinter as tk
from tkinter import filedialog, messagebox

from .. import logger, secure
from ..constants import (APP_NAME_CN, APP_NAME_EN, APP_VERSION, data_dir, logs_dir)
from ..gitengine import find_git, git_version
from ..netcheck import find_working_proxy, local_proxy_candidates
from . import theme as T
from .components import Card, FlatButton, LabeledEntry, ScrollFrame, TextBox


class SettingsPage(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG)
        self.app = app
        self._built_fields = {}
        self._detecting = False
        self._build()

    # ------------------------------------------------------------------
    def _build(self):
        outer = tk.Frame(self, bg=T.BG)
        outer.pack(fill="both", expand=True, padx=24, pady=(4, 16))

        head = tk.Frame(outer, bg=T.BG)
        head.pack(fill="x")
        tk.Label(head, text="所有配置仅保存在本机 · {}".format(data_dir()), bg=T.BG,
                 fg=T.MUTED_DIM, font=T.FONT_TINY).pack(side="left")
        FlatButton(head, "保存配置", kind="primary", padx=20, pady=6,
                   command=self._save).pack(side="right")

        self.scroll = ScrollFrame(outer, bg=T.BG)
        self.scroll.pack(fill="both", expand=True, pady=(12, 0))
        column = self.scroll.inner

        self._build_account(column)
        self._build_git(column)
        self._build_network(column)
        self._build_paths(column)
        self._build_behavior(column)
        self._build_about(column)

    def _section(self, parent, title, subtitle=""):
        card = Card(parent, padding=18, bg=T.SURFACE)
        card.pack(fill="x", pady=(0, 12), padx=(0, 4))
        head = tk.Frame(card.body, bg=T.SURFACE)
        head.pack(fill="x")
        tk.Label(head, text=title, bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(side="left")
        if subtitle:
            tk.Label(head, text=subtitle, bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY).pack(
                side="left", padx=(10, 0))
        return card.body

    # ------------------------------------------------------------------ 授权
    def _build_account(self, parent):
        body = self._section(parent, "账号与授权", "支持浏览器授权、访问令牌与设备流三种方式")

        status_row = tk.Frame(body, bg=T.SURFACE_ALT, highlightthickness=1,
                              highlightbackground=T.BORDER)
        status_row.pack(fill="x", pady=(10, 0))
        inner = tk.Frame(status_row, bg=T.SURFACE_ALT)
        inner.pack(fill="x", padx=14, pady=10)
        self.account_label = tk.Label(inner, text="未登录", bg=T.SURFACE_ALT, fg=T.TEXT_DIM,
                                      font=T.FONT_SMALL, anchor="w")
        self.account_label.pack(side="left")
        self.token_label = tk.Label(inner, text="", bg=T.SURFACE_ALT, fg=T.MUTED_DIM,
                                    font=T.FONT_TINY)
        self.token_label.pack(side="left", padx=(14, 0))
        self.logout_button = FlatButton(inner, "退出登录", kind="secondary", padx=12, pady=4,
                                        font=T.FONT_SMALL, command=lambda: self.app.logout(True))
        self.logout_button.pack(side="right")
        FlatButton(inner, "重新授权", kind="ghost", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: self.app.show_page("login")).pack(side="right", padx=(0, 6))

        form = tk.Frame(body, bg=T.SURFACE)
        form.pack(fill="x", pady=(14, 0))
        form.grid_columnconfigure(0, weight=1)
        form.grid_columnconfigure(1, weight=1)

        self.client_id_field = LabeledEntry(
            form, "OAuth App Client ID（设备流登录使用）", "Iv1.xxxxxxxxxxxx", width=32, bg=T.SURFACE)
        self.client_id_field.grid(row=0, column=0, columnspan=2, sticky="ew")

        tk.Label(body, text="令牌创建地址：GitHub → Settings → Developer settings → "
                            "Personal access tokens，勾选 repo 权限；"
                            "Client ID 在 OAuth Apps 中创建，仅设备流需要。",
                 bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY, anchor="w", justify="left",
                 wraplength=760).pack(fill="x", pady=(10, 0))
        FlatButton(body, "打开令牌管理页", kind="link", padx=0, pady=0, font=T.FONT_TINY,
                   command=lambda: self.app.open_in_browser(
                       "https://github.com/settings/tokens")).pack(anchor="w", pady=(6, 0))

    # ------------------------------------------------------------------ Git
    def _build_git(self, parent):
        body = self._section(parent, "Git 环境", "提交、推送、克隆等本地操作依赖 Git")
        row = tk.Frame(body, bg=T.SURFACE)
        row.pack(fill="x", pady=(10, 0))
        self.git_field = LabeledEntry(row, "git.exe 路径（留空自动探测）",
                                      r"C:\Program Files\Git\cmd\git.exe", width=58, bg=T.SURFACE)
        self.git_field.pack(side="left", fill="x", expand=True)
        buttons = tk.Frame(row, bg=T.SURFACE)
        buttons.pack(side="left", padx=(10, 0), pady=(20, 0))
        FlatButton(buttons, "自动检测", kind="secondary", padx=12, pady=5, font=T.FONT_SMALL,
                   command=self._detect_git).pack(side="left")
        FlatButton(buttons, "浏览…", kind="secondary", padx=12, pady=5, font=T.FONT_SMALL,
                   command=self._browse_git).pack(side="left", padx=(6, 0))

        self.git_status = tk.Label(body, text="", bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL,
                                   anchor="w")
        self.git_status.pack(fill="x", pady=(8, 0))

        FlatButton(body, "下载并安装 Git for Windows", kind="link", padx=0, pady=0,
                   font=T.FONT_TINY, command=lambda: self.app.open_in_browser(
                       "https://git-scm.com/download/win")).pack(anchor="w", pady=(4, 0))

    # ------------------------------------------------------------------ 网络
    def _build_network(self, parent):
        body = self._section(parent, "网络与代理", "推送、克隆走 git 通道，代理需要单独设置")
        self.proxy_field = LabeledEntry(
            body, "HTTPS 代理（留空表示直连）", "http://127.0.0.1:7890", width=44, bg=T.SURFACE)
        self.proxy_field.pack(fill="x", pady=(10, 0))

        proxy_row = tk.Frame(body, bg=T.SURFACE)
        proxy_row.pack(fill="x", pady=(8, 0))
        self.proxy_hint = tk.Label(proxy_row, text="常用端口：v2rayN 10809、Clash 7890",
                                   bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY, anchor="w",
                                   justify="left")
        self.proxy_hint.pack(side="left", fill="x", expand=True)
        self.proxy_detect_btn = FlatButton(proxy_row, "自动检测本机代理", kind="link", padx=6,
                                           pady=0, font=T.FONT_TINY,
                                           command=self._detect_proxy)
        self.proxy_detect_btn.pack(side="right")

        self.insecure_ssl = tk.BooleanVar(value=False)
        tk.Checkbutton(body, text="跳过 HTTPS 证书校验（仅在代理/抓包软件导致证书错误时开启，会降低连接安全性）",
                       variable=self.insecure_ssl, bg=T.SURFACE, fg=T.MUTED,
                       activebackground=T.SURFACE, activeforeground=T.TEXT,
                       selectcolor=T.SURFACE_ALT, font=T.FONT_TINY, bd=0,
                       highlightthickness=0).pack(anchor="w", pady=(8, 0))

        git_row = tk.Frame(body, bg=T.SURFACE)
        git_row.pack(fill="x", pady=(10, 0))
        self.git_proxy_label = tk.Label(git_row, text="", bg=T.SURFACE, fg=T.MUTED_DIM,
                                        font=T.FONT_TINY, anchor="w", wraplength=700,
                                        justify="left")
        self.git_proxy_label.pack(side="left", fill="x", expand=True)
        self.git_proxy_clear = FlatButton(git_row, "清除 Git 代理", kind="link", padx=6, pady=0,
                                          font=T.FONT_TINY, command=self._clear_git_proxy)
        self.git_proxy_clear.pack(side="right")
        FlatButton(git_row, "网络诊断", kind="link", padx=6, pady=0, font=T.FONT_TINY,
                   command=lambda: self.app.show_page("diag")).pack(side="right", padx=(0, 6))

    # ------------------------------------------------------------------ 目录
    def _build_paths(self, parent):
        body = self._section(parent, "默认目录", "下载与克隆时的默认保存位置")
        row = tk.Frame(body, bg=T.SURFACE)
        row.pack(fill="x", pady=(10, 0))
        left = tk.Frame(row, bg=T.SURFACE)
        left.pack(side="left", fill="x", expand=True)
        self.clone_dir_field = LabeledEntry(left, "默认克隆目录", "选择目录", width=40, bg=T.SURFACE)
        self.clone_dir_field.pack(fill="x")
        FlatButton(left, "选择…", kind="secondary", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: self._browse_dir(self.clone_dir_field, "clone_dir")).pack(
            anchor="w", pady=(6, 0))

        right = tk.Frame(row, bg=T.SURFACE)
        right.pack(side="left", fill="x", expand=True, padx=(20, 0))
        self.download_dir_field = LabeledEntry(right, "默认归档下载目录", "选择目录", width=40,
                                               bg=T.SURFACE)
        self.download_dir_field.pack(fill="x")
        FlatButton(right, "选择…", kind="secondary", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: self._browse_dir(self.download_dir_field, "download_dir")).pack(
            anchor="w", pady=(6, 0))

    # ------------------------------------------------------------------ 行为
    def _build_behavior(self, parent):
        body = self._section(parent, "操作习惯", "")
        self.confirm_push = tk.BooleanVar(value=True)
        tk.Checkbutton(body, text="推送前弹出确认提示", variable=self.confirm_push,
                       bg=T.SURFACE, fg=T.MUTED, activebackground=T.SURFACE,
                       activeforeground=T.TEXT, selectcolor=T.SURFACE_ALT, font=T.FONT_SMALL,
                       bd=0, highlightthickness=0).pack(anchor="w", pady=(10, 0))
        self.auto_fetch = tk.BooleanVar(value=False)
        tk.Checkbutton(body, text="打开本地项目时自动 fetch 远程状态", variable=self.auto_fetch,
                       bg=T.SURFACE, fg=T.MUTED, activebackground=T.SURFACE,
                       activeforeground=T.TEXT, selectcolor=T.SURFACE_ALT, font=T.FONT_SMALL,
                       bd=0, highlightthickness=0).pack(anchor="w", pady=(6, 0))

    # ------------------------------------------------------------------ 关于
    def _build_about(self, parent):
        body = self._section(parent, "关于与日志", "排查问题时可查看运行日志")
        tk.Label(body, text="{}（{}）v{} · 运行时无第三方依赖".format(
            APP_NAME_CN, APP_NAME_EN, APP_VERSION), bg=T.SURFACE, fg=T.TEXT_DIM,
            font=T.FONT_SMALL, anchor="w").pack(fill="x", pady=(10, 0))
        row = tk.Frame(body, bg=T.SURFACE)
        row.pack(fill="x", pady=(8, 0))
        FlatButton(row, "打开配置目录", kind="secondary", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: self._open_path(data_dir())).pack(side="left")
        FlatButton(row, "打开日志目录", kind="secondary", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: self._open_path(logs_dir())).pack(side="left", padx=(8, 0))
        FlatButton(row, "刷新日志", kind="ghost", padx=12, pady=4, font=T.FONT_SMALL,
                   command=self._refresh_log).pack(side="right")

        self.log_box = TextBox(body, height=9, bg=T.SURFACE_ALT, wrap="none", editable=False)
        self.log_box.pack(fill="x", pady=(10, 0))

    # ------------------------------------------------------------------ 动作
    def _open_path(self, path):
        try:
            os.makedirs(path, exist_ok=True)
            os.startfile(path)
        except Exception as exc:
            self.app.toast.show("无法打开：{}".format(exc), "error")

    def _browse_git(self):
        path = filedialog.askopenfilename(title="选择 git.exe", parent=self.app,
                                          filetypes=[("git", "git.exe"), ("所有文件", "*.*")])
        if path:
            self.git_field.set(path)
            self._apply_git_path(path)

    def _detect_git(self):
        path = find_git(self.git_field.get())
        if not path:
            self.app.toast.show("未检测到 Git，请先安装 Git for Windows", "error")
            self.git_status.configure(text="未找到 git.exe", fg=T.RED)
            return
        self.git_field.set(path)
        self._apply_git_path(path)
        self.app.toast.show("已找到 Git", "success")

    def _apply_git_path(self, path):
        version = git_version(path)
        self.app.config_store.set("git_path", path)
        self.app.git.git_path = path
        self.app.refresh_git_chip()
        self.git_status.configure(text="{} · {}".format(version or "Git 可用", path), fg=T.GREEN)
        self._refresh_git_proxy()

    def _refresh_git_proxy(self):
        if not self.app.git.available:
            self.git_proxy_label.configure(text="", fg=T.MUTED_DIM)
            self.git_proxy_clear.set_enabled(False)
            return
        proxy = (self.app.git.global_config("http.proxy")
                 or self.app.git.global_config("https.proxy"))
        if proxy:
            self.git_proxy_label.configure(
                text="Git 全局代理：{}（若该代理已关闭，推送/拉取会连接失败，可点击右侧清除）".format(proxy),
                fg=T.YELLOW)
            self.git_proxy_clear.set_enabled(True)
        else:
            self.git_proxy_label.configure(text="Git 全局代理：未配置（直接连接）", fg=T.MUTED_DIM)
            self.git_proxy_clear.set_enabled(False)

    def _clear_git_proxy(self):
        proxy = (self.app.git.global_config("http.proxy")
                 or self.app.git.global_config("https.proxy"))
        if not proxy:
            self._refresh_git_proxy()
            return
        confirmed = messagebox.askyesno(
            "清除 Git 代理",
            "将从 Git 全局配置中删除 http.proxy / https.proxy：\n{}\n\n"
            "如果你确实需要通过该代理访问 GitHub，请不要清除。\n确定继续吗？".format(proxy),
            parent=self.app,
        )
        if not confirmed:
            return
        self.app.git.unset_global_config("http.proxy")
        self.app.git.unset_global_config("https.proxy")
        self._refresh_git_proxy()
        self.app.toast.show("已清除 Git 代理配置，将直接连接 GitHub", "success")
        self.app.set_status("已清除 Git 代理配置", "ok")

    def _detect_proxy(self):
        if self._detecting:
            return
        self._detecting = True
        self.proxy_detect_btn.set_enabled(False)
        self.proxy_hint.configure(text="正在检测本机代理端口…", fg=T.MUTED)

        def work():
            return find_working_proxy(
                local_proxy_candidates(), insecure=True,
                progress=lambda text: self.app.post(self.proxy_hint.configure,
                                                    text="正在检测：{}".format(text)))

        def done(result):
            self._detecting = False
            self.proxy_detect_btn.set_enabled(True)
            proxy, _detail = result
            if proxy:
                self.proxy_field.set(proxy)
                self.proxy_hint.configure(
                    text="已找到可用代理 {}，点击右上角「保存配置」后生效".format(proxy),
                    fg=T.GREEN)
                self.app.set_status("已检测到可用代理 {}".format(proxy), "ok")
            else:
                self.proxy_hint.configure(
                    text="没有找到可用的本机代理：请先启动代理软件并开启 HTTP 代理",
                    fg=T.YELLOW)
                self.app.set_status("未检测到可用代理", "warn")

        def error(exc):
            self._detecting = False
            self.proxy_detect_btn.set_enabled(True)
            self.proxy_hint.configure(text="检测失败：{}".format(exc), fg=T.YELLOW)

        self.app.run_task(work, done=done, error=error, busy="正在检测本机代理…")

    def _browse_dir(self, field, key):
        current = field.get() or os.path.expanduser("~")
        path = filedialog.askdirectory(title="选择目录", initialdir=current, parent=self.app)
        if path:
            field.set(path)
            self.app.config_store.set(key, path)

    def _refresh_log(self):
        self.log_box.set_text(logger.tail(300))

    def _save(self):
        config = self.app.config_store
        config.set("oauth_client_id", self.client_id_field.get(), save=False)
        config.set("proxy", self.proxy_field.get(), save=False)
        config.set("git_path", self.git_field.get(), save=False)
        config.set("clone_dir", self.clone_dir_field.get(), save=False)
        config.set("download_dir", self.download_dir_field.get(), save=False)
        config.set("confirm_before_push", self.confirm_push.get(), save=False)
        config.set("auto_fetch", self.auto_fetch.get(), save=False)
        config.set("insecure_ssl", self.insecure_ssl.get(), save=False)
        config.save()
        self.app.refresh_engines()
        self.app.toast.show("配置已保存", "success")
        self.app.set_status("配置已保存", "ok")

    # ------------------------------------------------------------------
    def on_show(self, **kwargs):
        config = self.app.config_store
        self.client_id_field.set(config.get("oauth_client_id", ""))
        self.proxy_field.set(config.get("proxy", ""))
        self.git_field.set(config.get("git_path", "") or find_git())
        self.clone_dir_field.set(config.get("clone_dir", ""))
        self.download_dir_field.set(config.get("download_dir", ""))
        self.confirm_push.set(bool(config.get("confirm_before_push", True)))
        self.auto_fetch.set(bool(config.get("auto_fetch", False)))
        self.insecure_ssl.set(bool(config.get("insecure_ssl", False)))

        if self.app.is_authenticated and self.app.user:
            self.account_label.configure(
                text="已登录：{} (@{})".format(self.app.user.get("name") or self.app.user.get("login"),
                                              self.app.user.get("login")), fg=T.GREEN)
            self.logout_button.set_enabled(True)
        else:
            self.account_label.configure(text="未登录，请先完成 GitHub 授权", fg=T.YELLOW)
            self.logout_button.set_enabled(False)
        token = config.token
        method = {"device": "设备流", "browser": "浏览器授权"}.get(
            config.get("auth_method"), "访问令牌")
        self.token_label.configure(text="{} · {}".format(method, secure.mask(token)) if token else "本机未保存令牌")

        path = find_git(self.git_field.get())
        if path:
            self.git_status.configure(text="{} · {}".format(git_version(path) or "Git 可用", path),
                                      fg=T.GREEN)
        else:
            self.git_status.configure(text="未检测到 Git，本地提交与克隆不可用（可使用 ZIP 下载）",
                                      fg=T.YELLOW)
        self._refresh_git_proxy()
        self._refresh_log()

    def on_hide(self):
        pass

    def on_logout(self):
        self.account_label.configure(text="未登录，请先完成 GitHub 授权", fg=T.YELLOW)
        self.token_label.configure(text="本机未保存令牌")
        self.logout_button.set_enabled(False)
