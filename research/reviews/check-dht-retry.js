#!/usr/bin/env node
// Offline diagnostic: evaluate only the installed bundle's DHT wrapper with
// fake DHT clients and timers. Never execute the bundle or perform networking.
'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');

if (process.argv.length !== 3) {
    throw new Error('Usage: node check-dht-retry.js /path/to/server.js');
}
const source = fs.readFileSync(process.argv[2], 'utf8');
const beginning = 'var bittorrentDHT = __webpack_require__(614), EventEmitter';
const ending = 'DHT.prototype.__proto__ = EventEmitter.prototype, module.exports = DHT;';
const start = source.indexOf(beginning);
assert(start >= 0 && source.indexOf(beginning, start + beginning.length) === -1,
    'Expected exactly one known DHT wrapper; inspect changed source instead.');
const end = source.indexOf(ending, start);
assert(end > start && end - start < 2500, 'Unexpected DHT wrapper boundary.');

let nextId = 0;
const timers = new Map();
const clients = [];
class FakeDHT extends EventEmitter {
    constructor() {
        super();
        this.lookups = 0;
        this.pending = [];
        clients.push(this);
    }
    lookup(hash, callback) {
        this.lookups++;
        this.pending.push(callback);
        return () => {};
    }
    completeLookup() {
        const callback = this.pending.shift();
        if (callback) callback(null, 0);
    }
    destroy(callback) { if (callback) callback(); }
}
const sandbox = {
    module: { exports: {} },
    __webpack_require__: id => {
        if (id === 614) return FakeDHT;
        if (id === 4) return { EventEmitter };
        throw new Error('Unexpected module requested by isolated wrapper.');
    },
    setTimeout: callback => { timers.set(++nextId, callback); return nextId; },
    clearTimeout: id => timers.delete(id),
};
vm.runInNewContext(source.slice(start, end + ending.length), sandbox, { timeout: 1000 });
function tick() {
    const callbacks = [...timers.values()];
    timers.clear();
    callbacks.forEach(callback => callback());
}
const DHTSource = sandbox.module.exports;
const first = new DHTSource('0'.repeat(40));
first.numRequests = 0;
first.run(); tick(); clients[0].completeLookup();
for (let i = 0; i < 10; i++) {
    first.run(); tick(); clients[0].completeLookup();
}
assert.equal(clients[0].lookups, 1,
    'Bundled behavior changed: the old missing-retry finding no longer reproduces.');
const second = new DHTSource('1'.repeat(40));
second.numRequests = 0;
second.run(); tick(); clients[1].completeLookup();
assert.equal(clients.length, 2);
assert.equal(clients[0].lookups, 1);
first.pause(); tick(); first.run(); tick(); clients[0].completeLookup();
assert.equal(clients[0].lookups, 2);
console.log(JSON.stringify({
    networkCalls: 0,
    lookupCountAfterCompletionAndTenRetryCycles: 1,
    independentDhtClientPerTorrent: true,
    pauseResumeAllowsAnotherLookup: true,
    scope: 'reproduces bundled behavior; does not establish the cause of live playback delays',
}));
