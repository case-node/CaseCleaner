"""
CASE CLEANER v2.0 — Storage & Cache Sanitizer
Upgraded with multi-profile browser detection, pre-scan size analysis,
age threshold filtering, custom targets, cleanup history, and netrecon-inspired UI.
"""

from __future__ import annotations

import csv
import ctypes
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk
from typing import Callable, Optional

# Ensure sibling case_theme.py is importable whether run directly or bundled
_CODE_DIR = Path(__file__).resolve().parent
if str(_CODE_DIR) not in sys.path:
    sys.path.insert(0, str(_CODE_DIR))

import case_theme as ct

LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", ""))
APPDATA = Path(os.environ.get("APPDATA", ""))
TEMP_DIR = Path(os.environ.get("TEMP", ""))


# ---------------------------------------------------------------------------
# Target Discovery Helpers (Safe Targets Only — NO GPU/DirectX, NO Prefetch)
# ---------------------------------------------------------------------------


def _chromium_caches(user_data_dir: Path) -> list[Path]:
    """Discovers Cache_Data and Code Cache across ALL Chromium profiles."""
    if not user_data_dir.exists():
        return []
    found: list[Path] = []
    try:
        for child in user_data_dir.iterdir():
            if not child.is_dir():
                continue
            if child.name == "Default" or child.name.startswith("Profile ") or child.name == "Guest Profile":
                for sub in ("Cache/Cache_Data", "Code Cache/js", "Code Cache/wasm"):
                    p = child / sub
                    if p.exists():
                        found.append(p)
    except OSError:
        pass
    return found


def _gecko_caches(base_folder: str) -> list[Path]:
    """Discovers cache2/entries across all Firefox or Waterfox profiles."""
    profiles_dir = LOCAL_APPDATA / base_folder / "Profiles"
    if not profiles_dir.exists():
        return []
    found: list[Path] = []
    try:
        for p in profiles_dir.iterdir():
            entries = p / "cache2" / "entries"
            if entries.exists():
                found.append(entries)
    except OSError:
        pass
    return found


@dataclass
class CleanTarget:
    key: str
    name: str
    category: str  # System, Browsers, Apps, Dev, Custom
    paths: list[Path] = field(default_factory=list)
    kind: str = "dir"  # "dir", "recycle", "thumbs"
    default_selected: bool = True
    selected: bool = True
    size_bytes: int = 0
    item_count: int = 0
    locked_count: int = 0
    status: str = "PENDING"
    note: str = ""


def query_recycle_bin() -> tuple[int, int]:
    """Returns (total_bytes, item_count) currently inside Windows Recycle Bin."""
    if sys.platform != "win32":
        return 0, 0

    class SHQUERYRBINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_ulong),
            ("i64Size", ctypes.c_longlong),
            ("i64NumItems", ctypes.c_longlong),
        ]

    try:
        info = SHQUERYRBINFO()
        info.cbSize = ctypes.sizeof(SHQUERYRBINFO)
        hr = ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(info))
        if hr == 0:
            return max(0, int(info.i64Size)), max(0, int(info.i64NumItems))
    except Exception:
        pass
    return 0, 0


def empty_recycle_bin(dry_run: bool = False) -> tuple[int, int, str]:
    size, count = query_recycle_bin()
    if dry_run:
        return size, count, f"[DRY RUN] Would empty Recycle Bin ({count} items, {ct.format_bytes(size)})."
    if count == 0 and size == 0:
        return 0, 0, "Recycle Bin is already empty."
    try:
        # SHERB_NOCONFIRMATION (1) | SHERB_NOPROGRESSUI (2) | SHERB_NOSOUND (4)
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 1 | 2 | 4)
        return size, count, f"Recycle Bin emptied ({count} items, {ct.format_bytes(size)})."
    except Exception as e:
        return 0, 0, f"Could not empty Recycle Bin: {e}"


def scan_or_clean_directory(
    path: Path,
    dry_run: bool = True,
    min_age_days: int = 0,
) -> tuple[int, int, int]:
    """
    Scans or deletes contents of a directory.
    Returns (bytes_counted_or_freed, files_counted_or_removed, locked_or_skipped).
    """
    if not path.exists():
        return 0, 0, 0

    cutoff = (time.time() - min_age_days * 86400) if min_age_days > 0 else None
    bytes_total = 0
    items_total = 0
    locked_total = 0

    try:
        entries = list(path.iterdir())
    except (PermissionError, OSError):
        return 0, 0, 1

    for item in entries:
        try:
            if item.is_file() or item.is_symlink():
                st = item.stat()
                if cutoff is not None and st.st_mtime > cutoff:
                    continue
                size = st.st_size
                if not dry_run:
                    item.unlink()
                bytes_total += size
                items_total += 1
            elif item.is_dir():
                if cutoff is None:
                    dir_size = 0
                    dir_files = 0
                    for root_p, _dirs, files in os.walk(item):
                        for fn in files:
                            fp = Path(root_p) / fn
                            try:
                                dir_size += fp.stat().st_size
                                dir_files += 1
                            except OSError:
                                pass
                    if not dry_run:
                        shutil.rmtree(item, ignore_errors=False)
                    bytes_total += dir_size
                    items_total += max(1, dir_files)
                else:
                    # Age-filtered recursive clean inside subdirectory
                    sub_b, sub_i, sub_l = scan_or_clean_directory(item, dry_run=dry_run, min_age_days=min_age_days)
                    bytes_total += sub_b
                    items_total += sub_i
                    locked_total += sub_l
                    if not dry_run:
                        try:
                            if not any(item.iterdir()):
                                item.rmdir()
                        except OSError:
                            pass
        except (PermissionError, OSError):
            locked_total += 1
            continue

    return bytes_total, items_total, locked_total


