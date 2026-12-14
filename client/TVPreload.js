// Preload source bytes on the PC before handing the stream to the TV decoder.
// This module receives only resolved local-engine torrents. HTTP/debrid/live
// streams retain their normal startup behavior. No stream identity is logged.
function eligible(result, args, pageLocation) {
    if (!/^[a-f0-9]{40}$/i.test(result.infoHash || '') || !Number.isInteger(result.fileIdx) || result.fileIdx < 0) return false;
    try {
        const engine = new URL(args.streamingServerURL);
        const media = new URL(result.mediaURL);
        return engine.protocol === 'http:' && engine.hostname === pageLocation.hostname && engine.port === '11470'
            && media.origin === engine.origin && media.pathname.toLowerCase() === '/' + result.infoHash.toLowerCase() + '/' + result.fileIdx;
    } catch (_) { return false; }
}

function showProgress(skip) {
    const previousFocus = document.activeElement;
    const overlay = document.createElement('div');
    overlay.className = 'tv-preload';
    overlay.setAttribute('role', 'dialog');
    overlay.setAttribute('aria-label', 'Preparing video');
    overlay.innerHTML = '<div class="tv-preload-card"><h1>Preparing video</h1><p>Loading ahead for smoother playback</p><progress max="100" value="0"></progress><p class="tv-preload-status" aria-live="polite">Checking the PC cache…</p><button type="button">Play now</button><p class="tv-preload-hint">OK: play now · Back: return to browsing</p></div>';
    const button = overlay.querySelector('button');
    button.onclick = () => skip();
    const keydown = e => {
        if (['Enter', ' ', 'MediaPlay', 'MediaPlayPause'].includes(e.key) || [13, 179, 415].includes(e.keyCode)) {
            e.preventDefault(); e.stopImmediatePropagation();
            if (!e.repeat) skip();
        } else if (['Escape', 'Backspace', 'BrowserBack', 'GoBack'].includes(e.key) || [461, 10009].includes(e.keyCode)) {
            e.preventDefault(); e.stopImmediatePropagation();
            abortAndBrowse();
        } else if (/^Arrow/.test(e.key)) {
            e.preventDefault(); e.stopImmediatePropagation(); button.focus();
        }
    };
    const abortAndBrowse = () => { skip(true); location.hash = '#/'; };
    window.addEventListener('keydown', keydown, true);
    document.body.appendChild(overlay);
    button.focus();
    return {
        update(value) {
            const percent = value.target > 0 ? Math.min(100, Math.floor(value.loaded * 100 / value.target)) : 0;
            overlay.querySelector('progress').value = percent;
            const count = Math.floor((value.loaded || 0) / 1048576);
            const target = Math.ceil((value.target || 0) / 1048576);
            overlay.querySelector('.tv-preload-status').textContent = value.state === 'waiting'
                ? 'Waiting for the source · ' + count + ' / ' + target + ' MiB loaded'
                : count + ' / ' + target + ' MiB loaded · ' + percent + '%';
        },
        remove() {
            window.removeEventListener('keydown', keydown, true);
            overlay.remove();
            if (previousFocus && previousFocus.isConnected) previousFocus.focus();
        },
    };
}

async function preload(result, args, signal) {
    if (signal.aborted || !eligible(result, args, location)) return result;
    const controller = new AbortController();
    const abort = () => controller.abort();
    let leaving = false;
    signal.addEventListener('abort', abort, {once: true});
    const ui = showProgress(browse => { leaving = browse === true; abort(); });
    // A stalled connection must not trap playback. Back/Play now work throughout.
    const timeout = setTimeout(abort, 610000);
    try {
        const response = await fetch('/playback-preload', {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            signal: controller.signal,
            body: JSON.stringify({infoHash: result.infoHash, fileIdx: result.fileIdx,
                timeMs: Number.isFinite(args.time) ? Math.max(0, args.time) : 0,
                durationSeconds: Number.isFinite(result.probe?.format?.duration) ? Math.max(0, result.probe.format.duration) : 0}),
        });
        if (!response.ok || !response.body?.getReader) return signal.aborted || leaving ? null : result;
        const reader = response.body.getReader();
        const decoder = new TextDecoder();
        let pending = '';
        while (!controller.signal.aborted) {
            const {done, value} = await reader.read();
            if (done) break;
            pending += decoder.decode(value, {stream: true});
            if (pending.length > 16384) break;
            let newline;
            while ((newline = pending.indexOf('\n')) !== -1) {
                const status = JSON.parse(pending.slice(0, newline));
                pending = pending.slice(newline + 1);
                if (status.state === 'loading' || status.state === 'waiting') ui.update(status);
            }
        }
    } catch (_) {
        // Missing helper, cancellation and unavailable sources retain normal play.
    } finally {
        clearTimeout(timeout);
        controller.abort();
        signal.removeEventListener('abort', abort);
        ui.remove();
    }
    return signal.aborted || leaving ? null : result;
}

module.exports = preload;
module.exports.eligible = eligible;
