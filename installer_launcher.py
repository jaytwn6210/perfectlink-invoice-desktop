"""Folder chooser that launches the bundled Velopack Setup with --installto."""

from __future__ import annotations

import os
import subprocess
import sys
import tkinter as tk
import winreg
import xml.etree.ElementTree as ET
from pathlib import Path
from tkinter import filedialog, messagebox

from shortcut_icon import refresh_shortcuts
from version import APP_ID, APP_TITLE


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


def main() -> int:
    if sys.argv[1:] == ["--verify-payload"]:
        return 0 if bundled_setup().is_file() else 2

    root = tk.Tk()
    root.title(f"安裝 {APP_TITLE}")
    root.geometry("590x210")
    root.minsize(500, 210)
    root.resizable(True, False)
    root.columnconfigure(0, weight=1)
    value = tk.StringVar(value=str(default_location()))

    tk.Label(root, text="選擇安裝位置", font=("Microsoft JhengHei UI", 14, "bold"), anchor="w").grid(
        row=0, column=0, columnspan=2, sticky="ew", padx=24, pady=(24, 8)
    )
    tk.Label(root, text="程式將安裝在下方資料夾；自動更新會沿用此位置。", anchor="w").grid(
        row=1, column=0, columnspan=2, sticky="ew", padx=24
    )
    entry = tk.Entry(root, textvariable=value, font=("Microsoft JhengHei UI", 10))
    entry.grid(row=2, column=0, sticky="ew", padx=(24, 8), pady=(16, 8))

    def browse() -> None:
        current = Path(value.get())
        initial = current if current.is_dir() else current.parent
        selected = filedialog.askdirectory(parent=root, title="選擇安裝資料夾", initialdir=str(initial), mustexist=False)
        if selected:
            value.set(selected)

    tk.Button(root, text="瀏覽…", command=browse, width=10).grid(row=2, column=1, padx=(0, 24), pady=(16, 8))
    buttons = tk.Frame(root)
    buttons.grid(row=3, column=0, columnspan=2, sticky="e", padx=24, pady=(12, 0))

    def install() -> None:
        try:
            target = validate_location(value.get())
        except (ValueError, OSError) as exc:
            messagebox.showerror("安裝位置不適用", str(exc), parent=root)
            return
        previous = existing_install_location()
        if previous is not None and previous.resolve() != target:
            if not messagebox.askyesno(
                "變更安裝位置",
                "已有本程式安裝在其他位置。新安裝完成後，原資料夾仍會保留，請確認新版本可用後再處理原位置。要繼續嗎？",
                parent=root,
            ):
                return
        root.withdraw()
        try:
            result = run_setup(target)
        except OSError as exc:
            root.deiconify()
            messagebox.showerror("安裝失敗", str(exc), parent=root)
            return
        if result != 0:
            root.deiconify()
            messagebox.showerror("安裝失敗", f"安裝程式結束碼：{result}", parent=root)
            return
        try:
            refresh_shortcuts(target)
        except (OSError, subprocess.CalledProcessError) as exc:
            root.deiconify()
            messagebox.showwarning("圖示更新未完成", f"程式已安裝，但無法更新快捷啟動圖示：{exc}", parent=root)
        root.destroy()

    tk.Button(buttons, text="取消", command=root.destroy, width=10).pack(side="right", padx=(8, 0))
    tk.Button(buttons, text="安裝", command=install, width=10, default="active").pack(side="right")
    root.bind("<Return>", lambda _event: install())
    entry.focus_set()
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
