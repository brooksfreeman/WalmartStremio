// Local diagnostics for the owner TV build. Never record route parameters,
// addon URLs, stream URLs, account data, or browser storage.
require('./TVPreload.less');
const diagnostics = require('./TVDiagnostics');
function safeMessage(value) {
    return String(value || '').replace(/https?:\/\/\S+/g, '[URL omitted]').slice(0, 700);
}

function report(kind, message) {
    if (!diagnostics.enabled) return;
    fetch('/event', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ kind, message: safeMessage(message) }),
        keepalive: true,
    }).catch(() => {});
}

window.addEventListener('error', e => {
    let file = '';
    try { file = new URL(e.filename).pathname.split('/').pop(); } catch (_) {}
    report('stremio-js-error', `${e.message}; file=${file}; line=${e.lineno}; column=${e.colno}`);
});
window.addEventListener('unhandledrejection', e => report('stremio-rejection', e.reason?.message || e.reason));
function routeReport() {
    if (!diagnostics.enabled) return;
    const route = location.hash.split('/')[1]?.split('?')[0];
    const name = ['player', 'discover', 'library', 'addons', 'settings', 'search', 'intro'].includes(route) ? route : 'board-or-other';
    report('stremio-route', name);
    setTimeout(() => report('stremio-route-ready', `${name}; app children=${document.getElementById('app')?.childElementCount || 0}; video=${!!document.querySelector('video')}`), 3000);
}
window.addEventListener('hashchange', routeReport);
routeReport();

// No floating Home link: React Router can navigate with pushState without a
// hashchange event, leaving a route-hidden link visible over video. The player
// control bar provides a Home action when shown; physical TV Home stays normal.
const isPlayerRoute = () => /^#\/player(?:[/?]|$)/.test(location.hash);

// The desktop app's custom div buttons do not acquire focus on this TV.
// Keep native player/menu handling; supply spatial focus for pages and dialogs.
const style = document.createElement('style');
style.textContent = '[data-tv-focus="true"]:focus{outline:4px solid #fff!important;outline-offset:3px!important;box-shadow:0 0 0 7px #7352be!important}';
document.head.appendChild(style);
const visible = (el, r = el.getBoundingClientRect()) => {
    return r.width > 1 && r.height > 1 && getComputedStyle(el).visibility !== 'hidden' && !el.closest('[aria-hidden="true"], [inert]');
};
function focusControl(target) {
    target.setAttribute('data-tv-focus', 'true');
    target.focus({preventScroll: true});
    target.scrollIntoView({behavior: 'instant', block: 'nearest', inline: 'nearest'});
}

// Explicit neighbors for the download row keep it reachable when TV font sizes
// wrap its buttons or spatial navigation lands directly on the episode search.
function downloadNeighbor(active, key) {
    const list = active.closest('[class*="videos-list-container"]');
    const row = list?.querySelector('[data-tv-download-row]');
    if (!row) return null;
    const buttons = Array.from(row.querySelectorAll('button'));
    const seasonBar = list.querySelector('[class*="seasons-bar-container"]');
    const seasonLabel = seasonBar?.querySelector('[class*="seasons-popup-label-container"]');
    const seasonButton = seasonLabel?.matches('[tabindex]') ? seasonLabel : seasonLabel?.querySelector('[tabindex]');
    const search = list.querySelector('input');
    const firstEpisode = list.querySelector('[class*="video-container"][tabindex]');
    const index = buttons.indexOf(active);
    if (index >= 0) {
        if (key === 'ArrowRight') return buttons[index + 1] || null;
        if (key === 'ArrowLeft') return buttons[index - 1] || null;
        if (key === 'ArrowUp') return seasonButton;
        if (key === 'ArrowDown') return search || firstEpisode;
    }
    if (key === 'ArrowDown' && seasonBar?.contains(active) &&
        (active === seasonButton || active.matches('[data-action="prev"],[data-action="next"]'))) return buttons[0];
    if (key === 'ArrowUp' && (active === search || active === firstEpisode)) return buttons[0];
    return null;
}

