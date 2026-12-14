const React = require('react');

const buttonStyle = {
    padding: '.55rem .8rem', borderRadius: '.45rem', background: '#373146',
    color: 'white', fontSize: '1rem', fontWeight: 600, cursor: 'pointer',
};

function TVBatchDownload({ id, season }) {
    const [message, setMessage] = React.useState('');
    const pending = React.useRef(false);
    async function queue(wholeShow) {
        if (pending.current) return;
        pending.current = true;
        const label = wholeShow ? 'Entire series' : 'Season ' + season;
        setMessage(label + ' · checking episodes…');
        try {
            const response = await fetch('/tv-download-batch', {
                method: 'POST', headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(wholeShow ? { id } : { id, season }),
            });
            const result = await response.json();
            if (!response.ok) throw Error(result.error || 'DownloadLocal is unavailable. Try again.');
            const parts = [];
            for (const [key, status] of [['queued', 'queued'], ['pending', 'already queued'],
                ['downloading', 'downloading'], ['complete', 'downloaded'], ['unreleased', 'not yet released']]) {
                const n = result[key];
                if (n > 0) parts.push(n + (n === 1 ? ' episode ' : ' episodes ') + status);
            }
            setMessage(label + ' · ' + (parts.length ? parts.join(' · ') + '.' : 'No eligible episodes found.'));
        } catch (error) {
            setMessage(error.message || 'Could not reach DownloadLocal.');
        } finally {
            pending.current = false;
        }
    }
    return (
        <div data-tv-download-row="" style={{margin: '0 1.5rem .8rem'}}>
            <div style={{display: 'flex', flexWrap: 'wrap', gap: '.6rem'}}>
                {season > 0 && <button type="button" style={buttonStyle} onClick={() => queue(false)}>Download season {season}</button>}
                <button type="button" style={buttonStyle} onClick={() => queue(true)}>Download entire series</button>
            </div>
            {message && <div role="status" style={{marginTop: '.45rem', color: 'white'}}>{message}</div>}
        </div>
    );
}
module.exports = TVBatchDownload;
