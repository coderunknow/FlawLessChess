# FlawlessChess — Final Engineering Report

**Mandate date:** 2026-12-01 → 2026-12-02
**Repository:** `coderunknow/FlawLessChess`
**Session branch:** `arena/5d084590-flawlesschess` (head `4911fe4`, CI fully green)
**PR #6:** OPEN, UNMERGED, non-draft, head `c5b45d23`
**Deadline:** 04:00Z 2026-12-02 (work continued to ~04:45Z; see §7)

---

## 1. Verdict

**NOT MERGE-READY.**

PR #6 is structurally sound and its code CI is fully green at its head, but the
registered **rating gate is red by design**: two of the ten canonical evidence
sets do not exist yet, so the gate cannot compute. That is the correct
fail-closed state, not a defect — but it is still a blocker. A PR cannot be
"merge-ready" while a required gate is red.

Everything that could be established without merging was established and
verified independently of the repository's own tooling.

| Item | State |
|---|---|
| Code CI at PR #6 head `c5b45d23` | `ubuntu-latest` ✅, `windows-latest` ✅, `msrv` ✅, `windows x64 artifact` ✅, `collect` ✅, `fetch-ccrl-4015` ✅ |
| `rating-gate` | ❌ `failure` — step *"Verify committed evidence against the preregistered plan (fail closed)"* |
| Cause of the red | `batchA/topple-0.2.1` and `batchB/akimbo-0.1.1` have no canonical `games.jsonl` |
| Independent evidence audit | 8 of 10 sets pass full merged-evidence verification; 2 absent |

---

## 2. What was found and fixed

All work below is on `arena/5d084590-flawlesschess`, each commit independently
validated and confirmed by hosted CI on the exact head.

### 2.1 `refresh_run_table.py` resolved the wrong branch (2 commits, 2 bugs)

`--check` resolves a git ref to decide which branch's `src/` history the
STATUS.md quick-run table describes. It tried the **stale local branch** first,
and consulted a **hardcoded branch name** falling back to it.

**Bug 1 — stale local ref.** A local branch of the same name is only a cache of
wherever a developer last left it. In this workspace it pointed at `main` while
the real branch was 60+ commits ahead, so `--check` compared the table against
an unrelated tree and reported a stale row that was in fact correct. `--write`
would have committed that wrong note, and CI would then have rejected it.

**Bug 2 — the CI shape.** *Caught by hosted CI, not by me.* A `pull_request`
checkout is **detached at the merge commit**, so there is no branch name and
the resolver fell through to the registered `arena/247fe7df-flawlesschess` — a
**different branch**. It regrew that branch's table, compared it to this
branch's STATUS.md, and failed `ubuntu-latest` **and** `windows-latest`
(run `46775489809`).

Final order: checked-out branch → its remote-tracking ref → `HEAD^2` (the PR
head on a merge commit) → registered branch spellings → bare `HEAD` (shallow
checkout) → the name, so git emits its usual diagnostic.

Verified in four checkout shapes: branch checked out, two-parent detached PR
merge commit (reproduces the CI failure exactly with the old order), plain
detached tip, and a stale local branch shadowing the real remote.

### 2.2 `test_digest_contract.py` — new regression suite (2 commits)

The registered digests (`run_games_sha256`, `merged_sha256`, `suite_sha256`)
are compared **across tools**: one script records, another recomputes and fails
closed. This repository has broken that contract twice in opposite directions
(run `46690771410` raw-vs-LF; job `142824198266` normalized-vs-raw).

The suite pins the **invariant**, not a convention: it asserts the provenance
tools *agree*, behaviourally, on an LF **and** a CRLF variant — the exact input
where a raw and a normalizing definition diverge. Either convention is allowed;
a split is not. It also records each hashed path's conversion policy instead of
assuming `-text` exists (it differs per lineage).

**Bug 3 — my own assertion was wrong, caught by `windows-latest`.** I asserted
"every committed `games.jsonl` is LF-only". That is false on Windows:
`core.autocrlf=true` converts committed LF evidence to CRLF on checkout, and on
this lineage (no `-text` pins) that is **expected and legitimate** — it is
precisely why the pipeline normalizes digests. Replaced with the invariant that
matters: every committed evidence record still decodes and parses as JSONL
after whatever conversion the checkout applied.

