"""Warm the local engine's disk cache, streaming only progress to the TV.

No arbitrary URL, tracker, filename or credential is accepted. The caller must
already have resolved the torrent/file through the normal Stremio player.
"""
import http.client
import json
import math
import os
import re
import shutil
import threading
import time

import tvctl

MIB = 1024 ** 2
MIN_BYTES = 32 * MIB
UNKNOWN_DURATION_BYTES = 256 * MIB
MAX_BYTES = 1024 * MIB
RESERVE_BYTES = 5 * 1024 ** 3
MAX_WAIT = 600
LOCK = threading.Lock()


class Disconnected(Exception):
    """The page closed or skipped; never retry the local source for that page."""


def validate(value):
    if not isinstance(value, dict) or set(value) != {'infoHash', 'fileIdx', 'timeMs', 'durationSeconds'}:
        raise ValueError('Invalid preload request')
    if not isinstance(value['infoHash'], str) or not re.fullmatch(r'[a-fA-F0-9]{40}', value['infoHash']):
        raise ValueError('Invalid torrent')
    if type(value['fileIdx']) is not int or not 0 <= value['fileIdx'] <= 100000:
        raise ValueError('Invalid file index')
    for key in ('timeMs', 'durationSeconds'):
        number = value[key]
        if type(number) not in (int, float) or not math.isfinite(number) or not 0 <= number <= 10 ** 10:
            raise ValueError('Invalid playback timing')
    return value


def window(length, time_ms, duration):
    """Approximate five minutes by average bitrate, bounded to 32 MiB–1 GiB.

Resume positions use a one-minute lead-in. This is a source-byte estimate,
not a claim that a VBR container has five exact minutes buffered at that offset.
"""
    start = 0
    wanted = UNKNOWN_DURATION_BYTES
    if duration > 0:
        position = min(time_ms / 1000, max(0, duration - 1))
        start = math.floor(length * max(0, position - 60) / duration)
        wanted = max(MIN_BYTES, math.ceil(length * (min(300, duration - position) + min(60, position)) / duration))
    # Starting playback does not need the very end of a short video. Avoid
    # making startup depend on EOF: the pinned engine can stall a final-piece
    # HTTP read even after the fixture's verified file is fully on disk.
    return start, min(max(1, (length - start) * 4 // 5), wanted, MAX_BYTES)


def connection():
    # Never follow redirects or allow the client to select a host/port.
    return http.client.HTTPConnection('127.0.0.1', 11470, timeout=5)


def preload(value, emit):
    """Emit NDJSON-safe progress; stop within one read timeout on cancellation.

Only one warm-up may run at a time. Local reads use small chunks, not a second
video copy. Socket errors/timeouts retry from the last byte actually read.
"""
    validate(value)
    if not LOCK.acquire(blocking=False):
        emit({'state': 'unavailable', 'reason': 'busy'})
        return
    source = None
    try:
        path = '/' + value['infoHash'].lower() + '/' + str(value['fileIdx'])
        source = connection()
        source.request('GET', path + '/stats.json')
        response = source.getresponse()
        if response.status != 200:
            raise ValueError('Engine statistics unavailable')
        raw = response.read(1024 * 1024 + 1)
        if len(raw) > 1024 * 1024:
            raise ValueError('Engine statistics too large')
        stats = json.loads(raw)
        length = stats.get('streamLen') if isinstance(stats, dict) else None
        if type(length) is not int or length <= 0:
            raise ValueError('File not resolved')
        source.close()
        source = None
        start, target = window(length, value['timeMs'], value['durationSeconds'])
        # Reserve remaining uncached bytes plus headroom. Verified pieces
        # already on disk must not make a cached large file skip its warm-up.
        options = stats.get('opts')
        cache_path = options.get('path') if isinstance(options, dict) else None
        disk = cache_path if isinstance(cache_path, str) and os.path.isabs(cache_path) else tvctl.PRIVATE
        progress = stats.get('streamProgress', 0)
        if type(progress) not in (int, float) or not math.isfinite(progress) or not 0 <= progress <= 1:
            progress = 0
        remaining = math.ceil(length * (1 - progress))
        if shutil.disk_usage(disk).free < remaining + RESERVE_BYTES:
            emit({'state': 'unavailable', 'reason': 'disk-space'})
            return
        done = 0
        deadline = time.monotonic() + MAX_WAIT
        emit({'state': 'loading', 'loaded': done, 'target': target})
        while done < target and time.monotonic() < deadline:
            try:
                source = connection()
                # An open-ended range retains Stremio's whole-file selection;
                # close the reader once the bounded startup target is reached.
                offset = start + done
                source.request('GET', path, headers={'Range': f'bytes={offset}-'})
                response = source.getresponse()
                expected = f'bytes {offset}-{length - 1}/{length}'
                if response.status != 206 or response.getheader('Content-Range') != expected:
                    raise ValueError('Unexpected engine byte range')
                last_report = time.monotonic()
                while done < target and time.monotonic() < deadline:
                    chunk = response.read1(min(256 * 1024, target - done))
                    if not chunk:
                        raise OSError('Early end of source')
                    done += len(chunk)
                    if time.monotonic() - last_report >= .5 or done == target:
                        emit({'state': 'loading', 'loaded': done, 'target': target})
                        last_report = time.monotonic()
            except (OSError, http.client.HTTPException):
                emit({'state': 'waiting', 'loaded': done, 'target': target})
                time.sleep(.25)
            finally:
                if source is not None:
                    source.close()
                    source = None
        emit({'state': 'ready' if done >= target else 'timeout', 'loaded': done, 'target': target})
    except (ValueError, OSError, http.client.HTTPException):
        # No engine error text, hashes or filenames leave this endpoint.
        emit({'state': 'unavailable', 'reason': 'engine'})
    finally:
        if source is not None:
            source.close()
        LOCK.release()
