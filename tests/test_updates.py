import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import ANY, Mock

from desktop_app import UpdateBridge


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.package_dir = Path(self.temp.name)
        self.bridge = UpdateBridge(package_dir=self.package_dir)
        self.bridge._window = Mock()

    def tearDown(self):
        self.temp.cleanup()

    def update_info(self):
        return SimpleNamespace(TargetFullRelease=SimpleNamespace(FileName='test.nupkg', Size=100))

    def test_js_bridge_exposes_only_methods(self):
        public_data = [name for name in dir(self.bridge)
                       if not name.startswith('_') and not callable(getattr(self.bridge, name))]
        self.assertEqual(public_data, [])

    def last_state(self):
        script = self.bridge._window.evaluate_js.call_args.args[0]
        return json.loads(script.removeprefix('window.setDesktopUpdateStatus(').removesuffix(')'))['state']

    def test_current_version(self):
        manager = Mock()
        manager.get_is_portable.return_value = False
        manager.check_for_updates.return_value = None
        self.bridge._source = lambda: manager
        self.bridge._check_worker()
        self.assertEqual(self.last_state(), 'current')

    def test_new_version(self):
        manager = Mock()
        manager.get_is_portable.return_value = False
        manager.check_for_updates.return_value = SimpleNamespace(
            TargetFullRelease=SimpleNamespace(Version='1.0.3')
        )
        self.bridge._source = lambda: manager
        self.bridge._download_source = lambda: manager
        self.bridge._check_worker()
        self.assertEqual(self.last_state(), 'available')
        script = self.bridge._window.evaluate_js.call_args.args[0]
        payload = json.loads(script.removeprefix('window.setDesktopUpdateStatus(').removesuffix(')'))
        self.assertEqual(payload['latest_version'], '1.0.3')

    def test_check_uses_direct_latest_feed(self):
        from unittest.mock import patch

        with patch('velopack.HttpSource') as source, patch('velopack.UpdateManager') as manager:
            self.bridge._source()
        source.assert_called_once_with(
            'https://github.com/jaytwn6210/perfectlink-invoice-desktop/releases/latest/download'
        )
        manager.assert_called_once_with(source.return_value, options=ANY)
        self.assertEqual(manager.call_args.kwargs['options'].MaximumDeltasBeforeFallback, -1)

    def test_offline_check_keeps_gate_locked(self):
        self.bridge._source = Mock(side_effect=ConnectionError('offline'))
        self.bridge._check_worker()
        self.assertEqual(self.last_state(), 'error')

    def test_portable_copy_requires_setup_for_updates(self):
        self.bridge._source = Mock(side_effect=RuntimeError('This application is not properly installed'))
        self.bridge._check_worker()
        self.assertEqual(self.last_state(), 'portable')

    def test_download_failure_can_retry(self):
        self.bridge._available = self.update_info()
        self.bridge._manager = Mock()
        self.bridge._manager.download_updates.side_effect = OSError('download failed')
        self.bridge._install_worker()
        self.assertEqual(self.last_state(), 'available')

    def test_update_downloads_and_applies(self):
        update = self.update_info()
        self.bridge._available = update
        self.bridge._manager = Mock()
        def finish_download(_update, callback):
            (self.package_dir / 'test.nupkg').write_bytes(b'x' * 100)
            callback(100)
        self.bridge._manager.download_updates.side_effect = finish_download
        self.bridge._install_worker()
        self.bridge._manager.download_updates.assert_called_once_with(update, ANY)
        self.bridge._manager.apply_updates_and_restart.assert_called_once_with(update)
        self.assertEqual(self.last_state(), 'applying')
        progress_calls = [call.args[0] for call in self.bridge._window.evaluate_js.call_args_list
                          if call.args[0].startswith('window.setDesktopDownloadProgress(')]
        self.assertTrue(progress_calls)
        progress = json.loads(progress_calls[-1].removeprefix('window.setDesktopDownloadProgress(').removesuffix(')'))
        self.assertEqual(progress['downloaded_bytes'], 100)
        self.assertEqual(progress['percent'], 100)


if __name__ == '__main__':
    unittest.main()
