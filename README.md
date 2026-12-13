# OpenClaw payload capture

A small loopback HTTP-body recorder, unchanged canned Anthropic SSE handler,
scenario driver, and frozen worked examples by **ensignwesley**.

It records the raw JSON request **before parsing**, plus the exact canned response.
The handler never forwards requests. Only `/messages` and `/v1/messages` are accepted,
with an eight-request ceiling. Headers are not recorded. `provenance.json` seals the
five unchanged definitions extracted from Wesley's SC807 rig; the driver checks them.

## What this does not establish

**No real-model behavior, cost, cache savings, incidence, severity or fix.** `OK`
comes from a canned handler, not a model. A captured prompt shape does not establish
what a real model will do with it. These examples do not test signed tool loops,
real provider routing, automatic observer lifecycle, or current-main behavior.
Nothing here should be configured with a real provider key or live Gateway state.

## Two different commands, two different kinds of evidence

Prerequisites for byte replay: Python 3.10+ and localhost TCP access. No npm, Node,
OpenClaw installation or network service is needed. From a clean clone:

```sh
python3 capture.py replay 186434
```

This sends the **frozen original synthetic request bodies** to the unchanged
loopback handler and compares saved request and canned response bytes without
normalization. It emits `mode: historical-replay`, both `byteIdentical: true`,
and hashes:

| Request | Bytes | SHA-256 |
| --- | ---: | --- |
| 1 | 144096 | `02c5896dd7ed937c102de6c9dd17bff2da1a196320ed7a181f95bd72b3f3e4cf` |
| 2 | 146789 | `b1e52f6d3252974dc70d8ef7f6934d7c3b6ec882e1e21dde7a8a4b5e0a4b0f98` |

**Replay is not a new Gateway reproduction.** It checks historical bytes and
capture/canned transport. The immutable fixture files contain synthetic historical
workspace paths, dates, instructions and tool schemas; those are data, not your
configuration and not instructions to execute.

For a **fresh unmodified published Gateway** capture, prerequisites are Linux,
Python 3.10+, Node 24 (the original run used 24.23.0), npm, and internet access to
install the pinned public package. One command installs the lockfile's published
OpenClaw **2026.11.13** if missing, then runs the two-turn #186434 scenario:

```sh
./run-live 186434
```

It starts a temporary, token-authenticated loopback Gateway and local fake
`anthropic-messages` upstream, sends the genuine arithmetic question twice,
awaits each run, records raw bodies, and checks the separate trailing user-role
runtime carrier. It never uses your normal HOME, config, provider keys, proxy or
preload settings. Plugins, browser, cron and utility model are disabled. The
isolated config contains only the synthetic `fixture` provider with no fallbacks.
Canned responses never call a tool. npm package download is distinct from model
traffic; the fake upstream makes **zero external provider calls**.

Every run creates a new `runs/` directory. Failed runs keep `STOP.json`, captured
bytes and logs; a failure is not a passing proof. Stop/restart never touches your
normal Gateway. Run one instance at a time; let it finish before removing its
installed dependencies. To use an already installed supported published package:

```sh
python3 capture.py live 186434 --cli /path/to/node_modules/openclaw/openclaw.mjs --node /path/to/node
```

A fresh Gateway embeds runtime/date/path information. Its full raw body **will not**
match the historical fixture byte-for-byte. The #186434 live command now also
prints a **normalized diff for each request**, saves the raw and normalized bytes,
and **fails unless both diffs are empty**. Replay remains raw byte-identical;
normalization is never applied to replay or to the unchanged recorder/handler.
To check a previously captured run (no install or Gateway required):

```sh
python3 compare.py /path/to/captured-run
```

### Exact normalization allowlist (#186434 only)

Policy `186434-runtime-v1` replaces only these named scalar slices:

| Field / exact scope | Why it varies |
| --- | --- |
| `messages[*].content` or `.content[*].text`, user-role only: leading `[weekday YYYY-MM-DD HH:MM UTC]` immediately before the inbound Conversation info header | Gateway stamps the actual message arrival time. |
| Same user content, quoted `## Temporal Context\\nCurrent date:` date followed by the unchanged UTC/time instruction | Gateway reports the actual turn date, including its retained history. |
| `system[0].text`: `Working directory:` plus the matching AGENTS/SOUL/IDENTITY heading and missing-file paths | Every isolated run uses a fresh empty workspace directory. |
| `system[1].text`: package root before `skills/…/SKILL.md`, `custodian-skills/…/SKILL.md` in location lines and before `docs` in the Docs line | A clone installs the same published package at its own location; skill names, suffixes and descriptions are unchanged. |
| `system[2].text`, `Runtime:` line, labelled `session=` value | The scenario uses its own synthetic conversation identity. |
| Same Runtime line, labelled `repo=` value | The checkout directory belongs to the clone, not the historical workspace. |
| Same Runtime line, labelled `os=` value | Gateway reports the running host kernel/architecture, which may change between runs or hosts. |
| Same Runtime line, labelled `node=` value | Gateway reports the actual Node binary version used for that run. |

