# Stock single-subagent completion fixture

## One-command public-source run

Prerequisites: Bash, Python 3.10+, Node 24, npm, and Linux `libzstd.so.1`.
Start from the public source checkout without installed dependencies. From its root:

```bash
./run-restricted-settle --out runs/restricted-settle-2026.12.8
```

This installs pinned published **2026.12.8** using this scenario's committed
`runtime/package.json` and `runtime/package-lock.json`, then runs the genuine
baseline in **tools** mode. To select the older pinned release:

```bash
./run-restricted-settle --version 2026.10.33 --mode tools --out runs/restricted-settle-2026.10.33
```

The older release uses `runtime-old/package{,-lock}.json`. Only these two full
version strings are accepted. Optional `--mode directory` selects directory
mode; neither mode disables tools. `--out NEW_DIR` is required and must not
exist (including a dangling symlink). Choose a different path for every attempt.

Automatic installation copies the selected manifest and lock into
`NEW_DIR/runtime`. It runs `npm ci --ignore-scripts --no-audit --no-fund`
in an allowlisted `env -i`: fresh `NEW_DIR/install-home`, distinct empty
`install-user.npmrc` and `install-global.npmrc`, a synthetic local
`NEW_DIR/npm-cache`, and explicit PATH/LANG/TZ/SHELL. No host environment,
npm config, keys, proxy settings or preload variables are passed to npm.
Package downloads require registry network access; this is distinct from the
fake loopback provider traffic used during capture. Installation logs remain
in `NEW_DIR/npm-ci.stdout` and `NEW_DIR/npm-ci.stderr`, including on failure.

The wrapper then runs:

```text
run.py --cli NEW_DIR/runtime/node_modules/openclaw/openclaw.mjs --mode MODE --out NEW_DIR/capture
```

The supported existing-install interface performs no installation or download:

```bash
./run-restricted-settle --cli scenarios/restricted-settle/runtime/node_modules/openclaw/openclaw.mjs --mode tools --out runs/restricted-settle-existing
```

Here `NEW_DIR` itself is the run output, preserving the original `--cli`
interface. `--cli` and `--version` are mutually exclusive.

The command prints the qualification, observed tool counts and definitions
equality, actual `sourceTool` and completion run ID. It also prints every
system block using a **1-based** index: exact text equality, UTF-8 text byte
delta, original raw-wire block equality/byte delta, cache markers, and the
first differing text line (or null). All cache breakpoint paths are printed,
including those outside system blocks. Deltas are completion minus ordinary.
No text is normalized. Raw HTTP requests/responses, logs, synthetic config,
environment, frozen input hashes, package manifests/lock and synthetic state
snapshots are retained. The wrapper performs no cleanup, even after failure;
retire idle generated dependencies/caches separately after checking processes,
disk use and source status. Resource/disk admission is the operator's
responsibility before running the command.

## What the scenario exercises

Only a fake loopback Anthropic SSE provider is used, with isolated
HOME/state/workspace. No real config or keys are read, no real model calls
are made, and no existing Gateway is contacted. A temporary stock Gateway is
started for this run and stopped by the runner. No scheduler, product patch,
forced `disableTools`, tools restriction or forged provenance is used.

An ordinary `chat.send` on `agent:main:main` executes real `sessions_spawn`
through the actual deferred `dispatch_action` schema, then real
`sessions_yield`. Exactly **one** child is spawned. Only after the ordinary
`agent.wait` terminal receipt plus persisted yielded result does the fake
child response finish. The stock Gateway must admit a third requester
provider request carrying the genuine single-child completion envelope.
Unmodified synthetic registry/transcripts are snapshotted at capture:
completion delivery is still pending, **not verified**. Qualification checks
provenance and phase ordering, and the requester completion's normal terminal
state after capture; it does not claim final channel delivery.

A **NEW scenario-specific scripted SSE handler** emits dispatch-to-spawn,
yield, unique fake child result, then completion final text. This deliberately
differs from the sealed original canned handler and recorder, which remain
unchanged. Distinct synthetic model IDs route child/requester responses.
Child response timing waits for an actual persisted yield and ordinary run
end; no completion event is fabricated. Unknown/extra provider turns fail
closed. No arbitrary tool can be emitted by the handler.

Tool Search is explicitly enabled in the selected tools or directory mode.
Code mode is false; the full profile is otherwise unmodified. Counts,
zero-tools observation, schema equality, per-block text and metadata are
outputs, never presets. The dispatcher is real, not a fake top-level
`sessions_spawn` declaration. There is no marker scenario or marker command.

## Measured tools-mode observations and limits

Previously measured pinned published runs (not promises for a new run):

- **2026.12.8:** tools **15 -> 15**; all three system block texts identical.
  Block 2 differs only in metadata, with a **-37 raw-wire byte** delta.
- **2026.10.33:** tools **14 -> 14**; both system blocks fully equal.

The observed source is `sourceTool=subagent_settle`, with an
`announce:requester-settle:...` completion run. Retain the actual provenance:
this is a genuine stock single-child yield/completion sequence, not a mixed
batch or in-turn settled-tool-finalization. It does **not** claim to exercise
a literal `subagent_announce`-only `disableTools` gate. The older release
omits the newer typed `subagentCompletions` field; qualification uses its
persisted legacy envelope, exact child identity and run linkage instead.

Qualification is automatic and fail-closed. No cache-hit, cache read/write
cost, savings or real-provider billing proof is established by synthetic
usage or cache markers. The imported comparator and sealed originals remain
unchanged; no core semantics are tuned to obtain zero tools.
