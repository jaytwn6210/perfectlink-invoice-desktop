import json
import unittest
from unittest.mock import Mock

from desktop_app import UpdateBridge


class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.bridge = UpdateBridge()
        self.bridge.window = Mock()

    def last_state(self):
        script = self.bridge.window.evaluate_js.call_args.args[0]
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
        manager.check_for_updates.return_value = object()
        self.bridge._source = lambda: manager
        self.bridge._download_source = lambda: manager
        self.bridge._check_worker()
        self.assertEqual(self.last_state(), 'available')

    def test_check_uses_direct_latest_feed(self):
        from unittest.mock import patch

        with patch('velopack.HttpSource') as source, patch('velopack.UpdateManager') as manager:
            self.bridge._source()
        source.assert_called_once_with(
            'https://github.com/jaytwn6210/perfectlink-invoice-releases/releases/latest/download'
        )
        manager.assert_called_once_with(source.return_value)

    def test_offline_check_keeps_gate_locked(self):
        self.bridge._source = Mock(side_effect=ConnectionError('offline'))
        self.bridge._check_worker()
        self.assertEqual(self.last_state(), 'error')

    def test_portable_copy_requires_setup_for_updates(self):
        self.bridge._source = Mock(side_effect=RuntimeError('This application is not properly installed'))
        self.bridge._check_worker()
        self.assertEqual(self.last_state(), 'portable')

    def test_download_failure_can_retry(self):
        self.bridge._available = object()
        self.bridge._manager = Mock()
        self.bridge._manager.download_updates.side_effect = OSError('download failed')
        self.bridge._install_worker()
        self.assertEqual(self.last_state(), 'available')

    def test_update_downloads_and_applies(self):
        update = object()
        self.bridge._available = update
        self.bridge._manager = Mock()
        self.bridge._install_worker()
        self.bridge._manager.download_updates.assert_called_once_with(update)
        self.bridge._manager.apply_updates_and_restart.assert_called_once_with(update)
        self.assertEqual(self.last_state(), 'applying')


if __name__ == '__main__':
    unittest.main()
