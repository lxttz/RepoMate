"""本地提交页：把本地项目提交并上传到已创建的 GitHub 仓库，支持本地版本回退。"""
from __future__ import annotations

import os
import re
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from ..downloader import clone_url, parse_repo_reference
from ..gitengine import looks_like_proxy_failure
from .. import apipush, logger
from . import theme as T
from .components import (Card, DataTable, FlatButton, ScrollFrame, TextBox, Badge)


class WorkspacePage(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG)
        self.app = app
        self.path = ""
        self.log_commits = []
        self.changes = []
        self._busy = False
        self._build()

    # ------------------------------------------------------------------ 布局
    def _build(self):
        outer = tk.Frame(self, bg=T.BG)
        outer.pack(fill="both", expand=True, padx=24, pady=(4, 16))
        outer.grid_columnconfigure(0, weight=3, uniform="col")
        outer.grid_columnconfigure(1, weight=2, uniform="col")
        outer.grid_rowconfigure(0, weight=1)

        left = tk.Frame(outer, bg=T.BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right = tk.Frame(outer, bg=T.BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))

        self._build_project_card(left)
        self._build_history_card(right)

    def _build_project_card(self, parent):
        card = Card(parent, padding=18, bg=T.SURFACE)
        card.pack(fill="both", expand=True)
        body = card.body

        head = tk.Frame(body, bg=T.SURFACE)
        head.pack(fill="x")
        tk.Label(head, text="本地项目", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H2).pack(side="left")
        self.mode_badge = Badge(head, "未选择目录", T.MUTED)
        self.mode_badge.pack(side="left", padx=(10, 0))
        tk.Label(head, text="提交前请确认已关联目标仓库", bg=T.SURFACE, fg=T.MUTED_DIM,
                 font=T.FONT_TINY).pack(side="right")

        path_row = tk.Frame(body, bg=T.SURFACE)
        path_row.pack(fill="x", pady=(12, 0))
        self.path_row = path_row
        self.path_var = tk.StringVar()
        self.path_entry = tk.Entry(path_row, textvariable=self.path_var, bg=T.SURFACE_ALT,
                                   fg=T.TEXT, insertbackground=T.TEXT, relief="flat",
                                   highlightthickness=1, highlightbackground=T.BORDER,
                                   highlightcolor=T.ACCENT, font=T.FONT_SMALL)
        self.path_entry.pack(side="left", fill="x", expand=True, ipady=6)
        self.path_entry.bind("<Return>", lambda _e: self.refresh())
        FlatButton(path_row, "浏览…", kind="secondary", padx=12, pady=5, font=T.FONT_SMALL,
                   command=self._choose_dir).pack(side="left", padx=(8, 0))
        FlatButton(path_row, "打开", kind="ghost", padx=10, pady=5, font=T.FONT_SMALL,
                   command=self._open_folder).pack(side="left", padx=(6, 0))

        self.git_warning = tk.Frame(body, bg="#33270f", highlightthickness=1,
                                    highlightbackground="#6b531f")
        warn_inner = tk.Frame(self.git_warning, bg="#33270f")
        warn_inner.pack(fill="x", padx=12, pady=8)
        tk.Label(warn_inner, text="未检测到 Git，无法执行提交，请安装 Git 后在设置中心指定 git.exe 路径",
                 bg="#33270f", fg=T.YELLOW, font=T.FONT_SMALL).pack(side="left")
        FlatButton(warn_inner, "去设置", kind="link", padx=0, pady=0, font=T.FONT_SMALL,
                   command=lambda: self.app.show_page("settings")).pack(side="right")

        info = tk.Frame(body, bg=T.SURFACE_ALT, highlightthickness=1, highlightbackground=T.BORDER)
        info.pack(fill="x", pady=(14, 0))
        info_inner = tk.Frame(info, bg=T.SURFACE_ALT)
        info_inner.pack(fill="x", padx=14, pady=8)
        info_inner.grid_columnconfigure(0, weight=1, uniform="info")
        info_inner.grid_columnconfigure(1, weight=1, uniform="info")
        self.info_branch = self._info_row(info_inner, "当前分支", "—", 0, 0)
        self.info_remote = self._info_row(info_inner, "远程仓库", "—", 0, 1)
        self.info_sync = self._info_row(info_inner, "与远程差异", "—", 1, 0)
        self.info_changes = self._info_row(info_inner, "待提交改动", "—", 1, 1)

        action_row = tk.Frame(body, bg=T.SURFACE)
        action_row.pack(fill="x", pady=(12, 0))
        self.init_button = FlatButton(action_row, "初始化仓库", kind="secondary", padx=12, pady=5,
                                      font=T.FONT_SMALL, command=self._init_repo)
        self.init_button.pack(side="left")
        self.pull_button = FlatButton(action_row, "拉取远程", kind="secondary", padx=12, pady=5,
                                      font=T.FONT_SMALL, command=self._pull)
        self.pull_button.pack(side="left", padx=(8, 0))
        self.push_button = FlatButton(action_row, "推送", kind="secondary", padx=12, pady=5,
                                      font=T.FONT_SMALL, command=self._push)
        self.push_button.pack(side="left", padx=(8, 0))
        self.api_button = FlatButton(action_row, "API 上传", kind="ghost", padx=10, pady=5,
                                     font=T.FONT_SMALL, command=self._api_push)
        self.api_button.pack(side="left", padx=(8, 0))
        FlatButton(action_row, "刷新状态", kind="ghost", padx=10, pady=5, font=T.FONT_SMALL,
                   command=self.refresh).pack(side="right")

        remote_row = tk.Frame(body, bg=T.SURFACE)
        remote_row.pack(fill="x", pady=(10, 0))
        tk.Label(remote_row, text="目标仓库", bg=T.SURFACE, fg=T.MUTED, font=T.FONT_TINY).pack(
            side="left")
        self.remote_var = tk.StringVar()
        self.remote_entry = tk.Entry(remote_row, textvariable=self.remote_var, bg=T.SURFACE_ALT,
                                     fg=T.TEXT, insertbackground=T.TEXT, relief="flat",
                                     highlightthickness=1, highlightbackground=T.BORDER,
                                     highlightcolor=T.ACCENT, font=T.FONT_SMALL)
        self.remote_entry.pack(side="left", fill="x", expand=True, padx=(8, 8), ipady=4)
        FlatButton(remote_row, "选择", kind="secondary", padx=10, pady=4, font=T.FONT_TINY,
                   command=self._pick_repo).pack(side="left")
        FlatButton(remote_row, "保存并关联", kind="accent", padx=10, pady=4, font=T.FONT_TINY,
                   command=self._save_remote).pack(side="left", padx=(6, 0))

        tk.Label(body, text="待提交的改动", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(
            anchor="w", pady=(16, 6))
        self.change_table = DataTable(body, [("state", "状态", 140, "w"),
                                             ("path", "文件", 440, "w")], height=4,
                                      on_double=self._open_change)
        self.change_table.pack(fill="x")
        self.change_hint = tk.Label(body, text="选择目录后会自动检测改动", bg=T.SURFACE, fg=T.MUTED_DIM,
                                    font=T.FONT_TINY, anchor="w")
        self.change_hint.pack(fill="x", pady=(4, 0))

        footer = tk.Frame(body, bg=T.SURFACE)
        footer.pack(side="bottom", fill="x")
        tk.Label(footer, text="提交说明", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(
            anchor="w", pady=(12, 6))
        self.message_box = TextBox(footer, height=3, bg=T.SURFACE_ALT, font=T.FONT_SMALL,
                                   wrap="word")
        self.message_box.pack(fill="x")

        commit_row = tk.Frame(footer, bg=T.SURFACE)
        commit_row.pack(fill="x", pady=(10, 0))
        self.stage_all = tk.BooleanVar(value=True)
        tk.Checkbutton(commit_row, text="暂存全部改动 (git add -A)", variable=self.stage_all,
                       bg=T.SURFACE, fg=T.MUTED, activebackground=T.SURFACE,
                       activeforeground=T.TEXT, selectcolor=T.SURFACE_ALT, font=T.FONT_SMALL,
                       bd=0, highlightthickness=0).pack(side="left")
        self.push_after = tk.BooleanVar(value=True)
        tk.Checkbutton(commit_row, text="提交后立即推送", variable=self.push_after,
                       bg=T.SURFACE, fg=T.MUTED, activebackground=T.SURFACE,
                       activeforeground=T.TEXT, selectcolor=T.SURFACE_ALT, font=T.FONT_SMALL,
                       bd=0, highlightthickness=0).pack(side="left", padx=(14, 0))
        self.commit_button = FlatButton(commit_row, "提交", kind="secondary", padx=16, pady=6,
                                        command=lambda: self._commit(False))
        self.commit_button.pack(side="right")
        self.commit_push_button = FlatButton(commit_row, "提交并推送", kind="primary", padx=16, pady=6,
                                             command=lambda: self._commit(True))
        self.commit_push_button.pack(side="right", padx=(0, 8))

    def _info_row(self, parent, label, value, row=0, column=0):
        frame = tk.Frame(parent, bg=T.SURFACE_ALT)
        frame.grid(row=row, column=column, sticky="ew", pady=1)
        tk.Label(frame, text=label, bg=T.SURFACE_ALT, fg=T.MUTED, font=T.FONT_TINY, width=9,
                 anchor="w").pack(side="left")
        value_label = tk.Label(frame, text=value, bg=T.SURFACE_ALT, fg=T.TEXT_DIM, font=T.FONT_SMALL,
                               anchor="w")
        value_label.pack(side="left", fill="x", expand=True)
        return value_label

    def _build_history_card(self, parent):
        card = Card(parent, padding=18, bg=T.SURFACE)
        card.pack(fill="both", expand=True)
        body = card.body

        head = tk.Frame(body, bg=T.SURFACE)
        head.pack(fill="x")
        tk.Label(head, text="本地版本历史", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H2).pack(side="left")
        FlatButton(head, "刷新", kind="ghost", padx=10, pady=4, font=T.FONT_SMALL,
                   command=self._load_log).pack(side="right")
        tk.Label(body, text="回退会改写本地提交历史，建议先确认已备份",
                 bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY, anchor="w").pack(fill="x", pady=(4, 8))

        self.log_scroll = ScrollFrame(body, bg=T.SURFACE)
        self.log_scroll.pack(fill="both", expand=True)

        tk.Label(body, text="操作输出", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(
            anchor="w", pady=(12, 6))
        self.output = TextBox(body, height=7, bg=T.SURFACE_ALT, font=T.FONT_MONO_S, wrap="word",
                              editable=False)
        self.output.pack(fill="x")

    # ------------------------------------------------------------------ 状态
    def on_show(self, **kwargs):
        saved = self.app.config_store.get("last_local_path", "")
        if not self.path and saved:
            self.path = saved
            self.path_var.set(saved)
        if self.app.git.available:
            self.git_warning.pack_forget()
        else:
            self.git_warning.pack(fill="x", pady=(12, 0), after=self.path_row)
        if self.path:
            self.refresh()

    def _set_busy(self, busy):
        self._busy = busy
        for button in (self.init_button, self.pull_button, self.push_button, self.api_button,
                       self.commit_button, self.commit_push_button):
            button.set_enabled(not busy)

    def _choose_dir(self):
        initial = self.path or os.path.expanduser("~")
        path = filedialog.askdirectory(title="选择本地项目目录", initialdir=initial, parent=self.app)
        if path:
            self.path = os.path.normpath(path)
            self.path_var.set(self.path)
            self.app.config_store.set("last_local_path", self.path)
            self.refresh()

    def _open_folder(self):
        if self.path and os.path.isdir(self.path):
            self.app.open_in_browser(self.path)

    def _current_path(self):
        path = (self.path_var.get() or "").strip().strip('"')
        if path and os.path.isdir(path):
            self.path = os.path.normpath(path)
            return True
        self.app.toast.show("请先选择一个存在的本地目录", "warn")
        return False

    def _open_change(self, index):
        if not self.path or index < 0 or index >= len(getattr(self, "changes", [])):
            return
        rel = self.changes[index].get("path", "")
        full = os.path.join(self.path, rel.replace("/", os.sep))
        folder = full if os.path.isdir(full) else os.path.dirname(full)
        if os.path.isdir(folder):
            self.app.open_in_browser(folder)
        else:
            self.app.toast.show("文件所在目录不存在：{}".format(folder), "warn")

    def refresh(self):
        if not self._current_path():
            return
        if self._busy:
            return
        self._set_busy(True)
        self.app.set_status("正在读取本地仓库状态…", "busy")
        path = self.path
        git = self.app.git

        def work():
            state = {"is_repo": git.is_repo(path)}
            if not state["is_repo"]:
                return state
            state["branch"] = git.current_branch(path)
            state["remotes"] = git.remotes(path)
            state["remote"] = git.remote_url(path)
            if state["remote"] and self.app.config_store.get("auto_fetch", False):
                git.fetch(path)
            state["changes"] = git.status(path)
            state["ahead"], state["behind"] = git.ahead_behind(path)
            state["upstream"] = git.has_upstream(path)
            state["has_commits"] = git.has_commits(path)
            state["log"] = git.log(path, limit=40)
            return state

        self.app.run_task(work, done=self._apply_state, error=self._state_error)

    def _state_error(self, exc):
        self._set_busy(False)
        self.app.toast.show("读取状态失败：{}".format(exc), "error")

    def _apply_state(self, state):
        self._set_busy(False)
        self.app.config_store.set("last_local_path", self.path, save=False)
        if not state.get("is_repo"):
            self.mode_badge.configure(text="非 Git 仓库", fg=T.YELLOW)
            self.info_branch.configure(text="—")
            self.info_remote.configure(text="—")
            self.info_sync.configure(text="—")
            self.info_changes.configure(text="—")
            self.remote_var.set("")
            self.changes = []
            self.change_table.clear()
            self.change_hint.configure(text="该目录还不是 Git 仓库，可点击「初始化仓库」创建后再关联远程")
            self._clear_log_rows()
            tk.Label(self.log_scroll.inner, text="初始化仓库后这里会显示本地提交历史",
                     bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_SMALL).pack(pady=24)
            self.init_button.set_enabled(True)
            return

        branch = state.get("branch") or "(空仓库)"
        self.mode_badge.configure(text="Git 仓库", fg=T.GREEN)
        self.info_branch.configure(text=branch)
        remote = state.get("remote") or ""
        self.info_remote.configure(text=remote or "未关联远程仓库")
        if remote and not self.remote_var.get():
            try:
                owner, name = parse_repo_reference(remote)
                self.remote_var.set("{}/{}".format(owner, name))
            except ValueError:
                self.remote_var.set(remote)
        ahead, behind = state.get("ahead", 0), state.get("behind", 0)
        if remote and not state.get("upstream") and state.get("has_commits"):
            self.info_sync.configure(text="本地提交尚未推送到远程")
        elif ahead or behind:
            self.info_sync.configure(text="领先 {} 个提交 · 落后 {} 个提交".format(ahead, behind))
        else:
            self.info_sync.configure(text="与远程一致（无待推送提交）")

        changes = state.get("changes", [])
        self.changes = changes
        self.change_table.set_rows(
            changes,
            values_builder=lambda row: ("{}  {}".format(row["code"], row["label"]), row["path"]),
        )
        self.info_changes.configure(text="{} 个文件".format(len(changes)) if changes else "无改动")
        self.change_hint.configure(
            text="双击文件可打开所在目录" if changes else "工作区干净，可以继续编写代码"
        )
        self.log_commits = state.get("log", [])
        self._render_log()

    # ------------------------------------------------------------------ 历史
    def _clear_log_rows(self):
        for child in self.log_scroll.inner.winfo_children():
            child.destroy()

    def _render_log(self):
        self._clear_log_rows()
        if not self.log_commits:
            tk.Label(self.log_scroll.inner, text="暂无本地提交记录", bg=T.SURFACE, fg=T.MUTED_DIM,
                     font=T.FONT_SMALL).pack(pady=24)
            return
        for index, commit in enumerate(self.log_commits):
            row = tk.Frame(self.log_scroll.inner, bg=T.SURFACE_ALT, highlightthickness=1,
                           highlightbackground=T.BORDER)
            row.pack(fill="x", pady=(0, 6), padx=(0, 2))
            body = tk.Frame(row, bg=T.SURFACE_ALT)
            body.pack(fill="x", padx=10, pady=8)
            tk.Label(body, text=commit["short"], bg=T.SURFACE_ALT, fg=T.ACCENT,
                     font=T.FONT_MONO_S).pack(side="left")
            text_box = tk.Frame(body, bg=T.SURFACE_ALT)
            text_box.pack(side="left", padx=(10, 0), fill="x", expand=True)
            tk.Label(text_box, text=commit["subject"] or "（无提交说明）", bg=T.SURFACE_ALT,
                     fg=T.TEXT_DIM, font=T.FONT_SMALL, anchor="w", justify="left",
                     wraplength=240).pack(fill="x")
            meta = "{} · {}".format(commit["author"], commit["date"])
            for ref in commit.get("refs", [])[:2]:
                meta = "{} · {}".format(meta, ref)
            tk.Label(text_box, text=meta, bg=T.SURFACE_ALT, fg=T.MUTED_DIM,
                     font=T.FONT_TINY, anchor="w").pack(fill="x")
            buttons = tk.Frame(body, bg=T.SURFACE_ALT)
            buttons.pack(side="right")
            FlatButton(buttons, "反向提交", kind="link", padx=6, pady=2, font=T.FONT_TINY,
                       command=lambda c=commit: self._revert(c)).pack(side="right")
            FlatButton(buttons, "回退到此", kind="link", padx=6, pady=2, font=T.FONT_TINY,
                       command=lambda c=commit: self._rollback_local(c)).pack(side="right",
                                                                             padx=(0, 4))
            if index == 0:
                Badge(body, "HEAD", T.GREEN).pack(side="right", padx=(0, 6))

    def _load_log(self):
        if not self._current_path() or self._busy:
            return
        if not self.app.git.is_repo(self.path):
            self.refresh()
            return

        def work():
            return self.app.git.log(self.path, limit=40)

        def done(commits):
            self.log_commits = commits
            self._render_log()

        self.app.run_task(work, done=done, error=self._state_error, busy="读取提交历史…")

    # ------------------------------------------------------------------ 操作
    @staticmethod
    def _friendly_git_error(result):
        text = (result.text or "").strip()
        lower = text.lower()
        reset = "connection was reset" in lower or "timed out" in lower or "timeout" in lower
        if looks_like_proxy_failure(text):
            match = re.search(r"Failed to connect to ([^\s]+) port (\d+)", text, re.I)
            target = "{}:{}".format(match.group(1), match.group(2)) if match else "本机代理"
            base = ("无法连接代理 {}（该代理可能已关闭）。可在设置中心清除 Git 代理配置，"
                    "或填写可用的代理地址后重试。".format(target))
            if reset:
                base += "已自动改为直连重试，但仍被重置或超时，请确认网络能直接访问 github.com。"
            return base
        if reset or "failed to connect to github.com" in lower:
            return ("无法连接 GitHub（连接被重置或超时）。请确认本机网络能直接访问 github.com；"
                    "如需代理，请在设置中心填写可用的代理地址后重试。")
        if "could not resolve host" in lower:
            return "无法解析 github.com，请检查网络连接或代理设置。"
        if "no tracking information" in lower:
            return ("当前分支还没有关联远程分支，直接点「推送」会自动建立关联；"
                    "需要同步远程改动时再点「拉取远程」。")
        if "couldn't find remote ref" in lower or "could not find remote ref" in lower:
            return "远程还没有这个分支（仓库可能是空的），不需要拉取，直接点「推送」即可。"
        if "unrelated histories" in lower:
            return ("本地与远程是两段独立的历史（常见于先通过网页/API 上传过内容）。"
                    "可在项目目录执行 git fetch origin 后 git reset --soft origin/main 对齐。")
        if "authentication failed" in lower or "permission denied" in lower or "error: 403" in lower:
            return "认证失败：请重新登录，并确认令牌具备 repo 权限。"
        if "non-fast-forward" in lower or "rejected" in lower:
            return "远程已有新提交，请先点击「拉取远程」再推送。"
        return text[:200] or "未知错误"

    def _run_git(self, title, args, auth=False, refresh=True, after=None, on_fail=None):
        if not self._current_path():
            return
        if not self.app.git.available:
            self.app.toast.show("未检测到 Git，请先在设置中心配置", "error")
            return
        if self._busy:
            return
        self._set_busy(True)
        self.app.set_status("{}…".format(title), "busy")
        git = self.app.git
        path = self.path

        def on_line(line):
            self.app.post(self.output.append, line)

        def work():
            return git.run_stream(args, cwd=path, auth=auth, on_line=on_line)

        def done(result):
            self._set_busy(False)
            if result.ok:
                self.app.toast.show("{} 完成".format(title), "success")
                self.app.set_status("{} 完成".format(title), "ok")
                if after:
                    try:
                        after()
                    except Exception as exc:
                        logger.error("操作后处理失败", exc)
            else:
                logger.warn("{} 失败：{}".format(title, (result.text or "").strip()[:500]))
                self.app.toast.show("{} 失败：{}".format(title, self._friendly_git_error(result)),
                                    "error")
                self.app.set_status("{} 失败".format(title), "error")
                self.output.append("提示：可在左侧「网络诊断」点击「开始检测」查看具体原因")
                if on_fail:
                    try:
                        on_fail(result)
                    except Exception as exc:
                        logger.error("失败后处理异常", exc)
            if refresh:
                self.refresh()

        self.app.run_task(work, done=done, error=self._state_error)

    def _init_repo(self):
        if not self._current_path():
            return
        branch = self.app.config_store.get("preferred_branch", "main") or "main"
        self._run_git("初始化仓库", ["init", "-b", branch])

    def _save_remote(self):
        if not self._current_path():
            return
        value = self.remote_var.get().strip()
        if not value:
            self.app.toast.show("请填写目标仓库，如 owner/repo", "warn")
            return
        try:
            owner, name = parse_repo_reference(value)
        except ValueError as exc:
            self.app.toast.show(str(exc), "error")
            return
        if not self.app.git.is_repo(self.path):
            branch = self.app.config_store.get("preferred_branch", "main") or "main"
            confirmed = messagebox.askyesno(
                "初始化仓库",
                "当前目录还不是 Git 仓库，无法关联远程。\n\n是否立即初始化为 {} 分支？".format(branch),
                parent=self.app,
            )
            if not confirmed:
                return
            result = self.app.git.init(self.path, branch)
            if not result.ok:
                self.app.toast.show("初始化失败：{}".format((result.text or "")[:200]), "error")
                return
            self.output.append("$ git init -b {}".format(branch))
        url = clone_url(owner, name)
        result = self.app.git.set_remote(self.path, url)
        if result.ok:
            self.remote_var.set("{}/{}".format(owner, name))
            self.app.toast.show("已关联目标仓库 {}/{}".format(owner, name), "success")
            self.output.append("$ git remote set-url origin {}".format(url))
            self.refresh()
        else:
            self.app.toast.show("关联失败：{}".format(result.text), "error")

    def _pull(self):
        if not self._current_path():
            return
        branch = self.app.git.current_branch(self.path) if self.path else ""
        args = ["pull", "--no-rebase", "--progress"]
        if branch:
            args += ["origin", branch]
        has_upstream = self.app.git.has_upstream(self.path)

        def after():
            if branch:
                self.app.git.set_upstream(self.path, branch)

        self._run_git("拉取远程", args, auth=True,
                      after=after if branch and not has_upstream else None)

    def _push(self):
        if not self.app.is_authenticated:
            self.app.toast.show("推送需要 GitHub 授权，请先登录", "warn")
            self.app.show_page("login")
            return
        if not self._current_path():
            return
        remote = self.app.git.remote_url(self.path)
        if not remote:
            self.app.toast.show("尚未关联远程仓库，请先填写 owner/repo 并点击「保存并关联」", "warn")
            return
        branch = self.app.git.current_branch(self.path) if self.path else ""
        if self.app.config_store.get("confirm_before_push", True):
            confirmed = messagebox.askyesno(
                "确认推送",
                "即将把分支 {} 推送到：\n{}\n\n是否继续？".format(branch or "(当前分支)", remote),
                parent=self.app,
            )
            if not confirmed:
                return
        self._run_git("推送", ["push", "-u", "origin", branch] if branch else ["push"], auth=True,
                      on_fail=self._offer_api_push)

    # ------------------------------------------------------------------ API 上传
    @staticmethod
    def _looks_like_network_error(text):
        value = (text or "").lower()
        return any(hint in value for hint in (
            "unable to access", "could not resolve host", "connection was reset",
            "timed out", "failed to connect", "tunnel connection failed",
            "proxy connect aborted", "couldn't connect to server", "early eof",
        ))

    def _offer_api_push(self, result):
        if not self._looks_like_network_error(result.text):
            return
        if not messagebox.askyesno(
                "改用 API 上传",
                "git 无法连接 github.com（网络或代理问题），但 GitHub 接口可能仍然可用。\n\n"
                "是否改用 GitHub API 直接上传当前提交？\n"
                "上传后远端就有内容了（本地多条提交会合并成远端一个提交）。",
                parent=self.app):
            return
        self._api_push(confirm=False)

    def _api_push(self, confirm=True):
        if not self.app.is_authenticated:
            self.app.toast.show("API 上传需要先登录 GitHub", "warn")
            self.app.show_page("login")
            return
        if not self._current_path() or self._busy:
            return
        remote = self.app.git.remote_url(self.path)
        try:
            owner, name = parse_repo_reference(remote or "")
        except ValueError:
            self.app.toast.show("请先在「目标仓库」填写 owner/repo 并保存关联", "warn")
            return
        branch = self.app.git.current_branch(self.path) or "main"
        message = (self.message_box.get_text().strip()
                   or apipush.last_commit_message(self.path)
                   or "通过 RepoMate 上传")
        login = (self.app.user or {}).get("login") or "repomate"
        author = {
            "name": self.app.git.config_value(self.path, "user.name") or login,
            "email": (self.app.git.config_value(self.path, "user.email")
                      or "{}@users.noreply.github.com".format(login)),
        }
        if confirm and not messagebox.askyesno(
                "通过 API 上传",
                "将通过 GitHub 接口上传当前提交内容到：\n{}/{}\n分支：{}\n\n"
                "适合 git 连不上 github.com 的网络；本地多条提交会合并成远端一个提交。\n\n继续吗？"
                .format(owner, name, branch),
                parent=self.app):
            return
        self._set_busy(True)
        self.app.set_status("正在通过 API 上传…", "busy")
        self.output.append("$ API 上传 {}/{}（分支 {}）".format(owner, name, branch))
        client = self.app.client
        path = self.path

        def progress(line):
            self.app.post(self.output.append, line)

        def work():
            return apipush.upload_head(client, owner, name, branch, path, message, author,
                                       on_progress=progress)

        self.app.run_task(work, done=lambda r: self._api_done(r, branch),
                          error=self._api_error, busy="正在通过 API 上传…")

    def _api_done(self, result, branch):
        self._set_busy(False)
        if result.get("changed"):
            self.output.append("上传完成：{} 个新文件，提交 {}".format(
                result["uploaded"], result["commit"][:8]))
            self.app.toast.show("已通过 API 上传，提交 {}".format(result["commit"][:8]), "success")
            self.app.set_status("已通过 API 上传", "ok")
            self._align_after_api(branch)
        else:
            self.output.append("远端内容与本地一致，无需上传")
            self.app.toast.show("远端已是最新，无需上传", "info")
            self.app.set_status("远端已是最新", "ok")
        self.refresh()

    def _api_error(self, exc):
        self._set_busy(False)
        logger.error("API 上传失败", exc if isinstance(exc, Exception) else None)
        self.app.toast.show("API 上传失败：{}".format(exc), "error")
        self.app.set_status("API 上传失败", "error")
        self.output.append("API 上传失败：{}".format(exc))

    def _align_after_api(self, branch):
        git = self.app.git
        path = self.path

        def work():
            fetched = git.run(["fetch", "origin", branch], cwd=path, timeout=60, quiet=True)
            if not fetched.ok:
                return False
            git.run(["reset", "--soft", "origin/{}".format(branch)], cwd=path, timeout=30,
                    quiet=True)
            git.set_upstream(path, branch)
            return True

        def done(ok):
            if ok:
                self.output.append("本地分支已对齐到 origin/{}".format(branch))
            else:
                self.output.append("提示：网络恢复后点「拉取远程」即可让本地与远端对齐")
            self.refresh()

        def failed(exc):
            logger.warn("API 上传后对齐失败：{}".format(exc))
            self.output.append("提示：网络恢复后点「拉取远程」即可让本地与远端对齐")

        self.app.run_task(work, done=done, error=failed)

    def _commit(self, and_push):
        if not self._current_path():
            return
        if self._busy:
            return
        if not self.app.git.available:
            self.app.toast.show("未检测到 Git，请先在设置中心配置", "error")
            return
        message = self.message_box.get_text()
        if not message:
            self.message_box.text.focus_set()
            self.app.toast.show("请填写提交说明", "warn")
            return
        if and_push and not self.app.is_authenticated:
            self.app.toast.show("推送需要 GitHub 授权，请先登录", "warn")
            self.app.show_page("login")
            return

        git = self.app.git
        path, stage = self.path, self.stage_all.get()
        branch = self.app.config_store.get("preferred_branch", "main") or "main"

        # 目录还不是仓库时，引导先初始化，而不是直接抛 git 报错
        if not git.is_repo(path):
            confirmed = messagebox.askyesno(
                "初始化仓库",
                "当前目录还不是 Git 仓库，无法提交。\n\n是否立即初始化为 {} 分支？".format(branch),
                parent=self.app,
            )
            if not confirmed:
                return
            result = git.init(path, branch)
            if not result.ok:
                self.app.toast.show("初始化失败：{}".format((result.text or "")[:200]), "error")
                return
            self.output.append("$ git init -b {}".format(branch))

        # 没有远程仓库时，改为只提交到本地
        push = and_push
        if push and not git.remote_url(path):
            push = messagebox.askyesno(
                "尚未关联远程仓库",
                "当前项目还没有关联 GitHub 仓库，无法推送。\n\n"
                "是否只提交到本地？（之后可在上方填写 owner/repo，点击「保存并关联」后再推送）",
                parent=self.app,
            )
            if not push:
                self.app.toast.show("请先填写目标仓库并点击「保存并关联」", "warn")
                return

        user = self.app.user or {}
        login = (user.get("login") or "").strip()
        identity_name = (user.get("name") or login or "RepoMate").strip()
        identity_email = ("{}@users.noreply.github.com".format(login)
                          if login else "repomate@localhost")

        self._set_busy(True)
        self.app.set_status("正在提交…", "busy")
        self.output.append("$ git commit -m \"{}\"".format(message.splitlines()[0]))

        def work():
            if not git.config_value(path, "user.email"):
                git.set_local_identity(path, identity_name, identity_email)
            if stage:
                git.add_all(path)
            return git.commit(path, message, all_files=False)

        def done(result):
            self._set_busy(False)
            if not result.ok:
                text = result.text or ""
                if "nothing to commit" in text or "无文件要提交" in text:
                    if push:
                        self.output.append("没有新的改动，直接推送已有提交…")
                        self.app.toast.show("没有新的改动，正在推送已有提交", "info")
                        self._push()
                    else:
                        self.app.toast.show("没有需要提交的改动", "warn")
                        self.app.set_status("没有改动可提交", "warn")
                        self.refresh()
                    return
                if "Please tell me who you are" in text or "unable to auto-detect email" in text:
                    self.app.toast.show("提交失败：请在设置中心或 Git 中配置用户名与邮箱", "error")
                    self.app.set_status("提交失败", "error")
                else:
                    self.app.toast.show("提交失败：{}".format(text[:200]), "error")
                    self.app.set_status("提交失败", "error")
                self.refresh()
                return
            self.output.append(result.out or "提交成功")
            self.message_box.clear()
            self.app.toast.show("已生成新的版本提交", "success")
            if push:
                self._push()
            else:
                self.refresh()

        self.app.run_task(work, done=done, error=self._state_error)

    def _rollback_local(self, commit):
        confirmed = messagebox.askyesno(
            "回退本地版本",
            "确定把本地工作区回退到 {}（{}）吗？\n\n"
            "未提交的改动会被丢弃，回退前的 HEAD 会自动保存为备份分支，可在需要时找回。".format(
                commit["short"], commit["subject"][:40]),
            parent=self.app,
        )
        if not confirmed:
            return
        git = self.app.git
        path = self.path
        backup = "backup-{}".format(time.strftime("%Y%m%d-%H%M%S"))
        self._set_busy(True)
        self.app.set_status("正在回退本地版本…", "busy")

        def work():
            git.create_branch(path, backup)
            return git.reset_hard(path, commit["sha"])

        def done(result):
            self._set_busy(False)
            if result.ok:
                self.output.append("已回退到 {}，原 HEAD 备份分支：{}".format(commit["short"], backup))
                self.app.toast.show("已回退，原状态保存在分支 {}".format(backup), "success")
            else:
                self.app.toast.show("回退失败：{}".format(result.text[:200]), "error")
            self.refresh()

        self.app.run_task(work, done=done, error=self._state_error)

    def _revert(self, commit):
        confirmed = messagebox.askyesno(
            "撤销提交",
            "将创建一个新提交来反向应用 {}（{}）的改动，历史记录保留。\n继续吗？".format(
                commit["short"], commit["subject"][:40]),
            parent=self.app,
        )
        if not confirmed:
            return
        self._run_git("撤销提交", ["revert", "--no-edit", commit["sha"]])

    # ------------------------------------------------------------------ 仓库选择
    def _pick_repo(self):
        if not self.app.is_authenticated:
            self.app.toast.show("请先登录 GitHub", "warn")
            return
        dialog = tk.Toplevel(self.app)
        dialog.title("选择目标仓库")
        dialog.configure(bg=T.BG)
        dialog.geometry("620x520")
        dialog.transient(self.app)
        dialog.grab_set()
        head = tk.Frame(dialog, bg=T.SURFACE)
        head.pack(fill="x")
        tk.Label(head, text="我的仓库", bg=T.SURFACE, fg=T.TEXT, font=T.FONT_H3).pack(
            side="left", padx=16, pady=12)
        tk.Label(head, text="双击选择", bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY).pack(
            side="right", padx=16)
        search_var = tk.StringVar()
        search = tk.Entry(dialog, textvariable=search_var, bg=T.SURFACE_ALT, fg=T.TEXT,
                          insertbackground=T.TEXT, relief="flat", font=T.FONT_SMALL)
        search.pack(fill="x", padx=16, pady=(12, 8), ipady=5)
        search.focus_set()
        table = DataTable(dialog, [("name", "仓库", 300, "w"), ("branch", "默认分支", 120, "w"),
                                   ("private", "类型", 90, "w")], height=14)
        table.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        status = tk.Label(dialog, text="正在加载…", bg=T.BG, fg=T.MUTED, font=T.FONT_TINY)
        status.pack(fill="x", padx=16, pady=(0, 10))
        state = {"all": []}

        def render(items):
            table.set_rows(items, values_builder=lambda r: (
                r.get("full_name"), r.get("default_branch", "main"),
                "私有" if r.get("private") else "公开"))
            status.configure(text="共 {} 个仓库".format(len(items)))

        def work():
            data = self.app.client.list_repos(page=1, per_page=100, scope="all")
            return data.get("items", [])

        def loaded(items):
            state["all"] = items
            render(items)

        self.app.run_task(work, done=loaded,
                          error=lambda exc: status.configure(text="加载失败：{}".format(exc)))

        def filter_rows(*_a):
            query = search_var.get().strip().lower()
            render([r for r in state["all"] if query in (r.get("full_name") or "").lower()])

        search_var.trace_add("write", filter_rows)

        def choose(index):
            if 0 <= index < len(state["all"]):
                filtered_query = search_var.get().strip().lower()
                visible = [r for r in state["all"]
                           if filtered_query in (r.get("full_name") or "").lower()]
                if 0 <= index < len(visible):
                    self.remote_var.set(visible[index].get("full_name", ""))
                    dialog.destroy()

        table.tree.bind("<Double-1>", lambda _e: choose(table.selected_index()))
        FlatButton(dialog, "关闭", kind="secondary", padx=16, pady=5,
                   command=dialog.destroy).pack(pady=(0, 12))

    # ------------------------------------------------------------------
    def on_hide(self):
        pass

    def on_logout(self):
        self.path = ""
        self.path_var.set("")
        self.change_table.clear()
        self._clear_log_rows()