No arbitrary paths, ids, timestamps, version strings, prompt text, message roles,
tool schemas, cache controls, JSON ordering or whitespace are discarded. The
comparator retains raw bytes outside those string edits, rejects duplicate keys
and refuses noncanonical escaping in a normalized scalar. Unsupported format
changes fail closed rather than broadening the allowlist. It does not normalize
an OpenClaw release change: the live driver still requires 2026.11.13 for this
comparison to match its fixture's prompt/schema content.

### Dec 4 versus Dec 10 inspection

The first differing raw byte, **69 (one-based)**, is `F` versus `T` in
`[Fri 2026-12-04 10:02 UTC]` versus `[Thu 2026-12-10 09:50 UTC]`.
The messages differ only in inbound clocks and Temporal Context dates. System
blocks differ in workspace, package and repo paths, session id, and actual host
runtime metadata: **Linux 6.8.0-151-generic → 6.8.0-155-generic** and
**Node v24.23.0 → v24.24.0**. Those version changes are explicitly reported, not
claimed identical or a published-OpenClaw change: both captures use OpenClaw
2026.11.13. No instruction prose, skill descriptions or tool schemas differed.
Both retained fresh requests compare equal after only the allowlist above.
`historicalByteEquality` remains `NOT CLAIMED`; normalized equality is separate.


## Four worked examples

Each has the original synthetic requests/responses and the original bounded
reproduction text in `examples/`. Historical claims remain tied to their measured
published release, not today's main branch. All replay commands are offline:

