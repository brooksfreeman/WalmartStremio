#!/usr/bin/env python3
"""Background recovery for an existing certificate-pinned TV installation.

No TV navigation, power command, pairing, or active network reconfiguration.
"""
import argparse
import datetime
import subprocess
import time

import network_discovery
import tv_network
import tvctl
from tv_control_panel import Backend


STATUS = 'network-recovery-status.json'


def report(state, detail):
    tvctl.save_private(STATUS, {
        'state': state, 'detail': detail,
        'updated_utc': datetime.datetime.now(datetime.timezone.utc).isoformat(),
    })


def run_once(backend=None):
    backend = backend or Backend()
    try:
        with tv_network.repair_lock():
            tv_network.recover_pending(backend)
    except (OSError, ValueError, KeyError, RuntimeError):
        report('needs attention', 'An interrupted repair could not be restored from its private backup.')
        return False
    try:
        networks = network_discovery.connected_networks()
    except (OSError, ValueError, subprocess.SubprocessError):
        networks = []
    if not networks:
        report('waiting for network', 'No directly connected IPv4 network is ready.')
        return False
    try:
        saved = tvctl.read_private('tv.json')
        if not (tvctl.PRIVATE / 'credentials.json').is_file():
            raise RuntimeError('The TV has not been paired.')
    except (OSError, ValueError, KeyError, RuntimeError):
        report('needs attention', 'TV pairing state is unavailable; recovery did not change it.')
        return False
    report('looking for paired TV', 'Checking the saved certificate on local networks.')
    found = network_discovery.find_paired_tv(saved['ip'], saved['certificate_sha256'], networks)
    if not found:
        report('looking for paired TV', 'The paired TV is offline or was not found on a bounded local search.')
        return False
    try:
        pc = tv_network.pc_address_for_tv(found)
        with tv_network.repair_lock():
            # The desktop may have repaired the address during discovery.
            latest = tvctl.read_private('tv.json')
            if latest['certificate_sha256'] != saved['certificate_sha256']:
                raise RuntimeError('The saved TV identity changed during discovery.')
            if latest['ip'] != saved['ip']:
                report('looking for paired TV', 'The saved address changed; checking it again next pass.')
                return False
            old_pc = backend.bind()
            if found != latest['ip'] or pc != old_pc:
                # The IP may have been reassigned since the discovery socket closed.
                tv_network.verify_tv(found, latest['certificate_sha256'])
                change = tv_network.CombinedChange(found, pc, old_pc, ('vizio-stremio-lab.service',
                    'vizio-stremio-engine.service', 'vizio-stremio-watch.service'))
                backend.apply_address_change(change, reload_units=change.pc_changed)
            if backend.boot_enabled():
                active = [backend.service('is-active', n, check=False).stdout.strip() == 'active'
                          for n in ('lab', 'engine')]
                if not all(active):
                    backend.service('start', 'lab', 'engine')
                    if backend.service('is-enabled', 'watch', check=False).stdout.strip() == 'enabled':
                        backend.service('start', 'watch')
            ready = backend.healthy(8099, '/health') and backend.healthy(11470, '/settings')
        if ready:
            report('ready', 'Paired TV verified; frontend and streaming engine responded. TV display is unverified.')
        else:
            report('waiting for network', 'Paired TV verified; hosting endpoints are not ready yet.')
        return ready
    except (OSError, ValueError, KeyError, RuntimeError) as exc:
        report('needs attention', f'Automatic address repair could not finish ({type(exc).__name__}). Private backups remain available.')
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--rollback', metavar='BACKUP_NAME')
    args = parser.parse_args()
    if args.rollback:
        if args.once:
            parser.error('--rollback and --once cannot be combined')
        tv_network.rollback_backup(args.rollback, Backend())
        print('Named private address backup restored. Recovery service remains under your control.')
        return
    delay = 5
    while True:
        ready = run_once()
        if args.once:
            return
        time.sleep(30 if ready else delay)
        delay = 5 if ready else min(30, delay * 2)


if __name__ == '__main__':
    main()
