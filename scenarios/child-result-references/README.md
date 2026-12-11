# Child result references — synthetic two-child fixture

This standalone scenario makes an ordinary requester dispatch **two real local
Gateway subagents**, `fixture/child-a` and `fixture/child-b`, then call
`sessions_yield`. Both child responses are blocked until both requests have
arrived and the ordinary requester has terminally yielded with a persisted tool
result. Both barriers are then released. No provenance, delivery metadata or
product gates are synthesized or modified.

## Portable command

Run from the repository root in an isolated resource-limited job (3 GiB memory,
256 MiB swap recommended):

```sh
./run-child-result-references --version 2026.12.8 --out /tmp/child-references-current
```

Then use a different new output directory and `--version 2026.10.33` for the older
published release. Installation is locked `npm ci --ignore-scripts`, using a
fresh HOME, empty distinct user/global npmrc, isolated npm cache and an env
allowlist. The Gateway has a separate fresh HOME/state/workspace, loopback-only
synthetic Anthropic-compatible upstream, no real keys, no fallbacks, no utility
model, no plugins/catalog refresh/update checks/browser/discovery. Models are
text-only, 200k context, max 2048 output. Tools mode is enabled, full profile,
codeMode false. Existing installations may be supplied using `--cli` instead;
that skips installation, not isolation. The entrypoint does not enforce host
resource policy itself; wrap it with your resource-limited job runner.

## Qualification and counts

`capture/qualification.json` reports each marker's raw ASCII count in the FULL
request body and decoded JSON-string occurrences, exact paths, roles, positions,
snippets, system/schema sections, and exact result-body appearances. No raw
normalization or deduplication is performed. Results must not occur in initial
requester/task/schema inputs or neutral canned requester replies. The markers
are introduced only by the two fake child responses.

Each raw provider request/response, supported public RPC stdout/stderr,
Gateway log, websocket events, read-only SQLite backups/decoded rows and JSON
registry snapshots are retained. The genuine persisted completion must carry
exactly the two registered child identities, both terminal OK, with
`subagent_settle` provenance and `announce:requester-settle` linkage. Current
storage has typed completion envelopes; the older version's read-only adapter
uses real envelope text, registry batch IDs and persisted provenance instead.
Separate partial completion requests are retained but are NOT relabeled as a
combined batch; qualification fails honestly.

The next ordinary same-session request is sent only after the actual requester
completion is terminal and the normal registry delivery record has updated.
This proves logical delivery only, not physical channel delivery. Duplicate
body appearances in completion or next request are positive; one copy is not.
Fake usage does not establish real paid token usage or cost. A setup failure or
resource failure is not a negative result.

Lightweight regressions:

```sh
python3 -m unittest discover -s scenarios/child-result-references -p 'test_*.py' -v
```

Process exit 0 means the genuine capture and qualification completed, not that
duplication is absent. Inspect the reported verdict and per-marker/full-body
counts; a valid older-build capture can reproduce duplicate bodies successfully.
