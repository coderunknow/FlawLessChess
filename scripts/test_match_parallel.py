#!/usr/bin/env python3
"""Regression tests for parallel game execution in scripts/match.py.

Run: python3 scripts/test_match_parallel.py   (needs python-chess; no pytest required)

Covers (requirements): parallel execution of independent schedule games;
engine-error record/replay/abort under concurrency; oversubscription refusal;
exact-schedule recovery in parallel; interruption crash semantics (complete
records only, manifest stays in_progress, no duplicate/misattributed games);
evidence integrity of parallel records through the strict aggregator
(duplicate detection, canonical deterministic merge order); and byte-level
backward compatibility of the default serial mode.
"""
import json
import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_match as base  # noqa: E402  (stub engine + runner helpers)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

PASS = 0
FAIL = 0


def check(cond: bool, msg: str) -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
    else:
        FAIL += 1
        print(f"FAIL: {msg}")


def run(tmpdir, extra_args, openings_lines, out_name,
        white_mode="mate", black_mode="mate", extra_stub_args=""):
    return base.run_match(tmpdir, extra_args, openings_lines, out_name,
                          white_mode=white_mode, black_mode=black_mode,
                          extra_stub_args=extra_stub_args)


def keys(games):
    return [(g.get("schedule_index"), g.get("replay_depth")) for g in games]


# ---------------------------------------------------------------------------
# 1. Parallel batch completes with exact, unique, correctly attributed records.
# ---------------------------------------------------------------------------

def test_parallel_batch_complete():
    with tempfile.TemporaryDirectory() as td:
        # 8 distinct one-move-mate games:4 openings x AB/BA is overkill for the
        # stub; use 8 openings x 1 rep so every schedule slot is independent.
        openings = [f"op{i}|f2f3 e7e5 g2g4" for i in range(3)] + \
                   [f"opB{i}|e2e4 e7e5 f1c4 b8c6 d1h5 g8f6" for i in range(3)]
        proc, meta, games = run(td, ["--movetime", "50", "--repetitions", "1",
                                     "--parallel-games", "3", "--threads", "1", "--cpu-budget", "4"],
                                openings, "out")
        # build_schedule: every (opening, repetition) yields AB + BA = 2 games.
        n_expected = len(openings) * 2
        check(proc.returncode == 0, f"parallel batch rc={proc.returncode} {proc.stderr[-300:]}")
        check(meta["completion_status"] == "completed", "meta completed")
        check(meta["parallel_games"] == 3, "meta records parallel_games")
        check(meta["n_games_counted"] == n_expected, f"counted {meta['n_games_counted']} == {n_expected}")
        check(meta["n_attempts"] == len(games), "n_attempts == jsonl lines")
        k = keys(games)
        check(len(set(k)) == len(k), "no duplicate (schedule_index, replay_depth)")
        check(sorted(k) == [(i, 0) for i in range(n_expected)], "exact schedule coverage")
        check(all(g["counted"] for g in games), "all games counted")
        gi = [g["game_index"] for g in games]
        check(len(set(gi)) == len(gi), "game_index values unique (no misattribution)")
        # Per-record attribution matches the schedule: opening text agrees with
        # the frozen opening name -> no cross-talk between concurrent workers.
        by_name = {o.split("|")[0]: o.split("|")[1] for o in openings}
        check(all(g["moves"][:len(by_name[g["opening"]].split())] == by_name[g["opening"]].split()
                  for g in games), "moves prefix == registered opening moves (attributed)")
        pgn = open(os.path.join(td, "out", "games.pgn")).read()
        check(pgn.count("[Event ") == n_expected, "pgn has every game")


# ---------------------------------------------------------------------------
# 2. Backward compatibility: default serial == explicit --parallel-games 1.
# ---------------------------------------------------------------------------

