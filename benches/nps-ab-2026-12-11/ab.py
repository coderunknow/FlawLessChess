import subprocess, time, json, sys
bins = {"base": "/home/user/baseline/flawless-base", "new": sys.argv[1]}
rows = []
for rep in range(int(sys.argv[2])):
    for name in ["base", "new"] if rep % 2 == 0 else ["new", "base"]:
        t = time.perf_counter()
        out = subprocess.run(["taskset", "-c", "0", bins[name], "bench"], capture_output=True, text=True).stdout
        el = time.perf_counter() - t
        nodes = int([l for l in out.splitlines() if "nodes_total" in l][0].split()[-1])
        sig = [l for l in out.splitlines() if "bench_signature" in l][0].split()[-1]
        rows.append({"rep": rep, "bin": name, "nodes": nodes, "sig": sig, "secs": round(el, 3), "nps": round(nodes / el)})
        print(rows[-1], flush=True)
json.dump(rows, open(sys.argv[3], "w"), indent=1)
b = [r["nps"] for r in rows if r["bin"] == "base"]; n = [r["nps"] for r in rows if r["bin"] == "new"]
print("base mean nps", sum(b)/len(b), "new mean nps", sum(n)/len(n), "ratio", (sum(n)/len(n))/(sum(b)/len(b)))