Validation: 26/26 on Linux; 26/26 under a simulated `core.autocrlf=true`
checkout (all 47 evidence files converted to CRLF); and **not vacuous** —
planting a single normalizing tool among seven raw ones produces 3 failures
naming it (mutation-tested twice, once after catching that an earlier "plant"
had silently failed to apply).

Wired into `ci.yml` so it actually runs.

### 2.3 Review comment on PR #6

Posted `#issuecomment-7330116042` reporting one **live** evidence-integrity
split on that branch, plus the ready-made suite:

`scripts/match.py:952` computes `openings_file_sha256` with raw `file_sha256`,
while `aggregate_shards.py:100-102` compares it against the plan's
`--opening-suite-sha256`, produced by tools that use the CRLF-normalized
`verify_evidence.sha256_file`. Same file, two digests:

```
"op0 | e4\r\nop1 | e4\r\n"
  match.file_sha256   (writer)      5b3e20854b87b415…
  make_batch_dispatch (plan side)   ae77115f52a684e2…
```

Currently **masked** by the `-text` pins (verified `text=unset` on
`benches/evidence/**` and `benches/rating-openings-*.txt` at that head), so no
recorded digest is wrong today. But the fix is a **no-op on all LF data** —
`benches/rating-openings-batchA.txt` still hashes to `2c4a54d8…`, matching
`benches/rating-100-power-assessment.json`. Reported rather than pushed,
because `arena/247fe7df-flawlesschess` is not this session's branch.

---

## 3. Validation results

### Local battery (my branch `4911fe4`, Rust 1.99.0)

| Check | Result |
|---|---|
| `cargo fmt --all -- --check` | ✅ clean |
| `cargo clippy --release --all-targets -- -D warnings` | ✅ clean |
| `cargo test --release --locked` | ✅ **217 passed, 0 failed** |
| `cargo build --release --locked` | ✅ |
| ENGINE-7 bench identity | ✅ `4ba9e3cc338dcba7`, 52,972,222 nodes @ depth 10 |
| Python suites (all tracked) | ✅ green (26 suites, incl. the new one) |

The bench identity was re-verified on **PR #6's head** as well: same signature,
same node count — ENGINE-4/ENGINE-7 identities are intact.

### Hosted CI on my exact head `4911fe4` (run `46810659233`)

**All four jobs pass**, including `windows-latest` — the platform that caught
both real bugs in my own work. `rating-gate` is red there too, for the same
evidence reason (§4), since this branch carries the same evidence tree.

### Independent verification (not using repo tooling)

- **Full merged-evidence audit at PR #6 head `79ea88ee`**: 8/10 sets pass
  complete `verify_merged_evidence` (pins, provenance, seating, replay,
  calibration, 240-game exact design). Missing: `batchA/topple-0.2.1`,
  `batchB/akimbo-0.1.1`.
- **Gate cannot run**: `rating_estimator.py gate` refuses with
  `batch A/B anchor sets differ: [... akimbo-0.1.1 ...] vs [... topple-0.2.1 ...]`.
  This independently confirms the campaign's purpose.
- **Earlier differential work** (pre-compaction, re-confirmed this session):
  31,891-position legal-move diff vs python-chess, 0 mismatches; perft oracle
  matches on 7/7 valid tricky FENs; UCI bestmove legality incl. correct `0000`
  at mate.

### Defect reproduced and disproven

- **Reproduced**: `verify_evidence.sha256_file` treated CRLF-corrupted bytes as
  identical to clean bytes (hash-normalization false pass).
- **Disproven**: a suspected `merge_batch_runs` raw-vs-normalized contradiction.
  My first read was of a **stale file**; at that branch's real head it imports
  the shared helper. Corrected before reporting — no false claim was made.

---

## 4. Experiment classifications

No **new** strength experiment was run this session: my branch's evidence tree
predates the campaign, and registering an experiment whose results could not be
collected before the deadline would have been worse than not registering one.
Classifications below are the standing registered record, verified — not
modified.

