# Playback cache and preloading

The TV build warms the PC's Stremio disk cache before starting a resolved local
torrent. The screen says **Preparing video** and shows actual bytes read from
the local engine. **OK / Play now** skips the wait; **Back** returns to browsing.
Once playback starts, Stremio's existing whole-file selection continues downloading
ahead while the stream remains active. There is no second saved copy.

When the media probe supplies a duration, the startup window estimates five
minutes from average bitrate, bounded to 32 MiB–1 GiB and limited to 80% of the
remaining file when smaller. Unknown-duration files retain the conservative
256 MiB target. For example, a 557 MiB / 30-minute episode targets about 93 MiB
instead of forcing a 256 MiB wait. Resume positions include an estimated one-minute
lead-in. These are source-byte estimates: variable bitrate, seeking and container
layout mean the screen cannot promise an exact number of playable minutes.
This does not download most of every movie before starting.

The short-file limit avoids waiting for EOF before playback. A full-engine
synthetic fixture exposed a final-piece HTTP read stall even with the complete,
verified source file on disk. Startup needs the earlier portion; it does not
need to wait for that tail read. The ordinary engine was not changed for this.

The heavy buffering stays on the PC. HLS on the TV targets 90 seconds ahead,
has a 120-second maximum setting and retains 15 seconds behind. The HLS byte
budget setting is 64 MiB; HLS.js can exceed that setting to meet its minimum
duration target or fit a fragment, so it is not a strict TV memory limit.

Direct HTTP/debrid streams use their normal startup path; the preload helper
accepts only a resolved torrent hash/file index for the same PC engine. It never
receives a source URL, tracker, add-on configuration or credentials. Progress
contains only state and byte counts. Leaving the player aborts the request;
the server notices a disconnected reader within a source read timeout (five
seconds, barring OS delays) and releases its single preload slot. A second
simultaneous preload proceeds through ordinary playback rather than competing.

Preloading retries slow source reads for up to ten minutes. Play now remains
available throughout; timeout or an unavailable helper returns to normal playback.
At least the estimated uncached portion of the selected file plus 5 GiB of
free disk space is required before warming. Verified cached pieces reported by
the engine are credited; invalid or missing progress uses the full file size. None of these settings can make an unavailable peer supply video, or
prevent decoder/transcoding or PC-to-TV network stalls.

## Local configuration applied November 15, 2026

The existing owner's engine settings were backed up, then adjusted to a **20 GiB
disk-cache target**, **32 MiB/s soft download threshold** and **75 MiB/s hard
download limit**. Existing connection counts and all unrelated settings are
preserved. The engine's soft threshold controls peer pausing and is not a
guaranteed transfer rate. Download performance still depends on the source and
network. The cache target controls retention/cleanup; an active file can exceed
it. These owner-specific values do not silently change another installation's
saved engine settings.

Preparation installs `client/TVPreload.js` into the streaming wrapper and loads
`client/TVPreload.css` with the TV runtime. `scripts/torrent_preload.py` reads only
the fixed loopback engine. `scripts/serve_lab.py` exposes its origin-checked POST
endpoint `/playback-preload` to the existing PC/TV allowlist. Rebuild the frontend,
restart the page host after Python updates, and reopen Stremio to load changes.
Use `python3 scripts/build_frontend.py` to prepare, build and precompress assets
in the selected checkout. This command does not restart services or launch the TV.

## Verification

- `python3 -m unittest discover -s tests -p 'test_*.py'`
- `node tests/check_preload_wrapper.js` (after frontend preparation)
- `node tests/check_preload_browser.js` (Playwright and isolated Chrome)
- `python3 tests/check_isolated_engine.py` (synthetic data in an isolated Linux
  network namespace; includes the PC warm-up against the real engine)

The browser check supports `PLAYWRIGHT_MODULE` for an app-provided Playwright
module. It saves a fixture screenshot under `research/reviews/preload-screen.png`.
These checks do not claim owner-visible TV playback verification.

## Performance branch (November 16, 2026)

The candidate keeps the existing 90-second HLS buffer target, codec restrictions,
resolution and bitrate behavior. Tiny timestamp holes up to 0.1 seconds can be
recovered instead of treating every nonzero gap as a hard boundary. Transient
fragment failures now use 500 ms initial timeout retry / 1000 ms initial error
retry with an 8000 ms cap, replacing an ineffective 15 ms cap.

Normal playback no longer sends periodic player-state or remote-key diagnostics.
For deliberate troubleshooting, load the frontend document with
`?tvDiagnostics=1` before the route hash, and start the page host with
`--diagnostics` if those reports should be saved. Avoid combining this diagnostic
URL option with the initial streaming-server setup flow.

Build-time gzip sidecars and matching `.gz.meta.json` version records reduce
initial frontend transfer. Copy both with preserved timestamps; stale or missing
records cause safe uncompressed fallback. Fingerprinted assets
are privately cached; stable names and HTML use ETag revalidation. Unchanged
responses have no body, and file responses stream through a 128 KiB buffer.
The page host limits simultaneous handlers to 32 and idle socket waits to ten
seconds. These limits apply to page hosting, not the engine's media transfer.
Service output rotates at 8 MiB with three backups per component; rotation
continues while the child engine runs. Existing oversized historical logs may
remain in a rotated backup until aged out.

This candidate has isolated browser/engine validation, not live TV playback
confirmation. Source availability, transcoder throughput and LAN throughput
remain possible buffering causes. See `docs/PERFORMANCE-REVIEW.md` for measured
results and the deployment boundary.
