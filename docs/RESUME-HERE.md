# Resume here

Updated December 15, 2026 (America/New_York). Project:
`/path/to/WalmartStremio`.

## December 15 — automatic DHCP recovery source, not deployed

Implemented source for a background systemd user recovery service. It searches
the saved TV address, SSDP response hosts and the local neighbor table; then
falls back to a bounded scan of directly connected IPv4 networks no larger
than /23 (512 candidate addresses total, 12 workers, 0.75-second fallback TLS timeout).
Only the saved TV certificate pin grants identity. No pairing token is sent to
candidates, no new certificate is trusted and no TV power/navigation call is
made by recovery. The PC source address comes from the kernel route to the
verified TV, so simultaneous PC/TV changes use one transaction.

`scripts/tv_network.py` now has a shared cross-process repair lock and a
combined transaction that checks the existing prepared engine, privately backs
up TV state, engine source/record and affected service units, writes them
atomically, and rolls back on service failure. A pending marker permits recovery
after an interrupted write. Desktop Stop server stops recovery as well as hosts;
disabled boot or WatchFree remains disabled. The worker retries temporary
unavailability with backoff and reports generic states in the desktop panel.
Existing guest add-on sync and server-side subtitle default persist across a
frontend origin change. New `guest_settings.py`/`TVGuestSettings.js` back up a
strict set of interface and playback preferences keyed to the saved TV pin;
new origins restore before replacing that backup. A small TV-side selector
handles the default engine or a recorded former PC engine address. The old
origin must load this updated app once to create its first guest-preference
backup. Other origin-local state and signed-in profiles are not migrated.

Isolated Python recovery tests and Node server-selection checks run on this
Windows source checkout. The pinned frontend source/build and Linux systemd
runtime are absent here, so neither the frontend rebuild nor a live TV/boot test
has been performed. Generic SSDP discovery on this TV/network is unverified;
the bounded directly connected scan is the fallback, and /22 or larger networks
need an advertised/neighbor hint or manual address entry. No live service,
network, pairing, TV or GitHub change was made. Before a Linux rollout, rebuild
the prepared frontend, install the regenerated recovery unit, run Linux tests,
and check that the host network can connect before login. Later verify a normal
cold boot, WatchFree launch and actual playback with the owner.

Committed address changes retain `.private/network-recovery-backup-<id>/`; use
the installation guide's named rollback procedure with services stopped. Source
rollback also requires the prior source and generated user units. Do not publish
these backups or private status/log files.

## November 16 — performance changes deployed locally

Owner authorized backup and local application, with no GitHub push. Applied
reviewed commit 38cc276 from sibling WalmartStremio-performance worktree to this
installation, including prepared frontend/build and new Python helper modules.
Rollback backup: `.private/performance-rollout-20261116T203140/` contains previous changed
source files, full prepared frontend, private settings snapshots, manifest and
`rollback.py`. Run that script with python3 to restore prior source/build and
restart services; it preserves current personal settings. Backup is local/private.
Pointer: `.private/performance-rollout-latest.json`.

Initial rollout automatically rolled back after a service-state comparison used
inconsistent unit ordering. Corrected comparison and second rollout passed.
All three services active/enabled, both HTTP health endpoints pass, served frontend
matches candidate, gzip bytes and ETag 304 verified. Engine source and settings
unchanged. All 50 Python tests pass from installed source. No TV navigation,
firmware change or GitHub upload. Reopen Stremio normally to load new frontend;
actual sustained TV playback improvement remains unverified.

## November 16 — isolated performance branch, not deployed

Owner prioritizes startup speed, buffering and responsiveness; security hardening
is deferred. Created a public source baseline commit because the checkout had no
commits, then worktree `../WalmartStremio-performance` on branch
`perf/streaming-responsiveness`. Original services/build/settings untouched.
No push, restart, TV launch or active playback interruption.

Second review fixed stale gzip selection after older-timestamp source replacement
and delayed engine-exit detection when a transcoder inherits stdout. Candidate
now requires gzip version metadata and supervises child exit independently of
pipe EOF. All 50 Python tests and rebuilt frontend pass; see review document.

Candidate changes and evidence are in `docs/PERFORMANCE-REVIEW.md`. Five-minute
preloading now has a 32 MiB floor when duration is known, with the old 256 MiB
fallback for unknown duration. Keep this distinction: it does not simply cap
all sources at 32 MiB. The same five-minute estimate, 1 GiB upper bound and
short-file EOF avoidance remain. HLS gap/retry handling, static compression/cache,
TV navigation/polling overhead, bounded hosting/logs and audited persistence/
add-on lifecycle failures were addressed. No codec/resolution reductions.

Staging uses a copied frontend source/dependency tree and a symlink to
the official extracted engine package, used only for reads by isolated fixtures. It has no copied
TV credentials, profiles, settings, cache or active stream data. Do not install
staging service units or point production at this worktree without a deliberate
rollout. Live smooth playback remains unverified.

## November 16 — live startup wait and buffering report

Owner reports long startup, low desktop bandwidth and mid-episode buffering.
Confirmed actual TV preload screen through owner feedback: counter initially
1/256, subsequently 21/256. Hosting/engine/watcher all active; engine has zero
automatic restarts in this boot. Page host has one startup retry after its LAN
address was temporarily unavailable; health currently passes. Cache/speed settings
still match the November 15 rollout; disk has about 369 GiB free.

Live source changed during observation. Earlier selected file reached 99.9%
cached, about 452 MiB engine-downloaded, with transfer roughly 3–6 MiB/s; it then
became inactive. This is not evidence that the newly selected source is cached.
New selected file is about 557 MiB. Engine transfer initially 0.18–0.55 MiB/s,
then increased to about 1.3 MiB/s and 81.9 MiB downloaded. Tiny 64 KiB reads at
0, 1 and 2 MiB returned 206 immediately, consistent with a working cache reader.
Owner-visible counter progression supports functioning preload, not a frozen
overlay. The fixed 256 MiB minimum makes slow-source startup take minutes.

