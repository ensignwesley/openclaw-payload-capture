# Release-parameterized upgrade gate — three ordered rows

Chief's row order is image-tool replay, scheduled widget, duplicated child results.
**Image-tool replay, scheduled-widget and child-result duplicates** are implemented,
in that order. Reviewed image profiles cover the prescribed 2026.12.10 and
2026.12.11 fixtures; widget and child profiles qualify 2026.12.11. The reference
12.11 common gate is **present / fixed / fixed**, exit1 and fullGatePass=false,
not a full pass. A newer release with changed sources is inconclusive, not fixed.
This wrapper is additive: the existing public native driver/reviewer and their
fixtures are hash-protected, not edited. Python3.10+/Bash, plus npm and compatible Node for a fresh
capture: published2026.12.10 requires Node>=24.16.0<25 or>=26.1.0 (tested24.24.0). No real providers, credentials, production configuration or scheduler.

```
./run-upgrade-gate --release 2026.12.11 --out /absolute/NEW_DIR
./run-upgrade-gate --release latest --first-row-only --out /absolute/NEW_PARTIAL_DIR
```

The first line prints the **resolved registry version**, not the requested tag or
serving Gateway version; an unresolvable release prints UNRESOLVED. Subsequent
lines print explicit scope, then `<row> <fixed|present|inconclusive> <evidence>`.
A complete `gate.json` follows `evidence.schema.json`; each row has `row.json`, raw
audit, source hashes and raw capture paths. Exit 1 for **any present/inconclusive**
row. Exit 0 means every requested row qualified as fixed; partial mode still says
`partial-image-only` and **never sets fullGatePass**. A common gate cannot pass while any requested row remains present or inconclusive.
Reference12.11 reports present/fixed/fixed, exit1 and fullGatePass=false.
Argument/output-directory errors are usage failures (nonzero), not verdicts.

## Applicability is fail-closed

The unchanged published native driver keeps its original **2026.12.8 and
2026.10.33** compatibility. A **new additive versioned native-v1 harness** handles
newer runtimes only after conservative inspection of the **actual installed
published package**: package identity/version, entrypoint bytes, public Gateway
export and all reviewed source-chain bytes must match a reviewed source profile.
Reviewed published **2026.12.10** (December13) and **2026.12.11** (December15)
source profiles both use the actual ordinary
embedded initial replay cap 16,777,216 bytes / 10,000 events. The 1,600,000-byte
settled-tool-finalization cap at this fixture's 200k budget is a separate operation
and is not substituted for ordinary initial replay.

This is source-capability detection, not a version-label allowlist: exact reviewed
source/entrypoint contracts may qualify an equivalent package; changed/missing
entrypoint, reader/selector/operation/cap owner or public client export returns
inconclusive **before any Gateway capture**. Unknown releases may need an isolated
ignored-scripts npm install to inspect their actual sources; no arbitrary version
is claimed supported. Failed installs retain their exact status/logs and remain
inconclusive. `source-profiles.json` retains reviewed exact file hashes and roles.
The original v1 safe unsupported12.10 receipts remain retained historical evidence,
not the final current-release conclusion.

For fresh releases, run this command through the host's required disk
and heavy-proof gate (3GiB cap, serial; no bypass). The original driver or additive native-v1 compatibility harness
uses an isolated runtime HOME/npmrc/cache, loopback fake
Anthropic, and disables catalog refresh, plugins, cron and update checks. Driver
exit zero means capture completion **only**, never fixed. stdout/stderr and the
actual driver exit status are retained, including failures.

Offline audit of a retained capture is also available:

```
./run-upgrade-gate --release 2026.12.8 --first-row-only \
  --review-image /absolute/original/capture \
  --image-source-dir /absolute/retained/published/source-chain/2026.12.8 \
  --out /absolute/NEW_REVIEW
```

This queries only npm release metadata (no install/Gateway/provider), reads the
unchanged capture and frozen fixture, and copies hash-matched reviewed published
source into **new** evidence. It is labelled retained-raw-review, not a fresh run.
No reviewer-supplied verdict JSON is accepted. Missing packaged/explicit fixture, logs,
source files, wrong version or changed hashes fail closed. Explicitly pinned
original pre-classifier-fix capture snapshots are accepted for reanalysis; this
is not presented as a fresh run of the published corrected driver.

For a host that has already installed an isolated package, `--image-cli
/absolute/package/openclaw.mjs` reuses it only after the same actual source
qualification. `--image-fixture /absolute/FROZEN_DIR` reuses the unchanged fixture;
its manifest/image hashes must exactly match the published frozen scenario. These
flags never use the live Gateway or tune images/counts/tokens/limits.

The native-v1 harness preserves the original 18-image/20-turn/38-request fixture,
synthetic 100-input/20-output usage, Gateway configuration, stock read tool,
public chat.send/agent.wait calls, per-turn storage and compaction classifier.
Only runtime/source compatibility and additive provenance differ. Published
native files are not changed. All current-turn source snapshots are retained.
After capture the **unchanged shipped projector** is executed against every actual
durable pre-prompt prefix (20 checks); its first-source results must match actual
wire sources before a qualified verdict. No instrumentation or product patch.

## Image verdict policy

