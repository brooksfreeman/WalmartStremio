"""Local archive inventory, idle transfers and verified eviction for DownloadLocal."""
import configparser
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

BASE = Path.home() / '.local/share/stremio-downloadlocal'
ROOT = Path.home() / 'Videos/Stremio Downloads'
REMOTE = 'archive:Stremio Downloads'
RCLONE = BASE / 'runtime/usr/bin/rclone'
CONF = BASE / 'drive.conf'
DAY = 86400
RESERVE = 20 * 1024**3
ID = re.compile(r'tt\d+(?::\d+:\d+)?')
START = time.time()


@contextlib.contextmanager
def database():
    BASE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with contextlib.closing(sqlite3.connect(BASE / 'library.sqlite', timeout=10)) as db:
        db.row_factory = sqlite3.Row
        db.executescript("""
        CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY, record TEXT, assets TEXT, restored REAL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS unavailable(id TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS watches(id TEXT PRIMARY KEY, at REAL);
        CREATE TABLE IF NOT EXISTS flags(k TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE IF NOT EXISTS jobs(seq INTEGER PRIMARY KEY, op TEXT, ids TEXT);
        """)
        with db:
            yield db


def flag(k, value):
    with database() as db:
        db.execute('REPLACE INTO flags VALUES(?,?)', (k, str(value)))


def heartbeat(item):
    if not isinstance(item, str) or (item and not ID.fullmatch(item)):
        raise ValueError('Invalid media identifier')
    now = time.time()
    with database() as db:
        db.execute("REPLACE INTO flags VALUES('activity',?)", (str(now),))
        if item:
            db.execute('REPLACE INTO watches VALUES(?,?)', (item.split(':')[0], now))


def configured():
    config = configparser.RawConfigParser()
    config.read(CONF)
    return bool(config.get('archive', 'token', fallback='').strip())


_next_socket_check = 0.0
_engine_seen = 0.0


def idle():
    # Include clients that opened the player before its watch heartbeat was installed.
    global _next_socket_check, _engine_seen
    now = time.time()
    if time.monotonic() >= _next_socket_check:
        _next_socket_check = time.monotonic() + 3
        active = subprocess.run(['ss','-Hnt4','state','established','( sport = :11470 )'],
                                capture_output=True,text=True,timeout=3,check=True).stdout
        for line in active.splitlines():
            local, peer = (v.rsplit(':',1)[0] for v in line.split()[-2:])
            if peer != local and not peer.startswith('127.'):
                _engine_seen = now
                break
    with database() as db:
        row = db.execute("SELECT value FROM flags WHERE k='activity'").fetchone()
    return time.time() - max(START, _engine_seen, float(row[0]) if row else 0) >= 600


def records():
    f = BASE / 'data/state.json'
    return json.loads(f.read_text()) if f.exists() else {}


def media_path(rec, name):
    if not name or Path(name).is_absolute() or '..' in Path(name).parts:
        raise ValueError('Invalid download filename')
    path = Path(rec['savePath']) / name
    if path.resolve() != path or not path.is_relative_to(ROOT) or path == ROOT:
        raise ValueError('Invalid download location')
    return path


def files(rec):
    return [media_path(rec, n) for n in dict.fromkeys([rec['fileName'], *[s['name'] for s in rec.get('subFiles') or []]])]


def signature(p):
    s = p.stat()
    return [str(s.st_size), str(s.st_mtime_ns)]


def md5(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'md5').hexdigest()


class Busy(Exception):
    pass


def remote(*args, background=False):
    cmd = [str(RCLONE), '--config', str(CONF), '--retries', '2', '--contimeout', '15s', '--timeout', '1m', *map(str, args)]
    with tempfile.TemporaryFile() as out, subprocess.Popen(cmd, stdout=out, stderr=subprocess.DEVNULL) as proc:
        try:
            while proc.poll() is None:
                if background and not idle():
                    raise Busy()
                time.sleep(.4)
            if proc.returncode:
                raise RuntimeError('Drive operation failed. Check the connection and available storage.')
            out.seek(0)
            return out.read()
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    proc.kill()


def verify(asset, background=False):
    obj = json.loads(remote('lsjson', '--stat', '--hash-type', 'MD5', asset['remote'], background=background))
    if obj.get('Hashes', {}).get('md5', '').lower() != asset['md5'] or obj['Size'] != int(asset['sig'][0]):
        raise RuntimeError('Drive checksum verification failed.')