Five TV pings had no loss but 64–163 ms latency; this small sample does not
establish video throughput or explain buffering. Previous attempt spawned
AV1-to-H.264 and AAC conversion processes; conversion speed during actual
playback has not been measured. No service restart, settings/source/add-on
change, TV navigation or deployed code change. Mid-episode buffering cause and
smooth playback after this preload remain unverified. Do not claim repaired.

Owner then reports most streams are slow and questions the shared setup; do not
attribute this generally to poor sources. PC initially used Ethernet for its
default internet route and Wi-Fi for the TV subnet. Owner physically unplugged
Ethernet for comparison. Readback: carrier=0 and Wi-Fi is the sole default route;
all hosting services stayed active with unchanged restart counts. Existing
557 MiB episode now reports 100% cached and zero download/selection activity,
so its zero rate cannot compare the two internet paths. A 16 MiB cached range
read on loopback completed in 0.066 seconds (~243 MiB/s).

Wi-Fi-only licensed Big Buck Bunny control: a 16 MiB range at 64 MiB returned
206 in 9.04 seconds (~1.77 MiB/s including initial wait), 19 peers, 27.15 MiB
engine-downloaded. Removed only the diagnostic sample afterward. This confirms
fresh transfer over Wi-Fi, not that Wi-Fi is faster than Ethernet: no matched
Ethernet run in this pass. Asked whether TV is playing/buffering/preparing;
Owner subsequently confirmed **Playing** with Wi-Fi only. This does not yet
establish sustained playback without buffering or improvement on an uncached
episode. No network configuration changed by
Codex, no service restart or TV navigation.

## November 15 — PC cache and startup preloading installed

Owner prefers longer startup over mid-episode buffering and explicitly authorized
the implementation and interrupting active playback. Added PC disk warm-up through
scripts/torrent_preload.py and the origin/allowlist-checked /playback-preload POST
in serve_lab. client/TVPreload.js displays real byte progress before the prepared
streaming wrapper dispatches decoder load; Play now skips, Back browses, unload
aborts and late results cannot start an old stream. Direct HTTP/debrid paths bypass
the helper. TVRemoteBar lets the preload overlay handle remote keys. CSS is copied
as global LESS for the pinned frontend loader. Preparation is repeatable.

Target is 256 MiB–1 GiB, roughly five minutes using probe average bitrate; resume
uses an estimated one-minute lead-in. Short remaining files target at most 80%
so startup does not wait for EOF. Actual isolated synthetic engine testing exposed
a final-piece HTTP read stall despite a complete verified fixture on disk; this
is bounded fixture evidence, not proof about the owner's previous buffering.
The engine binary/source and the existing DHT fix were not modified for preloading.
One warm-up at a time, ten-minute retry limit, five-second source socket timeout,
and selected-file size plus 5 GiB disk reserve. The endpoint accepts no source
URL, tracker, filename or credentials; sends only state/byte counts.

Applied to the existing engine: cacheSize=21474836480 (20 GiB), soft threshold
33554432 (32 MiB/s), hard limit 78643200 (75 MiB/s). Compared immediate before/after
settings and preserved unrelated values, including connection count. HLS now
targets 90 seconds ahead, maximum setting 120, back buffer 15, byte budget setting
64 MiB (not a strict memory ceiling). See docs/PLAYBACK-CACHE.md for limits.

37 Python tests, 12 DHT Node tests, prepared-wrapper lifecycle checks, isolated
Chrome with actual remote controls and screenshot, subtitle checks, and real-engine
network-namespace A/B/preload checks passed. Synthetic PC preload verified 104857
bytes; prior DHT correction still discovers and transfers. Production build passed
with the same two asset-size warnings. Reviewed research/reviews/preload-screen.png.
Live production JS hash matches the served bundle; live settings and new endpoint
validation passed. All three services active with NRestarts=0 after deployment;
enabled/boot preferences unchanged. No GitHub upload or add-on/subtitle changes.

First promotion automatically restored the old build/settings after its page-host
health check incorrectly used loopback; corrected check uses the configured LAN
origin, and second promotion succeeded. Rollback/build/settings/deployment record:
.private/preload-rollout-20261115T204331-0500/; pointer in
.private/preload-rollout-latest.json. Stale candidate source CSS from an early
build attempt is unused; current preparation imports TVPreload.less.

Fresh TV-document launch and subsequent state read timed out. Owner then confirmed
they **turned the TV off to go to bed**. Do not wake/relaunch it or keep retrying.
Update is installed for next normal Stremio opening; actual TV preload/playback
visual confirmation remains pending. Do not claim the powered-off TV loaded it.

## November 15 — DHT retry fix deployed locally

Owner explicitly authorized “push the changes and do what you need” after
requesting separate staging while watching. Promoted the reviewed retry fix,
tests and validation artifacts from Stremio-streaming-fix-staging-20261115 with
expected-live/candidate hash checks. Updated the generated engine and matching
preparation record together; patch ID is dht-completion-retry-v1. New source
dependencies are scripts/engine_patches.py and scripts/engine_dht_retry.js;
scripts/stremio_service.py now applies the guarded correction during preparation.

Stopped/restarted only the active watcher and engine for replacement; frontend
PID unchanged. All three services restored active/enabled, with original
preferences retained. TV/address, subtitles, add-on-state and credential files
were not changed. No TV power/input/navigation, frontend rebuild or GitHub upload.
All 28 Python and 12 Node checks passed again from the live project. Both health
endpoints passed; engine NRestarts=0 after the requested restart. A fresh 64 KiB
range at 8 MiB in the licensed test video returned 206 in 1.8s with nine peers and
1343488 engine-downloaded bytes; removed only that test torrent afterward.
This verifies live engine transfer, not owner-visible TV playback after restart.

Rollback backup and deployment record:
.private/engine-retry-rollout-20261115T201226-0500/.
Staging copy was removed after final hash/settings checks; only the named
Stremio-streaming-fix-staging-20261115 duplicate was deleted. Staging-only
metadata/handoff were retained with the rollback record. See
research/reviews/dht-retry-deployment.md for the deployment and cleanup result.
The earlier source-only diagnosis is superseded by the deterministic full-engine
A/B test in research/reviews/dht-retry-fix-validation.md and its JSON report.
An unreachable source can still stall; this fix restores completed DHT retries.
Use node --test tests/test_engine_dht_retry.js for the corrected code. Historical
research/reviews/check-dht-retry.js intentionally reproduces the *old* bug and
should not be treated as a passing regression check against the fixed engine.

