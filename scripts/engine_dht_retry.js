// Inlined into the pinned engine bundle by engine_patches.py. The module IDs
// belong to that verified bundle; this file is not a standalone Node module.
var bittorrentDHT = __webpack_require__(614), EventEmitter = __webpack_require__(4).EventEmitter;
function DHT(infoHash) {
    var self = this;
    EventEmitter.call(this);
    var wait = null, lookup = null, paused = false, closed = false;
    var dht = new bittorrentDHT({ concurrency: 10 });

    function cancel() {
        if (wait !== null) {
            clearTimeout(wait);
            wait = null;
        }
        var current = lookup;
        lookup = null;
        if (current && typeof current.abort === "function") current.abort();
    }

    function onPeer(peer) {
        if (!paused && !closed) self.emit("peer", peer.host + ":" + peer.port);
    }

    this.run = function() {
        if (closed) return;
        paused = false;
        if (wait !== null || lookup !== null) return;
        wait = setTimeout(function() {
            wait = null;
            if (paused || closed) return;
            // A token distinguishes this query from callbacks arriving after
            // cancellation. Completion must never clear a newer query's state.
            var current = { abort: null };
            lookup = current;
            self.numRequests++;
            try {
                current.abort = dht.lookup(infoHash, function() {
                    if (lookup === current) lookup = null;
                });
            } catch (error) {
                if (lookup === current) lookup = null;
                throw error;
            }
        }, 1500);
    };

    this.pause = function() {
        paused = true;
        cancel();
    };

    this.close = function(callback) {
        closed = true;
        paused = true;
        cancel();
        dht.removeListener("peer", onPeer);
        dht.destroy(callback);
    };

    dht.on("peer", onPeer);
}
DHT.prototype.__proto__ = EventEmitter.prototype, module.exports = DHT;
