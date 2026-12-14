// Explicit opt-in for troubleshooting; normal playback sends no polling events.
const enabled = new URLSearchParams(location.search).get('tvDiagnostics') === '1';
module.exports = {enabled};
