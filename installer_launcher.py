"""Folder chooser that launches the bundled Velopack Setup with --installto."""

from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
import winreg
import xml.etree.ElementTree as ET
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from shortcut_icon import refresh_shortcuts
from version import APP_ID, APP_TITLE, APP_VERSION


SETUP_NAME = "VelopackSetup.exe"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP_ID}"


def bundled_setup() -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / SETUP_NAME


def existing_install_location() -> Path | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY) as key:
            location = winreg.QueryValueEx(key, "InstallLocation")[0]
    except (FileNotFoundError, OSError):
        return None
    path = Path(str(location).strip('"'))
    return path if path.is_dir() else None


def default_location() -> Path:
    existing = existing_install_location()
    if existing is not None:
        return existing
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise RuntimeError("找不到 Windows 使用者資料夾")
    return Path(base) / APP_ID


def installed_package_id(folder: Path) -> str | None:
    manifest = folder / "current" / "sq.version"
    if not manifest.is_file():
        return None
    try:
        return ET.parse(manifest).findtext(".//{*}id")
    except (ET.ParseError, OSError):
        return None


def validate_location(raw: str) -> Path:
    value = os.path.expandvars(raw.strip().strip('"'))
    if not value:
        raise ValueError("請選擇安裝資料夾")
    candidate = Path(value).expanduser()
    if not candidate.is_absolute():
        raise ValueError("請輸入完整資料夾路徑")
    target = candidate.resolve()
    if target == Path(target.anchor):
        raise ValueError("請選擇磁碟根目錄以外的完整資料夾路徑")
    if target.exists() and not target.is_dir():
        raise ValueError("安裝位置是檔案，請改選資料夾")
    if target.is_dir() and any(target.iterdir()):
        package_id = installed_package_id(target)
        if package_id != APP_ID:
            raise ValueError("此資料夾已有其他內容，請選擇空資料夾或本程式原安裝位置")
    return target


def run_setup(target: Path) -> int:
    setup = bundled_setup()
    if not setup.is_file():
        raise FileNotFoundError("安裝程式內容不完整，找不到 Velopack Setup")
    return subprocess.run([str(setup), "--installto", str(target)], check=False).returncode


