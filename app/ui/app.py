"""主窗口、页面路由、后台任务调度。"""
from __future__ import annotations

import os
import queue
import threading
import tkinter as tk
from tkinter import messagebox

from .. import logger
from ..api import GitHubClient, GitHubError
from ..config import Config
from ..constants import APP_NAME_CN, APP_NAME_EN, APP_VERSION, icon_file
from ..downloader import DownloadService
from ..gitengine import GitEngine, git_version
from . import theme as T
from .components import Chip, FlatButton, Toast


class NavItem(tk.Frame):
    def __init__(self, master, key, label, icon, command):
        super().__init__(master, bg=T.DEEP, cursor="hand2")
        self.key = key
        self.command = command
        self.active = False
<<<<<<< HEAD
        self._hover = False
=======
        self._flash_timers = []
>>>>>>> 66c4077 (左侧功能去修改)
        self.bar = tk.Frame(self, bg=T.DEEP, width=3)
        self.bar.pack(side="left", fill="y")
        self.row = tk.Frame(self, bg=T.DEEP)
        self.row.pack(side="left", fill="both", expand=True, padx=(10, 12), pady=8)
        self.icon = tk.Canvas(self.row, width=18, height=18, bg=T.DEEP, highlightthickness=0)
        self.icon.pack(side="left")
        self.icon_id = icon
        self.label = tk.Label(self.row, text=label, bg=T.DEEP, fg=T.MUTED, font=T.FONT_BODY,
                              anchor="w")
        self.label.pack(side="left", padx=(9, 0))
<<<<<<< HEAD
        self._draw(icon, T.MUTED)
        for widget in (self, self.row, self.label, self.icon):
            widget.bind("<Button-1>", self._click)
            widget.bind("<Enter>", self._enter)
            widget.bind("<Leave>", self._leave)
=======
        self.flash_line = tk.Frame(self.row, bg=T.DEEP, height=2)
        self.flash_line.place(relx=0, rely=1, relwidth=1, height=2)
        self._draw(icon, T.MUTED)
        for widget in (self, self.row, self.label, self.icon):
            widget.bind("<Button-1>", self._click)
>>>>>>> 66c4077 (左侧功能去修改)
        self.configure(height=38)

    def _draw(self, kind, color):
        self.icon.delete("all")
        if kind == "repos":
            self.icon.create_rectangle(2, 3, 15, 16, outline=color, width=1)
            self.icon.create_line(5, 7, 12, 7, fill=color)
            self.icon.create_line(5, 10, 12, 10, fill=color)
            self.icon.create_line(5, 13, 10, 13, fill=color)
        elif kind == "workspace":
            self.icon.create_line(9, 15, 9, 4, fill=color, width=1)
            self.icon.create_line(5, 8, 9, 4, fill=color, width=1)
            self.icon.create_line(13, 8, 9, 4, fill=color, width=1)
            self.icon.create_line(3, 16, 15, 16, fill=color)
        elif kind == "history":
            self.icon.create_oval(2, 2, 16, 16, outline=color, width=1)
            self.icon.create_line(9, 9, 9, 5, fill=color)
            self.icon.create_line(9, 9, 12, 11, fill=color)
        elif kind == "download":
            self.icon.create_line(9, 3, 9, 13, fill=color, width=1)
            self.icon.create_line(5, 9, 9, 13, fill=color, width=1)
            self.icon.create_line(13, 9, 9, 13, fill=color, width=1)
            self.icon.create_line(3, 16, 15, 16, fill=color)
        elif kind == "settings":
            self.icon.create_oval(4, 4, 14, 14, outline=color, width=1)
            self.icon.create_oval(7, 7, 11, 11, outline=color, width=1)
            self.icon.create_line(9, 1, 9, 4, fill=color)
            self.icon.create_line(9, 14, 9, 17, fill=color)
            self.icon.create_line(1, 9, 4, 9, fill=color)
            self.icon.create_line(14, 9, 17, 9, fill=color)
        elif kind == "diag":
            self.icon.create_oval(2, 2, 16, 16, outline=color, width=1)
            self.icon.create_oval(6, 2, 12, 16, outline=color, width=1)
            self.icon.create_line(2, 9, 16, 9, fill=color)
        elif kind == "login":
            self.icon.create_oval(3, 2, 15, 14, outline=color, width=1)
            self.icon.create_arc(5, 10, 13, 20, start=0, extent=180, style="arc", outline=color)

