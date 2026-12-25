"""
CASEware Shared Cyber-Ops UI Theme & Widget Library
Matches the netrecon neon cyan / purple glassmorphic aesthetic in native Tkinter.
"""

from __future__ import annotations

import ctypes
import json
import os
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import font as tkfont
from tkinter import ttk
from typing import Callable, Iterable, Optional

VERSION = "2.0"

# ---------------------------------------------------------------------------
# netrecon Neon Blue / Purple Palette
# ---------------------------------------------------------------------------

BG = "#05060e"
BG_ELEV = "#0a0d1f"
SURFACE = "#0d1228"
SURFACE_2 = "#121832"
SURFACE_HOVER = "#162646"
INPUT_BG = "#070916"
HEADER_BG = "#0b1024"

BORDER = "#262d5c"
BORDER_SUBTLE = "#1a2042"
BORDER_STRONG = "#00d4ff"
BORDER_PURPLE = "#a855f7"
BORDER_ALERT = "#f43f8e"

TEXT = "#eef2ff"
TEXT_SOFT = "#cbd5f5"
TEXT_MUTED = "#8b96b8"

BLUE = "#00d4ff"
BLUE_MID = "#38bdf8"
BLUE_DIM = "#0c273b"

PURPLE = "#a855f7"
PURPLE_LIGHT = "#c084fc"
PURPLE_DIM = "#21163d"
INDIGO = "#6366f1"

MINT = "#34d399"
MINT_DIM = "#0d2b26"

ALERT = "#f43f8e"
ALERT_DIM = "#381227"
AMBER = "#fbbf24"
AMBER_DIM = "#33260b"

ACCENT_GRADIENT = ["#00d4ff", "#38bdf8", "#6366f1", "#a855f7", "#ec4899", "#a855f7", "#6366f1", "#00d4ff"]


# ---------------------------------------------------------------------------
# Paths, Formatting & Preferences Helpers
# ---------------------------------------------------------------------------


