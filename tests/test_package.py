import unittest
from pathlib import Path

from version import APP_ID, APP_VERSION, UPDATE_REPOSITORY


class PackageTests(unittest.TestCase):
    def test_desktop_asset_has_no_embedded_workbook(self):
        html = (Path(__file__).resolve().parents[1] / 'desktop' / 'index.html').read_text(encoding='utf-8')
        self.assertNotIn('window.SAMPLE_WB =', html)
        self.assertIn('window.InvoiceCore', html)
        self.assertIn('AUTO_ADVANCE_MS = 1000', html)

    def test_release_identity(self):
        self.assertEqual(APP_ID, 'Perfectlink.InvoiceDesktop')
        self.assertEqual(APP_VERSION, '1.0.10')
        self.assertEqual(UPDATE_REPOSITORY, 'https://github.com/jaytwn6210/perfectlink-invoice-releases')


if __name__ == '__main__':
    unittest.main()
