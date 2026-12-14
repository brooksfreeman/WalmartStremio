"""Bounded, source-checked corrections for the pinned Stremio engine bundle."""
from pathlib import Path

DHT_RETRY_PATCH_ID = 'dht-completion-retry-v1'

ORIGINAL_DHT_MODULE = '''    var bittorrentDHT = __webpack_require__(614), EventEmitter = __webpack_require__(4).EventEmitter;
    function DHT(infoHash) {
        var self = this;
        EventEmitter.call(this);
        var abort, wait, dht = new bittorrentDHT({
            concurrency: 10
        });
        this.run = function() {
            abort || wait || (wait = setTimeout((function() {
                self.numRequests++, abort = dht.lookup(infoHash), wait = null;
            }), 1500));
        }, this.pause = function() {
            wait && (clearTimeout(wait), wait = null), abort && (setTimeout(abort, 1500), abort = null);
        }, this.close = function(cb) {
            dht.destroy(cb);
        }, dht.on("peer", (function(p) {
            self.emit("peer", p.host + ":" + p.port);
        }));
    }
    DHT.prototype.__proto__ = EventEmitter.prototype, module.exports = DHT;'''


def patch_dht_retry(source):
    """Return corrected source; reject ambiguous or unfamiliar bundle layouts.

    Safe to call again on our exact result. No writes or network operations.
    The package checksum is verified separately by stremio_service.prepare().
    """
    replacement = Path(__file__).with_name('engine_dht_retry.js').read_text().rstrip()
    marker = 'var bittorrentDHT = __webpack_require__(614), EventEmitter'
    if source.count(marker) != 1:
        raise RuntimeError('Unexpected engine DHT module count; review required')
    old_count, new_count = source.count(ORIGINAL_DHT_MODULE), source.count(replacement)
    if old_count == 0 and new_count == 1:
        return source
    if old_count != 1 or new_count != 0:
        raise RuntimeError('Unexpected engine DHT source; review required')
    return source.replace(ORIGINAL_DHT_MODULE, replacement, 1)
