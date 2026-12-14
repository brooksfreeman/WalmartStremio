# Stream startup investigation — November 15, 2026

The owner asked whether recurring zero-bandwidth loading could be caused by our
server. Playback recovered while the investigation was running. No runtime
configuration, add-on, service, TV navigation or production source was changed.
Earlier controls created a licensed sample torrent and removed only that sample
afterward. Documentation and this offline diagnostic were added locally.

## What the observations establish

- Three attempted torrent engines initially had zero connected peers. Two had
  neither metadata nor downloaded bytes. The third had received 1,376,256 bytes
  before stalling, then later connected and reached 81,477,632 bytes when the
  owner confirmed playback. A later read showed 339,050,496 bytes and one peer.
- The same engine fetched a 256 KiB range of the project's licensed control in
  1.57 seconds with seven peers. The existing bandwidth sampler registered about
  7.3 Mb/s. This tests the PC's engine and sampler, not complete TV playback.
- At least one failed source advertised 30 seeders but had no connected peers.
  An advertised count is not a measurement of peers reachable by this PC.
- Our prepared engine exactly matches the verified packaged source after the
  two expected HTTP-client allowlist/CORS substitutions. Those substitutions do
  not change outgoing torrent peer discovery or connection logic.
- The engine had zero systemd restarts, ample disk space, 34 file descriptors
  against a limit of 1,048,576, about 128 MB process RSS, and zero cgroup OOM events.
  Its settings included 55 connections and a 20-second handshake timeout. No
  evidence of resource exhaustion or a zero-speed configuration was found.
- Actual engine output is redirected into private service-logs/engine.log.
  Journal-only checks do not inspect that output. The current-start segment had
  two `Probe process has been terminated with signal: SIGKILL` errors. The
  bundled HLS probe destroys a probe after its default 120-second timeout. These
  errors are consistent with stalled input; their cause and precise relation to
  the peer delay are not established by the available untimestamped log lines.

## A reproducible limitation in the bundled engine

The DHT peer-search wrapper stores the abort function returned by `lookup()` and
blocks subsequent `run()` calls while that variable remains set. It does not
clear the variable when a lookup completes. Pause clears it, allowing another
lookup after resume. Trackers have a separate retry path.

The live engines each showed one DHT lookup and zero DHT peers while trackers
had reached 19 requests each. The bundled parent schedules peer-search runs
every 30 seconds. `check-dht-retry.js` extracts just this wrapper, replaces DHT
clients/timers with local fakes, and reproduces one lookup despite completion
and ten additional run cycles. Pause/resume permits the second lookup.

Each torrent constructs a separate DHT client. Starting the licensed sample
does not directly reset another torrent's lookup state. Broader network effects
are not tested, so temporal proximity alone must not be called proof either
that the control triggered recovery or that it had no possible indirect effect.

The documented lookup API confirms lookup has a completion callback and returns
an abort function: [bittorrent-dht](https://github.com/webtorrent/bittorrent-dht#dhtlookupinfohash-callback).
The installed source also contains that completion-callback implementation.
The pinned enginefs dependency identifies the peer-search revision:
[package.json](https://github.com/Stremio/enginefs/blob/9f11922ae092e4a7120a7e1bdabb0698df1eecb8/package.json).

## Conclusion and remaining causal limit

The immediate observed blockage was no usable peer connection supplying data.
A reproducible server-side DHT retry weakness can reduce recovery opportunities
when tracker results are sparse. It has not been demonstrated to be the sole
cause of these attempts failing or to account for the eventual recovery.
The peer eventually connected while the same process and settings kept running.
Claims that the server is entirely ruled out, all sources are dead, or a network
provider is blocking torrents go beyond this evidence.

A focused candidate correction is to clear DHT lookup state upon completion,
with tests for ongoing/completed lookups, pause/resume and close. Verify it with
controlled sources in a separate engine process before changing live hosting.
No such production fix was applied in this diagnostic pass. Do not restart a
playing TV stream just to deploy or repeat this investigation.
