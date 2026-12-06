#!/usr/bin/env python3
"""Phase-1 evidence analysis for the FlawLessEngine games of 2026-12-06 (Asia/Ho_Chi_Minh).

Reads games.pgn (SQYGYC2X + hjuZPsZx), verifies PGN legality, extracts per-move
clock usage, and drives the baseline engine (target/release/flawless, the frozen
identity build) over every position at fixed depth to locate blunders, missed
tactics, and defensive failures. Emits analysis.json + a console summary.

Perspective convention (verified lesson): engine `score cp` is side-to-move POV;
referee/eval annotations would be White POV. All drops below are computed in the
mover's frame: drop = eval_before + eval_after_raw.
"""
import json
import re
import subprocess
import sys
import chess
import chess.pgn

ENGINE = sys.argv[1] if len(sys.argv) > 1 else "target/release/flawless"
PGN = "benches/diagnostics/lichess-2026-12-06/games.pgn"
OUT_JSON = "benches/diagnostics/lichess-2026-12-06/analysis.json"
SCAN_DEPTH = 12          # blunder-scan depth (matches probe depths 8/10/12/14)
DEEP_DIVE_DEPTH = 15     # collapse-chain deep-dive depth

BLUNDER_CP = 150
MISTAKE_CP = 80

# FlawLessEngine color per game and the collapse-chain SANs to deep-dive
DEEP_TARGETS = {
    "SQYGYC2X": {"color": "b", "sans": ["g5", "Rh4", "Rf8", "Qxg2+"]},
    "hjuZPsZx": {"color": "w", "sans": ["Qe1"]},
}


