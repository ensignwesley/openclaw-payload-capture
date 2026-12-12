# Native image tool-result replay (synthetic only)

`./run-native-image-result --out /absolute/new/run` installs pinned published
OpenClaw 2026.12.8 (not the moving npm latest tag), launches an isolated loopback Gateway and scripted fake
Anthropic upstream, and calls the public chat.send/agent.wait entry points.
Use `--version 2026.10.33` for the older comparison, after the current run.
Use the same `--fixture /absolute/frozen` for comparisons. Tools mode is explicitly
enabled; plugins, catalog refresh and startup update checks are disabled.
No external provider calls, real credentials or channel attachments.

18 deterministic 576x576 RGB noise PNGs (~996KB each) are read using the **stock
read tool**, requested by fake tool_use, followed by two ordinary text turns in
the same session. Expected 38 provider requests. No text padding or forced inline
storage. 23.9MB theoretical encoded volume exceeds the current16MiB replay guard
plus a few image turns; actual durable volume can be much smaller when stock
externalizes tool-result images. The older byte-per-budget-token guard must be
derived from its shipped owner, not inferred from a historical10MB symptom.

Original request/response bodies, exact raw message spans/hashes, per-turn storage,
JSONL/SQLite decoded archives, WS lifecycle/compaction events and full limit-source
owners are retained. `result.json` exit0 is capture completion, **not** a blanket
non-reproduction assertion. THRESHOLD_UNEXERCISED_EXTERNALIZED means the cap was
not exercised; setup failure is never a negative. Cache marker drift remains raw
and is separated from source-turn/history loss. **Synthetic usage can affect context-budget and compaction scheduling**, not just
cost. Every frozen response reports 100 input / 20 output tokens, zero cache
usage. No-compaction conclusions apply **only to this fixture**, not real
providers or real token consumption. The byte-bounded replay reader is independent
of the configured token window; prefix omission here is not itself proof of a
product defect or unexpected compaction failure.

Resource-controlled hosts should wrap the command in their disk/3GiB proof gate.
The command itself does not install persistent services or alter the live Gateway.


## Retained native run and low-usage audit (2026-12-12)

Synthetic reference runs completed on published releases 2026.12.8 and 2026.10.33.
Each has 38 exact request/response bodies, 18 stock image reads, 20 terminal-OK
turns, and all 18 images still inline in durable storage (zero image references).

The retained fixture was already explicitly low-usage: each response totals120
reported tokens (0.06% of the configured200,000 window); even the conservative
sum across all38 responses is4,560 (2.28%). Stored session totalTokens maxima
are120 current /100 older. Maximum pre-prompt estimates are13,857 (6.9285%)
current /18,467 (9.2335%) older; all recorded budget decisions fit with
shouldCompact=false. The20,000 reserve leaves a180,000 prompt budget. Thus no
new low-usage capture was necessary; the immutable original is the control.
These are synthetic counters, not a provider-tokenizer validation.

Current request26→27:64→47 messages; raw request17,348,766→12,025,328B;
first source IMAGE_01→IMAGE_05,13→9 wire images. Another cut occurs32→33,
IMAGE_05→IMAGE_08 (59→47 messages). All18 remain durable (24,195,034 serialized event bytes).
Older first cut4→5:8→6 messages,2,712,781→1,383,989B,IMAGE_01→IMAGE_02;
then each new image turn drops the previous oldest, retaining one previous
image. All18 remain durable (24,197,070B). Raw first-message hashes/text and
all comparisons are emitted by the audit, with no normalization.

The active embedded initial reader uses16,777,216B on12.8 and
min(64MiB,max(1024,contextBudget*8))=1,600,000B on10.33, each max10,000 events.
Do not apply12.8's separate1,600,000B **settled-tool-finalization** limit to the
ordinary initial read. Nor substitute the separate agent-harness/Agents API
helper for the embedded owner. `createAgentSession` calls
`SessionManager[sessionManagerReadInitialContext]`, which reads bounded model
context; `projectSessionModelContext` calls `selectBoundedModelRequests`.
The selector sizes serialized events, walks a bounded suffix, uses quarter-window
byte steps when byte-limited, aligns to user turns and preserves tool ownership.
That operation, not a near-full reported token window, omits the prefix. Offline
execution of the **published unchanged selector** on retained durable prefixes
matches all9 checked first-source results, including current turns14/17 and older
turn3. No product patch or runtime instrumentation was used.

The original frozen `compaction.json` broad string scanner produced false positives
for the hello `sessions.compact` method advertisement, timing metrics, preflight
checks, and the words “compact prompt surface”. Keep those originals untouched.
The additive audit uses actual agent stream=compaction, durable entries,
per-turn compactionCount and complete lifecycle start/end evidence; unknown log
hits still block absence. Both retained fixtures have no observed compaction
execution, all stored counts zero. This statement remains fixture-scoped.

For **dependency-free, offline** reanalysis of an existing capture:

```bash
./run-native-image-result --review /absolute/run/capture --out /absolute/new-audit.json
```

This never launches a Gateway, installs dependencies or alters raw evidence.
The fresh-capture command above still requires Node/npm, Bash and Python3 on Linux
(SQLite/zstd archive inspection requires libzstd). `--out` must not exist; its
parent must exist in review mode. Only synthetic credentials and loopback fake
upstream are used. The corrected classifier was tested against both retained
captures; it was not presented as a fresh Gateway rerun of changed source.

### Classifier completeness

The low-usage verdict now requires all38 explicit complete streamed responses,
20 actual OK waits with matching unique run IDs,18 stock-read receipts, the
expected per-turn request phases, and known budgets for every turn. Per-response
reported usage must be below1% of the configured window; summed reported fields,
stored session usage and pre-prompt estimates must each be below10%, with every
budget fitting and shouldCompact=false. High/near-window usage gets a neutral
usage-not-low verdict; missing/unknown evidence requires review. Missing lifecycle
or actual compaction blocks the no-compaction verdict. These numeric thresholds
are fixture qualification policy, not provider tokenizer accuracy.
