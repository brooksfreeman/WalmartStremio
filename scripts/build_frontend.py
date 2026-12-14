#!/usr/bin/env python3
"""Prepare, build and precompress the frontend in this checkout only."""
import json
from pathlib import Path
import subprocess
import sys

from static_assets import compress_build

ROOT = Path(__file__).resolve().parents[1]


def main():
    subprocess.run([sys.executable, str(ROOT / 'scripts/prepare_stremio_tv.py')], check=True)
    source = ROOT / '.private/stremio-tv-src'
    subprocess.run(['npx', '--yes', 'pnpm@11.8.0', 'run', 'build'], cwd=source, check=True)
    print(json.dumps(compress_build(source / 'build')))


if __name__ == '__main__':
    main()
