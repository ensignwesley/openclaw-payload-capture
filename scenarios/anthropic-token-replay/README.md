# Image-history replay (fake Anthropic Messages)

Run from the repository root (Node, npm and Python 3 required):

```sh
./run-anthropic-token-replay --out runs/my-image-history --version 2026.12.8
```

The command installs the locked published npm package under a fresh HOME, two
separate empty npmrc files and a per-run npm cache, with scripts disabled. It
starts an isolated loopback Gateway and fake upstream. No real credentials or
provider calls are used. On hosts requiring bounded proof services, execute
this command through their resource limiter; the command does not change caps.
`--cli /path/to/openclaw.mjs` avoids installation. `--fixture FROZEN_DIR` shares
one already-frozen fixture across versions; omit it to create deterministic
identical input. Output directories must not exist. Both pinned versions are
supported: 2026.12.8 and 2026.10.33. Always resolve the current npm dist-tag before
using the current pin for a new comparison; a later release needs an explicit
lock/contract refresh, not an implicit `latest` install.

## Frozen fixture and supported transport

15 distinct 480x480 RGB noise PNGs, generated using SHAKE-256 fixed per-image
seeds, valid chunk CRCs, filter 0 and zlib-compressed pixel data (no padding).
Each is 691,958 decoded bytes and 922,612 base64 bytes. Labels and image hashes
are frozen before either version. Two ordinary plain-text turns follow on the
same isolated `agent:main:main` session. Every actual run must finish terminal OK
before the next starts. The public `openclaw/plugin-sdk/gateway-runtime`
`callGatewayFromCli` export is resolved from the target installation. The Node
driver reads files into the `chat.send` attachment object; base64 never enters
single-argument CLI transport. A second public GatewayClient connection records
WebSocket events and its handshake. No private Gateway API or forced inline
storage is used. Synthetic model input includes text and image, with a frozen
200,000-token context window and 2,048 max output; normal compaction is untouched.
Tools profile is full; toolSearch enabled in tools mode; codeMode false.

## Capture and qualification

The new handler does **not** change sealed `capture.py`, `rig.py`, definitions,
provenance or historical fixtures. It reuses frozen `rig.events()` canned OK
response bytes, including explicitly **synthetic** usage (100 input/20 output).
Its changed ceiling is 17 expected requests and 19 hard-bounded slots; extra
requests in any ordinary turn, background traffic, unknown models and paths are
rejected locally and their raw bodies retained before parsing. It never proxies
to an external upstream. Fake captures do not establish actual cache read/write,
cold-cache cost or production provider behavior.

`rows.json` measures original request, exact original `messages` array and exact
original first message spans: bytes and SHA-256, message count, ordered source
markers, every provider image's decoded hash/bytes/MIME and aggregate decoded /
encoded image bytes. `consecutive.json` compares every pair without normalization;
its raw-diff references point to complete original byte captures, with counts and
source-turn/image losses reported separately. A first-message hash change is
never hidden merely because the same logical source turn survives.

`storage.json` measures actual logical per-session transcript/event bytes and
event counts, **not** media-file bytes, wire bytes or the SQLite allocation.
Legacy JSONL and SQLite compressed events are observed separately. Initial/final
durable snapshots retain boundaries, compaction entries and compaction fields.
`compaction.json` reconciles all run IDs against agent WS lifecycle events,
debug log lines (including starts/failures), durable entries and counter fields.
Inspect explicit counter fields and retained boundaries in addition to the
machine verdict; absence from one source alone is not proof of no compaction.

Nominal 10 MB qualification records the 10,000,000-byte and 10,485,760-byte
thresholds separately. A **full reader-bound negative** additionally requires a
verified bound for the actual target version and that its byte OR event bound
was exercised before either plain turn, 17 terminal OK receipts, actual image
preservation, and converging no-compaction evidence. Crossing nominal 10 MiB
alone is never sufficient when the actual reader allows 16 MiB. If stock
storage externalizes images and does not cross the transcript cap, the result is
`THRESHOLD_UNEXERCISED`, **not** a full threshold-negative; do not force a private
inline path. A failed install, handshake, image input or sequence is
`SETUP_UNQUALIFIED`. Any compaction observation is distinct from the ordered
no-compaction shape. Every failure/raw capture is retained.

Offline regression checks:

```sh
python3 -m unittest discover -s scenarios/anthropic-token-replay -p 'test_*.py' -v
```

Tests cover exact raw spans versus reserialization, raw first-message drift
versus logical-oldest survival, count/source loss, per-block decoded bytes,
empty-array rejection, threshold qualification and compaction classification.

`qualification.json` is the authoritative derived readout. The recorder's
`result.json` is deliberately conservative/provisional: it retains even
capability-advertisement and stage-timing mentions of “compaction”. The independent
qualifier preserves references to **every** such mention while distinguishing
actual compaction event/stream/phase identifiers and unresolved log evidence from
a `sessions.compact` method advertisement or a `detail.*preflight_compaction=6ms`
stage timing. Regression checks include compaction starts **and failures**, plus
lossless reconstruction of every full raw byte-diff edit. Each consecutive pair
has a `.raw-diff.json` containing exact prefix/suffix counts and replacement
spans referencing original request, messages-array and first-message bytes. It
is a complete lossless byte diff, not a normalized JSON/text comparison.


## Reader bounds and process exit status

`reader-bounds.json` retains the published 2026.12.8 source filename, exact SHA-256
and excerpt declaring **16,777,216 bytes OR 10,000 events**. The 2026.10.33 bound
is **unverified**, not an assumed historical 10 MB. `thresholdQualification`
reports nominal decimal/binary crossings separately from actual verified
reader-bound crossings. A 12 MiB stored transcript below the current 16 MiB
bound is `READER_BOUND_UNEXERCISED`, not a full negative. At a nominally crossed
volume with unknown bound, unchanged history is
`NO_LOSS_AT_OBSERVED_VOLUME/READER_BOUND_UNVERIFIED`; any raw prefix drift remains
explicit in its own verdict and byte-diff evidence. Neither retained measured
capture crossed even the nominal stored thresholds, so both remain
`THRESHOLD_UNEXERCISED`.

**Wrapper/qualifier exit 0 only means capture and analysis completed without an
execution error. It does NOT mean qualified negative, reader-bound guard pass,
or acceptance.** A green service exit alone is insufficient. Inspect `verdict`,
`qualifiedReaderBoundNegative`, `readerBound` and `thresholdQualification`.
The qualifier emits an explicit stderr WARNING for unexercised/unverified bounds,
including `THRESHOLD_UNEXERCISED`. No provider/cache cost claim follows from exit 0.
