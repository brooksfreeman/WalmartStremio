# PC preload validation — November 15, 2026

Implemented startup disk-cache warming for resolved torrents from the same local
Stremio engine. Only source-byte counts reach the TV. HTTP/debrid sources bypass
the new helper. The preloader runs before decoder load, and is canceled on unload.

## Passing checks

- 37 Python tests: existing functionality plus real fixture HTTP ranges, interrupted
  source continuation, resume-window estimates, short files, invalid requests,
  same-origin enforcement, disk reserve, one-worker limit, disconnect cleanup and
  bounded wait. No owner TV, live profile or live engine in these unit tests.
- 12 existing Node DHT lifecycle checks; existing subtitle hook checks.
- Actual prepared streaming wrapper with a controlled preload: decoder load waits,
  completion releases it, stream changes abort the previous request, late results
  cannot start stale playback, and Back/unload do not load a canceled stream.
- Isolated Chrome, synthetic progress HTTP server, actual React TVRemoteBar:
  progress updates, focused Play now, OK reaches the overlay rather than the bar,
  completion, skip, Back, unload and HTTP-source bypass. No page exceptions.
  Screenshot: [preload-screen.png](preload-screen.png).
- Actual packaged engine in a separate user/network namespace, synthetic bytes,
  no external route: original DHT wrapper stalls as expected; corrected wrapper
  completes repeated discovery and a 65536-byte range. PC preload reads 104857
  bytes through that engine and completes. Fixture engine cleanup verified.
  Details: [dht-retry-isolated-validation.json](dht-retry-isolated-validation.json).
- Production frontend build: successful, two preexisting asset/entrypoint size
  warnings. Compiled JS contains the gate; compiled CSS retains global overlay
  class names. Served live bundle hash equals the reviewed build.

## Findings and limits

The pinned frontend processes LESS through CSS modules. The preparer wraps the
plain overlay stylesheet in a global LESS scope; directly importing CSS failed
the first candidate build and was corrected before promotion.

A full-length tiny synthetic file warm-up stalled at a final-piece HTTP read
despite all fixture bytes and verified bitfield being on disk. Startup now warms
no more than 80% of the remaining file, avoiding a dependency on that EOF read.
The final passing real-engine check exercises this short-file behavior. This does
not establish a cause for previously reported owner playback stalls or repair
the underlying engine's EOF behavior.

The startup target uses average source bitrate when probe duration is available;
VBR and container layout prevent an exact promise of buffered playback seconds,
especially after resume. Network/source and decoder stalls remain possible.

## Local promotion

Owner explicitly approved interrupting playback. Increased disk-cache target to
20 GiB, soft download threshold to 32 MiB/s and hard limit to 75 MiB/s. Immediate
settings comparison verified no unrelated value changed. Existing connection
count, add-ons, credentials, TV address and subtitle preferences were preserved.
The prior DHT correction remains in the unchanged engine source.

Initial health validation used the wrong page-host interface and automatically
restored the prior build/settings. The corrected promotion uses the configured
LAN origin and passed both health endpoints, new route validation, live setting
readback and served-bundle hash checks. Three hosting services are active with
no automatic restarts; startup preferences were not changed.

The TV reload call timed out; the owner confirmed the TV was turned off for bed.
No further TV requests are needed. The installed update will load at the next
normal opening. Owner-visible TV playback with preloading remains unverified.
