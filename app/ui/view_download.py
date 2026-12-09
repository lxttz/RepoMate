"""下载中心：按仓库地址克隆或下载任意版本，自定义保存位置。"""
from __future__ import annotations

import os
import threading
import tkinter as tk
from tkinter import filedialog, ttk

from ..api import GitHubError
from ..downloader import parse_repo_reference, short_ref
from . import theme as T
from .components import Card, FlatButton, LabeledEntry, TextBox


class DownloadPage(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG)
        self.app = app
        self.last_target = ""
        self.cancel_event = None
        self._busy = False
        self._build()

    # ------------------------------------------------------------------ 布局
    def _build(self):
        outer = tk.Frame(self, bg=T.BG)
        outer.pack(fill="both", expand=True, padx=24, pady=(4, 16))

        card = Card(outer, padding=20, bg=T.SURFACE)
        card.pack(fill="x")
        body = card.body

        head = tk.Frame(body, bg=T.SURFACE)
        head.pack(fill="x")
        tk.Label(head, text="下载 GitHub 项目", bg=T.SURFACE, fg=T.TEXT,
                 font=T.FONT_H2).pack(side="left")
        tk.Label(head, text="支持公开仓库免登录下载；私有仓库需要先授权",
                 bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY).pack(side="right")

        grid = tk.Frame(body, bg=T.SURFACE)
        grid.pack(fill="x", pady=(14, 0))
        grid.grid_columnconfigure(0, weight=3)
        grid.grid_columnconfigure(1, weight=2)
        grid.grid_rowconfigure(0, weight=1)

        left = tk.Frame(grid, bg=T.SURFACE)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 22))
        right = tk.Frame(grid, bg=T.SURFACE)
        right.grid(row=0, column=1, sticky="nsew")

        # ---------------- 左：表单
        self.address_field = LabeledEntry(
            left, "仓库地址", "https://github.com/owner/repo 或 owner/repo", width=54, bg=T.SURFACE)
        self.address_field.pack(fill="x")
        self.address_field.entry.bind("<Return>", lambda _e: self._check_reference())
        self.address_field.entry.bind("<FocusOut>", lambda _e: self._check_reference())

        self.parse_hint = tk.Label(left, text="", bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY,
                                   anchor="w")
        self.parse_hint.pack(fill="x", pady=(4, 0))

        ref_row = tk.Frame(left, bg=T.SURFACE)
        ref_row.pack(fill="x", pady=(14, 0))
        ref_left = tk.Frame(ref_row, bg=T.SURFACE)
        ref_left.pack(side="left", fill="x", expand=True)
        self.ref_field = LabeledEntry(ref_left, "版本引用（分支 / 标签 / 提交 SHA，留空取默认分支）",
                                      "main / v1.0.0 / 9fceb02", width=40, bg=T.SURFACE)
        self.ref_field.pack(fill="x")
        FlatButton(ref_row, "读取分支", kind="secondary", padx=10, pady=5, font=T.FONT_TINY,
                   command=self._load_branches).pack(side="left", padx=(10, 0), pady=(0, 0),
                                                    anchor="s")
        self.branch_values = []

        self.dir_field = LabeledEntry(left, "保存位置", "选择下载到哪个文件夹", width=54,
                                      bg=T.SURFACE)
        self.dir_field.pack(fill="x", pady=(14, 0))
        self.dir_field.set(self.app.config_store.get("clone_dir", ""))
        self.dir_field.entry.bind("<Return>", lambda _e: self._open_target_dir())

        dir_row = tk.Frame(left, bg=T.SURFACE)
        dir_row.pack(fill="x", pady=(8, 0))
        FlatButton(dir_row, "选择文件夹…", kind="secondary", padx=12, pady=5, font=T.FONT_SMALL,
                   command=self._choose_dir).pack(side="left")
        FlatButton(dir_row, "打开保存位置", kind="ghost", padx=12, pady=5, font=T.FONT_SMALL,
                   command=self._open_target_dir).pack(side="left", padx=(8, 0))
        FlatButton(dir_row, "恢复默认目录", kind="link", padx=6, pady=5, font=T.FONT_TINY,
                   command=self._reset_dir).pack(side="right")

        self.mode_var = tk.StringVar(value="zip")
        mode_row = tk.Frame(left, bg=T.SURFACE)
        mode_row.pack(fill="x", pady=(14, 0))
        tk.Label(mode_row, text="下载方式", bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL,
                 width=8, anchor="w").pack(side="left")
        for value, label, hint in (
                ("zip", "ZIP 归档", "无需安装 Git，可下载任意历史版本"),
                ("clone", "Git 克隆", "保留 .git 版本库，便于继续提交")):
            block = tk.Frame(mode_row, bg=T.SURFACE)
            block.pack(side="left", padx=(0, 18))
            tk.Radiobutton(block, text=label, value=value, variable=self.mode_var,
                           bg=T.SURFACE, fg=T.TEXT_DIM, activebackground=T.SURFACE,
                           activeforeground=T.TEXT, selectcolor=T.SURFACE_ALT, font=T.FONT_SMALL,
                           bd=0, highlightthickness=0,
                           command=self._on_mode_change).pack(anchor="w")
            tk.Label(block, text=hint, bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY).pack(anchor="w")

        self.shallow_var = tk.BooleanVar(value=False)
        self.shallow_box = tk.Checkbutton(left, text="浅克隆（仅最新一次提交，速度更快）",
                                          variable=self.shallow_var, bg=T.SURFACE, fg=T.MUTED,
                                          activebackground=T.SURFACE, activeforeground=T.TEXT,
                                          selectcolor=T.SURFACE_ALT, font=T.FONT_SMALL, bd=0,
                                          highlightthickness=0)
        self.shallow_box.pack(anchor="w", pady=(10, 0))

        actions = tk.Frame(left, bg=T.SURFACE)
        actions.pack(fill="x", pady=(16, 0))
        self.download_button = FlatButton(actions, "开始下载", kind="primary", padx=24, pady=8,
                                          command=self._start)
        self.download_button.pack(side="left")
        self.cancel_button = FlatButton(actions, "取消", kind="secondary", padx=16, pady=8,
                                        command=self._cancel)
        self.cancel_button.pack(side="left", padx=(10, 0))
        self.cancel_button.set_enabled(False)

        self.progress = ttk.Progressbar(left, style="Horizontal.TProgressbar", maximum=100)
        self.progress.pack(fill="x", pady=(14, 4))
        self.progress_label = tk.Label(left, text="等待开始", bg=T.SURFACE, fg=T.MUTED,
                                       font=T.FONT_TINY, anchor="w")
        self.progress_label.pack(fill="x")

        # ---------------- 右：说明与最近
        tk.Label(right, text="使用说明", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(anchor="w")
        tips = [
            "1. 粘贴 GitHub 仓库地址，或直接填写 owner/repo",
            "2. 版本引用可填分支、Tag 或完整提交 SHA，留空取默认分支",
            "3. ZIP 归档会解压到「保存位置/仓库名」，不覆盖已有目录",
            "4. Git 克隆需要本机安装 Git，并在设置中心确认路径",
            "5. 私有仓库请先在设置中心完成授权",
        ]
        for tip in tips:
            tk.Label(right, text=tip, bg=T.SURFACE, fg=T.MUTED, font=T.FONT_TINY, anchor="w",
                     justify="left", wraplength=340).pack(fill="x", pady=(6, 0))

        tk.Frame(right, bg=T.BORDER, height=1).pack(fill="x", pady=14)
        tk.Label(right, text="最近访问", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(anchor="w")
        self.recent_box = tk.Frame(right, bg=T.SURFACE)
        self.recent_box.pack(fill="x", pady=(6, 0))

        log_card = Card(outer, padding=14, bg=T.SURFACE)
        log_card.pack(fill="both", expand=True, pady=(12, 0))
        log_head = tk.Frame(log_card.body, bg=T.SURFACE)
        log_head.pack(fill="x")
        tk.Label(log_head, text="任务日志", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(side="left")
        FlatButton(log_head, "清空", kind="link", padx=0, pady=0, font=T.FONT_TINY,
                   command=lambda: self.log.clear()).pack(side="right")
        self.log = TextBox(log_card.body, height=9, bg=T.SURFACE_ALT, wrap="word", editable=False)
        self.log.pack(fill="both", expand=True, pady=(8, 0))

        self._on_mode_change()

    # ------------------------------------------------------------------ 输入
    def _choose_dir(self):
        current = self.dir_field.get() or self.app.config_store.get("clone_dir", "")
        path = filedialog.askdirectory(title="选择保存位置", initialdir=current or None,
                                       parent=self.app)
        if path:
            self.dir_field.set(path)
            self.app.config_store.set("clone_dir", path)

    def _open_target_dir(self):
        path = self.dir_field.get()
        if self.last_target and os.path.isdir(self.last_target):
            path = self.last_target
        if path and os.path.isdir(path):
            self.app.open_in_browser(path)
        elif path:
            try:
                os.makedirs(path, exist_ok=True)
                self.app.open_in_browser(path)
            except OSError as exc:
                self.app.toast.show("目录不可用：{}".format(exc), "error")
        else:
            self.app.toast.show("请先选择保存位置", "warn")

    def _reset_dir(self):
        key = "clone_dir" if self.mode_var.get() == "clone" else "download_dir"
        self.dir_field.set(self.app.config_store.get(key, ""))
        self.app.toast.show("已恢复默认保存位置", "info")

    def _on_mode_change(self):
        clone = self.mode_var.get() == "clone"
        self.shallow_box.configure(state="normal" if clone else "disabled",
                                   fg=T.MUTED if clone else T.MUTED_DIM)
        if clone and not self.app.git.available:
            self.progress_label.configure(text="未检测到 Git，将自动改用 ZIP 归档方式", fg=T.YELLOW)
        else:
            self.progress_label.configure(text="等待开始", fg=T.MUTED)

    def _check_reference(self):
        text = self.address_field.get()
        if not text:
            self.parse_hint.configure(text="")
            return None
        try:
            owner, repo = parse_repo_reference(text)
        except ValueError as exc:
            self.parse_hint.configure(text=str(exc), fg=T.RED)
            return None
        self.parse_hint.configure(text="将下载 {}/{}".format(owner, repo), fg=T.GREEN)
        return owner, repo

    def _load_branches(self):
        parsed = self._check_reference()
        if not parsed:
            self.app.toast.show("请先填写有效的仓库地址", "warn")
            return
        owner, repo = parsed
        self.app.set_status("读取分支列表…", "busy")

        def work():
            branches = self.app.client.list_branches(owner, repo)
            tags = self.app.client.list_tags(owner, repo)
            return (["分支：{}".format(item.get("name")) for item in branches] +
                    ["标签：{}".format(item.get("name")) for item in tags])

        def done(options):
            self.branch_values = options
            if not options:
                self.app.toast.show("该仓库没有读取到分支或标签", "warn")
                return
            dialog = tk.Toplevel(self.app)
            dialog.title("选择版本引用")
            dialog.configure(bg=T.BG)
            dialog.geometry("420x460")
            dialog.transient(self.app)
            dialog.grab_set()
            tk.Label(dialog, text="分支 / 标签", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(
                fill="x", padx=14, pady=12)
            listbox = tk.Listbox(dialog, bg=T.SURFACE_ALT, fg=T.TEXT_DIM,
                                 selectbackground=T.ACCENT, selectforeground="#ffffff",
                                 font=T.FONT_SMALL, bd=0, highlightthickness=0,
                                 activestyle="none")
            listbox.pack(fill="both", expand=True, padx=14, pady=(0, 10))
            for option in options:
                listbox.insert("end", option)

            def choose(_event=None):
                selection = listbox.curselection()
                if selection:
                    value = options[selection[0]].split("：", 1)[1]
                    self.ref_field.set(value)
                    dialog.destroy()

            listbox.bind("<Double-1>", choose)
            FlatButton(dialog, "确定", kind="primary", padx=18, pady=5,
                       command=choose).pack(pady=(0, 12))
            self.app.toast.show("已读取 {} 个分支/标签".format(len(options)), "success")

        self.app.run_task(work, done=done,
                          error=lambda exc: self.app.toast.show("读取失败：{}".format(exc), "error"))

    # ------------------------------------------------------------------ 下载
    def _start(self):
        if self._busy:
            return
        parsed = self._check_reference()
        if not parsed:
            self.app.toast.show("请填写有效的仓库地址", "error")
            return
        owner, repo = parsed
        ref = self.ref_field.get()
        parent = self.dir_field.get() or self.app.config_store.get("clone_dir")
        if not parent:
            self.app.toast.show("请选择保存位置", "warn")
            return
        try:
            os.makedirs(parent, exist_ok=True)
        except OSError as exc:
            self.app.toast.show("无法创建目录：{}".format(exc), "error")
            return
        self.app.config_store.set("clone_dir", parent)
        mode = self.mode_var.get()
        if mode == "clone" and not self.app.git.available:
            mode = "zip"
        self._busy = True
        self.cancel_event = threading.Event()
        self.download_button.set_enabled(False)
        self.cancel_button.set_enabled(True)
        self.progress.configure(value=0)
        self.progress_label.configure(text="准备下载…", fg=T.ACCENT)
        self.log.append("=" * 60)
        self.log.append("开始{}：{}/{} @ {}".format(
            "克隆" if mode == "clone" else "下载", owner, repo, ref or "默认分支"))
        self.log.append("保存位置：{}".format(parent))
        folder = repo if not ref else "{}-{}".format(repo, short_ref(ref))
        shallow = self.shallow_var.get()
        downloader = self.app.downloader
        cancel_event = self.cancel_event

        def on_line(line):
            self.app.post(self.log.append, line)

        def progress(percent, done, total):
            self.app.post(self._update_progress, percent, done, total)

        def work():
            if mode == "clone":
                try:
                    target = downloader.clone(owner, repo, parent, branch=ref, depth=1 if shallow else 0,
                                              on_line=on_line, cancel_event=cancel_event)
                    on_line("克隆完成：{}".format(target))
                    return target
                except GitHubError as exc:
                    if exc.kind == "no_git":
                        on_line("未检测到 Git，已改用 ZIP 归档下载…")
                    else:
                        raise
            percent_progress = progress
            return downloader.download_archive(owner, repo, ref, parent, folder, progress=percent_progress,
                                               on_line=on_line, cancel_event=cancel_event)

        def done(target):
            self._busy = False
            self.download_button.set_enabled(True)
            self.cancel_button.set_enabled(False)
            self.last_target = target
            self.progress.configure(value=100)
            self.progress_label.configure(text="完成：{}".format(target), fg=T.GREEN)
            self.log.append("✔ 已保存到：{}".format(target))
            self.app.set_status("下载完成：{}".format(os.path.basename(target)), "ok")
            self.app.toast.show("下载完成，已保存到 {}".format(target), "success")
            self._render_recent()

        def failed(exc):
            self._busy = False
            self.download_button.set_enabled(True)
            self.cancel_button.set_enabled(False)
            self.progress_label.configure(text="失败：{}".format(exc), fg=T.RED)
            self.log.append("✘ 失败：{}".format(exc))
            self.app.set_status("下载失败", "error")
            self.app.toast.show(str(exc), "error")

        self.app.run_task(work, done=done, error=failed, busy="正在下载…")

    def _update_progress(self, percent, done, total):
        self.progress.configure(value=max(0, min(100, percent)))
        if total:
            self.progress_label.configure(text="已下载 {:.1f} / {:.1f} MB（{}%）".format(
                done / 1024 / 1024, total / 1024 / 1024, percent), fg=T.ACCENT)
        else:
            self.progress_label.configure(text="已下载 {:.1f} MB".format(done / 1024 / 1024),
                                          fg=T.ACCENT)

    def _cancel(self):
        if self.cancel_event is not None:
            self.cancel_event.set()
            self.log.append("正在取消…")
            self.progress_label.configure(text="正在取消…", fg=T.YELLOW)

    # ------------------------------------------------------------------ 最近
    def _render_recent(self):
        for child in self.recent_box.winfo_children():
            child.destroy()
        recent = self.app.config_store.get("recent", [])[:5]
        if not recent:
            tk.Label(self.recent_box, text="登录并浏览仓库后，这里会显示最近记录",
                     bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY, anchor="w",
                     wraplength=330).pack(fill="x")
            return
        for item in recent:
            name = item.get("full_name", "")
            if not name:
                continue
            link = tk.Label(self.recent_box, text="· " + name, bg=T.SURFACE, fg=T.ACCENT,
                            font=T.FONT_TINY, anchor="w", cursor="hand2")
            link.pack(fill="x", pady=1)
            link.bind("<Button-1>", lambda _e, n=name: self._fill_from_recent(n))

    def _fill_from_recent(self, name):
        if "@" in name:
            base, ref = name.split("@", 1)
        else:
            base, ref = name, ""
        self.address_field.set(base)
        self.ref_field.set(ref)
        self._check_reference()

    # ------------------------------------------------------------------
    def on_show(self, prefill=None, branch=None, mode=None, **kwargs):
        if prefill:
            self.address_field.set(prefill)
            self._check_reference()
        if branch:
            self.ref_field.set(branch)
        if mode in ("zip", "clone"):
            self.mode_var.set(mode)
            self._on_mode_change()
        if not self.dir_field.get():
            key = "clone_dir" if self.mode_var.get() == "clone" else "download_dir"
            self.dir_field.set(self.app.config_store.get(key, ""))
        self._render_recent()

    def on_hide(self):
        pass

    def on_logout(self):
        self._render_recent()
