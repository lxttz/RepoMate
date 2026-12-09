"""仓库浏览页：搜索、筛选、分页，进入详情或直接下载。"""
from __future__ import annotations

import time
import tkinter as tk
from tkinter import ttk

from ..constants import GITHUB_WEB
from . import theme as T
from .components import Badge, EmptyState, FlatButton, ScrollFrame

LANG_COLORS = {
    "Python": "#3572A5", "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Java": "#b07219",
    "C": "#555555", "C++": "#f34b7d", "C#": "#178600", "Go": "#00ADD8", "Rust": "#dea584",
    "HTML": "#e34c26", "CSS": "#563d7c", "Shell": "#89e051", "Vue": "#41b883", "PHP": "#4F5D95",
    "Ruby": "#701516", "Swift": "#F05138", "Kotlin": "#A97BFF", "Dart": "#00B4AB",
    "Jupyter Notebook": "#DA5B0B", "Dockerfile": "#384d54", "Makefile": "#427819",
}


def human_size(kb) -> str:
    try:
        size = float(kb or 0)
    except (TypeError, ValueError):
        size = 0.0
    if size >= 1024:
        return "{:.1f} MB".format(size / 1024)
    return "{:.0f} KB".format(size)


def human_date(value: str) -> str:
    if not value:
        return ""
    try:
        parsed = time.strptime(value.replace("Z", ""), "%Y-%m-%dT%H:%M:%S")
        return time.strftime("%Y-%m-%d", parsed)
    except ValueError:
        return value[:10]


class RepoRow(tk.Frame):
    def __init__(self, master, repo, on_open, on_download, on_browser):
        super().__init__(master, bg=T.SURFACE, highlightthickness=1, highlightbackground=T.BORDER)
        self.repo = repo
        self._hover = False
        body = tk.Frame(self, bg=T.SURFACE)
        body.pack(fill="both", expand=True, padx=16, pady=12)

        top = tk.Frame(body, bg=T.SURFACE)
        top.pack(fill="x")
        name = tk.Label(top, text=repo.get("name") or repo.get("full_name", ""), bg=T.SURFACE,
                        fg=T.TEXT, font=T.FONT_H3, cursor="hand2")
        name.pack(side="left")
        if repo.get("private"):
            Badge(top, "私有", T.YELLOW).pack(side="left", padx=(8, 0))
        else:
            Badge(top, "公开", T.GREEN).pack(side="left", padx=(8, 0))
        if repo.get("archived"):
            Badge(top, "已归档", T.MUTED).pack(side="left", padx=(6, 0))
        if repo.get("fork"):
            Badge(top, "Fork", T.PURPLE).pack(side="left", padx=(6, 0))

        actions = tk.Frame(top, bg=T.SURFACE)
        actions.pack(side="right")
        FlatButton(actions, "下载", kind="secondary", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: on_download(repo)).pack(side="right")
        FlatButton(actions, "浏览", kind="accent", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: on_open(repo)).pack(side="right", padx=(0, 8))

        desc = repo.get("description") or "暂无仓库简介"
        tk.Label(body, text=desc, bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL, anchor="w",
                 justify="left", wraplength=780).pack(fill="x", pady=(6, 8))

        meta = tk.Frame(body, bg=T.SURFACE)
        meta.pack(fill="x")
        language = repo.get("language")
        if language:
            tag = tk.Frame(meta, bg=T.SURFACE)
            tag.pack(side="left")
            dot = tk.Canvas(tag, width=9, height=9, bg=T.SURFACE, highlightthickness=0)
            dot.create_oval(1, 1, 8, 8, fill=LANG_COLORS.get(language, T.MUTED), outline="")
            dot.pack(side="left")
            tk.Label(tag, text=language, bg=T.SURFACE, fg=T.MUTED, font=T.FONT_TINY).pack(
                side="left", padx=(5, 14))
        for text in (
            "★ {}".format(repo.get("stargazers_count", 0)),
            "分支 {}".format(repo.get("forks_count", 0)),
            "默认 {}".format(repo.get("default_branch", "main")),
            "{} 更新".format(human_date(repo.get("updated_at", ""))),
            human_size(repo.get("size")),
        ):
            tk.Label(meta, text=text, bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY).pack(
                side="left", padx=(0, 14))

        for widget in (self, body, top, meta):
            widget.bind("<Enter>", self._enter)
            widget.bind("<Leave>", self._leave)
        name.bind("<Button-1>", lambda _e: on_open(repo))
        self.bind("<Double-1>", lambda _e: on_open(repo))
        for widget in (body, top, meta):
            widget.bind("<Double-1>", lambda _e: on_open(repo))
        browser_link = tk.Label(meta, text="在浏览器打开", bg=T.SURFACE, fg=T.ACCENT,
                                font=T.FONT_TINY, cursor="hand2")
        browser_link.pack(side="right")
        browser_link.bind("<Button-1>", lambda _e: on_browser(repo))

    def _enter(self, _event=None):
        self._hover = True
        self.configure(highlightbackground=T.BORDER_LIGHT, bg=T.SURFACE_ALT)
        for child in self.winfo_children():
            _recolor(child, T.SURFACE_ALT)

    def _leave(self, _event=None):
        self._hover = False
        self.configure(highlightbackground=T.BORDER, bg=T.SURFACE)
        for child in self.winfo_children():
            _recolor(child, T.SURFACE)


