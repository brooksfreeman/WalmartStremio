"""Performance regressions use temporary files and loopback fixtures only."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import http.client
import json
import os
from pathlib import Path
import socket
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import addon_manager
import bounded_logs
import serve_lab
import static_assets
import tvctl


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        private = patch.object(tvctl, 'PRIVATE', self.root)
        private.start()
        self.addCleanup(private.stop)

    def test_concurrent_state_writers_always_leave_complete_json(self):
        gate = threading.Barrier(12)
        def save(index):
            gate.wait()
            value = {'index': index, 'padding': 'x' * (index * 1000)}
            tvctl.save_private('shared.json', value)
        with ThreadPoolExecutor(max_workers=12) as pool:
            list(pool.map(save, range(12)))
        result = tvctl.read_private('shared.json')
        self.assertEqual(len(result['padding']), result['index'] * 1000)
        self.assertEqual(list(self.root.glob('*.tmp')), [])
        self.assertEqual((self.root / 'shared.json').stat().st_mode & 0o777, 0o600)

    def test_malformed_addon_cannot_poison_status(self):
        tvctl.save_private('tv.json', {'certificate_sha256': 'fixture'})
        tvctl.save_private(addon_manager.PENDING, {'nonce': 'fixture', 'tv_identity': 'fixture',
                            'operation': 'list', 'expires': time.time() + 60})
        malformed = {'transportUrl': 'https://example.invalid/manifest.json', 'manifest': {}, 'flags': None}
        with self.assertRaises(ValueError):
            addon_manager.receive_report({'nonce': 'fixture', 'addons': [malformed], 'error': None})
        tvctl.save_private(addon_manager.STATE, {'tv_identity': 'fixture', 'addons': [malformed]})
        self.assertEqual(addon_manager.summary(), [])

    def test_log_retention_keeps_newest_bytes_and_limits_each_file(self):
        path = self.root / 'engine.log'
        output = bounded_logs.RotatingOutput(path, limit=100, backups=2)
        payload = bytes(range(256)) * 3
        output.write(payload)
        output.close()
        files = [Path(str(path) + '.2'), Path(str(path) + '.1'), path]
        self.assertTrue(all(p.stat().st_size <= 100 for p in files))
        retained = b''.join(p.read_bytes() for p in files)
        self.assertTrue(payload.endswith(retained))
        self.assertEqual(len(list(self.root.glob('engine.log*'))), 3)

    def test_log_wrapper_preserves_output_and_exit_status(self):
        path = self.root / 'fixture.log'
        code = bounded_logs.run_logged([sys.executable, '-c',
            'import sys; print("fixture"); print("error fixture", file=sys.stderr); sys.exit(7)'], path, self.root)
        self.assertEqual(code, 7)
        self.assertIn(b'fixture', path.read_bytes())
        self.assertIn(b'error fixture', path.read_bytes())

    def test_log_wrapper_forwards_stop_to_child(self):
        path = self.root / 'signal.log'
        scripts = str(Path(bounded_logs.__file__).parent)
        child = 'import os,time;print(os.getpid(),flush=True);time.sleep(30)'
        code = (f'import sys;sys.path.insert(0,{scripts!r});'
                'from bounded_logs import run_logged;'
                f'sys.exit(run_logged([sys.executable,"-c",{child!r}],{str(path)!r},{str(self.root)!r}))')
        process = subprocess.Popen([sys.executable, '-c', code])
        try:
            for _ in range(200):
                if path.exists() and path.stat().st_size:
                    break
                time.sleep(.01)
            else:
                self.fail('Child did not start')
            child_pid = int(path.read_text().strip())
            process.send_signal(signal.SIGTERM)
            self.assertEqual(process.wait(timeout=5), 143)
            with self.assertRaises(ProcessLookupError):
                os.kill(child_pid, 0)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()

    def start_server(self):
        tvctl.save_private('tv.json', {'ip': '192.0.2.20'})
        servers = []
        server_class = serve_lab.ThreadingHTTPServer
        def capture(address, handler):
            server = server_class(address, handler)
            servers.append(server)
            return server
        patches = [patch.object(sys, 'argv', ['serve_lab', '--bind', '127.0.0.1', '--port', '0']),
                   patch.object(serve_lab, 'ThreadingHTTPServer', side_effect=capture)]
        for value in patches:
            value.start()
            self.addCleanup(value.stop)
        thread = threading.Thread(target=serve_lab.main)
        thread.start()
        for _ in range(200):
            if servers:
                break
            time.sleep(.01)
        self.assertTrue(servers)
        server = servers[0]
        def stop():
            server.shutdown()
            thread.join(3)
        self.addCleanup(stop)
        return server

    def get(self, server, path, headers=None):
        connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=2)
        connection.request('GET', path, headers=headers or {})
        response = connection.getresponse()
        result = response.status, dict(response.getheaders()), response.read()
        connection.close()
        return result

    def test_static_compression_revalidation_and_changed_asset(self):
        build = self.root / 'stremio-tv-src/build'
        build.mkdir(parents=True)
        asset = build / 'main.abcdef1234.js'
        data = b'const fixture = "test";\n' * 10000
        asset.write_bytes(data)
        (build / 'index.html').write_text('<html>fixture</html>')
        result = static_assets.compress_build(build)
        self.assertLess(result['gzip_bytes'], result['original_bytes'] // 5)
        self.assertEqual(static_assets.compress_build(build), result)
        self.assertEqual(list(build.glob('*.meta.json.gz')), [])
        server = self.start_server()
        status, headers, body = self.get(server, '/stremio/' + asset.name, {'Accept-Encoding': 'gzip'})
        self.assertEqual(status, 200)
        self.assertEqual(gzip.decompress(body), data)
        self.assertEqual(headers['Content-Encoding'], 'gzip')
        self.assertIn('immutable', headers['Cache-Control'])
        self.assertEqual(self.get(server, '/stremio/' + asset.name,
            {'Accept-Encoding': 'gzip', 'If-None-Match': headers['ETag']})[::2], (304, b''))
        self.assertNotIn('Content-Encoding', self.get(server, '/stremio/' + asset.name,
            {'Accept-Encoding': 'gzip;q=0'})[1])
        # A new build must never serve an older compressed sidecar.
        asset.write_bytes(b'new build')
        future = time.time_ns() + 1000000
        os.utime(asset, ns=(future, future))
        status, changed, body = self.get(server, '/stremio/' + asset.name,
            {'Accept-Encoding': 'gzip', 'If-None-Match': headers['ETag']})
        self.assertEqual((status, body), (200, b'new build'))
        self.assertNotIn('Content-Encoding', changed)
        self.assertEqual(self.get(server, '/stremio/')[1]['Cache-Control'], 'private, no-cache')
        self.assertEqual(self.get(server, '/stremio/%2e%2e/tv.json')[0], 404)

    def test_older_timestamp_replacement_cannot_reuse_stale_gzip(self):
        build = self.root / 'stremio-tv-src/build'
        build.mkdir(parents=True)
        asset = build / 'bundle.js'
        asset.write_bytes(b'old version ' * 1000)
        original_time = asset.stat().st_mtime_ns
        static_assets.compress_build(build)
        replacement = b'new version ' * 1000
        asset.write_bytes(replacement)
        # cp -p / rollback can restore an older timestamp, not a newer one.
        os.utime(asset, ns=(original_time - 1000000000, original_time - 1000000000))
        server = self.start_server()
        status, headers, body = self.get(server, '/stremio/bundle.js', {'Accept-Encoding': 'gzip'})
        decoded = gzip.decompress(body) if headers.get('Content-Encoding') == 'gzip' else body
        self.assertEqual(status, 200)
        self.assertEqual(decoded, replacement)

    def test_engine_exit_does_not_wait_for_inherited_transcoder_stdout(self):
        path = self.root / 'inherited.log'
        scripts = str(Path(bounded_logs.__file__).parent)
        grandchild = 'import time;time.sleep(3)'
        child = ('import subprocess,sys;'
                 f'subprocess.Popen([sys.executable,"-c",{grandchild!r}]);sys.exit(7)')
        code = (f'import sys;sys.path.insert(0,{scripts!r});'
                'from bounded_logs import run_logged;'
                f'sys.exit(run_logged([sys.executable,"-c",{child!r}],{str(path)!r},{str(self.root)!r}))')
        started = time.monotonic()
        result = subprocess.run([sys.executable, '-c', code], timeout=5)
        self.assertEqual(result.returncode, 7)
        self.assertLess(time.monotonic() - started, 2)

    def test_missing_or_partial_compression_metadata_falls_back(self):
        build = self.root / 'stremio-tv-src/build'
        build.mkdir(parents=True)
        asset = build / 'bundle.js'
        data = b'fixture ' * 1000
        asset.write_bytes(data)
        static_assets.compress_build(build)
        metadata = Path(str(asset) + '.gz.meta.json')
        server = self.start_server()
        for value in ('{', '[]', '{}'):
            metadata.write_text(value)
            status, headers, body = self.get(server, '/stremio/bundle.js', {'Accept-Encoding': 'gzip'})
            self.assertEqual((status, body), (200, data))
            self.assertNotIn('Content-Encoding', headers)
        metadata.unlink()
        self.assertEqual(self.get(server, '/stremio/bundle.js', {'Accept-Encoding': 'gzip'})[2], data)

    def test_missing_build_is_not_ready(self):
        server = self.start_server()
        self.assertEqual(self.get(server, '/health')[0], 503)
        build = self.root / 'stremio-tv-src/build'
        build.mkdir(parents=True)
        (build / 'index.html').write_text('<html>fixture</html>')
        self.assertEqual(self.get(server, '/health')[0], 200)

    def test_request_slots_are_bounded_and_released(self):
        server = self.start_server()
        server.slots = threading.BoundedSemaphore(1)
        stalled = socket.create_connection(('127.0.0.1', server.server_port))
        try:
            stalled.sendall(b'GET /health HTTP/1.1\r\n')
            for _ in range(100):
                if not server.slots.acquire(False):
                    break
                server.slots.release()
                time.sleep(.01)
            else:
                self.fail('Fixture did not acquire request slot')
            rejected = socket.create_connection(('127.0.0.1', server.server_port))
            rejected.settimeout(2)
            self.assertEqual(rejected.recv(1), b'')
            rejected.close()
        finally:
            stalled.close()
        for _ in range(100):
            if server.slots.acquire(False):
                server.slots.release()
                break
            time.sleep(.01)
        else:
            self.fail('Request slot leaked')
        self.assertEqual(self.get(server, '/health')[0], 503)


if __name__ == '__main__':
    unittest.main()