class Engine:
    def __init__(self, path):
        self.p = subprocess.Popen(
            [path, "uci"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, bufsize=1,
        )
        self.p.stdin.write("uci\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line or line.strip() == "uciok":
                break
        self.p.stdin.write("isready\n")
        self.p.stdin.flush()
        while True:
            line = self.p.stdout.readline()
            if not line or line.strip() == "readyok":
                break

    def analyze(self, fen, moves_uci, depth, nodes=3_000_000):
        cmd = f"position fen {fen}"
        if moves_uci:
            cmd += " moves " + " ".join(moves_uci)
        self.p.stdin.write(cmd + "\n")
        self.p.stdin.write(f"go depth {depth} nodes {nodes}\n")
        self.p.stdin.flush()
        info = None
        bestmove = None
        while True:
            line = self.p.stdout.readline()
            if not line:
                break
            if line.startswith("info ") and " pv " in line \
                    and "upperbound" not in line and "lowerbound" not in line:
                # deepest completed iteration (node cap may stop below `depth`)
                info = line
            if line.startswith("bestmove"):
                parts = line.split()
                bestmove = parts[1] if len(parts) > 1 else None
                break
        score_cp, score_mate, pv, nodes = None, None, None, None
        if info:
            m = re.search(r"score cp (-?\d+)", info)
            if m:
                score_cp = int(m.group(1))
            m = re.search(r"score mate (-?\d+)", info)
            if m:
                score_mate = int(m.group(1))
            m = re.search(r" pv (.+)$", info)
            if m:
                pv = m.group(1).split()
            m = re.search(r"nodes (\d+)", info)
            if m:
                nodes = int(m.group(1))
        return {
            "bestmove": bestmove, "score_cp": score_cp, "score_mate": score_mate,
            "pv": pv, "nodes": nodes,
        }

    def close(self):
        self.p.stdin.write("quit\n")
        self.p.stdin.flush()
        self.p.stdin.close()
        self.p.wait()


def scan_game(game, eng, scan_depth):
    board = game.board()
    result = {
        "white": game.headers.get("White"), "black": game.headers.get("Black"),
        "result": game.headers.get("Result"), "game_id": game.headers.get("GameId"),
        "termination": game.headers.get("Termination"),
        "utc_date": game.headers.get("UTCDate"), "utc_time": game.headers.get("UTCTime"),
        "time_control": game.headers.get("TimeControl"),
        "white_elo": game.headers.get("WhiteElo"), "black_elo": game.headers.get("BlackElo"),
        "white_rating_diff": game.headers.get("WhiteRatingDiff"),
        "black_rating_diff": game.headers.get("BlackRatingDiff"),
        "eco": game.headers.get("ECO"), "opening": game.headers.get("Opening"),
        "plies": [], "final_fen": None,
    }
    moves_uci = []
    prev_clock = {"w": 180.0, "b": 180.0}
    legal = True
    for node in game.mainline():
        move = node.move
        if move not in board.legal_moves:
            legal = False
            break
        mover = board.turn
        before = eng.analyze(board.fen(), [], scan_depth)
        san = board.san(move)
        board.push(move)
        moves_uci.append(move.uci())
        after = eng.analyze(board.fen(), [], scan_depth)
        drop = None
        if before["score_cp"] is not None and after["score_cp"] is not None:
            drop = before["score_cp"] + after["score_cp"]  # mover's-POV loss
        elif before["score_mate"] is not None and after["score_mate"] is not None:
            drop = ["mate_shift", before["score_mate"], after["score_mate"]]
        elif before["score_cp"] is not None and after["score_mate"] is not None:
            drop = ["walked_into_mate", before["score_cp"], after["score_mate"]]
        elif before["score_mate"] is not None and after["score_cp"] is not None:
            drop = ["lost_mating_attack", before["score_mate"], after["score_cp"]]
        clk = node.clock()
        spent = None
        if clk is not None:
            spent = prev_clock["w" if mover == chess.WHITE else "b"] - clk + 2.0
            prev_clock["w" if mover == chess.WHITE else "b"] = clk
        result["plies"].append({
            "ply": len(moves_uci), "mover": "w" if mover == chess.WHITE else "b",
            "move": move.uci(), "san": san,
            "clock_after": clk, "spent_s": round(spent, 1) if spent is not None else None,
            "before": before, "after": after, "drop": drop,
        })
    result["legal"] = legal
    result["final_fen"] = board.fen()
    result["is_checkmate"] = board.is_checkmate()
    result["result_matches_checkmate"] = (
        (board.is_checkmate() and board.turn == chess.BLACK
         and game.headers.get("Result") == "1-0")
        or (board.is_checkmate() and board.turn == chess.WHITE
            and game.headers.get("Result") == "0-1")
    )
    return result


def main():
    eng = Engine(ENGINE)
    games = []
    with open(PGN) as f:
        while True:
            game = chess.pgn.read_game(f)
            if game is None:
                break
            games.append(game)
    print(f"parsed {len(games)} games", flush=True)

    out = {"engine": ENGINE, "scan_depth": SCAN_DEPTH, "games": []}
    for game in games:
        r = scan_game(game, eng, SCAN_DEPTH)
        out["games"].append(r)
        print(f"scanned {r['game_id']}: {len(r['plies'])} plies, legal={r['legal']}, "
              f"mate={r['is_checkmate']}, result_ok={r['result_matches_checkmate']}", flush=True)

    # Deep-dive: collapse-chain moves by FlawLessEngine at higher depth
    deep = {}
    for r in out["games"]:
        gid = r["game_id"]
        if gid not in DEEP_TARGETS:
            continue
        spec = DEEP_TARGETS[gid]
        deep[gid] = []
        board = chess.Board()
        moves_uci = []
        for p in r["plies"]:
            if p["san"] in spec["sans"] and p["mover"] == spec["color"]:
                fen_before = board.fen()
                res = {}
                for d in (14, DEEP_DIVE_DEPTH):
                    res[str(d)] = eng.analyze(fen_before, [], d, nodes=12_000_000)
                deep[gid].append({
                    "ply": p["ply"], "san": p["san"], "fen_before": fen_before,
                    "played": p["move"], "scan_drop": p["drop"], "deep": res,
                })
            board.push_uci(p["move"])
            moves_uci.append(p["move"])
    out["deep_dive"] = deep

    with open(OUT_JSON, "w") as f:
        json.dump(out, f, indent=1)
    eng.close()

    for r in out["games"]:
        print(f"\n== {r['game_id']} {r['white']} vs {r['black']} ({r['result']})")
        for p in r["plies"]:
            d = p["drop"]
            flag = ""
            if isinstance(d, int) and d >= BLUNDER_CP:
                flag = f"  ** BLUNDER drop={d}"
            elif isinstance(d, int) and d >= MISTAKE_CP:
                flag = f"  * mistake drop={d}"
            elif isinstance(d, list):
                flag = f"  ** MATE-SCORE SHIFT {d}"
            if flag:
                b = p["before"]
                a = p["after"]
                print(f"  ply {p['ply']:>2} {p['mover']} {p['san']:<7} clk={p['clock_after']} "
                      f"spent={p['spent_s']}s before={b['score_cp'] if b['score_cp'] is not None else 'M' + str(b['score_mate'])} "
                      f"after={a['score_cp'] if a['score_cp'] is not None else 'M' + str(a['score_mate'])}"
                      f"{flag}")
    print("\n== deep dive (engine's own collapse moves)")
    for gid, entries in deep.items():
        for e in entries:
            d14 = e["deep"]["14"]
            d15 = e["deep"]["15"]
            print(f"  {gid} ply {e['ply']} {e['san']} played={e['played']} "
                  f"d14={d14['bestmove']}/{d14['score_cp'] if d14['score_cp'] is not None else 'M' + str(d14['score_mate'])} "
                  f"d15={d15['bestmove']}/{d15['score_cp'] if d15['score_cp'] is not None else 'M' + str(d15['score_mate'])}")
    print("\nwrote", OUT_JSON)


if __name__ == "__main__":
    main()