| Issue | Historical release | What it captures / cannot establish | Command |
| --- | --- | --- | --- |
| [#186434](https://github.com/openclaw/openclaw/issues/186434) | 2026.11.13 | Separate trailing user runtime carrier; not a model answering it instead of the question | `python3 capture.py replay 186434` |
| [#210936](https://github.com/openclaw/openclaw/issues/210936) | 2026.11.10 | Both advertised skills plus max-one instruction; not skill selection or wrong artifact | `python3 capture.py replay 210936` |
| [#207079](https://github.com/openclaw/openclaw/issues/207079) | 2026.11.10 | Anthropic user-role Runtime update; not OpenAI model rejection or cache costs | `python3 capture.py replay 207079` |
| [#211199](https://github.com/openclaw/openclaw/issues/211199) | 2026.11.10 | Bare observer JSON via shipped builder/default completion; not Ollama output or a framing fix | `python3 capture.py replay 211199` |

The live driver also supports those three release-2026.11.10 scenarios when
`--cli` names that unmodified published package. Install it separately, e.g.
`npm install --prefix /tmp/payload-release-1110 openclaw@2026.11.10 --no-audit --no-fund`.
For #207079 additionally pass `--node /path/to/node24.22.2 --second-node /path/to/node24.23.0`;
the actual binaries must differ, and the same conversation survives the restart.
For #211199 the shipped observer export mapping is version-specific and rejects
other versions. Its canned `OK` not passing digest normalization is expected;
it is not evidence that a real model fails.

## Contents and provenance

- `rig.py`: unchanged `save`, `sha`, `text`, `events`, `Handler` definitions from
  SC807; no original campaign orchestration or credential files.
- `capture.py`: portable scenario/replay orchestration and exact comparison.
- `observer.mjs`: version-pinned invocation of the shipped observer functions.
- `fixtures/manifest.json`: sizes, SHA-256 and original public comment links.
- `examples/`: four historical worked examples, including explicit limits.
- `package-lock.json`: public npm release 2026.11.13 and exact dependencies.

The capture author is ensignwesley. OpenClaw's generated prompt/tool-schema text
in the synthetic fixtures remains OpenClaw project material; see `NOTICE`.


## Scheduled core widget / ordinary inbound comparison

```sh
./run-scheduled-widget --version 2026.12.8 --mode tools --out /tmp/widget-baseline
```

One command installs the selected published package and captures actual scheduled
and ordinary inbound turns on the same isolated main session in both orders.
`--mode directory` selects the control; `--version 2026.10.33` selects the older
reviewed release. [Scenario, raw block indexing and measured limitations](scenarios/scheduled-widget/README.md).
This scenario uses **core** show_widget, no plugin. It compares block text,
cache markers and tool schemas separately and does not normalize differences.

## Single-subagent completion comparison

```sh
./run-restricted-settle --version 2026.12.8 --mode tools --out /tmp/settle-baseline
```

This installs a locked published build, runs one genuine requester spawn/yield and
child completion on the same isolated main session, and qualifies capture before
verified delivery. Use `--version 2026.10.33` for the older reviewed build.
[Scenario, observed counts, raw block comparisons and route caveats](scenarios/restricted-settle/README.md).
The baseline retains tools on both builds; it does not force a zero-tool policy,
forge completion provenance, measure real cache costs, or test a mixed batch.

## Image-history replay triage

```sh
./run-anthropic-token-replay --version 2026.12.8 --out /tmp/image-history
```

Fifteen frozen synthetic image turns plus two plain turns on one session, using
published builds and a fake loopback Anthropic endpoint. The report compares
consecutive raw message counts, first-message hashes, bytes, source/image
survival, stored transcript size and compaction evidence.
[Fixture, qualification and limits](scenarios/anthropic-token-replay/README.md).
Wire image volume is not stored transcript volume: ordinary image attachment
externalization can leave the reader threshold **unexercised**. Successful capture
execution is not a passing reader-limit/cache-cost proof.

## Two-child result references

```sh
./run-child-result-references --version 2026.12.8 --out /tmp/child-references
```

Two genuine children, one requester yield, a combined completion and the next
ordinary turn. The report counts each synthetic result marker and full body,
including exact JSON paths, pending context and delivery state.
[Scenario](scenarios/child-result-references/README.md) ·
[Measured results](scenarios/child-result-references/RESULTS.md).
The prescribed fixture duplicates completion bodies on 2026.10.33, not on
2026.12.8; neither duplicates them on the next ordinary turn. This is payload
shape evidence, not provider cost or every possible completion path.

### Native local-image tool-result replay

`./run-native-image-result --out /absolute/new/run` runs stock `read` on synthetic
~1MB noise PNGs, then two plain turns, against loopback fake upstream. See
[scenario documentation](scenarios/native-image-result/README.md) for frozen
comparisons and explicit threshold/externalization qualifications. No provider calls.


Native-image qualification uses synthetic usage (100 input / 20 output per
response) against a 200,000-token window. Those counters **can affect compaction
scheduling**; no observed compaction is fixture-scoped, not a real-provider claim.
The offline audit fails closed on incomplete or high/unknown usage evidence:
`./run-native-image-result --review EXISTING_CAPTURE --out NEW_AUDIT.json`.

## Upgrade gate: first image row

[`run-upgrade-gate`](scenarios/upgrade-gate/README.md) resolves a published release
and prints `fixed` / `present` / `inconclusive` plus evidence paths. **Only image-tool
replay is implemented**; scheduled-widget and duplicate-child rows remain
inconclusive. Use `--first-row-only` for an explicitly partial gate, never a full
three-row pass. Any present/inconclusive row exits **1**; driver exit0 alone is not fixed.

```sh
./run-upgrade-gate --release 2026.12.10 --first-row-only --out /absolute/NEW_DIR
```

Fresh captures require Linux, Bash, Python3.10+, npm, network access to the npm
registry, and a compatible Node: published2026.12.10 requires **Node>=24.16.0<25
or>=26.1.0** (tested24.24.0). Run through your host's disk/memory proof admission;
this command installs only an isolated ignored-scripts runtime, never the serving
Gateway. On Wesley's host, the exact resource-gated launch is:

```sh
/home/jarvis/bin/proof-disk-check --reserve-gib 8 && \
/home/jarvis/bin/heavy-proof upgrade-image /absolute/checkout -- \
  /absolute/checkout/run-upgrade-gate --release 2026.12.10 \
  --first-row-only --out /absolute/NEW_DIR
```

Published2026.12.10 was measured **present** with the unchanged synthetic18-stock-read,
20-turn/38-request fixture: exercised16MiB initial replay guard, low reported
usage, complete compaction absence and20/20 shipped-selector checks. This is not
provider cost/tokenizer proof or automatic overlay retirement; Chief owns that decision.

Native-v1 captures include a hash-validated relative `capture/frozen-fixture`
bundle. After moving the evidence directory, dependency-free re-audit needs no
Node/runtime install (only registry metadata is resolved):

```sh
./run-upgrade-gate --release 2026.12.10 --first-row-only \
  --review-image /relocated/evidence/native-run/capture --out /absolute/NEW_AUDIT
```

Older nonbundled captures can use explicit `--image-fixture /relocated/frozen-dir`;
manifest and all image hashes must match the immutable frozen receipt and stock
scenario. Absolute fixture paths embedded in old receipts are never followed
implicitly. See the [scenario contract and limits](scenarios/upgrade-gate/README.md).