## November 15 — server-side cause audit after playback recovered

Owner specifically asks whether our server causes recurring loading. Earlier
source-only conclusion was too definite. See
research/reviews/stream-startup-diagnosis.md for evidence and causal limits.
Engine source/hash matches verified package with only expected HTTP allowlist/
CORS changes. No restarts, descriptor/memory/disk exhaustion or OOM events found.
Actual component output is in private service logs, not journal: current-start
engine output contains two SIGKILL probe-termination errors. Bundled HLS probe
has a 120s default timeout; stalled input is consistent, not proven causal.

Found a reproducible bundled DHT wrapper retry weakness: lookup abort function
is retained after lookup completion, suppressing future run() calls until pause/
resume. Live streams each had one DHT request and zero DHT results while trackers
had 19 requests. Offline actual-wrapper harness with fake timers/clients confirms
one lookup after completion plus ten run cycles; pause/resume permits another.
Harness: node research/reviews/check-dht-retry.js .private/stremio-server/server.js.
No network/device operations in harness. Each torrent has its own DHT client;
licensed control did not directly reset the episode's DHT search. No proof that
this limitation was the sole delay cause or that control caused recovery.
No production patch, settings change, restart or TV navigation performed.
Candidate next engineering step: guarded DHT-completion retry correction with
lifecycle tests and isolated engine validation before altering live hosting.

## November 15 — recurring zero-bandwidth loading, playback recovered

Owner again reports TV loading with desktop bandwidth near zero, multiple
Torrentio streams attempted. All three services active; frontend/engine health
and authenticated TV state read passed. Three torrent engines initially had zero
connected peers; two had no metadata or downloaded bytes, one had metadata and
1376256 downloaded bytes before stalling. No engine error codes observed; disk
had ample free space. Tiny TCP control traffic was measurable despite no video.

Same licensed sample control returned 206 and 256 KiB in 1.57s, with seven peers
and 1277952 engine-downloaded bytes. Existing bandwidth sampler measured about
7.3 Mb/s receive during this check. Removed only the diagnostic sample afterward.
Cached Torrentio descriptor was on the official host; manifest and owner-specified
episode result requests succeeded. No raw configured URLs or hashes printed.
Matched the attempted torrent hashes internally: one source advertised 30 seeders
but had zero connected peers/bytes. Another advertised four and subsequently
connected to one peer, reaching 81477632 downloaded bytes during investigation.
Owner then explicitly confirmed **It started playing** on the TV.

No service restart, settings/add-on change or TV navigation was performed.
Recovery followed a source peer connection; do not describe it as a code repair
or assume displayed seeder counts guarantee immediate connectivity. No change to
Torrentio configuration was needed or made. Public GitHub not updated.

## November 13 — streams spin with zero bandwidth

Owner reports fast internet speed tests, selected streams spinning, another
stream also failing, and desktop bandwidth showing no receive/send. All three
hosting services were active; frontend and engine health passed, configured PC
bind remained present, and authenticated TV state read succeeded on SmartCast.
Two attempted torrent engines each showed zero peers, zero downloaded bytes and
no torrent metadata despite repeated connection attempts. Peer discovery returned
some candidates; this does not prove those candidates can supply the video.

Controlled test used only the project's existing CC BY Big Buck Bunny sample.
Same engine acquired metadata and 14 peers within four seconds. A separate
64 KiB HTTP range request returned 206 and all requested video bytes in 1.17s;
engine reported 278528 downloaded bytes and five peers. Public direct HLS test
playlist also returned 200. Removed only our diagnostic sample engine after each
test; the two original attempts remained unchanged at zero peers/bytes/metadata.
No service restart, settings change, add-on change or TV navigation performed.
No live TV playback verified. Evidence points to unavailable selected sources;
next user check is a different release/title with a high seed count. Do not infer
a general peer-network block or change DNS/firewall based on these observations.

## November 12 — manual force launch and IP repair follow-up

Owner saved TV IPv4 192.0.2.35 through the Network panel. Read-only checks
confirmed the paired TLS certificate, engine allowlist/hash, unchanged PC bind
192.0.2.24 and both hosting health endpoints. TV control reads initially
returned HTTP400 non-JSON "Dangerous request detected." Owner confirms unplugging
the TV for 10 seconds restored operation. The TV IPv4 address was correct;
the IPv4 default gateway is the router and does not belong in the TV field.

Owner requested a manual desktop force-launch button. Moved the existing launch
control from the bottom of Overview into the top server card and renamed it
**Force launch Stremio on TV**. Starts hosting if needed, waits for health, checks
state_extended and uses the previously observed SmartCast key only when needed
to leave HDMI. Waits for SmartCast readback before sending the Stremio launch.
Already-SmartCast launches directly. TV must be on; no power command is sent.
Feedback now appears in the top card, and launch success says only that the
request was accepted. Opening the panel does not trigger a launch.

All 24 Python tests passed, including five mocked launch checks. Real GTK with
mocked backend passed top placement, manual click, busy guard, confirmation and
error feedback. Fixture screenshot visually reviewed at
research/reviews/force-launch-panel.png. No live launch/input switching performed
for this update; owner visual confirmation of the new button remains pending.
The normal desktop launcher reads this source directly; no frontend rebuild or
publication snapshot update needed/performed. Hosting services were not changed
by implementation or tests. Reopened the desktop panel to load the new control.

Owner then requested GitHub push. Published four reviewed files to
brooksfreeman/WalmartStremio main as 871258ac841c3755f2b2feabf5b0785e89cea6a0:
scripts/tv_control_panel.py, tests/test_tv_launch.py, docs/DESKTOP-CONTROL.md and
docs/INSTALLATION.md. Preserved generic /home/your-user documentation paths.
Used the connected GitHub API with the existing main commit as parent and an
expected-head check; verified main afterward. All 24 Python tests passed again.
Local handoff/TV data and screenshots were not uploaded. This working directory
still has no local commits or Git remote; the old publication folder is stale.

