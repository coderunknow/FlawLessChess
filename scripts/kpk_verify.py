#!/usr/bin/env python3
"""Independent exhaustive verification of the KPK table using python-chess.

The reference is built independently from the engine's table:

  1. every legal KPK position is enumerated with python-chess' own board and
     legality rules (chess.Board / is_valid / legal_moves),
  2. the state graph is built with python-chess' move generator as the oracle,
  3. a plain backward induction runs to a fixpoint (win/draw verdicts),
  4. distances to promotion are computed depth-bounded (shortest win for the
     pawn side, longest defence for the defender),
  5. verdicts AND plies are compared with the Rust solver's dump.

Two independent implementations of the *rules* (python-chess vs the engine's
own geometry) and two independent implementations of the *retrograde analysis*
(this script vs `src/kpk.rs`). A bug would have to be made twice, identically,
to pass.

Terminal conventions (both implementations must agree exactly):

  * checkmate of the defender   -> win for the pawn side
  * stalemate of either side    -> draw
  * KxP leaving K versus K      -> draw (insufficient material)
  * a promotion: each of the four promotion pieces is its own edge;
      - mate by the promoted piece -> win
      - stalemate after promotion  -> draw
      - K+N / K+B versus K         -> draw (insufficient material)
      - Q / R promotion:           -> win unless the defender recaptures the
        fresh piece at once (leaving K versus K).
    The state value is the best over the four edges.

The script also cross-checks the engine's geometric recapture rule against
python-chess' capture legality, and analyses every promotion square whose queen
promotion stalemates: some underpromotion must still win, otherwise the engine's
"safe promotion wins at 1 ply" rule would be wrong.

Usage (from the repository root):

    cargo run --release --example kpk_dump > /tmp/kpk_table.txt
    python3 scripts/kpk_verify.py < /tmp/kpk_table.txt

Exit status 0 means the engine table and this reference agree on every legal
KPK state (verdicts *and* ply distances), the dump is complete, and the
promotion rule is exact. Runtime is a few minutes (CPython + python-chess).

Input on stdin: the `examples/kpk_dump` output,
`wk bk pawn stm pawn_black tag plies`.
"""
import sys

import chess

WIN = 1
DRAW = 0

stats = {
    "promotion_edges": 0,
    "promo_recaptured": 0,
    "promo_safe": 0,
    "promo_mate": 0,
    "promo_stalemate": 0,
    "promo_underpromotion": 0,
    "geometric_rule_mismatch": 0,
}

# (fen before the promotion, uci of the stalemating queen promotion) for the
# second-pass analysis.
queen_stalemate_promos = []


def key(board):
    wk = board.king(chess.WHITE)
    bk = board.king(chess.BLACK)
    if board.pieces(chess.PAWN, chess.WHITE):
        pawn = next(iter(board.pieces(chess.PAWN, chess.WHITE)))
        black_pawn = False
    else:
        pawn = next(iter(board.pieces(chess.PAWN, chess.BLACK)))
        black_pawn = True
    return (wk, bk, pawn, board.turn == chess.BLACK, black_pawn)


def pawn_side(board):
    """Colour that owns the single pawn. (A board with no White pawns still has a
    White *king*, so this must test the pawn set, not the occupancy.)"""
    if board.pieces(chess.PAWN, chess.WHITE):
        return chess.WHITE
    if board.pieces(chess.PAWN, chess.BLACK):
        return chess.BLACK
    raise AssertionError("not a KPK position: no pawn")


def successors(board):
    """(state_key or None, leaf_win_for_pawn_side or None) for every legal move."""
    out = []
    ps = pawn_side(board)
    for m in board.legal_moves:
        promoting = m.promotion is not None
        fen_before = board.fen() if promoting else None
        board.push(m)
        if board.is_checkmate():
            # The side to move is mated; the pawn side wins iff the mated side is
            # the defender.
            out.append((None, board.turn != ps))
            if promoting:
                stats["promo_mate"] += 1
        elif board.is_stalemate():
            out.append((None, False))  # stalemate: draw
            if promoting:
                stats["promo_stalemate"] += 1
                if m.promotion == chess.QUEEN:
                    queen_stalemate_promos.append((fen_before, m.uci()))
        elif board.is_insufficient_material():
            out.append((None, False))  # KxP -> K vs K, or K+N/K+B vs K
            if promoting:
                stats["promo_underpromotion"] += 1
        elif promoting:
            stats["promotion_edges"] += 1
            if m.promotion in (chess.KNIGHT, chess.BISHOP):
                # K+N / K+B versus K is a dead draw whatever happens.
                out.append((None, False))
            else:
                # KQ/KR versus K is a universal win unless the defender
                # recaptures the fresh piece at once into K versus K.
                to = m.to_square
                recaptured = any(
                    mv.to_square == to and board.is_capture(mv)
                    for mv in board.legal_moves
                )
                ps_king = board.king(ps)
                def_king = board.king(not ps)
                geometric = (
                    chess.square_distance(def_king, to) == 1
                    and chess.square_distance(ps_king, to) != 1
                )
                if geometric != recaptured:
                    stats["geometric_rule_mismatch"] += 1
                    print(
                        "GEOMETRIC MISMATCH",
                        board.fen(),
                        "geometric",
                        geometric,
                        "python-chess",
                        recaptured,
                    )
                if recaptured:
                    stats["promo_recaptured"] += 1
                else:
                    stats["promo_safe"] += 1
                out.append((None, not recaptured))
        else:
            out.append((key(board), None))
        board.pop()
    return out


