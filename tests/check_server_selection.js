const assert = require('node:assert/strict');
const should = require('../client/TVServerSelection');
const defaults = new Set(['http://127.0.0.1:11470/']);
const origin = 'http://192.168.8.11:8099';

assert.equal(should('http://127.0.0.1:11470/', origin, [], defaults, null), true);
assert.equal(should('http://192.168.8.10:11470/', origin, ['192.168.8.10'], defaults, null), true);
assert.equal(should('http://192.168.8.10:11470/', origin, [], defaults, null), false);
assert.equal(should('https://example.test/', origin, ['192.168.8.10'], defaults, null), false);
assert.equal(should('http://192.168.8.10:11470/', origin, ['192.168.8.10'], defaults, 'explicit'), false);
assert.equal(should('http://127.0.0.1:11470/', 'http://127.0.0.1:8099', [], defaults, null), false);
