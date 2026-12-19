import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk

# Environment paths
LOCAL_APPDATA = Path(os.environ.get("LOCALAPPDATA", ""))
APPDATA = Path(os.environ.get("APPDATA", ""))
TEMP_DIR = Path(os.environ.get("TEMP", ""))


def get_gecko_caches(base_folder: str) -> list[Path]:
    """Finds cache2/entries across all Firefox or Waterfox profiles."""
    profiles_dir = LOCAL_APPDATA / base_folder / "Profiles"
    if not profiles_dir.exists():
        return []
    return [p / "cache2/entries" for p in profiles_dir.iterdir() if (p / "cache2/entries").exists()]


# Safe, high-value targets (NO GPU/DirectX shader caches, NO Prefetch)
TARGETS: dict[str, list[Path]] = {
    "User Temp": [TEMP_DIR],
    "Windows Temp": [Path("C:/Windows/Temp")],
    "Windows Update Cache": [Path("C:/Windows/SoftwareDistribution/Download")],
    "Delivery Optimization": [Path("C:/Windows/SoftwareDistribution/DeliveryOptimization")],
    "Crash & Memory Dumps": [
        LOCAL_APPDATA / "CrashDumps",
        Path("C:/Windows/Minidump"),
    ],
    "Windows Error Reports": [
        Path("C:/ProgramData/Microsoft/Windows/WER/ReportArchive"),
        Path("C:/ProgramData/Microsoft/Windows/WER/ReportQueue"),
    ],
    "Windows Web Cache": [LOCAL_APPDATA / "Microsoft/Windows/INetCache"],
    "Chrome Cache": [LOCAL_APPDATA / "Google/Chrome/User Data/Default/Cache/Cache_Data"],
    "Edge Cache": [LOCAL_APPDATA / "Microsoft/Edge/User Data/Default/Cache/Cache_Data"],
    "Brave Cache": [LOCAL_APPDATA / "BraveSoftware/Brave-Browser/User Data/Default/Cache/Cache_Data"],
    "Firefox Cache": get_gecko_caches("Mozilla/Firefox"),
    "Waterfox Cache": get_gecko_caches("Waterfox"),
    "Discord Cache": [APPDATA / "discord/Cache/Cache_Data"],
    "Steam Web Cache": [LOCAL_APPDATA / "Steam/htmlcache/Cache/Cache_Data"],
    "Spotify Cache": [LOCAL_APPDATA / "Spotify/Storage"],
    "OneDrive Logs": [LOCAL_APPDATA / "Microsoft/OneDrive/logs"],
    "Snip & Sketch Temp": [
        LOCAL_APPDATA / "Packages/Microsoft.ScreenSketch_8wekyb3d8bbwe/TempState"
    ],
    "Sublime Text Cache": [LOCAL_APPDATA / "Sublime Text/Cache"],
}


# Dark Cyan Cyberpunk Palette
BG_MAIN = "#080d14"
BG_PANEL = "#0e1724"
BG_INPUT = "#060a10"
CYAN = "#00f0ff"
CYAN_DIM = "#0099aa"
CYAN_HOVER = "#162a3d"
TEXT_MAIN = "#d8f8ff"
TEXT_MUTED = "#6b8b9e"


