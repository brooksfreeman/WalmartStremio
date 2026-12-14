// Isolated Chrome with a synthetic progress server. No owner profile/TV/media.
// Run with PLAYWRIGHT_MODULE set if Playwright is supplied by the app runtime.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '..');
const source = path.join(root, '.private/stremio-tv-src');
const babel = require(path.join(source, 'node_modules/@babel/core'));
const requests = [];
const server = http.createServer((req, res) => {
    if (req.url !== '/playback-preload') {
        res.setHeader('Content-Type', 'text/html');
        res.end('<!doctype html><html><body style="margin:0;background:#100d1c"><div id="remote"></div></body></html>');
        return;
    }
    let raw = '';
    req.on('data', chunk => {raw += chunk;});
    req.on('end', () => {
        requests.push({body: JSON.parse(raw), response: res});
        res.writeHead(200, {'Content-Type': 'application/x-ndjson', 'Cache-Control': 'no-store'});
        res.write(JSON.stringify({state: 'loading', loaded: 134217728, target: 268435456}) + '\n');
    });
});
const helperCode = fs.readFileSync(path.join(root, 'client/TVPreload.js'), 'utf8');
const runtimeCode = fs.readFileSync(path.join(root, 'client/TVRuntime.js'), 'utf8');
const remoteCode = babel.transformSync(fs.readFileSync(path.join(root, 'client/TVRemoteBar.js'), 'utf8'), {
    babelrc: false, configFile: false, presets: [require.resolve(path.join(source, 'node_modules/@babel/preset-react'))],
}).code;

(async () => {
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const browser = await chromium.launch({executablePath: '/usr/bin/google-chrome', headless: true});
    try {
        const page = await browser.newPage({viewport: {width: 1280, height: 720}});
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        await page.goto('http://127.0.0.1:' + server.address().port + '/#/player/fixture');
        await page.addStyleTag({path: path.join(root, 'client/TVPreload.css')});
        await page.addScriptTag({path: path.join(source, 'node_modules/react/umd/react.production.min.js')});
        await page.addScriptTag({path: path.join(source, 'node_modules/react-dom/umd/react-dom.production.min.js')});
        await page.addScriptTag({content: '(() => {const module={exports:{}};const require=()=>({enabled:false});' + runtimeCode + '})();'});
        await page.addScriptTag({content: 'window.preload = (() => {const module={exports:{}};' + helperCode + ';return module.exports;})();'});
        await page.addScriptTag({content: 'window.RemoteBar = (() => {const module={exports:{}};const require=name=>name==="react"?window.React:{enabled:false};' + remoteCode + ';return module.exports;})();'});
        await page.evaluate(() => {
            window.remotePlays = 0;
            ReactDOM.createRoot(document.getElementById('remote')).render(React.createElement(RemoteBar, {
                state: {paused: true}, active: true, menusOpen: false,
                onPlayPause: () => {window.remotePlays++;}, onSeek() {}, onCaptions() {}, onAudio() {}, onBrowse() {}, onCloseMenus() {},
            }));
        });
        await page.waitForSelector('[aria-label="TV remote controls"] button');
        const focused = () => page.evaluate(() => document.activeElement.textContent);
        await page.waitForFunction(() => document.activeElement.textContent === 'Play');
        await page.keyboard.press('ArrowLeft');
        assert.equal(await focused(), 'Play');
        await page.keyboard.press('ArrowRight');
        assert.equal(await focused(), '−10 s');
        await page.keyboard.press('ArrowDown');
        await page.waitForSelector('.tv-remote-bar', {state:'detached'});
        await page.keyboard.press('ArrowUp');
        await page.waitForFunction(() => document.activeElement.textContent === '−10 s');
        const begin = async () => {
            await page.evaluate(() => {
                window.aborter = new AbortController();
                window.result = {infoHash: 'a'.repeat(40), fileIdx: 0,
                    mediaURL: 'http://127.0.0.1:11470/' + 'a'.repeat(40) + '/0', probe: {format: {duration: 1200}}};
                window.finished = false;
                window.task = preload(window.result, {streamingServerURL: 'http://127.0.0.1:11470', time: 10000}, aborter.signal)
                    .then(value => {window.finished = true; window.value = value;});
            });
            await page.waitForFunction(() => document.querySelector('.tv-preload-status')?.textContent.includes('50%'));
            assert.equal(await page.evaluate(() => finished), false, 'Playback waits for real preload completion');
        };
        await begin();
        assert.deepEqual(requests[0].body, {infoHash: 'a'.repeat(40), fileIdx: 0, timeMs: 10000, durationSeconds: 1200});
        assert.equal(await page.evaluate(() => document.activeElement.textContent), 'Play now');
        const report = path.join(root, 'research/reviews/preload-screen.png');
        await page.screenshot({path: report});
        // Actual RemoteBar registered its capture listener first; the overlay
        // must receive OK rather than accidentally invoking the hidden bar.
        await page.keyboard.press('Enter');
        await page.waitForFunction(() => finished);
        assert.equal(await page.evaluate(() => value === result), true, 'Play now permits normal playback');
        assert.equal(await page.evaluate(() => remotePlays), 0, 'Hidden remote controls do not swallow OK');
        assert.equal(await page.locator('.tv-preload').count(), 0);

        await begin();
        requests.at(-1).response.end(JSON.stringify({state: 'ready', loaded: 268435456, target: 268435456}) + '\n');
        await page.waitForFunction(() => finished);
        assert.equal(await page.evaluate(() => value === result), true, 'Completion releases playback');

        await begin();
        await page.evaluate(() => aborter.abort());
        await page.waitForFunction(() => finished);
        assert.equal(await page.evaluate(() => value), null, 'Unload cancels without starting stale playback');
        assert.equal(await page.locator('.tv-preload').count(), 0);

        await begin();
        await page.keyboard.press('Escape');
        await page.waitForFunction(() => finished);
        assert.equal(await page.evaluate(() => value), null, 'Back does not release a stream for playback');
        assert.equal(await page.evaluate(() => location.hash), '#/');

        const previousCount = requests.length;
        assert.equal(await page.evaluate(async () => {
            const direct = {...result, mediaURL: 'https://cdn.example.invalid/movie.mp4'};
            return await preload(direct, {streamingServerURL: 'http://127.0.0.1:11470'}, new AbortController().signal) === direct;
        }), true);
        assert.equal(requests.length, previousCount, 'HTTP/debrid sources never initiate a torrent preload');
        assert.deepEqual(errors, []);
        console.log('Chrome preload checks passed: real progress, startup gate, completion, remote OK, Play now, unload, Back, HTTP bypass and screenshot.');
    } finally {
        await browser.close();
        server.closeAllConnections();
        await new Promise(resolve => server.close(resolve));
    }
})().catch(error => {console.error(error); server.closeAllConnections(); server.close(); process.exitCode = 1;});