window.addEventListener('keydown', e => {
    const back = ['Backspace', 'BrowserBack', 'GoBack'].includes(e.key) || [461, 10009].includes(e.keyCode);
    if (!back && !['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Enter'].includes(e.key)) return;
    const dialogs = Array.from(document.querySelectorAll('[role="dialog"], [class*="modal-dialog-container"]')).filter(el => visible(el));
    const scope = dialogs.at(-1) || document.querySelector('[data-tv-route="active"]') || document;
    if (!dialogs.length && isPlayerRoute()) return;
    const active = document.activeElement;
    if (!dialogs.length && scope.contains(active) && e.key.startsWith('Arrow')) {
        const neighbor = downloadNeighbor(active, e.key);
        if (neighbor && visible(neighbor)) {
            e.preventDefault(); e.stopImmediatePropagation();
            focusControl(neighbor);
            return;
        }
    }
    // Let the keyboard hand focus to its own search bar's live results.
    if (e.key === 'ArrowUp' && scope.contains(active) && active.closest('[data-tv-keyboard-top]')) return;
    const matchGroup = active.closest('[data-tv-search-matches]');
    if (matchGroup && scope.contains(active) && ['ArrowUp', 'ArrowDown'].includes(e.key)) {
        const matches = Array.from(matchGroup.querySelectorAll('a[href]'));
        const index = matches.indexOf(active);
        if (index >= 0) {
            e.preventDefault(); e.stopImmediatePropagation();
            const next = index + (e.key === 'ArrowUp' ? -1 : 1);
            if (matches[next]) focusControl(matches[next]);
            else if (next === matches.length && !e.repeat) {
                matchGroup.parentElement.querySelector('[data-tv-search="true"]')?.click();
            }
            return;
        }
    }
    const edit = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName);
    if (edit && !document.activeElement?.matches('[data-tv-search="true"]')) return;
    if (back && dialogs.length) {
        e.preventDefault(); e.stopImmediatePropagation();
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true }));
        return;
    }
    if (back && ['#/', '#', ''].includes(location.hash)) {
        e.preventDefault(); e.stopImmediatePropagation();
        location.assign('/launcher.html');
        return;
    }
    if (!['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Enter'].includes(e.key)) return;
    const selector = 'button,a[href],input:not([type="file"]),textarea,select,[tabindex]:not([tabindex="-1"])';
    const enabled = el => !el.disabled && !el.classList.contains('disabled') &&
        el.getAttribute('aria-disabled') !== 'true' && el.getAttribute('type') !== 'file';
    if (e.key === 'Enter' && scope.contains(active) && active.matches(selector) && enabled(active) && visible(active)) {
        e.preventDefault(); e.stopImmediatePropagation();
        if (!e.repeat) active.click();
        return;
    }
    // Catalog shelves have a known order. The adjacent poster needs one
    // visibility check even when there are hundreds of controls on the board.
    const horizontal = e.key === 'ArrowLeft' || e.key === 'ArrowRight';
    if (horizontal && scope.contains(active) && active.matches('[class*="meta-item-link"]')) {
        const card = active.closest('[class*="meta-item-container"]');
        if (card?.parentElement?.matches('[class*="meta-items-container"]')) {
            const sibling = e.key === 'ArrowLeft' ? card.previousElementSibling : card.nextElementSibling;
            const link = sibling?.querySelector('[class*="meta-item-link"]');
            if (link && enabled(link) && visible(link)) {
                e.preventDefault(); e.stopImmediatePropagation();
                focusControl(link);
                return;
            }
        }
    }
    const rectangles = new Map();
    const controls = Array.from(scope.querySelectorAll(selector))
        .filter(el => {
            if (!enabled(el)) return false;
            const rect = el.getBoundingClientRect();
            rectangles.set(el, rect);
            return visible(el, rect);
        });
    if (!controls.length) return;
    e.preventDefault(); e.stopImmediatePropagation();
    let target = controls[0];
    if (controls.includes(active)) {
        const a = rectangles.get(active);
        const x = a.left + a.width / 2, y = a.top + a.height / 2;
        const sign = ['ArrowLeft', 'ArrowUp'].includes(e.key) ? -1 : 1;
        let best = Infinity;
        let bestAligned = false;
        target = active;
        controls.forEach(el => {
            if (el === active) return;
            const b = rectangles.get(el);
            const dx = b.left + b.width / 2 - x, dy = b.top + b.height / 2 - y;
            const primary = (horizontal ? dx : dy) * sign;
            const secondary = Math.abs(horizontal ? dy : dx);
            if (primary < 2) return;
            const aligned = horizontal
                ? Math.min(a.bottom, b.bottom) > Math.max(a.top, b.top)
                : Math.min(a.right, b.right) > Math.max(a.left, b.left);
            // A horizontal edge is a stop. Up/down can reach staggered rows
            // when no control overlaps the current column.
            if (!aligned && (horizontal || bestAligned)) return;
            const score = primary + secondary * 3;
            if ((aligned && !bestAligned) || score < best) {
                bestAligned = aligned;
                best = score;
                target = el;
            }
        });
    }
    if (target === active) return;
    focusControl(target);
}, true);

module.exports = { report };
