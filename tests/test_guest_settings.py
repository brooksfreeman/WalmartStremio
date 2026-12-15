"""Guest playback settings survive a frontend origin change without account data."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import guest_settings
import tvctl


class GuestSettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        private = patch.object(tvctl, 'PRIVATE', Path(temp.name))
        private.start(); self.addCleanup(private.stop)
        verify = patch('guest_settings.tv_network.verify_tv')
        self.verify = verify.start(); self.addCleanup(verify.stop)
        tvctl.save_private('tv.json', {'ip': '192.168.8.30', 'certificate_sha256': 'fixture-pin'})
        self.original = {'subtitlesLanguage': 'eng', 'audioLanguage': 'spa',
                         'subtitlesSize': 115, 'bingeWatching': False}
        self.defaults = {'subtitlesLanguage': None, 'audioLanguage': 'eng',
                         'subtitlesSize': 100, 'bingeWatching': True}

    def test_new_origin_restores_before_default_settings_can_replace_backup(self):
        first = guest_settings.synchronize({'revision': None, 'settings': self.original},
                                           'http://192.168.8.10:8099')
        self.assertIn('revision', first)
        plan = guest_settings.synchronize({'revision': None, 'settings': self.defaults},
                                          'http://192.168.8.11:8099')
        self.assertEqual(plan, {'restore': self.original})
        confirmed = guest_settings.synchronize({'revision': None, 'settings': self.original},
                                               'http://192.168.8.11:8099')
        self.assertIn('revision', confirmed)
        self.assertNotEqual(first['revision'], confirmed['revision'])
        updated = dict(self.original, bingeWatching=True)
        guest_settings.synchronize({'revision': confirmed['revision'], 'settings': updated},
                                   'http://192.168.8.11:8099')
        plan = guest_settings.synchronize({'revision': None, 'settings': self.defaults},
                                          'http://192.168.8.12:8099')
        self.assertEqual(plan, {'restore': updated})
        self.verify.assert_called_with('192.168.8.30', 'fixture-pin')

    def test_rejects_urls_credentials_and_wrong_certificate(self):
        for settings in ({'addonUrl': 'https://provider.example/secret'},
                         {'subtitlesLanguage': 'https://provider.example/secret'},
                         {'subtitlesSize': True}, {'bingeWatching': 1},
                         {'subtitlesTextColor': 'url(https://bad.example)'}):
            with self.subTest(settings=settings), self.assertRaises(ValueError):
                guest_settings.synchronize({'revision': None, 'settings': settings},
                                           'http://192.168.8.10:8099')
        self.verify.side_effect = RuntimeError('wrong certificate')
        with self.assertRaises(RuntimeError):
            guest_settings.synchronize({'revision': None, 'settings': self.original},
                                       'http://192.168.8.10:8099')
        self.assertEqual(list(tvctl.PRIVATE.glob('guest-settings-*.json')), [])


if __name__ == '__main__':
    unittest.main()
