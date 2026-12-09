"""自定义控件集合：卡片、按钮、滚动容器、表格、日志框、提示条等。"""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from . import theme as T

BUTTON_KINDS = {
    "primary": (T.GREEN_DARK, T.GREEN_HOVER, "#ffffff", T.GREEN_DARK, 0),
    "accent": (T.ACCENT, "#4b9bff", "#ffffff", T.ACCENT, 0),
    "secondary": (T.SURFACE_ALT, T.SURFACE_HOVER, T.TEXT, T.BORDER, 1),
    "ghost": (T.SURFACE, T.SURFACE_HOVER, T.TEXT_DIM, T.SURFACE, 0),
    "danger": (T.RED_DARK, T.RED, "#ffffff", T.RED_DARK, 0),
    "link": (T.SURFACE, T.SURFACE, T.ACCENT, T.SURFACE, 0),
}


class Card(tk.Frame):
    def __init__(self, master, padding=16, bg=T.SURFACE, **kwargs):
        super().__init__(master, bg=bg, bd=0, highlightthickness=1,
                         highlightbackground=T.BORDER, highlightcolor=T.BORDER, **kwargs)
        self.body = tk.Frame(self, bg=bg)
        self.body.pack(fill="both", expand=True, padx=padding, pady=padding)


class FlatButton(tk.Label):
    """自绘扁平按钮，支持悬停/禁用状态。"""

    def __init__(self, master, text, command=None, kind="secondary", padx=14, pady=7,
                 font=None, width=None, bg=None, anchor="center", **kwargs):
        base, hover, fg, border, border_width = BUTTON_KINDS.get(kind, BUTTON_KINDS["secondary"])
        if bg is not None:
            base = hover = bg
        self._base = base
        self._hover = hover
        self._fg = fg
        self._enabled = True
        self._command = command
        super().__init__(master, text=text, bg=base, fg=fg, font=font or T.FONT_BOLD,
                         padx=padx, pady=pady, cursor="hand2", anchor=anchor,
                         highlightthickness=border_width,
                         highlightbackground=border, highlightcolor=border, **kwargs)
        if width:
            self.configure(width=width)
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)

    # ------------------------------------------------------------------
    def _on_enter(self, _event=None):
        if self._enabled:
            self.configure(bg=self._hover)

    def _on_leave(self, _event=None):
        if self._enabled:
            self.configure(bg=self._base)

    def _on_click(self, _event=None):
        if self._enabled and self._command:
            self._command()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = bool(enabled)
        self.configure(cursor="hand2" if enabled else "arrow",
                       bg=self._base if enabled else T.SURFACE_ALT,
                       fg=self._fg if enabled else T.MUTED_DIM)

    def set_text(self, text: str) -> None:
        self.configure(text=text)

    def set_kind(self, kind: str) -> None:
        base, hover, fg, border, border_width = BUTTON_KINDS.get(kind, BUTTON_KINDS["secondary"])
        self._base, self._hover, self._fg = base, hover, fg
        self.configure(bg=base, fg=fg, highlightbackground=border, highlightcolor=border,
                       highlightthickness=border_width)


class ScrollFrame(tk.Frame):
    """带滚动条的垂直容器，内容放在 self.inner。"""

    def __init__(self, master, bg=T.BG, height=None, **kwargs):
        super().__init__(master, bg=bg, **kwargs)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0,
                                height=height or 0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=self._on_scroll_set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_wheel)
        self.canvas.bind("<Leave>", self._unbind_wheel)
        self.inner.bind("<Enter>", self._bind_wheel)
        self.inner.bind("<Leave>", self._unbind_wheel)

    def _on_scroll_set(self, first, last):
        self.scrollbar.set(first, last)
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.scrollbar.pack_forget()
        else:
            self.scrollbar.pack(side="right", fill="y")

    def _on_inner_configure(self, _event=None):
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self._window, width=event.width)

    def _bind_wheel(self, _event=None):
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)

    def _unbind_wheel(self, _event=None):
        self.canvas.unbind_all("<MouseWheel>")

    def _on_wheel(self, event):
        first, last = self.canvas.yview()
        if first <= 0.0 and event.delta > 0:
            return
        if last >= 1.0 and event.delta < 0:
            return
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def to_top(self) -> None:
        self.canvas.yview_moveto(0)


