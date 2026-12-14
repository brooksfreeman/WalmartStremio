"""Keep one private guest add-on collection per paired television."""
import hashlib
import secrets
import threading

import addon_manager
import tvctl
import tv_network

_lock = threading.Lock()


def url_key(addon):
    return hashlib.sha256(addon['transportUrl'].encode()).hexdigest()


def synchronize(data, origin):
    rows = data.get('addons')
    marker = data.get('revision')
    if (set(data) != {'addons', 'revision'} or not isinstance(rows, list) or len(rows) > 100
            or (marker is not None and not isinstance(marker, str))):
        raise ValueError('Invalid add-on snapshot')
    rows = [{k: row[k] for k in ('transportUrl', 'manifest', 'flags') if k in row}
            for row in map(addon_manager.validate_descriptor, rows)]
    current = {url_key(a): a for a in rows}
    if len(current) != len(rows):
        raise ValueError('Duplicate add-on descriptor')

    tv = tvctl.read_private('tv.json')
    tv_network.verify_tv(tv['ip'], tv['certificate_sha256'])
    name = 'addon-sync-' + hashlib.sha256(tv['certificate_sha256'].encode()).hexdigest() + '.json'
    with _lock:
        try:
            saved = tvctl.read_private(name)
        except FileNotFoundError:
            saved = {'revision': None, 'origin': None, 'retired': [],
                     'addons': addon_manager.cached_addons()}
        previous = {url_key(a): a for a in saved['addons']}
        retired = set(saved['retired'])
        trusted = marker and marker == saved['revision'] and origin == saved['origin']
        if not trusted:
            install = [a for key, a in previous.items() if key not in current]
            remove = [a for key, a in current.items() if key in retired and not a.get('flags', {}).get('protected')]
            if install or remove:
                # A new browser origin must restore before it can replace the backup.
                return {'install': install, 'remove': remove}
        if trusted:
            retired.update(previous.keys() - current.keys())
        retired.difference_update(current)
        if not trusted or saved['addons'] != rows:
            saved = {'revision': secrets.token_hex(16), 'origin': origin,
                     'addons': rows, 'retired': sorted(retired)}
            tvctl.save_private(name, saved)
        return {'revision': saved['revision']}
