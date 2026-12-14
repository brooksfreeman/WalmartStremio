const assert = require('node:assert/strict');
const { nextEpisode, startTime } = require('../client/TVEpisodeStart');

const credits = { video_id: 'series:1:2', timeOffset: 2500000 };
const next = nextEpisode(credits.video_id);
assert.equal(startTime(null, credits.video_id, credits, false), credits.timeOffset);
assert.equal(startTime(next, 'series:1:1', credits, false), 0);
assert.equal(startTime(next, credits.video_id, null, false), 0);
assert.equal(startTime(next, credits.video_id, credits, false), 0);
assert.equal(startTime(next, credits.video_id, credits, false), 0);
const progress = { ...credits, timeOffset: 15000 };
assert.equal(startTime(next, credits.video_id, progress, false), 15000);
assert.equal(startTime(null, credits.video_id, progress, true), 0);
assert.equal(startTime(nextEpisode('series:1:3'), credits.video_id, credits, false), credits.timeOffset);
console.log('Next episode, retry, resume and live start positions passed.');