## November 10 public update

Desktop Overview adds **Subtitles on by default**. The boolean preference stays
local and is read by the TV frontend when each stream starts. Rebuild the frontend
and reopen Stremio to use it. Manual choices remain valid for the current stream.
Live TV playback validation of this new behavior is still pending.

Desktop Network adds a four-part TV IPv4 editor. It verifies the existing paired
TV certificate, updates the controller and engine access configuration, and
preserves the prior running/stopped service state with backup/rollback handling.
This does not pair a new TV or change the PC address. Live IP migration was not
performed during this publication review.

Publication validation: 19 Python regression tests, subtitle-hook fixture tests
and isolated real GTK checks passed. No TV or hosting-service changes were made.
The add-on manifest client also identifies itself with an application User-Agent.
See INSTALLATION.md, DESKTOP-CONTROL.md and FILE-GUIDE.md for current instructions.

## Current objective and next action

**Publication preparation, November3:** created
`/home/your-user/Documents/Stremio TV - GitHub Publishing and Setup Guide.md`
and a separate `/home/your-user/Documents/stremio-tv-github-ready/` source snapshot.
Guide includes owner upload steps and full public setup README. Export uses35
explicit public app/source files, portable awake unit, notices and tests; no
private state, generated machine-specific service units or old research copied.
Clean pinned upstream plus preparation script reproduced current frontend source
twice using existing dependencies; six tests passed from export. No second-PC
end-to-end install or GitHub upload. Publisher still needs repository URL and
license decision for own contributions. Export is a snapshot, not live linked;
continue normal hosting from original project. Hosting left stopped.

**Current objective:** PC-hosted Stremio, triggered by the **physical WatchFree
button**, with desktop controls and automatic server startup. Home stays normal.
Owner explicitly corrected the earlier Home-button choice, then physically
verified WatchFree opens Stremio. Native Home/firmware/hardware work is parked.

Replacement W4K65M-1030 at192.0.2.57, firmware86.920.9.3-2/software86.920.9.3-2.12,
separately certificate-pinned and normally PIN-paired.
Old identity/credentials saved privately under hardware-identification/replacement/
before-switch-*. Never reuse its browser settings/files as replacement evidence.

**November3 overlay follow-up / tvbuild12:** owner still saw the standalone Home
box after build11. Reproduced its failure in actual isolated Chrome: React Router
pushState can change the hash route without hashchange, leaving the catalog link
mounted over video. Removed standalone floating Home creation entirely on all
routes. Auto-hiding player-bar Home remains. Rebuilt successfully; all five
Chrome catalog/pushState route checks have zero floating links and the compiled
main.js contains no tv-clean-home. Prior route-only fix is superseded.
Owner explicitly chose **Keep hosting stopped; I’ll reopen later** after the
build12 update. Reload and owner visual confirmation pending. Existing live
page cannot receive rebuilt JavaScript without reopening. See
research/reviews/home-overlay-removal-validation.json.

Desktop panel now has **Overview** with two-minute live receive/send bandwidth
chart and **Add-ons** with masked URL field, Install, Refresh from TV and Remove.
Supports HTTP(S) manifest URLs and stremio:// links. Backend validates manifest,
uses nonce/expiry/TV identity and origin/source guards; exact pre-change add-ons
backed up privately. TV core confirms install/removal before reporting success.
Live read/install/remove tested using own local sample add-on; all original7
add-ons (including Torrentio) preserved. Protected built-ins cannot be removed in
UI. URLs/state/backups remain private; public CLI summary contains names/version/
hashed selectors only. No provider-specific credentials baked into source.

Bandwidth uses ss TCP payload counters for the host/engine cgroup process IDs,
including children; explicitly excludes other apps, local health polls and UDP.
Never fall back to host-wide counters when units are inactive. History stays in
RAM. Actual server traffic detected during TV tests; rates are estimates because
short-lived sockets may close between samples. Units Mb/s, not percent link use.

Six local regression tests, isolated real HTTP origin/nonce tests, Chrome checks,
webpack and live TV add-on operations passed. See controls-v2-live-validation.json.
Source rollback build and original service state saved in private controls-update-
backup/. Services were initially stopped but enabled; started for live validation
then owner explicitly requested **Keep it stopped** after checking controls.
All three hosting services are now intentionally stopped; boot enablement remains
on. Clean control-triggered stops were confirmed, not crashes. Panel labels this
Server stopped and Start / repair brings it online. No pairing/privacy/power changes.
GitHub publishing was mentioned as a future plan, not authorized upload; nothing
was uploaded. Continue source/private boundary. Tests: python3 -m unittest discover
-s tests -v. User clarified “autofill” meant desktop URL-based add-on management,
not automatic server-address changes.

**Completed server setup (earlier validation):** all three server/engine/watcher services tested active,
enabled at boot. User lingering enabled; system Wi-Fi autoconnect verified.
Desktop and Applications entry **Stremio TV** opens scripts/tv_control_panel.py
(GTK3, already installed). Real off/on shortcut and boot-preference tests passed;
server stayed online through shortcut-off. UI rendered/visually reviewed; desktop
entry validated and launched. No full reboot test performed. See DESKTOP-CONTROL.md.

WatchFree physical observation: SMARTCAST + namespace4/app3014 (transient1/51
ignored), followed by watcher launch to browser4/3001. Owner confirmed Stremio
opens. Home redirect=false; watchfree-shortcut.enabled=true; startup.screen=stremio.
WatchFree detection is an app-state redirect, so opening WatchFree by other routes
also redirects. Initial state, HDMI/native-app exclusions, pause, cooldown and
legacy behavior checked in10 isolated scenarios +5 config transitions. Commands:
configure_home.py enable-watchfree / disable-watchfree. WatchFree toggle off in
the desktop panel also stops/disables observer, preventing wake automation too.