def suite_dir() -> Path:
    """Returns the root CASEware folder whether run from Code/*.pyw or root *.exe."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    here = Path(__file__).resolve().parent
    if here.name.lower() == "code":
        return here.parent
    return here


def resource_path(filename: str) -> Path:
    """Resolves icons or bundled assets for both .pyw source and PyInstaller --onefile."""
    candidates: list[Path] = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / filename)
        candidates.append(Path(meipass) / "Icons" / filename)
    root = suite_dir()
    candidates.extend(
        [
            root / "Icons" / filename,
            root / filename,
            Path(__file__).resolve().parent / filename,
            Path(__file__).resolve().parent / "Icons" / filename,
        ]
    )
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def prefs_path() -> Path:
    return suite_dir() / "caseware_prefs.json"


def load_prefs() -> dict:
    p = prefs_path()
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"hints_enabled": True}


def save_prefs(updates: dict) -> None:
    data = load_prefs()
    data.update(updates)
    try:
        prefs_path().write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


def format_bytes(num_bytes: float) -> str:
    val = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if val < 1024.0 or unit == "TB":
            if unit == "B":
                return f"{int(val)} B"
            return f"{val:.2f} {unit}"
        val /= 1024.0
    return f"{val:.2f} TB"


def format_rate(bytes_per_sec: float) -> str:
    val = float(max(0, bytes_per_sec))
    if val < 1024:
        return f"{val:.0f} B/s"
    if val < 1024 ** 2:
        return f"{val / 1024:.1f} KB/s"
    if val < 1024 ** 3:
        return f"{val / (1024 ** 2):.2f} MB/s"
    return f"{val / (1024 ** 3):.2f} GB/s"


def format_uptime(seconds: float) -> str:
    s = int(max(0, seconds))
    days, s = divmod(s, 86400)
    hours, s = divmod(s, 3600)
    mins, s = divmod(s, 60)
    if days > 0:
        return f"{days}d {hours:02d}h {mins:02d}m"
    if hours > 0:
        return f"{hours}h {mins:02d}m {s:02d}s"
    return f"{mins}m {s:02d}s"


def open_in_explorer(path: Path | str, select_file: bool = False) -> None:
    p = Path(path)
    if not p.exists():
        if p.parent.exists():
            p = p.parent
            select_file = False
        else:
            return
    try:
        if select_file and p.is_file():
            subprocess.Popen(["explorer", "/select,", str(p)])
        else:
            os.startfile(str(p))
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Typography Detection
# ---------------------------------------------------------------------------


_FONT_CACHE: dict[str, str] = {}


def pick_font(root: tk.Misc, candidates: Iterable[str], fallback: str) -> str:
    key = "|".join(candidates)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    try:
        available = {f.lower(): f for f in tkfont.families(root)}
        for cand in candidates:
            if cand.lower() in available:
                _FONT_CACHE[key] = available[cand.lower()]
                return _FONT_CACHE[key]
    except tk.TclError:
        pass
    _FONT_CACHE[key] = fallback
    return fallback


def mono_font(root: tk.Misc, size: int = 9, bold: bool = False) -> tuple:
    fam = pick_font(root, ("Cascadia Code", "JetBrains Mono", "Consolas", "Courier New"), "Consolas")
    return (fam, size, "bold") if bold else (fam, size)


def sans_font(root: tk.Misc, size: int = 9, bold: bool = False) -> tuple:
    fam = pick_font(root, ("Segoe UI Variable", "Segoe UI", "Inter", "Arial"), "Segoe UI")
    return (fam, size, "bold") if bold else (fam, size)


# ---------------------------------------------------------------------------
# Windows 10/11 Dark Titlebar & Window Chrome
# ---------------------------------------------------------------------------


def _colorref(hex_color: str) -> int:
    c = hex_color.lstrip("#")
    r, g, b = int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)
    return (b << 16) | (g << 8) | r


def enable_dark_titlebar(window: tk.Tk | tk.Toplevel) -> None:
    """Applies immersive dark titlebar & cosmic navy caption color on Windows 10/11."""
    if sys.platform != "win32":
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        if not hwnd:
            hwnd = window.winfo_id()
        dwmapi = ctypes.windll.dwmapi
        val = ctypes.c_int(1)
        # DWMWA_USE_IMMERSIVE_DARK_MODE (20 on Win11/20H1+, 19 on earlier Win10)
        res = dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(val), ctypes.sizeof(val))
        if res != 0:
            dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(val), ctypes.sizeof(val))
        # DWMWA_CAPTION_COLOR (35) & DWMWA_BORDER_COLOR (34) on Windows 11
        cap = ctypes.c_int(_colorref(BG_ELEV))
        dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), ctypes.sizeof(cap))
        bdr = ctypes.c_int(_colorref(BORDER))
        dwmapi.DwmSetWindowAttribute(hwnd, 34, ctypes.byref(bdr), ctypes.sizeof(bdr))
    except Exception:
        pass


def apply_window_chrome(
    root: tk.Tk | tk.Toplevel,
    title: str,
    icon_name: Optional[str] = None,
    geometry: Optional[str] = None,
    minsize: Optional[tuple[int, int]] = None,
) -> None:
    root.title(title)
    root.configure(bg=BG)
    if geometry:
        root.geometry(geometry)
    if minsize:
        root.minsize(*minsize)
    if icon_name:
        ico = resource_path(icon_name)
        if ico.exists():
            try:
                root.iconbitmap(str(ico))
            except tk.TclError:
                pass
    root.after(20, lambda: enable_dark_titlebar(root))


# ---------------------------------------------------------------------------
# TTK Styling (netrecon Theme)
# ---------------------------------------------------------------------------


def setup_ttk_styles(root: tk.Misc) -> ttk.Style:
    style = ttk.Style(root)
    style.theme_use("clam")

    f_mono_9 = mono_font(root, 9)
    f_mono_8b = mono_font(root, 8, bold=True)
    f_sans_9 = sans_font(root, 9)

    style.configure("TFrame", background=BG)
    style.configure("Surface.TFrame", background=SURFACE)
    style.configure("Elev.TFrame", background=BG_ELEV)

    # Dark Cyber Treeview
    style.configure(
        "Cyber.Treeview",
        background=INPUT_BG,
        foreground=TEXT,
        fieldbackground=INPUT_BG,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        borderwidth=0,
        font=f_mono_9,
        rowheight=28,
    )
    style.configure(
        "Cyber.Treeview.Heading",
        background=HEADER_BG,
        foreground=PURPLE_LIGHT,
        bordercolor=BORDER,
        lightcolor=HEADER_BG,
        darkcolor=BORDER,
        borderwidth=1,
        relief="flat",
        font=f_mono_8b,
        padding=(8, 7),
    )
    style.map(
        "Cyber.Treeview",
        background=[("selected", SURFACE_HOVER)],
        foreground=[("selected", BLUE)],
    )
    style.map(
        "Cyber.Treeview.Heading",
        background=[("active", SURFACE_2)],
        foreground=[("active", BLUE)],
    )

    # Scrollbars
    style.configure(
        "Cyber.Vertical.TScrollbar",
        troughcolor=INPUT_BG,
        background=BORDER,
        bordercolor=INPUT_BG,
        arrowcolor=PURPLE_LIGHT,
        darkcolor=BORDER,
        lightcolor=BORDER,
        gripcount=0,
        relief="flat",
        width=10,
    )
    style.map(
        "Cyber.Vertical.TScrollbar",
        background=[("active", PURPLE), ("pressed", BLUE)],
        arrowcolor=[("active", BLUE)],
    )
    style.configure(
        "Cyber.Horizontal.TScrollbar",
        troughcolor=INPUT_BG,
        background=BORDER,
        bordercolor=INPUT_BG,
        arrowcolor=PURPLE_LIGHT,
        darkcolor=BORDER,
        lightcolor=BORDER,
        gripcount=0,
        relief="flat",
        width=10,
    )
    style.map(
        "Cyber.Horizontal.TScrollbar",
        background=[("active", PURPLE), ("pressed", BLUE)],
    )

    # Checkbutton
    style.configure(
        "Cyber.TCheckbutton",
        background=SURFACE,
        foreground=TEXT_SOFT,
        font=f_sans_9,
        indicatorcolor=INPUT_BG,
        indicatorrelief=tk.FLAT,
        borderwidth=0,
        focuscolor=SURFACE,
    )
    style.map(
        "Cyber.TCheckbutton",
        background=[("active", SURFACE)],
        foreground=[("active", BLUE)],
        indicatorcolor=[("selected", BLUE), ("active", PURPLE_LIGHT)],
    )

    style.configure(
        "Bg.TCheckbutton",
        background=BG,
        foreground=TEXT_SOFT,
        font=f_sans_9,
        indicatorcolor=INPUT_BG,
        indicatorrelief=tk.FLAT,
        focuscolor=BG,
    )
    style.map(
        "Bg.TCheckbutton",
        background=[("active", BG)],
        foreground=[("active", BLUE)],
        indicatorcolor=[("selected", BLUE), ("active", PURPLE_LIGHT)],
    )

    # Combobox
    style.configure(
        "Cyber.TCombobox",
        fieldbackground=INPUT_BG,
        background=SURFACE_2,
        foreground=TEXT,
        arrowcolor=BLUE,
        bordercolor=BORDER,
        lightcolor=BORDER,
        darkcolor=BORDER,
        selectbackground=SURFACE_HOVER,
        selectforeground=BLUE,
        padding=(6, 4),
    )
    style.map(
        "Cyber.TCombobox",
        fieldbackground=[("readonly", INPUT_BG)],
        bordercolor=[("focus", BLUE), ("active", BLUE_MID)],
        arrowcolor=[("active", PURPLE_LIGHT)],
    )
    root.option_add("*TCombobox*Listbox.background", SURFACE_2)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", SURFACE_HOVER)
    root.option_add("*TCombobox*Listbox.selectForeground", BLUE)

    return style


# ---------------------------------------------------------------------------
# Plain-English Floating Cyber Tooltips (netrecon Hints System)
# ---------------------------------------------------------------------------


class HintManager:
    """Floating plain-English hover tooltips with persistent Hints: On/Off toggle."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.enabled: bool = bool(load_prefs().get("hints_enabled", True))
        self._tip_win: Optional[tk.Toplevel] = None
        self._after_id: Optional[str] = None
        self._current_widget: Optional[tk.Widget] = None
        self._listeners: list[Callable[[bool], None]] = []

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        save_prefs({"hints_enabled": self.enabled})
        if not self.enabled:
            self.hide()
        for cb in self._listeners:
            try:
                cb(self.enabled)
            except Exception:
                pass
        return self.enabled

    def on_change(self, cb: Callable[[bool], None]) -> None:
        self._listeners.append(cb)

    def bind(self, widget: tk.Widget, title: str, text: str) -> None:
        widget.bind("<Enter>", lambda e, w=widget, t=title, d=text: self._schedule(w, t, d, e), add="+")
        widget.bind("<Leave>", lambda _e: self.hide(), add="+")
        widget.bind("<ButtonPress>", lambda _e: self.hide(), add="+")

    def _schedule(self, widget: tk.Widget, title: str, text: str, event: tk.Event) -> None:
        self.hide()
        if not self.enabled:
            return
        self._current_widget = widget
        x = event.x_root + 14
        y = event.y_root + 18
        self._after_id = self.root.after(280, lambda: self._show(title, text, x, y))

    def _show(self, title: str, text: str, x: int, y: int) -> None:
        if not self.enabled:
            return
        self.hide()
        win = tk.Toplevel(self.root)
        win.wm_overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=BORDER_STRONG)

        # Outer border container with 2px cyan top bar
        outer = tk.Frame(win, bg="#070a18", padx=1, pady=1)
        outer.pack(fill=tk.BOTH, expand=True, padx=1, pady=1)

        top_bar = tk.Frame(outer, bg=BLUE, height=2)
        top_bar.pack(fill=tk.X)

        body = tk.Frame(outer, bg="#070a18", padx=10, pady=8)
        body.pack(fill=tk.BOTH, expand=True)

        tk.Label(
            body,
            text=title.upper(),
            bg="#070a18",
            fg=PURPLE_LIGHT,
            font=mono_font(self.root, 7, bold=True),
            anchor="w",
        ).pack(fill=tk.X, pady=(0, 3))

        tk.Label(
            body,
            text=text,
            bg="#070a18",
            fg=TEXT,
            font=sans_font(self.root, 8),
            justify=tk.LEFT,
            wraplength=260,
            anchor="w",
        ).pack(fill=tk.X)

        win.update_idletasks()
        w = win.winfo_reqwidth()
        h = win.winfo_reqheight()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        if x + w > sw - 12:
            x = max(12, x - w - 24)
        if y + h > sh - 12:
            y = max(12, y - h - 24)
        win.wm_geometry(f"+{x}+{y}")
        self._tip_win = win

    def hide(self) -> None:
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._tip_win is not None:
            try:
                self._tip_win.destroy()
            except tk.TclError:
                pass
            self._tip_win = None


