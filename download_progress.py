"""Measure bytes actually written by Velopack while downloading a full package."""

from __future__ import annotations

import math
import time
from collections import deque
from pathlib import Path
from typing import Callable


class DownloadProgressMeter:
    def __init__(
        self,
        package_dir: Path,
        filename: str,
        total_bytes: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if total_bytes <= 0 or Path(filename).name != filename or not filename.endswith(".nupkg"):
            raise ValueError("Invalid update package metadata")
        self.total_bytes = total_bytes
        self.partial = package_dir / Path(filename).with_suffix(".partial")
        self.complete = package_dir / filename
        self.clock = clock
        self.samples: deque[tuple[float, int]] = deque()

    def _downloaded_bytes(self) -> int:
        for path in (self.partial, self.complete):
            try:
                return min(self.total_bytes, max(0, path.stat().st_size))
            except FileNotFoundError:
                pass
        return 0

    def sample(self) -> dict[str, int | float | None]:
        now = self.clock()
        downloaded = self._downloaded_bytes()
        if self.samples and downloaded < self.samples[-1][1]:
            self.samples.clear()
        self.samples.append((now, downloaded))
        while len(self.samples) > 1 and self.samples[1][0] <= now - 3:
            self.samples.popleft()
        elapsed = now - self.samples[0][0]
        speed = max(0.0, (downloaded - self.samples[0][1]) / elapsed) if elapsed > 0 else 0.0
        if downloaded == self.total_bytes:
            eta = 0
        else:
            eta = math.ceil((self.total_bytes - downloaded) / speed) if speed > 0 else None
        percent = downloaded / self.total_bytes * 100
        if downloaded < self.total_bytes:
            percent = min(percent, 99.9)
        return {
            "downloaded_bytes": downloaded,
            "total_bytes": self.total_bytes,
            "speed_bps": round(speed),
            "eta_seconds": eta,
            "percent": round(percent, 1),
        }