def backup(rec):
    item = rec['id']
    paths = files(rec)
    if paths[0].stat().st_size != rec['fileSize']:
        raise RuntimeError('Waiting for the completed file size.')
    with database() as db:
        old = db.execute('SELECT assets,record FROM items WHERE id=? AND id NOT IN (SELECT id FROM unavailable)', (item,)).fetchone()
    if old and json.loads(old['record']).get('infoHash') == rec['infoHash']:
        prior = json.loads(old['assets'])
        if len(prior) == len(paths) and all(a['sig'] == signature(p) and a['name'] == str(p.relative_to(ROOT)) for a,p in zip(prior,paths)):
            return
    addon('check',rec,{})
    assets = []
    for p in paths:
        sig = signature(p)
        digest = md5(p)
        target = f"{REMOTE}/{item.replace(':','-')}/{digest}/{p.name}"
        a = dict(name=str(p.relative_to(ROOT)), sig=sig, md5=digest, remote=target)
        remote('copyto', '--checksum', p, target, background=True)
        verify(a, True)
        if signature(p) != sig:
            raise RuntimeError('File changed during upload.')
        assets.append(a)
    with tempfile.NamedTemporaryFile(mode='w', dir=BASE) as manifest:
        json.dump(dict(record=rec, assets=assets), manifest)
        manifest.flush()
        remote('copyto', '--checksum', manifest.name, f"{REMOTE}/{item.replace(':','-')}/library.json", background=True)
    with database() as db:
        db.execute('INSERT INTO items(id,record,assets) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET record=excluded.record,assets=excluded.assets',
                   (item,json.dumps(rec),json.dumps(assets)))
        db.execute('DELETE FROM unavailable WHERE id=?',(item,))


def inventory():
    current = records()
    with database() as db:
        archived = {r['id']:r for r in db.execute('SELECT * FROM items')}
        missing = {r[0] for r in db.execute('SELECT id FROM unavailable')}
        watched = dict(db.execute('SELECT id,at FROM watches'))
    rows = []
    for item in sorted(current.keys() | archived.keys()):
        if not ID.fullmatch(item):
            continue
        saved = archived.get(item)
        rec = current.get(item) or json.loads(saved['record'])
        local = rec.get('status') == 'complete' and bool(rec.get('fileName')) and files(rec)[0].is_file()
        cloud = bool(saved) and item not in missing
        if not local and not cloud:
            continue
        g = item.split(':')[0]
        baseline = (rec.get('completedAt') or rec.get('createdAt') or 1000*time.time())/1000
        age_from = max(baseline, watched.get(g,0), saved['restored'] if saved else 0)
        rows.append(dict(id=item, group=g, rec=rec, local=local, cloud=cloud, since=age_from))
    return rows


def addon(op, rec, stamps):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(55)
        s.connect(str(BASE/'archive.sock'))
        s.sendall((json.dumps(dict(op=op,record=rec,files=stamps))+'\n').encode())
        reply = s.makefile('rb').read().decode()
        if reply != 'ok':
            raise RuntimeError(reply or 'DownloadLocal did not confirm the operation.')


def archived(item):
    with database() as db:
        r = db.execute('SELECT * FROM items WHERE id=?',(item,)).fetchone()
    if not r:
        raise RuntimeError('No verified backup exists.')
    return json.loads(r['record']), json.loads(r['assets'])


def release(row, allow_unbacked=False, automatic=False):
    rec = row['rec']
    paths = files(rec)
    stamps = {str(p):signature(p) for p in paths}
    if not allow_unbacked:
        _, assets = archived(row['id'])
        if {a['name'] for a in assets} != {str(p.relative_to(ROOT)) for p in paths}:
            raise RuntimeError('The local files differ from the backup.')
        for a in assets:
            p = ROOT/a['name']
            verify(a, automatic)
            if md5(p) != a['md5'] or signature(p) != stamps[str(p)]:
                raise RuntimeError('Local file differs from the Drive backup.')
    if automatic and not idle():
        raise Busy()
    addon('release',rec,stamps)