def _recolor(widget, color):
    try:
        if widget.cget("bg") in (T.SURFACE, T.SURFACE_ALT):
            widget.configure(bg=color)
    except tk.TclError:
        pass
    for child in widget.winfo_children():
        _recolor(child, color)


class ReposPage(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG)
        self.app = app
        self.repos = []
        self.page = 1
        self.has_next = False
        self.total = None
        self._search_after = None
        self._loaded = False
        self._build()

    # ------------------------------------------------------------------
    def _build(self):
        outer = tk.Frame(self, bg=T.BG)
        outer.pack(fill="both", expand=True, padx=24, pady=(6, 18))

        toolbar = tk.Frame(outer, bg=T.BG)
        toolbar.pack(fill="x")

        self.search_var = tk.StringVar()
        search_wrap = tk.Frame(toolbar, bg=T.BG)
        search_wrap.pack(side="left")
        self.search_entry = ttk.Entry(search_wrap, textvariable=self.search_var, width=32,
                                      font=T.FONT_SMALL)
        self.search_entry.pack(side="left")
        self._placeholder = "搜索仓库名称…"
        self._placeholder_active = True
        self.search_var.set(self._placeholder)
        self.search_entry.configure(foreground=T.MUTED_DIM)
        self.search_entry.bind("<FocusIn>", self._search_focus_in)
        self.search_entry.bind("<FocusOut>", self._search_focus_out)
        self.search_entry.bind("<Return>", lambda _e: self.reload(reset_page=True))
        self.search_var.trace_add("write", lambda *_a: self._on_search_change())

        self.scope_var = tk.StringVar(value="all")
        scope = ttk.Combobox(toolbar, textvariable=self.scope_var, state="readonly", width=10,
                             values=["全部仓库", "我的仓库", "公开仓库", "私有仓库", "星标仓库"],
                             font=T.FONT_SMALL)
        scope.set("全部仓库")
        scope.pack(side="left", padx=(16, 0))
        scope.bind("<<ComboboxSelected>>", lambda _e: self.reload(reset_page=True))
        self.scope_box = scope

        self.sort_var = tk.StringVar(value="最近更新")
        sort = ttk.Combobox(toolbar, textvariable=self.sort_var, state="readonly", width=10,
                            values=["最近更新", "最新创建", "名称", "最近推送"], font=T.FONT_SMALL)
        sort.pack(side="left", padx=(8, 0))
        sort.bind("<<ComboboxSelected>>", lambda _e: self.reload(reset_page=True))
        self.sort_box = sort

        FlatButton(toolbar, "刷新", kind="secondary", padx=14, pady=5, font=T.FONT_SMALL,
                   command=lambda: self.reload()).pack(side="left", padx=(8, 0))

        self.count_label = tk.Label(toolbar, text="", bg=T.BG, fg=T.MUTED, font=T.FONT_TINY)
        self.count_label.pack(side="right", padx=(0, 4))

        self.list_frame = ScrollFrame(outer, bg=T.BG)
        self.list_frame.pack(fill="both", expand=True, pady=(14, 0))

        pager = tk.Frame(outer, bg=T.BG)
        pager.pack(fill="x", pady=(12, 0))
        self.prev_button = FlatButton(pager, "上一页", kind="secondary", padx=14, pady=5,
                                      font=T.FONT_SMALL, command=lambda: self.change_page(-1))
        self.prev_button.pack(side="left")
        self.next_button = FlatButton(pager, "下一页", kind="secondary", padx=14, pady=5,
                                      font=T.FONT_SMALL, command=lambda: self.change_page(1))
        self.next_button.pack(side="left", padx=(8, 0))
        self.page_label = tk.Label(pager, text="第 1 页", bg=T.BG, fg=T.MUTED, font=T.FONT_TINY)
        self.page_label.pack(side="left", padx=12)
        tk.Label(pager, text="数据来自 GitHub REST API", bg=T.BG, fg=T.MUTED_DIM,
                 font=T.FONT_TINY).pack(side="right")

    # ------------------------------------------------------------------
    def _search_focus_in(self, _event=None):
        if self._placeholder_active:
            self._placeholder_active = False
            self.search_var.set("")
            self.search_entry.configure(foreground=T.TEXT)

    def _search_focus_out(self, _event=None):
        if not self.search_var.get().strip():
            self._placeholder_active = True
            self.search_var.set(self._placeholder)
            self.search_entry.configure(foreground=T.MUTED_DIM)

    def _search_query(self):
        if getattr(self, "_placeholder_active", False):
            return ""
        return self.search_var.get().strip()

    def _on_search_change(self):
        if self._placeholder_active:
            return
        if self._search_after:
            try:
                self.after_cancel(self._search_after)
            except Exception:
                pass
        self._search_after = self.after(500, lambda: self.reload(reset_page=True))

    def _scope_key(self):
        return {
            "全部仓库": "all", "我的仓库": "mine", "公开仓库": "public",
            "私有仓库": "private", "星标仓库": "starred",
        }.get(self.scope_var.get(), "all")

    def _sort_key(self):
        return {"最近更新": "updated", "最新创建": "created", "名称": "full_name",
                "最近推送": "pushed"}.get(self.sort_var.get(), "updated")

    def change_page(self, delta):
        page = self.page + delta
        if page < 1:
            return
        if delta > 0 and not self.has_next:
            return
        self.page = page
        self.load()

    def reload(self, reset_page=False):
        if reset_page:
            self.page = 1
        self.load()

    def load(self):
        if not self.app.is_authenticated:
            self._show_empty("尚未登录", "登录 GitHub 后即可查看你的仓库列表", "去登录",
                             lambda: self.app.show_page("login"))
            return
        self.count_label.configure(text="正在读取…")
        self._clear_list()
        self._show_loading()
        query = self._search_query()
        scope = self._scope_key()
        sort_key = self._sort_key()
        page = self.page

        def work():
            if scope == "mine":
                items, has_next = self.app.client._paged(
                    "/user/repos", {"affiliation": "owner", "sort": sort_key, "direction": "desc"},
                    per_page=20, page=page)
                return {"items": items, "has_next": has_next, "page": page}
            return self.app.client.list_repos(page=page, per_page=20, sort=sort_key,
                                              scope=scope, query=query)

        self.app.run_task(work, done=self._render, error=self._on_error, busy="读取仓库列表…")

    def _on_error(self, exc):
        self._clear_list()
        self._show_empty("读取失败", str(exc), "重试", self.load)
        self.count_label.configure(text="读取失败")

    # ------------------------------------------------------------------
    def _show_loading(self):
        frame = tk.Frame(self.list_frame.inner, bg=T.BG)
        frame.pack(fill="x", pady=60)
        tk.Label(frame, text="正在加载仓库…", bg=T.BG, fg=T.MUTED, font=T.FONT_SMALL).pack()
        self._loading_frame = frame

    def _show_empty(self, title, subtitle, action, command):
        frame = EmptyState(self.list_frame.inner, title, subtitle, action, command, bg=T.BG)
        frame.pack(fill="x", pady=40)
        self._loading_frame = frame

    def _clear_list(self):
        for child in self.list_frame.inner.winfo_children():
            child.destroy()
        self.list_frame.to_top()

    def _render(self, data):
        self.repos = data.get("items", [])
        self.has_next = data.get("has_next", False)
        self._clear_list()
        self.page_label.configure(text="第 {} 页".format(self.page))
        self.prev_button.set_enabled(self.page > 1)
        self.next_button.set_enabled(self.has_next)
        total = data.get("total")
        if total is not None:
            self.count_label.configure(text="搜索到 {} 个仓库".format(total))
        else:
            self.count_label.configure(text="本页 {} 个仓库".format(len(self.repos)))
        if not self.repos:
            query = self._search_query()
            if query:
                self._show_empty("没有匹配的仓库", "换个关键字试试，或清空搜索框查看全部仓库",
                                 "清空搜索", self._clear_search)
            else:
                self._show_empty("这里还没有仓库", "先在 GitHub 上创建仓库，再回到这里提交与下载",
                                 "刷新", self.load)
            return
        for repo in self.repos:
            row = RepoRow(self.list_frame.inner, repo, self._open_repo, self._download_repo,
                          self._open_browser)
            row.pack(fill="x", pady=(0, 10), padx=(0, 4))

    def _clear_search(self):
        self._placeholder_active = True
        self.search_var.set(self._placeholder)
        self.search_entry.configure(foreground=T.MUTED_DIM)
        self.reload(reset_page=True)

    def _open_repo(self, repo):
        self.app.on_repo_selected(repo)

    def _download_repo(self, repo):
        self.app.show_page("download", prefill=repo.get("full_name", ""),
                           branch=repo.get("default_branch", ""))

    def _open_browser(self, repo):
        self.app.open_in_browser(repo.get("html_url") or "{}/{}".format(
            GITHUB_WEB, repo.get("full_name", "")))

    # ------------------------------------------------------------------
    def on_show(self, **kwargs):
        if self._loaded:
            return
        self._loaded = True
        self.load()

    def on_hide(self):
        pass

    def on_logout(self):
        self._loaded = False
        self._clear_list()
        self.count_label.configure(text="")
