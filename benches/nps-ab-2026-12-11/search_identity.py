import random, subprocess, sys, chess
BASE = "/home/user/baseline/flawless-base"
NEW = sys.argv[1]
N = int(sys.argv[2])
DEPTH = int(sys.argv[3])
rng = random.Random(20261211)
fens = []
while len(fens) < N:
    b = chess.Board()
    for _ in range(rng.randint(8, 90)):
        moves = list(b.legal_moves)
        if not moves or b.is_game_over():
            break
        b.push(rng.choice(moves))
    if not b.is_game_over() and not b.is_check():
        fens.append(b.fen())

def run(binary, fen):
    p = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    p.stdin.write(f"uci\nisready\nposition fen {fen}\ngo depth {DEPTH}\n"); p.stdin.flush()
    last_info = None; best = None
    for line in p.stdout:
        line = line.strip()
        if line.startswith(f"info depth {DEPTH} ") and " pv " in line:
            last_info = line
        if line.startswith("bestmove"):
            best = line
            break
    p.stdin.write("quit\n"); p.stdin.flush(); p.wait(timeout=60)
    parts = last_info.split() if last_info else []
    def val(key):
        return parts[parts.index(key) + 1] if key in parts else None
    return (best, val("score"), val("cp") if False else (parts[parts.index("score")+1]+parts[parts.index("score")+2]) if "score" in parts else None, val("nodes"))

mismatch = 0
for i, f in enumerate(fens):
    a, b = run(BASE, f), run(NEW, f)
    if a != b:
        mismatch += 1
        print("MISMATCH", i, f, a, b, flush=True)
sample = run(NEW, fens[0])
print("sample", sample)
print(f"positions={len(fens)} depth={DEPTH} mismatches={mismatch} nodes_nonnull={sum(1 for f in fens[:5] if run(NEW,f)[3] is not None)}/5")
