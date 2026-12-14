#!/usr/bin/env python3
"""Full-engine A/B test in a new Linux network namespace, using synthetic data.

No TV, live service, internet source, profile, or host network port is used.
Requires unshare user/network namespaces and the verified local engine bundle.
"""
import hashlib
import http.client
import json
import os
from pathlib import Path
import signal
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from engine_patches import ORIGINAL_DHT_MODULE
from stremio_service import BUNDLE, prepare_source


def encode(value):
    if isinstance(value, int):
        return b'i' + str(value).encode() + b'e'
    if isinstance(value, str):
        value = value.encode()
    if isinstance(value, bytes):
        return str(len(value)).encode() + b':' + value
    if isinstance(value, list):
        return b'l' + b''.join(encode(v) for v in value) + b'e'
    if isinstance(value, dict):
        return b'd' + b''.join(encode(k) + encode(value[k]) for k in sorted(value)) + b'e'
    raise TypeError(type(value))


def decode(data):
    def read(offset):
        if data[offset:offset + 1] == b'i':
            end = data.index(b'e', offset)
            return int(data[offset + 1:end]), end + 1
        if data[offset:offset + 1] in (b'd', b'l'):
            dictionary = data[offset:offset + 1] == b'd'
            result = {} if dictionary else []
            offset += 1
            while data[offset:offset + 1] != b'e':
                item, offset = read(offset)
                if dictionary:
                    value, offset = read(offset)
                    result[item] = value
                else:
                    result.append(item)
            return result, offset + 1
        colon = data.index(b':', offset)
        size = int(data[offset:colon])
        end = colon + 1 + size
        return data[colon + 1:end], end
    return read(0)[0]


