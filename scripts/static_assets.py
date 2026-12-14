"""Build-time compression and bounded-memory static file responses."""
import gzip
import hashlib
import json
import mimetypes
import os
from pathlib import Path
import re
import shutil
import tempfile

COMPRESSIBLE = {'.js', '.css', '.wasm', '.svg', '.json', '.html'}


def signature(stat):
    # Preserved by ordinary artifact copying, unlike inode/ctime.
    return {'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns}


def compress_build(build):
    """Generate sidecars off the request path; bind them to the source version."""
    count = raw_bytes = compressed_bytes = 0
    for asset in sorted(Path(build).rglob('*')):
        if not asset.is_file() or asset.suffix not in COMPRESSIBLE or asset.name.endswith('.gz.meta.json'):
            continue
        destination = Path(str(asset) + '.gz')
        metadata = Path(str(destination) + '.meta.json')
        before = asset.stat()
        fd, name = tempfile.mkstemp(prefix=destination.name + '.', suffix='.tmp', dir=asset.parent)
        temporary = Path(name)
        try:
            with os.fdopen(fd, 'wb') as output, asset.open('rb') as source:
                with gzip.GzipFile(filename='', mode='wb', fileobj=output, mtime=0, compresslevel=6) as compressed:
                    shutil.copyfileobj(source, compressed, 128 * 1024)
            after = asset.stat()
            if (before.st_ino, before.st_ctime_ns, signature(before)) != (after.st_ino, after.st_ctime_ns, signature(after)):
                raise RuntimeError('Static source changed during compression')
            if temporary.stat().st_size >= after.st_size:
                destination.unlink(missing_ok=True)
                metadata.unlink(missing_ok=True)
                continue
            with temporary.open('rb') as encoded:
                digest = hashlib.file_digest(encoded, 'sha256').hexdigest()
            os.replace(temporary, destination)
            record = {'source': signature(after), 'gzip': signature(destination.stat()), 'sha256': digest}
            meta_fd, meta_name = tempfile.mkstemp(prefix=metadata.name + '.', suffix='.tmp', dir=asset.parent)
            try:
                with os.fdopen(meta_fd, 'w') as output:
                    json.dump(record, output)
                os.replace(meta_name, metadata)
            finally:
                Path(meta_name).unlink(missing_ok=True)
            count += 1
            raw_bytes += after.st_size
            compressed_bytes += destination.stat().st_size
        finally:
            temporary.unlink(missing_ok=True)
    return {'files': count, 'original_bytes': raw_bytes, 'gzip_bytes': compressed_bytes}


def compressed_record(asset, source_stat):
    """Fail open to the original file if a build is partial or being replaced."""
    compressed = Path(str(asset) + '.gz')
    try:
        with Path(str(compressed) + '.meta.json').open() as metadata:
            record = json.loads(metadata.read(2048))
        if (isinstance(record, dict) and record.get('source') == signature(source_stat)
                and record.get('gzip') == signature(compressed.stat())
                and isinstance(record.get('sha256'), str)
                and re.fullmatch(r'[a-f0-9]{64}', record['sha256'])):
            return record
    except (OSError, ValueError):
        pass
    return None


def accepts_gzip(header):
    for part in header.lower().split(','):
        fields = part.strip().split(';')
        if fields[0] == 'gzip':
            try:
                return all(float(field.strip()[2:]) > 0 for field in fields[1:] if field.strip().startswith('q='))
            except ValueError:
                return False
    return False


def serve(handler, asset):
    """ETag revalidation for stable names, long caching only for hashed assets."""
    source_stat = asset.stat()
    compressed = Path(str(asset) + '.gz')
    encoding = None
    record = compressed_record(asset, source_stat) if accepts_gzip(handler.headers.get('Accept-Encoding', '')) else None
    stream = None
    if record:
        candidate = None
        try:
            candidate = compressed.open('rb')
            if signature(os.fstat(candidate.fileno())) == record['gzip']:
                stream, encoding = candidate, 'gzip'
            else:
                candidate.close()
        except OSError:
            if candidate is not None:
                candidate.close()
    with (stream if stream is not None else asset.open('rb')) as stream:
        stat = os.fstat(stream.fileno())
        identity = record['sha256'] if encoding else f'{stat.st_ino:x}-{stat.st_ctime_ns:x}-{stat.st_mtime_ns:x}-{stat.st_size:x}'
        etag = f'W/"{identity}-{encoding or "identity"}"'
        cached = re.search(r'\.[0-9a-f]{8,}\.', asset.name) and asset.suffix != '.html'
        cache = 'private, max-age=31536000, immutable' if cached else 'private, no-cache'
        matches = [value.strip() for value in handler.headers.get('If-None-Match', '').split(',')]
        unchanged = etag in matches or '*' in matches
        handler.send_response(304 if unchanged else 200)
        handler.send_header('ETag', etag)
        handler.send_header('Cache-Control', cache)
        handler.send_header('Vary', 'Accept-Encoding')
        handler.send_header('X-Content-Type-Options', 'nosniff')
        handler.send_header('Referrer-Policy', 'no-referrer')
        handler.send_header('Content-Security-Policy', "default-src 'self'; connect-src 'self' http: https: blob:; img-src 'self' http: https: data: blob:; media-src 'self' http: https: blob:; worker-src 'self' blob:; font-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self' 'wasm-unsafe-eval'; frame-ancestors 'none'; base-uri 'self'")
        if not unchanged:
            handler.send_header('Content-Type', 'application/wasm' if asset.suffix == '.wasm' else mimetypes.guess_type(asset)[0] or 'application/octet-stream')
            handler.send_header('Content-Length', str(stat.st_size))
            if encoding:
                handler.send_header('Content-Encoding', encoding)
        handler.end_headers()
        if not unchanged:
            shutil.copyfileobj(stream, handler.wfile, 128 * 1024)
