"""Preparation checks use synthetic files, no device credentials or networking."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import engine_patches
import stremio_service
import tv_network
import tvctl


class EnginePatchTests(unittest.TestCase):
    def test_exact_source_is_replaced_and_repeated_application_is_idempotent(self):
        old = 'prefix\n' + engine_patches.ORIGINAL_DHT_MODULE + '\nsuffix'
        new = engine_patches.patch_dht_retry(old)
        self.assertNotIn(engine_patches.ORIGINAL_DHT_MODULE, new)
        self.assertTrue(new.startswith('prefix\n'))
        self.assertTrue(new.endswith('\nsuffix'))
        self.assertEqual(engine_patches.patch_dht_retry(new), new)

    def test_missing_duplicated_or_changed_modules_are_rejected(self):
        old = engine_patches.ORIGINAL_DHT_MODULE
        for source in ('no module', old + old, old.replace('concurrency: 10', 'concurrency: 11')):
            with self.subTest(source=source[:20]), self.assertRaises(RuntimeError):
                engine_patches.patch_dht_retry(source)
        new = engine_patches.patch_dht_retry(old)
        for source in (new + old, new + new):
            with self.assertRaises(RuntimeError):
                engine_patches.patch_dht_retry(source)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.private, self.bundle = root / 'private', root / 'bundle'
        self.private.mkdir(); self.bundle.mkdir()
        self.work = self.private / 'stremio-server'
        self.deps = root / 'deps'; self.deps.mkdir()
        self.package = self.deps / 'fixture.deb'; self.package.write_bytes(b'fixture-package')
        self.pc, self.tv, self.new_tv = '192.0.2.10', '192.0.2.20', '192.0.2.30'
        self.original = ('http.createServer(app)), port = 11470;\n'
                         '"https://stremio.github.io" === req.headers.origin\n'
                         + engine_patches.ORIGINAL_DHT_MODULE)
        (self.bundle / 'server.js').write_text(self.original)
        for target, value in [('PRIVATE', self.private)]:
            p = patch.object(tvctl, target, value); p.start(); self.addCleanup(p.stop)
        for target, value in [('BUNDLE', self.bundle), ('WORK', self.work), ('DEPS', self.deps),
                              ('PACKAGE', self.package),
                              ('SHA256', hashlib.sha256(self.package.read_bytes()).hexdigest())]:
            p = patch.object(stremio_service, target, value); p.start(); self.addCleanup(p.stop)
        p = patch('stremio_service.subprocess.run'); self.extract = p.start(); self.addCleanup(p.stop)
        p = patch('stremio_service.urllib.request.urlretrieve', side_effect=AssertionError('No network'))
        p.start(); self.addCleanup(p.stop)
        tvctl.save_private('tv.json', {'ip': self.tv, 'certificate_sha256': 'fixture-pin'})

    def test_preparation_preserves_access_controls_hashes_and_patch_metadata(self):
        stremio_service.prepare(self.pc, 8099)
        source = (self.work / 'server.js').read_text()
        record = tvctl.read_private('stremio-server-preparation.json')
        self.assertIn('res.statusCode = 403', source)
        self.assertIn(json.dumps(['127.0.0.1', '::1', self.pc, self.tv]), source)
        self.assertIn('"http://192.0.2.10:8099" === req.headers.origin', source)
        self.assertIn('"https://stremio.github.io" === req.headers.origin', source)
        self.assertEqual(record['patched_sha256'], hashlib.sha256(source.encode()).hexdigest())
        self.assertEqual(record['source_sha256'], hashlib.sha256(self.original.encode()).hexdigest())
        self.assertEqual(record['engine_patches'], [engine_patches.DHT_RETRY_PATCH_ID])
        first = source
        stremio_service.prepare(self.pc, 8099)
        self.assertEqual((self.work / 'server.js').read_text(), first)
        with patch('tv_network.verify_tv'):
            change = tv_network.Change(self.new_tv, self.pc)
        change.apply()
        updated = tvctl.read_private('stremio-server-preparation.json')
        self.assertEqual(updated['engine_patches'], record['engine_patches'])
        self.assertEqual(updated['patched_sha256'], hashlib.sha256(change.path.read_bytes()).hexdigest())
        change.restore()
        self.assertEqual((self.work / 'server.js').read_text(), first)

    def test_bundle_drift_leaves_existing_prepared_source_and_record_untouched(self):
        stremio_service.prepare(self.pc, 8099)
        source_before = (self.work / 'server.js').read_bytes()
        record_before = (self.private / 'stremio-server-preparation.json').read_bytes()
        (self.bundle / 'server.js').write_text(self.original.replace('concurrency: 10', 'concurrency: 11'))
        with self.assertRaises(RuntimeError):
            stremio_service.prepare(self.pc, 8099)
        self.assertEqual((self.work / 'server.js').read_bytes(), source_before)
        self.assertEqual((self.private / 'stremio-server-preparation.json').read_bytes(), record_before)


if __name__ == '__main__':
    unittest.main()