**Torrentio:** copied only its existing configured descriptor from the local PC
profile using import_addons.py --only-torrentio. New TV browser client verified1
installed descriptor and acknowledged completion. Old1031 add-on records preserved
under private replacement/retired-1031-addon-import/. New pre-import TV backup and
completion in private root. No credentials/account copied; URLs not printed.

**No sleep:** server_awake.py apply disabled GNOME inactivity sleep, set installed
Xfce4.18 inactivity alarms to never, and enabled vizio-stremio-awake.service with
sleep:idle block inhibitor. Verified active inhibitor and readbacks. Prior settings
in private server-power-before.json; restore helper documented. Desktop chassis3;
no lid policy changed. Boot service retries not rate-limited while LAN starts.

Validation reports: research/reviews/{replacement-watchfree-shortcut,
desktop-control-validation}.json. Earlier statuses online/enabled (now manually stopped per above); no reboot,
firmware or native Home-registry write. DHCP changes remain outside this setup:
addresses currently fixed in prepared units/allowlists/TV server preference.
PC-connected HDMI port unconfirmed; previous1031 HDMI-2 must not be claimed for
replacement (photo/API selected HDMI-3). Launcher now gives generic physical Input
instructions. Do not power-cycle TV/PC just to repeat successful tests.

Following native investigation sections are retained historical evidence, not
the active work plan. Mainboard underside inspection is no longer requested.

## Latest observation — mainboard photos, UART unidentified

Owner opened the rear cover and supplied ten interior photos. PCB reads
**715GF461-M0B-T01-004I** (0/O glyph ambiguous). No UART pinout or voltage
established. CN8601 is unidentified; nearby C7xx pads are component footprints.
Bounded exact-board searches found no matching schematic. Originals and hashes
retained privately; see docs/MAINBOARD-IDENTIFICATION.md. No powered-open test,
hookup, removal or TV writes. Actual Home acquisition remains unresolved.

## Latest follow-up — Qterics implementation and21-key trial

Read docs/QTERICS-DECRYPTOR-FOLLOWUP.md first. Found unixtract at commit
aadba866ea47ed9506ffe130a8558bb9147ee968: RSA-OAEP-SHA1 unwrap44bytes and
AES128-GCM with16-byte tags, consistent with supplied UTV framing arithmetic.
Tested21 distinct published keys through reviewed local Python reader: zero match,
no actual GCM/plaintext output. Synthetic matching-key success and damaged-tag
rejection passed. Do not repeat unchanged. No upstream binary built/run or package
install; ordinary source analysis required no REA/native engine this pass.

Source/key identities and reviewed files in.private/unixtract/. Keys are public
upstream material, never owner credentials. Public provenance and fingerprints in
research/reviews/unixtract-{qterics-review,key-trial-verified}.json; initial trial
also retained. Maintainer issue5 names id.json/idpwe on a different Novatek
platform: not a verified owner-MediaTek path. Seven existing archive indexes have
no relevant named material; no archive scans repeated. Asset x509_pub.bin is a
PEM public-key file, not an X509 cert object; exact-byte hash matters. No key file
acquired. No guessed native paths, embedded credentials or native decrypt writes.

Current blocker: native file read/export, matching key or already-unpacked Home.
No software-only route established. Owner now confirms relevant mains-electronics
experience. Mainboard photos are now reviewed; see docs/MAINBOARD-IDENTIFICATION.md. No measurements, powered-open testing,
connections, shield removal or writes. No connector/voltage/shell/readout/recovery
fixture known. No generic UART promise or adapter purchase.
No TV operations, service changes or native writes; previous service state is
historical, not rechecked. Need new evidence before another acquisition attempt.

## Supplied USB firmware inspection

Read docs/UTV-FIRMWARE-REVIEW.md and research/reviews/utv-mg1352-inspection.json.
Rootmg1352-86.910.19.2-1F.utv is533,546,571bytes; SHA256
5eccf0374f7d89fb8f33ed763338095a7d58ccd202dde95abb198d9f78b1e9a1.
JWT/leaf-to-intermediate signatures verify, but no independent root/source trust,
plaintext verification or Home extraction. Owner explicitly confirms compatibility;
source URL not supplied. Version differs from installed86.920.9.3-2 and audience
does not include it; don't claim newest, incompatible, or safe downgrade from
those facts alone. USB instructions are reference, not permission to install.

REA entropy covers whole file (8142blocks); saved4-record bundle
.private/rea-utv-inspection-evidence.json. Header in.private/utv-mg1352/. No engine,
Ghidra, Binwalk install, code execution, TV request or service change. Avoid repeating
analysis unchanged. Payload layout arithmetic differs from repo's other UTV:
actual-minus-declared=1632=102×16bytes, not verified32-byte headers. Cipher/framing
unknown. No speculative decrypt or plaintext claim.

Manufacturer source's certificate-derived AES-CBC asset decryptor is a different
envelope, not a demonstrated UTV unwrap. Existing archive indexes have no exact
x509_pub.bin artifact. Need an evidenced decryptor/key or unpacked Home resource;
no source credentials, TV decrypt writes or guessed certificate trials performed.

## Exterior hardware identification

Owner has now removed the TV from the wall and supplied a rear-label photo.
**Actual label model65S4V1** supersedes the earlier listing-based65S4V4 assumption.
Internal model remainsW4K65M-1031. Transmitter FCC ID2AJVQ-MWH647B is for a Wi-Fi/
Bluetooth module; its public documents do not identify the TV mainboard/UART.
See docs/RETAIL-HARDWARE-IDENTIFICATION.md and private hardware-identification/
photo + identity.json. Never transcribe/delegate serial/barcodes/raw photo.
No adapter owned. Interior photos now identify the PCB, but no pin map or usable
readout procedure is established. Rear cover is open; no TV operations or service changes.

Actual installed Home acquisition remains unresolved. Resume only with a specific
new software artifact/export reference or model-matched hardware evidence;
do not repeat completed scans or treat the prototype as native Home editing.