<<<<<<< HEAD
    def _paint(self, bg, fg):
        for widget in (self, self.row, self.label, self.icon):
            widget.configure(bg=bg)
        self.label.configure(fg=fg)
        self._draw(self.icon_id, fg)

    def set_active(self, active: bool):
        self.active = active
        if active:
            self.bar.configure(bg=T.GREEN)
            self._paint(T.SURFACE_ALT, T.TEXT)
        else:
            self.bar.configure(bg=T.DEEP)
            self._paint(T.DEEP, T.MUTED)

    def _enter(self, _event=None):
        self._hover = True
        if not self.active:
            self._paint(T.SURFACE, T.TEXT_DIM)

    def _leave(self, _event=None):
        self._hover = False
        if not self.active:
            self._paint(T.DEEP, T.MUTED)

    def _click(self, _event=None):
=======
    def set_active(self, active: bool):
        self.active = active

    def _set_click_style(self, bar_color, icon_color, line_color):
        self.bar.configure(bg=bar_color)
        for item_id in self.icon.find("all"):
            for option in ("fill", "outline"):
                try:
                    self.icon.itemconfigure(item_id, **{option: icon_color})
                except tk.TclError:
                    pass
        self.flash_line.configure(bg=line_color)

    def _reset_click_style(self):
        self._flash_timers.clear()
        self._set_click_style(T.DEEP, T.MUTED, T.DEEP)

    def _flash(self):
        for timer in self._flash_timers:
            try:
                self.after_cancel(timer)
            except tk.TclError:
                pass
        self._flash_timers.clear()
        self._set_click_style(T.GREEN, T.TEXT, T.GREEN)
        self._flash_timers.append(
            self.after(140, lambda: self._set_click_style(T.GREEN_DARK, T.TEXT_DIM,
                                                          T.GREEN_DARK)))
        self._flash_timers.append(self.after(320, self._reset_click_style))

    def _click(self, _event=None):
        self._flash()
>>>>>>> 66c4077 (左侧功能去修改)
        self.command(self.key)


