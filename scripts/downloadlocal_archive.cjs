// Loaded inside DownloadLocal so its in-memory database remains the only writer.
const fs = require('node:fs');
const path = require('node:path');
const net = require('node:net');
module.exports = function startArchiveSocket(app, dir) {
    const db = require(path.join(app, 'db'));
    const client = require(path.join(app, 'clients'));
    const cfg = require(path.join(app, 'config'));
    const socket = path.join(dir, 'archive.sock');
    const root = fs.realpathSync(cfg.localPathPrefix) + path.sep;
    const paths = r => [r.fileName, ...(r.subFiles || []).map(f => f.name)].filter(Boolean)
        .map(name => path.resolve(r.savePath, name));
    async function action({op, record, files, id, season}) {
        if (op === 'batch') {
            const batch = require(path.join(app, 'batch'));
            const result = await batch.queueBatch({id, season});
            const counts = {queued: result.queued.length, pending: 0, downloading: 0, complete: 0, unreleased: 0};
            for (const {reason} of result.skipped) {
                if (reason === 'already waiting' || reason === 'queued') counts.pending++;
                else if (reason === 'not released yet') counts.unreleased++;
                else if (reason === 'downloading') counts.downloading++;
                else if (reason === 'complete') counts.complete++;
            }
            return JSON.stringify(counts);
        }
        const current = db.get(record.id);
        if (op === 'check' || op === 'release') {
            if (!current || current.status !== 'complete' || current.infoHash !== record.infoHash ||
                current.fileName !== record.fileName) throw Error('Download changed.');
            if ((await client.info([current.infoHash])).length) {
                const torrentFiles = await client.files(current.infoHash);
                for (const index of [current.fileIndex, ...(current.subFiles || []).map(f => f.index)]) {
                    if (torrentFiles[index]?.progress !== 1) throw Error('Waiting for the torrent client to finish every file.');
                }
            }
            if (op === 'check') return;
        }
        if (op === 'restore') {
            if (current && !['missing','error'].includes(current.status) &&
                !(current.status === 'complete' && current.infoHash === record.infoHash && current.fileName === record.fileName))
                throw Error('A different download is active for this episode.');
            if (!paths(record).every(p => fs.realpathSync(p).startsWith(root))) throw Error('Invalid library path.');
            db.set(record.id, {...record, status: 'complete', progress: 1, playable: 1});
            return;
        }
        if (op !== 'release' || !current || current.status !== 'complete' ||
            current.infoHash !== record.infoHash || current.fileName !== record.fileName) throw Error('Download changed.');
        const peers = db.all().filter(r => r.id !== current.id && r.infoHash === current.infoHash);
        if (peers.some(r => !['complete','missing','error'].includes(r.status)))
            throw Error('Another episode in this pack is still downloading.');
        if (op === 'release' && (await client.info([current.infoHash])).length) await client.remove(current.infoHash, {deleteFiles:false});
        if (db.get(record.id) !== current) throw Error('Download changed. Retry.');
        const used = new Set(db.all().filter(r => r.id !== current.id && r.status === 'complete').flatMap(paths));
        const local = paths(current);
        for (const p of local) {
            if (used.has(p)) continue;
            const expected = files[p];
            const st = fs.lstatSync(p, {bigint:true});
            if (!fs.realpathSync(p).startsWith(root) || !st.isFile() || !expected ||
                st.size.toString() !== expected[0] || st.mtimeNs.toString() !== expected[1])
                throw Error('File changed. Retry after the next backup.');
        }
        for (const p of local) if (!used.has(p)) fs.unlinkSync(p);
        db.delete(record.id);
    }
    fs.rmSync(socket,{force:true});
    net.createServer(conn => {
        let input = '';
        conn.on('error', () => {});
        conn.on('data', chunk => {
            input += chunk;
            if (input.length > 1024*1024) return conn.destroy();
            if (input.endsWith('\n')) {
                conn.pause();
                Promise.resolve().then(() => action(JSON.parse(input))).then(reply => conn.end(reply || 'ok'),
                    e => conn.end('error: ' + e.message));
            }
        });
    }).listen(socket, () => fs.chmodSync(socket,0o600));
};
