'use strict';
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { test } = require('node:test');
const { EventEmitter } = require('node:events');
const { spawnSync } = require('node:child_process');

const root = path.resolve(__dirname, '..');
const replacement = fs.readFileSync(path.join(root, 'scripts/engine_dht_retry.js'), 'utf8');
const fixture = process.env.STREMIO_ENGINE_FIXTURE || path.join(root,
    '.private/deps/stremio-service/usr/share/stremio-service/server.js');

class Clock {
    constructor() { this.now = 0; this.id = 0; this.tasks = new Map(); }
    add(fn, delay, interval = 0) {
        const id = ++this.id;
        this.tasks.set(id, { fn, at: this.now + delay, interval });
        return id;
    }
    clear(id) { this.tasks.delete(id); }
    advance(ms) {
        const end = this.now + ms;
        for (let limit = 0; ; limit++) {
            assert(limit < 1000, 'Unexpected timer loop');
            const pending = [...this.tasks.entries()].filter(([, t]) => t.at <= end)
                .sort((a, b) => a[1].at - b[1].at || a[0] - b[0]);
            if (!pending.length) break;
            const [id, timer] = pending[0];
            this.now = timer.at;
            if (timer.interval) timer.at += timer.interval;
            else this.tasks.delete(id);
            timer.fn();
        }
        this.now = end;
    }
    bindings() {
        return {
            setTimeout: (fn, delay) => this.add(fn, delay),
            clearTimeout: id => this.clear(id),
            setInterval: (fn, delay) => this.add(fn, delay, delay),
            clearInterval: id => this.clear(id),
        };
    }
}

function harness(code = replacement, behavior = {}) {
    const clock = new Clock();
    const clients = [];
    class FakeDHT extends EventEmitter {
        constructor(options) {
            super(); this.options = options; this.calls = []; this.destroyCalls = 0;
            clients.push(this);
        }
        lookup(hash, callback) {
            if (behavior.throwOnLookup) throw new Error('fixture lookup failure');
            const call = { hash, callback, aborted: false };
            this.calls.push(call);
            if (behavior.synchronous) callback(null, 0);
            if (behavior.autoComplete) clock.add(() => this.complete(this.calls.indexOf(call)), 100);
            return () => { call.aborted = true; };
        }
        complete(index, error = null) {
            const call = this.calls[index];
            if (call.callback) call.callback(error, 0);
        }
        destroy(callback) { this.destroyCalls++; if (callback) callback(); }
    }
    const sandbox = {
        module: { exports: {} }, ...clock.bindings(),
        __webpack_require__: id => {
            if (id === 614) return FakeDHT;
            if (id === 4) return { EventEmitter };
            throw new Error('Unexpected bundled module ' + id);
        },
    };
    vm.runInNewContext(code, sandbox, { timeout: 1000 });
    const Source = sandbox.module.exports;
    const source = new Source('0'.repeat(40));
    source.numRequests = 0;
    return { clock, clients, Source, source, behavior };
}

test('completion permits a later lookup without pause/resume', () => {
    const h = harness();
    h.source.run(); h.clock.advance(1500);
    h.clients[0].complete(0);
    h.source.run(); h.clock.advance(1500);
    assert.equal(h.clients[0].calls.length, 2);
    assert.equal(h.source.numRequests, 2);
});

test('repeated run calls coalesce scheduled and active lookups', () => {
    const h = harness();
    for (let i = 0; i < 10; i++) h.source.run();
    assert.equal(h.clock.tasks.size, 1);
    h.clock.advance(1500);
    for (let i = 0; i < 10; i++) { h.source.run(); h.clock.advance(30000); }
    assert.equal(h.clients[0].calls.length, 1);
});

test('lookup completion with an error also releases retry state', () => {
    const h = harness();
    h.source.run(); h.clock.advance(1500);
    h.clients[0].complete(0, new Error('fixture query failure'));
    h.source.run(); h.clock.advance(1500);
    assert.equal(h.clients[0].calls.length, 2);
});

test('synchronous completion does not restore a stale active token', () => {
    const h = harness(replacement, { synchronous: true });
    h.source.run(); h.clock.advance(1500);
    h.source.run(); h.clock.advance(1500);
    assert.equal(h.clients[0].calls.length, 2);
});

test('a thrown lookup preserves error semantics and releases retry state', () => {
    const behavior = { throwOnLookup: true };
    const h = harness(replacement, behavior);
    h.source.run();
    assert.throws(() => h.clock.advance(1500), /fixture lookup failure/);
    behavior.throwOnLookup = false;
    h.source.run(); h.clock.advance(1500);
    assert.equal(h.clients[0].calls.length, 1);
});

test('pause cancels a scheduled lookup and resume can run', () => {
    const h = harness();
    h.source.run(); h.source.pause(); h.clock.advance(3000);
    assert.equal(h.clients[0].calls.length, 0);
    h.source.run(); h.clock.advance(1500);
    assert.equal(h.clients[0].calls.length, 1);
});

