// Exercise the prepared search bar, portal keyboard and TV capture listener together.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '..');
const source = path.join(root, '.private/stremio-tv-src');
const modules = path.join(source, 'node_modules');
const babel = require(path.join(modules, '@babel/core'));
function compile(file) {
    return babel.transformFileSync(file, {
        babelrc:false, configFile:false, presets:[path.join(modules, '@babel/preset-react')],
    }).code;
}

(async () => {
    const browser = await chromium.launch({executablePath:'/usr/bin/google-chrome', headless:true});
    try {
        const page = await browser.newPage({viewport:{width:1280,height:720}});
        const errors = [];
        page.on('pageerror', error => errors.push(error.message));
        await page.setContent('<main id="app" data-tv-route="active"></main>');
        await page.addStyleTag({path:path.join(root, 'client/TVPreload.css')});
        for (const script of ['react/umd/react.production.min.js','react-dom/umd/react-dom.production.min.js']) {
            await page.addScriptTag({path:path.join(modules, script)});
        }
        await page.addScriptTag({content:`(() => {
            const require = () => ({enabled:false}), module = {exports:{}};
            ${fs.readFileSync(path.join(root,'client/TVRuntime.js'),'utf8')}
        })();`});
        const dir = path.join(source, 'src/components/NavBar/HorizontalNavBar/SearchBar');
        await page.addScriptTag({content:`window.Keyboard = (() => {
            const require = name => name === 'react' ? window.React : window.ReactDOM, module = {exports:{}};
            ${compile(path.join(dir,'TVSearchKeyboard.js'))}
            return module.exports;
        })();`});
        await page.evaluate(() => {
            const h = React.createElement;
            const result = query => ({query,deepLinks:{search:'#/search?search='+query}});
            const noop = () => {};
            window.mocks = {
                react: React, './TVSearchKeyboard':Keyboard, './styles':{}, 'prop-types':{},
                'react-router':{useNavigate:()=>noop}, 'react-router-dom':{useSearchParams:()=>[{},noop]},
                'react-i18next':{useTranslation:()=>({t:key=>key})}, classnames:()=>'', 'lodash.debounce':fn=>Object.assign(fn,{cancel:noop}),
                '@stremio/stremio-icons/react':{default:()=>null}, 'stremio/common/useRouteFocused':{default:()=>true},
                'stremio/common/usePlayUrl':{default:()=>({handlePlayUrl:noop})},
                'stremio/common/CoreSuspender':{withCoreSuspender:component=>component},
                'stremio/components/TextInput':{default:React.forwardRef((props,ref)=>h('input',{...props,ref}))},
                'stremio/components/Button':{default:props=>h(props.href?'a':'button',props)},
                './useSearchHistory':()=>({items:window.historyItems || []}),
                './useLocalSearch':()=>{
                    const [q,search] = React.useState('');
                    return {search, items:q==='q'?[result('Quartz'),result('Quest')]:[]};
                },
                'stremio/common/useBinaryState':initial=>{
                    const [open,set]=React.useState(initial);
                    return [open,()=>set(true),()=>set(false)];
                },
            };
        });
        await page.addScriptTag({content:`(() => {
            const require = name => window.mocks[name], module = {exports:{}};
            ${compile(path.join(dir,'SearchBar.js'))}
            ReactDOM.createRoot(document.getElementById('app')).render(React.createElement(module.exports,{active:true,query:null}));
        })();`});
        const focus = () => page.evaluate(() => document.activeElement.textContent);
        await page.waitForFunction(() => document.activeElement.dataset.letter === 'q');
        await page.keyboard.press('ArrowUp');
        await page.keyboard.press('ArrowUp');
        assert.equal(await focus(),'1','Without matches, Up stays on the top key');
        await page.evaluate(() => { window.historyItems=[{query:'Earlier',deepLinks:{search:'#/earlier'}}]; });
        await page.keyboard.press('ArrowDown');
        await page.keyboard.press('Enter');
        await page.waitForSelector('[data-tv-suggestions] a');
        await page.keyboard.press('ArrowUp');
        await page.keyboard.press('ArrowRight');
        await page.keyboard.press('ArrowUp');
        assert.equal(await focus(),'Quartz','First live match takes priority over history');
        assert.equal(await page.locator('.tv-search-keyboard').count(),0);
        await page.keyboard.press('ArrowDown');
        assert.equal(await focus(),'Quest');
        await page.keyboard.press('ArrowDown');
        await page.waitForFunction(() => document.activeElement.dataset.letter === 'q');
        assert.equal(await page.locator('input').inputValue(),'q');
        await page.keyboard.press('ArrowUp');
        await page.keyboard.press('ArrowUp');
        await page.keyboard.press('ArrowDown');
        await page.keyboard.press('Enter');
        await page.waitForFunction(() => location.hash.endsWith('search=Quest'));
        assert.deepEqual(errors,[]);
        console.log('TV keyboard, empty matches, live suggestions, return to typing and OK selection passed.');
    } finally {
        await browser.close();
    }
})().catch(error=>{console.error(error);process.exitCode=1;});
