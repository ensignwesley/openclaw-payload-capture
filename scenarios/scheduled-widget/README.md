# Core scheduled widget baseline

Synthetic inputs only. Core show_widget, no plugin. Real cron.add/run agentTurn
with toolsAllow ["*", "show_widget"] then ordinary chat.send on agent:main:main;
also reverse order after sessions.reset. Both turns share one main session per pair.
--mode tools|directory explicitly records tools.toolSearch.mode, not inferred default.
Model catalog refresh and startup update checking disabled to prevent remote fetches.
Fresh HOME/state/config/environment allowlist; loopback fake Anthropic handler only,
no real keys, provider calls, real-model behavior, cost, cache hits or fix claims.
Raw per-block text and cache_control compared without normalization; indices 1-based.
Block text drift is the row under test; marker-only differences reported separately.
Tool definitions compared independently. Never tune inputs to hit a byte count.

Install runtime/package.json with npm install --ignore-scripts --no-audit --no-fund
--prefix runtime, then python3 run.py --mode tools --out /tmp/widget-tools
(directory control: --mode directory, new output path). Setup failures are not negatives.
Unchanged recorder/canned response and provenance verification retained.
Current release first (2026.12.8 at intake), then 2026.10.33. See measured results below.

One-command entry point from repository root (requires Python3, Node and npm):

```sh
./run-scheduled-widget --version 2026.12.8 --mode tools --out /tmp/widget-baseline
```

This installs only the named published release, disables install scripts, validates
an isolated config, captures both orders and prints per-block differences. Use a
new output directory for each mode/version. The output retains package locks,
raw bodies and CLI receipts. Install network fetches packages; runtime upstream
is loopback only. No plugin is loaded. On this operator's host the command must
run through heavy-proof and its disk-admission gate, not inline under Gateway.

## Measured baseline (2026-12-11)

Published **2026.12.8**, explicit tools mode, both orders: all three raw system
block texts equal within each pair. The first turn determines whether widget
or dashboard guidance remains in the pair. Tool definitions equal (14 in the
scheduled-first pair; 15 in the ordinary-first pair). In directory mode text
also remains equal; scheduled-first definitions change 14→15, reverse 15→15.
In all four pairs block 2 loses its ephemeral cache marker on request two;
this **metadata-only observation is separate from widget text drift**.

Published **2026.10.33**, both configured modes/orders: two raw system blocks.
Block 1 remains equal, with its ephemeral marker. Block 2 changes by −376 bytes
scheduled→ordinary and +376 bytes ordinary→scheduled. It has **no cache marker**.
All 14 tool definitions stay equal. First differing text line is 23, an automation
tool description (scheduled scope vs ordinary scope). Later changed lines add
or remove the core show_widget summary and swap widget/dashboard guidance:

```diff
-`show_widget`: author widgets using this turn's schema. pin=true saves to the dashboard; status=pinned means the widget is on the session dashboard. Follow result.presentation when present. Inline availability is per turn, including after restart.
-`dashboard`: layout/plugin widgets, not HTML authoring; never for opening a browser side panel. For a saved widget, use action="focus_tab" with its tabId.
+`dashboard`: layout/plugin widgets, not HTML authoring; never for opening a browser side panel. For a saved widget, use action="focus_tab" with its tabId. Custom authoring is unavailable this turn, not unsupported by dashboards.
```

This is the scheduled→ordinary direction; the reverse pair reverses those lines.
The 376-byte figure includes other changed lines, not only this excerpt.
The directory diagnostic log independently names the compact-directory branch.
These are raw **Anthropic-message transport** block indices, not logical prompt
section indices. The changed old block has no marker of its own, **but later message blocks do**;
their cacheable prefix includes preceding system text. Lack of a marker on this
block does not mean it is excluded from all caching. The older payload therefore
shows real widget-guidance drift in a system prefix; the precise correspondence
to another deployment's logical block 3 needs confirmation. This is not a cache-hit
or token-loss measurement. Do not equate transport indices or the total byte delta
with another deployment's numbers. Results do not establish whether another
deployment's local patch is necessary or unnecessary.

No product patch, live model, real credentials or upstream issue/comment/PR.
No normalization, no input tuning to reproduce a particular size or block index.
