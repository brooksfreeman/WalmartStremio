// Only migrate the bundled engine choice or a known former PC engine address.
function shouldUsePageEngine(selected, pageOrigin, previousPcIps, defaults, explicitRoute) {
    if (explicitRoute) return false;
    let page;
    try { page = new URL(pageOrigin); } catch (_) { return false; }
    if (page.protocol !== 'http:' || ['localhost', '127.0.0.1', '::1'].includes(page.hostname)) return false;
    if (defaults.has(selected)) return true;
    try {
        const current = new URL(selected);
        return current.protocol === 'http:' && current.port === '11470' &&
            Array.isArray(previousPcIps) && previousPcIps.includes(current.hostname);
    } catch (_) {
        return false;
    }
}

module.exports = shouldUsePageEngine;