Remaining SDK/software pass is now complete. Read docs/SDK-INTERFACE-REVIEW.md and
research/reviews/vendor-sdk-interface-search.json before further work. All4explicit
compiler/relink archives inventoried. ACR includes real Loki/registry headers and
libvsl.so; compiler archives had no targeted headers. No typed Home/file-export
operation found in reviewed interfaces; this is not a proof about all server APIs.
REA portable ELF exports on SDK libvsl.so found1396exports; complete evidence is
.private/rea-sdk-interface-evidence.json (2records). No engine opened, code run,
Ghidra install, native setting write or package install. Prior REA evidence bundles
remain separately preserved. Library/header version equality with TV is unproven.

One source-defined log-status key read returned empty string. Reviewed source
interprets this as disabled. Logging was not enabled, no logs collected and no
Loki session/update command invoked. Public research issues offered no export
route (one returned issue about pre-auth). All3normal helper services restored;
vizio-sdk-log-status-recovery.timer canceled. No TV physical feedback needed.

**Hardware constraint:** rear label acquired (65S4V1; transmitter2AJVQ-MWH647B),
no adapter owned. Mainboard photos have since been reviewed; no UART pinout
identified. Connect nothing from these findings. Assess matching service evidence for a
read-only console/export acquisition route. UART availability, voltage, unlocked
shell and flash readability are unknown. No generic3.3V/115200 instructions or
bootloader/write experiments without exact board evidence and appropriate approval.

Do not repeat completed SDK scans. The1.32L member is gzip despite .tar.xz name;
its initially empty failed inventory was resumed with magic detection. Source
indexes, headers and two inert libraries live under
.private/vendor-oss-5586l-fur92/sdk-archives/. All identities retained.

## Latest investigation — November 2

The four-read Home-resource metadata probe completed on the owner TV. No bundle
locator returned: deployer/active empty string; apps children are list/order
fields; catalog-services children are URL-type settings; live-hero has no children.
A separate three-read catalog test found default=340 string entries; apps/all
exceeded the200000-character report cap and was stopped without raising it;
catalog-url-type was empty. No resource consumer or writable Home edit established.
See research/reviews/native-home-resource-discovery.json.

## Manufacturer archive inspected — latest state

Owner supplied project-root5586L_FUR9.2.tar.gz (6,738,959,096bytes). Both published
checksums match. SHA2565bc7e3646fa6130ce8538cab26046427770560a7c5025d20de75ecb8a6234ea5.
Read docs/OSS-ARCHIVE-REVIEW.md and research/reviews/vendor-5586l-fur92-review.json.
Outer296members, nested ViziOS183,533members and firmware OSS452,384members fully
inventoried. Outer LOKI contains only five fonts. ViziOS has actual OSUpdater
source; selected577files copied inertly, hashes retained. No real Home renderer,
BundleRoot.xml or installed Loki-bundles snap acquired. That initial review left embedded archives unsearched; the subsequent SDK pass
completed three toolchain inventories and the ACR relink inventory. Other nested
dependencies remain unsearched; negative scope stays bounded.

OSUpdater source fixtures separately name Loki engine and Loki-bundles snaps.
Those examples are not installed owner filenames. Source-defined OSU keys led to
seven bounded registry reads: hash/version populated, activeFolder matches a
source path, manifest branch only url, dlm branch only updates whose value empty.
No package URL or full native manifest body. Source/runtime correspondence is
partial, not exact build identity (archive labels mix F/L and9.1/9.2). No updater
commands, source credentials, cloud-manifest POST, build/Docker scripts, Ghidra,
package installs, registry writes or firmware changes used.

**Next acquisition blocker:** actual owner-build Home/Loki-bundles package or
manifest through a confirmed export/read interface, supplied native filesystem
artifact, or explicit download reference. Native file/SSH access not established;
do not guess file-server paths, use fixture URLs or treat GPL build output as a
recovery image. This source review is complete within the stated scope; don't
rehash/reinventory unchanged archives. See saved indexes and source pointers.

Archive stays at original path (git-ignored). Private analysis directory:
.private/vendor-oss-5586l-fur92/; inventory-result.json, nested-identities.json,
{vizios,firmware}-inventory/result.json and selected-source-identities.json map
all retained files. selected-source/rootfs/OSUpdater is ordinary C++ source, not
the actual Home source. Never delegate anything under .private to workers.

All3helper services restored active and health200 verified; vizio-oss-osu-recovery
timer canceled. Native Home unchanged. Recovery scripts/source archives remain
saved. No physical feedback needed for these metadata reads.

External1030 report describes ZIP/XML Loki bundles (BundleRoot.xml); this is not
owner1031 format/path verification. Existing owner SDK command enum exposes
bundle/clearScene/deepLink/registerSessionProvider, not an evidenced export API.
No arbitrary commands or guessed filesystem paths tried.

Do not run the prepared home_provider write experiment as the next step; it
remains secondary, requires specific approval and cannot establish appearance
changes. Rollback was only preflighted against unchanged state.

Current pass rechecked HTTPS capabilities and HDMI-2 state, paused watcher with
independent10-minute recovery, ran the two read-only probes, restored all3helpers
active, checked HTTP health200 and canceled recovery timer. No native registry
write, Home resource replacement or Stremio/launcher development. No live worker
used. Local isolated four-operation harness passed after correcting its missing
mock location variable; actual browser has location and all4reports arrived.

Owner requested no readiness questions for routine tests. Ask when physical
interaction, feedback or missing information is needed. TV is the PC monitor:
**Input → HDMI-2** returns here; switching inputs interrupts diagnostic pages.

CodexSaver: owner reports unsafe direct verifier command execution and private
workspace copying. Do not use affected live paths until demonstrably fixed;
no fixes established in this pass. Continue directly, do not repeatedly attempt
provider calls. Keep active TV investigation/private evidence/native decisions
in Codex. Tooling repair is separate. See docs/codexsaver.md.

TV W4K65M-1031, firmware 86.920.9.3-2, software 86.920.9.3-2.12.
TV 192.0.2.30:7345; Linux PC 192.0.2.24. Actual ViziOS/Conjure/Chromium Linux
stack observed. Android/APK/ADB is not established. No root or bootloader unlock.

