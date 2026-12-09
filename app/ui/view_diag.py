"""网络诊断页：一键检测本机到 GitHub 的连通性并给出结论。"""
from __future__ import annotations

import time
import tkinter as tk

from .. import netcheck, logger
from ..constants import APP_NAME_CN, APP_VERSION
from . import theme as T
from .components import Card, FlatButton, ScrollFrame

STATUS_COLOR = {
    "ok": T.GREEN,
    "warn": T.YELLOW,
    "fail": T.RED,
    "skip": T.MUTED_DIM,
}

STATUS_BG = {
    "ok": "#132e1c",
    "warn": "#2f2a12",
    "fail": "#3a1416",
    "skip": T.SURFACE_ALT,
}


class DiagPage(tk.Frame):
    def __init__(self, master, app):
        super().__init__(master, bg=T.BG)
        self.app = app
        self._busy = False
        self._rows = []
        self._last = None
        self._build()

    # ------------------------------------------------------------------ 布局
    def _build(self):
        outer = tk.Frame(self, bg=T.BG)
        outer.pack(fill="both", expand=True, padx=24, pady=(4, 16))

        head_card = Card(outer, padding=18, bg=T.SURFACE)
        head_card.pack(fill="x")
        head = head_card.body
        top = tk.Frame(head, bg=T.SURFACE)
        top.pack(fill="x")
        tk.Label(top, text="网络连通性检测", bg=T.SURFACE, fg=T.TEXT,
                 font=T.FONT_H2).pack(side="left")
        tk.Label(top, text="DNS · 端口 · HTTPS · git 数据通道", bg=T.SURFACE,
                 fg=T.MUTED_DIM, font=T.FONT_TINY).pack(side="left", padx=(10, 0))
        self.copy_btn = FlatButton(top, "复制结果", kind="secondary", padx=14, pady=6,
                                   command=self._copy)
        self.copy_btn.pack(side="right")
        self.copy_btn.set_enabled(False)
        self.run_btn = FlatButton(top, "开始检测", kind="primary", padx=18, pady=6,
                                  command=self._run)
        self.run_btn.pack(side="right", padx=(0, 8))

        tk.Label(head, text="点击右上角「开始检测」后逐项检查本机能否访问 GitHub："
                            "域名能否解析、端口通不通、HTTPS 是否被代理或证书拦截、"
                            "git 通道是否可用。检测不需要登录，结果可直接复制发给他人排查。",
                 bg=T.SURFACE, fg=T.MUTED, font=T.FONT_SMALL, justify="left",
                 anchor="w", wraplength=980).pack(fill="x", pady=(10, 0))

        self.hint = tk.Label(head, text="", bg=T.SURFACE, fg=T.MUTED_DIM, font=T.FONT_TINY,
                             anchor="w")
        self.hint.pack(fill="x", pady=(4, 0))

        result_card = Card(outer, padding=18, bg=T.SURFACE)
        result_card.pack(fill="both", expand=True, pady=(12, 0))
        body = result_card.body

        self.verdict_box = tk.Frame(body, bg=T.SURFACE_ALT, highlightthickness=1,
                                    highlightbackground=T.BORDER)
        self.verdict_box.pack(fill="x")
        inner = tk.Frame(self.verdict_box, bg=T.SURFACE_ALT)
        inner.pack(fill="x", padx=14, pady=11)
        self.verdict_title = tk.Label(inner, text="检测结论", bg=T.SURFACE_ALT, fg=T.MUTED_DIM,
                                      font=T.FONT_TINY, anchor="w")
        self.verdict_title.pack(anchor="w")
        self.verdict_label = tk.Label(inner, text="尚未检测。点击右上角「开始检测」。",
                                      bg=T.SURFACE_ALT, fg=T.TEXT_DIM, font=T.FONT_SMALL,
                                      anchor="w", justify="left", wraplength=940)
        self.verdict_label.pack(anchor="w", pady=(3, 0))

        tk.Label(body, text="检测明细", bg=T.SURFACE, fg=T.MUTED_DIM,
                 font=T.FONT_TINY).pack(anchor="w", pady=(14, 6))
        self.scroll = ScrollFrame(body, bg=T.SURFACE)
        self.scroll.pack(fill="both", expand=True)
        self.rows_frame = self.scroll.inner
        self.rows_frame.bind("<Configure>", self._resize_rows)
        self.empty = tk.Label(self.rows_frame, text="等待检测…", bg=T.SURFACE, fg=T.MUTED_DIM,
                              font=T.FONT_SMALL, anchor="w")
        self.empty.pack(anchor="w", pady=6)

    # ------------------------------------------------------------------ 交互
    def on_show(self, **_kwargs):
        if self._last is None and not self._busy:
            self.verdict_label.configure(text="尚未检测。点击右上角「开始检测」。", fg=T.TEXT_DIM)
            self.verdict_box.configure(highlightbackground=T.BORDER)
            self.hint.configure(text="")

    def on_hide(self):
        pass

    def _set_busy(self, busy):
        self._busy = busy
        self.run_btn.set_enabled(not busy)
        self.copy_btn.set_enabled(bool(self._last) and not busy)

    def _run(self):
        if self._busy:
            return
        proxy = self.app.config_store.get("proxy", "")
        insecure = bool(self.app.config_store.get("insecure_ssl", False))
        git = self.app.git
        self._set_busy(True)
        self._last = None
        self.verdict_label.configure(text="正在检测，请稍候…", fg=T.MUTED)
        self.verdict_box.configure(highlightbackground=T.BORDER)
        self.hint.configure(text="")
        self._clear_rows()
        self.empty = tk.Label(self.rows_frame, text="正在检测…", bg=T.SURFACE, fg=T.MUTED_DIM,
                              font=T.FONT_SMALL, anchor="w")
        self.empty.pack(anchor="w", pady=6)

        def progress(text):
            self.app.post(self.hint.configure, text="状态：{}".format(text))

        def work():
            return netcheck.diagnose(git, proxy, insecure, progress=progress)

        self.app.run_task(work, done=self._done, error=self._error, busy="正在检测网络连通性…")

    def _done(self, diagnosis):
        self._set_busy(False)
        self._last = diagnosis
        self.copy_btn.set_enabled(True)
        self._render(diagnosis)
        logger.warn("网络诊断：{}".format(diagnosis.report().replace("\n", " | ")))
        color = STATUS_COLOR.get(diagnosis.verdict_status, T.TEXT_DIM)
        self.verdict_label.configure(text=diagnosis.verdict_text, fg=color)
        self.verdict_box.configure(highlightbackground=color)
        self.hint.configure(text="检测完成 · {}".format(
            time.strftime("%Y-%m-%d %H:%M:%S")), fg=T.MUTED_DIM)
        self.app.set_status("网络检测完成：{}".format(
            netcheck.STATUS_LABEL.get(diagnosis.verdict_status, "")),
            "ok" if diagnosis.verdict_status == "ok" else "warn")

    def _error(self, exc):
        self._set_busy(False)
        self.verdict_label.configure(text="检测未完成：{}".format(exc), fg=T.RED)
        self.verdict_box.configure(highlightbackground=T.RED)
        self.hint.configure(text="")

    def _clear_rows(self):
        for widget in self.rows_frame.winfo_children():
            widget.destroy()
        self._rows = []

    def _render(self, diagnosis):
        self._clear_rows()
        for check in diagnosis.checks:
            self._add_row(check)
        self.after(50, self._apply_wrap)

    def _add_row(self, check):
        color = STATUS_COLOR.get(check.status, T.MUTED)
        row = tk.Frame(self.rows_frame, bg=T.SURFACE)
        row.pack(fill="x", pady=(0, 8))
        chip = tk.Label(row, text=netcheck.STATUS_LABEL.get(check.status, check.status),
                        bg=STATUS_BG.get(check.status, T.SURFACE_ALT), fg=color,
                        font=T.FONT_TINY, padx=8, pady=1)
        chip.pack(side="left", anchor="n", pady=(1, 0))
        box = tk.Frame(row, bg=T.SURFACE)
        box.pack(side="left", fill="x", expand=True, padx=(10, 0))
        tk.Label(box, text=check.title, bg=T.SURFACE, fg=T.TEXT_DIM, font=T.FONT_BOLD,
                 anchor="w", justify="left").pack(fill="x")
        detail = tk.Label(box, text=check.detail or "—", bg=T.SURFACE, fg=T.MUTED,
                          font=T.FONT_SMALL, anchor="w", justify="left", wraplength=840)
        detail.pack(fill="x", pady=(1, 0))
        advice_label = None
        if check.advice:
            advice_label = tk.Label(box, text="建议：{}".format(check.advice), bg=T.SURFACE,
                                    fg=T.YELLOW, font=T.FONT_SMALL, anchor="w",
                                    justify="left", wraplength=840)
            advice_label.pack(fill="x", pady=(1, 0))
        self._rows.append((detail, advice_label))

    def _resize_rows(self, event):
        for detail, advice in self._rows:
            width = max(320, event.width - 120)
            detail.configure(wraplength=width)
            if advice is not None:
                advice.configure(wraplength=width)

    def _apply_wrap(self):
        width = max(320, self.rows_frame.winfo_width() - 120)
        for detail, advice in self._rows:
            detail.configure(wraplength=width)
            if advice is not None:
                advice.configure(wraplength=width)

    # ------------------------------------------------------------------ 复制
    def _copy(self):
        if not self._last:
            return
        header = "{} v{} 网络诊断 · {}".format(APP_NAME_CN, APP_VERSION,
                                            time.strftime("%Y-%m-%d %H:%M:%S"))
        text = self._last.report(header)
        self.clipboard_clear()
        self.clipboard_append(text)
        self.app.toast.show("诊断结果已复制到剪贴板", "success")
        self.app.set_status("诊断结果已复制", "ok")