def restore(item):
    rec, assets = archived(item)
    paths = files(rec)
    if [str(p.relative_to(ROOT)) for p in paths] != [a['name'] for a in assets]:
        raise RuntimeError('Archive paths differ from download metadata.')
    needed = sum(int(a['sig'][0]) for p,a in zip(paths,assets) if not p.exists())
    if needed > shutil.disk_usage(ROOT).free:
        raise RuntimeError('Insufficient local space for restore.')
    for p,a in zip(paths,assets):
        if p.exists():
            if md5(p) != a['md5']:
                raise RuntimeError('Another file already occupies the restore path.')
        else:
            p.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=p.parent) as tmp:
                stage = Path(tmp)/'restore'
                remote('copyto', a['remote'], stage)
                if md5(stage) != a['md5']:
                    raise RuntimeError('Restored file failed checksum verification.')
                os.link(stage,p)
        a['sig'] = signature(p)
    addon('restore',rec,{})
    with database() as db:
        db.execute('UPDATE items SET restored=?,assets=? WHERE id=?',(time.time(),json.dumps(assets),item))


def enqueue(op, ids):
    if op not in ('release','discard','restore') or not ids or not all(ID.fullmatch(i) for i in ids):
        raise ValueError('Invalid library action')
    with database() as db:
        db.execute('INSERT INTO jobs(op,ids) VALUES(?,?)',(op,json.dumps(ids)))


def retention(rows):
    groups = {}
    for row in rows:
        groups.setdefault(row['group'],[]).append(row)
    return sorted(((max(r['since'] for r in group),group) for group in groups.values()), key=lambda pair:pair[0])


def reconcile():
    """Refresh cached Drive availability even when local copies were released."""
    with database() as db:
        last = db.execute("SELECT value FROM flags WHERE k='drive_scan'").fetchone()
        if last and time.time() - float(last[0]) < 3600:
            return
        saved = list(db.execute('SELECT id,assets FROM items'))
    if saved:
        # One recursive listing avoids a Drive request per archived episode.
        entries = json.loads(remote('lsjson','--recursive','--files-only','--hash-type','MD5',REMOTE,background=True))
        by_path = {REMOTE+'/'+e['Path']:e for e in entries}
        missing = []
        for r in saved:
            for a in json.loads(r['assets']):
                obj = by_path.get(a['remote'],{})
                if obj.get('Hashes',{}).get('md5') != a['md5'] or obj.get('Size') != int(a['sig'][0]):
                    missing.append((r['id'],))
                    break
        with database() as db:
            db.execute('DELETE FROM unavailable')
            db.executemany('INSERT INTO unavailable VALUES(?)',missing)
    flag('drive_scan',time.time())


def cycle():
    with database() as db:
        job = db.execute('SELECT * FROM jobs ORDER BY seq LIMIT 1').fetchone()
    if job:
        ids = json.loads(job['ids'])
        try:
            for item in ids:
                rows = {r['id']:r for r in inventory()}
                row = rows.get(item)
                if job['op'] == 'restore':
                    if row and not row['local']:
                        restore(item)
                elif row and row['local']:
                    release(row, job['op']=='discard')
            flag('action','Library action completed.')
        except Exception as e:
            flag('action',str(e))
        finally:
            with database() as db:
                db.execute('DELETE FROM jobs WHERE seq=?',(job['seq'],))
        return
    if not configured():
        flag('status','Connect Google Drive to start backups.')
        return
    if not idle():
        flag('status','Waiting for 10 minutes of idle time.')
        return
    failures = []
    try:
        reconcile()
    except RuntimeError as e:
        failures.append(str(e))
    for row in inventory():
        if row['local']:
            try:
                backup(row['rec'])
            except (RuntimeError,OSError) as e:
                failures.append(str(e))
    for since,group in retention(inventory()):
        if time.time()-since < 90*DAY and shutil.disk_usage(ROOT).free >= RESERVE:
            break
        local = [r for r in group if r['local'] and r['cloud']]
        for row in local:
            if not idle():
                raise Busy()
            try:
                release(row,automatic=True)
            except (OSError,RuntimeError) as e:
                failures.append(str(e))
                break
            if time.time()-since < 90*DAY and shutil.disk_usage(ROOT).free >= RESERVE:
                break
    flag('status',failures[0] if failures else 'Idle backup check complete.')


def run():
    while True:
        try:
            cycle()
        except Busy:
            flag('status','Backups paused for playback.')
        except Exception as e:
            flag('status',str(e))
        for _ in range(6):
            time.sleep(5)
            with database() as db:
                if db.execute('SELECT 1 FROM jobs LIMIT 1').fetchone():
                    break


if __name__ == '__main__':
    run()