Original boundary: concrete change and recovery method, plus approval, before
flashing, reset, bootloader changes or potentially unrecoverable writes. No
arbitrary configuration keys. Owner requested continued experimentation;
no specific firmware write reviewed.

## Preserved browser prototype evidence — not the current product

1. Local-origin custom execution works. LAN diagnostic navigates to the TV's
   installed Conjure spinner with an `offlineAppUrl` JavaScript bootstrap.
   `retryDelay=0` avoids the spinner's default three-second delay. Direct SCPL
   launch URL embedding this JavaScript was rejected HTTP400; browser navigation
   works. An accepted launch while HDMI is active is not proof of execution.
2. `http://127.0.0.1:12345` is a secure context with native Vizio bindings,
   service workers, Cache Storage, IndexedDB, legacy filesystem API and
   `storage.persisted()=true`. The original LAN-HTTP origin lacked these bridge/
   secure-storage features. No worker was registered or native filesystem opened.
3. A disposable persistent browser file was written, read back exactly, executed
   by rendering its contents, and reopened after closing the test app. Direct
   renderer-initiated filesystem URL navigation did not unload the document.
4. A separate self-contained eleven-app browser launcher is saved in the TV's browser sandbox.
   The **working candidate uses local REST**:
   `PERSISTENT/owner-tv-home-rest-v1/index.html`.
   SHA256 `8cb842adeb0a46efa693db9ea94392142c772def7f0db63069ad0920a6f32293`.
   It has inline CSS/JS and no external asset dependencies. Native app tiles
   use the TV's own loopback7346 control service. A temporary local credential
   stays only in a TV JS closure; it is not stored or sent to this PC.
5. **Owner verified Netflix visibly opened** from the stored REST launcher in an
   uninterrupted helper-off trial. Controller verified all three PC helpers
   inactive and ports8099/11470 closed BEFORE launch; Netflix API descriptor N3:A1
   observed, helpers held off for another30 seconds then restored. PC OS and TV
   internet stayed on. See `research/reviews/tv-local-rest-native-launch-test.json`.
   Other native app tiles have not been individually verified through this new
   REST path. Stremio still requires the Linux host/engine.
6. The earlier **WAMP variant is not visually verified**: it changed API state to
   Netflix but owner saw black. Original paired HTTPS launch visibly opened
   Netflix. REST alternative subsequently succeeded. Do not turn API state alone
   into a passed UI result.

No physical Home, startup, native registry value, firmware, OEM file or bootloader
has been changed in this native pass. Browser sandbox file creation is not root,
a replacement OS, or native package registration. Cold-cycle readback now proves these files retained their exact bytes. Initial
direct opening after cold boot failed; after read-only initialization the direct
retry and Netflix both worked. Cold-start launch reliability remains unresolved.

## Direct-file test completed

Owner confirms **launcher appears and Netflix opens** after normal paired API
launch of the exact stored REST filesystem URI. This establishes browser-initiated
local-file launch; it differs from blocked renderer navigation. No LAN page fetch
is needed for the launcher itself. Physical Home/startup hook remains unresolved.
See research/reviews/tv-local-direct-launch-result.json.

## Actual native bridge and registry evidence

Function.prototype.toString recovered real JS classes from the running TV,
not merely the old SDK mocks. Sources: `.private/owner-runtime-bindings/`.
Factories connect to WAMP `ws://127.0.0.1:55555`:

- SystemRegistry: exists/get/enumerate read; create/set/update/remove are separate
  writes and have NOT been invoked. enumerate('') returned[]; enumerate('/')
  returned32 branches. Follow only discovered children.
- AppLaunch.appLaunch(appid,namespace,message_str) builds T_APP_V1 and calls
  com.vizio.conjure.appLaunch. Its visual trial failed/uncertain as above.
- Loki exposes message/session/query methods; no client methods invoked.
- VizioTest exposes only terminate; NOT invoked.
- window.appman exposes showTransparent/hideTransparent (system UI overlay),
  not a demonstrated Home routing API. Neither invoked by our probes.

Registry discovery reached `/app/platformorchestrator/appsdatabase`:
`home_provider` get returns `vizios-home`. `apps`, `app_symbols`, `app_aliases`
are JSON strings. Decoded full73-app map: `.private/owner-app-database.json`.
The Home entry is controller=loki, app=home, bundle=bundles/home, legacy N4:A1.
Existing sctv is controller=browser with local HTTP entry. All templates have
ctxId=0/empty request metadata; this may be a diagnostic snapshot. No captured
source proves that writing this registry mirror changes the app manager. DO NOT
blindly replace apps map or home_provider. This registry is distinct from both
SCPL arbitrary KV and vendor-root configuration reads.

Completed metadata reads: appmanager status and debug state machine confirm
native Loki Home and dynamically created browser app IDs; Home package is
v26.08.28.9. Registry cache exposes oobe_currentstate only; multiplexer exposes
spam thresholds. WAMP registration meta listing returns no_such_procedure in
systemregistry realm. Debug branch enumeration and routines list completed;
routines/list is empty. No native Home consumer/registration source recovered.
Cached vendor configurations added no authoritative Home path.

Prepared, NOT RUN native Home experiment: temporarily set the one observed
`/app/platformorchestrator/appsdatabase/home_provider` from `vizios-home` to the
existing `netflix` ID; send SmartCast key; restore original. This tests whether
registry is a real input or a diagnostic mirror. **Awaiting specific owner approval**
because native Home behavior and recoverability after a change are not proven.
Deprioritized by the November2 objective clarification; it does not establish
appearance edits or custom-app registration. See docs/NATIVE-HOME-EXPERIMENT.md. No native registry writes have occurred.

`native_home_policy.py preflight` completed twice through independent launches:
first read baseline and save private backup, then execute restore path with
original value already present, so no set call. Both reported vizios-home. Six
isolated mock scenarios verified read-only modes, refusal on baseline drift or
missing permit, and guarded apply/rollback. Native setter permissions remain
unknown. The first preflight attempt hit our own JS routing error and sent no
policy report; corrected routing then passed. No TV write in either attempt.