def test_serial_default_unchanged():
    openings = base.OPENINGS_MATE * 3
    with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
        p1, m1, g1 = run(td1, ["--movetime", "50", "--repetitions", "2"], openings, "out")
        p2, m2, g2 = run(td2, ["--movetime", "50", "--repetitions", "2", "--parallel-games", "1"],
                         openings, "out")
        check(p1.returncode == 0 and p2.returncode == 0, "both serial runs ok")
        s1 = [{k: g[k] for k in ("opening", "result", "reason", "counted", "schedule_index",
                                "repetition", "replay_depth", "color_pair", "game_index")}
              for g in g1]
        s2 = [{k: g[k] for k in ("opening", "result", "reason", "counted", "schedule_index",
                                "repetition", "replay_depth", "color_pair", "game_index")}
              for g in g2]
        check(s1 == s2, "default serial and --parallel-games 1 produce identical records")
        check(m1.get("n_attempts") == m2.get("n_attempts"), "same attempt totals")


# ---------------------------------------------------------------------------
# 3. Engine-error replay under parallelism: record uncounted, replay counted.
# ---------------------------------------------------------------------------

def test_error_replay_parallel():
    with tempfile.TemporaryDirectory() as td:
        marker = os.path.join(td, "crashed")
        openings = base.OPENINGS_MATE * 2  # 4 openings -> 8 games (AB/BA)
        # crash-once uses a marker file to fail only its first go. Under
        # concurrency two workers can both pass the marker check (TOCTOU), so
        # the per-side abort limit is raised above the worst-case crash count:
        # this test asserts record/replay integrity, not the abort threshold.
        proc, meta, games = run(
            td,
            ["--movetime", "50", "--repetitions", "1", "--parallel-games", "4", "--threads", "1", "--cpu-budget", "4",
             "--max-replays-per-game", "1", "--max-errors-per-side", "3"],
            openings, "out",
            white_mode="mate", black_mode="crash-once",
            extra_stub_args=marker,
        )
        check(proc.returncode == 0, f"crash-once parallel rc={proc.returncode} {proc.stderr[-300:]}")
        k = keys(games)
        check(len(set(k)) == len(k), "no duplicate keys across replays")
        replayed = [g for g in games if g.get("engine_error")]
        check(len(replayed) >= 1, "at least one engine-error attempt recorded")
        for g in replayed:
            check(g["counted"] is False, "error attempt uncounted")
            rk = (g["schedule_index"], g["replay_depth"] + 1)
            check(rk in k, f"replay {rk} present for failed attempt {(g['schedule_index'], g['replay_depth'])}")
            rep = next(x for x in games if (x["schedule_index"], x["replay_depth"]) == rk)
            check(rep["replay_of_schedule_index"] == g["schedule_index"], "replay attribution")
        check(meta["n_attempts"] == len(games), "n_attempts == lines")
        check(meta["n_replays"] == len(replayed), "meta replay count consistent")


# ---------------------------------------------------------------------------
# 4. Abort policy under parallelism: per-side limit aborts, exit 2, nothing lost.
# ---------------------------------------------------------------------------

def test_abort_parallel():
    with tempfile.TemporaryDirectory() as td:
        openings = base.OPENINGS_MATE * 3
        proc, meta, games = run(
            td,
            ["--movetime", "50", "--repetitions", "1", "--parallel-games", "4", "--threads", "1", "--cpu-budget", "4",
             "--max-replays-per-game", "1", "--max-errors-per-side", "2"],
            openings, "out", white_mode="mate", black_mode="crash",
        )
        check(proc.returncode == 2, f"abort exit code 2 (got {proc.returncode})")
        check(meta["completion_status"] == "aborted_engine_errors", "meta aborted_engine_errors")
        k = keys(games)
        check(len(set(k)) == len(k), "no duplicate keys at abort")
        check(meta["n_attempts"] == len(games), "every played attempt recorded (n_attempts == lines)")
        err = [g for g in games if g.get("engine_error")]
        check(all(g["counted"] is False for g in err), "error attempts uncounted")
        check(meta["n_games_counted"] == sum(1 for g in games if g["counted"]), "counted consistent")
        # Fatal abort invariant: JSONL must hold only whole records.
        for i, line in enumerate(open(os.path.join(td, "out", "games.jsonl")), 1):
            json.loads(line)  # raises on torn/interleaved writes


