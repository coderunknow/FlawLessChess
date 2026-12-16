#!/usr/bin/env python3
"""Validate the fixed A/B/SMP run set and emit its tabular summary."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from statistics import mean, median

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASELINE_DIR = ROOT / "benches" / "ci-release-audit-baseline-2026-12-16"
PRIOR_CANDIDATE_DIR = ROOT / "benches" / "ci-release-audit-candidate-2026-12-16"
BASELINE_SHA = "c8fc1d2db5b42d50c0135f66db6fe6f4a67958e2e946c3f856d6d3d467b9f65b"
BASELINE_COMMIT = "6f86a1393267ad0573f256a134c49d77766ee039"
CANDIDATE_SHA = "ef5357de6d9d379854b8e6f5a2ae84a5e87698cd0129f52db6a146717668df10"
CANDIDATE_COMMIT = "0573549f6f0cc2f74faac50eef3ef793eabd2908"
RUSTC = "1.100.1 (20ddd01716a87c0fcf06ae4752d85a4abc15bcdf)"
EXPECTED_SIGNATURE = "3bf8b925538adbe2"
EXPECTED_NODES = 49_989_600
BENCH_RE = re.compile(
    r"bench: 12 positions at depth 10\s+—\s+(\d+) nodes in ([0-9.]+)s \(([0-9]+) nps\)"
)
CONFIG_RE = re.compile(
    r"config: name=bench depth=10 positions=12 threads=(\d+) hash_mb=16 tt_entries=2097152"
)


@dataclass(frozen=True)
class Run:
    pair: int
    arm: str
    started: datetime
    finished: datetime
    elapsed: float
    nps: int
    nodes: int
    signature: str
    binary_sha: str
    source_sha: str
    threads: int


def one(pattern: str, text: str, label: str) -> str:
    match = re.search(pattern, text, re.MULTILINE)
    if not match:
        raise AssertionError(f"missing {label}")
    return match.group(1)


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def parse_run(pair: int, arm: str) -> Run:
    path = HERE / f"run-{pair}-{arm}.txt"
    text = path.read_text(encoding="utf-8")
    started = parse_timestamp(one(r"^started_utc=(.+)$", text, "start timestamp"))
    finished = parse_timestamp(one(r"^finished_utc=(.+)$", text, "finish timestamp"))
    assert finished >= started, f"{path.name}: finish precedes start"
    match = BENCH_RE.search(text)
    if not match:
        raise AssertionError(f"{path.name}: missing benchmark summary")
    nodes, elapsed, nps = match.groups()
    binary_sha = one(r"^  binary_sha256: ([0-9a-f]{64})$", text, "binary hash")
    source_sha = one(r"^  source_sha: ([0-9a-f]{40})$", text, "clean source commit")
    rustc = one(r"^  rustc: (.+)$", text, "compiler identity")
    signature = one(r"^bench signature: ([0-9a-f]{16})$", text, "search signature")
    nodes_total = int(one(r"^  nodes_total: (\d+)$", text, "fingerprint node total"))
    config_match = CONFIG_RE.search(text)
    if not config_match:
        raise AssertionError(f"{path.name}: unexpected bench configuration")
    threads = int(config_match.group(1))
    expected_threads = 1 if arm in ("baseline", "thread1") else 2
    expected_sha = BASELINE_SHA if arm == "baseline" else CANDIDATE_SHA
    expected_source = BASELINE_COMMIT if arm == "baseline" else CANDIDATE_COMMIT
    assert binary_sha == expected_sha, f"{path.name}: binary hash mismatch"
    assert source_sha == expected_source, f"{path.name}: source commit mismatch"
    assert rustc == RUSTC, f"{path.name}: toolchain mismatch"
    assert int(nodes) == nodes_total, f"{path.name}: summary/fingerprint node mismatch"
    assert threads == expected_threads, f"{path.name}: Threads setting mismatch"
    if arm in ("baseline", "thread1"):
        assert signature == EXPECTED_SIGNATURE, f"{path.name}: single-thread signature changed"
        assert nodes_total == EXPECTED_NODES, f"{path.name}: single-thread nodes changed"
    return Run(
        pair=pair,
        arm=arm,
        started=started,
        finished=finished,
        elapsed=float(elapsed),
        nps=int(nps),
        nodes=nodes_total,
        signature=signature,
        binary_sha=binary_sha,
        source_sha=source_sha,
        threads=threads,
    )


def run_table(runs: list[Run]) -> None:
    path = HERE / "runs.tsv"
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "pair",
                "arm",
                "elapsed_s",
                "nps",
                "nodes",
                "signature",
                "binary_sha256",
                "source_sha",
                "threads",
                "started_utc",
                "finished_utc",
            ]
        )
        for run in sorted(runs, key=lambda item: (item.pair, item.arm)):
            writer.writerow(
                [
                    f"{run.pair:02d}",
                    run.arm,
                    f"{run.elapsed:.2f}",
                    run.nps,
                    run.nodes,
                    run.signature,
                    run.binary_sha,
                    run.source_sha,
                    run.threads,
                    run.started.isoformat().replace("+00:00", "Z"),
                    run.finished.isoformat().replace("+00:00", "Z"),
                ]
            )


def parse_historical_baseline(path: Path) -> tuple[float, int, int, str]:
    text = path.read_text(encoding="utf-8")
    match = BENCH_RE.search(text)
    if not match:
        raise AssertionError(f"{path.name}: missing benchmark summary")
    nodes, elapsed, nps = match.groups()
    assert one(r"^  binary_sha256: ([0-9a-f]{64})$", text, "historical baseline hash") == BASELINE_SHA
    assert one(r"^  source_sha: ([0-9a-f]{40})$", text, "historical baseline source") == BASELINE_COMMIT
    assert one(r"^  rustc: (.+)$", text, "historical compiler") == RUSTC
    signature = one(r"^bench signature: ([0-9a-f]{16})$", text, "historical signature")
    nodes_total = int(one(r"^  nodes_total: (\d+)$", text, "historical node total"))
    config = CONFIG_RE.search(text)
    assert config and int(config.group(1)) == 1, f"{path.name}: historical baseline config mismatch"
    assert signature == EXPECTED_SIGNATURE, f"{path.name}: historical signature mismatch"
    assert int(nodes) == nodes_total == EXPECTED_NODES, f"{path.name}: historical node mismatch"
    return float(elapsed), int(nps), nodes_total, signature


def historical_baseline_samples() -> list[tuple[float, int]]:
    samples: list[tuple[float, int]] = []
    with (BASELINE_DIR / "runs.tsv").open(encoding="utf-8", newline="") as source:
        frozen_rows = list(csv.DictReader(source, delimiter="\t"))
    assert len(frozen_rows) == 10, "the frozen baseline must contain ten recorded runs"
    for row in frozen_rows:
        elapsed, nps, nodes, signature = parse_historical_baseline(
            BASELINE_DIR / f"run-{row['run']}.txt"
        )
        assert elapsed == float(row["bench_elapsed_s"])
        assert nps == int(row["nps"])
        assert nodes == int(row["nodes"])
        assert signature == row["signature"]
        samples.append((elapsed, nps))

    with (PRIOR_CANDIDATE_DIR / "runs.tsv").open(encoding="utf-8", newline="") as source:
        prior_rows = [
            row
            for row in csv.DictReader(source, delimiter="\t")
            if row["arm"] == "baseline"
        ]
    assert len(prior_rows) == 10, "the prior paired baseline must contain ten runs"
    for row in prior_rows:
        elapsed, nps, nodes, signature = parse_historical_baseline(
            PRIOR_CANDIDATE_DIR / f"run-{int(row['pair'])}-baseline.txt"
        )
        assert elapsed == float(row["seconds"])
        assert nps == int(row["nps"])
        assert nodes == int(row["nodes"])
        assert signature == row["signature"]
        samples.append((elapsed, nps))
    return samples


def summarize(runs: list[Run]) -> str:
    by_arm = {arm: [run for run in runs if run.arm == arm] for arm in ("baseline", "thread1", "thread2")}
    assert all(len(by_arm[arm]) == 10 for arm in by_arm)
    baseline = by_arm["baseline"]
    thread1 = by_arm["thread1"]
    thread2 = by_arm["thread2"]
    ratios_1 = [base.elapsed / cand.elapsed for base, cand in zip(baseline, thread1, strict=True)]
    ratios_2 = [one.elapsed / two.elapsed for one, two in zip(thread1, thread2, strict=True)]
    lines = ["Fresh reviewed-candidate benchmark statistics (10 runs per arm)"]
    for arm in ("baseline", "thread1", "thread2"):
        group = by_arm[arm]
        elapsed = [run.elapsed for run in group]
        nps = [run.nps for run in group]
        lines.append(
            f"{arm}: best_elapsed_s={min(elapsed):.2f}; max_nps={max(nps)}; "
            f"median_elapsed_s={median(elapsed):.2f}; median_nps={median(nps)}; "
            f"signatures={','.join(sorted({run.signature for run in group}))}; "
            f"nodes={','.join(sorted({str(run.nodes) for run in group}))}"
        )
    prior_baselines = historical_baseline_samples()
    combined_elapsed = [elapsed for elapsed, _ in prior_baselines] + [run.elapsed for run in baseline]
    combined_nps = [nps for _, nps in prior_baselines] + [run.nps for run in baseline]
    assert len(combined_elapsed) == 30
    lines.append(
        "baseline_all_30 (frozen + prior paired + reviewed paired): "
        f"best_elapsed_s={min(combined_elapsed):.2f}; max_nps={max(combined_nps)}; "
        f"median_elapsed_s={median(combined_elapsed):.2f}; median_nps={median(combined_nps)}"
    )
    lines.append(
        "paired_baseline_over_thread1: "
        f"median={median(ratios_1):.4f}x; mean={mean(ratios_1):.4f}x; "
        f"range={min(ratios_1):.4f}x..{max(ratios_1):.4f}x; "
        f"thread1_faster={sum(cand.elapsed < base.elapsed for base, cand in zip(baseline, thread1, strict=True))}/10"
    )
    lines.append(
        "paired_thread1_over_thread2: "
        f"median={median(ratios_2):.4f}x; mean={mean(ratios_2):.4f}x; "
        f"range={min(ratios_2):.4f}x..{max(ratios_2):.4f}x; "
        f"thread2_faster={sum(two.elapsed < one.elapsed for one, two in zip(thread1, thread2, strict=True))}/10"
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    runs = [
        parse_run(pair, arm)
        for pair in range(1, 11)
        for arm in ("baseline", "thread1", "thread2")
    ]
    assert len(runs) == 30
    for pair in range(1, 11):
        pair_runs = sorted(
            (run for run in runs if run.pair == pair), key=lambda run: run.started
        )
        pair_order = [run.arm for run in pair_runs]
        expected = (
            ["baseline", "thread1", "thread2"],
            ["thread1", "thread2", "baseline"],
            ["thread2", "baseline", "thread1"],
        )[(pair - 1) % 3]
        assert pair_order == expected, f"pair {pair}: rotating arm order changed"
    ordered = sorted(runs, key=lambda run: run.started)
    for previous, current in zip(ordered, ordered[1:]):
        assert previous.finished <= current.started, (
            f"runs overlap: pair {previous.pair} {previous.arm} and "
            f"pair {current.pair} {current.arm}"
        )
    run_table(runs)
    summary = summarize(runs)
    (HERE / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary, end="")
    print("validated all 30 identities/configurations; single-thread signatures and exact nodes held")
    print("validated chronological, non-overlapping serial execution")


if __name__ == "__main__":
    main()
