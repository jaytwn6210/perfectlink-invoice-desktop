import tempfile
import unittest
from pathlib import Path

from download_progress import DownloadProgressMeter


class DownloadProgressTests(unittest.TestCase):
    def test_progress_uses_actual_partial_file_size(self):
        with tempfile.TemporaryDirectory() as folder:
            now = [0.0]
            meter = DownloadProgressMeter(Path(folder), 'update.nupkg', 100, clock=lambda: now[0])
            self.assertEqual(meter.sample()['downloaded_bytes'], 0)
            (Path(folder) / 'update.partial').write_bytes(b'x' * 50)
            now[0] = 1.0
            halfway = meter.sample()
            self.assertEqual(halfway['percent'], 50)
            self.assertEqual(halfway['speed_bps'], 50)
            self.assertEqual(halfway['eta_seconds'], 1)
            now[0] = 4.0
            stalled = meter.sample()
            self.assertEqual(stalled['speed_bps'], 0)
            self.assertIsNone(stalled['eta_seconds'])
            (Path(folder) / 'update.partial').rename(Path(folder) / 'update.nupkg')
            (Path(folder) / 'update.nupkg').write_bytes(b'x' * 100)
            now[0] = 5.0
            finished = meter.sample()
            self.assertEqual(finished['percent'], 100)
            self.assertEqual(finished['eta_seconds'], 0)

    def test_invalid_package_name_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):
                DownloadProgressMeter(Path(folder), '../other.nupkg', 100)


if __name__ == '__main__':
    unittest.main()
