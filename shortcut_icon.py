"""Refresh Windows shortcuts after installation or an automatic update."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def refresh_shortcuts(install_dir: Path) -> None:
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    script = root / "refresh_shortcuts.ps1"
    subprocess.run(
        [
            "powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
            "-File", str(script), "-InstallDir", str(install_dir),
        ],
        check=True,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
