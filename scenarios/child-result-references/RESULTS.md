# Captured observations — 2026-12-11

Both runs used identical frozen scenario, handler, markers and tools-mode config
recipe. Current published **2026.12.8 was measured first**, then **2026.10.33**.
The current version was resolved live from the npm registry before measurement.
Each portable install-and-proof command completed with actual exit status 0,
under 3 GiB memory / 256 MiB swap limits, with no OOM. Seven lightweight
regression tests pass. No paid provider was used.

| Version | Completion A / B | Next ordinary A / B | Observation |
| --- | --- | --- | --- |
| 2026.12.8 | 1 / 1 | 1 / 1 | No duplicate body |
| 2026.10.33 | 2 / 2 | 1 / 1 | Completion duplicates both bodies |

Every number is both the raw ASCII marker count in the FULL request and the
number of decoded JSON-string occurrences. Bodies are actual child responses,
not echoes of task inputs or the neutral requester completion reply. There
were no marker occurrences in precompletion requester requests, child inputs,
schemas or system messages.

For **2026.12.8**, both markers occur in the genuine combined completion message
at `$["messages"][9]["content"]` (role `user`), positions 1477 and 1740. The next
ordinary request retains these same single historical body occurrences, not a
second runtime preview.

For **2026.10.33**, both occur first in the genuine combined completion message
at `$["messages"][8]["content"][0]["text"]` (role `user`), positions 1477 and 1740.
They occur again in `$["messages"][9]["content"]` (role `user`), positions 805 and
1136, in the **Child results awaiting delivery** runtime context, as complete
`result_json` values (`result_truncated=false`). These are inlined bodies, not
references alone. On the next ordinary request, only the original historical
completion-body occurrence remains for each child; no post-delivery duplicate
was observed.

Both versions produced exactly one real requester-settle batch with exactly
two registered distinct child run/session identities, both terminal OK.
Provenance is genuinely `inter_session` / `subagent_settle`, with
`announce:requester-settle` idempotency linkage; it is not a relabeled literal
`subagent_announce` path. The current version additionally persisted two typed
completion envelopes; the older version does not have that field. Raw stored
metadata is retained rather than synthesizing an older typed envelope.

Both registries were pending at completion-provider capture. The actual
requester completion finished, and normal registry records changed to logical
`delivered` for both children before the next ordinary request was sent. No
physical channel delivery is claimed. Thus the older result reproduces the
completion-time duplicate-body shape, not an after-delivery pending-preview
bug and not a measured provider charge. The current result is negative only
for this prescribed fixture, not every possible completion path.

Raw requests/responses, events, public RPC receipts, read-only database
snapshots and per-occurrence snippets are in the selected output directory.
`capture/qualification.json` provides machine-readable counts and provenance.
Terminal host resource receipts are separate from synthetic usage accounting.
Installed dependencies and per-attempt npm `_cacache` were retired only after
terminal/inactive/no-process checks; source, locks, npm logs and raw captures
were retained.
