// Record activity without sending the player's encoded stream or provider URL.
(() => {
    function report() {
        const parts = location.hash.split('?')[0].split('/');
        if (parts[1] !== 'player') return;
        const video = document.querySelector('video');
        const watching = video && !video.paused && !video.ended && video.currentTime > 0;
        const id = decodeURIComponent(parts[7] || parts[6] || '');
        fetch('/archive-playback', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({id: watching && /^tt\d+(?::\d+:\d+)?$/.test(id) ? id : ''})}).catch(() => {});
    }
    window.addEventListener('hashchange', report);
    document.addEventListener('playing', report, true);
    setInterval(report, 15000);
})();
