"""Isolated DHCP recovery checks: no real network, services, or TV access."""
import hashlib
import ipaddress
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import engine_patches
import install_services
import network_discovery
import network_recovery
import serve_lab
import stremio_service
import tv_network
import tv_control_panel
import tvctl


OLD_PC, NEW_PC = '192.168.8.10', '192.168.8.11'
OLD_TV, NEW_TV = '192.168.8.30', '192.168.8.31'
NETWORKS = [('wlan0', ipaddress.IPv4Address(NEW_PC), ipaddress.IPv4Network('192.168.8.0/24'))]
UNITS = ('vizio-stremio-lab.service', 'vizio-stremio-engine.service',
         'vizio-stremio-watch.service')


class DiscoveryTests(unittest.TestCase):
    def test_uses_only_up_directly_connected_addresses_on_multiple_interfaces(self):
        def ip_json(*args):
            if args[0] == 'addr':
                return [{'ifname': 'eth0', 'addr_info': [{'family': 'inet', 'scope': 'global', 'local': OLD_PC}]},
                        {'ifname': 'wlan0', 'addr_info': [{'family': 'inet', 'scope': 'global', 'local': NEW_PC}]},
                        {'ifname': 'lo', 'addr_info': [{'family': 'inet', 'scope': 'host', 'local': '127.0.0.1'}]}]
            return [{'dev': 'eth0', 'dst': '192.168.7.0/24', 'scope': 'link'},
                    {'dev': 'wlan0', 'dst': '192.168.8.0/24', 'scope': 'link'},
                    {'dev': 'tun0', 'dst': '10.0.0.0/8', 'scope': 'link'}]
        with patch.object(network_discovery, '_ip_json', side_effect=ip_json):
            self.assertEqual(network_discovery.connected_networks(), NETWORKS)

    def test_advertised_hint_is_verified_before_fallback_and_wrong_cert_ignored(self):
        checks = []
        def verify(ip, pin, timeout=.6):
            checks.append(ip)
            if ip != NEW_TV:
                raise RuntimeError('wrong certificate')
        with patch.object(network_discovery, 'advertised_candidates', return_value=iter([NEW_TV])), \
             patch.object(network_discovery, 'neighbor_candidates', return_value=iter([])), \
             patch.object(network_discovery, 'fallback_candidates', side_effect=AssertionError('fallback should not run')), \
             patch.object(tv_network, 'verify_tv', side_effect=verify), \
             patch.object(tvctl, 'read_private', side_effect=AssertionError('no credentials')):
            self.assertEqual(network_discovery.find_paired_tv(OLD_TV, 'fixture-pin', NETWORKS), NEW_TV)
        self.assertEqual(checks, [OLD_TV, NEW_TV])

    def test_large_network_has_no_unbounded_fallback(self):
        networks = [('eth0', ipaddress.IPv4Address('10.0.0.5'), ipaddress.IPv4Network('10.0.0.0/16'))]
        self.assertEqual(list(network_discovery.fallback_candidates(networks)), [])
        self.assertLessEqual(len(list(network_discovery.fallback_candidates(NETWORKS))), 255)

    def test_pc_source_address_comes_from_route_to_verified_tv(self):
        sock = Mock()
        sock.__enter__ = Mock(return_value=sock)
        sock.__exit__ = Mock(return_value=False)
        sock.getsockname.return_value = (NEW_PC, 45000)
        with patch.object(tv_network.socket, 'socket', return_value=sock):
            self.assertEqual(tv_network.pc_address_for_tv(OLD_TV), NEW_PC)
        sock.connect.assert_called_once_with((OLD_TV, 7345))

    def test_installer_generates_recovery_unit_without_address_or_enablement(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(tvctl, 'ROOT', root), \
                 patch.object(tvctl, 'PRIVATE', root / '.private'), \
                 patch.object(sys, 'argv', ['install_services.py', '--bind', OLD_PC]), \
                 patch('builtins.print'):
                install_services.main()
            unit = (root / 'config/systemd/vizio-stremio-recovery.service').read_text()
            self.assertIn('service_entry.py" recovery', unit)
            self.assertNotIn('--bind', unit)
            self.assertIn('WantedBy=default.target', unit)

    def test_frontend_config_endpoint_returns_only_engine_address_history(self):
        with tempfile.TemporaryDirectory() as temp:
            private = Path(temp)
            with patch.object(tvctl, 'PRIVATE', private):
                tvctl.save_private('tv.json', {'ip': OLD_TV})
                tvctl.save_private('stremio-server-preparation.json', {
                    'frontend_origin': 'http://127.0.0.1:0',
                    'previous_pc_ips': [OLD_PC], 'secret_fixture': 'never-return',
                })
                servers = []
                def capture(address, handler):
                    server = ThreadingHTTPServer(address, handler)
                    servers.append(server)
                    return server
                with patch.object(sys, 'argv', ['serve_lab.py', '--bind', '127.0.0.1', '--port', '0']), \
                     patch.object(serve_lab, 'ThreadingHTTPServer', side_effect=capture):
                    thread = threading.Thread(target=serve_lab.main)
                    thread.start()
                    try:
                        for _ in range(100):
                            if servers:
                                break
                            time.sleep(.01)
                        self.assertTrue(servers)
                        url = f'http://127.0.0.1:{servers[0].server_port}/network-config'
                        with urllib.request.urlopen(url, timeout=2) as response:
                            data = json.load(response)
                        self.assertEqual(data, {'engine_url': 'http://127.0.0.1:11470',
                                                'previous_pc_ips': [OLD_PC]})
                    finally:
                        if servers:
                            servers[0].shutdown()
                        thread.join(3)


class TransactionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.private = self.root / 'private'
        self.private.mkdir()
        project = self.root / 'project'
        bundle = self.root / 'bundle'
        bundle.mkdir()
        original = ('http.createServer(app)), port = 11470; '
                    '"https://stremio.github.io" === req.headers.origin '
                    + engine_patches.ORIGINAL_DHT_MODULE)
        (bundle / 'server.js').write_bytes(original.encode())
        self.engine = self.private / 'stremio-server/server.js'
        self.engine.parent.mkdir()
        source = stremio_service.prepare_source(original, OLD_PC, 8099, OLD_TV)
        self.engine.write_bytes(source.encode())
        for folder in (project / 'config/systemd', self.root / '.config/systemd/user'):
            folder.mkdir(parents=True)
            for unit in UNITS:
                (folder / unit).write_bytes(f'ExecStart=/usr/bin/python3 service_entry.py --bind {OLD_PC}\n'.encode())
        self.tv = {'ip': OLD_TV, 'certificate_sha256': 'fixture-pin'}
        self.record = {'patched_sha256': hashlib.sha256(source.encode()).hexdigest(),
                       'allowed_ips': ['127.0.0.1', '::1', OLD_PC, OLD_TV],
                       'frontend_origin': f'http://{OLD_PC}:8099', 'other': 'preserved'}
        for object_, attribute, value in ((tvctl, 'PRIVATE', self.private), (tvctl, 'ROOT', project),
                                          (stremio_service, 'BUNDLE', bundle)):
            mock = patch.object(object_, attribute, value)
            mock.start(); self.addCleanup(mock.stop)
        home = patch.object(Path, 'home', return_value=self.root)
        home.start(); self.addCleanup(home.stop)
        tvctl.save_private('tv.json', self.tv)
        tvctl.save_private('credentials.json', {'auth_token': 'fixture-secret'})
        tvctl.save_private('stremio-server-preparation.json', self.record)

    def test_tv_pc_and_simultaneous_changes_are_consistent(self):
        for tv, pc in ((NEW_TV, OLD_PC), (OLD_TV, NEW_PC), (NEW_TV, NEW_PC)):
            with self.subTest(tv=tv, pc=pc):
                change = tv_network.CombinedChange(tv, pc, OLD_PC, UNITS)
                change.backup(); change.apply()
                record = tvctl.read_private('stremio-server-preparation.json')
                self.assertEqual(tvctl.read_private('tv.json')['ip'], tv)
                self.assertEqual(record['frontend_origin'], f'http://{pc}:8099')
                self.assertEqual(record['allowed_ips'], ['127.0.0.1', '::1', pc, tv])
                self.assertEqual(record['patched_sha256'], hashlib.sha256(self.engine.read_bytes()).hexdigest())
                self.assertEqual(record['other'], 'preserved')
                change.restore()
                self.assertEqual(tvctl.read_private('tv.json'), self.tv)
                self.assertEqual(tvctl.read_private('stremio-server-preparation.json'), self.record)

    def test_partial_write_rollback_restores_all_files(self):
        change = tv_network.CombinedChange(NEW_TV, NEW_PC, OLD_PC, UNITS)
        before = {path: path.read_bytes() for path in change.updated}
        change.backup()
        original = tv_network.write_source
        calls = 0
        def fail(path, data, mode=0o600):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise OSError('fixture write failure')
            original(path, data, mode)
        with patch.object(tv_network, 'write_source', side_effect=fail):
            with self.assertRaises(OSError):
                change.apply()
        change.restore()
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.assertTrue((change.directory / 'manifest.json').is_file())

    def test_service_start_failure_rolls_back_combined_change(self):
        change = tv_network.CombinedChange(NEW_TV, NEW_PC, OLD_PC, UNITS)
        before = {path: path.read_bytes() for path in change.updated}
        backend = tv_control_panel.Backend()
        backend.command = Mock()
        backend.healthy = Mock(return_value=True)
        failed = False
        def service(verb, *names, check=True):
            nonlocal failed
            if verb == 'start' and not failed:
                failed = True
                raise RuntimeError('fixture failed start')
            return subprocess.CompletedProcess([], 0, 'active', '')
        backend.service = Mock(side_effect=service)
        with self.assertRaisesRegex(RuntimeError, 'were restored'):
            backend.apply_address_change(change, reload_units=True)
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.assertFalse((self.private / 'network-recovery-pending.json').exists())
        self.assertEqual(backend.command.call_count, 2)

    def test_interrupted_transaction_restores_private_backup_before_discovery(self):
        change = tv_network.CombinedChange(NEW_TV, NEW_PC, OLD_PC, UNITS)
        before = {path: path.read_bytes() for path in change.updated}
        change.backup(('lab', 'engine'))
        change.apply()
        backend = Mock()
        self.assertTrue(tv_network.recover_pending(backend))
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.assertFalse((self.private / 'network-recovery-pending.json').exists())
        backend.service.assert_any_call('stop', 'watch', 'lab', 'engine')
        backend.service.assert_any_call('start', 'lab', 'engine')

    def test_named_backup_rolls_back_committed_address_change(self):
        change = tv_network.CombinedChange(NEW_TV, NEW_PC, OLD_PC, UNITS)
        before = {path: path.read_bytes() for path in change.updated}
        change.backup(('lab', 'engine')); change.apply(); change.commit()
        backend = Mock()
        tv_network.rollback_backup(change.directory.name, backend)
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.assertFalse((self.private / 'network-recovery-pending.json').exists())
        self.assertFalse(any(call.args[0] == 'start' for call in backend.service.call_args_list))

    def test_lock_serializes_competing_repairers(self):
        entered = []
        def work(label):
            with tv_network.repair_lock():
                entered.append((label, 'start'))
                time.sleep(.04)
                entered.append((label, 'end'))
        first = threading.Thread(target=work, args=('a',))
        second = threading.Thread(target=work, args=('b',))
        first.start(); second.start(); first.join(3); second.join(3)
        self.assertFalse(first.is_alive() or second.is_alive())
        self.assertIn(entered, [[('a', 'start'), ('a', 'end'), ('b', 'start'), ('b', 'end')],
                                [('b', 'start'), ('b', 'end'), ('a', 'start'), ('a', 'end')]])

    def test_boot_unavailable_offline_and_disabled_do_not_mutate(self):
        backend = Mock()
        with patch.object(network_discovery, 'connected_networks', return_value=[]):
            self.assertFalse(network_recovery.run_once(backend))
        self.assertEqual(tvctl.read_private(network_recovery.STATUS)['state'], 'waiting for network')
        with patch.object(network_discovery, 'connected_networks', return_value=NETWORKS), \
             patch.object(network_discovery, 'find_paired_tv', return_value=None):
            self.assertFalse(network_recovery.run_once(backend))
        self.assertEqual(tvctl.read_private(network_recovery.STATUS)['state'], 'looking for paired TV')
        backend.assert_not_called()

    def test_disabled_boot_does_not_start_stopped_services(self):
        backend = Mock()
        backend.bind.return_value = OLD_PC
        backend.boot_enabled.return_value = False
        backend.healthy.return_value = False
        with patch.object(network_discovery, 'connected_networks', return_value=NETWORKS), \
             patch.object(network_discovery, 'find_paired_tv', return_value=NEW_TV), \
             patch.object(tv_network, 'pc_address_for_tv', return_value=OLD_PC), \
             patch.object(tv_network, 'verify_tv'):
            self.assertFalse(network_recovery.run_once(backend))
        backend.apply_address_change.assert_called_once()
        self.assertFalse(any(c.args[0] == 'start' for c in backend.service.call_args_list))
        self.assertEqual(tvctl.read_private('credentials.json')['auth_token'], 'fixture-secret')

    def test_verified_unchanged_setup_keeps_healthy_services_running(self):
        backend = Mock()
        backend.bind.return_value = OLD_PC
        backend.boot_enabled.return_value = True
        backend.healthy.return_value = True
        backend.service.return_value = subprocess.CompletedProcess([], 0, 'active', '')
        with patch.object(network_discovery, 'connected_networks', return_value=NETWORKS), \
             patch.object(network_discovery, 'find_paired_tv', return_value=OLD_TV), \
             patch.object(tv_network, 'pc_address_for_tv', return_value=OLD_PC):
            self.assertTrue(network_recovery.run_once(backend))
        backend.apply_address_change.assert_not_called()
        self.assertFalse(any(c.args[0] in ('start', 'stop', 'restart') for c in backend.service.call_args_list))
        self.assertEqual(tvctl.read_private(network_recovery.STATUS)['state'], 'ready')

    def test_enabled_boot_starts_hosts_after_network_arrives(self):
        backend = Mock()
        backend.bind.return_value = OLD_PC
        backend.boot_enabled.return_value = True
        backend.healthy.return_value = True
        def service(verb, name, *others, check=True):
            output = 'inactive' if verb == 'is-active' else 'disabled'
            return subprocess.CompletedProcess([], 0, output, '')
        backend.service.side_effect = service
        with patch.object(network_discovery, 'connected_networks', return_value=NETWORKS), \
             patch.object(network_discovery, 'find_paired_tv', return_value=OLD_TV), \
             patch.object(tv_network, 'pc_address_for_tv', return_value=OLD_PC):
            self.assertTrue(network_recovery.run_once(backend))
        backend.service.assert_any_call('start', 'lab', 'engine')
        self.assertFalse(any(c.args == ('start', 'watch') for c in backend.service.call_args_list))

    def test_certificate_recheck_blocks_reassigned_candidate(self):
        backend = Mock()
        backend.bind.return_value = OLD_PC
        with patch.object(network_discovery, 'connected_networks', return_value=NETWORKS), \
             patch.object(network_discovery, 'find_paired_tv', return_value=NEW_TV), \
             patch.object(tv_network, 'pc_address_for_tv', return_value=OLD_PC), \
             patch.object(tv_network, 'verify_tv', side_effect=RuntimeError('wrong certificate')):
            self.assertFalse(network_recovery.run_once(backend))
        backend.apply_address_change.assert_not_called()
        self.assertEqual(tvctl.read_private('tv.json'), self.tv)

    def test_worker_plans_one_combined_repair_for_both_changed_addresses(self):
        backend = Mock()
        backend.bind.return_value = OLD_PC
        backend.boot_enabled.return_value = False
        backend.healthy.return_value = True
        with patch.object(network_discovery, 'connected_networks', return_value=NETWORKS), \
             patch.object(network_discovery, 'find_paired_tv', return_value=NEW_TV), \
             patch.object(tv_network, 'pc_address_for_tv', return_value=NEW_PC), \
             patch.object(tv_network, 'verify_tv'):
            self.assertTrue(network_recovery.run_once(backend))
        change = backend.apply_address_change.call_args.args[0]
        self.assertIsInstance(change, tv_network.CombinedChange)
        self.assertTrue(change.pc_changed and change.tv_changed)
        self.assertTrue(backend.apply_address_change.call_args.kwargs['reload_units'])

    def test_stop_and_disable_boot_preserve_intent(self):
        backend = tv_control_panel.Backend()
        backend.service = Mock(return_value=subprocess.CompletedProcess([], 0, 'enabled', ''))
        backend.stop()
        self.assertEqual([call.args for call in backend.service.call_args_list],
                         [('stop', 'recovery'), ('stop', 'watch', 'lab', 'engine')])
        backend.service.reset_mock()
        with patch.object(tv_control_panel.home_navigation, 'watchfree_enabled', return_value=False):
            backend.boot(False)
        self.assertIn(('disable', 'recovery', 'lab', 'engine'),
                      [call.args for call in backend.service.call_args_list])
        self.assertFalse(any(call.args[0] == 'start' for call in backend.service.call_args_list))


if __name__ == '__main__':
    unittest.main()
