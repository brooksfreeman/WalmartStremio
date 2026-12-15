"""Find an already-paired TV on directly connected IPv4 networks.

Advertisements and the neighbor table only supply candidates. Identity is the
saved TLS certificate pin; no HTTP request or pairing token is sent while scanning.
"""
import concurrent.futures
import ipaddress
import json
import socket
import subprocess
import urllib.parse

import tv_network


MAX_INTERFACES = 4
MAX_FALLBACK_HOSTS = 512
SCAN_WORKERS = 12


def _ip_json(*args):
    result = subprocess.run(['ip', '-j', '-4', *args], capture_output=True,
                            text=True, timeout=5, check=True)
    return json.loads(result.stdout)


def connected_networks():
    """Use only active, directly connected unicast routes with a local address."""
    addresses = {}
    for item in _ip_json('addr', 'show', 'up'):
        name = item.get('ifname')
        if name == 'lo' or not name:
            continue
        for info in item.get('addr_info', []):
            if info.get('family') == 'inet' and info.get('scope') == 'global':
                try:
                    addresses.setdefault(name, set()).add(ipaddress.IPv4Address(info['local']))
                except (KeyError, ipaddress.AddressValueError):
                    pass
    found = []
    for route in _ip_json('route', 'show', 'scope', 'link'):
        name = route.get('dev')
        if name not in addresses or route.get('gateway') or route.get('type', 'unicast') != 'unicast':
            continue
        try:
            network = ipaddress.IPv4Network(route['dst'], strict=False)
        except (KeyError, ipaddress.AddressValueError, ipaddress.NetmaskValueError):
            continue
        if network.is_loopback or network.is_link_local or network.is_multicast:
            continue
        for local in addresses[name]:
            if local in network and (name, local, network) not in found:
                found.append((name, local, network))
    return found[:MAX_INTERFACES]


def _candidate(value, networks):
    try:
        ip = ipaddress.IPv4Address(value)
    except (ValueError, TypeError):
        return None
    if any(ip in network and ip != local for _, local, network in networks):
        return str(ip)
    return None


def advertised_candidates(networks):
    """Ask for SSDP advertisements, using only their location host as a hint."""
    request = (b'M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\n'
               b'MAN: "ssdp:discover"\r\nMX: 1\r\nST: ssdp:all\r\n\r\n')
    for _, local, _ in networks:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            try:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(str(local)))
                sock.settimeout(1.5)
                sock.sendto(request, ('239.255.255.250', 1900))
                while True:
                    raw, peer = sock.recvfrom(8192)
                    headers = raw.decode('latin-1', 'replace').split('\r\n')
                    locations = [line.split(':', 1)[1].strip() for line in headers
                                 if line.lower().startswith('location:')]
                    hints = [peer[0]]
                    for location in locations[:1]:
                        hints.append(urllib.parse.urlsplit(location).hostname)
                    for hint in hints:
                        candidate = _candidate(hint, networks)
                        if candidate:
                            yield candidate
            except (OSError, ValueError):
                continue


def neighbor_candidates(networks):
    try:
        rows = _ip_json('neigh', 'show')
    except (OSError, subprocess.SubprocessError, ValueError):
        return
    for row in rows:
        if row.get('state') in ('FAILED', 'INCOMPLETE'):
            continue
        candidate = _candidate(row.get('dst'), networks)
        if candidate:
            yield candidate


def fallback_candidates(networks):
    """Scan at most /23 per interface; larger networks need advertised hints."""
    total = 0
    for _, _, network in networks:
        if network.num_addresses > MAX_FALLBACK_HOSTS:
            continue
        for ip in network.hosts():
            if total >= MAX_FALLBACK_HOSTS:
                return
            candidate = _candidate(str(ip), networks)
            if candidate:
                total += 1
                yield candidate


def find_paired_tv(saved_ip, fingerprint, networks=None):
    networks = connected_networks() if networks is None else networks
    if not networks:
        return None
    seen = set()
    def unique(values):
        for value in values:
            candidate = _candidate(value, networks)
            if candidate and candidate not in seen:
                seen.add(candidate)
                yield candidate
    # A saved address and advertisements are cheap; the bounded sweep is last.
    priority = list(unique([saved_ip, *advertised_candidates(networks), *neighbor_candidates(networks)]))
    def check(ip, timeout):
        try:
            tv_network.verify_tv(ip, fingerprint, timeout=timeout)
            return ip
        except (RuntimeError, OSError):
            return None
    for ip in priority:
        if check(ip, 1.5):
            return ip
    pool = concurrent.futures.ThreadPoolExecutor(max_workers=SCAN_WORKERS)
    try:
        futures = [pool.submit(check, ip, .75) for ip in unique(fallback_candidates(networks))]
        for future in concurrent.futures.as_completed(futures):
            matched = future.result()
            if matched:
                return matched
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return None
