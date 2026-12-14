// Exercise the actual prepared streaming wrapper with a controlled preload gate.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {EventEmitter} = require('node:events');
const root = path.resolve(__dirname, '..');
const source = fs.readFileSync(path.join(root, '.private/stremio-tv-src/node_modules/@stremio/stremio-video/src/withStreamingServer/withStreamingServer.js'), 'utf8');
const gates = [], actions = [];
const file = {url: 'http://127.0.0.1:11470/' + 'a'.repeat(40) + '/0', infoHash: 'a'.repeat(40), fileIdx: 0};
class Decoder extends EventEmitter {
    dispatch(action) {actions.push(action);}
}
Decoder.manifest = {name: 'Fixture', external: false, props: [], commands: [], events: []};
Decoder.canPlayStream = async () => true;
const params = async () => ({});
params.fetchEmbeddedSubtitleSignature = async () => null;
const moduleStub = {exports: {}};
vm.runInNewContext(source, {
    module: moduleStub, AbortController, URLSearchParams, console,
    require(name) {
        if (name === 'eventemitter3') return EventEmitter;
        if (name === 'url') return require('node:url');
        if (name === 'hat') return () => 'fixture';
        if (name === 'lodash.clonedeep' || name === 'deep-freeze') return value => value;
        if (name === '../mediaCapabilities') return {formats: [], videoCodecs: [], audioCodecs: []};
        if (name === './convertStream') return async () => file;
        if (name === './TVPreload') return (result, args, signal) => new Promise(resolve => gates.push({result, args, signal, resolve}));
        if (name === '../supportsTranscoding') return async () => false;
        if (name === './isPlayerLoaded') return async () => true;
        if (name === './fetchVideoParams') return params;
        return {};
    },
});
const Wrapper = moduleStub.exports(Decoder);
const wrapper = new Wrapper();
const load = id => wrapper.dispatch({type: 'command', commandName: 'load', commandArgs: {
    stream: {infoHash: file.infoHash, id}, streamingServerURL: 'http://127.0.0.1:11470', autoplay: true,
}});
const unload = () => wrapper.dispatch({type: 'command', commandName: 'unload'});
const loaded = () => actions.filter(action => action.commandName === 'load').length;
const settle = () => new Promise(resolve => setImmediate(resolve));

(async () => {
    load('first'); await settle();
    assert.equal(gates.length, 1);
    assert.equal(loaded(), 0, 'Decoder cannot start before preload');
    gates[0].resolve(gates[0].result); await settle();
    assert.equal(loaded(), 1);

    load('old'); await settle();
    const old = gates.at(-1);
    load('new'); await settle();
    const fresh = gates.at(-1);
    assert.equal(old.signal.aborted, true, 'Switching streams aborts the previous warm-up');
    assert.equal(fresh.signal.aborted, false);
    old.resolve(old.result); await settle();
    assert.equal(loaded(), 1, 'Late old responses cannot start stale playback');
    fresh.resolve(fresh.result); await settle();
    assert.equal(loaded(), 2);

    load('back'); await settle();
    const last = gates.at(-1);
    unload(); assert.equal(last.signal.aborted, true);
    last.resolve(null); await settle();
    assert.equal(loaded(), 2, 'Returning to the catalog never starts the canceled video');
    console.log('Prepared wrapper checks passed: preload precedes decoding, completion, stream replacement, cancellation and stale response suppression.');
})().catch(error => {console.error(error); process.exitCode = 1;});
