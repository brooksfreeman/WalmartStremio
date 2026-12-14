import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import addon_manager
import addon_sync
import tvctl


def descriptor(name):
    return {'transportUrl': 'https://example.invalid/' + name,
            'manifest': {'name': name, 'version': '1'}, 'flags': {}}


class AddonSyncTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        for setting in (patch.object(tvctl, 'PRIVATE', Path(directory.name)),
                        patch('addon_sync.tv_network.verify_tv')):
            setting.start()
            self.addCleanup(setting.stop)
        tvctl.save_private('tv.json', {'ip': '192.0.2.5', 'certificate_sha256': 'fixture'})
        self.base, self.custom = map(descriptor, ['default', 'configured'])
        tvctl.save_private(addon_manager.STATE, {'tv_identity': 'fixture', 'addons': [self.base, self.custom]})

    def sync(self, rows, rev=None, host='old'):
        return addon_sync.synchronize({'addons': rows, 'revision': rev}, host)

    def test_move_remove_and_return_to_old_address(self):
        both = [self.base, self.custom]
        old = self.sync(both)['revision']
        self.assertEqual(self.sync([self.base], host='new')['install'], [self.custom])
        self.assertEqual(self.sync([self.base], host='new')['install'], [self.custom])
        new = self.sync(both, host='new')['revision']
        self.sync([self.base], new, host='new')
        self.assertEqual(self.sync(both, old)['remove'], [self.custom])
        self.assertIn('revision', self.sync([self.base], old))

    def test_unconfirmed_list_cannot_overwrite_collection(self):
        self.assertEqual(self.sync([self.base])['install'], [self.custom])
        rev = self.sync([self.base, self.custom])['revision']
        third = descriptor('third')
        self.sync([self.base, self.custom, third], rev)
        self.assertEqual(self.sync([self.base], rev)['install'], [self.custom, third])
        self.assertEqual(self.sync([self.base, third], host='new')['install'], [self.custom])

    def test_different_tv_and_invalid_pin(self):
        self.sync([self.base, self.custom])
        tvctl.save_private('tv.json', {'ip': '192.0.2.5', 'certificate_sha256': 'other'})
        self.assertIn('revision', self.sync([self.base]))
        with patch('addon_sync.tv_network.verify_tv', side_effect=RuntimeError):
            with self.assertRaises(RuntimeError):
                self.sync([self.base])
