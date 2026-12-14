"""PC cache warm-up checks with local fixtures; no live TV/engine operations."""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import torrent_preload as preload
import serve_lab
import tvctl

REQUEST = {'infoHash': 'a' * 40, 'fileIdx': 0, 'timeMs': 0, 'durationSeconds': 600}


class PreloadTests(unittest.TestCase):
    def test_windows_short_video_high_bitrate_and_resume(self):
        self.assertEqual(preload.window(1024, 0, 600), (0, 819))
        self.assertEqual(preload.window(2 * 1024 ** 3, 0, 7200), (0, 89478486))
        self.assertEqual(preload.window(100 * 1024 ** 3, 0, 7200), (0, 1024 ** 3))
        start, count = preload.window(1024 ** 3, 599000, 600)
        self.assertGreater(start, 0)
        self.assertLess(start + count, 1024 ** 3)
        self.assertEqual(count, (1024 ** 3 - start) * 4 // 5)
        self.assertEqual(preload.window(1024, 0, 0), (0, 819))

    def test_low_bitrate_episode_has_five_minutes_without_fixed_256mib_wait(self):
        length = 557 * 1024 ** 2
        start, target = preload.window(length, 0, 1800)
        self.assertEqual(start, 0)
        self.assertGreaterEqual(target, length * 300 / 1800)
        self.assertLess(target, 100 * 1024 ** 2)
        self.assertEqual(preload.window(length, 0, 0)[1], 256 * 1024 ** 2)

    def test_request_cannot_select_a_url_path_or_invalid_number(self):
        bad = [{**REQUEST, 'url': 'http://example.invalid'}, {**REQUEST, 'infoHash': '../settings'},
               {**REQUEST, 'fileIdx': -1}, {**REQUEST, 'fileIdx': True},
               {**REQUEST, 'timeMs': float('nan')}, {**REQUEST, 'durationSeconds': float('inf')},
               {**REQUEST, 'timeMs': '0'}, {**REQUEST, 'durationSeconds': -1}]
        for value in bad:
            with self.subTest(value=value), self.assertRaises(ValueError):
                preload.validate(value)

    def fixture(self, truncated=False, wrong_range=False, progress=0):
        payload = bytes(range(256)) * 256
        ranges = []
        class Engine(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                if self.path.endswith('/stats.json'):
                    body = json.dumps({'streamLen': len(payload), 'streamProgress': progress}).encode()
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                offset = int(self.headers['Range'].split('=')[1].split('-')[0])
                ranges.append(offset)
                body = payload[offset:]
                self.send_response(206)
                self.send_header('Content-Length', str(len(body)))
                self.send_header('Content-Range', f'bytes {offset + int(wrong_range)}-{len(payload) - 1}/{len(payload)}')
                self.end_headers()
                if truncated and len(ranges) == 1:
                    body = body[:8192]
                self.wfile.write(body)

        engine = ThreadingHTTPServer(('127.0.0.1', 0), Engine)
        thread = threading.Thread(target=engine.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(engine.server_close)
        self.addCleanup(engine.shutdown)
        self.addCleanup(thread.join, .1)
        return engine, payload, ranges

    def run_fixture(self, engine, events, request=None, free=20 * 1024 ** 3):
        with patch.object(preload, 'connection', lambda: http.client.HTTPConnection('127.0.0.1', engine.server_port, timeout=1)), \
                patch.object(preload.shutil, 'disk_usage', return_value=SimpleNamespace(free=free)):
            preload.preload(request or REQUEST, events.append)

    def test_real_http_reads_contiguous_bytes_and_finishes_short_file(self):
        engine, payload, ranges = self.fixture()
        events = []
        self.run_fixture(engine, events)
        target = len(payload) * 4 // 5
        self.assertEqual(events[-1], {'state': 'ready', 'loaded': target, 'target': target})
        self.assertEqual(ranges, [0])

    def test_interrupted_source_resumes_after_last_received_byte(self):
        engine, payload, ranges = self.fixture(truncated=True)
        events = []
        self.run_fixture(engine, events)
        self.assertEqual(events[-1]['state'], 'ready')
        self.assertEqual(events[-1]['loaded'], len(payload) * 4 // 5)
        self.assertEqual(ranges, [0, 8192])
        self.assertIn('waiting', [event['state'] for event in events])

    def test_resume_reads_window_near_resume_position(self):
        engine, payload, ranges = self.fixture()
        events = []
        self.run_fixture(engine, events, {**REQUEST, 'timeMs': 400000})
        self.assertEqual(ranges, [int(len(payload) * 340 / 600)])
        self.assertEqual(events[-1]['state'], 'ready')
        self.assertEqual(events[-1]['loaded'], (len(payload) - ranges[0]) * 4 // 5)

    def test_disk_reserve_and_bad_range_fail_open(self):
        engine, _, ranges = self.fixture(wrong_range=True)
        events = []
        self.run_fixture(engine, events, free=0)
        self.assertEqual(events, [{'state': 'unavailable', 'reason': 'disk-space'}])
        self.assertEqual(ranges, [])
        events.clear()
        self.run_fixture(engine, events)
        self.assertEqual(events[-1], {'state': 'unavailable', 'reason': 'engine'})

    def test_already_cached_file_does_not_require_its_size_twice(self):
        engine, _, _ = self.fixture(progress=1)
        events = []
        self.run_fixture(engine, events, free=preload.RESERVE_BYTES)
        self.assertEqual(events[-1]['state'], 'ready')

    def test_only_one_warmup_and_disconnect_releases_slot(self):
        events = []
        with preload.LOCK:
            preload.preload(REQUEST, events.append)
        self.assertEqual(events, [{'state': 'unavailable', 'reason': 'busy'}])
        engine, _, _ = self.fixture()
        def disconnected(_):
            raise preload.Disconnected()
        with patch.object(preload, 'connection', lambda: http.client.HTTPConnection('127.0.0.1', engine.server_port, timeout=1)), \
                patch.object(preload.shutil, 'disk_usage', return_value=SimpleNamespace(free=20 * 1024 ** 3)):
            with self.assertRaises(preload.Disconnected):
                preload.preload(REQUEST, disconnected)
        self.assertTrue(preload.LOCK.acquire(blocking=False))
        preload.LOCK.release()

    def test_bounded_wait_reports_timeout(self):
        engine, _, _ = self.fixture()
        events = []
        with patch.object(preload, 'MAX_WAIT', 0):
            self.run_fixture(engine, events)
        self.assertEqual(events[-1]['state'], 'timeout')

    def test_http_endpoint_checks_origin_schema_and_streams_only_progress(self):
        servers = []
        def capture(address, handler):
            server = ThreadingHTTPServer(address, handler)
            servers.append(server)
            return server
        def warm(_, emit):
            emit({'state': 'loading', 'loaded': 0, 'target': 1024})
            emit({'state': 'ready', 'loaded': 1024, 'target': 1024})
        with tempfile.TemporaryDirectory() as folder, patch.object(tvctl, 'PRIVATE', Path(folder)), \
                patch.object(sys, 'argv', ['serve_lab', '--bind', '127.0.0.1', '--port', '0']), \
                patch.object(serve_lab, 'ThreadingHTTPServer', side_effect=capture), \
                patch.object(preload, 'preload', side_effect=warm) as worker:
            tvctl.save_private('tv.json', {'ip': '192.0.2.20'})
            thread = threading.Thread(target=serve_lab.main)
            thread.start()
            try:
                for _ in range(100):
                    if servers:
                        break
                    time.sleep(.01)
                self.assertTrue(servers)
                def send(body, origin=None):
                    conn = http.client.HTTPConnection('127.0.0.1', servers[0].server_port, timeout=2)
                    headers = {'Content-Type': 'application/json'}
                    if origin is not None:
                        headers['Origin'] = origin
                    conn.request('POST', '/playback-preload', json.dumps(body), headers)
                    response = conn.getresponse()
                    result = response.status, dict(response.getheaders()), response.read()
                    conn.close()
                    return result
                self.assertEqual(send(REQUEST)[0], 403)
                self.assertEqual(send(REQUEST, 'http://example.invalid')[0], 403)
                self.assertEqual(send({**REQUEST, 'url': 'http://example.invalid'}, 'http://127.0.0.1:0')[0], 400)
                worker.assert_not_called()
                status, headers, body = send(REQUEST, 'http://127.0.0.1:0')
                self.assertEqual(status, 200)
                self.assertEqual(headers['Content-Type'], 'application/x-ndjson')
                self.assertEqual(headers['Cache-Control'], 'no-store')
                self.assertNotIn('Access-Control-Allow-Origin', headers)
                values = [json.loads(line) for line in body.splitlines()]
                self.assertEqual([value['state'] for value in values], ['loading', 'ready'])
                self.assertNotIn(REQUEST['infoHash'].encode(), body)
            finally:
                if servers:
                    servers[0].shutdown()
                thread.join(timeout=3)


if __name__ == '__main__':
    unittest.main()
