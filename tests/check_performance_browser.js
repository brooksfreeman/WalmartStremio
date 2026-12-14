// Real React/browser lifecycle and navigation checks; synthetic data only.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '..');
const modules = path.join(root, '.private/stremio-tv-src/node_modules');
const babel = require(path.join(modules, '@babel/core'));
const manager = babel.transformSync(fs.readFileSync(path.join(root, 'client/TVAddonManager.js'), 'utf8'), {
    babelrc: false, configFile: false, presets: [require.resolve(path.join(modules, '@babel/preset-react'))],
}).code;
const runtime = fs.readFileSync(path.join(root, 'client/TVRuntime.js'), 'utf8');
const diagnostics = fs.readFileSync(path.join(root, 'client/TVDiagnostics.js'), 'utf8');
let backup, reports = 0, events = 0;
const server = http.createServer((req, res) => {
    req.resume();
    if (req.url === '/addon-manager/request') {
        res.setHeader('Content-Type', 'application/json');
        res.end(JSON.stringify({operation:'install',addon:{transportUrl:'https://example.invalid/manifest.json'}}));
    } else if (req.url === '/addon-manager/backup') backup = res;
    else if (req.url === '/addon-manager/report') {reports++; res.end('{}');}
    else if (req.url === '/event') {events++; res.end('{}');}
    else {
        res.setHeader('Content-Type','text/html');
        res.end('<!doctype html><html><head></head><body><div id="root"></div></body></html>');
    }
});
(async () => {
    await new Promise(resolve => server.listen(0,'127.0.0.1',resolve));
    const browser = await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true});
    try {
        const page = await browser.newPage();
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        await page.goto('http://127.0.0.1:' + server.address().port);
        for (const asset of ['react/umd/react.production.min.js','react-dom/umd/react-dom.production.min.js']) {
            await page.addScriptTag({path:path.join(modules,asset)});
        }
        await page.addScriptTag({content:'window.diagnostics=(()=>{const module={exports:{}};' + diagnostics + ';return module.exports;})();'});
        await page.addScriptTag({content:'(()=>{const module={exports:{}};const require=()=>window.diagnostics;' + runtime + '})();'});
        await page.addScriptTag({content:`window.dispatches=[];window.route={search:'?manageLocalAddons=fixture'};
            window.core={transport:{dispatch:async action=>dispatches.push(action)}};
            window.profile={addons:[]};window.Manager=(()=>{const module={exports:{}};
            const require=name=>name==='./TVAddonSync'?async()=>{}:name==='react'?window.React:name==='stremio/core'?{useCore:()=>core}:
                name==='stremio/common'?{useProfile:()=>profile}:{useLocation:()=>route};
            ${manager};return module.exports;})();`});
        await page.evaluate(() => {
            window.app = ReactDOM.createRoot(document.getElementById('root'));
            app.render(React.createElement(Manager));
        });
        for(let i=0;i<100 && !backup;i++) await new Promise(r=>setTimeout(r,10));
        assert.ok(backup,'Operation reached backup gate');
        await page.evaluate(() => app.unmount());
        backup.end('{}');
        await page.waitForTimeout(100);
        assert.equal(await page.evaluate(()=>dispatches.length),0,'Unmount cannot trigger a late install');
        assert.equal(reports,0,'Canceled operation is not reported as successful');
        // Exercise a successful operation, including the profile update/render.
        backup=null;
        await page.evaluate(()=>{app=ReactDOM.createRoot(document.getElementById('root'));app.render(React.createElement(Manager));});
        for(let i=0;i<100 && !backup;i++) await new Promise(r=>setTimeout(r,10));
        assert.ok(backup);backup.end('{}');
        await page.waitForFunction(()=>dispatches.length===1);
        await page.evaluate(()=>{
            profile={addons:[{transportUrl:'https://example.invalid/manifest.json'}]};
            app.render(React.createElement(Manager));
        });
        await page.waitForFunction(()=>document.body.textContent.includes('Add-ons updated'));
        assert.equal(reports,1);
        await page.evaluate(()=>{
            app.unmount();document.getElementById('root').innerHTML=Array.from({length:400},(_,i)=>'<button style="width:60px;height:30px" id="b'+i+'">'+i+'</button>').join('');
            document.getElementById('b0').focus();
            const original=Element.prototype.getBoundingClientRect;window.rectReads=0;
            Element.prototype.getBoundingClientRect=function(){rectReads++;return original.call(this);};
        });
        await page.keyboard.press('ArrowRight');
        assert.equal(await page.evaluate(()=>document.activeElement.id),'b1');
        const reads=await page.evaluate(()=>rectReads);
        assert.equal(reads,400,'Each candidate rectangle is measured once per navigation key');
        await page.evaluate(()=>{rectReads=0;});
        await page.keyboard.press('Shift');
        assert.equal(await page.evaluate(()=>rectReads),0,'Unrelated keys do no layout scanning');
        await page.evaluate(() => {
            window.clicks = 0;
            document.activeElement.addEventListener('click', () => clicks++);
        });
        await page.keyboard.down('Enter');
        await page.keyboard.down('Enter');
        await page.keyboard.up('Enter');
        assert.equal(await page.evaluate(() => clicks), 1, 'Held OK activates the selection once');
        assert.equal(await page.evaluate(() => rectReads), 2, 'OK measures only the focused control');
        // Use the prepared route wrapper so cached-view focus and inert handling
        // exercise the same React lifecycle as Board -> Details -> Back.
        const routeCode = babel.transformSync(fs.readFileSync(path.join(modules, '../src/router/Route/Route.js'), 'utf8'), {
            babelrc: false, configFile: false, presets: [require.resolve(path.join(modules, '@babel/preset-react'))],
        }).code;
        await page.addScriptTag({content: `window.Route = (() => {
            const module = {exports:{}};
            const require = name => name === 'react' ? window.React : name === 'prop-types' ? {} :
                {ModalsContainerProvider:React.Fragment, RouteFocusedProvider:({children})=>children};
            ${routeCode}
            return module.exports;
        })();`});
        assert.deepEqual(errors, []);
        await page.evaluate(() => {
            const h = React.createElement;
            document.getElementById('root').replaceChildren();
            const root = ReactDOM.createRoot(document.getElementById('root'));
            const shelf = row => h('div', {className:'meta-items-container', style:{display:'flex', gap:'12px'}},
                ['a','b','c'].map(col => h('div',{key:col,className:'meta-item-container'},
                    h('button', {id:row+col,className:'meta-item-link',style:{width:'72px',height:'40px'}},row+col))));
            const board = h('div',null,shelf('top'),shelf('bottom'));
            window.details = open => ReactDOM.flushSync(() => root.render(h(React.Fragment,null,
                h(Route,{component:board,focused:!open}),
                open && h(Route,{component:h('button',{id:'details'},'Details'),focused:true}))));
            details(false);
            document.getElementById('topa').focus();
            rectReads = 0;
        });
        await page.keyboard.press('ArrowRight');
        assert.equal(await page.evaluate(() => rectReads), 1, 'Shelf step measures just the adjacent poster');
        await page.keyboard.press('ArrowDown');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'bottomb');
        await page.keyboard.press('ArrowRight');
        await page.keyboard.press('ArrowRight');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'bottomc', 'Right edge stays in its row');
        await page.evaluate(() => details(true));
        await page.keyboard.press('ArrowDown');
        assert.equal(await page.evaluate(() => document.activeElement.id), 'details');
        await page.evaluate(() => details(false));
        assert.equal(await page.evaluate(() => document.activeElement.id), 'bottomc', 'Back restores the selected poster');
        await page.evaluate(() => {
            document.getElementById('root').innerHTML = `
                <div class="videos-list-container">
                    <div class="seasons-bar-container"><div class="seasons-popup-label-container"><button id="picker">Season 1</button></div></div>
                    <div data-tv-download-row><button id="season">Download season</button><button id="series">Download entire series</button></div>
                    <input id="search"><div class="video-container" tabindex="0" id="episode">Episode 1</div>
                </div>`;
            document.getElementById('picker').tabIndex = 0;
            document.getElementById('episode').focus();
        });
        for (const [key, id] of [['ArrowUp','season'], ['ArrowRight','series'], ['ArrowUp','picker'],
            ['ArrowDown','season'], ['ArrowDown','search'], ['ArrowUp','season']]) {
            await page.keyboard.press(key);
            assert.equal(await page.evaluate(() => document.activeElement.id), id);
        }
        assert.equal(events,0,'Diagnostics are silent by default');
        assert.deepEqual(errors,[]);
        console.log('Browser performance checks passed: canceled/confirmed add-on operations, 400 vs 800 candidate layout reads, unrelated-key fast path, diagnostics off.');
    } finally {
        await browser.close();server.closeAllConnections();await new Promise(resolve=>server.close(resolve));
    }
})().catch(error=>{console.error(error);server.closeAllConnections();server.close();process.exitCode=1;});