class SeedServer(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True


class SeedHandler(socketserver.BaseRequestHandler):
    def handle(self):
        def receive(length):
            result = b''
            while len(result) < length:
                chunk = self.request.recv(length - len(result))
                if not chunk:
                    raise EOFError()
                result += chunk
            return result

        def send(message):
            self.request.sendall(struct.pack('!I', len(message)) + message)

        try:
            self.request.settimeout(50)
            handshake = receive(68)
            assert handshake[:20] == b'\x13BitTorrent protocol'
            assert handshake[28:48] == self.server.info_hash
            self.request.sendall(b'\x13BitTorrent protocol' + b'\0' * 8
                                 + self.server.info_hash + b'F' * 20)
            send(b'\x05\xff')  # Fixture is exactly eight pieces, all available.
            send(b'\x01')  # Unchoke.
            while True:
                length = struct.unpack('!I', receive(4))[0]
                if not length:
                    continue
                assert length <= 1024 * 1024
                message = receive(length)
                if message[0] == 6:
                    index, begin, size = struct.unpack('!III', message[1:])
                    offset = index * 16384 + begin
                    assert 0 < size <= 16384 and offset + size <= len(self.server.payload)
                    send(b'\x07' + struct.pack('!II', index, begin)
                         + self.server.payload[offset:offset + size])
        except (EOFError, ConnectionError, TimeoutError):
            pass
        except Exception as error:
            self.server.errors.append(type(error).__name__)


class DHTServer(socketserver.ThreadingUDPServer):
    daemon_threads = True


class DHTHandler(socketserver.BaseRequestHandler):
    def handle(self):
        data, sock = self.request
        try:
            query = decode(data)
            if query.get(b'y') != b'q':
                return
            response = {b'id': b'local-fixture-node01'}
            kind = query.get(b'q')
            if kind == b'find_node':
                response[b'nodes'] = b''
            elif kind == b'get_peers':
                self.server.lookups += 1
                response[b'token'] = b'fixture-token'
                response[b'nodes'] = b''
                if time.monotonic() >= self.server.offer_after:
                    response[b'values'] = [socket.inet_aton('127.0.0.1')
                                           + struct.pack('!H', self.server.seed_port)]
            elif kind not in (b'ping', b'announce_peer'):
                return
            sock.sendto(encode({b't': query[b't'], b'y': b'r', b'r': response}), self.client_address)
        except Exception as error:
            self.server.errors.append(type(error).__name__)


def request(path, body=None, timeout=3, headers=None):
    value = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request('http://127.0.0.1:11470' + path, data=value,
                                 headers={'Content-Type': 'application/json', **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.status, response.read(), dict(response.headers)


def run_variant(label, source, folder):
    folder.mkdir()
    # Synthetic data: eight pieces, no copyrighted stream or personal content.
    payload = bytes(range(256)) * 512
    info = {b'name': b'retry-fixture.bin', b'length': len(payload), b'piece length': 16384,
            b'pieces': b''.join(hashlib.sha1(payload[i:i + 16384]).digest()
                               for i in range(0, len(payload), 16384))}
    info_hash = hashlib.sha1(encode(info)).digest()
    seed = SeedServer(('127.0.0.1', 0), SeedHandler)
    seed.payload, seed.info_hash, seed.errors = payload, info_hash, []
    dht = DHTServer(('127.0.0.1', 0), DHTHandler)
    dht.seed_port, dht.lookups, dht.errors = seed.server_address[1], 0, []
    dht.offer_after = time.monotonic() + 20
    for server in (seed, dht):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    # Test-only overlays: local DHT bootstrap, no external trackers, no startup
    # GPU benchmarking. The runtime, scheduler, DHT protocol and torrent transfer
    # implementations are the real packaged engine in both variants.
    dht_old = ('var abort, wait, dht = new bittorrentDHT({\n'
               '            concurrency: 10\n        });')
    dht_new = 'var dht = new bittorrentDHT({ concurrency: 10 });'
    target = dht_old if label == 'original' else dht_new
    assert source.count(target) == 1
    local = 'new bittorrentDHT({ concurrency: 10, bootstrap: ["127.0.0.1:%d"] })' % dht.server_address[1]
    source = source.replace(target, ('var abort, wait, dht = ' if label == 'original' else 'var dht = ') + local + ';')
    for old, new in [
        ('sources: defaultTrackers.concat([ `dht:${ih}` ])', 'sources: [ `dht:${ih}` ]'),
        ('hwAccelProfiler(server.address().port)', 'void 0 /* isolated test skips GPU profiling */'),
    ]:
        assert source.count(old) == 1
        source = source.replace(old, new)
    script = folder / 'server.js'; script.write_text(source)
    state = folder / 'state'; state.mkdir()
    env = dict(os.environ, APP_PATH=str(state), SETTINGS_PATH=str(state),
               FFMPEG_BIN=str(BUNDLE / 'ffmpeg'), FFPROBE_BIN=str(BUNDLE / 'ffprobe'),
               CASTING_DISABLED='1', NO_HTTPS_SERVER='1')
    output = (folder / 'engine.log').open('wb')
    proc = subprocess.Popen([str(BUNDLE / 'stremio-runtime'), str(script)], cwd=folder,
                            env=env, stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
    try:
        for _ in range(100):
            if proc.poll() is not None:
                raise RuntimeError('Isolated engine exited; inspect its staging log')
            try:
                status, body, _ = request('/settings')
                assert status == 200 and isinstance(json.loads(body), dict)
                break
            except (OSError, urllib.error.URLError):
                time.sleep(.1)
        else:
            raise RuntimeError('Isolated engine did not become ready')
        denied = http.client.HTTPConnection('127.0.0.1', 11470, timeout=3,
                                            source_address=('127.0.0.2', 0))
        denied.request('GET', '/settings'); response = denied.getresponse()
        assert response.status == 403
        response.read(); denied.close()
        _, _, cors = request('/settings', headers={'Origin': 'http://192.0.2.10:8099'})
        assert cors.get('Access-Control-Allow-Origin') in ('*', 'http://192.0.2.10:8099')
        status, _, _ = request('/create', {'blob': encode({b'info': info}).hex()})
        assert status == 200
        result = {}
        def read_data():
            try:
                status, received, _ = request('/' + info_hash.hex() + '/0', timeout=39,
                                              headers={'Range': 'bytes=0-65535'})
                assert status == 206 and received == payload[:65536]
                result['bytes_received'] = len(received)
            except (TimeoutError, urllib.error.URLError):
                result['bytes_received'] = 0
            except Exception as error:
                result['unexpected_error'] = type(error).__name__
        reader = threading.Thread(target=read_data, daemon=True)
        started = time.monotonic(); reader.start()
        time.sleep(5)
        _, body, _ = request('/' + info_hash.hex() + '/stats.json')
        initial = json.loads(body)
        assert initial['peers'] == 0 and initial['downloaded'] == 0
        print(json.dumps({'variant': label, 'initial_peers': initial['peers'],
                          'initial_downloaded': initial['downloaded'], 'phase': 'waiting_for_later_discovery'}), flush=True)
        reader.join(36)
        assert not reader.is_alive(), 'Bounded fixture request failed to finish'
        assert 'unexpected_error' not in result, result
        _, body, _ = request('/' + info_hash.hex() + '/stats.json')
        stats = json.loads(body)
        requests = next(x['numRequests'] for x in stats['sources'] if x['url'].startswith('dht:'))
        transferred = result.get('bytes_received', 0)
        if label == 'original':
            assert requests == 1 and transferred == 0
        else:
            assert requests >= 2 and transferred == 65536 and stats['downloaded'] >= 65536
            # Exercise PC disk warming against the actual engine HTTP API in
            # this network namespace, using only the synthetic fixture.
            from unittest.mock import patch
            import torrent_preload
            progress = []
            with patch.object(torrent_preload.tvctl, 'PRIVATE', state), patch.object(torrent_preload, 'MAX_WAIT', 20):
                torrent_preload.preload({'infoHash': info_hash.hex(), 'fileIdx': 0,
                                        'timeMs': 0, 'durationSeconds': 600}, progress.append)
            target = len(payload) * 4 // 5
            assert progress[-1] == {'state': 'ready', 'loaded': target, 'target': target}, progress
        assert not seed.errors and not dht.errors, (seed.errors, dht.errors)
        request('/' + info_hash.hex() + '/remove')
        _, body, _ = request('/stats.json'); assert json.loads(body) == {}
        summary = {'variant': label, 'dht_requests': requests, 'fixture_get_peers_queries': dht.lookups,
                   'range_bytes_received': transferred, 'elapsed_seconds': round(time.monotonic() - started, 2),
                   'access_guard_denied_other_loopback': True, 'frontend_cors_preserved': True,
                   'sample_cleanup_verified': True}
        if label == 'corrected':
            summary['pc_preload_bytes_verified'] = progress[-1]['loaded']
        print(json.dumps(summary), flush=True)
        return summary
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL); proc.wait(timeout=5)
        output.close()
        for server in (seed, dht):
            server.shutdown(); server.server_close()


def inside(host_namespace):
    assert host_namespace and os.readlink('/proc/self/ns/net') != host_namespace, 'Must use a separate network namespace'
    subprocess.run(['ip', 'link', 'set', 'lo', 'up'], check=True)
    assert not json.loads(subprocess.run(['ip', '-j', 'route', 'show', 'default'],
                                        capture_output=True, text=True, check=True).stdout)
    original = (BUNDLE / 'server.js').read_text()
    patched = prepare_source(original, '192.0.2.10', 8099, '192.0.2.20')
    replacement = (ROOT / 'scripts/engine_dht_retry.js').read_text().rstrip()
    assert patched.count(replacement) == 1
    baseline = patched.replace(replacement, ORIGINAL_DHT_MODULE)
    destination = ROOT / '.private/isolated-engine-validation'
    destination.mkdir(mode=0o700, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='run-', dir=destination) as temporary:
        folder = Path(temporary)
        results = [run_variant('original', baseline, folder / 'original'),
                   run_variant('corrected', patched, folder / 'corrected')]
    report = {'network_namespace_isolated': True, 'external_network_available': False,
              'synthetic_fixture_only': True, 'results': results}
    (ROOT / 'research/reviews/dht-retry-isolated-validation.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps({'isolated_engine_validation': 'passed'}), flush=True)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--inside':
        inside(sys.argv[2])
    elif len(sys.argv) == 1:
        subprocess.run(['unshare', '--user', '--map-root-user', '--net', '--fork', sys.executable,
                        str(Path(__file__).resolve()), '--inside', os.readlink('/proc/self/ns/net')], check=True)
    else:
        raise SystemExit('Run without arguments to create an isolated network namespace.')
