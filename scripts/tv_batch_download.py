"""Submit a TV season or series request to the local DownloadLocal queue."""
import json
from pathlib import Path
import re
import socket


def submit(data):
    if (set(data) not in ({'id'}, {'id', 'season'})
            or not isinstance(data.get('id'), str) or not re.fullmatch(r'tt[0-9]{1,16}', data['id'])
            or ('season' in data and (type(data['season']) is not int or data['season'] < 1))):
        return 400, {'error': 'Choose a regular season or an entire series.'}
    try:
        with socket.socket(socket.AF_UNIX) as conn:
            conn.settimeout(22)
            conn.connect(str(Path.home() / '.local/share/stremio-downloadlocal/archive.sock'))
            conn.sendall((json.dumps({'op': 'batch', **data}) + '\n').encode())
            with conn.makefile('rb') as stream:
                reply = stream.read(4096).decode()
        if reply.startswith('error: no episodes') or reply.startswith('error: Unknown series'):
            return 404, {'error': 'DownloadLocal found no episodes for this selection.'}
        result = json.loads(reply)
        keys = ('queued', 'pending', 'downloading', 'complete', 'unreleased')
        if any(type(result[k]) is not int or result[k] < 0 for k in keys):
            raise ValueError()
        return 200, {k: result[k] for k in keys}
    except (OSError, ValueError, KeyError, TypeError):
        return 503, {'error': 'Could not confirm the download queue. Try again.'}
