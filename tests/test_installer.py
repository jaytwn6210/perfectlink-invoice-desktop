import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from installer_launcher import run_setup, validate_location
from version import APP_ID


class InstallerTests(unittest.TestCase):
    def test_new_unicode_folder_can_be_selected(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / '財會 安裝'
            self.assertEqual(validate_location(str(target)), target.resolve())

    def test_unrelated_nonempty_folder_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / 'existing.txt').write_text('keep', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, '已有其他內容'):
                validate_location(tmp)

    def test_existing_velopack_folder_is_accepted(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / 'current' / 'sq.version'
            manifest.parent.mkdir()
            manifest.write_text(f'<package><metadata><id>{APP_ID}</id></metadata></package>', encoding='utf-8')
            self.assertEqual(validate_location(tmp), Path(tmp).resolve())

    def test_setup_receives_selected_folder_as_one_argument(self):
        with tempfile.TemporaryDirectory() as tmp:
            setup = Path(tmp) / 'VelopackSetup.exe'
            setup.write_bytes(b'test')
            target = Path(tmp) / '含空格 安裝位置'
            with patch('installer_launcher.bundled_setup', return_value=setup), patch(
                'installer_launcher.subprocess.run', return_value=Mock(returncode=0)
            ) as invoked:
                self.assertEqual(run_setup(target), 0)
                invoked.assert_called_once_with(
                    [str(setup), '--installto', str(target)], check=False
                )


if __name__ == '__main__':
    unittest.main()
