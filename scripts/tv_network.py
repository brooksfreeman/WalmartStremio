"""Local, reversible address changes for an already-paired TV."""
import hashlib
import http.client
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import uuid

import stremio_service
import tvctl


def address(value, pc_ip):
    try:
        ip = ipaddress.IPv4Address(value.strip())
    except (ValueError, AttributeError):
        raise RuntimeError('Enter a TV IPv4 address, such as 192.168.1.50, without a port.') from None
    if (ip.is_unspecified or ip.is_loopback or ip.is_multicast or ip.is_link_local
            or ip.is_reserved or str(ip) == pc_ip):
        raise RuntimeError('Enter the TV’s LAN address, different from this PC’s address.')
    return str(ip)


def verify_tv(ip, fingerprint):
    """Check the existing certificate before sending any pairing credential."""
    conn = http.client.HTTPSConnection(ip, 7345, timeout=5,
                                       context=ssl._create_unverified_context())
    try:
        conn.connect()
        actual = hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest()
        if actual != fingerprint:
            raise RuntimeError('That address belongs to a different device. The saved TV address was not changed.')
    except OSError:
        raise RuntimeError('Could not reach the TV. Turn it on and check its IP address and Wi-Fi connection.') from None
    finally:
        conn.close()


def write_source(path, data, mode=0o600):
    temp = path.with_suffix(path.suffix + '.network-tmp')
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'wb') as output:
        output.write(data)
    temp.chmod(mode)
    os.replace(temp, path)


class Change:
    def __init__(self, ip, pc_ip):
        self.tv = tvctl.read_private('tv.json')
        self.ip = address(ip, pc_ip)
        verify_tv(self.ip, self.tv['certificate_sha256'])
        self.path = tvctl.PRIVATE / 'stremio-server/server.js'
        self.source = self.path.read_bytes()
        self.record = tvctl.read_private('stremio-server-preparation.json')
        old_peers = ['127.0.0.1', '::1', pc_ip, self.tv['ip']]
        if (hashlib.sha256(self.source).hexdigest() != self.record['patched_sha256']
                or self.record['allowed_ips'] != old_peers
                or self.record['frontend_origin'] != f'http://{pc_ip}:8099'):
            raise RuntimeError('The streaming server configuration needs repair before changing the TV address.')
        # Match only our generated access guard; never replace arbitrary IP text.
        old = f'if ({json.dumps(old_peers)}.indexOf(peer) < 0)'
        peers = ['127.0.0.1', '::1', pc_ip, self.ip]
        new = f'if ({json.dumps(peers)}.indexOf(peer) < 0)'
        if self.source.count(old.encode()) != 1:
            raise RuntimeError('The streaming server access list needs repair before changing the TV address.')
        self.updated = self.source.replace(old.encode(), new.encode())
        self.new_record = dict(self.record, allowed_ips=peers,
                               patched_sha256=hashlib.sha256(self.updated).hexdigest())

    def backup(self):
        tvctl.save_private('tv-network-backup-' + uuid.uuid4().hex + '.json', {
            'tv': self.tv, 'preparation': self.record, 'server_source': self.source.decode(),
        })

    def apply(self):
        write_source(self.path, self.updated)
        tvctl.save_private('stremio-server-preparation.json', self.new_record)
        tvctl.save_private('tv.json', dict(self.tv, ip=self.ip))

    def restore(self):
        write_source(self.path, self.source)
        tvctl.save_private('stremio-server-preparation.json', self.record)
        tvctl.save_private('tv.json', self.tv)


def pc_address_for_tv(tv_ip):
    """Ask the kernel which local IPv4 interface it would use to reach the TV."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as route:
            route.connect((str(ipaddress.IPv4Address(tv_ip)), 7345))
            candidate = route.getsockname()[0]
    except OSError:
        raise RuntimeError('Connect this computer to the TV’s network, then try again.') from None
    return address(candidate, tv_ip)


class PCChange:
    def __init__(self, old, new, tv_ip, units):
        self.original = {}
        self.updated = {}
        self.directory = tvctl.PRIVATE / ('pc-network-backup-' + uuid.uuid4().hex)
        for folder in (tvctl.ROOT / 'config/systemd', Path.home() / '.config/systemd/user'):
            for unit in units:
                path = folder / unit
                data = path.read_bytes()
                pattern = rb'(?m)(^ExecStart=[^\n]+ --bind )' + re.escape(old.encode()) + rb'$'
                updated, count = re.subn(pattern, lambda m: m[1] + new.encode(), data)
                if count != 1:
                    raise RuntimeError('The installed service addresses differ. Check the service installation.')
                self.updated[path] = updated
        engine = tvctl.PRIVATE / 'stremio-server/server.js'
        record_path = tvctl.PRIVATE / 'stremio-server-preparation.json'
        record = json.loads(record_path.read_bytes())
        original = (stremio_service.BUNDLE / 'server.js').read_text()
        current = stremio_service.prepare_source(original, old, 8099, tv_ip).encode()
        if (current != engine.read_bytes() or hashlib.sha256(current).hexdigest() != record['patched_sha256']):
            raise RuntimeError('The installed streaming engine differs from its prepared configuration.')
        updated = stremio_service.prepare_source(original, new, 8099, tv_ip).encode()
        record.update(allowed_ips=['127.0.0.1', '::1', new, tv_ip],
                      frontend_origin=f'http://{new}:8099',
                      patched_sha256=hashlib.sha256(updated).hexdigest())
        self.updated[engine] = updated
        self.updated[record_path] = (json.dumps(record, indent=2) + '\n').encode()

    def backup(self):
        self.directory.mkdir(mode=0o700)
        for index, path in enumerate(self.updated):
            backup = self.directory / f'{index}-{path.name}'
            shutil.copy2(path, backup)
            self.original[path] = backup

    def apply(self):
        for path, data in self.updated.items():
            write_source(path, data, self.original[path].stat().st_mode & 0o777)

    def restore(self):
        for path, backup in self.original.items():
            write_source(path, backup.read_bytes(), backup.stat().st_mode & 0o777)
