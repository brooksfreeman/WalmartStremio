"""Private, origin-aware backup of non-account guest playback preferences."""
import hashlib
import re
import secrets
import threading

import tv_network
import tvctl


_lock = threading.Lock()
FIELDS = frozenset({
    'interfaceLanguage', 'subtitlesLanguage', 'audioLanguage', 'subtitlesSize', 'subtitlesOffset',
    'subtitlesTextColor', 'subtitlesBackgroundColor', 'subtitlesOutlineColor',
    'assSubtitlesStyling', 'surroundSound', 'bingeWatching',
    'seekTimeDuration', 'seekShortTimeDuration', 'nextVideoNotificationDuration',
})
LANGUAGES = frozenset({'interfaceLanguage', 'subtitlesLanguage', 'audioLanguage'})
COLORS = frozenset({'subtitlesTextColor', 'subtitlesBackgroundColor', 'subtitlesOutlineColor'})
BOOLEANS = frozenset({'assSubtitlesStyling', 'surroundSound', 'bingeWatching'})
DURATIONS = frozenset({'seekTimeDuration', 'seekShortTimeDuration', 'nextVideoNotificationDuration'})


def validate(settings):
    if not isinstance(settings, dict) or not settings or set(settings) - FIELDS:
        raise ValueError('Invalid guest settings')
    clean = {}
    for key, value in settings.items():
        if key in LANGUAGES:
            if value is not None and (not isinstance(value, str) or
                                      not re.fullmatch(r'[A-Za-z0-9_-]{2,24}', value)):
                raise ValueError('Invalid language preference')
        elif key in COLORS:
            if not isinstance(value, str) or not re.fullmatch(r'#[0-9a-fA-F]{6,8}', value):
                raise ValueError('Invalid color preference')
        elif key in BOOLEANS:
            if type(value) is not bool:
                raise ValueError('Invalid playback toggle')
        elif type(value) is not int or not 0 <= value <= (300 if key == 'subtitlesSize' else
                                                          100 if key == 'subtitlesOffset' else 120000):
            raise ValueError('Invalid playback number')
        clean[key] = value
    return clean


def synchronize(data, origin):
    if not isinstance(data, dict) or set(data) != {'settings', 'revision'}:
        raise ValueError('Invalid guest settings request')
    marker = data['revision']
    if marker is not None and (not isinstance(marker, str) or len(marker) > 64):
        raise ValueError('Invalid guest settings revision')
    current = validate(data['settings'])
    tv = tvctl.read_private('tv.json')
    tv_network.verify_tv(tv['ip'], tv['certificate_sha256'])
    name = 'guest-settings-' + hashlib.sha256(tv['certificate_sha256'].encode()).hexdigest() + '.json'
    with _lock:
        try:
            saved = tvctl.read_private(name)
        except FileNotFoundError:
            saved = None
        if saved is not None:
            trusted = marker == saved['revision'] and origin == saved['origin']
            if not trusted and current != saved['settings']:
                return {'restore': saved['settings']}
        else:
            trusted = False
        if saved is None or not trusted or current != saved['settings']:
            saved = {'revision': secrets.token_hex(16), 'origin': origin, 'settings': current}
            tvctl.save_private(name, saved)
        return {'revision': saved['revision']}