def scan_or_reset_thumbnails(
    dry_run: bool = True,
    log_cb: Optional[Callable[[str, str], None]] = None,
) -> tuple[int, int, int]:
    explorer_dir = LOCAL_APPDATA / "Microsoft" / "Windows" / "Explorer"
    if not explorer_dir.exists():
        return 0, 0, 0
    thumb_files = list(explorer_dir.glob("thumbcache_*.db"))
    if not thumb_files:
        return 0, 0, 0
    if dry_run:
        size = 0
        for f in thumb_files:
            try:
                size += f.stat().st_size
            except OSError:
                pass
        return size, len(thumb_files), 0

    if log_cb:
        log_cb("INFO", "Temporarily stopping Windows Explorer to unlock thumbnail cache...")

    bytes_freed = 0
    removed = 0
    locked = 0
    subprocess.run(
        ["taskkill", "/f", "/im", "explorer.exe"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    time.sleep(1.4)
    try:
        for db_file in thumb_files:
            try:
                sz = db_file.stat().st_size
                db_file.unlink()
                bytes_freed += sz
                removed += 1
            except (PermissionError, OSError):
                locked += 1
    finally:
        subprocess.Popen(["explorer.exe"])
    return bytes_freed, removed, locked


def build_default_targets(custom_entries: list[dict]) -> list[CleanTarget]:
    targets = [
        # System
        CleanTarget("user_temp", "User Temp", "System", [TEMP_DIR], note="Per-user temporary files (%TEMP%)"),
        CleanTarget("win_temp", "Windows Temp", "System", [Path("C:/Windows/Temp")], note="System-wide temp files (some need Admin)"),
        CleanTarget("win_update", "Windows Update Cache", "System", [Path("C:/Windows/SoftwareDistribution/Download")], note="Downloaded update packages"),
        CleanTarget("delivery_opt", "Delivery Optimization", "System", [Path("C:/Windows/SoftwareDistribution/DeliveryOptimization")], note="P2P Windows Update cache"),
        CleanTarget(
            "crash_dumps",
            "Crash & Memory Dumps",
            "System",
            [LOCAL_APPDATA / "CrashDumps", Path("C:/Windows/Minidump")],
            note="App crash dumps and BSOD minidumps",
        ),
        CleanTarget(
            "wer",
            "Windows Error Reports",
            "System",
            [
                Path("C:/ProgramData/Microsoft/Windows/WER/ReportArchive"),
                Path("C:/ProgramData/Microsoft/Windows/WER/ReportQueue"),
            ],
            note="Archived diagnostic crash reports",
        ),
        CleanTarget("inet_cache", "Windows Web Cache", "System", [LOCAL_APPDATA / "Microsoft/Windows/INetCache"], note="Legacy Windows HTTP cache"),
        CleanTarget("recycle_bin", "Recycle Bin", "System", [], kind="recycle", default_selected=True, selected=True, note="Empties deleted files across drives"),
        CleanTarget(
            "thumb_cache",
            "Thumbnail Cache (Restarts Explorer)",
            "System",
            [LOCAL_APPDATA / "Microsoft/Windows/Explorer"],
            kind="thumbs",
            default_selected=False,
            selected=False,
            note="Rebuilds corrupted Explorer thumbnails",
        ),
        # Browsers (all profiles)
        CleanTarget("chrome", "Chrome Cache (All Profiles)", "Browsers", _chromium_caches(LOCAL_APPDATA / "Google/Chrome/User Data"), note="All Chrome profiles Cache_Data & Code Cache"),
        CleanTarget("edge", "Edge Cache (All Profiles)", "Browsers", _chromium_caches(LOCAL_APPDATA / "Microsoft/Edge/User Data"), note="All Edge profiles Cache_Data & Code Cache"),
        CleanTarget("brave", "Brave Cache (All Profiles)", "Browsers", _chromium_caches(LOCAL_APPDATA / "BraveSoftware/Brave-Browser/User Data"), note="All Brave profiles Cache_Data & Code Cache"),
        CleanTarget("vivaldi", "Vivaldi Cache (All Profiles)", "Browsers", _chromium_caches(LOCAL_APPDATA / "Vivaldi/User Data"), note="All Vivaldi profiles cache"),
        CleanTarget("opera", "Opera / GX Cache", "Browsers", [LOCAL_APPDATA / "Opera Software/Opera Stable/Cache/Cache_Data", LOCAL_APPDATA / "Opera Software/Opera GX Stable/Cache/Cache_Data"], note="Opera & Opera GX web cache"),
        CleanTarget("firefox", "Firefox Cache (All Profiles)", "Browsers", _gecko_caches("Mozilla/Firefox"), note="All Firefox Gecko profile caches"),
        CleanTarget("waterfox", "Waterfox Cache (All Profiles)", "Browsers", _gecko_caches("Waterfox"), note="All Waterfox Gecko profile caches"),
        # Apps
        CleanTarget("discord", "Discord Cache", "Apps", [APPDATA / "discord/Cache/Cache_Data", APPDATA / "discord/Code Cache/js"], note="Discord media & JS cache"),
        CleanTarget("steam", "Steam Web Cache", "Apps", [LOCAL_APPDATA / "Steam/htmlcache/Cache/Cache_Data"], note="Steam store/overlay browser cache"),
        CleanTarget("spotify", "Spotify Storage Cache", "Apps", [LOCAL_APPDATA / "Spotify/Storage"], note="Spotify offline stream cache"),
        CleanTarget("onedrive", "OneDrive Logs", "Apps", [LOCAL_APPDATA / "Microsoft/OneDrive/logs"], note="OneDrive diagnostic logs"),
        CleanTarget("snip", "Snip & Sketch Temp", "Apps", [LOCAL_APPDATA / "Packages/Microsoft.ScreenSketch_8wekyb3d8bbwe/TempState"], note="Temporary screenshot buffers"),
        CleanTarget("sublime", "Sublime Text Cache", "Apps", [LOCAL_APPDATA / "Sublime Text/Cache"], note="Syntax & index cache"),
        CleanTarget("vscode", "VS Code Cache", "Apps", [APPDATA / "Code/Cache/Cache_Data", APPDATA / "Code/CachedData"], note="VS Code renderer & V8 cache"),
        # Dev (opt-in)
        CleanTarget("pip_cache", "Python pip Cache", "Dev", [LOCAL_APPDATA / "pip/Cache"], default_selected=False, selected=False, note="Cached downloaded Python wheels"),
        CleanTarget("npm_cache", "Node npm Cache", "Dev", [LOCAL_APPDATA / "npm-cache", APPDATA / "npm-cache"], default_selected=False, selected=False, note="Cached npm packages"),
        CleanTarget("uv_cache", "uv Package Cache", "Dev", [LOCAL_APPDATA / "uv/cache"], default_selected=False, selected=False, note="uv Python package cache"),
        CleanTarget("nuget_cache", "NuGet HTTP Cache", "Dev", [LOCAL_APPDATA / "NuGet/v3-cache"], default_selected=False, selected=False, note=".NET NuGet v3 download cache"),
    ]

    for idx, entry in enumerate(custom_entries):
        p = Path(entry.get("path", ""))
        name = entry.get("name", p.name or f"Custom {idx + 1}")
        targets.append(
            CleanTarget(
                key=f"custom_{idx}_{p}",
                name=name,
                category="Custom",
                paths=[p],
                default_selected=True,
                selected=True,
                note=f"Custom folder: {p}",
            )
        )
    return targets


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


CONFIG_FILE = ct.suite_dir() / "cleaner_config.json"
HISTORY_FILE = ct.suite_dir() / "cleaner_history.json"


def load_cleaner_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"custom_targets": [], "min_age_days": 0}


def save_cleaner_config(data: dict) -> None:
    try:
        CONFIG_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


def load_cleaner_history() -> dict:
    if HISTORY_FILE.exists():
        try:
            data = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, json.JSONDecodeError):
            pass
    return {"lifetime_bytes": 0, "runs": []}