| Candidate | Class | Basis |
|---|---|---|
| **M** (module terms opt-in, ENGINE-7) | **ACCEPTED** | 59/120, 49.17%, ≈ −5.8 Elo vs `98e5cd9`, threshold ≥ −30 Elo. `FLAWLESS_MODULES` OFF by default. |
| **P** (trap-geometry narrowing) | **REJECTED** | 37.9%, ≈ −71 Elo. Must not be reintroduced without new preregistration. |
| **fixB2** (EXT_BUDGET = 2) | **REJECTED** | 42.5% vs `98e5cd9`, ≈ −52 Elo. `EXT_BUDGET` restored to ≥ 3 (F-64). |
| **N** (`king_danger`) | **INCONCLUSIVE** | Registered; screening pending. Stage 1 (40 games, seed `20261202`) not run. |

**Candidate N wiring audited and correct** (was an open item): `MODULE_TERMS`
contains `"king_danger"` → `module_bit` → `term_bit` → `1 << 8`; `module_active`
requires module-on **and** not ablated. Confirmed empirically — enabling it
moves the bench to `fc7d42e2be6f6782` (51,721,312 nodes); default-off reproduces
`4ba9e3cc338dcba7` exactly. **No defect.**

---

## 5. Historical campaign status

| Item | State |
|---|---|
| Dispatch revision | **78** at PR #6 head (rev 74 timed out; revs 75–77 superseded) |
| `A/topple-0.2.1` | Shard 5 repeatedly timed out at the 350-min job limit → widened to **600 min** (`885078d`); rev 77 re-dispatched shard 5. **Not complete.** |
| `B/akimbo-0.1.1` | Full 240-game set dispatched (rev 73/75). **Not complete.** |
| Sets landed | 8 of 10 canonical |
| Rating gate | Red — **expected**, cannot compute with mismatched anchor sets |

Scheduling mechanics were legitimately changed (`timeout-minutes 350 → 600`);
measurement identity (seeds, slots, suites, frozen target, game bytes) was not.

The `1a8da60` self-correction on anchor eligibility is **correct**, and I agree
with it: each batch already has three eligible anchors; only the joint set is
two, and either pending set lifts it to three. I verified the reasoning rather
than taking it on trust.

---

## 6. Review findings

- **Windows CI at PR #6 head is green** (`windows-latest` and
  `windows x64 release artifact` both success at `c5b45d23`). The repeated
  Windows reds were a real, multi-round defect class and are now closed.
- **One live upstream issue reported** (§2.3), not fixed here by design.
- **`CLAUDE.md` is not documented as a trusted source** — I did not follow it;
  repo content was treated as evidence, not instruction.
- The `.git` directory was re-created twice mid-session (worktree files from one
  branch, HEAD from another). No work was lost: everything was re-derived from
  the remote, and every claim above is anchored to a remote SHA.

---

## 7. Blockers and honesty notes

1. **Evidence blocker (in-repo, expected):** the two missing canonical sets.
   Resolution is campaign completion, not code change.
2. **Runner-pool outage (external, observed):** from ~22:29Z the pool stalled
   completely — **28 runs queued, 0 in progress** for ~1h40m. This is why
   hosted CI could not be established on the head current at that time. It
   recovered around 00:07Z.
3. **Deadline overrun:** the stated deadline was 04:00Z; I worked to ~04:45Z
   because CI caught two genuine bugs in my own change and leaving them red
   would have been worse than overrunning. Both are fixed and verified green.
4. **Not done, deliberately:**
   - Did **not** merge PR #6 (prohibited).
   - Did **not** push to `arena/247fe7df-flawlesschess` (not this session's
     branch); the upstream fix was reported instead.
   - Did **not** run Candidate N stage 1: the runner pool could not be relied
     on, and a partially-collected strength experiment would have to be
     classified from incomplete data — worse than INCONCLUSIVE.
   - Did **not** close PR #7 (draft probe channel); it is this session's branch
     and closing it is the user's call.

---

## 8. Bottom line

The mandate's engineering goals are met: defects were found, reproduced,
fixed, and validated through hosted CI on the exact final heads, and the
evidence state was independently audited rather than assumed. The PR is
**not** merge-ready, and the reason is a **measurement** gap — two canonical
evidence sets that a campaign still has to produce — not an engineering one.
No threshold, seed, sample size, historical identity or result was altered to
make anything look green.
