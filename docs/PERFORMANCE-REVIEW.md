> Local deployment update: installed November 16 after owner authorization.
> Backup and rollback details are in docs/RESUME-HERE.md. The candidate-only
> status below describes validation before deployment; live TV playback remains unverified.

# Performance candidate — November 16, 2026

Branch: `perf/streaming-responsiveness`.
Worktree: sibling directory `WalmartStremio-performance`.
Status: built and locally validated; not deployed or pushed.

## Changes and measured evidence

| Area | Before | Candidate | Evidence |
| --- | --- | --- | --- |
| Low-bitrate torrent startup | At least 256 MiB even when five minutes is much smaller | Five-minute bitrate estimate, 32 MiB floor; unknown duration still uses 256 MiB | A 557 MiB / 30-minute fixture requests 92.83 MiB, 63.7% fewer warm-up bytes |
| Initial frontend transfer | Uncompressed responses | Build-time gzip sidecars | 12 compressible built assets: 23,794,946 bytes → 7,405,030 bytes, 68.9% reduction |
| Repeat frontend loads | `no-store` and full response bodies | Fingerprinted assets cached; stable names/HTML revalidate with ETags | HTTP fixture verifies 304 with zero body, encoding negotiation, changed-source invalidation |
| Host allocation | Whole asset read into a bytes object per request | Stream in 128 KiB chunks | Implementation and real HTTP byte-equivalence checks |
| Fragment recovery | Retry cap 15 ms; zero timestamp-hole tolerance | 500/1000 ms initial retry, 8000 ms cap; 0.1-second hole tolerance | Real HLS.js + generated H.264 video recovers after two 503s; observed retry gaps 1091 and 2099 ms |
| Remote navigation | Candidate geometry read twice per arrow key; scans on unrelated keys | One geometry read per candidate; unrelated-key early exit | Chrome fixture with 400 controls: 800 → 400 candidate rectangle reads; zero for Shift |
| Playback diagnostic overhead | State polling every five seconds and remote-key reports even when host discards logs | Explicit document-query opt-in | Browser verifies no diagnostic event requests by default |
| Cache disk check | Requires room for the whole file again | Credits verified cached progress | Already-cached fixture warms successfully with reserve space only |
| Host resources | Unlimited request threads; incomplete bodies can wait indefinitely | 32 handlers and ten-second idle timeout, early peer check | HTTP tests exercise slot saturation, rejection and release |
| Persistent state | Concurrent writers share one temp file | Unique private temp files and atomic replace | Twelve simultaneous writers leave a complete JSON document |
| Add-on responsiveness | Malformed cache can break global status; requests mutate after unmount | Descriptor validation and fetch/lifecycle cancellation | Python malformed-state check; actual React confirms normal success and no late mutation after unmount |
| Log retention | Unbounded append | 8 MiB output files and three backups per component | Tests verify newest-byte retention, per-file limit, child output, exit status and stop-signal propagation |
| Readiness | Healthy even when frontend missing | Missing/empty index returns 503 | HTTP test checks absent and present build |

Transfer reduction is not a measured end-to-end TV load-time reduction. Preload
byte reduction is not a promise of the same startup-time reduction for every
source. Five minutes is estimated from average bitrate; variable bitrate,
resume offsets and container layout prevent an exact playable-time guarantee.

## Verification

- Production webpack build passed, retaining the two existing asset-size warnings.
- 50 Python tests passed, including new concurrent-write, serving, log and cache tests.
- 12 DHT Node tests passed, including the actual bundled parent scheduler.
- Prepared-wrapper preload lifecycle and subtitle-default checks passed.
- Chrome preload checks passed with the actual navigation runtime and remote bar.
- Chrome performance checks passed with real React mount/unmount and profile updates.
- Chrome HLS test decoded generated video after two controlled fragment failures.
- Full packaged engine ran only inside a separate network namespace, with synthetic
  peer/DHT fixtures and no default route. Corrected variant discovered the fixture
  on its second DHT attempt, delivered 65,536 range bytes and verified 104,857
  preloaded bytes. Original DHT variant remained stalled as expected.
- Frontend preparation can be rerun on the candidate without patch duplication.

Key commands (from this worktree):

```bash
python3 scripts/build_frontend.py
python3 -m unittest discover -s tests -v
node --test tests/test_engine_dht_retry.js
node tests/check_preload_wrapper.js
node tests/check_subtitle_defaults.js
node tests/check_preload_browser.js
node tests/check_performance_browser.js
node tests/check_hls_recovery.js
python3 tests/check_isolated_engine.py
```

Browser checks accept `PLAYWRIGHT_MODULE` for an installed Playwright module and
use isolated Chrome. HLS recovery uses the verified packaged ffmpeg by default,
or an explicit `FFMPEG_BIN`. Source/dependency builds and engine fixtures stay
under ignored `.private/`; no personal settings or media are required.

## Deployment and limits

Nothing from this branch is active on the TV yet. The original source checkout,
engine settings, running services and original frontend build were left intact.
The worktree contains a candidate build only. Keep the original deployment until
a local rollout is deliberately requested; no GitHub push has occurred.

For a later rollout: back up the current frontend build and changed Python
sources; promote the reviewed candidate source/build together, including new
`static_assets.py`, `bounded_logs.py`, gzip sidecars and their `.gz.meta.json`
version records. Preserve artifact timestamps when copying the build, or
regenerate compression metadata in the destination. Missing or mismatched
metadata safely falls back to uncompressed assets. Restart the page host and
service wrappers during an agreed playback interruption, then reopen Stremio.
Check readiness, WatchFree, startup, sustained playback, seeking and captions.
Restore the old source/build together if validation fails. No engine settings
or engine-source replacement is required by this candidate.

The engine origin/CORS security finding and research-route separation are
intentionally deferred. The existing HLS worker compatibility choice is retained.
No hardware-acceleration, codec, resolution, video-bitrate or source changes were
made without evidence. Slow/unavailable peers, insufficient transcoding throughput
and LAN instability can still cause buffering. The isolated results do not prove
that the owner's mid-episode buffering is fully resolved.

## Second review — November 16, 2026

Two regressions in the initial performance commit were reproduced and fixed:

1. **Stale gzip after an older-timestamp replacement.** The original sidecar
   check only asked whether gzip was newer than its source. Restoring/copying
   older-dated source files could therefore return the previous JavaScript.
   Compression now emits exact source/encoded size and timestamp records, with
   the encoded content hash for ETags. Serving requires matching records and
   rechecks the opened compressed file. Missing, invalid or partial metadata
   falls back to source bytes. Uncompressed ETags include inode and ctime so
   equal-sized replacements with preserved mtime invalidate revalidation too.
2. **Engine-exit detection blocked by descendant stdout.** The original log
   wrapper waited for pipe EOF before checking child exit. An ffmpeg descendant
   could hold the pipe open after the engine died, delaying service recovery.
   The wrapper now polls child exit alongside nonblocking pipe reads, bounds
   final drain time, forwards stop signals with escalation, and cleans up the
   child process group even after the direct child exits. A fixture that took
   over three seconds before the fix now completes within the two-second bound.

Expected browser disconnects are also suppressed at the HTTP handler boundary,
preventing canceled requests from generating noisy traceback output.

After these corrections: all 50 Python tests pass and the candidate production
build passes with the same two asset-size warnings. Compression remains
23,794,946 → 7,405,030 bytes. No playback codec/HLS/preload policy changes were
made during this second review. The deployment and live-TV limits above remain.
