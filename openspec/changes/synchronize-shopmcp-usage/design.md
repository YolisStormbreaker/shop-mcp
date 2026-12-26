# Design

`pace.py` remains the single source of truth; the hardening extends it instead of adding
a second coordinator.

- **One ledger for every agent/worktree**: `SHARED_DB` is outside the repo
  (`~/Library/Application Support/shop-pace/pace.sqlite`, env `SHOP_PACE_DB` overrides).
  On first use in production mode the old repo-local `cache/pace.sqlite` is copied over
  under an exclusive file lock (no check-then-replace race);
  the legacy path was replaced by a symlink to the shared file so old processes and
  docs still point at the same data. Tests use `OFF` (unittest/pytest loaded or
  `-m unittest`) and a temp DB, never the shared file.
- **Groups (`GROUPS`)**: sites behind one WAF/IP share event counts, gaps and block
  lookups (`servicepipe`: perekrestok, 5ka, samokat; `yandex`: ym, lavka). Existing
  per-site rows in the ledger are preserved; queries use the group's site list, so a
  ban recorded on any member stops every member. Baseline rules keep per-site POLICY
  shapes.
- **Reservation lifecycle**: `acquire` checks the ledger, sleeps for its slot, then
  re-checks the block before sending; a block recorded during the sleep wins.
  `blocked` is transactional, dedupes a same-kind stop already active, and builds its
  refusal from the inserted row instead of re-reading it. Grouped sites use the tightest
  policy across the group (max gap, min cap per window), so a looser member cannot raise
  the group's rate. `clear` is transactional,
  refuses to lift a ban when any active ban row exists without `--ban`, and updates only
  active rows of the group.
- **ServicePipe numbers**: incident rows (check 13/22/22, ban 4/48/70) bound the new
  caps strictly (`3/15/45`) with `api` gap 15 s and `page` gap 20 s. Tests pin the caps
  below both rows and pin that a cap/block on one ServicePipe site is shared.
- **URL enforcement**: `SITE_HOSTS` maps known domains to budget sites;
  `Tab.goto`, `capture` and `netlog.record` call `pace.check_site`, rejecting a URL
  that belongs to another known shop rather than charging the wrong budget.
- **Closed paths**: every network path found by the audit now acquires a slot before
  sending (Messenger RPC/send, Lavka delivery-info/click, VkusVill filtered search/cart
  clicks/favorites, Samokat SET_JS, Pyaterochka press, YM cart step, Tab.heal reload);
  `wb` re-raises `pace.Refused`; `watch` caps the Avito shipping batch to `SHIP_MAX`
  and records a 439 block. `Tab.heal` takes a page slot and checks the reloaded page;
  `tab_for` releases the lock on heal errors.
- **Bugs fixed alongside**: `_find_tab` matches hostname boundaries, Messenger chat
  pagination stops when the cursor does not advance, Gold Apple cart without cart-id
  returns `NO_CART`, Pyaterochka removal stops when a press changes nothing.

Risks: changing the ledger path on a machine with running old MCP processes — the
symlink keeps both paths on one sqlite file; WAL allows concurrent readers/writers.
Live site behavior (whether a block page matches a signature) is not exercised offline.