class LabeledEntry(tk.Frame):
    def __init__(self, master, label, placeholder="", show=None, width=30, bg=T.SURFACE,
                 label_color=T.MUTED, **kwargs):
        super().__init__(master, bg=bg, **kwargs)
        self.configure(bg=bg)
        tk.Label(self, text=label, bg=bg, fg=label_color, font=T.FONT_SMALL,
                 anchor="w").pack(fill="x", pady=(0, 5))
        self.var = tk.StringVar()
        self.entry = ttk.Entry(self, textvariable=self.var, width=width, show=show or "")
        self.entry.pack(fill="x")
        self._placeholder = placeholder
        self._show = show or ""
        if placeholder:
            self._placeholder_active = True
            self.var.set(placeholder)
            self.entry.configure(foreground=T.MUTED_DIM)
            self.entry.bind("<FocusIn>", self._clear_placeholder)
            self.entry.bind("<FocusOut>", self._restore_placeholder)
        else:
            self._placeholder_active = False

    def _clear_placeholder(self, _event=None):
        if self._placeholder_active:
            self._placeholder_active = False
            self.var.set("")
            self.entry.configure(foreground=T.TEXT)

    def _restore_placeholder(self, _event=None):
        if not self.var.get().strip():
            self._placeholder_active = True
            self.var.set(self._placeholder)
            self.entry.configure(foreground=T.MUTED_DIM)

    def get(self) -> str:
        if getattr(self, "_placeholder_active", False):
            return ""
        return self.var.get().strip()

    def set(self, value: str) -> None:
        self._placeholder_active = False
        self.var.set(value or "")
        self.entry.configure(foreground=T.TEXT)

    def focus(self) -> None:
        self.entry.focus_set()


class Badge(tk.Label):
    def __init__(self, master, text, color=T.ACCENT, bg=None, font=None, padx=7, pady=2):
        super().__init__(master, text=text, bg=bg or T.SURFACE_ALT, fg=color,
                         font=font or T.FONT_TINY, padx=padx, pady=pady)


def Divider(master, bg=T.BORDER, pady=8, **kwargs) -> tk.Frame:
    frame = tk.Frame(master, bg=bg, height=1, **kwargs)
    frame.pack(fill="x", pady=pady)
    return frame


class DataTable(tk.Frame):
    """基于 Treeview 的深色表格，列定义：(key, 标题, 宽度, 对齐)。"""

    def __init__(self, master, columns, on_double=None, on_select=None, height=10,
                 bg=T.SURFACE):
        super().__init__(master, bg=bg)
        self.columns = columns
        self._on_double = on_double
        self._on_select = on_select
        self.tree = ttk.Treeview(self, columns=[c[0] for c in columns], show="headings",
                                 height=height, selectmode="browse", style="Treeview")
        for key, title, width, anchor in columns:
            self.tree.heading(key, text=title, anchor="w")
            self.tree.column(key, width=width, anchor=anchor, stretch=True, minwidth=40)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.tree.tag_configure("odd", background=T.SURFACE)
        self.tree.tag_configure("even", background=T.SURFACE_ALT)
        self.tree.tag_configure("muted", foreground=T.MUTED)
        self.tree.bind("<Double-1>", self._double)
        self.tree.bind("<<TreeviewSelect>>", self._select)

    def set_rows(self, rows, values_builder=None) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(rows):
            values = values_builder(row) if values_builder else row if isinstance(row, (list, tuple)) else list(row.values())
            tags = ("even" if index % 2 else "odd",)
            self.tree.insert("", "end", iid=str(index), values=values, tags=tags)

    def clear(self) -> None:
        self.tree.delete(*self.tree.get_children())

    def selected_index(self) -> int:
        selection = self.tree.selection()
        if not selection:
            return -1
        try:
            return int(selection[0])
        except ValueError:
            return -1

    def _double(self, _event=None):
        index = self.selected_index()
        if index >= 0 and self._on_double:
            self._on_double(index)

    def _select(self, _event=None):
        index = self.selected_index()
        if index >= 0 and self._on_select:
            self._on_select(index)


