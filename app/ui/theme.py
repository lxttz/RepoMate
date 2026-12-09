"""配色、字体与 ttk 样式（深色 GitHub 风格）。"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk

BG = "#0d1117"
DEEP = "#010409"
SURFACE = "#161b22"
SURFACE_ALT = "#1c2128"
SURFACE_HOVER = "#21262d"
BORDER = "#30363d"
BORDER_LIGHT = "#3d444d"
TEXT = "#e6edf3"
TEXT_DIM = "#c9d1d9"
MUTED = "#8b949e"
MUTED_DIM = "#6e7681"
ACCENT = "#2f81f7"
GREEN = "#3fb950"
GREEN_DARK = "#238636"
GREEN_HOVER = "#2ea043"
RED = "#f85149"
RED_DARK = "#da3633"
YELLOW = "#d29922"
PURPLE = "#a371f7"

FONT_FAMILY = "Microsoft YaHei UI"
FONT_MONO = "Consolas"

FONT_H1 = None
FONT_H2 = None
FONT_H3 = None
FONT_BODY = None
FONT_SMALL = None
FONT_TINY = None
FONT_BOLD = None
FONT_MONO_S = None


def _family(root) -> str:
    try:
        families = set(tkfont.families(root))
    except tk.TclError:
        return "TkDefaultFont"
    for candidate in (FONT_FAMILY, "Microsoft YaHei", "Segoe UI", "PingFang SC", "Noto Sans CJK SC"):
        if candidate in families:
            return candidate
    return "TkDefaultFont"


def apply(root) -> None:
    global FONT_H1, FONT_H2, FONT_H3, FONT_BODY, FONT_SMALL, FONT_TINY, FONT_BOLD, FONT_MONO_S
    family = _family(root)
    FONT_H1 = tkfont.Font(root=root, family=family, size=19, weight="bold")
    FONT_H2 = tkfont.Font(root=root, family=family, size=14, weight="bold")
    FONT_H3 = tkfont.Font(root=root, family=family, size=11, weight="bold")
    FONT_BODY = tkfont.Font(root=root, family=family, size=10)
    FONT_BOLD = tkfont.Font(root=root, family=family, size=10, weight="bold")
    FONT_SMALL = tkfont.Font(root=root, family=family, size=9)
    FONT_TINY = tkfont.Font(root=root, family=family, size=8)
    FONT_MONO_S = tkfont.Font(root=root, family=FONT_MONO, size=9)

    root.configure(bg=BG)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass

    style.configure("TEntry", fieldbackground=SURFACE_ALT, background=SURFACE_ALT,
                    foreground=TEXT, insertcolor=TEXT, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, padding=(8, 7), relief="flat")
    style.map("TEntry", bordercolor=[("focus", ACCENT)],
              fieldbackground=[("disabled", SURFACE)], foreground=[("disabled", MUTED_DIM)])

    style.configure("TCombobox", fieldbackground=SURFACE_ALT, background=SURFACE_ALT,
                    foreground=TEXT, arrowcolor=MUTED, bordercolor=BORDER,
                    lightcolor=BORDER, darkcolor=BORDER, padding=(8, 6), relief="flat")
    style.map("TCombobox",
              fieldbackground=[("readonly", SURFACE_ALT), ("disabled", SURFACE)],
              foreground=[("disabled", MUTED_DIM)],
              bordercolor=[("focus", ACCENT)],
              selectbackground=[("readonly", SURFACE_ALT)],
              selectforeground=[("readonly", TEXT)],
              arrowcolor=[("active", TEXT)])
    root.option_add("*TCombobox*Listbox.background", SURFACE_ALT)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")
    root.option_add("*TCombobox*Listbox.borderWidth", 0)

    style.configure("TScrollbar", background=SURFACE_HOVER, troughcolor=BG, bordercolor=BG,
                    arrowcolor=MUTED, lightcolor=BG, darkcolor=BG, relief="flat", width=11)
    style.map("TScrollbar", background=[("active", BORDER_LIGHT), ("pressed", MUTED_DIM)])

    style.configure("Horizontal.TProgressbar", background=GREEN, troughcolor=SURFACE_ALT,
                    bordercolor=SURFACE_ALT, lightcolor=GREEN, darkcolor=GREEN, thickness=6)
    style.configure("Blue.Horizontal.TProgressbar", background=ACCENT, troughcolor=SURFACE_ALT,
                    bordercolor=SURFACE_ALT, lightcolor=ACCENT, darkcolor=ACCENT, thickness=6)

    style.configure("TCheckbutton", background=SURFACE, foreground=TEXT_DIM, focuscolor=SURFACE,
                    bordercolor=BORDER, indicatorbackground=SURFACE_ALT, indicatorforeground=TEXT)
    style.map("TCheckbutton", background=[("active", SURFACE)],
              indicatorbackground=[("selected", ACCENT)], foreground=[("active", TEXT)])

    style.configure("Treeview", background=SURFACE, fieldbackground=SURFACE, foreground=TEXT_DIM,
                    borderwidth=0, rowheight=30, font=FONT_BODY, bordercolor=BORDER,
                    lightcolor=SURFACE, darkcolor=SURFACE, relief="flat")
    style.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "#ffffff")],
              bordercolor=[("focus", BORDER)], lightcolor=[("focus", SURFACE)],
              darkcolor=[("focus", SURFACE)])
    style.configure("Treeview.Heading", background=SURFACE_ALT, foreground=MUTED,
                    relief="flat", borderwidth=0, font=FONT_SMALL, padding=(6, 7))
    style.map("Treeview.Heading", background=[("active", SURFACE_HOVER)])
