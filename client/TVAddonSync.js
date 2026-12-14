// Synchronize only the guest add-on descriptors. Stremio owns the rest of the profile.
const markerKey = 'tv-addon-backup-revision';
let queue = Promise.resolve();
let lastSaved = null;
let disabled = false;

async function synchronize(core) {
    if (disabled) return;
    for (let attempt = 0; attempt < 4; attempt++) {
        const {profile} = await core.transport.getState('ctx');
        if (profile.auth !== null || !Array.isArray(profile.addons)) {
            lastSaved = null;
            return;
        }
        const body = JSON.stringify({revision: localStorage.getItem(markerKey), addons: profile.addons});
        if (body === lastSaved) return;
        const controller = new AbortController();
        const timer = setTimeout(() => controller.abort(), 10000);
        let response;
        let plan;
        try {
            response = await fetch('/addon-sync', {
                method: 'POST', headers: {'Content-Type': 'application/json'}, body,
                signal: controller.signal,
            });
            if (response.ok) plan = await response.json();
        } finally {
            clearTimeout(timer);
        }
        if (response.status === 403) {
            // The companion page can also be opened on the PC.
            disabled = true;
            return;
        }
        if (!response.ok) throw new Error('Add-on backup unavailable');
        if (plan.revision) {
            localStorage.setItem(markerKey, plan.revision);
            lastSaved = JSON.stringify({revision: plan.revision, addons: profile.addons});
            return;
        }
        for (const [action, addons] of [['UninstallAddon', plan.remove], ['InstallAddon', plan.install]]) {
            for (const addon of addons) {
                const {profile: current} = await core.transport.getState('ctx');
                if (current.auth !== null) return;
                await core.transport.dispatch({action: 'Ctx', args: {action, args: addon}});
            }
        }
    }
    throw new Error('Add-on restore is still pending');
}

module.exports = function syncAddons(core) {
    queue = queue.catch(() => {}).then(() => synchronize(core));
    return queue;
};