class TextBox(tk.Frame):
    """带滚动条的文本区域（日志 / 提交说明 / 文件预览）。"""

    def __init__(self, master, height=8, bg=T.SURFACE_ALT, font=None, wrap="none",
                 editable=True):
        super().__init__(master, bg=bg)
        self.text = tk.Text(self, height=height, bg=bg, fg=T.TEXT_DIM, font=font or T.FONT_MONO_S,
                            relief="flat", bd=0, insertbackground=T.TEXT, wrap=wrap,
                            padx=10, pady=8, highlightthickness=1,
                            highlightbackground=T.BORDER, highlightcolor=T.ACCENT,
                            selectbackground=T.ACCENT, undo=editable)
        scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=scrollbar.set)
        self.text.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        if not editable:
            self.text.configure(state="disabled")

    def append(self, line: str) -> None:
        self.text.configure(state="normal")
        self.text.insert("end", line.rstrip() + "\n")
        self.text.see("end")
        if str(self.text.cget("state")) == "disabled":
            self.text.configure(state="disabled")

    def set_text(self, content: str) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", content)
        self.text.see("1.0")

    def get_text(self) -> str:
        return self.text.get("1.0", "end").strip()

    def clear(self) -> None:
        self.set_text("")


class EmptyState(tk.Frame):
    def __init__(self, master, title, subtitle="", action_text="", command=None, bg=T.SURFACE):
        super().__init__(master, bg=bg)
        tk.Label(self, text="◌", bg=bg, fg=T.BORDER_LIGHT, font=(T.FONT_FAMILY, 34)).pack(pady=(18, 4))
        tk.Label(self, text=title, bg=bg, fg=T.TEXT_DIM, font=T.FONT_H3).pack()
        if subtitle:
            tk.Label(self, text=subtitle, bg=bg, fg=T.MUTED, font=T.FONT_SMALL,
                     wraplength=520, justify="center").pack(pady=(4, 10))
        if action_text and command:
            FlatButton(self, action_text, command=command, kind="secondary").pack(pady=(6, 18))


class Toast:
    """在窗口右上角浮出的提示条。"""

    def __init__(self, master):
        self.master = master
        self.frame = None
        self._after_id = None

    def show(self, text, kind="info", duration=2600):
        palette = {
            "info": (T.SURFACE_ALT, T.TEXT, T.BORDER),
            "success": ("#132e1c", T.GREEN, "#1f6f3f"),
            "error": ("#32161a", T.RED, "#6b2b2b"),
            "warn": ("#33270f", T.YELLOW, "#6b531f"),
        }
        bg, fg, border = palette.get(kind, palette["info"])
        self._destroy()
        self.frame = tk.Frame(self.master, bg=bg, highlightthickness=1, highlightbackground=border)
        inner = tk.Frame(self.frame, bg=bg)
        inner.pack(padx=14, pady=9)
        tk.Label(inner, text=text, bg=bg, fg=fg, font=T.FONT_SMALL, wraplength=440,
                 justify="left").pack(anchor="w")
        self.frame.place(relx=1.0, y=64, x=-20, anchor="ne")
        self.frame.lift()
        self._after_id = self.master.after(duration, self._destroy)

    def _destroy(self):
        if self._after_id:
            try:
                self.master.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None
        if self.frame is not None:
            self.frame.destroy()
            self.frame = None


class Chip(tk.Frame):
    """小圆点 + 文本的状态标记。"""

    def __init__(self, master, text, color=T.GREEN, bg=T.SURFACE):
        super().__init__(master, bg=bg)
        self.dot = tk.Canvas(self, width=8, height=8, bg=bg, highlightthickness=0)
        self.dot.create_oval(1, 1, 7, 7, fill=color, outline=color)
        self.dot.pack(side="left", padx=(0, 5))
        self.label = tk.Label(self, text=text, bg=bg, fg=T.MUTED, font=T.FONT_TINY)
        self.label.pack(side="left")

    def set(self, text, color):
        self.label.configure(text=text)
        self.dot.itemconfigure(1, fill=color, outline=color)
