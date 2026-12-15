const assert = require('node:assert/strict');
const Module = require('node:module');
const originalLoad = Module._load;
const dispatched = [];
const profile = {auth: null, settings: {
    subtitlesLanguage: null, streamingServerUrl: 'http://127.0.0.1:11470/',
}};
const core = {transport: {
    getState: async () => ({profile: {auth: null, settings: {
        ...profile.settings, streamingServerUrl: 'http://192.168.8.11:11470/',
    }}}),
    dispatch: async value => { dispatched.push(value); },
}};
Module._load = function(id, parent, isMain) {
    if (id === 'react') return {
        useState: value => [value, () => {}], useEffect: callback => { callback(); },
    };
    if (id === 'stremio/core') return {useCore: () => core};
    if (id === 'stremio/common') return {useProfile: () => profile};
    return originalLoad.call(this, id, parent, isMain);
};
global.localStorage = {getItem: () => null, setItem: () => {}};
global.fetch = async () => ({status: 200, ok: true,
    json: async () => ({restore: {subtitlesLanguage: 'spa'}})});

async function main() {
    const component = require('../client/TVGuestSettings');
    component();
    for (let i = 0; i < 4; i++) await new Promise(resolve => setImmediate(resolve));
    assert.equal(dispatched.length, 1);
    assert.equal(dispatched[0].args.args.subtitlesLanguage, 'spa');
    assert.equal(dispatched[0].args.args.streamingServerUrl, 'http://192.168.8.11:11470/');
}
main().catch(error => { console.error(error); process.exitCode = 1; });
