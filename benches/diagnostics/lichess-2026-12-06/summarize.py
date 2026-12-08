#!/usr/bin/env python3
"""Summarize analysis.json: eval trajectories, behavioral identity, clock usage."""
import json

A = json.load(open("benches/diagnostics/lichess-2026-12-06/analysis.json"))
ENGINE_COLOR = {"SQYGYC2X": "b", "hjuZPsZx": "w"}

for g in A["games"]:
    gid = g["game_id"]
    ec = ENGINE_COLOR[gid]
    print(f"\n================ {gid} (engine plays {'White' if ec=='w' else 'Black'}) ================")
    plies = g["plies"]
    # 1) eval trajectory in engine-POV centipawns (positive = engine better)
    print("-- eval trajectory (engine POV, before each ply; every 2 plies + all flag rows):")
    traj = []
    for p in plies:
        b = p["before"]
        s = b["score_cp"]
        mate = b["score_mate"]
        if s is not None:
            v = s if p["mover"] == ec else -s
        elif mate is not None:
            m = mate if p["mover"] == ec else -mate
            v = 20000 * (1 if m > 0 else -1) + 100 * m
        else:
            v = None
        traj.append((p["ply"], p["mover"], p["san"], v, p["spent_s"], p["clock_after"]))
    for t in traj:
        if t[0] % 4 == 1 or t[1] == ec and (t[3] is not None and abs(t[3]) > 250):
            print(f"  ply {t[0]:>3} {t[1]} {t[2]:<8} eval={t[3]} spent={t[4]}s clk={t[5]}")

    # 2) behavioral identity: played move vs engine's scan bestmove
    agree = tot = 0
    disagree = []
    for p in plies:
        if p["mover"] != ec:
            continue
        tot += 1
        bm = p["before"]["bestmove"]
        if bm == p["move"]:
            agree += 1
        else:
            disagree.append((p["ply"], p["san"], p["move"], bm, p["before"]["score_cp"], p["before"]["score_mate"]))
    print(f"-- behavioral identity (engine's own moves): scan-depth bestmove matches played: {agree}/{tot}")
    for d in disagree:
        print(f"  ply {d[0]:>3} played {d[1]}({d[2]}) engine prefers {d[3]} (score {d[4]}/{d[5]})")

    # 3) clock usage
    engine_spent = [p["spent_s"] for p in plies if p["mover"] == ec and p["spent_s"] is not None]
    opp_spent = [p["spent_s"] for p in plies if p["mover"] != ec and p["spent_s"] is not None]
    print(f"-- clock: engine moves={len(engine_spent)} total_spent={sum(engine_spent):.0f}s "
          f"avg={sum(engine_spent)/max(1,len(engine_spent)):.1f}s max={max(engine_spent):.0f}s | "
          f"opp avg={sum(opp_spent)/max(1,len(opp_spent)):.1f}s")
    # biggest spends vs eval swing on same move
    spend_sorted = sorted((p for p in plies if p["mover"] == ec),
                          key=lambda p: -(p["spent_s"] or 0))[:6]
    print("-- engine's 6 most expensive moves:")
    for p in spend_sorted:
        print(f"  ply {p['ply']:>3} {p['san']:<8} spent={p['spent_s']}s clk={p['clock_after']} "
              f"eval_before={p['before']['score_cp'] if p['before']['score_cp'] is not None else 'M'+str(p['before']['score_mate'])}")
    # cheap moves in critical moments (drop>=80 while spent<=2s)
    print("-- critical underthink (drop>=80 or mate-shift while spent<=2.5s):")
    for p in plies:
        d = p["drop"]
        crit = (isinstance(d, int) and d >= 80) or isinstance(d, list)
        if crit and (p["spent_s"] or 99) <= 2.5:
            print(f"  ply {p['ply']:>3} {p['san']:<8} spent={p['spent_s']}s drop={d}")

    # 4) first time engine POV crossed -200/-400
    for thresh in (-200, -400):
        for t in traj:
            if t[3] is not None and t[3] <= thresh and t[1] == ec:
                print(f"-- engine POV first <= {thresh}: ply {t[0]} {t[2]} ({t[3]})")
                break

# 5) deep dive summary
print("\n================ deep dives ================")
for gid, entries in A["deep_dive"].items():
    for e in entries:
        print(f"{gid} ply {e['ply']} {e['san']} played={e['played']}")
        for d, r in e["deep"].items():
            print(f"   depth {d}: best={r['bestmove']} cp={r['score_cp']} mate={r['score_mate']} pv={' '.join((r['pv'] or [])[:8])}")
