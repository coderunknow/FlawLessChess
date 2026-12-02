# The gate needs a third eligible anchor — and the pool does not have one yet

Computed 2026-12-02 ~00:10Z from the committed evidence, with
`scripts/rating_estimator.py` itself (no hand arithmetic). This is a finding
about the *registered plan*, not a defect in the code: the estimator does exactly
what RATING_PROTOCOL §8.2/§8.3/§9.4 says it must, and the consequence is that
completing the two missing evidence sets will **not** turn the gate green.

## What was measured

Every anchor with evidence in both batches:

| anchor | batch A score | batch B score | verdict |
| --- | --- | --- | --- |
| `topple-0.1.1` | 0.3104 | 0.2750 | eligible |
| `wyldchess-1.1` | 0.8229 | 0.7792 | eligible |
| `wowl-1.3.7` | **1.0000** | **0.9938** | **excluded (boundary)** |

`batch_estimate` on batch A alone: `theta = 2396.21`, eligible
`['topple-0.1.1', 'wyldchess-1.1']`. On batch B: `theta = 2296.22`, same two
eligible. `wowl-1.3.7` is reported with
`boundary: true, gate_eligible: false, score: 1.0` and the registered reason
"boundary score s=1.000 (non-finite Elo) — excluded from WLS and gate per
RATING_PROTOCOL §8.3/§9.4; replace with a nearer calibrated anchor and collect
fresh pre-registered evidence; never clamp".

The joint rule then keeps only anchors eligible in **both** batches
(`rating_estimator.py`, `run_gate`), and the gate's first conjunction is:

```
>= 3 gate-eligible anchors with evidence in both batches
```

Measured jointly eligible set: `['topple-0.1.1', 'wyldchess-1.1']` — **2**.
So that check fails, and it will fail after `batchA/topple-0.2.1` and
`batchB/akimbo-0.1.1` both complete, because neither of those anchors can
rescue it alone (see below).

## Why finishing the campaign does not fix it

Completing the sets adds evidence to four anchors:

| anchor | in A after completion? | in B after completion? |
| --- | --- | --- |
| `akimbo-0.1.1` | yes (already canonical) | **yes (rev 75, running now)** |
| `topple-0.2.1` | **yes (232/240 + 8 pending)** | yes (already canonical) |

Both would then have evidence in both batches, so they become *candidates*. But
eligibility also requires not being boundary/saturated in either batch. That
cannot be predicted from partial data, and the committed partial results point
the wrong way for `akimbo`: its batch-A score is **0.2417** (near the boundary
the other way) and `topple-0.2.1`'s batch-B score is **0.1500**. A pair of very
low scores is exactly the regime where bootstrap replicates start hitting
`-inf`. If either anchor is excluded in either batch, the joint count stays at
2 and the gate fails identically.

So the honest statement is: **the campaign's completion is necessary but not
sufficient.** It may or may not deliver a third eligible anchor, and if it does
not, the gate needs a pool change — a nearer calibrated anchor, agreed and
preregistered before its evidence is collected (§9.4), not a threshold change.

## What this means for merge readiness

* The rating gate is one of the eleven definition-of-done conditions, so it
  cannot currently be reported green, and "wait for the last two sets" is not a
  complete answer.
* Nothing here permits weakening the gate. Adjusting the anchor set changes the
  registered measurement, so it needs an explicit preregistered amendment;
  adjusting the ≥3 rule would be weakening an acceptance criterion, which is
  out of bounds.
* The evidence work already done is not wasted: 8 of 10 sets are canonical,
  1,920 counted games verify, and the estimator produces a coherent
  `theta ≈ 2396` (batch A) / `2296` (batch B) with the two eligible anchors.

## The specific question for the campaign owner

The pool has six anchors. Two are ineligible for this gate by construction
(`wyldchess-1.2` has no batch evidence; `wowl-1.3.7` is boundary). `topple-0.1.1`
and `wyldchess-1.1` are the two that work. The candidates for a third are
`akimbo-0.1.1` and `topple-0.2.1` once their sets complete — and if neither
qualifies, a nearer calibrated anchor has to be added to the pool and its
evidence collected under a fresh preregistration.

That decision is above this session's authority: adding an anchor changes the
registered comparison. What this session can and did do is measure the state
precisely, and record it before the remaining shards finish, so the result is
not discovered later as a surprise.
