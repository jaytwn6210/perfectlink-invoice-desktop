"""Windows desktop host for the existing invoice UI."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import threading
from pathlib import Path

from shortcut_icon import refresh_shortcuts
from version import APP_TITLE, APP_VERSION, UPDATE_REPOSITORY


def resource_path(name: str) -> Path:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return root / name


class UpdateBridge:
    def __init__(self) -> None:
        self.window = None
        self._lock = threading.Lock()
        self._checking = False
        self._available = None
        self._manager = None

    def _status(self, state: str, message: str) -> None:
        if self.window is not None:
            payload = json.dumps({"state": state, "message": message, "version": APP_VERSION}, ensure_ascii=False)
            self.window.evaluate_js(f"window.setDesktopUpdateStatus({payload})")

    def _source(self):
        import velopack

        if not UPDATE_REPOSITORY:
            raise RuntimeError("尚未設定更新儲存庫")
        return velopack.UpdateManager(
            velopack.HttpSource(f"{UPDATE_REPOSITORY.rstrip('/')}/releases/latest/download")
        )

    def _download_source(self):
        import velopack

        # Resolve the package by filename across releases if a newer release
        # appears between checking the feed and downloading the update.
        return velopack.UpdateManager(
            velopack.GithubSource(UPDATE_REPOSITORY, None, False)
        )

    def check_updates(self) -> None:
        with self._lock:
            if self._checking:
                return
            self._checking = True
        threading.Thread(target=self._check_worker, daemon=True).start()

    def _check_worker(self) -> None:
        try:
            self._status("checking", "正在檢查更新…")
            manager = self._source()
            if manager.get_is_portable():
                self._status("portable", "此版本未經安裝，無法確認最新版本。請安裝正式桌機版。")
                return
            available = manager.check_for_updates()
            self._manager = self._download_source() if available is not None else None
            self._available = available
            if available is None:
                self._status("current", f"已是最新版本 {APP_VERSION}")
            else:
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
        if self.window is not None:
            self.window.destroy()

    def _install_worker(self) -> None:
        try:
            self._status("downloading", "正在下載更新…")
            self._manager.download_updates(self._available)
            self._status("applying", "正在安裝更新並重新啟動…")
            self._manager.apply_updates_and_restart(self._available)
        except Exception as exc:
            logging.exception("Update installation failed")
            self._status("available", f"更新失敗。請重試，或關閉程式。（{exc}）")
        finally:
            with self._lock:
                self._checking = False


def main() -> None:
    # Velopack must process installer/update hooks before any UI startup.
    import velopack

    def refresh_after_update(_version) -> None:
        executable = Path(sys.executable)
        if executable.parent.name.lower() != "current":
            return
        try:
            refresh_shortcuts(executable.parent.parent)
        except (OSError, subprocess.CalledProcessError):
            logging.exception("Could not refresh shortcut icons")

    velopack.App().on_first_run(refresh_after_update).on_restarted(refresh_after_update).run()

    import webview

    webview.settings["ALLOW_DOWNLOADS"] = True
    bridge = UpdateBridge()
    window = webview.create_window(
        f"{APP_TITLE} {APP_VERSION}",
        str(resource_path("desktop/index.html")),
        js_api=bridge,
        width=1440,
        height=900,
        min_size=(1000, 650),
        text_select=True,
    )
    bridge.window = window
    window.events.loaded += bridge.check_updates
    # Private mode prevents imported workbook content entering persistent web storage.
    webview.start(private_mode=True, gui="edgechromium", icon=str(resource_path("assets/app.ico")))


if __name__ == "__main__":
    main()