def set_desktop_shortcut(target: Path, enabled: bool) -> None:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    script = root / "manage_desktop_shortcut.ps1"
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-File", str(script), "-InstallDir", str(target), "-Enabled", str(enabled).lower()],
        check=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def main() -> int:
    if sys.argv[1:] == ["--verify-payload"]:
        return 0 if bundled_setup().is_file() else 2

    root = tk.Tk()
    root.title(f"{APP_TITLE} v{APP_VERSION} 安裝")
    root.geometry("620x370")
    root.minsize(560, 370)
    root.resizable(True, False)
    root.columnconfigure(0, weight=1)
    root.rowconfigure(1, weight=1)
    title = tk.Label(root, font=("Microsoft JhengHei UI", 15, "bold"), anchor="w")
    title.grid(row=0, column=0, sticky="ew", padx=25, pady=(22, 12))
    content = tk.Frame(root)
    content.grid(row=1, column=0, sticky="nsew", padx=25)
    content.columnconfigure(0, weight=1)
    footer = tk.Frame(root)
    footer.grid(row=2, column=0, sticky="ew", padx=25, pady=(10, 18))
    tk.Label(footer, text=f"{APP_TITLE} v{APP_VERSION}", fg="#64748b").pack(side="left")
    actions = tk.Frame(footer)
    actions.pack(side="right")
    value = tk.StringVar(value=str(default_location()))
    scope = tk.IntVar(value=1)
    launch = tk.BooleanVar(value=True)
    shortcut = tk.BooleanVar(value=True)
    outcome: queue.Queue[tuple[int | None, str]] = queue.Queue()
    selected_target: Path | None = None

    def clear_page(heading: str) -> None:
        title.config(text=heading)
        for child in content.winfo_children():
            child.destroy()
        for child in actions.winfo_children():
            child.destroy()

    def button(label: str, command, *, primary: bool = False) -> None:
        tk.Button(actions, text=label, command=command, width=11,
                  default="active" if primary else "normal").pack(side="left", padx=(8, 0))

    def show_scope() -> None:
        clear_page("安裝選項")
        tk.Label(content, text="選擇這個整合版的安裝範圍。", anchor="w").grid(row=0, column=0, sticky="ew", pady=(2, 17))
        tk.Radiobutton(content, text="僅為目前使用者安裝（建議）", value=1,
                       variable=scope).grid(row=1, column=0, sticky="w", pady=6)
        tk.Radiobutton(content, text="為這部電腦的所有使用者安裝", state="disabled").grid(row=2, column=0, sticky="w", pady=6)
        tk.Label(content, text="此版本的自動更新採用每位使用者各自安裝。", fg="#64748b",
                 anchor="w").grid(row=3, column=0, sticky="ew", pady=(14, 0))
        button("下一步", show_destination, primary=True)
        button("取消", root.destroy)

    def browse() -> None:
        current = Path(value.get())
        initial = current if current.is_dir() else current.parent
        chosen = filedialog.askdirectory(parent=root, title="選擇安裝資料夾", initialdir=str(initial), mustexist=False)
        if chosen:
            value.set(chosen)

    def show_destination() -> None:
        clear_page("選取安裝位置")
        tk.Label(content, text="選擇安裝資料夾。往後的自動更新會沿用此位置。",
                 anchor="w").grid(row=0, column=0, columnspan=2, sticky="ew", pady=(2, 22))
        entry = tk.Entry(content, textvariable=value, font=("Microsoft JhengHei UI", 10))
        entry.grid(row=1, column=0, sticky="ew", padx=(0, 8))
        tk.Button(content, text="瀏覽…", command=browse, width=10).grid(row=1, column=1)
        try:
            location = Path(value.get())
            probe = next((parent for parent in (location, *location.parents) if parent.exists()), location.anchor)
            available = shutil.disk_usage(probe).free / 1048576
            package = bundled_setup().stat().st_size / 1048576
            disk_text = f"安裝包：約 {package:.1f} MB    磁碟可用：約 {available:.0f} MB"
        except OSError:
            disk_text = "磁碟空間資訊目前無法取得。"
        tk.Label(content, text=disk_text, fg="#64748b", anchor="w").grid(
            row=2, column=0, columnspan=2, sticky="ew", pady=(18, 0))
        button("上一步", show_scope)
        button("安裝", install, primary=True)
        button("取消", root.destroy)
        entry.focus_set()

    def show_finish() -> None:
        clear_page("安裝完成")
        tk.Label(content, text=f"已完成安裝 {APP_TITLE} v{APP_VERSION}。", anchor="w",
                 font=("Microsoft JhengHei UI", 11)).grid(row=0, column=0, sticky="ew", pady=(2, 22))
        tk.Checkbutton(content, text="完成後啟動程式", variable=launch).grid(row=1, column=0, sticky="w", pady=6)
        tk.Checkbutton(content, text="在桌面建立捷徑", variable=shortcut).grid(row=2, column=0, sticky="w", pady=6)
        button("完成", finish, primary=True)

    def poll_install() -> None:
        try:
            code, error = outcome.get_nowait()
        except queue.Empty:
            root.after(150, poll_install)
            return
        if code != 0:
            messagebox.showerror("安裝失敗", error or f"安裝程式結束碼：{code}", parent=root)
            show_destination()
            return
        try:
            refresh_shortcuts(selected_target)
        except (OSError, subprocess.CalledProcessError):
            pass
        show_finish()

    def install() -> None:
        nonlocal selected_target
        try:
            selected_target = validate_location(value.get())
        except (ValueError, OSError) as exc:
            messagebox.showerror("安裝位置不適用", str(exc), parent=root)
            return
        clear_page("正在安裝")
        tk.Label(content, text="請稍候，正在安裝並準備自動更新。", anchor="w").grid(
            row=0, column=0, sticky="ew", pady=(2, 22))
        progress = ttk.Progressbar(content, mode="indeterminate")
        progress.grid(row=1, column=0, sticky="ew")
        progress.start(12)

        def worker() -> None:
            try:
                outcome.put((run_setup(selected_target), ""))
            except OSError as exc:
                outcome.put((None, str(exc)))

        threading.Thread(target=worker, daemon=True).start()
        root.after(150, poll_install)

    def finish() -> None:
        assert selected_target is not None
        try:
            set_desktop_shortcut(selected_target, shortcut.get())
        except (OSError, subprocess.CalledProcessError) as exc:
            messagebox.showwarning("桌面捷徑", f"無法完成捷徑設定：{exc}", parent=root)
        executable = selected_target / "current" / "InvoiceDesktop.exe"
        should_launch = launch.get()
        root.destroy()
        if should_launch and executable.is_file():
            subprocess.Popen([str(executable)], cwd=str(executable.parent))

    show_scope()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