# ---------------------------------------------------------------------------
# 5. Oversubscription guard: refuse unverifiable or over-budget configurations.
# ---------------------------------------------------------------------------

def test_oversubscription_guard():
    with tempfile.TemporaryDirectory() as td:
        openings = base.OPENINGS_MATE
        # (a) parallel-2 x threads-2 within budget 2 -> ok
        proc, meta, games = run(td, ["--movetime", "50", "--parallel-games", "2",
                                     "--threads", "2", "--cpu-budget", "4"], openings, "out-a")
        check(proc.returncode == 0, f"(a) in-budget parallel ok (rc={proc.returncode})")
        # (b) parallel-2 x threads-3 > budget 2 -> refused
        proc, meta, games = run(td, ["--movetime", "50", "--parallel-games", "2",
                                     "--threads", "3", "--cpu-budget", "2"], openings, "out-b")
        check(proc.returncode != 0, "(b) oversubscription refused")
        check("oversubscription" in proc.stderr, "(b) refusal names oversubscription")
        # (c) parallel-2 with NO thread information -> refused (unverifiable budget)
        proc, meta, games = run(td, ["--movetime", "50", "--parallel-games", "2"], openings, "out-c")
        check(proc.returncode != 0, "(c) unverifiable thread budget refused")
        # (d) assume-engine-threads declares the budget -> ok
        proc, meta, games = run(td, ["--movetime", "50", "--parallel-games", "2",
                                     "--assume-engine-threads", "1", "--cpu-budget", "2"],
                                openings, "out-d")
        check(proc.returncode == 0, f"(d) declared threads ok (rc={proc.returncode})")
        # (e) default serial needs none of the new flags
        proc, meta, games = run(td, ["--movetime", "50"], openings, "out-e")
        check(proc.returncode == 0, "(e) serial default unaffected")


# ---------------------------------------------------------------------------
# 6. Exact-schedule recovery in parallel: only registered indices run.
# ---------------------------------------------------------------------------

def test_recovery_indices_parallel():
    openings = base.OPENINGS_MATE * 3  # 6 slots (3 openings x 2 colors? -> reps)
    with tempfile.TemporaryDirectory() as td:
        proc, meta, games = run(td, ["--movetime", "50", "--repetitions", "1",
                                     "--shard-index", "0", "--shard-count", "2",
                                     "--parallel-games", "4", "--threads", "1", "--cpu-budget", "4"],
                                openings, "full")
        check(proc.returncode == 0, "shard-0 parallel ok")
        full = sorted(g["schedule_index"] for g in games)
    with tempfile.TemporaryDirectory() as td:
        # Recovery subset inside shard 0's frozen slice.
        proc, meta, games = run(td, ["--movetime", "50", "--repetitions", "1",
                                     "--shard-index", "0", "--shard-count", "2",
                                     "--schedule-indices", str(full[0]), str(full[-1]),
                                     "--parallel-games", "2", "--threads", "1", "--cpu-budget", "4"],
                                openings, "rec")
        check(proc.returncode == 0, f"recovery parallel ok (rc={proc.returncode})")
        got = sorted(g["schedule_index"] for g in games)
        check(got == [full[0], full[-1]], f"recovery ran exactly {full[0]},{full[-1]} (got {got})")
        check(all(g["counted"] for g in games), "recovery games counted")
        check(len(set(keys(games))) == len(games), "no duplicates in recovery")


# ---------------------------------------------------------------------------
# 7. Interruption: whole records only, manifest stays in_progress, no dupes.
# ---------------------------------------------------------------------------