# ---------------------------------------------------------------------------
# Toast Notification Manager
# ---------------------------------------------------------------------------


class ToastManager:
    """Non-blocking bottom-right floating cyber toast."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self._frame: Optional[tk.Frame] = None
        self._after_id: Optional[str] = None

    def show(self, message: str, accent: str = BLUE, duration_ms: int = 2400) -> None:
        self.root.after(0, lambda: self._render(message, accent, duration_ms))

    def _render(self, message: str, accent: str, duration_ms: int) -> None:
        if self._after_id is not None:
            try:
                self.root.after_cancel(self._after_id)
            except tk.TclError:
                pass
            self._after_id = None
        if self._frame is not None:
            try:
                self._frame.destroy()
            except tk.TclError:
                pass
            self._frame = None

        frame = tk.Frame(
            self.root,
            bg=SURFACE_2,
            highlightbackground=accent,
            highlightthickness=1,
            padx=14,
            pady=8,
        )
        tk.Frame(frame, bg=accent, width=3).pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
        tk.Label(
            frame,
            text=message,
            bg=SURFACE_2,
            fg=TEXT,
            font=mono_font(self.root, 8, bold=True),
        ).pack(side=tk.LEFT)
        frame.place(relx=1.0, rely=1.0, x=-18, y=-18, anchor="se")
        frame.lift()
        self._frame = frame
        self._after_id = self.root.after(duration_ms, self._dismiss)

    def _dismiss(self) -> None:
        if self._frame is not None:
            try:
                self._frame.destroy()
            except tk.TclError:
                pass
            self._frame = None
        self._after_id = None


# ---------------------------------------------------------------------------
# CyberButton
# ---------------------------------------------------------------------------


class CyberButton(tk.Frame):
    """Sharp cyber-ops button with hover border glow and netrecon variants."""

    VARIANTS = {
        "default": {
            "bg": SURFACE_2,
            "fg": TEXT,
            "border": BORDER,
            "hover_bg": BLUE_DIM,
            "hover_fg": "#ffffff",
            "hover_border": BLUE,
        },
        "primary": {
            "bg": "#3b2e8c",
            "fg": "#ffffff",
            "border": BLUE,
            "hover_bg": "#5b35b5",
            "hover_fg": "#ffffff",
            "hover_border": PURPLE_LIGHT,
        },
        "active": {
            "bg": PURPLE_DIM,
            "fg": "#ffffff",
            "border": BLUE_MID,
            "hover_bg": "#2d1f57",
            "hover_fg": "#ffffff",
            "hover_border": BLUE,
        },
        "danger": {
            "bg": ALERT_DIM,
            "fg": "#fda4af",
            "border": ALERT,
            "hover_bg": "#5c163a",
            "hover_fg": "#ffffff",
            "hover_border": "#fb7185",
        },
        "mint": {
            "bg": MINT_DIM,
            "fg": MINT,
            "border": MINT,
            "hover_bg": "#13423a",
            "hover_fg": "#ffffff",
            "hover_border": "#6ee7b7",
        },
        "ghost": {
            "bg": BG_ELEV,
            "fg": TEXT_MUTED,
            "border": BORDER_SUBTLE,
            "hover_bg": SURFACE_2,
            "hover_fg": BLUE,
            "hover_border": BORDER_STRONG,
        },
    }

    def __init__(
        self,
        parent: tk.Widget,
        text: str,
        command: Optional[Callable[[], None]] = None,
        variant: str = "default",
        padx: int = 12,
        pady: int = 6,
        font_size: int = 8,
        width: Optional[int] = None,
    ):
        self._variant = variant
        self._command = command
        self._enabled = True
        self._hover = False

        pal = self.VARIANTS.get(variant, self.VARIANTS["default"])
        super().__init__(
            parent,
            bg=pal["bg"],
            highlightbackground=pal["border"],
            highlightcolor=pal["hover_border"],
            highlightthickness=1,
            cursor="hand2",
        )
        self.label = tk.Label(
            self,
            text=text,
            bg=pal["bg"],
            fg=pal["fg"],
            font=mono_font(parent, font_size, bold=True),
            padx=padx,
            pady=pady,
            cursor="hand2",
            width=width,
        )
        self.label.pack(fill=tk.BOTH, expand=True)

        for w in (self, self.label):
            w.bind("<Enter>", self._on_enter)
            w.bind("<Leave>", self._on_leave)
            w.bind("<Button-1>", self._on_click)

    def _apply_colors(self) -> None:
        pal = self.VARIANTS.get(self._variant, self.VARIANTS["default"])
        if not self._enabled:
            bg, fg, bdr = INPUT_BG, TEXT_MUTED, BORDER_SUBTLE
            cur = "arrow"
        elif self._hover:
            bg, fg, bdr = pal["hover_bg"], pal["hover_fg"], pal["hover_border"]
            cur = "hand2"
        else:
            bg, fg, bdr = pal["bg"], pal["fg"], pal["border"]
            cur = "hand2"
        self.configure(bg=bg, highlightbackground=bdr, cursor=cur)
        self.label.configure(bg=bg, fg=fg, cursor=cur)

    def _on_enter(self, _e=None) -> None:
        if self._enabled:
            self._hover = True
            self._apply_colors()

    def _on_leave(self, _e=None) -> None:
        self._hover = False
        self._apply_colors()

    def _on_click(self, _e=None) -> None:
        if self._enabled and self._command:
            self._command()

    def set_enabled(self, enabled: bool) -> None:
        self._enabled = enabled
        if not enabled:
            self._hover = False
        self._apply_colors()

    def set_text(self, text: str) -> None:
        self.label.configure(text=text)

    def set_variant(self, variant: str) -> None:
        self._variant = variant
        self._apply_colors()


# ---------------------------------------------------------------------------
# CyberHeader (Tactical Topbar matching netrecon .topbar)
# ---------------------------------------------------------------------------


class CyberHeader(tk.Frame):
    """Tactical cyber-ops topbar with shimmer bar, glowing icon emblem, LED, and action slot."""

    def __init__(
        self,
        parent: tk.Widget,
        eyebrow: str,
        title: str,
        subtitle: str,
        emblem: str = "dash",
        status_text: str = "STANDBY",
        hints: Optional[HintManager] = None,
        version: str = VERSION,
    ):
        super().__init__(parent, bg=BORDER, padx=1, pady=1)
        self._emblem = emblem
        self._shimmer_offset = 0
        self._pulse_phase = 0
        self._is_busy = False
        self._anim_after: Optional[str] = None
        self.bind("<Destroy>", self._on_destroy, add="+")

        # Inner surface with cyan left stripe and purple right stripe
        shell = tk.Frame(self, bg=BG_ELEV)
        shell.pack(fill=tk.BOTH, expand=True)

        # Top 2px gradient shimmer bar
        self._top_canvas = tk.Canvas(shell, height=2, bg=BG_ELEV, highlightthickness=0, bd=0)
        self._top_canvas.pack(fill=tk.X)
        self._top_canvas.bind("<Configure>", lambda _e: self._draw_shimmer())

        body_wrap = tk.Frame(shell, bg=BG_ELEV)
        body_wrap.pack(fill=tk.BOTH, expand=True)

        tk.Frame(body_wrap, bg=BLUE, width=3).pack(side=tk.LEFT, fill=tk.Y)
        tk.Frame(body_wrap, bg=PURPLE, width=3).pack(side=tk.RIGHT, fill=tk.Y)

        content = tk.Frame(body_wrap, bg=BG_ELEV, padx=14, pady=11)
        content.pack(fill=tk.BOTH, expand=True)

        # Left Brand Group
        left = tk.Frame(content, bg=BG_ELEV)
        left.pack(side=tk.LEFT, fill=tk.Y)

        self._icon_canvas = tk.Canvas(
            left,
            width=44,
            height=44,
            bg=SURFACE_2,
            highlightbackground=BLUE,
            highlightthickness=1,
            bd=0,
        )
        self._icon_canvas.pack(side=tk.LEFT, padx=(0, 12))
        self._draw_emblem(BLUE)

        text_col = tk.Frame(left, bg=BG_ELEV)
        text_col.pack(side=tk.LEFT)

        tk.Label(
            text_col,
            text=eyebrow.upper(),
            bg=BG_ELEV,
            fg=BLUE,
            font=mono_font(parent, 7, bold=True),
            anchor="w",
        ).pack(anchor="w")

        title_row = tk.Frame(text_col, bg=BG_ELEV)
        title_row.pack(anchor="w", pady=(1, 1))

        tk.Label(
            title_row,
            text=title,
            bg=BG_ELEV,
            fg="#ffffff",
            font=mono_font(parent, 13, bold=True),
        ).pack(side=tk.LEFT)

        tk.Label(
            title_row,
            text=f"v{version}",
            bg=PURPLE_DIM,
            fg=PURPLE_LIGHT,
            font=mono_font(parent, 7, bold=True),
            padx=6,
            pady=1,
            highlightbackground=PURPLE,
            highlightthickness=1,
        ).pack(side=tk.LEFT, padx=(8, 0))

        self._status_lbl = tk.Label(
            title_row,
            text=status_text.upper(),
            bg=MINT_DIM,
            fg=MINT,
            font=mono_font(parent, 7, bold=True),
            padx=6,
            pady=1,
            highlightbackground=MINT,
            highlightthickness=1,
        )
        self._status_lbl.pack(side=tk.LEFT, padx=(6, 0))

        self.subtitle_lbl = tk.Label(
            text_col,
            text=subtitle,
            bg=BG_ELEV,
            fg=TEXT_MUTED,
            font=mono_font(parent, 8),
            anchor="w",
        )
        self.subtitle_lbl.pack(anchor="w")

        # Right Action Slot
        self.actions_frame = tk.Frame(content, bg=BG_ELEV)
        self.actions_frame.pack(side=tk.RIGHT, padx=(10, 0))

        # Built-in Hints Toggle if HintManager provided
        self.hints_btn: Optional[CyberButton] = None
        if hints is not None:
            self._hints = hints
            self.hints_btn = CyberButton(
                self.actions_frame,
                text="HINTS: ON" if hints.enabled else "HINTS: OFF",
                variant="active" if hints.enabled else "default",
                command=hints.toggle,
                padx=9,
                pady=5,
                font_size=7,
            )
            self.hints_btn.pack(side=tk.LEFT, padx=(0, 6))
            hints.bind(
                self.hints_btn,
                "Plain-English Hints",
                "Toggle helpful hover explanations on or off for buttons, metrics, and filters across CASEware.",
            )
            hints.on_change(self._on_hints_changed)

        self._animate()

    def _on_hints_changed(self, enabled: bool) -> None:
        if self.hints_btn is not None:
            self.hints_btn.set_text("HINTS: ON" if enabled else "HINTS: OFF")
            self.hints_btn.set_variant("active" if enabled else "default")

    def _draw_shimmer(self) -> None:
        c = self._top_canvas
        w = max(1, c.winfo_width())
        c.delete("all")
        segs = 14
        step = w / segs
        n = len(ACCENT_GRADIENT)
        for i in range(segs):
            color = ACCENT_GRADIENT[(i + self._shimmer_offset) % n]
            c.create_rectangle(i * step, 0, (i + 1) * step + 1, 2, fill=color, outline="")

    def _draw_emblem(self, led_color: str) -> None:
        c = self._icon_canvas
        c.delete("all")
        # Subtle inner purple glow box
        c.create_rectangle(3, 3, 41, 41, outline=PURPLE_DIM, width=1)
        if self._emblem == "dash":
            # Radar rings + heartbeat pulse
            c.create_oval(8, 8, 36, 36, outline=BORDER, width=1)
            c.create_oval(14, 14, 30, 30, outline=PURPLE, width=1)
            c.create_line(7, 23, 14, 23, 18, 13, 23, 31, 27, 20, 31, 23, 37, 23, fill=BLUE, width=2, smooth=False)
        elif self._emblem == "cleaner":
            # Cyber shield + sparkle sweep
            c.create_polygon(22, 7, 35, 12, 33, 27, 22, 36, 11, 27, 9, 12, outline=BLUE, fill=BLUE_DIM, width=2)
            c.create_line(16, 21, 20, 26, 29, 16, fill=PURPLE_LIGHT, width=2)
        elif self._emblem == "sorter":
            # Folder prism / stacked layers
            c.create_polygon(10, 14, 19, 14, 22, 17, 34, 17, 34, 32, 10, 32, outline=BLUE, fill=BLUE_DIM, width=2)
            c.create_line(14, 23, 30, 23, fill=PURPLE_LIGHT, width=2)
            c.create_line(14, 27, 25, 27, fill=BLUE_MID, width=1)
        else:
            # Dock command grid (4 neon nodes)
            c.create_rectangle(10, 10, 20, 20, outline=BLUE, fill=BLUE_DIM, width=2)
            c.create_rectangle(24, 10, 34, 20, outline=PURPLE_LIGHT, fill=PURPLE_DIM, width=2)
            c.create_rectangle(10, 24, 20, 34, outline=PURPLE_LIGHT, fill=PURPLE_DIM, width=2)
            c.create_rectangle(24, 24, 34, 34, outline=BLUE, fill=BLUE_DIM, width=2)

        # Status LED dot in bottom-right
        c.create_oval(33, 33, 41, 41, fill=led_color, outline=BG_ELEV, width=1)

    def set_status(self, text: str, tone: str = "mint", busy: bool = False) -> None:
        self._is_busy = busy
        tones = {
            "mint": (MINT_DIM, MINT, MINT),
            "blue": (BLUE_DIM, BLUE, BLUE),
            "purple": (PURPLE_DIM, PURPLE_LIGHT, PURPLE),
            "alert": (ALERT_DIM, ALERT, ALERT),
            "amber": (AMBER_DIM, AMBER, AMBER),
        }
        bg, fg, bdr = tones.get(tone, tones["mint"])
        self._status_lbl.configure(text=text.upper(), bg=bg, fg=fg, highlightbackground=bdr)
        self._draw_emblem(PURPLE_LIGHT if busy else fg)

    def _on_destroy(self, _e=None) -> None:
        if self._anim_after is not None:
            try:
                self.after_cancel(self._anim_after)
            except tk.TclError:
                pass
            self._anim_after = None

    def _animate(self) -> None:
        if not self.winfo_exists():
            return
        self._shimmer_offset = (self._shimmer_offset + 1) % len(ACCENT_GRADIENT)
        self._draw_shimmer()
        if self._is_busy:
            self._pulse_phase = (self._pulse_phase + 1) % 2
            self._draw_emblem(PURPLE_LIGHT if self._pulse_phase == 0 else BLUE)
        self._anim_after = self.after(650, self._animate)


# ---------------------------------------------------------------------------
# HudCard (Cyber Bracketed Telemetry Card matching netrecon .card)
# ---------------------------------------------------------------------------


class HudCard(tk.Frame):
    """Bracketed cyber HUD metric card with cyan top-left & purple bottom-right corners."""

    COLOR_MAP = {
        "blue": BLUE,
        "purple": PURPLE_LIGHT,
        "mint": MINT,
        "alert": ALERT,
        "soft": TEXT,
        "amber": AMBER,
    }

    def __init__(
        self,
        parent: tk.Widget,
        index: str,
        label: str,
        value: str = "-",
        subtext: str = "",
        color: str = "blue",
    ):
        super().__init__(
            parent,
            bg=SURFACE,
            highlightbackground=BORDER,
            highlightthickness=1,
        )
        self._hot = False
        self._accent = self.COLOR_MAP.get(color, BLUE)

        # Top-left cyan L-bracket (2px lines placed cleanly)
        self._tl_h = tk.Frame(self, bg=BLUE, height=2, width=12)
        self._tl_v = tk.Frame(self, bg=BLUE, height=12, width=2)
        self._tl_h.place(x=0, y=0)
        self._tl_v.place(x=0, y=0)

        # Bottom-right purple L-bracket
        self._br_h = tk.Frame(self, bg=PURPLE, height=2, width=12)
        self._br_v = tk.Frame(self, bg=PURPLE, height=12, width=2)
        self._br_h.place(relx=1.0, rely=1.0, anchor="se")
        self._br_v.place(relx=1.0, rely=1.0, anchor="se")

        inner = tk.Frame(self, bg=SURFACE, padx=14, pady=10)
        inner.pack(fill=tk.BOTH, expand=True)
        self._inner = inner

        head = tk.Frame(inner, bg=SURFACE)
        head.pack(fill=tk.X)
        self._head = head

        self._lbl = tk.Label(
            head,
            text=label.upper(),
            bg=SURFACE,
            fg=TEXT_MUTED,
            font=mono_font(parent, 7, bold=True),
            anchor="w",
        )
        self._lbl.pack(side=tk.LEFT)

        self._idx = tk.Label(
            head,
            text=index,
            bg=SURFACE,
            fg=PURPLE,
            font=mono_font(parent, 7, bold=True),
            anchor="e",
        )
        self._idx.pack(side=tk.RIGHT)

        self._val = tk.Label(
            inner,
            text=value,
            bg=SURFACE,
            fg=self._accent,
            font=mono_font(parent, 13, bold=True),
            anchor="w",
        )
        self._val.pack(fill=tk.X, pady=(4, 0))

        self._sub = tk.Label(
            inner,
            text=subtext,
            bg=SURFACE,
            fg=TEXT_MUTED,
            font=mono_font(parent, 7),
            anchor="w",
        )
        self._sub.pack(fill=tk.X, pady=(2, 0))

        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))

    def _set_hover(self, hovering: bool) -> None:
        if self._hot:
            return
        self.configure(highlightbackground=BLUE if hovering else BORDER)

    def set(self, value: str, subtext: Optional[str] = None, color: Optional[str] = None, alert_hot: Optional[bool] = None) -> None:
        self._val.configure(text=value)
        if subtext is not None:
            self._sub.configure(text=subtext)
        if color is not None:
            self._accent = self.COLOR_MAP.get(color, color)
            self._val.configure(fg=self._accent)
        if alert_hot is not None and alert_hot != self._hot:
            self._hot = alert_hot
            bg = "#1e0d1d" if alert_hot else SURFACE
            bdr = ALERT if alert_hot else BORDER
            corner = ALERT if alert_hot else BLUE
            corner_br = ALERT if alert_hot else PURPLE
            self.configure(bg=bg, highlightbackground=bdr)
            for w in (self._inner, self._head, self._lbl, self._idx, self._val, self._sub):
                w.configure(bg=bg)
            self._tl_h.configure(bg=corner)
            self._tl_v.configure(bg=corner)
            self._br_h.configure(bg=corner_br)
            self._br_v.configure(bg=corner_br)


# ---------------------------------------------------------------------------
# ViewTabs (matching netrecon .view-bar / .view-tabs)
# ---------------------------------------------------------------------------


class ViewTabBar(tk.Frame):
    """Segmented neon view tab bar with optional right-side status hint."""

    def __init__(
        self,
        parent: tk.Widget,
        tabs: list[tuple[str, str]],
        on_change: Callable[[str], None],
        hint_text: str = "",
        hints: Optional[HintManager] = None,
        tab_tips: Optional[dict[str, tuple[str, str]]] = None,
    ):
        super().__init__(parent, bg=HEADER_BG, padx=12, pady=8)
        self._on_change = on_change
        self._active = tabs[0][0]
        self._buttons: dict[str, tk.Label] = {}
        self._badges: dict[str, tk.Label] = {}

        tray = tk.Frame(self, bg=INPUT_BG, highlightbackground=BORDER, highlightthickness=1, padx=3, pady=3)
        tray.pack(side=tk.LEFT)

        for key, label in tabs:
            cell = tk.Frame(tray, bg=INPUT_BG, padx=1, pady=1)
            cell.pack(side=tk.LEFT, padx=2)
            lbl = tk.Label(
                cell,
                text=label.upper(),
                bg=INPUT_BG,
                fg=TEXT_MUTED,
                font=mono_font(parent, 8, bold=True),
                padx=12,
                pady=5,
                cursor="hand2",
            )
            lbl.pack(side=tk.LEFT)
            lbl.bind("<Button-1>", lambda _e, k=key: self.select(k))
            lbl.bind("<Enter>", lambda _e, k=key: self._hover(k, True))
            lbl.bind("<Leave>", lambda _e, k=key: self._hover(k, False))
            self._buttons[key] = lbl
            if hints and tab_tips and key in tab_tips:
                hints.bind(lbl, tab_tips[key][0], tab_tips[key][1])

        if hint_text:
            tk.Label(
                self,
                text=hint_text.upper(),
                bg=HEADER_BG,
                fg=TEXT_MUTED,
                font=mono_font(parent, 7),
            ).pack(side=tk.RIGHT)

        self._refresh()

    def select(self, key: str) -> None:
        if key not in self._buttons:
            return
        self._active = key
        self._refresh()
        self._on_change(key)

    def _hover(self, key: str, entering: bool) -> None:
        if key == self._active:
            return
        self._buttons[key].configure(fg=TEXT if entering else TEXT_MUTED)

    def _refresh(self) -> None:
        for key, lbl in self._buttons.items():
            parent = lbl.master
            if key == self._active:
                parent.configure(bg=BLUE)
                lbl.configure(bg=PURPLE_DIM, fg="#ffffff")
            else:
                parent.configure(bg=INPUT_BG)
                lbl.configure(bg=INPUT_BG, fg=TEXT_MUTED)


# ---------------------------------------------------------------------------
# FilterChipBar (matching netrecon .filters / .chip)
# ---------------------------------------------------------------------------


class FilterChipBar(tk.Frame):
    """Horizontal row of quick-filter chips."""

    def __init__(
        self,
        parent: tk.Widget,
        chips: list[tuple[str, str]],
        on_change: Callable[[str], None],
        bg: str = SURFACE,
        alert_keys: Optional[set[str]] = None,
    ):
        super().__init__(parent, bg=bg)
        self._bg = bg
        self._on_change = on_change
        self._alert_keys = alert_keys or set()
        self._active = chips[0][0]
        self._widgets: dict[str, tuple[tk.Frame, tk.Label]] = {}

        for key, text in chips:
            wrap = tk.Frame(self, bg=BORDER, padx=1, pady=1, cursor="hand2")
            wrap.pack(side=tk.LEFT, padx=(0, 6))
            lbl = tk.Label(
                wrap,
                text=text,
                bg=SURFACE_2,
                fg=TEXT_MUTED,
                font=sans_font(parent, 8, bold=True),
                padx=10,
                pady=4,
                cursor="hand2",
            )
            lbl.pack()
            lbl.bind("<Button-1>", lambda _e, k=key: self.select(k))
            wrap.bind("<Button-1>", lambda _e, k=key: self.select(k))
            self._widgets[key] = (wrap, lbl)

        self._refresh()

    def select(self, key: str) -> None:
        if key not in self._widgets:
            return
        self._active = key
        self._refresh()
        self._on_change(key)

    def set_label(self, key: str, text: str) -> None:
        if key in self._widgets:
            self._widgets[key][1].configure(text=text)

    def _refresh(self) -> None:
        for key, (wrap, lbl) in self._widgets.items():
            if key == self._active:
                if key in self._alert_keys:
                    wrap.configure(bg=ALERT)
                    lbl.configure(bg=ALERT_DIM, fg="#fda4af")
                else:
                    wrap.configure(bg=BLUE_MID)
                    lbl.configure(bg=PURPLE_DIM, fg="#ffffff")
            else:
                wrap.configure(bg=BORDER)
                lbl.configure(bg=SURFACE_2, fg=TEXT_MUTED)


# ---------------------------------------------------------------------------
# CyberProgressBar
# ---------------------------------------------------------------------------


class CyberProgressBar(tk.Frame):
    """Smooth neon gradient progress bar with status message & percentage."""

    def __init__(self, parent: tk.Widget):
        super().__init__(
            parent,
            bg=SURFACE,
            highlightbackground=BLUE,
            highlightthickness=1,
            padx=12,
            pady=8,
        )
        meta = tk.Frame(self, bg=SURFACE)
        meta.pack(fill=tk.X, pady=(0, 5))

        self._msg_lbl = tk.Label(
            meta,
            text="Ready",
            bg=SURFACE,
            fg=BLUE_MID,
            font=mono_font(parent, 8, bold=True),
            anchor="w",
        )
        self._msg_lbl.pack(side=tk.LEFT)

        self._pct_lbl = tk.Label(
            meta,
            text="0%",
            bg=SURFACE,
            fg=PURPLE_LIGHT,
            font=mono_font(parent, 8, bold=True),
            anchor="e",
        )
        self._pct_lbl.pack(side=tk.RIGHT)

        self._canvas = tk.Canvas(self, height=8, bg=INPUT_BG, highlightthickness=0, bd=0)
        self._canvas.pack(fill=tk.X)
        self._pct = 0.0
        self._canvas.bind("<Configure>", lambda _e: self._redraw())

    def update_progress(self, pct: float, message: str = "") -> None:
        self._pct = max(0.0, min(100.0, pct))
        if message:
            self._msg_lbl.configure(text=message)
        self._pct_lbl.configure(text=f"{self._pct:.0f}%")
        self._redraw()

    def _redraw(self) -> None:
        c = self._canvas
        w = max(1, c.winfo_width())
        c.delete("all")
        fill_w = int(w * (self._pct / 100.0))
        if fill_w <= 0:
            return
        segs = 10
        seg_w = fill_w / segs
        palette = ["#00d4ff", "#0ea5e9", "#38bdf8", "#6366f1", "#7c3aed", "#9333ea", "#a855f7", "#c084fc", "#d946ef", "#ec4899"]
        for i in range(segs):
            c.create_rectangle(i * seg_w, 0, (i + 1) * seg_w + 1, 8, fill=palette[i], outline="")


# ---------------------------------------------------------------------------
# SparklineChart (Real-Time Canvas Telemetry Graph for Case Dash)
# ---------------------------------------------------------------------------


class SparklineChart(tk.Frame):
    """Live dual-series neon Canvas line & shaded-area telemetry chart."""

    def __init__(
        self,
        parent: tk.Widget,
        title: str,
        series_a: tuple[str, str],
        series_b: Optional[tuple[str, str]] = None,
        fixed_max: Optional[float] = 100.0,
        unit: str = "%",
        height: int = 128,
        max_points: int = 60,
    ):
        super().__init__(
            parent,
            bg=SURFACE,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=12,
            pady=10,
        )
        self.fixed_max = fixed_max
        self.unit = unit
        self.max_points = max_points
        self.color_a = series_a[1]
        self.color_b = series_b[1] if series_b else None
        self.data_a: list[float] = [0.0] * max_points
        self.data_b: list[float] = [0.0] * max_points

        head = tk.Frame(self, bg=SURFACE)
        head.pack(fill=tk.X, pady=(0, 6))

        tk.Label(
            head,
            text=title.upper(),
            bg=SURFACE,
            fg=TEXT_MUTED,
            font=mono_font(parent, 7, bold=True),
        ).pack(side=tk.LEFT)

        legend = tk.Frame(head, bg=SURFACE)
        legend.pack(side=tk.RIGHT)

        self._lbl_a = tk.Label(
            legend,
            text=f"● {series_a[0]}: 0{unit}",
            bg=SURFACE,
            fg=self.color_a,
            font=mono_font(parent, 7, bold=True),
        )
        self._lbl_a.pack(side=tk.LEFT, padx=(0, 10))
        self._name_a = series_a[0]

        self._lbl_b: Optional[tk.Label] = None
        self._name_b = series_b[0] if series_b else ""
        if series_b:
            self._lbl_b = tk.Label(
                legend,
                text=f"● {series_b[0]}: 0{unit}",
                bg=SURFACE,
                fg=series_b[1],
                font=mono_font(parent, 7, bold=True),
            )
            self._lbl_b.pack(side=tk.LEFT)

        self._canvas = tk.Canvas(
            self,
            height=height,
            bg=INPUT_BG,
            highlightbackground=BORDER_SUBTLE,
            highlightthickness=1,
            bd=0,
        )
        self._canvas.pack(fill=tk.BOTH, expand=True)
        self._canvas.bind("<Configure>", lambda _e: self._redraw())

    def push(self, val_a: float, val_b: Optional[float] = None, fmt_a: Optional[str] = None, fmt_b: Optional[str] = None) -> None:
        self.data_a.append(max(0.0, float(val_a)))
        if len(self.data_a) > self.max_points:
            self.data_a.pop(0)
        if val_b is not None:
            self.data_b.append(max(0.0, float(val_b)))
            if len(self.data_b) > self.max_points:
                self.data_b.pop(0)

        a_txt = fmt_a if fmt_a is not None else f"{val_a:.1f}{self.unit}"
        self._lbl_a.configure(text=f"● {self._name_a}: {a_txt}")
        if self._lbl_b is not None and val_b is not None:
            b_txt = fmt_b if fmt_b is not None else f"{val_b:.1f}{self.unit}"
            self._lbl_b.configure(text=f"● {self._name_b}: {b_txt}")
        self._redraw()

    def _redraw(self) -> None:
        c = self._canvas
        w = max(10, c.winfo_width())
        h = max(10, c.winfo_height())
        c.delete("all")

        # Subtle gridlines (25%, 50%, 75%)
        for frac in (0.25, 0.5, 0.75):
            y = int(h * frac)
            c.create_line(0, y, w, y, fill="#151b38", dash=(2, 4))

        if self.fixed_max is not None:
            max_v = self.fixed_max
        else:
            peak = max(max(self.data_a, default=1.0), max(self.data_b, default=1.0) if self.color_b else 1.0)
            max_v = max(peak * 1.18, 1.0)

        def _plot(data: list[float], color: str, fill_stipple: bool) -> None:
            n = len(data)
            if n < 2:
                return
            pts: list[float] = []
            dx = (w - 4) / (n - 1)
            for i, v in enumerate(data):
                x = 2 + i * dx
                ratio = min(1.0, max(0.0, v / max_v))
                y = (h - 4) - ratio * (h - 10)
                pts.extend([x, y])
            if fill_stipple:
                poly = [2, h - 2] + pts + [w - 2, h - 2]
                c.create_polygon(poly, fill=color, stipple="gray12", outline="")
            c.create_line(pts, fill=color, width=2, smooth=False)
            # Glowing end dot
            ex, ey = pts[-2], pts[-1]
            c.create_oval(ex - 3, ey - 3, ex + 3, ey + 3, fill=color, outline="#ffffff", width=1)

        if self.color_b:
            _plot(self.data_b, self.color_b, fill_stipple=True)
        _plot(self.data_a, self.color_a, fill_stipple=True)


# ---------------------------------------------------------------------------
# SearchEntry helper
# ---------------------------------------------------------------------------


class CyberSearchBox(tk.Frame):
    """Dark neon search entry with magnifying glass prefix and clear button."""

    def __init__(self, parent: tk.Widget, textvariable: tk.StringVar, placeholder: str = "Search...", bg: str = SURFACE):
        super().__init__(
            parent,
            bg=INPUT_BG,
            highlightbackground=BORDER,
            highlightthickness=1,
            padx=8,
            pady=3,
        )
        self._var = textvariable
        self._placeholder = placeholder
        self._showing_ph = False

        tk.Label(self, text="⌕", bg=INPUT_BG, fg=BLUE_MID, font=sans_font(parent, 11, bold=True)).pack(side=tk.LEFT, padx=(0, 6))

        self.entry = tk.Entry(
            self,
            bg=INPUT_BG,
            fg=TEXT,
            insertbackground=BLUE,
            selectbackground=SURFACE_HOVER,
            selectforeground=BLUE,
            relief=tk.FLAT,
            bd=0,
            font=sans_font(parent, 9),
        )
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=3)

        self._clear_btn = tk.Label(self, text="×", bg=INPUT_BG, fg=TEXT_MUTED, font=mono_font(parent, 10, bold=True), cursor="hand2")
        self._clear_btn.pack(side=tk.RIGHT, padx=(4, 0))
        self._clear_btn.bind("<Button-1>", lambda _e: self.clear())

        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        self.entry.bind("<KeyRelease>", self._sync_var)
        self._put_placeholder()

    def _put_placeholder(self) -> None:
        if not self.entry.get():
            self._showing_ph = True
            self.entry.configure(fg=TEXT_MUTED)
            self.entry.insert(0, self._placeholder)
            if self._var.get() != "":
                self._var.set("")

    def _on_focus_in(self, _e=None) -> None:
        self.configure(highlightbackground=BLUE)
        if self._showing_ph:
            self.entry.delete(0, tk.END)
            self.entry.configure(fg=TEXT)
            self._showing_ph = False

    def _on_focus_out(self, _e=None) -> None:
        self.configure(highlightbackground=BORDER)
        if not self.entry.get():
            self._put_placeholder()

    def _sync_var(self, _e=None) -> None:
        if not self._showing_ph:
            self._var.set(self.entry.get())

    def clear(self) -> None:
        self.entry.delete(0, tk.END)
        self._showing_ph = False
        self._var.set("")
        self.entry.configure(fg=TEXT)
        self.entry.focus_set()


# ---------------------------------------------------------------------------
# Styled Scrollable Treeview Helper
# ---------------------------------------------------------------------------


def make_cyber_treeview(
    parent: tk.Widget,
    columns: list[tuple[str, str, int, str]],
    height: int = 12,
) -> tuple[tk.Frame, ttk.Treeview]:
    """Creates a dark neon ttk.Treeview with matching vertical scrollbar."""
    wrap = tk.Frame(parent, bg=INPUT_BG, highlightbackground=BORDER, highlightthickness=1)
    col_ids = [c[0] for c in columns]
    tree = ttk.Treeview(wrap, columns=col_ids, show="headings", style="Cyber.Treeview", height=height)

    vsb = ttk.Scrollbar(wrap, orient=tk.VERTICAL, command=tree.yview, style="Cyber.Vertical.TScrollbar")
    tree.configure(yscrollcommand=vsb.set)

    for cid, heading, width, anchor in columns:
        tree.heading(cid, text=heading.upper(), anchor=anchor)
        tree.column(cid, width=width, minwidth=44, anchor=anchor, stretch=(cid in ("name", "path", "dest", "detail")))

    tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    vsb.pack(side=tk.RIGHT, fill=tk.Y)

    # Row tags for cyber visual semantics
    tree.tag_configure("odd", background="#090d1e")
    tree.tag_configure("even", background=INPUT_BG)
    tree.tag_configure("alert", background="#240e22", foreground="#fda4af")
    tree.tag_configure("mint", foreground=MINT)
    tree.tag_configure("purple", foreground=PURPLE_LIGHT)
    tree.tag_configure("muted", foreground=TEXT_MUTED)
    tree.tag_configure("amber", foreground=AMBER)

    return wrap, tree
