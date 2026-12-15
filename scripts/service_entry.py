#!/usr/bin/env python3
"""User-service entry point: component output stays in private local logs."""
import argparse
import ipaddress
import os
import sys

import tvctl
from bounded_logs import run_logged


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component', choices=['lab', 'engine', 'watch', 'recovery'])
    parser.add_argument('--bind')
    args = parser.parse_args()
    if args.component != 'recovery' and not args.bind:
        parser.error('This component requires --bind')
    bind = str(ipaddress.IPv4Address(args.bind)) if args.bind else None
    os.umask(0o077)
    logs = tvctl.PRIVATE / 'service-logs'
    logs.mkdir(mode=0o700, exist_ok=True)
    commands = {
        'lab': ['serve_lab.py', '--bind', bind],
        'engine': ['stremio_service.py', 'run'],
        'watch': ['watch_power.py', '--bind', bind],
        'recovery': ['network_recovery.py'],
    }
    command = commands[args.component]
    argv = [sys.executable, '-u', str(tvctl.ROOT / 'scripts' / command[0]), *command[1:]]
    raise SystemExit(run_logged(argv, logs / (args.component + '.log'), tvctl.ROOT))


if __name__ == '__main__':
    main()