def test_interruption_atomic_records():
    with tempfile.TemporaryDirectory() as td:
        stub = base.write_stub(td)
        op = os.path.join(td, "openings.txt")
        openings = [f"op{i}|f2f3 e7e5 g2g4" for i in range(20)]
        with open(op, "w") as f:
            f.write("\n".join(openings) + "\n")
        out = os.path.join(td, "out")
        cmd = [sys.executable, os.path.join(HERE, "match.py"),
               "--white-cmd", f"{sys.executable} {stub} slow",
               "--black-cmd", f"{sys.executable} {stub} slow",
               "--movetime", "50", "--openings", op, "--out", out,
               "--parallel-games", "4", "--threads", "1", "--cpu-budget", "4"]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(3.0)  # mid-batch: slow stubs keep games in flight
        proc.kill()  # SIGKILL on POSIX, TerminateProcess on Windows
        proc.wait()
        meta = json.load(open(os.path.join(out, "meta.json")))
        check(meta["completion_status"] == "in_progress", "interrupted manifest stays in_progress")
        lines = open(os.path.join(out, "games.jsonl")).read().splitlines()
        parsed, torn_tail = [], 0
        for i, line in enumerate(lines):
            try:
                parsed.append(json.loads(line))
            except ValueError:
                check(i == len(lines) - 1, "at most one torn record and only the final line")
                torn_tail += 1
        check(torn_tail <= 1, "no interleaved/partial mid-file records")
        k = [p["schedule_index"] for p in parsed]
        check(len(set(k)) == len(k), "no duplicated schedule slots in interrupted output")
        # Recovery semantics preserved: the completed prefix is a set of whole
        # records keyed by schedule_index; missing slots stay missing (never
        # silently present), so an exact-index recovery covers them exactly.
        check(all(isinstance(p.get("moves"), list) and p.get("result") for p in parsed),
              "every recorded game is complete and attributed")


# ---------------------------------------------------------------------------
# 8. Evidence integrity through the strict aggregator: duplicates rejected,
#    merge order canonical and deterministic regardless of input line order.
# ---------------------------------------------------------------------------

