"""仓库详情页：提交历史、分支/标签、文件浏览、历史版本下载与远程回退。"""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from ..constants import GITHUB_WEB
from . import theme as T
from .components import (Badge, DataTable, EmptyState, FlatButton, ScrollFrame, TextBox)
from .view_repos import human_date, human_size


def fmt_bytes(value) -> str:
    try:
        size = float(value or 0)
    except (TypeError, ValueError):
        return "-"
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return "{:.0f} {}".format(size, unit) if unit == "B" else "{:.1f} {}".format(size, unit)
        size /= 1024.0
    return "-"


class DetailPage(tk.Frame):
    TABS = [("commits", "提交历史"), ("files", "文件浏览"), ("refs", "分支与标签")]

    def __init__(self, master, app):
        super().__init__(master, bg=T.BG)
        self.app = app
        self.repo = None
        self.ref = ""
        self.commits = []
        self.page = 1
        self.has_next = False
        self.path = ""
        self.branch_list = []
        self.tag_list = []
        self._tab = "commits"
        self._tags_loaded = False
        self._build()

    # ------------------------------------------------------------------ 布局
    def _build(self):
        self.outer = tk.Frame(self, bg=T.BG)
        self.outer.pack(fill="both", expand=True, padx=24, pady=(4, 16))

        header = tk.Frame(self.outer, bg=T.SURFACE, highlightthickness=1,
                          highlightbackground=T.BORDER)
        header.pack(fill="x")
        head_body = tk.Frame(header, bg=T.SURFACE)
        head_body.pack(fill="x", padx=18, pady=14)

        line1 = tk.Frame(head_body, bg=T.SURFACE)
        line1.pack(fill="x")
        self.repo_name = tk.Label(line1, text="—", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H1)
        self.repo_name.pack(side="left")
        self.private_badge = Badge(line1, "公开", T.GREEN)
        self.private_badge.pack(side="left", padx=(10, 0))
        self.fork_badge = Badge(line1, "Fork", T.PURPLE)

        actions = tk.Frame(line1, bg=T.SURFACE)
        actions.pack(side="right")
        FlatButton(actions, "在 GitHub 打开", kind="ghost", padx=10, pady=5, font=T.FONT_SMALL,
                   command=self._open_web).pack(side="right", padx=(8, 0))
        FlatButton(actions, "克隆到本地", kind="secondary", padx=12, pady=5, font=T.FONT_SMALL,
                   command=self._clone_repo).pack(side="right", padx=(8, 0))
        FlatButton(actions, "下载当前版本", kind="primary", padx=12, pady=5, font=T.FONT_SMALL,
                   command=self._download_current).pack(side="right")

        self.repo_desc = tk.Label(head_body, text="", bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL,
                                  anchor="w", justify="left", wraplength=900)
        self.repo_desc.pack(fill="x", pady=(6, 8))

        meta_row = tk.Frame(head_body, bg=T.SURFACE)
        meta_row.pack(fill="x")
        self.meta_label = tk.Label(meta_row, text="", bg=T.SURFACE, fg=T.MUTED_DIM,
                                   font=T.FONT_TINY)
        self.meta_label.pack(side="left")

        ref_row = tk.Frame(head_body, bg=T.SURFACE)
        ref_row.pack(fill="x", pady=(10, 0))
        tk.Label(ref_row, text="浏览引用：", bg=T.SURFACE, fg=T.MUTED, font=T.FONT_TINY).pack(
            side="left")
        self.ref_var = tk.StringVar()
        self.ref_box = ttk.Combobox(ref_row, textvariable=self.ref_var, state="readonly", width=30,
                                    font=T.FONT_SMALL)
        self.ref_box.pack(side="left")
        self.ref_box.bind("<<ComboboxSelected>>", lambda _e: self._on_ref_change())
        self.ref_hint = tk.Label(ref_row, text="", bg=T.SURFACE, fg=T.MUTED_DIM,
                                 font=T.FONT_TINY)
        self.ref_hint.pack(side="left", padx=(10, 0))

        tabbar = tk.Frame(self.outer, bg=T.BG)
        tabbar.pack(fill="x", pady=(12, 0))
        self.tab_buttons = {}
        for key, label in self.TABS:
            btn = tk.Label(tabbar, text=label, bg=T.BG, fg=T.MUTED, font=T.FONT_BODY,
                           padx=14, pady=7, cursor="hand2")
            btn.pack(side="left", padx=(0, 6))
            btn.bind("<Button-1>", lambda _e, k=key: self.select_tab(k))
            self.tab_buttons[key] = btn

        self.panel_host = tk.Frame(self.outer, bg=T.BG)
        self.panel_host.pack(fill="both", expand=True, pady=(8, 0))
        self.panel_host.grid_rowconfigure(0, weight=1)
        self.panel_host.grid_columnconfigure(0, weight=1)

        self.commit_panel = tk.Frame(self.panel_host, bg=T.BG)
        self.file_panel = tk.Frame(self.panel_host, bg=T.BG)
        self.ref_panel = tk.Frame(self.panel_host, bg=T.BG)
        for panel in (self.commit_panel, self.file_panel, self.ref_panel):
            panel.grid(row=0, column=0, sticky="nsew")

        self._build_commit_panel()
        self._build_file_panel()
        self._build_ref_panel()
        self.select_tab("commits")

    def _build_commit_panel(self):
        header = tk.Frame(self.commit_panel, bg=T.BG)
        header.pack(fill="x")
        tk.Label(header, text="提交历史", bg=T.BG, fg=T.TEXT, font=T.FONT_H3).pack(side="left")
        self.commit_hint = tk.Label(header, text="", bg=T.BG, fg=T.MUTED_DIM, font=T.FONT_TINY)
        self.commit_hint.pack(side="left", padx=(10, 0))
        FlatButton(header, "刷新", kind="secondary", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: self.load_commits(reset=True)).pack(side="right")

        self.commit_scroll = ScrollFrame(self.commit_panel, bg=T.BG)
        self.commit_scroll.pack(fill="both", expand=True, pady=(10, 0))
        self.more_frame = tk.Frame(self.commit_panel, bg=T.BG)
        self.more_frame.pack(fill="x")
        self.more_button = FlatButton(self.more_frame, "加载更多提交", kind="secondary",
                                      padx=14, pady=5, font=T.FONT_SMALL,
                                      command=self.load_more_commits)
        self.more_button.pack(pady=10)

    def _build_file_panel(self):
        bar = tk.Frame(self.file_panel, bg=T.BG)
        bar.pack(fill="x")
        self.crumb_frame = tk.Frame(bar, bg=T.BG)
        self.crumb_frame.pack(side="left")
        FlatButton(bar, "上一级", kind="secondary", padx=12, pady=4, font=T.FONT_SMALL,
                   command=self._go_up).pack(side="right")
        FlatButton(bar, "刷新", kind="secondary", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: self.load_files()).pack(side="right", padx=(0, 8))

        columns = [("name", "名称", 380, "w"), ("size", "大小", 100, "e"), ("type", "类型", 110, "w")]
        self.file_table = DataTable(self.file_panel, columns, on_double=self._on_file_double,
                                    height=14)
        self.file_table.pack(fill="both", expand=True, pady=(10, 0))
        self.file_hint = tk.Label(self.file_panel, text="双击目录进入，双击文件预览内容",
                                  bg=T.BG, fg=T.MUTED_DIM, font=T.FONT_TINY, anchor="w")
        self.file_hint.pack(fill="x", pady=(6, 0))
        self._file_items = []

    def _build_ref_panel(self):
        host = tk.Frame(self.ref_panel, bg=T.BG)
        host.pack(fill="both", expand=True)
        host.grid_columnconfigure(0, weight=1)
        host.grid_columnconfigure(1, weight=1)
        host.grid_rowconfigure(0, weight=1)

        branch_box = tk.Frame(host, bg=T.BG)
        branch_box.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(branch_box, text="分支", bg=T.BG, fg=T.TEXT, font=T.FONT_H3).pack(anchor="w")
        self.branch_scroll = ScrollFrame(branch_box, bg=T.BG)
        self.branch_scroll.pack(fill="both", expand=True, pady=(8, 0))

        tag_box = tk.Frame(host, bg=T.BG)
        tag_box.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        head = tk.Frame(tag_box, bg=T.BG)
        head.pack(fill="x")
        tk.Label(head, text="标签（Tag）", bg=T.BG, fg=T.TEXT, font=T.FONT_H3).pack(side="left")
        FlatButton(head, "加载标签", kind="secondary", padx=10, pady=3, font=T.FONT_TINY,
                   command=self.load_tags).pack(side="right")
        self.tag_scroll = ScrollFrame(tag_box, bg=T.BG)
        self.tag_scroll.pack(fill="both", expand=True, pady=(8, 0))

    # ------------------------------------------------------------------ 加载
    def on_show(self, repo=None, **kwargs):
        if repo:
            self.repo = repo
        elif self.app.current_repo:
            self.repo = self.app.current_repo
        if not self.repo:
            return
        self.ref = self.repo.get("default_branch") or "main"
        self.commits = []
        self.page = 1
        self.has_next = False
        self.path = ""
        self._tags_loaded = False
        self._render_header()
        self._clear(self.commit_scroll.inner)
        self._clear(self.branch_scroll.inner)
        self._clear(self.tag_scroll.inner)
        self.load_all()

    def load_all(self):
        owner, name = self._owner_repo()
        start_ref = self.ref

        def work():
            repo = self.app.client.get_repo(owner, name)
            branches = self.app.client.list_branches(owner, name)
            commits = self.app.client.list_commits(owner, name, ref=start_ref, page=1, per_page=20)
            return repo, branches, commits

        self.app.run_task(work, done=self._on_all_loaded, error=self._on_error,
                          busy="读取仓库详情…")

    def _on_all_loaded(self, data):
        repo, branches, commits = data
        if repo:
            self.repo = repo
            self._render_header()
        self.branch_list = branches
        self._render_branches()
        self.refs = ["{}".format(b.get("name")) for b in branches]
        if self.repo.get("default_branch") not in self.refs:
            self.refs.insert(0, self.repo.get("default_branch") or "main")
        self.ref_box.configure(values=self.refs)
        if self.ref not in self.refs:
            self.refs.append(self.ref)
            self.ref_box.configure(values=self.refs)
        self.ref_var.set(self.ref)
        self.page = 1
        self._on_commits(commits)
        self.load_files()

    def _on_error(self, exc):
        self._clear(self.commit_scroll.inner)
        EmptyState(self.commit_scroll.inner, "读取失败", str(exc), "重试", self.load_all,
                   bg=T.BG).pack(fill="x", pady=40)
        self.commit_hint.configure(text="读取失败")

    def _render_header(self):
        repo = self.repo or {}
        self.repo_name.configure(text=repo.get("name") or repo.get("full_name", "—"))
        if repo.get("private"):
            self.private_badge.configure(text="私有", fg=T.YELLOW)
        else:
            self.private_badge.configure(text="公开", fg=T.GREEN)
        if repo.get("fork"):
            self.fork_badge.pack(side="left", padx=(8, 0))
        else:
            self.fork_badge.pack_forget()
        self.repo_desc.configure(text=repo.get("description") or "暂无仓库简介")
        self.meta_label.configure(text="{} · ★ {} · Fork {} · 默认分支 {} · {} · 更新于 {}".format(
            repo.get("full_name", ""), repo.get("stargazers_count", 0), repo.get("forks_count", 0),
            repo.get("default_branch", "main"), human_size(repo.get("size")),
            human_date(repo.get("updated_at", ""))))

    def _owner_repo(self):
        full = (self.repo or {}).get("full_name") or ""
        if "/" in full:
            owner, name = full.split("/", 1)
            return owner, name
        return self.app.user.get("login", ""), (self.repo or {}).get("name", "")

    def _on_ref_change(self):
        self.ref = self.ref_var.get()
        self.ref_hint.configure(text="正在切换到 {}".format(self.ref))
        self.commits = []
        self.page = 1
        self._clear(self.commit_scroll.inner)
        self.path = ""
        self.load_commits(reset=True)
        self.load_files()

    # ------------------------------------------------------------------ 提交
    def load_commits(self, reset=False):
        if reset:
            self.page = 1
            self.commits = []
        owner, name = self._owner_repo()
        page = self.page
        ref = self.ref

        def work():
            return self.app.client.list_commits(owner, name, ref=ref, page=page, per_page=20)

        self.app.run_task(work, done=self._on_commits, error=self._on_error, busy="读取提交历史…")

    def load_more_commits(self):
        if not self.has_next:
            return
        self.page += 1
        owner, name = self._owner_repo()
        page, ref = self.page, self.ref

        def work():
            return self.app.client.list_commits(owner, name, ref=ref, page=page, per_page=20)

        self.app.run_task(work, done=self._on_commits, error=self._on_error)

    def _on_commits(self, data):
        items = data.get("items", [])
        if self.page == 1:
            self.commits = items
            self._clear(self.commit_scroll.inner)
        else:
            self.commits.extend(items)
        self.has_next = data.get("has_next", False)
        batch = items if self.page > 1 else self.commits
        for commit in batch:
            self._add_commit_row(commit)
        self.commit_hint.configure(text="当前引用 {} · 已载入 {} 条".format(
            self.ref or "默认分支", len(self.commits)))
        self.more_button.set_enabled(self.has_next)
        if not self.commits:
            EmptyState(self.commit_scroll.inner, "没有提交记录",
                       "该分支可能是空仓库，或提交已被删除", "", None, bg=T.BG).pack(
                fill="x", pady=30)

    def _add_commit_row(self, commit):
        info = commit.get("commit", {}) or {}
        author = info.get("author") or {}
        sha = commit.get("sha", "")
        row = tk.Frame(self.commit_scroll.inner, bg=T.SURFACE, highlightthickness=1,
                       highlightbackground=T.BORDER)
        row.pack(fill="x", pady=(0, 8), padx=(0, 4))
        body = tk.Frame(row, bg=T.SURFACE)
        body.pack(fill="both", expand=True, padx=14, pady=10)

        top = tk.Frame(body, bg=T.SURFACE)
        top.pack(fill="x")
        message = (info.get("message") or "").splitlines()
        subject = message[0] if message else "（无提交说明）"
        tk.Label(top, text=subject, bg=T.SURFACE, fg=T.TEXT_DIM, font=T.FONT_BOLD, anchor="w",
                 justify="left", wraplength=720).pack(side="left")

        actions = tk.Frame(top, bg=T.SURFACE)
        actions.pack(side="right")
        FlatButton(actions, "下载此版本", kind="secondary", padx=10, pady=3, font=T.FONT_TINY,
                   command=lambda s=sha: self._download_commit(s)).pack(side="right")
        FlatButton(actions, "回退到此处", kind="ghost", padx=10, pady=3, font=T.FONT_TINY,
                   command=lambda s=sha: self._rollback(s)).pack(side="right", padx=(0, 6))
        FlatButton(actions, "复制 SHA", kind="link", padx=6, pady=3, font=T.FONT_TINY,
                   command=lambda s=sha: self._copy(s)).pack(side="right", padx=(0, 6))

        meta = tk.Frame(body, bg=T.SURFACE)
        meta.pack(fill="x", pady=(5, 0))
        tk.Label(meta, text=sha[:10], bg=T.SURFACE, fg=T.ACCENT, font=T.FONT_MONO_S).pack(
            side="left")
        who = author.get("name") or (commit.get("author") or {}).get("login") or "未知作者"
        tk.Label(meta, text="· {} · {}".format(who, human_date(author.get("date", ""))),
                 bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY).pack(side="left", padx=(6, 0))

        for label in (self._refs_for(sha)):
            Badge(meta, label, T.GREEN).pack(side="left", padx=(8, 0))

    def _refs_for(self, sha):
        labels = []
        for branch in self.branch_list[:30]:
            if (branch.get("commit") or {}).get("sha") == sha:
                labels.append(branch.get("name"))
                break
        return labels

    def _copy(self, text):
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.app.toast.show("已复制：{}".format(text[:16]), "info")
        except tk.TclError:
            pass

    def _download_commit(self, sha):
        full = (self.repo or {}).get("full_name", "")
        self.app.show_page("download", prefill=full, branch=sha, mode="zip")

    def _rollback(self, sha):
        owner, name = self._owner_repo()
        branch = self.ref or self.repo.get("default_branch", "main")
        confirmed = messagebox.askyesno(
            "回退远程分支",
            "将把远程分支 {}/{} 强制移动到提交 {}。\n\n"
            "这属于改写远程历史，其他协作者需要重新同步，且被覆盖的提交只能通过 SHA 找回。\n"
            "确定继续吗？".format(name, branch, sha[:10]),
            parent=self.app,
        )
        if not confirmed:
            return
        self.app.set_status("正在回退远程分支…", "busy")

        def work():
            return self.app.client.rollback_branch(owner, name, branch, sha, force=True)

        def done(_result):
            self.app.toast.show("已回退 {}/{} 到 {}".format(name, branch, sha[:7]), "success")
            self.app.config_store.add_recent("{}@{}".format(self.repo.get("full_name"), sha[:7]))
            self.load_commits(reset=True)
            self.load_files()

        def failed(exc):
            messagebox.showerror("回退失败", str(exc), parent=self.app)

        self.app.run_task(work, done=done, error=failed)

    # ------------------------------------------------------------------ 分支/标签
    def _render_branches(self):
        self._clear(self.branch_scroll.inner)
        if not self.branch_list:
            tk.Label(self.branch_scroll.inner, text="暂无分支", bg=T.BG, fg=T.MUTED_DIM,
                     font=T.FONT_SMALL).pack(pady=20)
            return
        for branch in self.branch_list:
            self._add_ref_row(self.branch_scroll.inner, branch.get("name", ""),
                              (branch.get("commit") or {}).get("sha", ""), T.ACCENT, "分支")

    def load_tags(self):
        if not self.repo:
            return
        owner, name = self._owner_repo()

        def work():
            return self.app.client.list_tags(owner, name)

        self.app.run_task(work, done=self._render_tags, error=self._on_error, busy="读取标签…")

    def _render_tags(self, tags):
        self.tag_list = tags
        self._tags_loaded = True
        self._clear(self.tag_scroll.inner)
        if not tags:
            tk.Label(self.tag_scroll.inner, text="暂无标签", bg=T.BG, fg=T.MUTED_DIM,
                     font=T.FONT_SMALL).pack(pady=20)
            return
        for tag in tags:
            self._add_ref_row(self.tag_scroll.inner, tag.get("name", ""),
                              (tag.get("commit") or {}).get("sha", ""), T.YELLOW, "标签")

    def _add_ref_row(self, parent, name, sha, color, kind):
        row = tk.Frame(parent, bg=T.SURFACE, highlightthickness=1, highlightbackground=T.BORDER)
        row.pack(fill="x", pady=(0, 6), padx=(0, 4))
        body = tk.Frame(row, bg=T.SURFACE)
        body.pack(fill="x", padx=12, pady=8)
        tk.Label(body, text=name, bg=T.SURFACE, fg=T.TEXT_DIM, font=T.FONT_BOLD, anchor="w").pack(
            side="left")
        Badge(body, kind, color).pack(side="left", padx=(8, 0))
        FlatButton(body, "使用", kind="link", padx=6, pady=2, font=T.FONT_TINY,
                   command=lambda n=name: self._use_ref(n)).pack(side="right")
        FlatButton(body, "下载", kind="link", padx=6, pady=2, font=T.FONT_TINY,
                   command=lambda n=name: self._download_ref(n)).pack(side="right", padx=(0, 4))
        if sha:
            tk.Label(body, text=sha[:8], bg=T.SURFACE, fg=T.MUTED_DIM,
                     font=T.FONT_MONO_S).pack(side="right", padx=(0, 10))

    def _use_ref(self, name):
        self.ref = name
        self.ref_var.set(name)
        self.select_tab("commits")
        self._on_ref_change()

    def _download_ref(self, name):
        self.app.show_page("download", prefill=(self.repo or {}).get("full_name", ""),
                           branch=name, mode="zip")

    # ------------------------------------------------------------------ 文件
    def load_files(self):
        if not self.repo:
            return
        owner, name = self._owner_repo()
        path, ref = self.path, self.ref

        def work():
            return self.app.client.list_contents(owner, name, path=path, ref=ref)

        self.app.run_task(work, done=self._render_files, error=self._on_files_error,
                          busy="读取文件列表…")

    def _on_files_error(self, exc):
        self.file_table.clear()
        self.file_hint.configure(text="读取失败：{}".format(exc))

    def _render_files(self, items):
        self._file_items = items
        rows = []
        for item in items:
            kind = "目录" if item.get("type") == "dir" else ("文件" if item.get("type") == "file" else "链接")
            rows.append({"name": ("▸ " if item.get("type") == "dir" else "· ") + item.get("name", ""),
                         "size": "" if item.get("type") == "dir" else fmt_bytes(item.get("size")),
                         "type": kind})
        self.file_table.set_rows(rows, values_builder=lambda r: (r["name"], r["size"], r["type"]))
        self._render_breadcrumb()
        self.file_hint.configure(text="共 {} 项 · 引用 {} · 双击目录进入，双击文件预览".format(
            len(items), self.ref or "默认分支"))

    def _render_breadcrumb(self):
        for child in self.crumb_frame.winfo_children():
            child.destroy()
        tk.Label(self.crumb_frame, text="路径：", bg=T.BG, fg=T.MUTED, font=T.FONT_TINY).pack(
            side="left")
        root_btn = tk.Label(self.crumb_frame, text=self.repo.get("name", ""), bg=T.BG,
                            fg=T.ACCENT, font=T.FONT_TINY, cursor="hand2")
        root_btn.pack(side="left")
        root_btn.bind("<Button-1>", lambda _e: self._jump_path(""))
        if self.path:
            for part in self.path.split("/"):
                tk.Label(self.crumb_frame, text="/", bg=T.BG, fg=T.MUTED_DIM,
                         font=T.FONT_TINY).pack(side="left", padx=2)
                label = tk.Label(self.crumb_frame, text=part, bg=T.BG, fg=T.MUTED,
                                 font=T.FONT_TINY)
                label.pack(side="left")

    def _jump_path(self, path):
        self.path = path
        self.load_files()

    def _go_up(self):
        if not self.path:
            return
        self.path = "/".join(self.path.split("/")[:-1])
        self.load_files()

    def _on_file_double(self, index):
        if index < 0 or index >= len(self._file_items):
            return
        item = self._file_items[index]
        if item.get("type") == "dir":
            self.path = item.get("path", "")
            self.load_files()
            return
        if item.get("type") != "file":
            return
        path = item.get("path", "")
        owner, name = self._owner_repo()
        ref = self.ref
        self.file_hint.configure(text="正在读取 {}…".format(path))

        def work():
            return self.app.client.get_file_text(owner, name, path, ref=ref)

        def done(content):
            self.file_hint.configure(text="已打开 {}".format(path))
            self._show_preview(path, content)

        self.app.run_task(work, done=done, error=self._on_files_error)

    def _show_preview(self, path, content):
        window = tk.Toplevel(self.app)
        window.title("文件预览 · {}".format(path))
        window.configure(bg=T.BG)
        window.geometry("900x640")
        window.transient(self.app)
        head = tk.Frame(window, bg=T.SURFACE)
        head.pack(fill="x")
        tk.Label(head, text=path, bg=T.SURFACE, fg=T.TEXT, font=T.FONT_BOLD, anchor="w").pack(
            side="left", padx=16, pady=12)
        FlatButton(head, "关闭", kind="secondary", padx=14, pady=4, font=T.FONT_SMALL,
                   command=window.destroy).pack(side="right", padx=12, pady=8)
        FlatButton(head, "复制内容", kind="ghost", padx=12, pady=4, font=T.FONT_SMALL,
                   command=lambda: self._copy(content)).pack(side="right", padx=(0, 8))
        box = TextBox(window, height=30, bg=T.SURFACE_ALT, editable=False, wrap="none")
        box.pack(fill="both", expand=True, padx=12, pady=12)
        box.set_text(content)

    # ------------------------------------------------------------------ 动作
    def _open_web(self):
        full = (self.repo or {}).get("full_name")
        self.app.open_in_browser("{}/{}".format(GITHUB_WEB, full) if full else GITHUB_WEB)

    def _download_current(self):
        self.app.show_page("download", prefill=(self.repo or {}).get("full_name", ""),
                           branch=self.ref, mode="zip")

    def _clone_repo(self):
        self.app.show_page("download", prefill=(self.repo or {}).get("full_name", ""),
                           branch=self.ref, mode="clone")

    def select_tab(self, key):
        self._tab = key
        for name, button in self.tab_buttons.items():
            if name == key:
                button.configure(bg=T.SURFACE, fg=T.TEXT, font=T.FONT_BOLD)
            else:
                button.configure(bg=T.BG, fg=T.MUTED, font=T.FONT_BODY)
        panels = {"commits": self.commit_panel, "files": self.file_panel, "refs": self.ref_panel}
        panels[key].tkraise()
        if key == "refs" and not self._tags_loaded:
            self.load_tags()

    def _clear(self, parent):
        for child in parent.winfo_children():
            child.destroy()

    def on_hide(self):
        pass

    def on_logout(self):
        self.repo = None
        self._clear(self.commit_scroll.inner)
        self._clear(self.branch_scroll.inner)
        self._clear(self.tag_scroll.inner)
        self.file_table.clear()
        self.repo_name.configure(text="—")
