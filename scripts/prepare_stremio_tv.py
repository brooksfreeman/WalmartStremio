#!/usr/bin/env python3
"""Apply the documented TV adaptations to the pinned local Stremio source tree."""
from pathlib import Path
import difflib
import json
import shutil

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / ".private/stremio-tv-src"


def replace(path, old, new):
    value = path.read_text()
    if new in value:
        return
    if value.count(old) != 1:
        raise RuntimeError(f"Expected one patch location in {path.name}")
    path.write_text(value.replace(old, new))


def dependency_patch(path, old, new, record):
    original = path.read_text()
    if new in original:
        return
    if original.count(old) != 1:
        raise RuntimeError(f'Unexpected dependency patch location: {path.name}')
    updated = original.replace(old, new)
    temp = path.with_suffix('.js.tv-new')
    temp.write_text(updated)
    temp.replace(path)
    (ROOT / 'research/reviews' / record).write_text(''.join(difflib.unified_diff(
        original.splitlines(True), updated.splitlines(True), fromfile=path.name, tofile=path.name)))


def prepare_batch_download():
    folder = SOURCE / 'src/routes/MetaDetails/VideosList'
    shutil.copyfile(ROOT / 'client/TVBatchDownload.js', folder / 'TVBatchDownload.js')
    replace(folder / 'VideosList.js', "const SeasonsBar = require('./SeasonsBar');",
            "const SeasonsBar = require('./SeasonsBar');\nconst TVBatchDownload = require('./TVBatchDownload');")
    anchor = '                            <SearchBar\n'
    replace(folder / 'VideosList.js', anchor,
            "                            {metaItem.content.content.type === 'series' && /^tt[0-9]+$/.test(metaItem.content.content.id) && (\n"
            "                                <TVBatchDownload key={metaItem.content.content.id + ':' + selectedSeason} id={metaItem.content.content.id} season={selectedSeason} />\n"
            "                            )}\n" + anchor)


def prepare_local_stream_order():
    listing = SOURCE / 'src/routes/MetaDetails/StreamsList/StreamsList.js'
    replace(listing, 'streams.content.content.map((stream) => ({', """streams.content.content.map((stream, sourceIndex) => ({
                        sourceKey: JSON.stringify([streams.addon.transportUrl, sourceIndex]),
                        completedLocal: streams.addon.manifest.id === 'community.local.download-and-watch' &&
                            stream.name === '🏠 Your server',""")
    replace(listing, 'Object.values(streamsByAddon).map(({ streams }) => streams).flat(1)',
            """Object.values(streamsByAddon).flatMap(({ streams }) => streams)
                .sort((a, b) => Number(b.completedLocal) - Number(a.completedLocal))""")
    replace(listing, 'filteredStreams.map((stream, index) => (', 'filteredStreams.map((stream) => (')
    replace(listing, 'key={index}', 'key={stream.sourceKey}')