`fixed` requires the recognized additive v3 raw audit, complete 18 successful
stock reads / 20 matching terminal-OK turns / 38 complete streamed responses,
known fitting per-turn budgets, low reported synthetic usage (<1% per response;
<10% summed fields/stored totals/pre-prompt estimate in the 200k window), actual
compaction absence with all lifecycle endpoints/zero stored counts/no unknown log
hits, **matching published source chain and the normal initial replay cap**, and
actual durable bytes/events crossing that applicable guard before plaintext.
There must be **no first-source, marker, image or message-history loss**. Marker-only
cache-control hash drift is not automatically source loss; raw bytes remain intact.

`present` requires the same qualification and actual raw source/history loss.
`inconclusive` covers unsupported releases, incomplete/setup failures, high/unknown
usage, unknown audit/source/operation/cap, unexercised guard (including image
externalization), observed/unresolved compaction or inconsistent evidence. No
blanket release correctness, tokenizer, real cache-cost or automatic overlay
retirement claim. Chief owns upgrade/overlay decisions.

Dependency-free unit regressions:

```
python3 -m unittest discover -s scenarios/upgrade-gate -p 'test_*.py' -v
python3 -m unittest discover -s scenarios/native-image-result -p 'test_*.py' -v
```


## Portable offline evidence and strict parsing

Fresh native-v1 captures retain only the stock manifest and18 frozen PNGs in
`capture/frozen-fixture`, with a relative bundle receipt. Move/copy that capture
anywhere and re-audit it without modifying `frozen-inputs.json` or raw bodies.
Legacy absolute fixture strings are retained as provenance but never opened
implicitly. Old unbundled captures require either a nearby packaged `fixture`
directory or explicit `--image-fixture /absolute/RELOCATED_FROZEN_DIR`. Every
manifest/image hash must match the immutable original and unchanged stock fixture;
a wrong or missing bundle is inconclusive, never fixed. Runtime packages are not
needed for review: published sources/entrypoint and actual selector receipts are
retained in the capture. Review resolves only release metadata from the registry.
The original reviewed pre-bundle compatibility snapshots remain explicitly pinned
for reanalysis, without changing their raw/frozen evidence.

`evidence.schema.json` fixes image/widget/child identity and order, partial image
identity, unimplemented=>inconclusive, exit0 iff all requested rows fixed, and
fullGatePass iff full scope/all three distinct rows fixed/exit0. A dependency-free
producer validator enforces the same success contract. Negative regressions cover
duplicated/swapped rows, false full pass, wrong exit and unresolved release.

When retiring idle npm caches, copy generated npm debug logs outside those caches
first and record before/after inventories. The original local v2 post-review
inventory176 became175 when one generated npm debug log was retired; provider raw
38 requests/38 responses and substantive receipts survived. No missing log was
reconstructed, and that exception is not represented as all176 retained.

## Scheduled-widget row

The default gate attempts the real scheduled grant / ordinary chat fixture in both
orders after image. `--review-widget CAPTURE` performs raw offline reanalysis;
`--widget-cli CLI` can reuse a separately isolated package. A single shared runtime
is reused serially when available. No production Gateway or scheduler is used.
See [the widget qualification](widget-v1/README.md) and [date-safe driver](widget-v2/README.md).

Reference 2026.12.11: four successful requests, both orders, all three system-block
texts equal within each pair: widget `fixed`. Block2 marker-only changes are
reported separately, not cache-cost evidence. Source/grant/trigger/session/tools
mode and retained earlier user/assistant history must all qualify; setup or missing
exercise is `inconclusive`. This does not test rendering or real-model behavior.
The reviewed image12.11 fixture is `present`: source/history loss with the real
initial guard exercised and low synthetic usage. With the child row below,
default output is `present / fixed / fixed`, exit1, **not a full gate pass**.
Fake usage can affect scheduling; synthetic no-observed-compaction evidence is
not a real-provider, tokenizer, cache-cost or general release guarantee.

The date-safe v2 driver schedules its isolated dormant job seven days ahead of the
UTC capture clock, then uses real `cron.run(force)`; it has no December20 expiry.
The frozen v1 driver and raw captures remain accepted by exact hash for offline
reanalysis. No authority to drop a local patch is inferred; The operator's independent
run and verdict close each delivery.


## Child-result duplicates

See [the genuine two-child qualification](child-v1/README.md). Two real isolated
children are spawned by the requester and held until stock sessions_yield is
persisted. Only the genuine exact requester-settle batch and the next ordinary
same-session request are counted after actual terminal/logical-delivery evidence.
The original inputs contain zero markers. Reference12.11 has one raw/decoded/full
body copy of each unique marker in BOTH captures: child `fixed`, fixture-scoped.
No physical channel delivery or real-provider cost is inferred.

The existing output contract is unchanged except the user-requested child evidence
path, ALWAYS `<out>/child-result-duplicates/row.json`, including failure/unresolved
cases. `gate.json` remains the single gate summary. `--review-child CAPTURE` reads
retained evidence and `--child-cli CLI` can reuse an isolated package. All rows use
one release and serial runtime reuse; `--first-row-only` remains image-only.
Chief accepted rows1&2 as delivered; this new child row still needs his independent
execution/verdict. Image12.11 qualification comes from the independently reviewed
actual-source/unchanged-image fixture, not merely from completing child work.
