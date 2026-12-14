// Owner TV adaptation for Stremio Web. No TV credentials are present here.
const React = require('react');
const diagnostics = require('./TVDiagnostics');

function TVRemoteBar({ state, menusOpen, active, onPlayPause, onSeek, onCaptions, onAudio, onBrowse, onCloseMenus }) {
    const [shown, setShown] = React.useState(true);
    const bar = React.useRef(null);
    const lastButton = React.useRef(0);
    const timer = React.useRef(null);
    const actions = React.useRef({});
    actions.current = { onPlayPause, onSeek, onCaptions, onAudio, onBrowse, onCloseMenus };
    const emit = React.useCallback((kind, message) => {
        if (!diagnostics.enabled) return;
        const el = document.querySelector('video');
        const data = { kind, message, video: {
            source: 'stremio-tv', time: el?.currentTime ?? null,
            duration: Number.isFinite(el?.duration) ? el.duration : null,
            paused: el?.paused, readyState: el?.readyState,
            width: el?.videoWidth, height: el?.videoHeight,
            frames: el?.getVideoPlaybackQuality?.().totalVideoFrames,
            audioDecodedBytes: el?.webkitAudioDecodedByteCount,
            error: el?.error ? { code: el.error.code } : null,
        } };
        fetch('/event', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(data) }).catch(() => {});
    }, []);
    const reveal = React.useCallback(() => {
        setShown(true);
        clearTimeout(timer.current);
        if (state.paused === false) timer.current = setTimeout(() => setShown(false), 7000);
    }, [state.paused]);
    React.useEffect(() => {
        if (!active || !shown || menusOpen) return;
        const frame = requestAnimationFrame(() => bar.current?.querySelectorAll('button')[lastButton.current]?.focus());
        return () => cancelAnimationFrame(frame);
    }, [active, shown, menusOpen]);
    React.useEffect(() => {
        reveal();
        const interval = diagnostics.enabled ? setInterval(() => emit('stremio-player-state'), 5000) : null;
        return () => { clearInterval(interval); clearTimeout(timer.current); };
    }, [emit, reveal]);
    React.useEffect(() => {
        if (!active) return;
        const keydown = (e) => {
            if (document.querySelector('.tv-preload')) return;
            const back = ['Escape', 'Backspace', 'BrowserBack', 'GoBack'].includes(e.key) || [461, 10009].includes(e.keyCode);
            if (back && (menusOpen || shown)) {
                e.preventDefault();
                e.stopImmediatePropagation();
                if (menusOpen) {actions.current.onCloseMenus(); reveal();}
                else setShown(false);
                return;
            }
            if (menusOpen) return;
            if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
            if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Enter', 'MediaPlayPause'].includes(e.key)) return;
            e.preventDefault();
            e.stopImmediatePropagation();
            if (e.repeat && ['Enter', 'MediaPlayPause'].includes(e.key)) return;
            emit('stremio-remote-key', e.key);
            if (e.key === 'MediaPlayPause' || (!shown && e.key === 'Enter')) {
                actions.current.onPlayPause();
                reveal();
                return;
            }
            const buttons = Array.from(bar.current?.querySelectorAll('button') || []);
            if (e.key === 'ArrowDown') {
                setShown(false);
            } else if (!shown || e.key === 'ArrowUp') {
                reveal();
            } else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
                reveal();
                const index = buttons.indexOf(document.activeElement);
                const step = e.key === 'ArrowLeft' ? -1 : 1;
                const next = index < 0 ? lastButton.current : Math.min(buttons.length - 1, Math.max(0, index + step));
                buttons[next]?.focus();
            } else if (e.key === 'Enter') {
                reveal();
                if (buttons.includes(document.activeElement)) document.activeElement.click();
                else actions.current.onPlayPause();
            }
        };
        window.addEventListener('keydown', keydown, true);
        return () => window.removeEventListener('keydown', keydown, true);
    }, [active, menusOpen, shown, reveal, emit]);
    if (!active || menusOpen || !shown) return null;
    const button = (text, handler, key = text) => <button key={key} type="button" onClick={handler}>{text}</button>;
    return <div ref={bar} className="tv-remote-bar" role="toolbar" aria-label="TV remote controls"
        onFocus={e => { lastButton.current = Array.from(bar.current.children).indexOf(e.target); }}>
        {button(state.paused ? 'Play' : 'Pause', onPlayPause, 'play-pause')}
        {button('−10 s', () => onSeek(Math.max(0, (state.time || 0) - 10000)))}
        {button('+10 s', () => onSeek(Math.min(state.duration || Infinity, (state.time || 0) + 10000)))}
        {button('Captions', () => {setShown(false); onCaptions();})}
        {button('Audio', () => {setShown(false); onAudio();})}
        {button('Browse', onBrowse)}
        {button('Home', () => {location.assign('/launcher.html');})}
    </div>;
}

module.exports = TVRemoteBar;