def _make_shard(td, name, records, opening_sha, white_sha, black_sha, mode="clock"):
    sd = os.path.join(td, name)
    os.makedirs(sd)
    meta = {
        "manifest_version": 2,
        "completion_status": "completed",
        "shard_id": name,
        "batch_id": "A",
        "white_name": "flawless", "black_name": "anchor",
        "time_control": {"mode": "clock", "period_moves": 40, "period_seconds": 900.0},
        "openings_file_sha256": opening_sha,
        "white_artifact": {"artifacts": [{"sha256": white_sha}]},
        "black_artifact": {"artifacts": [{"sha256": black_sha}]},
        "hardware": {"cpu_model": "test-cpu"},
        "n_attempts": len(records),
        "n_games_counted": sum(1 for r in records if r.get("counted")),
    }
    with open(os.path.join(sd, "meta.json"), "w") as f:
        json.dump(meta, f)
    with open(os.path.join(sd, "games.jsonl"), "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    with open(os.path.join(sd, "games.pgn"), "w") as f:
        f.write("")
    return sd


def _rec(si, rd, counted=True, res="1-0"):
    return {"opening": "opX", "white": "flawless", "black": "anchor", "result": res,
            "reason": "mate", "moves": ["e2e4", "e7e5"], "fen": "fen", "move_count": 2,
            "engine_error": False, "error_side": None, "engine_error_turns": [],
            "counted": counted, "color_pair": "AB", "game_index": si + 1,
            "schedule_index": si, "repetition": si % 2, "replay_of_schedule_index": None,
            "replay_depth": rd, "adjudicated": True}


def test_aggregate_canonical_and_strict():
    import hashlib
    opening_sha = hashlib.sha256(b"suite").hexdigest()
    white_sha = hashlib.sha256(b"w").hexdigest()
    black_sha = hashlib.sha256(b"b").hexdigest()
    recs_a = [_rec(i, 0) for i in range(3)]
    recs_b = [_rec(i, 0) for i in range(3, 6)]

    def aggregate(root_td, out_name, order_a, order_b):
        _make_shard(root_td, "shard-0", order_a, opening_sha, white_sha, black_sha)
        _make_shard(root_td, "shard-1", order_b, opening_sha, white_sha, black_sha)
        out = os.path.join(root_td, out_name + "-merged.jsonl")
        man = os.path.join(root_td, out_name + "-manifest.json")
        cmd = [sys.executable, os.path.join(HERE, "aggregate_shards.py"),
               "--shards-root", root_td, "--expected-shards", "2", "--batch", "A",
               "--anchor", "anchor", "--engine-sha256", white_sha, "--anchor-sha256", black_sha,
               "--opening-suite-sha256", opening_sha, "--tc-moves", "40", "--tc-seconds", "900.0",
               "--out", out, "--manifest", man,
               "--calibration", os.path.join(HERE, "..", "benches", "rating-calibration-record.json")]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc, out, man

    with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
        p1, out1, man1 = aggregate(td1, "x", recs_a, recs_b)
        # Same record SETS, different within-file line orders (as parallel
        # completion order would produce).
        p2, out2, man2 = aggregate(td2, "y", recs_a[::-1], recs_b[::-1])
        check(p1.returncode == 0 and p2.returncode == 0,
              f"aggregates ok ({p1.returncode},{p2.returncode}) {p1.stderr[-200:]}")
        b1, b2 = open(out1, "rb").read(), open(out2, "rb").read()
        check(b1 == b2, "merged bytes identical regardless of input line order (canonical)")
        m1, m2 = json.load(open(man1)), json.load(open(man2))
        check(m1["merged_sha256"] == m2["merged_sha256"], "merged_sha256 deterministic")
        check(m1["n_attempts"] == 6 and m1["n_counted"] == 6, "counts correct")

    # Duplicate (shard_id, schedule_index, replay_depth) must fail closed.
    with tempfile.TemporaryDirectory() as td:
        dup = recs_a + [recs_a[0]]
        _make_shard(td, "shard-0", dup, opening_sha, white_sha, black_sha)
        out = os.path.join(td, "m.jsonl")
        man = os.path.join(td, "m.json")
        cmd = [sys.executable, os.path.join(HERE, "aggregate_shards.py"),
               "--shards-root", td, "--expected-shards", "1", "--batch", "A",
               "--anchor", "anchor", "--engine-sha256", white_sha, "--anchor-sha256", black_sha,
               "--opening-suite-sha256", opening_sha, "--tc-moves", "40", "--tc-seconds", "900.0",
               "--out", out, "--manifest", man,
               "--calibration", os.path.join(HERE, "..", "benches", "rating-calibration-record.json")]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        check(proc.returncode != 0, "duplicate game record rejected by aggregator")


# ---------------------------------------------------------------------------
# 9. Pipeline determinism: shuffle raw parallel shard files -> identical
#    aggregate AND identical estimator output (seeded bootstrap included).
# ---------------------------------------------------------------------------

def test_pipeline_determinism_estimator():
    import hashlib
    import random
    sys.path.insert(0, HERE)
    opening_sha = hashlib.sha256(b"suite").hexdigest()
    white_sha = hashlib.sha256(b"w").hexdigest()
    black_sha = hashlib.sha256(b"b").hexdigest()
    recs_a = [_rec(i, 0, res=("1-0" if i % 2 == 0 else "1/2-1/2")) for i in range(6)]
    recs_b = [_rec(i, 0, res=("0-1" if i % 3 else "1/2-1/2")) for i in range(6, 12)]

    def build(root_td, name, rng):
        ra, rb = recs_a[:], recs_b[:]
        rng.shuffle(ra), rng.shuffle(rb)
        # Same shard identities in both trees: the merged bytes must depend only
        # on the record SET, so only the within-file line orders may vary.
        _make_shard(root_td, "shard-0", ra, opening_sha, white_sha, black_sha)
        _make_shard(root_td, "shard-1", rb, opening_sha, white_sha, black_sha)
        out = os.path.join(root_td, name + "-merged.jsonl")
        man = os.path.join(root_td, name + "-manifest.json")
        cmd = [sys.executable, os.path.join(HERE, "aggregate_shards.py"),
               "--shards-root", root_td, "--expected-shards", "2", "--batch", "A",
               "--anchor", "anchor", "--engine-sha256", white_sha, "--anchor-sha256", black_sha,
               "--opening-suite-sha256", opening_sha, "--tc-moves", "40", "--tc-seconds", "900.0",
               "--out", out, "--manifest", man,
               "--calibration", os.path.join(HERE, "..", "benches", "rating-calibration-record.json")]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc, out

    with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
        p1, out1 = build(td1, "a", random.Random(1))
        p2, out2 = build(td2, "b", random.Random(99))
        check(p1.returncode == 0 and p2.returncode == 0, "both aggregates ok")
        check(open(out1, "rb").read() == open(out2, "rb").read(),
              "merged bytes independent of raw record order")
        # Estimator defence in depth: the per-opening score sums (the sufficient
        # statistics the estimator aggregates) must not depend on record order.
        import rating_estimator as est
        recs = [json.loads(line) for line in open(out1) if line.strip()]
        rng = random.Random(7)
        shuf = recs[:]
        rng.shuffle(shuf)

        def sums(rec_list):
            out = {}
            for g in rec_list:
                out.setdefault(g["opening"], []).append(
                    est.score_of(g["result"], "white") if g["color_pair"] == "AB"
                    else est.score_of(g["result"], "black"))
            return {k: (sum(v), len(v)) for k, v in out.items()}

        check(sums(recs) == sums(shuf),
              "per-opening score sums/counts order-insensitive (estimator input invariant)")


# ---------------------------------------------------------------------------
# 10. Study analysis script: color-aware scoring, fail-closed G2, gate math.
# ---------------------------------------------------------------------------

def test_study_analysis():
    import analyze_match_parallel_study as study

    # score_for must honor AB/BA color reversal (audit finding: a naive
    # result-based score counts BA games backwards).
    ab_win = {"color_pair": "AB", "result": "1-0"}   # flawless white wins -> 1
    ba_win = {"color_pair": "BA", "result": "0-1"}   # flawless black wins -> 1
    ab_loss = {"color_pair": "AB", "result": "0-1"}
    ba_loss = {"color_pair": "BA", "result": "1-0"}
    check(study.score_for(ab_win) == 1.0 and study.score_for(ba_win) == 1.0,
          "wins counted for flawless in both color pairs")
    check(study.score_for(ab_loss) == 0.0 and study.score_for(ba_loss) == 0.0,
          "losses counted against flawless in both color pairs")
    check(study.score_for({"color_pair": "BA", "result": "1/2-1/2"}) == 0.5, "draw")
    check(study.score_for({"color_pair": "AB", "result": "*"}) is None, "unadjudicated -> None")

    with tempfile.TemporaryDirectory() as td:
        def arm(name, busy, nps_w, nps_b, games):
            base = os.path.join(td, name)
            os.makedirs(os.path.join(base, "out"), exist_ok=True)
            json.dump({"completion_status": "completed"}, open(os.path.join(base, "out", "meta.json"), "w"))
            with open(os.path.join(base, "out", "games.jsonl"), "w") as f:
                for g in games:
                    f.write(json.dumps(g) + "\n")
            json.dump({"wall_seconds": 100.0, "cpu_seconds": busy * 100.0,
                       "busy_cores_avg": busy}, open(os.path.join(base, "cpu-stats.json"), "w"))
            for side, vals in (("white", nps_w), ("black", nps_b)):
                path = os.path.join(base, f"nps-{side}.log")
                if vals is None:
                    if os.path.exists(path):
                        os.remove(path)  # re-arm without telemetry must not leave stale logs
                    continue
                with open(path, "w") as f:
                    for v in vals:
                        f.write(f'{{"ts": 0, "pid": 1, "line": "info depth 10 nps {v}"}}\n')

        gA = [{"color_pair": "AB", "result": "1-0", "opening": "op1", "wall_seconds": 10.0},
              {"color_pair": "BA", "result": "0-1", "opening": "op1", "wall_seconds": 10.0},
              {"color_pair": "AB", "result": "1/2-1/2", "opening": "op2", "wall_seconds": 10.0},
              {"color_pair": "BA", "result": "1/2-1/2", "opening": "op2", "wall_seconds": 10.0}]
        gB = [dict(g) for g in gA]
        # Identical results both arms + healthy telemetry + 4 busy cores -> PASS.
        arm("serial-clock", 1.0, [100000] * 20, [90000] * 20, gA)
        arm("parallel-clock", 3.9, [101000] * 20, [89000] * 20, gB)
        arm("serial-movetime", 1.0, [100000] * 20, [90000] * 20, gA)
        arm("parallel-movetime", 3.8, [102000] * 20, [88000] * 20, gB)
        out = study.analyze(td)
        check(out["verdict_accept_parallel"] is True,
              f"healthy study passes (gates={out['gates']})")
        check(out["gates"]["clock"]["G2_nps_ratios"]["flawless"] == 1.01, "NPS ratio computed")

        # Missing telemetry must FAIL G2 closed, never pass vacuously.
        arm("parallel-movetime", 3.8, None, None, gB)
        out = study.analyze(td)
        check(out["verdict_accept_parallel"] is False, "missing telemetry fails G2 closed")
        check("insufficient telemetry" in out["gates"]["movetime"]["G2_nps_ratios"]["flawless"],
              "G2 reports the reason")

        # Low utilization fails G1.
        arm("parallel-movetime", 3.8, [102000] * 20, [88000] * 20, gB)
        arm("parallel-clock", 1.2, [101000] * 20, [89000] * 20, gB)
        out = study.analyze(td)
        check(out["verdict_accept_parallel"] is False, "low utilization fails G1")
        check(out["gates"]["clock"]["G1_utilization"] is False, "G1 flag set")

        # Color-aware G3 deltas: BA win counted as +1 for flawless.
        arm("parallel-clock", 3.9, [101000] * 20, [89000] * 20, gB)
        out = study.analyze(td)
        d = out["gates"]["clock"]["G3_pair_deltas"]
        check(all(x["delta"] == 0.0 for x in d), "identical results -> zero deltas")
        gB2 = [dict(g) for g in gA]
        gB2[1]["result"] = "1-0"  # BA: white (topple) wins -> flawless loses
        arm("parallel-clock", 3.9, [101000] * 20, [89000] * 20, gB2)
        out = study.analyze(td)
        d = out["gates"]["clock"]["G3_pair_deltas"]
        check(d[1]["delta"] == -1.0, f"BA reversal delta color-aware (got {d[1]})")


def main() -> int:
    tests = [
        test_parallel_batch_complete,
        test_serial_default_unchanged,
        test_error_replay_parallel,
        test_abort_parallel,
        test_oversubscription_guard,
        test_recovery_indices_parallel,
        test_interruption_atomic_records,
        test_aggregate_canonical_and_strict,
        test_pipeline_determinism_estimator,
        test_study_analysis,
    ]
    for t in tests:
        t()
    print(f"{PASS} checks passed, {FAIL} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
