// Test real HLS playback after transient fragment failures using generated video.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const {spawnSync} = require('node:child_process');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const root = path.resolve(__dirname, '..');
const config = require(path.join(root,'.private/stremio-tv-src/node_modules/@stremio/stremio-video/src/HTMLVideo/hlsConfig.js'));
const ffmpeg = process.env.FFMPEG_BIN || path.join(root,'.private/deps/stremio-service/usr/share/stremio-service/ffmpeg');
const directory = fs.mkdtempSync(path.join(os.tmpdir(),'tv-hls-fixture-'));
const attempts=[];
const server=http.createServer((req,res)=>{
    if(req.url==='/hls.js') {res.setHeader('Content-Type','text/javascript');res.end(fs.readFileSync(path.join(root,'web/vendor/hls.min.js')));}
    else if(req.url==='/index.m3u8') {res.setHeader('Content-Type','application/vnd.apple.mpegurl');res.end(fs.readFileSync(path.join(directory,'index.m3u8')));}
    else if(/^\/segment\d+\.ts$/.test(req.url)) {
        if(req.url==='/segment0.ts') {
            attempts.push(performance.now());
            if(attempts.length<=2) {res.writeHead(503);res.end();return;}
        }
        res.setHeader('Content-Type','video/mp2t');res.end(fs.readFileSync(path.join(directory,req.url.slice(1))));
    } else {res.setHeader('Content-Type','text/html');res.end('<!doctype html><video muted autoplay></video><script src="/hls.js"></script>');}
});
(async()=>{
    const generated=spawnSync(ffmpeg,['-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc2=size=320x180:rate=24',
        '-t','6','-an','-c:v','libx264','-preset','ultrafast','-pix_fmt','yuv420p','-g','48','-sc_threshold','0',
        '-f','hls','-hls_time','2','-hls_list_size','0','-hls_segment_filename',path.join(directory,'segment%d.ts'),path.join(directory,'index.m3u8')],{encoding:'utf8'});
    assert.equal(generated.status,0,generated.stderr || String(generated.error));
    await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
    const browser=await chromium.launch({executablePath:'/usr/bin/google-chrome',headless:true});
    try {
        const page=await browser.newPage();
        await page.goto('http://127.0.0.1:'+server.address().port);
        await page.evaluate(config=>{
            window.fatals=[];window.hls=new Hls(config);
            hls.on(Hls.Events.ERROR,(_,value)=>{if(value.fatal)fatals.push(value.details);});
            hls.attachMedia(document.querySelector('video'));
            hls.loadSource('/index.m3u8');
        },config);
        await page.waitForFunction(()=>document.querySelector('video').currentTime>1, {timeout:20000});
        assert.equal(attempts.length,3,'Exactly two failures then a successful fragment request');
        assert.ok(attempts[1]-attempts[0]>=800,'First failure backs off instead of retrying at 15ms');
        assert.ok(attempts[2]-attempts[1]>=1500,'Repeated failures increase backoff');
        assert.deepEqual(await page.evaluate(()=>fatals),[]);
        console.log(JSON.stringify({hls_playback_after_two_503s:'passed',retry_gaps_ms:attempts.slice(1).map((t,i)=>Math.round(t-attempts[i]))}));
    } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;}).finally(async()=>{
    server.closeAllConnections();await new Promise(resolve=>server.close(resolve));fs.rmSync(directory,{recursive:true,force:true});
});