def append_cleaner_history(bytes_freed: int, items_removed: int, locked: int, targets_cleaned: int) -> dict:
    hist = load_cleaner_history()
    hist["lifetime_bytes"] = int(hist.get("lifetime_bytes", 0)) + int(bytes_freed)
    runs = hist.get("runs", [])
    runs.insert(
        0,
        {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "bytes_freed": bytes_freed,
            "items_removed": items_removed,
            "locked": locked,
            "targets": targets_cleaned,
        },
    )
    hist["runs"] = runs[:50]
    try:
        HISTORY_FILE.write_text(json.dumps(hist, indent=2), encoding="utf-8")
    except OSError:
        pass
    return hist


# ---------------------------------------------------------------------------
# Main Application
# ---------------------------------------------------------------------------


class CleanerApp:
    AGE_CHOICES = [
        ("All Files (0d)", 0),
        ("Older than 1 day", 1),
        ("Older than 7 days", 7),
        ("Older than 30 days", 30),
    ]

    def __init__(self, root: tk.Tk):
        self.root = root
        ct.apply_window_chrome(
            root,
            title="CASE CLEANER // STORAGE SANITIZER",
            icon_name="cleaner.ico",
            geometry="1080x740",
            minsize=(880, 620),
        )
        ct.setup_ttk_styles(root)

        self.hints = ct.HintManager(root)
        self.toast = ct.ToastManager(root)

        self.config = load_cleaner_config()
        self.history = load_cleaner_history()
        self.targets: list[CleanTarget] = build_default_targets(self.config.get("custom_targets", []))
        self._busy = False
        self._active_filter = "all"
        self._search_var = tk.StringVar(value="")
        self._sort_col = "size"
        self._sort_desc = True
        self._age_var = tk.StringVar(value=self._age_label_for_days(int(self.config.get("min_age_days", 0))))
        self._active_tab = "targets"

        self._build_ui()
        self._search_var.trace_add("write", lambda *_: self._refresh_table())
        self._refresh_table()
        self._refresh_history_table()
        self._update_hud()

        # Auto-analyze sizes after UI renders
        self.root.after(220, self.start_analyze)

    def _age_label_for_days(self, days: int) -> str:
        for lbl, val in self.AGE_CHOICES:
            if val == days:
                return lbl
        return self.AGE_CHOICES[0][0]

    def _selected_age_days(self) -> int:
        chosen = self._age_var.get()
        for lbl, val in self.AGE_CHOICES:
            if lbl == chosen:
                return val
        return 0

    def _build_ui(self) -> None:
        shell = tk.Frame(self.root, bg=ct.BG, padx=14, pady=12)
        shell.pack(fill=tk.BOTH, expand=True)

        # Header
        self.header = ct.CyberHeader(
            shell,
            eyebrow="CASEWARE // STORAGE SANITIZER",
            title="CASE CLEANER",
            subtitle="Safe multi-profile cache, temp, dump & custom folder sanitizer",
            emblem="cleaner",
            status_text="READY",
            hints=self.hints,
        )
        self.header.pack(fill=tk.X, pady=(0, 12))

        self.analyze_btn = ct.CyberButton(
            self.header.actions_frame,
            text="ANALYZE",
            variant="default",
            command=self.start_analyze,
            padx=11,
            pady=5,
            font_size=8,
        )
        self.analyze_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.hints.bind(self.analyze_btn, "Analyze Targets", "Non-destructively scans every cache target to calculate real disk usage and file counts.")

        self.dry_btn = ct.CyberButton(
            self.header.actions_frame,
            text="DRY RUN",
            variant="default",
            command=lambda: self.start_clean(dry_run=True),
            padx=11,
            pady=5,
            font_size=8,
        )
        self.dry_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.hints.bind(self.dry_btn, "Dry Run Preview", "Simulates cleanup on all checked targets and writes a detailed breakdown to the System Log without deleting anything.")

        self.clean_btn = ct.CyberButton(
            self.header.actions_frame,
            text="CLEAN SELECTED",
            variant="primary",
            command=lambda: self.start_clean(dry_run=False),
            padx=13,
            pady=5,
            font_size=8,
        )
        self.clean_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.hints.bind(self.clean_btn, "Clean Selected", "Permanently removes cache/temp files for checked targets. Prompts for confirmation first.")

        self.export_btn = ct.CyberButton(
            self.header.actions_frame,
            text="EXPORT",
            variant="ghost",
            command=self.export_report,
            padx=10,
            pady=5,
            font_size=8,
        )
        self.export_btn.pack(side=tk.LEFT)
        self.hints.bind(self.export_btn, "Export Report", "Saves the current scan breakdown as a CSV or JSON file.")

        # Progress bar (hidden until busy)
        self.progress = ct.CyberProgressBar(shell)

        # HUD Cards (4 bracketed telemetry cards)
        hud = tk.Frame(shell, bg=ct.BG)
        hud.pack(fill=tk.X, pady=(0, 12))
        for i in range(4):
            hud.columnconfigure(i, weight=1, uniform="hud")

        self.card_reclaim = ct.HudCard(hud, "01", "Reclaimable (Selected)", "0 B", "Checked targets total", color="blue")
        self.card_reclaim.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.hints.bind(self.card_reclaim, "Reclaimable Space", "Total disk space that will be freed by cleaning currently checked targets.")

        self.card_targets = ct.HudCard(hud, "02", "Selected Targets", "0 / 0", "0 with data", color="purple")
        self.card_targets.grid(row=0, column=1, sticky="nsew", padx=(0, 8))
        self.hints.bind(self.card_targets, "Selected Targets", "How many cleanup targets are enabled out of the total configured targets.")

        self.card_items = ct.HudCard(hud, "03", "Items Flagged", "0", "0 locked / skipped", color="mint")
        self.card_items.grid(row=0, column=2, sticky="nsew", padx=(0, 8))
        self.hints.bind(self.card_items, "Items Flagged", "Number of temporary or cache files found across checked targets.")

        self.card_lifetime = ct.HudCard(
            hud,
            "04",
            "Lifetime Reclaimed",
            ct.format_bytes(self.history.get("lifetime_bytes", 0)),
            f"{len(self.history.get('runs', []))} cleanup runs",
            color="soft",
        )
        self.card_lifetime.grid(row=0, column=3, sticky="nsew")
        self.hints.bind(self.card_lifetime, "Lifetime Reclaimed", "Cumulative disk space freed by CASE CLEANER across all past runs.")

        # Main Panel
        panel = tk.Frame(shell, bg=ct.SURFACE, highlightbackground=ct.BORDER, highlightthickness=1)
        panel.pack(fill=tk.BOTH, expand=True)
        self._panel = panel

        # View Tabs Bar
        self.tab_bar = ct.ViewTabBar(
            panel,
            tabs=[
                ("targets", "Targets"),
                ("log", "System Log"),
                ("history", "History"),
            ],
            on_change=self._switch_tab,
            hint_text="Click a row or press Space to toggle selection • Double-click to open folder",
            hints=self.hints,
            tab_tips={
                "targets": ("Cleanup Targets", "Browse, filter, and select safe system, browser, app, developer, and custom cache locations."),
                "log": ("System Log", "Live color-coded report of every scanned, cleaned, or locked file target."),
                "history": ("Cleanup History", "Log of all past cleanup runs and cumulative disk space recovered."),
            },
        )
        self.tab_bar.pack(fill=tk.X)
        tk.Frame(panel, bg=ct.BORDER, height=1).pack(fill=tk.X)

        # Panes container
        self.pane_wrap = tk.Frame(panel, bg=ct.SURFACE)
        self.pane_wrap.pack(fill=tk.BOTH, expand=True)

        self._build_targets_pane()
        self._build_log_pane()
        self._build_history_pane()
        self._switch_tab("targets")

    def _build_targets_pane(self) -> None:
        pane = tk.Frame(self.pane_wrap, bg=ct.SURFACE)
        self.pane_targets = pane

        # Controls Row 1: Search + Filter Chips
        ctrl1 = tk.Frame(pane, bg=ct.SURFACE, padx=12, pady=10)
        ctrl1.pack(fill=tk.X)

        search = ct.CyberSearchBox(ctrl1, self._search_var, placeholder="Filter target, category, or path...")
        search.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 10))

        self.chips = ct.FilterChipBar(
            ctrl1,
            chips=[
                ("all", "All"),
                ("has_data", "Has Data"),
                ("System", "System"),
                ("Browsers", "Browsers"),
                ("Apps", "Apps"),
                ("Dev", "Dev"),
                ("Custom", "Custom"),
            ],
            on_change=self._on_filter_change,
            bg=ct.SURFACE,
        )
        self.chips.pack(side=tk.LEFT)

        # Controls Row 2: Selection helpers + Age Filter + Custom Target actions
        ctrl2 = tk.Frame(pane, bg=ct.BG_ELEV, padx=12, pady=7)
        ctrl2.pack(fill=tk.X)
        tk.Frame(pane, bg=ct.BORDER, height=1).pack(fill=tk.X)

        btn_sel_all = ct.CyberButton(ctrl2, text="SELECT VISIBLE", variant="ghost", command=lambda: self._toggle_visible(True), padx=8, pady=3, font_size=7)
        btn_sel_all.pack(side=tk.LEFT, padx=(0, 5))

        btn_desel = ct.CyberButton(ctrl2, text="CLEAR VISIBLE", variant="ghost", command=lambda: self._toggle_visible(False), padx=8, pady=3, font_size=7)
        btn_desel.pack(side=tk.LEFT, padx=(0, 5))

        btn_safe = ct.CyberButton(ctrl2, text="SAFE DEFAULTS", variant="ghost", command=self._select_defaults, padx=8, pady=3, font_size=7)
        btn_safe.pack(side=tk.LEFT, padx=(0, 12))
        self.hints.bind(btn_safe, "Safe Defaults", "Checks standard System, Browser, and App caches while leaving Dev caches and Thumbnail Reset unchecked.")

        tk.Label(ctrl2, text="MIN AGE:", bg=ct.BG_ELEV, fg=ct.TEXT_MUTED, font=ct.mono_font(self.root, 7, bold=True)).pack(side=tk.LEFT, padx=(0, 5))
        age_combo = ttk.Combobox(
            ctrl2,
            textvariable=self._age_var,
            values=[c[0] for c in self.AGE_CHOICES],
            state="readonly",
            style="Cyber.TCombobox",
            width=16,
            font=ct.mono_font(self.root, 8),
        )
        age_combo.pack(side=tk.LEFT, padx=(0, 10))
        age_combo.bind("<<ComboboxSelected>>", self._on_age_change)
        self.hints.bind(age_combo, "Age Threshold", "Only scan or remove files older than N days so active temp files from today stay untouched.")

        btn_add_custom = ct.CyberButton(ctrl2, text="+ CUSTOM FOLDER", variant="default", command=self.add_custom_target, padx=8, pady=3, font_size=7)
        btn_add_custom.pack(side=tk.RIGHT, padx=(6, 0))
        self.hints.bind(btn_add_custom, "Add Custom Folder", "Add any extra cache or temp directory you want CASE CLEANER to monitor and clean.")

        btn_rm_custom = ct.CyberButton(ctrl2, text="REMOVE CUSTOM", variant="ghost", command=self.remove_selected_custom, padx=8, pady=3, font_size=7)
        btn_rm_custom.pack(side=tk.RIGHT, padx=(6, 0))

        btn_open = ct.CyberButton(ctrl2, text="OPEN FOLDER", variant="ghost", command=self.open_selected_folder, padx=8, pady=3, font_size=7)
        btn_open.pack(side=tk.RIGHT)

        # Treeview
        table_holder = tk.Frame(pane, bg=ct.SURFACE, padx=12, pady=10)
        table_holder.pack(fill=tk.BOTH, expand=True)

        cols = [
            ("sel", "ON", 46, "center"),
            ("cat", "Category", 92, "center"),
            ("name", "Target", 250, "w"),
            ("status", "Status", 95, "center"),
            ("items", "Items", 80, "e"),
            ("size", "Size", 105, "e"),
            ("path", "Notes / Primary Path", 290, "w"),
        ]
        wrap, self.tree = ct.make_cyber_treeview(table_holder, cols, height=14)
        wrap.pack(fill=tk.BOTH, expand=True)

        for cid, _, _, _ in cols:
            if cid != "sel":
                self.tree.heading(cid, command=lambda c=cid: self._sort_by(c))

        self.tree.bind("<Button-1>", self._on_tree_click)
        self.tree.bind("<space>", self._on_tree_space)
        self.tree.bind("<Double-1>", lambda _e: self.open_selected_folder())

    def _build_log_pane(self) -> None:
        pane = tk.Frame(self.pane_wrap, bg=ct.SURFACE, padx=12, pady=10)
        self.pane_log = pane

        bar = tk.Frame(pane, bg=ct.SURFACE)
        bar.pack(fill=tk.X, pady=(0, 8))
        tk.Label(bar, text="LIVE CLEANER OUTPUT", bg=ct.SURFACE, fg=ct.PURPLE_LIGHT, font=ct.mono_font(self.root, 8, bold=True)).pack(side=tk.LEFT)
        ct.CyberButton(bar, text="CLEAR LOG", variant="ghost", command=self._clear_log, padx=8, pady=3, font_size=7).pack(side=tk.RIGHT)

        self.log_box = scrolledtext.ScrolledText(
            pane,
            state=tk.DISABLED,
            font=ct.mono_font(self.root, 9),
            wrap=tk.WORD,
            bg=ct.INPUT_BG,
            fg=ct.TEXT,
            insertbackground=ct.BLUE,
            selectbackground=ct.SURFACE_HOVER,
            selectforeground=ct.BLUE,
            relief=tk.FLAT,
            highlightbackground=ct.BORDER,
            highlightthickness=1,
            padx=10,
            pady=8,
        )
        self.log_box.pack(fill=tk.BOTH, expand=True)
        self.log_box.tag_configure("INFO", foreground=ct.BLUE_MID)
        self.log_box.tag_configure("OK", foreground=ct.MINT)
        self.log_box.tag_configure("WARN", foreground=ct.AMBER)
        self.log_box.tag_configure("ALERT", foreground=ct.ALERT)
        self.log_box.tag_configure("HEAD", foreground=ct.PURPLE_LIGHT, font=ct.mono_font(self.root, 9, bold=True))

    def _build_history_pane(self) -> None:
        pane = tk.Frame(self.pane_wrap, bg=ct.SURFACE, padx=12, pady=10)
        self.pane_history = pane

        bar = tk.Frame(pane, bg=ct.SURFACE)
        bar.pack(fill=tk.X, pady=(0, 8))
        tk.Label(bar, text="PAST CLEANUP RUNS", bg=ct.SURFACE, fg=ct.PURPLE_LIGHT, font=ct.mono_font(self.root, 8, bold=True)).pack(side=tk.LEFT)
        ct.CyberButton(bar, text="CLEAR HISTORY", variant="danger", command=self._clear_history, padx=8, pady=3, font_size=7).pack(side=tk.RIGHT)

        cols = [
            ("time", "Timestamp", 175, "w"),
            ("targets", "Targets", 90, "center"),
            ("items", "Items Freed", 110, "e"),
            ("locked", "Locked / Skipped", 130, "e"),
            ("size", "Space Reclaimed", 150, "e"),
        ]
        wrap, self.hist_tree = ct.make_cyber_treeview(pane, cols, height=14)
        wrap.pack(fill=tk.BOTH, expand=True)

    def _switch_tab(self, tab_key: str) -> None:
        self._active_tab = tab_key
        for p in (self.pane_targets, self.pane_log, self.pane_history):
            p.pack_forget()
        if tab_key == "targets":
            self.pane_targets.pack(fill=tk.BOTH, expand=True)
        elif tab_key == "log":
            self.pane_log.pack(fill=tk.BOTH, expand=True)
        else:
            self.pane_history.pack(fill=tk.BOTH, expand=True)

    # -----------------------------------------------------------------------
    # Filtering, Sorting & Selection
    # -----------------------------------------------------------------------

    def _on_filter_change(self, key: str) -> None:
        self._active_filter = key
        self._refresh_table()

    def _on_age_change(self, _e=None) -> None:
        days = self._selected_age_days()
        self.config["min_age_days"] = days
        save_cleaner_config(self.config)
        self.toast.show(f"Age filter set to {days}d — re-analyzing...", ct.PURPLE_LIGHT)
        self.start_analyze()

    def _filtered_targets(self) -> list[CleanTarget]:
        q = self._search_var.get().strip().lower()
        out: list[CleanTarget] = []
        for t in self.targets:
            if self._active_filter == "has_data" and t.size_bytes <= 0 and t.item_count <= 0:
                continue
            elif self._active_filter not in ("all", "has_data") and t.category != self._active_filter:
                continue
            if q:
                hay = f"{t.name} {t.category} {t.note} {' '.join(str(p) for p in t.paths)}".lower()
                if q not in hay:
                    continue
            out.append(t)

        key_map = {
            "cat": lambda t: t.category.lower(),
            "name": lambda t: t.name.lower(),
            "status": lambda t: t.status,
            "items": lambda t: t.item_count,
            "size": lambda t: t.size_bytes,
            "path": lambda t: t.note.lower(),
        }
        fn = key_map.get(self._sort_col, lambda t: t.size_bytes)
        out.sort(key=fn, reverse=self._sort_desc)
        return out

    def _sort_by(self, col: str) -> None:
        if self._sort_col == col:
            self._sort_desc = not self._sort_desc
        else:
            self._sort_col = col
            self._sort_desc = col in ("size", "items")
        self._refresh_table()

    def _refresh_table(self) -> None:
        selected_iids = set(self.tree.selection())
        self.tree.delete(*self.tree.get_children())
        visible = self._filtered_targets()
        for idx, t in enumerate(visible):
            mark = "[✓]" if t.selected else "[ ]"
            path_preview = t.note or (str(t.paths[0]) if t.paths else "")
            if t.paths and len(t.paths) > 1:
                path_preview = f"({len(t.paths)} dirs) {t.note}"
            tags = ["even" if idx % 2 == 0 else "odd"]
            if not t.selected:
                tags.append("muted")
            elif t.size_bytes > 200 * 1024 * 1024:
                tags.append("alert")
            elif t.size_bytes > 0:
                tags.append("mint")
            elif t.status == "MISSING":
                tags.append("muted")
            self.tree.insert(
                "",
                tk.END,
                iid=t.key,
                values=(
                    mark,
                    t.category.upper(),
                    t.name,
                    t.status,
                    f"{t.item_count:,}",
                    ct.format_bytes(t.size_bytes),
                    path_preview,
                ),
                tags=tuple(tags),
            )
            if t.key in selected_iids:
                self.tree.selection_add(t.key)

    def _find_target(self, key: str) -> Optional[CleanTarget]:
        for t in self.targets:
            if t.key == key:
                return t
        return None

    def _on_tree_click(self, event: tk.Event) -> None:
        region = self.tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        col = self.tree.identify_column(event.x)
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        if col == "#1":
            t = self._find_target(iid)
            if t:
                t.selected = not t.selected
                self._refresh_table()
                self._update_hud()

    def _on_tree_space(self, _e=None) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        for iid in sel:
            t = self._find_target(iid)
            if t:
                t.selected = not t.selected
        self._refresh_table()
        self._update_hud()

    def _toggle_visible(self, state: bool) -> None:
        for t in self._filtered_targets():
            t.selected = state
        self._refresh_table()
        self._update_hud()

    def _select_defaults(self) -> None:
        for t in self.targets:
            t.selected = t.default_selected
        self._refresh_table()
        self._update_hud()
        self.toast.show("Restored safe default target selection", ct.BLUE)

    def _update_hud(self) -> None:
        sel_targets = [t for t in self.targets if t.selected]
        sel_bytes = sum(t.size_bytes for t in sel_targets)
        sel_items = sum(t.item_count for t in sel_targets)
        sel_locked = sum(t.locked_count for t in sel_targets)
        with_data = sum(1 for t in self.targets if t.size_bytes > 0 or t.item_count > 0)

        self.card_reclaim.set(
            ct.format_bytes(sel_bytes),
            f"{len(sel_targets)} checked • age >= {self._selected_age_days()}d",
            color="alert" if sel_bytes > 1024 ** 3 else "blue",
            alert_hot=(sel_bytes > 1024 ** 3),
        )
        self.card_targets.set(
            f"{len(sel_targets)} / {len(self.targets)}",
            f"{with_data} target(s) contain data",
            color="purple",
        )
        self.card_items.set(
            f"{sel_items:,}",
            f"{sel_locked:,} locked / skipped" if sel_locked else "Ready to sanitize",
            color="mint",
        )
        self.card_lifetime.set(
            ct.format_bytes(self.history.get("lifetime_bytes", 0)),
            f"{len(self.history.get('runs', []))} completed run(s)",
            color="soft",
        )

    # -----------------------------------------------------------------------
    # Custom Folders & Explorer
    # -----------------------------------------------------------------------

    def add_custom_target(self) -> None:
        folder = filedialog.askdirectory(title="Select Custom Cache/Temp Folder")
        if not folder:
            return
        p = Path(folder)
        # Safety guardrail: prevent selecting drive roots or critical OS dirs
        if len(p.parts) <= 1 or str(p).lower() in ("c:\\windows", "c:\\windows\\system32", "c:\\program files", "c:\\users"):
            messagebox.showwarning("Unsafe Folder", "Refusing to add a drive root or critical Windows system folder.")
            return
        custom = self.config.setdefault("custom_targets", [])
        if any(str(Path(c["path"])).lower() == str(p).lower() for c in custom):
            self.toast.show("Folder is already in Custom targets", ct.AMBER)
            return
        custom.append({"name": f"Custom: {p.name}", "path": str(p)})
        save_cleaner_config(self.config)
        self.targets = build_default_targets(custom)
        self._refresh_table()
        self.toast.show(f"Added custom target: {p.name}", ct.MINT)
        self.start_analyze()

    def remove_selected_custom(self) -> None:
        sel = self.tree.selection()
        if not sel:
            self.toast.show("Select a Custom target row first", ct.AMBER)
            return
        t = self._find_target(sel[0])
        if not t or t.category != "Custom":
            self.toast.show("Only Custom targets can be removed", ct.AMBER)
            return
        path_str = str(t.paths[0]) if t.paths else ""
        custom = [c for c in self.config.get("custom_targets", []) if str(Path(c["path"])).lower() != path_str.lower()]
        self.config["custom_targets"] = custom
        save_cleaner_config(self.config)
        self.targets = build_default_targets(custom)
        self._refresh_table()
        self._update_hud()
        self.toast.show(f"Removed {t.name}", ct.PURPLE_LIGHT)

    def open_selected_folder(self) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        t = self._find_target(sel[0])
        if not t or not t.paths:
            self.toast.show("No local folder to open for this target", ct.AMBER)
            return
        for p in t.paths:
            if p.exists():
                ct.open_in_explorer(p)
                return
        self.toast.show("Target folder does not exist on disk", ct.AMBER)

    # -----------------------------------------------------------------------
    # Logging & History
    # -----------------------------------------------------------------------

    def _log(self, tag: str, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")

        def _append() -> None:
            self.log_box.configure(state=tk.NORMAL)
            self.log_box.insert(tk.END, f"[{ts}] ", "HEAD")
            self.log_box.insert(tk.END, message + "\n", tag)
            self.log_box.see(tk.END)
            self.log_box.configure(state=tk.DISABLED)

        self.root.after(0, _append)

    def _clear_log(self) -> None:
        self.log_box.configure(state=tk.NORMAL)
        self.log_box.delete("1.0", tk.END)
        self.log_box.configure(state=tk.DISABLED)

    def _refresh_history_table(self) -> None:
        self.hist_tree.delete(*self.hist_tree.get_children())
        for idx, run in enumerate(self.history.get("runs", [])):
            tag = "even" if idx % 2 == 0 else "odd"
            self.hist_tree.insert(
                "",
                tk.END,
                values=(
                    run.get("timestamp", ""),
                    run.get("targets", 0),
                    f"{run.get('items_removed', 0):,}",
                    f"{run.get('locked', 0):,}",
                    ct.format_bytes(run.get("bytes_freed", 0)),
                ),
                tags=(tag, "mint"),
            )

    def _clear_history(self) -> None:
        if messagebox.askyesno("Clear History", "Reset cleanup history and lifetime counter?"):
            self.history = {"lifetime_bytes": 0, "runs": []}
            try:
                HISTORY_FILE.write_text(json.dumps(self.history, indent=2), encoding="utf-8")
            except OSError:
                pass
            self._refresh_history_table()
            self._update_hud()
            self.toast.show("Cleanup history cleared", ct.PURPLE_LIGHT)

    # -----------------------------------------------------------------------
    # Analyze & Clean Execution
    # -----------------------------------------------------------------------

    def _set_busy(self, busy: bool, status_text: str = "READY", tone: str = "mint") -> None:
        self._busy = busy
        for btn in (self.analyze_btn, self.dry_btn, self.clean_btn):
            btn.set_enabled(not busy)
        self.header.set_status(status_text, tone=tone, busy=busy)
        if busy:
            self.progress.pack(fill=tk.X, pady=(0, 10), before=self._panel)
        else:
            self.progress.pack_forget()

    def start_analyze(self) -> None:
        if self._busy:
            return
        self._set_busy(True, "ANALYZING", tone="purple")
        age_days = self._selected_age_days()
        threading.Thread(target=self._worker_analyze, args=(age_days,), daemon=True).start()

    def _worker_analyze(self, age_days: int) -> None:
        total = max(1, len(self.targets))
        for idx, t in enumerate(self.targets, start=1):
            pct = (idx / total) * 100.0
            self.root.after(0, lambda p=pct, n=t.name: self.progress.update_progress(p, f"Analyzing {n}..."))
            if t.kind == "recycle":
                sz, cnt = query_recycle_bin()
                t.size_bytes, t.item_count, t.locked_count = sz, cnt, 0
                t.status = "READY" if cnt > 0 else "EMPTY"
            elif t.kind == "thumbs":
                sz, cnt, lck = scan_or_reset_thumbnails(dry_run=True)
                t.size_bytes, t.item_count, t.locked_count = sz, cnt, lck
                t.status = "READY" if cnt > 0 else "EMPTY"
            else:
                if not t.paths or not any(p.exists() for p in t.paths):
                    t.size_bytes, t.item_count, t.locked_count = 0, 0, 0
                    t.status = "MISSING"
                else:
                    tot_b, tot_i, tot_l = 0, 0, 0
                    for p in t.paths:
                        b, i, l = scan_or_clean_directory(p, dry_run=True, min_age_days=age_days)
                        tot_b += b
                        tot_i += i
                        tot_l += l
                    t.size_bytes, t.item_count, t.locked_count = tot_b, tot_i, tot_l
                    t.status = "READY" if tot_i > 0 else "EMPTY"

        def _finish() -> None:
            self._set_busy(False, "READY", tone="mint")
            self._refresh_table()
            self._update_hud()
            self.toast.show("Analysis complete", ct.BLUE)

        self.root.after(0, _finish)

    def start_clean(self, dry_run: bool) -> None:
        if self._busy:
            return
        selected = [t for t in self.targets if t.selected]
        if not selected:
            self.toast.show("No targets selected", ct.AMBER)
            return

        if not dry_run:
            est_bytes = sum(t.size_bytes for t in selected)
            msg = (
                f"Sanitize {len(selected)} selected target(s)?\n\n"
                f"Estimated space to reclaim: {ct.format_bytes(est_bytes)}\n"
                f"Age filter: >= {self._selected_age_days()} day(s)"
            )
            if any(t.kind == "thumbs" for t in selected):
                msg += "\n\nNote: Thumbnail Cache reset will briefly restart Windows Explorer."
            if not messagebox.askyesno("Confirm Cleanup", msg):
                return

        self._switch_tab("log")
        self._set_busy(True, "DRY RUN" if dry_run else "SANITIZING", tone="blue" if dry_run else "purple")
        age_days = self._selected_age_days()
        threading.Thread(target=self._worker_clean, args=(selected, dry_run, age_days), daemon=True).start()

    def _worker_clean(self, selected: list[CleanTarget], dry_run: bool, age_days: int) -> None:
        mode = "DRY RUN PREVIEW" if dry_run else "ACTIVE CLEANUP"
        self._log("HEAD", f"=== CASE CLEANER v{ct.VERSION} :: {mode} (age >= {age_days}d) ===")

        total_bytes = 0
        total_items = 0
        total_locked = 0
        count = max(1, len(selected))

        for idx, t in enumerate(selected, start=1):
            pct = (idx / count) * 100.0
            self.root.after(0, lambda p=pct, n=t.name: self.progress.update_progress(p, f"{mode}: {n}"))

            if t.kind == "recycle":
                b, i, msg = empty_recycle_bin(dry_run=dry_run)
                l = 0
                self._log("OK" if b > 0 else "INFO", msg)
            elif t.kind == "thumbs":
                b, i, l = scan_or_reset_thumbnails(dry_run=dry_run, log_cb=self._log)
                tag = "OK" if i > 0 else "INFO"
                self._log(tag, f"{t.name:<30} | {i:>6,} items | {ct.format_bytes(b):>10}")
            else:
                b, i, l = 0, 0, 0
                for p in t.paths:
                    sb, si, sl = scan_or_clean_directory(p, dry_run=dry_run, min_age_days=age_days)
                    b += sb
                    i += si
                    l += sl
                tag = "OK" if b > 0 else ("WARN" if l > 0 else "INFO")
                extra = f" ({l} locked)" if l > 0 else ""
                self._log(tag, f"{t.name:<30} | {i:>6,} items | {ct.format_bytes(b):>10}{extra}")

            total_bytes += b
            total_items += i
            total_locked += l

            if not dry_run:
                t.size_bytes = 0
                t.item_count = 0
                t.locked_count = l
                t.status = "CLEANED" if l == 0 else f"PARTIAL ({l})"

        action = "Would reclaim" if dry_run else "Reclaimed"
        self._log(
            "HEAD",
            f"=== DONE :: {action} {ct.format_bytes(total_bytes)} ({total_items:,} items, {total_locked:,} locked) ===\n",
        )

        if not dry_run:
            self.history = append_cleaner_history(total_bytes, total_items, total_locked, len(selected))

        def _finish() -> None:
            self._set_busy(False, "READY", tone="mint")
            self._refresh_table()
            self._refresh_history_table()
            self._update_hud()
            self.toast.show(f"{action} {ct.format_bytes(total_bytes)}", ct.MINT if not dry_run else ct.BLUE)

        self.root.after(0, _finish)

    # -----------------------------------------------------------------------
    # Export
    # -----------------------------------------------------------------------

    def export_report(self) -> None:
        filepath = filedialog.asksaveasfilename(
            title="Export Cleaner Report",
            defaultextension=".csv",
            initialfile=f"case_cleaner_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            filetypes=[("CSV Spreadsheet", "*.csv"), ("JSON Data", "*.json")],
        )
        if not filepath:
            return
        p = Path(filepath)
        try:
            if p.suffix.lower() == ".json":
                payload = {
                    "generated_at": datetime.now().isoformat(timespec="seconds"),
                    "min_age_days": self._selected_age_days(),
                    "targets": [
                        {
                            "name": t.name,
                            "category": t.category,
                            "selected": t.selected,
                            "status": t.status,
                            "items": t.item_count,
                            "bytes": t.size_bytes,
                            "paths": [str(x) for x in t.paths],
                        }
                        for t in self.targets
                    ],
                }
                p.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            else:
                with p.open("w", encoding="utf-8", newline="") as fh:
                    writer = csv.writer(fh)
                    writer.writerow(["Selected", "Category", "Target", "Status", "Items", "Bytes", "Readable_Size", "Paths"])
                    for t in self.targets:
                        writer.writerow(
                            [
                                "YES" if t.selected else "NO",
                                t.category,
                                t.name,
                                t.status,
                                t.item_count,
                                t.size_bytes,
                                ct.format_bytes(t.size_bytes),
                                "; ".join(str(x) for x in t.paths),
                            ]
                        )
            self.toast.show(f"Exported {p.name}", ct.MINT)
        except OSError as e:
            messagebox.showerror("Export Error", f"Could not write report:\n{e}")


if __name__ == "__main__":
    root = tk.Tk()
    app = CleanerApp(root)
    root.mainloop()