test('late completion from a paused query cannot unlock the newer query', () => {
    const h = harness();
    h.source.run(); h.clock.advance(1500);
    h.source.pause();
    assert.equal(h.clients[0].calls[0].aborted, true);
    h.source.run(); h.clock.advance(1500);
    h.clients[0].complete(0);
    h.source.run(); h.clock.advance(3000);
    assert.equal(h.clients[0].calls.length, 2);
    assert.equal(h.clients[0].calls[1].aborted, false);
    h.clients[0].complete(1);
    h.source.run(); h.clock.advance(1500);
    assert.equal(h.clients[0].calls.length, 3);
});

test('peers are forwarded while running and suppressed while paused or closed', () => {
    const h = harness(); const peers = [];
    h.source.on('peer', value => peers.push(value));
    const peer = { host: '192.0.2.1', port: 1234 };
    h.clients[0].emit('peer', peer);
    h.source.pause(); h.clients[0].emit('peer', peer);
    h.source.run(); h.clients[0].emit('peer', peer);
    h.source.close(); h.clients[0].emit('peer', peer);
    assert.deepEqual(peers, ['192.0.2.1:1234', '192.0.2.1:1234']);
});

test('close cancels pending timers and prevents later run calls', () => {
    const h = harness(); let closed = 0;
    h.source.run(); h.source.close(() => closed++);
    h.source.run(); h.clock.advance(60000);
    assert.equal(h.clients[0].calls.length, 0);
    assert.equal(h.clock.tasks.size, 0);
    assert.equal(closed, 1);
    assert.equal(h.clients[0].listenerCount('peer'), 0);
});

test('close aborts an active query and ignores its late completion', () => {
    const h = harness();
    h.source.run(); h.clock.advance(1500);
    h.source.close();
    assert.equal(h.clients[0].calls[0].aborted, true);
    h.clients[0].complete(0); h.source.run(); h.clock.advance(60000);
    assert.equal(h.clients[0].calls.length, 1);
    assert.equal(h.clock.tasks.size, 0);
});

test('torrents have separate lookup state and preserve discovery concurrency', () => {
    const h = harness(); const second = new h.Source('1'.repeat(40));
    second.numRequests = 0;
    h.source.run(); second.run(); h.clock.advance(1500);
    h.clients[1].complete(0);
    second.run(); h.source.run(); h.clock.advance(1500);
    assert.deepEqual(h.clients.map(c => c.calls.length), [1, 2]);
    assert.equal(h.clients[0].options.concurrency, 10);
});

test('actual bundled parent retries completed DHT searches on its 30s cycle',
    { skip: !fs.existsSync(fixture) }, () => {
    const original = fs.readFileSync(fixture, 'utf8');
    const patched = spawnSync('python3', ['-c',
        "import sys;sys.path.insert(0,'scripts');from engine_patches import patch_dht_retry;sys.stdout.write(patch_dht_retry(sys.stdin.read()))"],
        { cwd: root, input: original, encoding: 'utf8', maxBuffer: 20 * 1024 * 1024 });
    assert.equal(patched.status, 0, patched.stderr);
    const begin = 'var bittorrentDHT = __webpack_require__(614), EventEmitter';
    const end = 'DHT.prototype.__proto__ = EventEmitter.prototype, module.exports = DHT;';
    function wrapper(bundle) {
        const start = bundle.indexOf(begin);
        assert(start >= 0);
        return bundle.slice(start, bundle.indexOf(end, start) + end.length);
    }
    const start = original.indexOf('var DHT = __webpack_require__(613), Tracker = __webpack_require__(624);');
    const ending = 'swarm.peerSearch = self;\n    };';
    assert(start >= 0 && original.indexOf(ending, start) > start);
    const parentCode = original.slice(start, original.indexOf(ending, start) + ending.length);
    function exercise(bundle) {
        const h = harness(wrapper(bundle), { autoComplete: true });
        class FakeTracker extends EventEmitter {
            constructor() { super(); this.numRequests = 0; }
            run() { this.numRequests++; }
            pause() {}
            close() {}
        }
        const sandbox = { module: { exports: {} }, ...h.clock.bindings(),
            __webpack_require__: id => {
                if (id === 613) return h.Source;
                if (id === 624) return FakeTracker;
                if (id === 4) return { EventEmitter };
                throw new Error('Unexpected parent dependency');
            } };
        vm.runInNewContext(parentCode, sandbox, { timeout: 1000 });
        const swarm = new EventEmitter();
        swarm.queued = 0; swarm.paused = false; swarm.infoHash = '2'.repeat(40);
        swarm.add = () => {};
        const search = new sandbox.module.exports(['dht:' + swarm.infoHash, 'tracker:udp://fixture.invalid:1'],
            swarm, { min: 40, max: 150 });
        h.clock.advance(65000);
        const stats = search.stats();
        const result = { dht: stats[0].numRequests, tracker: stats[1].numRequests };
        swarm.emit('close'); h.clock.advance(60000);
        assert.equal(h.clock.tasks.size, 0);
        return result;
    }
    assert.deepEqual(exercise(original), { dht: 1, tracker: 3 });
    assert.deepEqual(exercise(patched.stdout), { dht: 3, tracker: 3 });
});