def main():
    prepare_local_stream_order()
    prepare_batch_download()
    player = SOURCE / "src/routes/Player/Player.js"
    shutil.copyfile(ROOT / 'client/TVEpisodeStart.js', player.parent / 'TVEpisodeStart.js')
    replace(player, "const { useParams, useNavigate } = require('react-router');",
            "const { useParams, useNavigate, useLocation } = require('react-router');\nconst TVEpisodeStart = require('./TVEpisodeStart');")
    replace(player, '    const navigate = useNavigate();',
            '    const navigate = useNavigate();\n    const { state: routeState } = useLocation();')
    # Only the direct player transition starts an episode automatically. The
    # streams-list fallback and ordinary library selections retain resume.
    for indent in (20, 16):
        line = ' ' * indent + 'navigate(toPath(deepLinks.player), { replace: true });'
        replace(player, '\n' + line, '\n' + line.replace('replace: true', 'replace: true, state: TVEpisodeStart.nextEpisode(player.nextVideo.id)'))
    replace(player, '    }, [navigate, goBack]);', '    }, [navigate, goBack, player.nextVideo]);')
    replace(player, """time: !isEpg && player.libraryItem !== null &&
                    player.selected.streamRequest !== null &&
                    player.selected.streamRequest.path !== null &&
                    player.libraryItem.state.video_id === player.selected.streamRequest.path.id ?
                    player.libraryItem.state.timeOffset
                    :
                    0,""", """time: TVEpisodeStart.startTime(routeState, player.selected.streamRequest?.path?.id, player.libraryItem?.state, isEpg),""")
    replace(player, 'forceTranscoding: forceTranscoding || casting,',
            "forceTranscoding: forceTranscoding || casting,\n                audioCodecs: ['aac'],\n                maxAudioChannels: 2,")
    replace(player, "const ControlBar = require('./ControlBar');", "const ControlBar = require('./ControlBar');\nconst TVRemoteBar = require('./TVRemoteBar');")
    if '<TVRemoteBar' not in player.read_text():
        replace(player, "            <Indicator\n", "            <TVRemoteBar state={video.state} menusOpen={menusOpen} active={routeFocused}\n                onPlayPause={onPlayPause} onSeek={onSeekRequested}\n                onCaptions={toggleSubtitlesMenu} onAudio={toggleAudioMenu}\n                onBrowse={() => navigate('/')} onCloseMenus={closeMenus} />\n            <Indicator\n")
    elif 'onCloseMenus={closeMenus}' not in player.read_text():
        replace(player, "onBrowse={() => navigate('/')} />", "onBrowse={() => navigate('/')} onCloseMenus={closeMenus} />")
    shutil.copyfile(ROOT / "client/TVRemoteBar.js", player.parent / "TVRemoteBar.js")
    shutil.copyfile(ROOT / 'client/TVDiagnostics.js', player.parent / 'TVDiagnostics.js')
    shutil.copyfile(ROOT / 'client/TVDiagnostics.js', SOURCE / 'src/TVDiagnostics.js')
    shutil.copyfile(ROOT / 'client/useTVSubtitleDefault.js', player.parent / 'useTVSubtitleDefault.js')
    subtitles = player.parent / 'useSubtitles.ts'
    replace(subtitles, "const withFallbackLabels =", "const useTVSubtitleDefault = require('./useTVSubtitleDefault');\n\nconst withFallbackLabels =")
    replace(subtitles, '    const toast = useToast();',
            '    const toast = useToast();\n    const tvSubtitleDefault = useTVSubtitleDefault(video.state.stream);')
    replace(subtitles, '        const subtitlesEnabled = player.streamState?.subtitlesEnabled;\n\n        if (subtitlesEnabled === false || (!subtitlesEnabled && settings.subtitlesLanguage === null)) {',
            '''        const subtitlesEnabled = true;

        if (!tvSubtitleDefault.ready || !tvSubtitleDefault.enabled) {''')
    replace(subtitles, '        const candidates = buildCandidates(player.streamState?.subtitleTrack, subtitlesEnabled, settings.subtitlesLanguage);',
            '        const candidates = buildCandidates(player.streamState?.subtitleTrack, subtitlesEnabled, settings.subtitlesLanguage || CONSTANTS.DEFAULT_SUBTITLES_LANGUAGE);')
    replace(subtitles, '        player.streamState,\n        settings.subtitlesLanguage,',
            '        player.streamState,\n        tvSubtitleDefault.ready,\n        tvSubtitleDefault.enabled,\n        settings.subtitlesLanguage,')
    route = SOURCE / 'src/router/Route/Route.js'
    replace(route, "        <div className={'route-container'}>", """        <div className={'route-container'} data-tv-route={focused ? 'active' : 'background'}
            inert={focused ? undefined : ''} onFocusCapture={rememberFocus}>""")
    replace(route, 'const Route = ({ component, focused }) => {', """const Route = ({ component, focused }) => {
    const previousControl = React.useRef(null);
    const rememberFocus = event => {
        if (focused && event.target.matches('[data-tv-focus="true"]')) previousControl.current = event.target;
    };
    React.useLayoutEffect(() => {
        const control = previousControl.current;
        if (focused && control?.isConnected && control.getClientRects().length &&
            !control.closest('[inert], [aria-hidden="true"]')) control.focus({ preventScroll: true });
    }, [focused]);""")
    shutil.copyfile(ROOT / "client/TVRuntime.js", SOURCE / 'src/TVRuntime.js')
    # The pinned frontend processes LESS through CSS modules. Keep the DOM
    # overlay's selectors global rather than hashing its literal class names.
    (SOURCE / 'src/TVPreload.less').write_text(':global {\n' + (ROOT / 'client/TVPreload.css').read_text() + '\n}\n')
    shutil.copyfile(ROOT / 'client/TVAddonImport.js', SOURCE / 'src/App/TVAddonImport.js')
    shutil.copyfile(ROOT / 'client/TVAddonSync.js', SOURCE / 'src/App/TVAddonSync.js')
    shutil.copyfile(ROOT / 'client/TVAddonManager.js', SOURCE / 'src/App/TVAddonManager.js')
    shutil.copyfile(ROOT / 'client/TVGuestSettings.js', SOURCE / 'src/App/TVGuestSettings.js')
    shutil.copyfile(ROOT / 'client/TVServerSelection.js', SOURCE / 'src/App/TVServerSelection.js')
    search = SOURCE / 'src/components/NavBar/HorizontalNavBar/SearchBar/SearchBar.js'
    shutil.copyfile(ROOT / 'client/TVSearchKeyboard.js', search.parent / 'TVSearchKeyboard.js')
    replace(search, "const styles = require('./styles');", "const styles = require('./styles');\nconst TVSearchKeyboard = require('./TVSearchKeyboard');")
    replace(search, "    const searchInputRef = React.useRef(null);", "    const [keyboardOpen, setKeyboardOpen] = React.useState(false);\n    const searchInputRef = React.useRef(null);")
    if '        searchInputRef.current?.blur();' in search.read_text():
        replace(search, '        searchInputRef.current?.blur();', '        requestAnimationFrame(() => searchInputRef.current?.focus());')
    replace(search, '    const queryInputClear = React.useCallback(() => {', '''    const closeTVKeyboard = React.useCallback(() => {
        setKeyboardOpen(false);
        requestAnimationFrame(() => searchInputRef.current?.focus());
    }, []);
    const submitTVKeyboard = React.useCallback(() => {
        setSearchParams({search: currentQuery});
        closeHistory();
        closeTVKeyboard();
    }, [currentQuery, setSearchParams, closeHistory, closeTVKeyboard]);

    const queryInputClear = React.useCallback(() => {''')
    if '                        onFocus={() => setKeyboardOpen(true)}' in search.read_text():
        replace(search, '                        onFocus={() => setKeyboardOpen(true)}', '                        data-tv-search="true"')
    replace(search, '                        onClick={openHistory}', '                        onClick={() => {openHistory(); setKeyboardOpen(true);}}\n                        data-tv-search="true"')
    replace(search, '            searchInputRef.current.focus();', '            searchInputRef.current.focus();\n            setKeyboardOpen(true);')
    keyboard_props = """{keyboardOpen && routeFocused && active && <TVSearchKeyboard value={currentQuery}
                onChange={value => {setCurrentQuery(value); openHistory();}}
                onSuggestions={() => {
                    const menu = containerRef.current?.querySelector('[data-tv-search-matches]');
                    const match = menu?.querySelector('[data-tv-suggestions] a[href]') || menu?.querySelector('a[href]');
                    if (!match) return;
                    setKeyboardOpen(false);
                    match.setAttribute('data-tv-focus', 'true');
                    match.focus({preventScroll: true});
                    match.scrollIntoView({block: 'nearest'});
                }}
                onSubmit={submitTVKeyboard} onClose={closeTVKeyboard} />}"""
    if '{keyboardOpen && <TVSearchKeyboard' in search.read_text():
        replace(search, """{keyboardOpen && <TVSearchKeyboard value={currentQuery} onChange={setCurrentQuery}
                onSubmit={submitTVKeyboard} onClose={closeTVKeyboard} />}""", keyboard_props)
    elif keyboard_props not in search.read_text():
        anchor = '            {\n                currentQuery.length > 0 ?'
        replace(search, anchor, '            ' + keyboard_props + '\n' + anchor)
    replace(search, "<div className={styles['menu-container']}>", "<div className={styles['menu-container']} data-tv-search-matches>")
    replace(search, "localSearch?.items?.length ?\n                                <div className={styles['items']}>",
            "localSearch?.items?.length ?\n                                <div className={styles['items']} data-tv-suggestions>")
    app = SOURCE / 'src/App/App.js'
    replace(app, "const SearchParamsHandler = require('./SearchParamsHandler');", "const SearchParamsHandler = require('./SearchParamsHandler');\nconst TVAddonImport = require('./TVAddonImport');")
    replace(app, '                                    <SearchParamsHandler />', '                                    <SearchParamsHandler />\n                                    <TVAddonImport />')
    replace(app, "const TVAddonImport = require('./TVAddonImport');", "const TVAddonImport = require('./TVAddonImport');\nconst TVAddonManager = require('./TVAddonManager');")
    replace(app, '                                    <TVAddonImport />', '                                    <TVAddonImport />\n                                    <TVAddonManager />')
    replace(app, "const TVAddonManager = require('./TVAddonManager');", "const TVAddonManager = require('./TVAddonManager');\nconst TVGuestSettings = require('./TVGuestSettings');")
    replace(app, '                                    <TVAddonManager />', '                                    <TVAddonManager />\n                                    <TVGuestSettings />')
    # A changed page origin may start with the TV loopback engine or a saved
    # former PC address. Move only those local selections to this page's host.
    handler = SOURCE / 'src/App/SearchParamsHandler.js'
    replace(handler, "const React = require('react');", "const React = require('react');\nconst shouldUsePageEngine = require('./TVServerSelection');")
    replace(handler, '    const onConfirm = React.useCallback(() => {', """    const checkedGuestServer = React.useRef(false);
    React.useEffect(() => {
        if (checkedGuestServer.current) return;
        checkedGuestServer.current = true;
        const selected = normalize(profile.settings.streamingServerUrl);
        const host = new URL(window.location.origin);
        if (host.protocol !== 'http:' || loopback(host)) return;
        host.port = '11470';
        (async () => {
            let previousPcIps = [];
            try {
                const response = await fetch('/network-config', {cache: 'no-store'});
                if (response.ok) {
                    const config = await response.json();
                    previousPcIps = config.previous_pc_ips;
                }
            } catch (_) { /* The default local selection still has a safe page-host fallback. */ }
            if (shouldUsePageEngine(selected, window.location.origin, previousPcIps,
                    DEFAULT_STREAMING_SERVER_URLS, streamingServerUrl) &&
                    normalize(profile.settings.streamingServerUrl) === selected) {
                apply(host.href, { save: true, notify: false });
            }
        })();
    }, [apply, profile.auth, profile.settings.streamingServerUrl, streamingServerUrl]);

    const onConfirm = React.useCallback(() => {""")
    replace(SOURCE / 'src/core/createTransport.ts', "return bridge.call(['analytics'], [event, location.hash]);", "return Promise.resolve(); // Owner build: do not send route/addon URLs as analytics.")
    replace(SOURCE / 'src/index.js', "const Bowser = require('bowser');", "require('./TVRuntime');\nconst Bowser = require('bowser');")
    replace(SOURCE / 'src/common/Platform/device.ts',
            "const supportsViewTransitions = !(os === 'linux' && bowser.getEngineName() === 'WebKit');",
            "const supportsViewTransitions = !/VIZIO|SmartCast|Conjure/i.test(userAgent) && !(os === 'linux' && bowser.getEngineName() === 'WebKit');")
    board = SOURCE / 'src/routes/Board/Board.js'
    replace(board, '            <EventModal />', '            {/* Seasonal promotion omitted in owner TV build. */}')
    mime_file = SOURCE / "node_modules/@stremio/stremio-video/src/HTMLVideo/getContentType.js"
    streaming = mime_file.parent.parent / 'withStreamingServer'
    # Dependency hardlinks must be replaced rather than edited in place.
    preload_copy = streaming / 'TVPreload.js.tv-new'
    shutil.copyfile(ROOT / 'client/TVPreload.js', preload_copy)
    preload_copy.replace(streaming / 'TVPreload.js')
    wrapper = streaming / 'withStreamingServer.js'
    dependency_patch(wrapper, "var convertStream = require('./convertStream');",
        "var convertStream = require('./convertStream');\nvar tvPreload = require('./TVPreload');", 'stremio-preload-import.patch')
    dependency_patch(wrapper, '        var embeddedASSDiscovery = null;',
        '        var embeddedASSDiscovery = null;\n        var tvPreloadController = null;', 'stremio-preload-controller.patch')
    dependency_patch(wrapper, '                        loadArgs = commandArgs;',
        '                        loadArgs = commandArgs;\n                        var preloadSignal = (tvPreloadController = new AbortController()).signal;', 'stremio-preload-signal.patch')
    dependency_patch(wrapper,
        '''                            .then(function(result) {
                                if (commandArgs !== loadArgs) {
                                    return;
                                }

                                video.dispatch({''',
        '''                            .then(function(result) {
                                if (commandArgs !== loadArgs) return result;
                                return tvPreload(result, commandArgs, preloadSignal);
                            })
                            .then(function(result) {
                                if (!result || commandArgs !== loadArgs) {
                                    return;
                                }

                                video.dispatch({''', 'stremio-preload-before-play.patch')
    dependency_patch(wrapper, "                case 'unload': {\n                    if (embeddedASSDiscovery)",
        "                case 'unload': {\n                    if (tvPreloadController) tvPreloadController.abort();\n                    tvPreloadController = null;\n                    if (embeddedASSDiscovery)", 'stremio-preload-cancel.patch')
    dependency_patch(mime_file.parent / 'hlsConfig.js',
        '    backBufferLength: 30,\n    maxBufferLength: 50,\n    maxMaxBufferLength: 80,',
        '    backBufferLength: 15,\n    maxBufferLength: 90,\n    maxMaxBufferLength: 120,\n    maxBufferSize: 64 * 1024 * 1024,', 'stremio-playback-buffer.patch')
    dependency_patch(mime_file.parent / 'hlsConfig.js', 'maxBufferHole: 0,',
        'maxBufferHole: 0.1,', 'stremio-buffer-hole.patch')
    dependency_patch(mime_file.parent / 'hlsConfig.js',
        'retryDelayMs: 0,\n                maxRetryDelayMs: 15',
        'retryDelayMs: 500,\n                maxRetryDelayMs: 8000', 'stremio-timeout-backoff.patch')
    dependency_patch(mime_file.parent / 'hlsConfig.js',
        'retryDelayMs: 1000,\n                maxRetryDelayMs: 15',
        'retryDelayMs: 1000,\n                maxRetryDelayMs: 8000', 'stremio-error-backoff.patch')
    dependency_patch(mime_file.parent / 'hlsConfig.js', 'enableWorker: true,', 'enableWorker: false,', 'stremio-hls-worker.patch')
    dependency_patch(mime_file.parent / 'HTMLVideo.js',
        'hls.on(Hls.Events.ERROR, function(_event, data) {',
        '''hls.on(Hls.Events.ERROR, function(_event, data) {
                                    if (hls !== activeHls) return;
                                    var note = [data.type, data.details, data.error && data.error.message].filter(Boolean).join(': ').replace(/https?:\\/\\/\\S+/g, '[URL omitted]').slice(0, 700);
                                    fetch('/event', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({kind: 'stremio-hls-error', message: note})}).catch(function() {});''',
        'stremio-hls-errors.patch')
    original = mime_file.read_text()
    new = original.replace("return resp.headers.get('content-type');", "const mime = (resp.headers.get('content-type') || '').split(';')[0].trim().toLowerCase();\n            return ['audio/mpegurl', 'audio/x-mpegurl', 'application/x-mpegurl', 'application/mpegurl'].includes(mime) ? 'application/vnd.apple.mpegurl' : mime;")
    if new != original:
        # Replace the file inode: do not modify a pnpm store hardlink in place.
        temp = mime_file.with_suffix('.js.tv-new')
        temp.write_text(new)
        temp.replace(mime_file)
        diff = ''.join(difflib.unified_diff(original.splitlines(True), new.splitlines(True), fromfile='HTMLVideo/getContentType.js', tofile='HTMLVideo/getContentType.js'))
        (ROOT / 'research/reviews/stremio-mime-normalization.patch').write_text(diff)
    webpack = SOURCE / "webpack.config.js"
    replace(webpack, "'stremio-router': path.resolve(__dirname, 'src', 'router')", "'stremio-router': path.resolve(__dirname, 'src', 'router'),\n            'hls.js': path.resolve(__dirname, '../../web/vendor/hls.min.js')")
    replace(webpack, "SERVICE_WORKER_DISABLED: false,", "SERVICE_WORKER_DISABLED: true,")
    index = SOURCE / 'src/index.html'
    html = index.read_text()
    html = '\n'.join(line for line in html.splitlines() if 'cast_sender.js' not in line and 'appleid.auth.js' not in line) + '\n'
    if '/archive-playback.js' not in html:
        html = html.replace('</body>', '<script defer src="/archive-playback.js"></script></body>')
    index.write_text(html)
    print('Prepared local Stremio frontend: TV controls, PC preloading, HLS buffering/MIME fixes, no service worker.')


if __name__ == '__main__':
    main()
