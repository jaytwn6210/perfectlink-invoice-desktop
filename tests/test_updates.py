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
        self.bridge._check_worker()
        self.assertEqual(self.last_state(), 'available')

    def test_offline_check_does_not_block_use(self):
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


if __name__ == '__main__':
    unittest.main()