def resource_path(filename: str) -> Path:
    """Resolves bundled asset paths for both .pyw and PyInstaller --onefile .exe."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / filename


def format_size(bytes_size: int) -> str:
    for unit in ["B", "KB", "MB", "GB"]:
        if bytes_size < 1024:
            return f"{bytes_size:.2f} {unit}"
        bytes_size /= 1024
    return f"{bytes_size:.2f} TB"


def clean_directory(path: Path, dry_run: bool = False) -> tuple[int, int]:
    """Deletes contents of a directory, returning (bytes_freed, files_removed)."""
    if not path.exists():
        return 0, 0

    bytes_freed = 0
    files_removed = 0

    for item in path.iterdir():
        try:
            if item.is_file() or item.is_symlink():
                size = item.stat().st_size
                if not dry_run:
                    item.unlink()
                bytes_freed += size
                files_removed += 1
            elif item.is_dir():
                size = sum(f.stat().st_size for f in item.rglob("*") if f.is_file())
                if not dry_run:
                    shutil.rmtree(item, ignore_errors=False)
                bytes_freed += size
                files_removed += 1
        except (PermissionError, OSError):
            continue

    return bytes_freed, files_removed


def empty_recycle_bin(dry_run: bool = False) -> str:
    if dry_run:
        return "[DRY RUN] Would empty the Windows Recycle Bin."
    try:
        # Flags: SHERB_NOCONFIRMATION (1) | SHERB_NOPROGRESSUI (2) | SHERB_NOSOUND (4)
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 1 | 2 | 4)
        return "Recycle Bin emptied."
    except Exception as e:
        return f"Could not empty Recycle Bin: {e}"


def reset_thumbnail_cache(dry_run: bool = False, log_cb=None) -> tuple[int, int]:
    """Stops Explorer, deletes thumbcache_*.db files, and restarts Explorer."""
    explorer_dir = LOCAL_APPDATA / "Microsoft/Windows/Explorer"
    if not explorer_dir.exists():
        return 0, 0

    thumb_files = list(explorer_dir.glob("thumbcache_*.db"))
    if not thumb_files:
        return 0, 0

    if dry_run:
        size = sum(f.stat().st_size for f in thumb_files if f.exists())
        return size, len(thumb_files)

    bytes_freed = 0
    files_removed = 0

    if log_cb:
        log_cb("Temporarily stopping Windows Explorer to unlock thumbnail cache...")

    subprocess.run(
        ["taskkill", "/f", "/im", "explorer.exe"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(1.5)

    try:
        for db_file in thumb_files:
            try:
                size = db_file.stat().st_size
                db_file.unlink()
                bytes_freed += size
                files_removed += 1
            except (PermissionError, OSError):
                continue
    finally:
        subprocess.Popen(["explorer.exe"])

    return bytes_freed, files_removed


class CleanerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("CASE CLEANER")
        self.root.geometry("620x660")
        self.root.minsize(560, 580)
        self.root.configure(bg=BG_MAIN)

        icon_file = resource_path("cleaner.ico")
        if icon_file.exists():
            try:
                self.root.iconbitmap(str(icon_file))
            except tk.TclError:
                pass

        self.target_vars: dict[str, tk.BooleanVar] = {}
        self.recycle_var = tk.BooleanVar(value=True)
        self.thumb_var = tk.BooleanVar(value=False)

        self._setup_styles()
        self._build_ui()

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("TFrame", background=BG_MAIN)
        style.configure(
            "Cyber.TLabelframe",
            background=BG_PANEL,
            bordercolor=CYAN_DIM,
            lightcolor=CYAN_DIM,
            darkcolor=CYAN_DIM,
            borderwidth=1,
        )
        style.configure(
            "Cyber.TLabelframe.Label",
            background=BG_MAIN,
            foreground=CYAN,
            font=("Consolas", 10, "bold"),
        )
        style.configure(
            "Cyber.TCheckbutton",
            background=BG_PANEL,
            foreground=TEXT_MAIN,
            font=("Segoe UI", 9),
            indicatorcolor=BG_INPUT,
            indicatorrelief=tk.FLAT,
        )
        style.map(
            "Cyber.TCheckbutton",
            background=[("active", BG_PANEL)],
            foreground=[("active", CYAN)],
            indicatorcolor=[("selected", CYAN), ("active", CYAN_DIM)],
        )
        style.configure(
            "Cyber.TButton",
            background=BG_PANEL,
            foreground=CYAN,
            bordercolor=CYAN,
            lightcolor=CYAN,
            darkcolor=CYAN_DIM,
            borderwidth=1,
            font=("Consolas", 10, "bold"),
            padding=(10, 7),
        )
        style.map(
            "Cyber.TButton",
            background=[("active", CYAN_HOVER), ("disabled", BG_INPUT)],
            foreground=[("active", "#ffffff"), ("disabled", TEXT_MUTED)],
        )
        style.configure(
            "Small.TButton",
            background=BG_MAIN,
            foreground=CYAN_DIM,
            bordercolor=CYAN_DIM,
            borderwidth=1,
            font=("Consolas", 8),
            padding=(6, 2),
        )
        style.map(
            "Small.TButton",
            background=[("active", CYAN_HOVER)],
            foreground=[("active", CYAN)],
        )

    def _build_ui(self):
        main_frame = ttk.Frame(self.root, padding=14)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # Header
        header_frame = ttk.Frame(main_frame)
        header_frame.pack(fill=tk.X, pady=(0, 10))

        tk.Label(
            header_frame,
            text="CASE CLEANER // LOCAL UTILITY",
            bg=BG_MAIN,
            fg=CYAN,
            font=("Consolas", 13, "bold"),
        ).pack(side=tk.LEFT)

        ttk.Button(
            header_frame, text="Deselect All", style="Small.TButton", command=lambda: self.toggle_all(False)
        ).pack(side=tk.RIGHT, padx=(4, 0))
        ttk.Button(
            header_frame, text="Select All", style="Small.TButton", command=lambda: self.toggle_all(True)
        ).pack(side=tk.RIGHT)

        # Targets section (2-column grid)
        targets_frame = ttk.LabelFrame(main_frame, text=" CLEANUP TARGETS ", style="Cyber.TLabelframe", padding=10)
        targets_frame.pack(fill=tk.X, pady=(0, 10))
        targets_frame.columnconfigure(0, weight=1)
        targets_frame.columnconfigure(1, weight=1)

        for idx, name in enumerate(TARGETS):
            var = tk.BooleanVar(value=True)
            self.target_vars[name] = var
            row, col = divmod(idx, 2)
            ttk.Checkbutton(
                targets_frame, text=name, variable=var, style="Cyber.TCheckbutton"
            ).grid(row=row, column=col, sticky=tk.W, padx=6, pady=3)

        # Divider + System actions
        sep_row = (len(TARGETS) + 1) // 2
        tk.Frame(targets_frame, height=1, bg=CYAN_DIM).grid(
            row=sep_row, column=0, columnspan=2, sticky="ew", pady=8
        )

        ttk.Checkbutton(
            targets_frame,
            text="Empty Recycle Bin",
            variable=self.recycle_var,
            style="Cyber.TCheckbutton",
        ).grid(row=sep_row + 1, column=0, sticky=tk.W, padx=6, pady=2)

        ttk.Checkbutton(
            targets_frame,
            text="Reset Thumbnail Cache (restarts Explorer)",
            variable=self.thumb_var,
            style="Cyber.TCheckbutton",
        ).grid(row=sep_row + 1, column=1, sticky=tk.W, padx=6, pady=2)

        # Action buttons
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(fill=tk.X, pady=(0, 10))

        self.dry_run_btn = ttk.Button(
            btn_frame,
            text="[ DRY RUN / PREVIEW ]",
            style="Cyber.TButton",
            command=lambda: self.start_run(True),
        )
        self.dry_run_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(0, 6))

        self.clean_btn = ttk.Button(
            btn_frame,
            text="[ CLEAN NOW ]",
            style="Cyber.TButton",
            command=lambda: self.start_run(False),
        )
        self.clean_btn.pack(side=tk.LEFT, expand=True, fill=tk.X, padx=(6, 0))

        # Output log
        log_frame = ttk.LabelFrame(main_frame, text=" SYSTEM LOG ", style="Cyber.TLabelframe", padding=6)
        log_frame.pack(fill=tk.BOTH, expand=True)

        self.log_box = scrolledtext.ScrolledText(
            log_frame,
            state=tk.DISABLED,
            font=("Consolas", 9),
            wrap=tk.WORD,
            bg=BG_INPUT,
            fg=CYAN,
            insertbackground=CYAN,
            selectbackground=CYAN_DIM,
            selectforeground="#000000",
            relief=tk.FLAT,
            borderwidth=0,
        )
        self.log_box.pack(fill=tk.BOTH, expand=True)

    def toggle_all(self, state: bool):
        for var in self.target_vars.values():
            var.set(state)
        self.recycle_var.set(state)

    def log(self, message: str):
        def _append():
            self.log_box.config(state=tk.NORMAL)
            self.log_box.insert(tk.END, message + "\n")
            self.log_box.see(tk.END)
            self.log_box.config(state=tk.DISABLED)

        self.root.after(0, _append)

    def clear_log(self):
        self.log_box.config(state=tk.NORMAL)
        self.log_box.delete("1.0", tk.END)
        self.log_box.config(state=tk.DISABLED)

    def set_buttons_state(self, enabled: bool):
        state = tk.NORMAL if enabled else tk.DISABLED
        self.root.after(0, lambda: self.dry_run_btn.config(state=state))
        self.root.after(0, lambda: self.clean_btn.config(state=state))

    def start_run(self, dry_run: bool):
        self.clear_log()
        self.set_buttons_state(False)
        thread = threading.Thread(target=self._run_cleaner, args=(dry_run,), daemon=True)
        thread.start()

    def _run_cleaner(self, dry_run: bool):
        mode = "DRY RUN" if dry_run else "CLEANING"
        self.log(f"=== CASE CLEANER :: {mode} ===\n")

        total_bytes = 0
        total_items = 0

        for name, paths in TARGETS.items():
            if not self.target_vars[name].get():
                continue
            target_bytes = 0
            target_items = 0
            for path in paths:
                freed, count = clean_directory(path, dry_run=dry_run)
                target_bytes += freed
                target_items += count
            total_bytes += target_bytes
            total_items += target_items
            self.log(f"{name:<24} | {target_items:>5} items | {format_size(target_bytes)}")

        if self.recycle_var.get():
            self.log("")
            self.log(empty_recycle_bin(dry_run=dry_run))

        if self.thumb_var.get():
            self.log("")
            freed, count = reset_thumbnail_cache(dry_run=dry_run, log_cb=self.log)
            total_bytes += freed
            total_items += count
            self.log(f"{'Thumbnail Cache':<24} | {count:>5} items | {format_size(freed)}")

        action = "Would free" if dry_run else "Total freed"
        self.log(f"\n=== DONE :: {action}: {format_size(total_bytes)} ({total_items} items) ===")
        self.set_buttons_state(True)


if __name__ == "__main__":
    root = tk.Tk()
    app = CleanerApp(root)
    root.mainloop()