class App(tk.Tk):
    PAGE_META = {
        "login": ("授权登录", "使用浏览器授权或访问令牌登录"),
        "repos": ("仓库浏览", "查看账号下的所有仓库、分支、提交与文件"),
        "history": ("版本历史", "浏览远程提交记录，下载任意历史版本或回退远程分支"),
        "workspace": ("本地提交", "把本地项目提交并上传到已创建的 GitHub 仓库"),
        "download": ("下载中心", "按仓库地址克隆或下载任意版本，自定义保存位置"),
        "diag": ("网络诊断", "检测本机到 GitHub 的连通性，定位推送与登录失败的原因"),
        "settings": ("设置中心", "授权方式、Git 路径、下载目录、代理与日志"),
    }

    def __init__(self):
        super().__init__()
        self.config_store = Config()
        self.client = GitHubClient(self.config_store.token, self.config_store.get("proxy", ""),
                                   self.config_store.get("insecure_ssl", False))
        self.git = GitEngine(self.config_store.get("git_path", ""), self.config_store.token,
                             self.config_store.get("proxy", ""))
        self.downloader = DownloadService(self.client, self.git)
        self.user = None
        self.current_repo = None
        self._queue = queue.Queue()
        self._busy_count = 0
        self._pages = {}
        self._nav_items = {}
        self._current = None

        self.title("{} · {}".format(APP_NAME_CN, APP_NAME_EN))
        self.configure(bg=T.BG)
        self.minsize(1120, 720)
        self._apply_icon()
        self._center_window(self.config_store.get("window_geometry", "1280x820"))

        T.apply(self)
        self.toast = Toast(self)
        self._build_layout()
        self._register_pages()
        self._drain_queue()
        self.report_callback_exception = self._handle_exception
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.after(200, self._restore_session)

    # ------------------------------------------------------------------ 基础
    def _apply_icon(self):
        path = icon_file()
        try:
            if os.path.exists(path):
                self._icon_image = tk.PhotoImage(file=path)
                self.iconphoto(True, self._icon_image)
        except Exception:
            pass

    def _center_window(self, geometry):
        width, height = 1280, 820
        try:
            parts = geometry.lower().split("x")
            width, height = int(parts[0]), int(parts[1].split("+")[0])
        except Exception:
            pass
        screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
        width = min(width, screen_w - 80)
        height = min(height, screen_h - 100)
        x = max(0, (screen_w - width) // 2)
        y = max(0, (screen_h - height) // 2 - 20)
        self.geometry("{}x{}+{}+{}".format(width, height, x, y))

    def _build_layout(self):
        self.grid_rowconfigure(1, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self.sidebar = tk.Frame(self, bg=T.DEEP, width=216)
        self.sidebar.grid(row=0, column=0, rowspan=3, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self._build_sidebar()

        self.header = tk.Frame(self, bg=T.BG, height=78)
        self.header.grid(row=0, column=1, sticky="ew")
        self.header.grid_propagate(False)
        self.header.grid_columnconfigure(0, weight=1)
        self.header.grid_rowconfigure(0, weight=1)
        left = tk.Frame(self.header, bg=T.BG)
        left.grid(row=0, column=0, sticky="w", padx=26, pady=(13, 0))
        self.title_label = tk.Label(left, text="仓库浏览", bg=T.BG, fg=T.TEXT, font=T.FONT_H1,
                                    anchor="w")
        self.title_label.pack(anchor="w")
        self.subtitle_label = tk.Label(left, text="", bg=T.BG, fg=T.MUTED, font=T.FONT_SMALL,
                                       anchor="w")
        self.subtitle_label.pack(anchor="w", pady=(3, 0))
        separator = tk.Frame(self.header, bg=T.BORDER, height=1)
        separator.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(6, 0))

        right = tk.Frame(self.header, bg=T.BG)
        right.grid(row=0, column=1, sticky="e", padx=24, pady=(12, 0))
        self.user_chip = tk.Frame(right, bg=T.BG)
        self.user_chip.pack(side="right")
        self.avatar = tk.Canvas(self.user_chip, width=34, height=34, bg=T.BG, highlightthickness=0,
                                cursor="hand2")
        self.avatar.pack(side="left")
        info = tk.Frame(self.user_chip, bg=T.BG)
        info.pack(side="left", padx=(9, 10))
        self.user_name = tk.Label(info, text="未登录", bg=T.BG, fg=T.TEXT_DIM, font=T.FONT_BOLD,
                                  anchor="w")
        self.user_name.pack(anchor="w")
        self.user_sub = tk.Label(info, text="点击授权登录", bg=T.BG, fg=T.MUTED_DIM, font=T.FONT_TINY,
                                 anchor="w")
        self.user_sub.pack(anchor="w")
        for widget in (self.user_chip, self.avatar, info, self.user_name, self.user_sub):
            widget.bind("<Button-1>", lambda _e: self.show_page("settings"))
        self._draw_avatar("?")

        self.content = tk.Frame(self, bg=T.BG)
        self.content.grid(row=1, column=1, sticky="nsew")
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        self.statusbar = tk.Frame(self, bg=T.DEEP, height=26)
        self.statusbar.grid(row=2, column=1, sticky="ew")
        self.statusbar.grid_propagate(False)
        self.status_label = tk.Label(self.statusbar, text="就绪", bg=T.DEEP, fg=T.MUTED,
                                     font=T.FONT_TINY, anchor="w")
        self.status_label.pack(side="left", padx=18)
        self.rate_label = tk.Label(self.statusbar, text="", bg=T.DEEP, fg=T.MUTED_DIM,
                                   font=T.FONT_TINY)
        self.rate_label.pack(side="right", padx=(0, 8))
        tk.Label(self.statusbar, text="v{}".format(APP_VERSION), bg=T.DEEP, fg=T.MUTED_DIM,
                 font=T.FONT_TINY).pack(side="right", padx=12)

    def _build_sidebar(self):
        brand = tk.Frame(self.sidebar, bg=T.DEEP, height=78)
        brand.pack(fill="x")
        brand.pack_propagate(False)
        logo = tk.Canvas(brand, width=34, height=34, bg=T.DEEP, highlightthickness=0)
        logo.pack(side="left", padx=(18, 10), pady=(20, 0))
        logo.create_rectangle(2, 2, 32, 32, outline=T.GREEN, width=2, fill="#0f2a1a")
        logo.create_line(11, 24, 11, 14, fill=T.GREEN, width=2)
        logo.create_line(23, 24, 23, 17, fill=T.GREEN, width=2)
        logo.create_line(11, 14, 23, 17, fill=T.GREEN, width=2)
        logo.create_oval(8, 22, 14, 28, fill=T.GREEN, outline=T.GREEN)
        logo.create_oval(20, 22, 26, 28, fill="#3fb950", outline="#3fb950")
        logo.create_oval(8, 10, 14, 16, fill="#3fb950", outline="#3fb950")
        text_box = tk.Frame(brand, bg=T.DEEP)
        text_box.pack(side="left", pady=(18, 0))
        tk.Label(text_box, text=APP_NAME_CN, bg=T.DEEP, fg=T.TEXT, font=T.FONT_H2).pack(anchor="w")
        tk.Label(text_box, text=APP_NAME_EN, bg=T.DEEP, fg=T.MUTED_DIM,
                 font=T.FONT_TINY).pack(anchor="w")

        tk.Label(self.sidebar, text="工作台", bg=T.DEEP, fg=T.MUTED_DIM, font=T.FONT_TINY).pack(
            anchor="w", padx=22, pady=(18, 6))

        items = [
            ("repos", "仓库浏览", "repos"),
            ("history", "版本历史", "history"),
            ("workspace", "本地提交", "workspace"),
            ("download", "下载中心", "download"),
            ("diag", "网络诊断", "diag"),
            ("settings", "设置中心", "settings"),
        ]
        for key, label, icon in items:
            item = NavItem(self.sidebar, key, label, icon, self._on_nav)
            item.pack(fill="x", padx=10, pady=1)
            self._nav_items[key] = item

        footer = tk.Frame(self.sidebar, bg=T.DEEP)
        footer.pack(side="bottom", fill="x", padx=18, pady=14)
        self.conn_chip = Chip(footer, "未连接 GitHub", T.MUTED_DIM, bg=T.DEEP)
        self.conn_chip.pack(anchor="w", pady=(0, 6))
        self.git_chip = Chip(footer, "Git 未安装", T.MUTED_DIM, bg=T.DEEP)
        self.git_chip.pack(anchor="w", pady=(0, 6))
        tk.Label(footer, text="{} v{}".format(APP_NAME_EN, APP_VERSION), bg=T.DEEP,
                 fg=T.MUTED_DIM, font=T.FONT_TINY).pack(anchor="w")
        self.refresh_git_chip()

    def _register_pages(self):
        from .view_login import LoginPage
        from .view_repos import ReposPage
        from .view_detail import DetailPage
        from .view_workspace import WorkspacePage
        from .view_download import DownloadPage
        from .view_diag import DiagPage
        from .view_settings import SettingsPage

        pages = {
            "login": LoginPage,
            "repos": ReposPage,
            "history": DetailPage,
            "workspace": WorkspacePage,
            "download": DownloadPage,
            "diag": DiagPage,
            "settings": SettingsPage,
        }
        for key, cls in pages.items():
            frame = cls(self.content, self)
            frame.grid(row=0, column=0, sticky="nsew")
            self._pages[key] = frame

        self.show_page("login")

    # ------------------------------------------------------------------ 页面
    def _on_nav(self, key):
        self.show_page(key)

    def show_page(self, key, **kwargs):
        page = self._pages.get(key)
        if page is None:
            return
        if key not in ("login", "settings", "download", "diag") and not self.is_authenticated:
            self.toast.show("请先完成 GitHub 授权登录", "warn")
            self.show_page("login")
            return
        if key == "history" and not self.current_repo:
            self.toast.show("请先在「仓库浏览」中选择一个仓库", "warn")
            self.show_page("repos")
            return
        if self._current is not None and self._current is not page:
            try:
                if hasattr(self._current, "on_hide"):
                    self._current.on_hide()
            except Exception as exc:
                logger.error("页面隐藏失败", exc)
        self._current = page
        page.tkraise()
        for nav_key, item in self._nav_items.items():
            item.set_active(nav_key == key)
        title, subtitle = self.PAGE_META.get(key, ("", ""))
        self.title_label.configure(text=title)
        self.subtitle_label.configure(text=subtitle)
        self.config_store.set("last_page", key, save=False)
        try:
            page.on_show(**kwargs)
        except Exception as exc:
            logger.error("页面加载失败：{}".format(key), exc)
            self.toast.show("页面加载失败：{}".format(exc), "error")

    # ------------------------------------------------------------------ 会话
    def _restore_session(self):
        if not self.config_store.has_token:
            self.set_status("尚未授权，请先登录 GitHub")
            return
        self.set_status("正在验证已有授权…")
        token = self.config_store.token

        def work():
            client = GitHubClient(token, self.config_store.get("proxy", ""),
                                  self.config_store.get("insecure_ssl", False))
            return client, client.validate()

        def done(result):
            client, user = result
            self.client = client
            self.git.token = token
            self.downloader.api = client
            self._on_login_success(user, silent=True)

        def failed(exc):
            self.set_status("授权已失效，请重新登录")
            self.toast.show("已有授权失效：{}".format(exc), "warn")
            self.show_page("login")

        self.run_task(work, done=done, error=failed, busy="验证授权…")

    @property
    def is_authenticated(self) -> bool:
        return bool(self.user)

    def _on_login_success(self, user, silent=False):
        self.user = user
        self.config_store.set("last_user", user.get("login", ""))
        self.conn_chip.set("已连接 · {}".format(user.get("login", "")), T.GREEN)
        self.user_name.configure(text=user.get("name") or user.get("login") or "GitHub 用户")
        self.user_sub.configure(text="@{}".format(user.get("login", "")))
        self._draw_avatar((user.get("login") or "?")[:2].upper())
        self.refresh_git_chip()
        self.set_status("已登录：{}".format(user.get("login", "")))
        self.after(60, lambda: self.show_page("repos"))
        if not silent:
            self.toast.show("授权成功，欢迎回来 {}".format(user.get("login", "")), "success")

    def logout(self, ask=True):
        if ask and not messagebox.askyesno("退出登录", "确定要清除本机保存的 GitHub 授权吗？", parent=self):
            return
        self.config_store.clear_token()
        self.config_store.set("last_user", "")
        self.client = GitHubClient("", self.config_store.get("proxy", ""),
                                   self.config_store.get("insecure_ssl", False))
        self.git.token = ""
        self.downloader.api = self.client
        self.user = None
        self.current_repo = None
        self.conn_chip.set("未连接 GitHub", T.MUTED_DIM)
        self.user_name.configure(text="未登录")
        self.user_sub.configure(text="点击授权登录")
        self._draw_avatar("?")
        for page in self._pages.values():
            if hasattr(page, "on_logout"):
                page.on_logout()
        self.show_page("login")
        self.toast.show("已退出登录", "info")

    def _draw_avatar(self, initials):
        self.avatar.delete("all")
        self.avatar.create_oval(1, 1, 33, 33, fill=T.SURFACE_ALT, outline=T.BORDER_LIGHT)
        self.avatar.create_text(17, 17, text=initials or "?", fill=T.TEXT_DIM,
                                font=(T.FONT_FAMILY, 10, "bold"))

    def refresh_git_chip(self):
        self.git.git_path = self.config_store.get("git_path", "") or self.git.git_path
        if self.git.available:
            version = git_version(self.git.git_path)
            text = version.replace("git version", "Git") if version else "Git 可用"
            self.git_chip.set(text[:26], T.GREEN)
        else:
            self.git_chip.set("Git 未安装 · 使用 ZIP 模式", T.YELLOW)

    def refresh_engines(self):
        self.client = GitHubClient(self.config_store.token, self.config_store.get("proxy", ""),
                                   self.config_store.get("insecure_ssl", False))
        self.git = GitEngine(self.config_store.get("git_path", ""), self.config_store.token,
                             self.config_store.get("proxy", ""))
        self.downloader = DownloadService(self.client, self.git)
        self.refresh_git_chip()

    # ------------------------------------------------------------------ 状态
    def set_status(self, text, kind="info"):
        colors = {"info": T.MUTED, "busy": T.ACCENT, "ok": T.GREEN, "error": T.RED, "warn": T.YELLOW}
        self.status_label.configure(text=text, fg=colors.get(kind, T.MUTED))

    def update_rate(self):
        remaining = self.client.rate_limit_remaining
        if remaining is None:
            self.rate_label.configure(text="")
        else:
            self.rate_label.configure(text="API 剩余 {}".format(remaining))

    # ------------------------------------------------------------------ 任务
    def post(self, fn, *args, **kwargs):
        self._queue.put((fn, args, kwargs))

    def _drain_queue(self):
        while True:
            try:
                fn, args, kwargs = self._queue.get_nowait()
            except queue.Empty:
                break
            try:
                fn(*args, **kwargs)
            except Exception as exc:
                logger.error("UI 回调异常", exc)
        self.update_rate()
        self.after(40, self._drain_queue)

    def run_task(self, work, done=None, error=None, busy=None):
        if busy:
            self.set_status(busy, "busy")
        self._busy_count += 1

        def runner():
            try:
                result = work()
            except Exception as exc:
                self.post(self._task_failed, exc, error, busy)
            else:
                self.post(self._task_done, result, done, busy)

        threading.Thread(target=runner, daemon=True, name="repomate-task").start()

    def _task_done(self, result, done, busy):
        self._busy_count = max(0, self._busy_count - 1)
        if self._busy_count == 0:
            self.set_status("就绪", "info")
        if done:
            try:
                done(result)
            except Exception as exc:
                logger.error("任务回调异常", exc)
                self.toast.show("处理结果时出错：{}".format(exc), "error")

    def _task_failed(self, exc, error, busy):
        self._busy_count = max(0, self._busy_count - 1)
        if self._busy_count == 0:
            self.set_status("操作失败", "error")
        if isinstance(exc, GitHubError):
            logger.warn("任务失败：{}".format(exc))
        else:
            logger.error("任务失败", exc)
        if error:
            try:
                error(exc)
                return
            except Exception as err:
                logger.error("错误回调异常", err)
        self.toast.show(str(exc) or "操作失败", "error")

    def _handle_exception(self, exc_type, exc_value, exc_tb):
        logger.error("未捕获异常", exc_value)
        self.toast.show("发生异常：{}".format(exc_value), "error")

    def on_repo_selected(self, repo):
        self.current_repo = repo
        self.config_store.add_recent(repo.get("full_name", ""))
        if repo.get("full_name"):
            self.config_store.set("preferred_branch", repo.get("default_branch") or "main", save=False)
        self.show_page("history", repo=repo)

    def open_in_browser(self, url):
        if not url:
            return
        try:
            os.startfile(url)
        except Exception:
            self.toast.show("无法打开浏览器：{}".format(url), "error")

    def _on_close(self):
        try:
            self.config_store.set("window_geometry", self.geometry().split("+")[0])
        except Exception:
            pass
        self.config_store.save()
        self.destroy()
