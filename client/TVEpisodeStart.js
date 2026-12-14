// Keep next-episode intent in memory so refreshing or reopening a title resumes normally.
let sequence = 0;
let pending = null;

function nextEpisode(videoId) {
    pending = { videoId, token: ++sequence, initialOffset: null };
    return { tvNextEpisode: pending.token };
}

function startTime(routeState, selectedId, libraryState, isEpg) {
    if (isEpg || !libraryState || !selectedId || libraryState.video_id !== selectedId) return 0;
    const offset = libraryState.timeOffset;
    if (pending && pending.videoId === selectedId && routeState?.tvNextEpisode === pending.token) {
        // Subtitle discovery or a preload retry can reload the stream before
        // the core has replaced the old bookmark with this episode's progress.
        if (pending.initialOffset === null) pending.initialOffset = offset;
        if (pending.initialOffset === offset) return 0;
        pending = null;
    }
    return offset;
}

module.exports = { nextEpisode, startTime };