## Existing tools — use only when relevant to the active Home question

- `scripts/open_native_probe.py --bind 192.0.2.24 MODE` activates SmartCast,
  verifies input and launches selected diagnostic. Requires watcher paused.
  Modes include inventory/bindings/control-read/registry-*; file-* for disposable
  file; home-install/open/test/cleanup for WAMP; corresponding home-*-rest for REST;
  home-direct for exact stored REST filesystem URL.
- `scripts/prepare_tv_local_launcher.py --bind 192.0.2.24 --transport rest`
  builds `web/tv-local-launcher-rest.html`. Do not rebuild casually: installed hash
  must match before timed tests. Installer uses exclusive create; cleanup only
  our exact own directory if deliberately reinstalling.
- `scripts/test_tv_local_launch.py --bind 192.0.2.24 --transport rest` loads
  stored page with15-second one-use native Netflix countdown, stops helpers,
  verifies isolation, reads app state, holds off another30sec if descriptor seen,
  restores helpers in finally. Independent90sec systemd recovery timer is armed
  before stopping anything. Requires lab/engine active and watcher paused.
- `tvctl.launch_stored_launcher()` permits one exact sandbox URI; ordinary
  tvctl.launch still permits explicit HTTP(S) only. No general file URL support.
- `scripts/save_checkpoint.py` archives code/docs/public reports and writes a
  private evidence hash manifest. `.private/checkpoints/latest.json` points at
  latest archive. Raw private evidence stays in place; this is not a whole-machine
  backup or TV firmware dump. No git identity/commit/upload configured.

## Services, control and recovery

Last observed November1, not rechecked in the clarification pass: all three
normal helper services restored active; direct-file test
and initialized cold-cycle retry visually confirmed. Diagnostic recovery timer
canceled after restoration. Temporary capture and policy permit markers removed.
Inspect live state; timers expire. Starting watcher does not launch on an
already-existing state. Current physical Home redirect still opens the OLD
PC-hosted page. Do not claim it now launches the stored candidate.

Dedicated SmartCast key verified: PUT/key_command/ KEYLIST CODESET4,CODE3,
ACTION KEYPRESS; readback SMARTCAST. Generic Home and accepted app launch can
leave HDMI active. Helper handles input activation. Do not guess input codes.
Ordinary input setter currently read-only/rejected. Physical Input→HDMI-2 escape.

Restore normal PC prototype:

```bash
systemctl --user start vizio-stremio-lab.service vizio-stremio-engine.service vizio-stremio-watch.service
```

Then stop only our outstanding diagnostic recovery timers, verify three active
and HTTP8099/health200. Temporary GET markers exist only while
`.private/native-capture.pending` exists; remove it when diagnostic work ends.
Exact own browser cleanup modes exist; never clear all browser storage.
No factory reset required. Ordinary unplug/reconnect restored malformed API state
before the local files were written. Their power-loss retention is now verified,
while reliable first navigation after cold boot is unresolved.

## Earlier prototype / remaining limits

Owner verified adapted Stremio Web playback, licensed raw torrent sample,
video/audio, pause, seek, fullscreen, captions, Back, remote keyboard/search and
Torrentio result. Eleven configured add-ons imported privately. Full current
Stremio frontend and torrent/transcode engine need PC. No TV-native engine install.
PC-assisted eleven-app launcher and Home/wake redirect work; OEM visible2–3sec
before redirect. Earlier red-OFFLINE test proved that original prototype could
neither open apps nor return Home without helpers; new saved REST candidate is a
separate implementation with Netflix test above. Wallpaper caused arrow lag and
remains disabled. Viewing Data Off/Limited Ad Tracking On read back; not proof of
all telemetry stopped, OEM deletion, or account-free initial setup.

Vendor config says debug false, SSH false; no services enabled. External debugger
ports9555/9222 refused; loopback fetch TypeError ambiguous. /install GET500 does
not prove POST absence; no injection submitted. Vendor localassets file opaque,
not decrypted firmware. Native plaintext service binaries/filesystem not acquired.
Do not install Ghidra just to analyze an opaque file. SDK byte identity with
1030 research is component evidence, not whole-model/bootloader compatibility.

## REA and evidence

REA6.8.0 user-wide installed and actual tools callable; MCP integrations preserved,
no restart needed. Node:
`/home/your-user/.local/lib/nodejs/node-v24.22.2-linux-x64/bin/node`.
Skill `/home/your-user/.agents/skills/reverse-engineer-anything/SKILL.md`.
Last full export `.private/rea-native-checkpoint-evidence.json`,13records,
223885384bytes, mode0600. Bridge analysis parent
`ev_b1fd97073600b8e97e3968bb60e5ab66685d89d9b1d3491a379fc374554ce80e`;
3classes parsed, graph partial,384semantic unknowns. Other hashes/Evidence IDs
in review JSON. Do not repeat identical large analyses or mistake static source
for runtime execution. No native binary session opened.

Credentials, configured add-on URLs, raw configs and registry values stay ignored
under `.private` (0700 directory,0600 files). Never dump raw config or profile URLs.
Original Codex backup:
`/home/your-user/.codex/backups/before-rea-20261101T195527Z/config.toml`.

## Latest cold-cycle follow-up

Owner completed full off/unplug30s/reconnect. Preexisting TV startup setting
returns to last HDMI (owner configured it previously); we did not change it.
Initial direct-file attempt did not visibly open launcher. BEFORE any reinstall,
`home-open-rest` read the existing file and reported exact original SHA256, no
error. This verifies file retention across cold boot. It does not prove cold
startup navigation works. No files reinstalled. Owner confirmed the second `home-direct` after read-only
browser/storage initialization displayed the launcher and Netflix opened. Possible
initialization or startup timing issue; exact cause unknown.

WAMP Meta check completed: registration list returns no_such_procedure; dealer
and broker roles exist, advertised call_timeout/testament/progressive features.
Registry version reads identify home v26.08.28.9. Cached vendor configs added no
authoritative Home source. Metadata-only modes registry-debug-names, registry-home-routing and
registry-manager-state completed. No native registry value changed.
