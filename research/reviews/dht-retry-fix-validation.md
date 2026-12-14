# DHT retry correction — staged validation, November 15, 2026

The owner requested a separate project copy and explicitly deferred local
replacement while watching TV. This patch is staged only.

## Code investigation

The custom preparation layer previously changed only the inbound HTTP client
allowlist and permitted frontend origin. The TV additions change navigation,
controls, captions and audio compatibility; they do not manage torrent peers.
The measured initial failure was within the engine's source connection stage:
no connected peers, no or insufficient input bytes, and repeated connection
attempts. A source listing's seed count does not measure usable live connections.

Within the pinned bundled engine, PeerSearch calls its sources initially and
every 30 seconds. Its DHT wrapper retains the abort function returned from
`lookup()` indefinitely, even after completion. Because `run()` refuses to start
another lookup while that variable is set, a failed/empty first search gets no
subsequent DHT lookup until pause/resume. Other tracker sources keep repeating.
This reproduces the observed combination of one DHT request and many tracker
requests. Each torrent owns its own DHT client, so opening a separate test
torrent does not directly reset another torrent's search state.

No resource exhaustion, engine restart, zero-speed setting, or custom
peer-connection override was established in the preceding read-only audit.
Two private log errors were media-probe SIGKILL terminations; the probe has a
120-second timeout. They are consistent with missing input, but the old log
does not give enough timing information to establish their exact cause.

## Correction and scope

`engine_dht_retry.js` clears a lookup's state when its completion callback runs.
An identity token prevents a late completion from clearing a newer query.
Repeated calls coalesce pending/active lookups. Pause aborts current work and
clears a scheduled start; close also suppresses peers, removes its listener,
destroys its DHT client and prevents further starts. The existing parent retry
cadence and lookup concurrency remain unchanged.

`engine_patches.py` replaces only the exact known old module, accepts its own
exact output idempotently, and rejects unknown/duplicate module layouts.
`stremio_service.prepare_source()` combines this correction with the existing
access/CORS guards. Normal preparation retains package verification and generated
source hashes, and records the patch ID. TV IP updates retain that metadata.

No automatic stream switching, new provider, rate-limit change, live monitor,
TV operation or production restart is part of this correction.

## Tests

28 Python checks passed. New checks cover exact and repeated patching, refusal
on changed/duplicated source, preparation/access/CORS/hash metadata, unchanged
previous output on a failed preparation, and TV IP update/rollback preservation.

12 Node checks passed, including active-lookup coalescing, successful/error and
synchronous completion, thrown-call recovery, pause/resume, stale callbacks,
shutdown, peer forwarding, separate torrent state and the actual bundled parent
retry scheduler. Across 65 simulated seconds, original code performs one DHT
lookup and three tracker runs; corrected code performs three of each.

`check_isolated_engine.py` ran both full packaged engines in a new Linux network
namespace with no external route. A local DHT fixture initially offered no peer,
then offered a local synthetic BitTorrent seed after 20 seconds. Both engines
started with zero peers/bytes. All data and settings were disposable test data.

| Engine | DHT lookups | Requested bytes delivered | Observed duration |
| --- | ---: | ---: | ---: |
| Original | 1 | 0 | Request timed out at 39.05s |
| Corrected | 2 | 65536 | Completed at 31.56s |

The corrected engine recovered on its next normal lookup cycle without a manual
pause/resume, source switch, or restarted HTTP request. Actual DHT UDP queries,
BitTorrent handshakes/piece transfer, HTTP range handling, access denial for an
unlisted client, frontend CORS and exact torrent cleanup were exercised.

Test-only overlays pointed bootstrap at the local fixture, removed external
trackers, and skipped startup GPU benchmarking in both variants. Those overlays
are absent from the production candidate. The namespace could not reach the TV,
host streaming ports or internet; both child engines were terminated afterward.

## Limits

This establishes that the retry flaw can itself cause this class of stall and
that the correction fixes the deterministic case. It cannot reconstruct every
peer/network event during the owner's earlier episode attempts or guarantee that
a torrent has a reachable source. The candidate has not run on the live TV.

Generated candidates and their metadata are staged with expected live/candidate
hashes for the later approved replacement. No GitHub upload is requested.
