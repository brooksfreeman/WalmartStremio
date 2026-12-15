const React = require('react');
const { useCore } = require('stremio/core');
const { useProfile } = require('stremio/common');

const fields = ['interfaceLanguage', 'subtitlesLanguage', 'audioLanguage', 'subtitlesSize', 'subtitlesOffset',
    'subtitlesTextColor', 'subtitlesBackgroundColor', 'subtitlesOutlineColor',
    'assSubtitlesStyling', 'surroundSound', 'bingeWatching', 'seekTimeDuration',
    'seekShortTimeDuration', 'nextVideoNotificationDuration'];
const markerKey = 'tv-guest-settings-revision';

function TVGuestSettings() {
    const core = useCore();
    const profile = useProfile();
    const [retry, setRetry] = React.useState(0);
    React.useEffect(() => {
        if (profile.auth !== null || !profile.settings) return;
        let cancelled = false;
        let retryTimer;
        const controller = new AbortController();
        const settings = Object.fromEntries(fields.filter(key => key in profile.settings)
            .map(key => [key, profile.settings[key]]));
        if (!Object.keys(settings).length) return;
        const timer = setTimeout(() => controller.abort(), 10000);
        (async () => {
            const response = await fetch('/guest-settings', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({revision: localStorage.getItem(markerKey), settings}),
                signal: controller.signal,
            });
            if (response.status === 403) return; // Companion page on the PC.
            if (!response.ok) throw new Error('Guest settings backup unavailable');
            const plan = await response.json();
            if (cancelled) return;
            if (plan.restore) {
                const {profile: current} = await core.transport.getState('ctx');
                if (cancelled || current.auth !== null) return;
                await core.transport.dispatch({action: 'Ctx', args: {
                    action: 'UpdateSettings', args: {...current.settings, ...plan.restore},
                }});
            } else if (typeof plan.revision === 'string') {
                localStorage.setItem(markerKey, plan.revision);
            }
        })().catch(() => {
            if (!cancelled) retryTimer = setTimeout(() => setRetry(value => value + 1), 5000);
        }).finally(() => clearTimeout(timer));
        return () => { cancelled = true; controller.abort(); clearTimeout(timer); clearTimeout(retryTimer); };
    }, [core, profile.auth, profile.settings, retry]);
    return null;
}

module.exports = TVGuestSettings;
