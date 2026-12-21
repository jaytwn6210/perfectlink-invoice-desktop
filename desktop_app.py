"""Windows desktop host for the existing invoice UI."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

from download_progress import DownloadProgressMeter
from prep_service import PrepError, extract_contracts, export_results, inspect_source, load_settings, save_settings
from shortcut_icon import refresh_shortcuts
from version import APP_TITLE, APP_VERSION, UPDATE_REPOSITORY


def resource_path(name: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return root / name


class UpdateBridge:
    def __init__(self, package_dir: Path | None = None) -> None:
        # pywebview recursively exposes public attributes of js_api objects.
        # Keep the Window and filesystem state private so bridge setup stays fast.
        self._window = None
        self._package_dir = package_dir or Path(sys.executable).resolve().parent.parent / "packages"
        self._lock = threading.Lock()
        self._checking = False
        self._available = None
        self._manager = None
        self._latest_version = None
        self._prep_result = None

    def prep_get_settings(self) -> dict:
        return {"ok": True, **load_settings()}

    def prep_save_settings(self, source_path: str, password: str, columns: list[str]) -> dict:
        try:
            save_settings(source_path, password, columns)
            return {"ok": True}
        except Exception:
            logging.exception("Could not save prep settings")
            return {"ok": False, "error": "設定儲存失敗。"}

    def prep_choose_source(self) -> dict:
        import webview

        folders = self._window.create_file_dialog(
            webview.FileDialog.FOLDER, allow_multiple=False,
        )
        if not folders:
            return {"ok": True, "cancelled": True}
        folder = Path(folders[0])
        if not folder.is_dir():
            return {"ok": False, "error": "所選資料夾不存在。"}
        try:
            files = sorted(
                (entry.name for entry in folder.iterdir()
                 if entry.is_file() and entry.suffix.lower() == ".xlsx" and not entry.name.startswith("~$")),
                key=str.casefold,
            )
        except OSError:
            return {"ok": False, "error": "無法讀取所選資料夾。"}
        return {"ok": True, "folder": str(folder), "files": files}

    def prep_select_source(self, folder_path: str, filename: str) -> dict:
        folder = Path(folder_path).resolve()
        if filename != Path(filename).name or Path(filename).suffix.lower() != ".xlsx":
            return {"ok": False, "error": "檔名無效。"}
        selected = (folder / filename).resolve()
        if selected.parent != folder or not selected.is_file():
            return {"ok": False, "error": "找不到所選來源檔。"}
        return {"ok": True, "path": str(selected)}

    def prep_inspect(self, source_path: str, password: str, columns: list[str]) -> dict:
        try:
            metadata = inspect_source(source_path, password)
            usable = [name for name in columns if name in metadata["columns"]]
            save_settings(source_path, password, usable)
            return {"ok": True, **metadata}
        except PrepError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            logging.exception("Could not inspect prep workbook")
            return {"ok": False, "error": "來源檔檢查失敗，請確認檔案及密碼。"}

    def prep_extract(self, source_path: str, password: str, columns: list[str], contract_text: str) -> dict:
        try:
            candidate = extract_contracts(source_path, password, columns, contract_text)
            save_settings(source_path, password, columns)
            self._prep_result = candidate
            return {"ok": True, **candidate}
        except PrepError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            logging.exception("Could not extract contracts")
            return {"ok": False, "error": "資料擷取失敗；原有結果仍保留。"}

    def prep_export(self) -> dict:
        if not self._prep_result:
            return {"ok": False, "error": "尚無可匯出的擷取結果。"}
        try:
            import webview

            paths = self._window.create_file_dialog(
                webview.FileDialog.SAVE,
                save_filename=f"合約資料擷取{datetime.now():%m%d}.xlsx",
                file_types=("Excel 活頁簿 (*.xlsx)",),
            )
            if not paths:
                return {"ok": True, "cancelled": True}
            saved_path = export_results(self._prep_result, paths[0])
            try:
                os.startfile(saved_path)
            except OSError:
                logging.exception("Export succeeded but could not open workbook")
                return {"ok": True, "path": saved_path, "open_error": "匯出成功，但無法自動開啟檔案。"}
            return {"ok": True, "path": saved_path}
        except PrepError as exc:
            return {"ok": False, "error": str(exc)}
        except Exception:
            logging.exception("Could not export prep workbook")
            return {"ok": False, "error": "Excel 匯出失敗，請檢查儲存位置。"}

    def _status(self, state: str, message: str) -> None:
        if self._window is not None:
            payload = json.dumps({"state": state, "message": message, "version": APP_VERSION,
                                  "latest_version": self._latest_version}, ensure_ascii=False)
            self._window.evaluate_js(f"window.setDesktopUpdateStatus({payload})")

    def _progress(self, snapshot: dict[str, int | float | None]) -> None:
        if self._window is not None:
            payload = json.dumps(snapshot)
            self._window.evaluate_js(f"window.setDesktopDownloadProgress({payload})")

    def _source(self):
        import velopack

        if not UPDATE_REPOSITORY:
            raise RuntimeError("尚未設定更新儲存庫")
        # Full packages keep the displayed byte count equal to the actual download.
        return velopack.UpdateManager(
            velopack.HttpSource(f"{UPDATE_REPOSITORY.rstrip('/')}/releases/latest/download"),
            options=velopack.UpdateOptions(False, -1),
        )

    def _download_source(self):
        import velopack

        # Resolve the package by filename across releases if a newer release
        # appears between checking the feed and downloading the update.
        return velopack.UpdateManager(
            velopack.GithubSource(UPDATE_REPOSITORY, None, False),
            options=velopack.UpdateOptions(False, -1),
        )

    def check_updates(self) -> None:
        with self._lock:
            if self._checking:
                return
            self._checking = True
        threading.Thread(target=self._check_worker, daemon=True).start()

    def _check_worker(self) -> None:
        try:
            self._latest_version = None
            self._status("checking", "正在檢查更新…")
            manager = self._source()
            if manager.get_is_portable():
                self._status("portable", "此版本未經安裝，無法確認最新版本。請安裝正式桌機版。")
                return
            available = manager.check_for_updates()
            self._manager = self._download_source() if available is not None else None
            self._available = available
            if available is None:
                self._latest_version = APP_VERSION
                self._status("current", f"已是最新版本 {APP_VERSION}")
            else:
                target = available.TargetFullRelease
                self._latest_version = str(target.Version).lstrip("v") if getattr(target, "Version", None) else None
                self._status("available", "發現新版。必須更新後才能繼續使用。")
        except RuntimeError as exc:
            if "not properly installed" in str(exc).lower():
                self._status("portable", "此版本未經安裝，無法確認最新版本。請安裝正式桌機版。")
            else:
                logging.exception("Update check failed")
                self._status("error", f"無法確認最新版本。請檢查網路並重試。（{exc}）")
        except Exception as exc:
            logging.exception("Update check failed")
            self._status("error", f"無法確認最新版本。請檢查網路並重試。（{exc}）")
        finally:
            with self._lock:
                self._checking = False

    def update_or_retry(self) -> None:
        if self._available is None:
            self.check_updates()
            return
        with self._lock:
            if self._checking:
                return
            self._checking = True
        threading.Thread(target=self._install_worker, daemon=True).start()

    def close_app(self) -> None:
        if self._window is not None:
            self._window.destroy()

    def _monitor_download(
        self,
        meter: DownloadProgressMeter,
        stop: threading.Event,
        wake: threading.Event,
    ) -> None:
        last_sent = 0.0
        verifying = False
        try:
            while not stop.is_set():
                snapshot = meter.sample()
                now = time.monotonic()
                complete = snapshot["downloaded_bytes"] == snapshot["total_bytes"]
                if now - last_sent >= 0.18 or (complete and not verifying):
                    self._progress(snapshot)
                    last_sent = now
                if complete and not verifying:
                    verifying = True
                    self._status("verifying", "下載完成，正在驗證檔案…")
                wake.wait(0.15)
                wake.clear()
        except Exception:
            logging.exception("Could not display download progress")

    def _install_worker(self) -> None:
        stop = threading.Event()
        wake = threading.Event()
        monitor = None
        try:
            asset = self._available.TargetFullRelease
            meter = DownloadProgressMeter(self._package_dir, asset.FileName, asset.Size)
            self._status("downloading", "正在下載更新…")
            self._progress(meter.sample())
            monitor = threading.Thread(
                target=self._monitor_download, args=(meter, stop, wake), daemon=True
            )
            monitor.start()
            self._manager.download_updates(self._available, lambda _percent: wake.set())
            stop.set()
            wake.set()
            monitor.join()
            self._progress(meter.sample())
            self._status("applying", "正在安裝更新並重新啟動…")
            self._manager.apply_updates_and_restart(self._available)
        except Exception as exc:
            stop.set()
            wake.set()
            if monitor is not None and monitor.is_alive():
                monitor.join()
            logging.exception("Update installation failed")
            self._status("available", f"更新失敗。請重試，或關閉程式。（{exc}）")
        finally:
            with self._lock:
                self._checking = False


def main(*, trial: bool = False) -> None:
    # Velopack must process installer/update hooks before any UI startup.
    if not trial:
        import velopack

    def refresh_after_update(_version) -> None:
        executable = Path(sys.executable)
        if executable.parent.name.lower() != "current":
            return
        try:
            refresh_shortcuts(executable.parent.parent)
        except (OSError, subprocess.CalledProcessError):
            logging.exception("Could not refresh shortcut icons")

    if not trial:
        velopack.App().on_first_run(refresh_after_update).on_restarted(refresh_after_update).run()

    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True
    bridge = UpdateBridge()
    window = webview.create_window(
        f"{APP_TITLE} {APP_VERSION}" + (" 試用版" if trial else ""),
        str(resource_path("desktop/index.html")),
        js_api=bridge,
        width=1440,
        height=900,
        min_size=(1000, 650),
        text_select=True,
    )
    bridge._window = window
    if trial:
        bridge._latest_version = APP_VERSION
        window.events.loaded += lambda: bridge._status("current", "本機試用版")
    else:
        window.events.loaded += bridge.check_updates
    # Private mode prevents imported workbook content entering persistent web storage.
    webview.start(private_mode=True, gui="edgechromium", icon=str(resource_path("assets/app.ico")))


if __name__ == "__main__":
    main()
