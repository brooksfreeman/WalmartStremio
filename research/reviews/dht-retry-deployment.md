# DHT retry fix — local deployment, November 15, 2026

The owner explicitly authorized local replacement of the staged files. Reviewed
live and candidate hashes matched before replacement. The three runtime source
files, three test files, two validation artifacts, generated engine source and
matching preparation record were applied. The preparation record identifies
`dht-completion-retry-v1`.

Exact replaced-file backups, the list of previously absent files, prior service
states and deployment results are retained privately in
`.private/engine-retry-rollout-20261115T201226-0500/`.

Only the watcher and engine were stopped/restarted. The frontend process was
preserved, all three services returned active/enabled, and preferences were
retained. TV configuration, subtitle preferences, add-on state and credential
files were checked for unchanged hashes. No TV launch/input/power operation or
GitHub upload was performed.

After deployment:

- All 28 Python regressions and 12 Node lifecycle/scheduler checks passed.
- Frontend/engine health and generated-source hash/patch metadata passed.
- Engine remained running with zero automatic restarts after the requested start.
- A licensed test-video range at an offset beyond the earlier small cached
  range returned HTTP 206 and 65536 bytes in 1.8 seconds. Nine peers connected and
  the engine downloaded 1343488 fresh bytes. Removed only the diagnostic torrent.

The earlier full-engine isolated A/B result is preserved in
`dht-retry-fix-validation.md` and `dht-retry-isolated-validation.json`.
No owner-visible TV playback confirmation after deployment is claimed.

Staging cleanup completed after verifying every promoted hash and confirming no
unexpected edits or files in the staging copy. Only the named
`Stremio-streaming-fix-staging-20261115` directory was removed. Staging-only
metadata, its readiness guide and handoff were retained with the rollback record.
Final frontend/engine health and protected-file hashes passed after cleanup.
