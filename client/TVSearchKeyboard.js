const React = require('react');
const { createPortal } = require('react-dom');

const rows = ['1234567890', 'qwertyuiop', "asdfghjkl'", 'zxcvbnm-./'];

function TVSearchKeyboard({ value, onChange, onSubmit, onClose, onSuggestions }) {
    const ref = React.useRef(null);
    React.useEffect(() => {
        ref.current?.querySelector('[data-letter="q"]')?.focus();
        const back = e => {
            if (['Escape', 'Backspace', 'BrowserBack', 'GoBack'].includes(e.key) || [461, 10009].includes(e.keyCode)) {
                e.preventDefault(); e.stopImmediatePropagation(); onClose();
            }
        };
        window.addEventListener('keydown', back, true);
        return () => window.removeEventListener('keydown', back, true);
    }, [onClose]);

    const type = key => onChange((value + key).slice(0, 200));
    return createPortal(<div ref={ref} className="tv-search-keyboard" role="dialog" aria-modal="true"
        aria-label="TV search keyboard" onFocus={e => e.target.setAttribute('data-tv-focus', 'true')}
        onKeyDown={e => {
            if (e.key === 'ArrowUp' && e.target.closest('[data-tv-keyboard-top]')) {
                e.preventDefault();
                e.stopPropagation();
                if (!e.repeat) onSuggestions();
            }
        }}>
        <div className="tv-search-query">{value || 'Type a title'}</div>
        {rows.map((row, index) => <div key={row} className="tv-key-row" data-tv-keyboard-top={index === 0 ? '' : undefined}>
            {Array.from(row, key => <button type="button" key={key} data-letter={key}
                onClick={() => type(key)}>{key.toUpperCase()}</button>)}
            {index === 0 && <button type="button" aria-label="Backspace" onClick={() => onChange(value.slice(0, -1))}>⌫</button>}
        </div>)}
        <div className="tv-key-row tv-key-actions">
            <button type="button" onClick={() => onChange('')}>Clear</button>
            <button type="button" className="tv-space-key" onClick={() => type(' ')}>Space</button>
            <button type="button" onClick={onSubmit}>Search</button>
            <button type="button" onClick={onClose}>Close</button>
        </div>
        <div className="tv-key-hint">↑ from number row for suggestions</div>
    </div>, document.body);
}

module.exports = TVSearchKeyboard;