def main():
    lines = [l.split() for l in sys.stdin if len(l.split()) == 7]
    boards = {}
    for wk, bk, p, stm, pb, tag, plies in lines:
        if stm not in ("0", "1") or pb not in ("0", "1"):
            raise SystemExit(
                f"invalid turn/pawn-color field in dump row: "
                f"{wk} {bk} {p} {stm} {pb} {tag} {plies}"
            )
        board = chess.Board(None)
        board.set_piece_at(int(wk), chess.Piece(chess.KING, chess.WHITE))
        board.set_piece_at(int(bk), chess.Piece(chess.KING, chess.BLACK))
        color = chess.BLACK if pb == "1" else chess.WHITE
        board.set_piece_at(int(p), chess.Piece(chess.PAWN, color))
        board.turn = chess.WHITE if stm == "0" else chess.BLACK
        k = key(board)
        if k in boards:
            raise SystemExit(
                f"duplicate state row in dump: {wk} {bk} {p} {stm} {pb} (a conflicting "
                "second row must not overwrite the first)"
            )
        boards[k] = (tag, int(plies), board.fen(), board.is_valid())

    print("positions:", len(boards), file=sys.stderr)
    invalid = [k for k, v in boards.items() if not v[3]]
    print("reference-invalid (excluded):", len(invalid), file=sys.stderr)

    # ---- Completeness: enumerate every legal KPK state independently ----
    # The dump is produced by the engine; verify with python-chess' own
    # legality that no legal state is missing from it (and none is spurious).
    universe = set()
    for wk in range(64):
        for bk in range(64):
            for p in range(8, 56):
                for pb in (False, True):
                    for stm_black in (False, True):
                        board = chess.Board(None)
                        board.set_piece_at(wk, chess.Piece(chess.KING, chess.WHITE))
                        board.set_piece_at(bk, chess.Piece(chess.KING, chess.BLACK))
                        board.set_piece_at(
                            p,
                            chess.Piece(chess.PAWN, chess.BLACK if pb else chess.WHITE),
                        )
                        board.turn = chess.BLACK if stm_black else chess.WHITE
                        if board.is_valid():
                            universe.add(key(board))
    missing = universe - set(boards)
    spurious = set(boards) - universe
    print(
        "independent enumeration:",
        len(universe),
        "missing from dump:",
        len(missing),
        "spurious in dump:",
        len(spurious),
        file=sys.stderr,
    )
    if missing or spurious:
        for k in list(missing)[:5]:
            print("MISSING", k)
        for k in list(spurious)[:5]:
            print("SPURIOUS", k)
        print("FAIL: dump/enumeration disagreement")
        return 4

    graph = {}
    for k, (tag, plies, fen, ok) in boards.items():
        if not ok:
            continue
        graph[k] = successors(chess.Board(fen))

    print("terminal statistics:", stats, file=sys.stderr)
    if stats["geometric_rule_mismatch"]:
        print("FAIL: geometric promotion rule disagrees with python-chess")
        return 2

    # ---- Win/draw fixpoint ----
    verdict = {}
    for k, succ in graph.items():
        if any(leaf is True for (_s, leaf) in succ):
            verdict[k] = WIN
    changed = True
    rounds = 0
    while changed:
        changed = False
        rounds += 1
        for k, succ in graph.items():
            if k in verdict:
                continue
            # Defender to move iff the side to move is NOT the pawn side.
            # k[3] is "black to move", k[4] is "black pawn", so the defender is
            # to move exactly when those two booleans differ.
            defender_to_move = (k[3] != k[4])
            if defender_to_move:
                if succ and all(
                    (leaf is True) or (s in verdict and verdict[s] == WIN)
                    for (s, leaf) in succ
                ):
                    verdict[k] = WIN
                    changed = True
            else:
                if any(
                    (leaf is True) or (s in verdict and verdict[s] == WIN)
                    for (s, leaf) in succ
                ):
                    verdict[k] = WIN
                    changed = True
    print("retrograde rounds:", rounds, file=sys.stderr)

    # ---- Distances to promotion (plies) ----
    # Depth-bounded resolution: a win state resolves at distance d when the
    # pawn side has a winning edge of value <= d, or (defender to move) every
    # edge has value <= d. Edge values: 1 for a win leaf, 1 + dist[s] for a
    # winning successor state. Monotone in d, so it cannot oscillate.
    dist = {}
    for d in range(1, 600):
        progressed = False
        for k, succ in graph.items():
            if k in dist or verdict.get(k) != WIN:
                continue
            defender_to_move = (k[3] != k[4])
            vals = []
            for (s, leaf) in succ:
                if leaf is True:
                    vals.append(1)
                elif s in dist:
                    vals.append(1 + dist[s])
                else:
                    vals.append(None)
            if defender_to_move:
                if vals and all(v is not None and v <= d for v in vals):
                    dist[k] = d
                    progressed = True
            else:
                if any(v is not None and v <= d for v in vals):
                    dist[k] = d
                    progressed = True
        if not progressed and len(dist) == len(verdict):
            break
    print(
        "distance rounds:",
        d,
        "win states:",
        len(verdict),
        "with distance:",
        len(dist),
        file=sys.stderr,
    )
    if len(dist) != len(verdict):
        print("FAIL: distance computation did not resolve every win state")
        return 3

    # ---- Compare verdicts and plies with the solver dump ----
    bad = 0
    bad_plies = 0
    compared = 0
    for k, (tag, plies, fen, ok) in boards.items():
        if not ok:
            continue
        compared += 1
        ref = verdict.get(k, DRAW)
        if tag not in ("W", "D"):
            raise SystemExit(f"unexpected dump tag {tag!r} at {fen}: only W and D are accepted")
        got = WIN if tag == "W" else DRAW
        if ref != got:
            bad += 1
            if bad <= 30:
                print("MISMATCH", fen, "solver", tag, "ref", "W" if ref else "D")
            continue
        if ref == WIN:
            if plies != dist[k]:
                bad_plies += 1
                if bad_plies <= 30:
                    print(
                        "PLIES MISMATCH", fen, "solver", plies, "ref", dist[k]
                    )
        else:
            if plies != 0:
                bad_plies += 1
                if bad_plies <= 30:
                    print("PLIES MISMATCH (draw)", fen, "solver", plies, "ref 0")
    print("compared", compared, "mismatches", bad, "plies mismatches", bad_plies)

    # ---- Second pass: every queen-promotion-stalemate square ----
    # The engine's rule "a winning promotion is a win at 1 ply" needs "some
    # promotion piece wins". If the queen promotion stalemates, a rook
    # underpromotion usually still wins (K+R versus K attacks less). Verify per
    # square which pieces win, and report squares where all four draw and
    # squares where only knight/bishop could win (which the engine's queen/rook
    # rule would miss).
    all_draw = 0
    only_underpromotion = 0
    for fen, uci in queen_stalemate_promos:
        board = chess.Board(fen)
        m = chess.Move.from_uci(uci)
        wins = set()
        for pc in (chess.QUEEN, chess.ROOK, chess.KNIGHT, chess.BISHOP):
            board.push(chess.Move(m.from_square, m.to_square, promotion=pc))
            to = m.to_square
            if board.is_checkmate():
                wins.add(pc)
            elif board.is_stalemate() or board.is_insufficient_material():
                pass
            else:
                recaptured = any(
                    mv.to_square == to and board.is_capture(mv)
                    for mv in board.legal_moves
                )
                if not recaptured and pc in (chess.QUEEN, chess.ROOK):
                    wins.add(pc)
            board.pop()
        if not wins:
            all_draw += 1
            print("ALL-DRAW PROMOTION SQUARE", fen, uci)
        elif not wins & {chess.QUEEN, chess.ROOK}:
            only_underpromotion += 1
            print("ONLY-UNDERPROMOTION WIN", fen, uci, wins)
    print(
        "queen-promotion stalemates:", len(queen_stalemate_promos),
        "squares where all four promotions draw:", all_draw,
        "squares where only knight/bishop win:", only_underpromotion,
    )

    return 1 if (bad or bad_plies or only_underpromotion) else 0


if __name__ == "__main__":
    sys.exit(main())
