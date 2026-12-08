#!/usr/bin/env python3
"""Run and summarize paired FlawLessChess-vs-FlawLessChess relative matches.

This is a screening tool, not an absolute-rating estimator. It uses the repository's
existing UCI match manager (scripts/match.py), python-chess as the referee, paired
color-reversed games, a fixed opening suite, and a seeded opening-order shuffle.
The quick profile is deliberately small; extended runs use more opening clusters and
are aggregated by opening cluster across independent runner jobs.

The match result is reported as a private relative estimate only. It is not CCRL,
CEGT, FIDE, or platform Elo and must not be represented as an official rating.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable

import chess

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats  # noqa: E402
from module_spec import (  # noqa: E402,F401
    MODULE_VOCABULARY,
    effective_ablation_terms,
    effective_configuration,
    effective_module_terms,
)

CANDIDATE_NAME = "candidate"
BASELINE_NAME = "baseline"
HASH_MB = 64
MOVETIME_MS = 100
BOOTSTRAP_REPLICATES = 10_000
SEVERE_REGRESSION_ELO = -50.0
# Opening count each profile requires. "quick" is the 20-opening regression screen, "screen" is
# the same screen with the 100-opening extended suites (used for the ablation variants, where the
# per-variant sample has to be large enough to separate the terms), and "extended" is the
# three-replicate tournament that pools 600 games.
PROFILE_OPENING_COUNTS = {"quick": 20, "screen": 100, "extended": 100}
# The frozen reference baselines a `pinned` run may compare against. Any other baseline
# commit is refused, so a comparison can never silently drift away from a registered
# reference. `6ab5b334` is `main` before PR #10 (the ENGINE-8 quick advisory baseline);
# `ced0fc2` (A) and `98e5cd985df6a04a674673ff92b8ca167996cbca` (B) are the two independent
# milestone baselines registered in PREREGISTRATION.md 2026-12-03. `3a2324a` is the
# move-ordering-upgrade baseline (PR #11 head before the upgrade) registered in the
# 2026-12-04 entry. Baselines are never pooled: each run names exactly one of these.
PINNED_BASELINE_SHAS = {
    "6ab5b3349264c6c0a740c433ce454f8e1fed698a": "main before PR #10",
    "ced0fc2bbd2a8c9407c90438db71ebf9f716b1d2": "milestone baseline A (parent head)",
    "98e5cd985df6a04a674673ff92b8ca167996cbca": "milestone baseline B (historical)",
    "3a2324af6491f94a225434fde469f8bdcbeb8dd0": "move-ordering baseline (PR #11 pre-upgrade head)",
}
PINNED_BASELINE_SHA = "6ab5b3349264c6c0a740c433ce454f8e1fed698a"



def candidate_env_identity() -> dict[str, str]:
    """The candidate-inherited evaluation-switch environment, as manifest identity fields.

    Both variables select which evaluation terms are active, so a run's identity is
    (commit, binary, seed, suite, ablate mask, module mask). This helper records the raw
    runner environment for provenance; the run manifest OVERRIDES these fields with the
    explicit per-process values (`--candidate-ablate` / `--candidate-modules`), and every
    engine process is handed its mask explicitly, so the runner environment can never
    silently alter either engine. Only the candidate side honours the switches; the
    baseline side is pinned to the empty masks. (The older pinned reference `6ab5b33`
    predates the switches entirely and ignores them; the milestone baselines `ced0fc2` /
    `98e5cd9` and the move-ordering baseline `3a2324a` DO honour `FLAWLESS_ABLATE`, which
    is exactly why the baseline side is pinned explicitly.)
    """
    return {
        "flawless_ablate": os.environ.get("FLAWLESS_ABLATE", ""),
        "flawless_ablate_applies_to": "candidate only",
        "flawless_modules": os.environ.get("FLAWLESS_MODULES", ""),
        "flawless_modules_applies_to": "candidate only",
        "flawless_eval_weights": os.environ.get("FLAWLESS_EVAL_WEIGHTS", ""),
        "flawless_eval_weights_applies_to": (
            "raw runner-level value, provenance only: the run pins both engine "
            "processes to the identity weights (see module_env_args)"
        ),
    }


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")


def engine_command(binary: Path) -> str:
    """The command the match manager starts one engine with.

    `scripts/match.py` splits its `--white-cmd` / `--black-cmd` strings on
    whitespace, so a command is a whitespace-free token list — the same shape the
    match manager's own usage examples show (`node <script>`).

    A NATIVE BINARY is started directly. A PYTHON SCRIPT cannot be: Windows has no
    shebang support and `CreateProcess` needs an executable image, so it answers
    "%1 is not a valid Win32 application" (hosted run 46779618786). Such an engine
    is therefore started through the CURRENT INTERPRETER, with the script as its
    first argument. No shell is involved: nothing is re-parsed by `cmd.exe`, so no
    quoting is needed and no argument can be injected.
    """
    tokens: list[str] = []
    if binary.suffix == ".py":
        if not sys.executable:
            raise SystemExit(
                f"cannot start the python engine {binary}: this interpreter has no executable path"
            )
        tokens.append(sys.executable)
    tokens.append(str(binary))
    tokens.append("uci")
    for token in tokens:
        if any(ch.isspace() for ch in token):
            raise SystemExit(
                "match.py command parsing does not support whitespace in engine paths: "
                f"{token!r}"
            )
    return " ".join(tokens)


def _read_match_manifest(path: Path, validation_errors: list[str]) -> dict:
    """Read the match manager's manifest, failing CLOSED on a truncated one.

    The match manager reserves `meta.json` BEFORE it starts any engine, so a match
    that dies during engine startup leaves an EMPTY manifest behind. Parsing that
    blindly raises a JSON decode error and hides the real cause (the engine that
    could not be started), so an unreadable manifest is reported as a validation
    error instead.
    """
    if not path.is_file():
        validation_errors.append(f"match manager manifest is missing: {path}")
        return {}
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        validation_errors.append(
            "match manager manifest is empty (the match died before it could finish)"
        )
        return {}
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        validation_errors.append(f"match manager manifest is not valid JSON: {exc}")
        return {}
    if not isinstance(parsed, dict):
        validation_errors.append("match manager manifest is not a JSON object")
        return {}
    return parsed


def load_opening_suites(paths: list[Path]) -> list[tuple[str, list[str]]]:
    """Load and legally validate each committed ``name|uci moves`` opening line."""
    openings: list[tuple[str, list[str]]] = []
    seen_names: set[str] = set()
    seen_move_lines: set[tuple[str, ...]] = set()
    seen_positions: set[tuple[str, bool, int, int | None]] = set()
    for path in paths:
        if not path.is_file():
            raise ValueError(f"opening suite not found: {path}")
        for line_no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            raw = raw.strip()
            if not raw or raw.startswith("#"):
                continue
            if "|" not in raw:
                raise ValueError(f"{path}:{line_no}: expected 'name|uci moves'")
            name, moves_text = (part.strip() for part in raw.split("|", 1))
            moves = moves_text.split()
            if not name:
                raise ValueError(f"{path}:{line_no}: opening name is empty")
            if name in seen_names:
                raise ValueError(f"duplicate opening name {name!r} in {path}:{line_no}")
            move_key = tuple(moves)
            if move_key in seen_move_lines:
                raise ValueError(f"duplicate opening move line for {name!r} in {path}:{line_no}")
            board = chess.Board()
            for ply, token in enumerate(moves, start=1):
                try:
                    move = chess.Move.from_uci(token)
                except ValueError as exc:
                    raise ValueError(f"{path}:{line_no}: malformed UCI move {token!r}") from exc
                if move not in board.legal_moves:
                    raise ValueError(
                        f"{path}:{line_no}: illegal move {token!r} at ply {ply} in {board.fen()}"
                    )
                board.push(move)
                if board.is_game_over(claim_draw=True) and ply != len(moves):
                    raise ValueError(f"{path}:{line_no}: continuation after terminal position")
            if not board.is_valid():
                raise ValueError(f"{path}:{line_no}: opening leaves invalid position {board.fen()}")
            position_key = (board.board_fen(), board.turn, board.castling_rights, board.ep_square)
            if position_key in seen_positions:
                raise ValueError(f"{path}:{line_no}: duplicate final board position for {name!r}")
            seen_names.add(name)
            seen_move_lines.add(move_key)
            seen_positions.add(position_key)
            openings.append((name, moves))
    return openings


def shuffled_openings(openings: list[tuple[str, list[str]]], seed: int) -> list[tuple[str, list[str]]]:
    result = list(openings)
    random.Random(seed).shuffle(result)
    return result


def write_openings(path: Path, openings: list[tuple[str, list[str]]], seed: int) -> None:
    lines = [
        f"# Seeded order from the committed suite; seed={seed}; color pair is AB then BA.",
        "# Generated by scripts/relative_benchmark.py; do not edit for an individual run.",
    ]
    lines.extend(f"{name}|{' '.join(moves)}" for name, moves in openings)
    # EXACT BYTES, never newline-translated: this file is a digest-pinned artifact
    # (the manifest records its SHA-256 as `opening_order_sha256` and the
    # aggregate re-hashes the file later). A text-mode write would emit CRLF on
    # Windows and LF on POSIX, so the same seeded run would record a different
    # provenance digest on each OS — the two CI jobs' logs already showed the
    # identical fixtures hashing differently on ubuntu-latest and windows-latest.
    # This is the same doctrine as .gitattributes: registered digests are
    # computed over exact generated bytes.
    path.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


def load_jsonl(paths: Iterable[Path]) -> list[dict]:
    rows: list[dict] = []
    for path in paths:
        with path.open(encoding="utf-8") as f:
            for line_no, raw in enumerate(f, start=1):
                if raw.strip():
                    try:
                        rows.append(json.loads(raw))
                    except json.JSONDecodeError as exc:
                        raise ValueError(f"invalid JSONL {path}:{line_no}: {exc}") from exc
    return rows


def validate_run_records(records: list[dict], expected_openings: list[str]) -> list[str]:
    errors: list[str] = []
    expected_games = len(expected_openings) * 2
    if len(records) != expected_games:
        errors.append(f"expected {expected_games} game records, found {len(records)}")
    by_opening: dict[str, list[dict]] = defaultdict(list)
    for row in records:
        by_opening[row.get("opening", "<missing>")].append(row)
        if row.get("counted") is not True:
            errors.append(f"uncounted game at schedule index {row.get('schedule_index')}")
        if row.get("engine_error"):
            errors.append(f"engine error at schedule index {row.get('schedule_index')}")
        if row.get("adjudicated") is False or row.get("result") not in ("1-0", "0-1", "1/2-1/2"):
            errors.append(f"unadjudicated game at schedule index {row.get('schedule_index')}")
        if {row.get("white"), row.get("black")} != {CANDIDATE_NAME, BASELINE_NAME}:
            errors.append(f"unexpected engine names at schedule index {row.get('schedule_index')}")
    expected_set = set(expected_openings)
    if set(by_opening) != expected_set:
        errors.append(
            f"opening identity mismatch: missing={sorted(expected_set - set(by_opening))}, "
            f"unexpected={sorted(set(by_opening) - expected_set)}"
        )
    for name in expected_openings:
        pair = by_opening.get(name, [])
        if len(pair) != 2:
            errors.append(f"opening {name!r} has {len(pair)} games, expected a color-reversed pair")
            continue
        colors = {(g.get("color_pair"), g.get("white"), g.get("black")) for g in pair}
        wanted = {
            ("AB", CANDIDATE_NAME, BASELINE_NAME),
            ("BA", BASELINE_NAME, CANDIDATE_NAME),
        }
        if colors != wanted:
            errors.append(
                f"opening {name!r} is not exactly AB/BA color-reversed: {sorted(map(repr, colors))}"
            )
    return errors


def _elo(score: float) -> float | None:
    if score <= 0.0 or score >= 1.0:
        return None
    return stats.elo_from_score(score)


def _display_elo(value: float | None, boundary_score: float) -> str:
    if value is not None:
        return f"{value:+.1f}"
    return "-infinity (zero score boundary)" if boundary_score <= 0.0 else "+infinity (perfect score boundary)"


def summarize_records(
    records: list[dict],
    expected_openings: list[str] | None,
    bootstrap_seed: int,
    bootstrap_replicates: int = BOOTSTRAP_REPLICATES,
) -> dict:
    errors = validate_run_records(records, expected_openings) if expected_openings is not None else []
    wdl = Counter()
    score_sum = 0.0
    scorable: list[dict] = []
    for row in records:
        result = row.get("result")
        if (
            row.get("counted") is not True
            or row.get("engine_error")
            or row.get("adjudicated") is False
            or result not in ("1-0", "0-1", "1/2-1/2")
        ):
            continue
        if row.get("white") == CANDIDATE_NAME:
            candidate_score = 1.0 if result == "1-0" else 0.0 if result == "0-1" else 0.5
        elif row.get("black") == CANDIDATE_NAME:
            candidate_score = 1.0 if result == "0-1" else 0.0 if result == "1-0" else 0.5
        else:
            errors.append(f"candidate missing from game at schedule index {row.get('schedule_index')}")
            # The row is left out of the scorable set as well, so the confidence interval is
            # computed over exactly the games the point estimate was computed over.
            continue
        score_sum += candidate_score
        wdl["W" if candidate_score == 1.0 else "L" if candidate_score == 0.0 else "D"] += 1
        scorable.append(row)
    games = sum(wdl.values())
    if games == 0:
        score_fraction = 0.5
        score_ci = [0.0, 1.0]
        score_sd = None
        errors.append("no scorable games")
    else:
        score_fraction = score_sum / games
        _by_opening, clusters = stats.analyze(scorable, CANDIDATE_NAME)
        _point, low, high, score_sd = stats.bootstrap_ci(
            clusters, bootstrap_replicates, bootstrap_seed
        )
        score_ci = [low, high]

    elo_estimate = _elo(score_fraction)
    elo_low = _elo(score_ci[0])
    elo_high = _elo(score_ci[1])
    if score_ci[1] <= 0.0 or (elo_high is not None and elo_high < SEVERE_REGRESSION_ELO):
        classification = "SEVERE_REGRESSION"
    elif score_ci[0] > 0.5:
        # The score interval is the boundary test, not the Elo estimate. At a perfect score the
        # Elo model is undefined (the logistic Elo has no finite value at 1.0), so testing the
        # Elo estimate alone would classify a clean sweep as INCONCLUSIVE.
        classification = "POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY"
    elif score_ci[1] < 0.5:
        classification = "NEGATIVE_RELATIVE_SIGNAL_NOT_SEVERE"
    else:
        classification = "INCONCLUSIVE"

    return {
        "valid": not errors,
        "validation_errors": errors,
        "candidate": CANDIDATE_NAME,
        "baseline": BASELINE_NAME,
        "games": games,
        "opening_clusters": len({r.get("opening") for r in scorable}),
        "wdl": {key: int(wdl[key]) for key in ("W", "D", "L")},
        "score": {
            "points": round(score_sum, 3),
            "fraction": score_fraction,
            "percent": 100.0 * score_fraction,
            "ci95_cluster_bootstrap": score_ci,
            "bootstrap_sd_fraction": score_sd,
        },
        "relative_elo": {
            "estimate": elo_estimate,
            "ci95": [elo_low, elo_high],
            "display": [
                _display_elo(elo_low, score_ci[0]),
                _display_elo(elo_high, score_ci[1]),
            ],
            "model": "logistic transform of score fraction; descriptive relative estimate only",
        },
        "ci_method": {
            "name": "percentile cluster bootstrap over opening positions",
            "replicates": bootstrap_replicates,
            "seed": bootstrap_seed,
            "cluster_unit": "opening name, retaining all color-reversed games and replicate games",
            "limitations": [
                "short fixed movetime is not a calibrated tournament time control",
                "opening-cluster bootstrap uncertainty can be wide with few clusters",
                "this comparison does not estimate absolute platform or official Elo",
                "the quick profile is a regression screen, not a strength gate",
            ],
        },
        "classification": classification,
        "severe_regression_threshold_elo": SEVERE_REGRESSION_ELO,
        "severe_regression": classification == "SEVERE_REGRESSION",
    }


def _cpu_model() -> str | None:
    try:
        for line in Path("/proc/cpuinfo").read_text(errors="replace").splitlines():
            if line.lower().startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or None


def module_env_args(
    baseline_mode: str,
    candidate_modules: str,
    baseline_modules: str,
    candidate_ablate: str,
    baseline_ablate: str = "",
) -> list[str]:
    """Build the per-engine environment overrides handed to the two engine processes.

    The module and ablation masks travel with the engine PROCESS, not with the batch: the
    candidate and the baseline may be the SAME binary in two different configurations, and
    only the process environment can tell them apart. Both sides are pinned EXPLICITLY in
    every mode, so an inherited runner-level ``FLAWLESS_ABLATE`` / ``FLAWLESS_MODULES`` can
    never reach either engine unnoticed (CodeRabbit 4788237484): the candidate receives the
    requested ablation (`--candidate-ablate`); the baseline receives its own explicit
    mask (`--baseline-ablate`, default the empty mask = the default-off, nothing-disabled
    configuration). The same-commit ablation A/B needs exactly this: ONE binary, two
    sides differing only in the mask each process is handed.

    ``FLAWLESS_EVAL_WEIGHTS`` is pinned to the empty override (identity weights) on BOTH
    sides for the same reason (review 2026-12-02): every shipped benchmark identity claims
    the identity weights, so an inherited runner-level weight override must never reach an
    engine unnoticed. The raw parent value is still recorded in the run's metadata.
    """
    args = [
        "--white-env", f"FLAWLESS_MODULES={candidate_modules}",
        "--black-env", f"FLAWLESS_MODULES={baseline_modules}",
        "--white-env", f"FLAWLESS_ABLATE={candidate_ablate}",
        "--black-env", f"FLAWLESS_ABLATE={baseline_ablate}",
        "--white-env", "FLAWLESS_EVAL_WEIGHTS=",
        "--black-env", "FLAWLESS_EVAL_WEIGHTS=",
    ]
    return args


def resolve_baseline_identity(
    baseline_mode: str,
    candidate_sha: str | None,
    baseline_sha: str | None,
    candidate_binary: Path,
    baseline_binary: Path,
    candidate_modules: str,
    baseline_modules: str,
    candidate_ablate: str = "",
    baseline_ablate: str = "",
) -> dict:
    """Validate and describe the baseline identity of a run.

    Two modes exist, and the difference is the whole point of a paired A/B run:

    * ``pinned`` (the default) — the baseline is one of the frozen reference commits in
      ``PINNED_BASELINE_SHAS`` (``6ab5b3349264`` before PR #10, or milestone baselines
      A ``ced0fc2`` / B ``98e5cd985df6a04a674673ff92b8ca167996cbca``). Any other
      baseline commit is refused, so the comparison can never silently drift away from
      a registered reference.
    * ``same-commit`` — the baseline is the CANDIDATE's own binary, run in a second
      configuration. The two engine processes are then the same executable, and the
      only difference between them is the module mask each one is handed. This is
      the mechanism the module screening needs: it isolates the module instead of
      measuring the module plus every other difference between two commits.
    """
    if baseline_mode not in ("pinned", "same-commit"):
        raise SystemExit(f"unknown baseline mode: {baseline_mode!r}")
    if baseline_mode == "pinned":
        # Provenance: a pinned run must name the baseline commit it actually built. An empty value
        # would record a comparison nobody can check (CodeRabbit Major), so it is refused too.
        if baseline_sha not in PINNED_BASELINE_SHAS:
            raise SystemExit(
                "a pinned run needs one of the verified baseline commits "
                f"{sorted(PINNED_BASELINE_SHAS)}; got {baseline_sha!r}"
            )
        # The frozen reference predates the module switch and ignores FLAWLESS_MODULES, so a
        # non-empty baseline mask would be recorded as if it had been applied. Refuse it.
        # The check is on the RAW spec: an empty/blank spec selects the engine's
        # DEFAULT_MODULES (king_attack since 2026-12-06) and is not a mask — the pinned
        # baseline predates that switch entirely and plays unmasked either way
        # (2026-12-07 harness sync).
        if (baseline_modules or "").strip():
            raise SystemExit(
                "the pinned baseline predates the module switch and cannot take a module mask "
                f"(got {baseline_modules!r})"
            )
        # A pinned run compares against the reference's DEFAULT, nothing-disabled
        # configuration. Whether the reference even reads FLAWLESS_ABLATE depends on
        # its commit, so a non-empty baseline mask would be recorded as if it had
        # been applied (review 2026-12-04): refuse it.
        if effective_ablation_terms(baseline_ablate):
            raise SystemExit(
                "the pinned baseline must play its default configuration; a non-empty "
                f"--baseline-ablate ({baseline_ablate!r}) cannot be attributed to it"
            )
        return {
            "baseline_mode": baseline_mode,
            "baseline_commit": baseline_sha,
            "baseline_reference": baseline_sha,
        }

    # same-commit: the baseline is the candidate's own binary.
    if not candidate_sha:
        raise SystemExit("the same-commit baseline mode requires the candidate commit")
    if baseline_sha and baseline_sha != candidate_sha:
        raise SystemExit(
            "the same-commit baseline must be the candidate commit "
            f"({candidate_sha}), not {baseline_sha}"
        )
    # Compare the EFFECTIVE configurations, not the spellings: `all` and its explicit
    # expansion are the same configuration, and an unknown term is refused, not ignored.
    # The two processes may differ on the module axis, the ablation axis, or both; if
    # neither axis differs the comparison would measure nothing.
    # The comparison basis is `module_spec.effective_configuration` (review
    # 2026-12-05): enabled module terms = enabled minus ablated (a term both
    # enabled and ablated contributes nothing); non-module ablations = ablations
    # OUTSIDE the full module vocabulary. An ablation of an opt-in module that is
    # not enabled is a no-op; ablating a DEFAULT-enabled module (king_attack,
    # since the 2026-12-06 upgrade) is a real difference from the shipped
    # default (2026-12-07 harness sync). If both
    # sides agree on both effective sets, they run the same evaluation and the
    # comparison must be refused (review 2026-12-04 class).
    cand_enabled, cand_nonmodule = effective_configuration(candidate_modules, candidate_ablate)
    base_enabled, base_nonmodule = effective_configuration(baseline_modules, baseline_ablate)
    if cand_enabled == base_enabled and cand_nonmodule == base_nonmodule:
        raise SystemExit(
            "the same-commit comparison needs two different effective configurations "
            f"(candidate modules {candidate_modules!r} / ablate {candidate_ablate!r}, "
            f"baseline modules {baseline_modules!r} / ablate {baseline_ablate!r}); "
            "identical effective-active configurations would measure nothing"
        )
    # The baseline must be the candidate's own binary: the same file, or a different
    # file with an identical digest. Either way the two engine processes are the same
    # executable, and the module mask is the only difference between them.
    same_file = candidate_binary.resolve() == baseline_binary.resolve()
    if not same_file and sha256_file(baseline_binary) != sha256_file(candidate_binary):
        raise SystemExit(
            "the same-commit baseline must be the SAME binary as the candidate "
            f"({baseline_binary} vs {candidate_binary})"
        )
    return {
        "baseline_mode": baseline_mode,
        "baseline_commit": candidate_sha,
        "baseline_reference": candidate_sha,
    }


def run_benchmark(args: argparse.Namespace) -> int:
    # The effective module mask of each engine process. `None` means "inherit the
    # runner's own FLAWLESS_MODULES"; an explicit value (including the empty string)
    # is handed to that engine process only.
    candidate_modules = (
        os.environ.get("FLAWLESS_MODULES", "")
        if args.candidate_modules is None
        else args.candidate_modules
    )
    baseline_modules = (
        os.environ.get("FLAWLESS_MODULES", "")
        if args.baseline_modules is None
        else args.baseline_modules
    )
    # Validate BOTH masks before anything is started (unknown terms are refused).
    candidate_terms = effective_module_terms(candidate_modules)
    baseline_terms = effective_module_terms(baseline_modules)
    # The ablation mask is an explicit per-engine option, never an inherited surprise:
    # a runner-level FLAWLESS_ABLATE would silently change what people THINK ran, and
    # older harness revisions let it reach the engines. Refuse it and name the interface.
    if os.environ.get("FLAWLESS_ABLATE", "").strip():
        raise SystemExit(
            "a benchmark run refuses a non-empty FLAWLESS_ABLATE in the runner environment: "
            "use the explicit per-engine options --candidate-ablate / --baseline-ablate instead (both engine "
            "processes are handed their ablation mask explicitly, so an inherited variable "
            "can never alter either engine unnoticed)"
        )
    candidate_ablate = (args.candidate_ablate or "").strip()
    # Fail closed on unknown or malformed ablation specs before anything is started.
    candidate_ablate_terms = effective_ablation_terms(candidate_ablate)
    if candidate_ablate and not candidate_ablate_terms:
        raise SystemExit(f"--candidate-ablate {candidate_ablate!r} disables no term")
    baseline_ablate = (args.baseline_ablate or "").strip()
    baseline_ablate_terms = effective_ablation_terms(baseline_ablate)
    if baseline_ablate and not baseline_ablate_terms:
        raise SystemExit(f"--baseline-ablate {baseline_ablate!r} disables no term")
    out = Path(args.out).resolve()
    if out.exists():
        raise SystemExit(f"refusing to overwrite existing benchmark evidence directory: {out}")

    suite_paths = [Path(p).resolve() for p in args.opening_suite]
    openings = load_opening_suites(suite_paths)
    expected_openings = PROFILE_OPENING_COUNTS[args.profile]
    if len(openings) != expected_openings:
        raise SystemExit(
            f"{args.profile} requires exactly {expected_openings} unique legal openings; found {len(openings)}"
        )
    ordered = shuffled_openings(openings, args.seed)

    candidate = Path(args.candidate).resolve()
    baseline = Path(args.baseline).resolve()
    for label, binary in (("candidate", candidate), ("baseline", baseline)):
        if not binary.is_file():
            raise SystemExit(f"{label} binary is missing: {binary}")
        # A Python script is started through the interpreter (see `engine_command`),
        # so the executable bit does not apply to it; a native binary has to be
        # executable itself.
        if binary.suffix != ".py" and not os.access(binary, os.X_OK):
            raise SystemExit(f"{label} binary is missing or not executable: {binary}")

    baseline_sha = args.baseline_sha or os.environ.get("BASELINE_SHA")
    candidate_sha = args.candidate_sha or os.environ.get("CANDIDATE_SHA")
    identity = resolve_baseline_identity(
        args.baseline_mode,
        candidate_sha,
        baseline_sha,
        candidate,
        baseline,
        candidate_modules,
        baseline_modules,
        candidate_ablate,
        baseline_ablate,
    )
    baseline_sha = identity["baseline_commit"]
    # What the RECORD says ran must match what the binary actually enables. A pinned
    # baseline may predate the module switch entirely: for it a blank mask enabled
    # nothing (its terms were opt-in), so the effective set recorded for it is empty.
    # The same-commit baseline IS the candidate binary, so its blank mask is the
    # shipped default set resolved above. (CodeRabbit review 2026-12-07.)
    if identity["baseline_mode"] != "same-commit" and not (baseline_modules or "").strip():
        baseline_terms = frozenset()
    for label, sha in (("candidate", candidate_sha), ("baseline", baseline_sha)):
        if sha and (len(sha) != 40 or any(c not in "0123456789abcdefABCDEF" for c in sha)):
            raise SystemExit(f"{label} commit must be a full 40-character SHA: {sha!r}")

    out.mkdir(parents=True, exist_ok=False)
    used_path = out / "openings.used.txt"
    write_openings(used_path, ordered, args.seed)
    bootstrap_seed = args.seed ^ 0x5EED2026
    manifest = {
        "schema": 1,
        "kind": "relative_engine_match",
        "status": "in_progress",
        "profile": args.profile,
        "candidate_commit": candidate_sha,
        "baseline_commit": baseline_sha,
        "baseline_reference": identity["baseline_reference"],
        # How the baseline was obtained. "pinned" is the frozen pre-PR reference
        # commit; "same-commit" is the candidate's own binary in a second
        # configuration, which is what the module screening compares against.
        "baseline_mode": identity["baseline_mode"],
        "seed": args.seed,
        "randomization": "python random.Random(seed).shuffle of the frozen opening rows; engine itself is deterministic",
        "opening_suites": [
            {"path": str(p), "sha256": sha256_file(p)} for p in suite_paths
        ],
        "opening_order_file": used_path.name,
        "opening_order_sha256": sha256_file(used_path),
        "opening_count": len(openings),
        "games_planned": len(openings) * 2,
        "paired_colors": "one candidate-as-White AB game and one candidate-as-Black BA game per opening",
        "match_manager": "scripts/match.py from the candidate checkout; same code and options manage both binaries",
        "python_chess_version": chess.__version__,
        "rustc": subprocess.run(["rustc", "--version"], check=True, capture_output=True, text=True).stdout.strip(),
        "cargo": subprocess.run(["cargo", "--version"], check=True, capture_output=True, text=True).stdout.strip(),
        "host": {
            "platform": platform.platform(),
            "cpu_model": _cpu_model(),
            "logical_cpus": os.cpu_count(),
        },
        "compile_profile": "Cargo release profile from each source revision (LTO=fat, codegen-units=1)",
        "time_control": {"mode": "fixed UCI movetime", "movetime_ms": MOVETIME_MS},
        "engine_options": {
            "hash_mb": HASH_MB,
            "ponder": False,
            "threads": 1,
            "threads_note": "Both revisions advertise UCI Threads (default 1, maximum 1); --threads 1 is explicitly sent",
        },
        "candidate_binary": {"path": str(candidate), "sha256": sha256_file(candidate)},
        "baseline_binary": {"path": str(baseline), "sha256": sha256_file(baseline)},
        # The ablation mask and the opt-in module mask the engines are run under. They select
        # which evaluation terms are active, so they are part of the identity of the measured
        # run: without them, a full run and an ablated/module run from the same commit and
        # seed are indistinguishable in the record. Both engine processes receive their mask
        # EXPLICITLY (see module_env_args), so these fields describe what actually ran; the
        # runner environment is refused above and can never alter either engine.
        **candidate_env_identity(),
        # Explicit per-process values override the raw runner-environment provenance above.
        "flawless_ablate": candidate_ablate,
        "flawless_ablate_applies_to": (
            "per engine process; each side is handed its own explicit ablation mask "
            "(candidate: --candidate-ablate, baseline: --baseline-ablate)"
        ),
        # The ablation mask of the BASELINE process, pinned explicitly. The default is
        # the empty mask (default-off, nothing disabled): the older pinned reference
        # `6ab5b33` predates the switch and ignores the variable; the milestone baselines
        # `ced0fc2` / `98e5cd9` and the move-ordering baseline `3a2324a` DO honour it, so
        # the explicit empty mask is what keeps their full-evaluation behaviour the
        # measured baseline. A same-commit ablation A/B passes a non-empty value here so
        # ONE binary is compared with one term on vs off, nothing else differing.
        "baseline_ablate": baseline_ablate,
        "candidate_ablate": candidate_ablate,
        "candidate_effective_ablate_terms": sorted(candidate_ablate_terms),
        "baseline_effective_ablate_terms": sorted(baseline_ablate_terms),
        "flawless_modules": candidate_modules,
        # The per-engine module masks are part of the identity of the measured run: the
        # paired A/B screen runs ONE binary in two configurations (a module on for one
        # side, off for the other), and without this record the two sides of the
        # comparison are indistinguishable in the saved evidence.
        "candidate_modules": candidate_modules,
        "baseline_modules": baseline_modules,
        # The EFFECTIVE configurations the two processes enable (the record of what ran).
        "candidate_effective_modules": sorted(candidate_terms),
        "baseline_effective_modules": sorted(baseline_terms),
        "per_side_modules_applies_to": "candidate and baseline processes, per side",
        # The evaluation-weights override is pinned to identity (empty override) on
        # BOTH engine processes (see module_env_args), overriding the raw runner-level
        # provenance above: every shipped benchmark identity claims the identity
        # weights, so an inherited weight override must never reach an engine
        # unnoticed (review 2026-12-02).
        "flawless_eval_weights": "",
        "flawless_eval_weights_applies_to": (
            "pinned to identity weights (empty override) on both engine processes; "
            "the raw runner-level value is recorded as provenance only"
        ),
        "statistics": {
            "bootstrap_replicates": BOOTSTRAP_REPLICATES,
            "bootstrap_seed": bootstrap_seed,
            "cluster": "opening, retaining both color-reversed games",
            "severe_regression_rule": "fail only if the upper 95% cluster-bootstrap relative-Elo bound is below -50, or if any correctness/provenance validation fails",
        },
        "match_directory": str(out / "match"),
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    manifest_path = out / "manifest.json"
    write_json(manifest_path, manifest)

    match_out = out / "match"
    match_py = ROOT / "scripts" / "match.py"
    match_cmd = [
        sys.executable,
        str(match_py),
        "--white-cmd", engine_command(candidate),
        "--white-name", CANDIDATE_NAME,
        "--black-cmd", engine_command(baseline),
        "--black-name", BASELINE_NAME,
        "--white-artifact", str(candidate),
        "--black-artifact", str(baseline),
        "--openings", str(used_path),
        "--out", str(match_out),
        "--movetime", str(MOVETIME_MS),
        "--hash", str(HASH_MB),
        "--threads", "1",
        "--repetitions", "1",
        "--max-moves", "300",
        "--max-errors-per-side", "1",
        "--max-replays-per-game", "0",
        "--batch-id", f"relative-{args.profile}-seed-{args.seed}",
    ]
    # The module mask travels with the engine process, not with the batch: the candidate
    # and the baseline may be the SAME binary in two different configurations.
    match_cmd += module_env_args(
        identity["baseline_mode"],
        candidate_modules,
        baseline_modules,
        candidate_ablate,
        baseline_ablate,
    )
    started = time.monotonic()
    completed = subprocess.run(match_cmd, cwd=ROOT, check=False)
    elapsed = time.monotonic() - started
    games_path = match_out / "games.jsonl"
    records = load_jsonl([games_path]) if games_path.is_file() else []
    validation_errors = validate_run_records(records, [name for name, _moves in ordered])
    match_manifest_path = match_out / "meta.json"
    match_manifest = _read_match_manifest(match_manifest_path, validation_errors)
    if match_manifest.get("completion_status") != "completed":
        validation_errors.append(
            f"match manager completion_status={match_manifest.get('completion_status')!r}"
        )
    if match_manifest.get("n_games_counted") != len(openings) * 2:
        validation_errors.append(
            f"match manager counted {match_manifest.get('n_games_counted')!r} games; expected {len(openings) * 2}"
        )
    if match_manifest.get("n_engine_errors") != 0:
        validation_errors.append(f"match manager recorded {match_manifest.get('n_engine_errors')} engine errors")
    if match_manifest.get("n_unadjudicated") != 0:
        validation_errors.append(f"match manager recorded {match_manifest.get('n_unadjudicated')} unadjudicated games")
    if completed.returncode != 0:
        validation_errors.append(f"match.py exited with status {completed.returncode}")

    summary = summarize_records(records, [name for name, _moves in ordered], bootstrap_seed)
    summary["validation_errors"] = list(dict.fromkeys(summary["validation_errors"] + validation_errors))
    summary["valid"] = not summary["validation_errors"]
    summary["elapsed_seconds"] = round(elapsed, 3)
    summary["profile"] = args.profile
    summary["seed"] = args.seed
    summary["candidate_commit"] = manifest["candidate_commit"]
    summary["baseline_commit"] = manifest["baseline_commit"]
    # The baseline reference is the frozen commit the comparison is registered
    # against. In the same-commit mode it IS the candidate commit, and a reader
    # has to be able to see that without opening the manifest.
    summary["baseline_reference"] = manifest["baseline_reference"]
    summary["candidate_binary_sha256"] = manifest["candidate_binary"]["sha256"]
    summary["baseline_binary_sha256"] = manifest["baseline_binary"]["sha256"]
    # The published summary repeats the module masks and the baseline mode: a reader
    # of the comment has to be able to tell WHICH configuration was measured,
    # without opening the artifact. The ablation masks are part of that identity
    # too (2026-12-05: the single-run summary dropped them while the aggregate
    # recorded them — strict provenance means both spell the configuration).
    summary["candidate_modules"] = manifest["candidate_modules"]
    summary["baseline_modules"] = manifest["baseline_modules"]
    summary["candidate_ablate"] = manifest["candidate_ablate"]
    summary["baseline_ablate"] = manifest["baseline_ablate"]
    summary["baseline_mode"] = manifest["baseline_mode"]
    summary_path = out / "summary.json"
    write_json(summary_path, summary)

    manifest["status"] = "completed" if summary["valid"] else "invalid"
    manifest["finished_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    manifest["elapsed_seconds"] = round(elapsed, 3)
    manifest["match_exit_code"] = completed.returncode
    manifest["summary_path"] = str(summary_path)
    write_json(manifest_path, manifest)
    print_summary(summary)
    return 1 if not summary["valid"] or summary["severe_regression"] else 0


def print_summary(summary: dict) -> None:
    score = summary["score"]
    elo = summary["relative_elo"]
    print("\n=== RELATIVE ENGINE BENCHMARK ===")
    print(f"status: {summary['classification']} (valid={summary['valid']})")
    print(f"W/D/L: {summary['wdl']['W']}/{summary['wdl']['D']}/{summary['wdl']['L']} of {summary['games']}")
    print(f"score: {score['points']:.1f}/{summary['games']} = {score['percent']:.1f}%")
    print(f"relative Elo estimate (not absolute/official): {elo['display'][0]} to {elo['display'][1]} 95% CI")
    print(f"opening clusters: {summary['opening_clusters']}; method: {summary['ci_method']['name']}")
    if summary["validation_errors"]:
        print("validation errors:")
        for err in summary["validation_errors"]:
            print(f"  - {err}")
    else:
        print("Evidence limitation: this short fixed-movetime result is screening evidence only.")
    summary_path = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_path:
        with open(summary_path, "a", encoding="utf-8") as f:
            f.write("## Relative engine benchmark\n\n")
            f.write(f"- **Classification:** `{summary['classification']}` (valid `{summary['valid']}`)\n")
            f.write(f"- **W/D/L:** {summary['wdl']['W']}/{summary['wdl']['D']}/{summary['wdl']['L']} of {summary['games']}\n")
            f.write(f"- **Score:** {score['points']:.1f}/{summary['games']} = {score['percent']:.1f}%\n")
            f.write(f"- **Relative Elo model:** {elo['display'][0]} to {elo['display'][1]} (opening-clustered 95% CI; not official or absolute)\n")
            f.write(f"- **Clusters / elapsed:** {summary['opening_clusters']} openings / {summary.get('elapsed_seconds', 0):.1f}s\n")
            # The job summary has to name the configuration that was measured:
            # the baseline mode and the module mask of each side.
            f.write(
                f"- **Baseline mode:** `{summary.get('baseline_mode', 'pinned')}`; "
                f"candidate modules `{summary.get('candidate_modules', '')}`, "
                f"baseline modules `{summary.get('baseline_modules', '')}`; "
                f"candidate ablate `{summary.get('candidate_ablate') or ''}`, "
                f"baseline ablate `{summary.get('baseline_ablate') or ''}`\n"
            )
            f.write("- **Interpretation:** screening only; inconclusive is not a pass for strength improvement.\n")
            for err in summary["validation_errors"]:
                f.write(f"- **Validation error:** {err}\n")


def aggregate_runs(args: argparse.Namespace) -> int:
    root = Path(args.runs_root).resolve()
    out = Path(args.out).resolve()
    if out.exists():
        raise SystemExit(f"refusing to overwrite aggregate evidence directory: {out}")
    out.mkdir(parents=True, exist_ok=False)
    manifest_paths = sorted(root.rglob("manifest.json"))
    runs: list[tuple[dict, Path, Path]] = []
    for path in manifest_paths:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("kind") != "relative_engine_match" or manifest.get("profile") != "extended":
            continue
        match_dir = path.parent / "match"
        games_path = match_dir / "games.jsonl"
        summary_path = path.parent / "summary.json"
        runs.append((manifest, games_path, summary_path))
    validation_errors: list[str] = []
    if len(runs) != 3:
        validation_errors.append(f"expected exactly 3 extended replicate manifests, found {len(runs)}")
    if len({m.get("seed") for m, _g, _s in runs}) != len(runs):
        validation_errors.append("extended replicate seeds are not unique")
    for manifest, games_path, summary_path in runs:
        if manifest.get("status") != "completed":
            validation_errors.append(f"replicate seed {manifest.get('seed')} status is {manifest.get('status')!r}")
        if not games_path.is_file():
            validation_errors.append(f"replicate seed {manifest.get('seed')} missing games.jsonl")
        if not summary_path.is_file():
            validation_errors.append(f"replicate seed {manifest.get('seed')} missing summary.json")
        elif not json.loads(summary_path.read_text()).get("valid"):
            validation_errors.append(f"replicate seed {manifest.get('seed')} summary is invalid")
    candidate_hashes = {m.get("candidate_binary", {}).get("sha256") for m, _g, _s in runs}
    baseline_hashes = {m.get("baseline_binary", {}).get("sha256") for m, _g, _s in runs}
    candidate_commits = {m.get("candidate_commit") for m, _g, _s in runs}
    baseline_commits = {m.get("baseline_commit") for m, _g, _s in runs}
    baseline_references = {m.get("baseline_reference") for m, _g, _s in runs}
    suite_identities = {
        tuple((row.get("path"), row.get("sha256")) for row in m.get("opening_suites", []))
        for m, _g, _s in runs
    }
    if len(candidate_hashes) != 1 or len(baseline_hashes) != 1:
        validation_errors.append("replicate binaries differ; runs cannot be combined")
    if len(candidate_commits) != 1 or len(baseline_commits) != 1:
        validation_errors.append("replicate source SHAs differ; runs cannot be combined")
    if len(baseline_references) != 1:
        validation_errors.append(
            f"replicate baseline references differ ({sorted(map(str, baseline_references))}); "
            "runs cannot be combined"
        )
    # Raw spellings are display provenance only: `space,outpost` and `outpost, space`
    # are one configuration. The EFFECTIVE pair compared above decides combinability.
    ablate_masks = {m.get("flawless_ablate", "") for m, _g, _s in runs}
    # The same fact as an EFFECTIVE per-side pair (two spellings can denote one
    # configuration, so the term SETS are compared, not the raw strings). A mask that
    # cannot be parsed is a validation error, never a silent no-op.
    try:
        effective_ablate = {
            (
                tuple(sorted(effective_ablation_terms(
                    m.get("candidate_ablate", m.get("flawless_ablate", ""))
                ))),
                tuple(sorted(effective_ablation_terms(m.get("baseline_ablate", "")))),
            )
            for m, _g, _s in runs
        }
    except SystemExit as exc:
        effective_ablate = set()
        validation_errors.append(f"unparseable ablation mask in replicate manifest: {exc}")
    if len(effective_ablate) > 1:
        validation_errors.append(
            f"replicate effective ablation masks differ ({sorted(effective_ablate)}); "
            "runs cannot be combined"
        )
    baseline_ablate = {m.get("baseline_ablate", "") for m, _g, _s in runs}
    # Two records of the same fact, kept side by side: the mask the candidate
    # inherited from the runner (`flawless_modules`) and the EFFECTIVE per-side
    # masks the two engine processes were handed. Either one differing between
    # replicates makes them uncombinable.
    module_masks = {m.get("flawless_modules", "") for m, _g, _s in runs}
    if len(module_masks) != 1:
        validation_errors.append(
            f"replicate module masks differ ({sorted(module_masks)}); runs cannot be combined"
        )
    module_masks = {
        (m.get("candidate_modules", ""), m.get("baseline_modules", "")) for m, _g, _s in runs
    }
    if len(module_masks) != 1:
        validation_errors.append(
            f"replicate module masks differ ({sorted(module_masks)}); runs cannot be combined"
        )
    # A pinned-baseline replicate and a same-commit replicate measure different
    # things, so they must never be pooled into one number.
    baseline_modes = {m.get("baseline_mode", "pinned") for m, _g, _s in runs}
    if len(baseline_modes) != 1:
        validation_errors.append(
            f"replicate baseline modes differ ({sorted(baseline_modes)}); runs cannot be combined"
        )
    if len(suite_identities) != 1:
        validation_errors.append("replicate opening-suite identities differ")

    record_paths = [games for _manifest, games, _summary in runs if games.is_file()]
    records = load_jsonl(record_paths) if record_paths else []
    expected_openings = 100
    for manifest, games_path, _summary in runs:
        if games_path.is_file():
            rows = load_jsonl([games_path])
            # Reconstruct expected names from the used, seeded suite saved alongside the manifest.
            # Artifact download relocates each run directory, so resolve the saved suite relative
            # to the run's match/ directory rather than trusting the original runner's absolute path.
            used_file = games_path.parent.parent / manifest.get("opening_order_file", "openings.used.txt")
            if used_file.is_file():
                # The manifest records the digest of the opening order that was actually played.
                # Re-checking it here means a corrupted or swapped file cannot be folded into the
                # pooled result unnoticed.
                recorded_digest = manifest.get("opening_order_sha256")
                actual_digest = sha256_file(used_file)
                if not recorded_digest:
                    # A missing digest is not a pass: without it the saved opening
                    # order is folded into the pooled result unverified, so a
                    # swapped or stale file cannot be told from the played order.
                    validation_errors.append(
                        f"seed {manifest.get('seed')}: manifest lacks opening_order_sha256; "
                        "the saved opening order cannot be verified"
                    )
                elif recorded_digest != actual_digest:
                    validation_errors.append(
                        f"seed {manifest.get('seed')}: opening order digest mismatch "
                        f"(manifest {recorded_digest}, file {actual_digest})"
                    )
                try:
                    names = [name.strip() for name, _moves in load_opening_suites([used_file])]
                except ValueError as exc:
                    # A damaged file is a validation failure, not a crash of the aggregator.
                    validation_errors.append(
                        f"seed {manifest.get('seed')}: cannot read the saved opening order: {exc}"
                    )
                    continue
                validation_errors.extend(
                    f"seed {manifest.get('seed')}: {err}"
                    for err in validate_run_records(rows, names)
                )
            else:
                validation_errors.append(f"replicate seed {manifest.get('seed')} missing openings.used.txt")
    if not runs or len(records) != len(runs) * expected_openings * 2:
        validation_errors.append(
            f"combined game count {len(records)} does not equal {len(runs) * expected_openings * 2}"
        )
    bootstrap_seed = args.bootstrap_seed
    summary = summarize_records(records, None, bootstrap_seed)
    summary["validation_errors"] = list(dict.fromkeys(summary["validation_errors"] + validation_errors))
    summary["valid"] = not summary["validation_errors"]
    summary["profile"] = "extended-aggregate"
    summary["replicates"] = [
        {
            "seed": m.get("seed"),
            "elapsed_seconds": m.get("elapsed_seconds"),
            "status": m.get("status"),
            "games_path": str(games),
        }
        for m, games, _summary in runs
    ]
    summary["candidate_commit"] = next(iter(candidate_commits), None) if len(candidate_commits) == 1 else None
    summary["baseline_commit"] = next(iter(baseline_commits), None) if len(baseline_commits) == 1 else None
    summary["baseline_reference"] = (
        next(iter(baseline_references), None) if len(baseline_references) == 1 else None
    )
    summary["candidate_binary_sha256"] = next(iter(candidate_hashes), None) if len(candidate_hashes) == 1 else None
    summary["baseline_binary_sha256"] = next(iter(baseline_hashes), None) if len(baseline_hashes) == 1 else None
    summary["opening_suite_identities"] = [list(x) for x in suite_identities]
    # The pooled summary repeats the identity of what was pooled: the module mask of
    # each side and the baseline mode. A pooled number without them is unreadable.
    summary["candidate_modules"] = next(iter(module_masks))[0] if len(module_masks) == 1 else None
    # Ablation identity of the pool: serialize the UNIQUE EFFECTIVE mask in
    # canonical term order (`space,outpost` and `outpost, space` are one
    # configuration — review 2026-12-05: raw-spelling sets used to collapse to
    # None and lose the ablation identity of a valid aggregate). The raw
    # spellings are kept separately as provenance; different EFFECTIVE masks
    # are still rejected above and leave the fields None.
    summary["candidate_ablate"] = (
        ",".join(next(iter(effective_ablate))[0]) if len(effective_ablate) == 1 else None
    )
    summary["baseline_ablate"] = (
        ",".join(next(iter(effective_ablate))[1]) if len(effective_ablate) == 1 else None
    )
    summary["candidate_ablate_raw"] = sorted(ablate_masks)
    summary["baseline_ablate_raw"] = sorted(baseline_ablate)
    summary["baseline_modules"] = next(iter(module_masks))[1] if len(module_masks) == 1 else None
    summary["baseline_mode"] = next(iter(baseline_modes)) if len(baseline_modes) == 1 else None
    # The aggregate pools the replicates, so its own elapsed time is the sum of the replicate
    # runtimes; without it the summary reports a meaningless 0.0 s.
    summary["elapsed_seconds"] = round(
        sum(float(m.get("elapsed_seconds") or 0.0) for m, _g, _s in runs), 3
    )
    summary_path = out / "aggregate-summary.json"
    write_json(summary_path, summary)
    print_summary(summary)
    return 1 if not summary["valid"] or summary["severe_regression"] else 0


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="build-independent paired benchmark execution")
    run.add_argument("--profile", choices=tuple(PROFILE_OPENING_COUNTS), required=True)
    run.add_argument("--candidate", required=True, help="candidate release UCI binary")
    run.add_argument("--baseline", required=True, help="pinned baseline release UCI binary")
    run.add_argument("--opening-suite", action="append", required=True, help="committed opening file; repeatable")
    run.add_argument("--seed", type=int, required=True, help="deterministic opening-order shuffle seed")
    run.add_argument("--out", required=True, help="new evidence directory; existing directories are never overwritten")
    run.add_argument("--candidate-sha", default=None)
    run.add_argument("--baseline-sha", default=None)
    run.add_argument("--baseline-mode", choices=("pinned", "same-commit"), default="pinned",
                     help="pinned: the baseline is the frozen reference commit; "
                          "same-commit: the baseline is the CANDIDATE's own binary in a "
                          "second configuration (the paired module comparison)")
    run.add_argument("--baseline-ablate", default="",
                     help="ablation terms disabled in the BASELINE engine process; pinned explicitly on that side (default: empty)")
    run.add_argument("--candidate-ablate", default="",
                     help="ablation mask for the CANDIDATE process only (comma-separated term "
                          "names from src/ablation.rs TERMS); unknown terms are refused; the "
                          "baseline process is always pinned to the explicit empty mask")
    run.add_argument("--candidate-modules", default=None,
                     help="FLAWLESS_MODULES value handed to the CANDIDATE engine process only "
                          "(default: the runner's own FLAWLESS_MODULES)")
    run.add_argument("--baseline-modules", default=None,
                     help="FLAWLESS_MODULES value handed to the BASELINE engine process only "
                          "(default: the runner's own FLAWLESS_MODULES)")
    run.set_defaults(func=run_benchmark)
    aggregate = sub.add_parser("aggregate", help="combine three completed extended replicate artifacts")
    aggregate.add_argument("--runs-root", required=True)
    aggregate.add_argument("--out", required=True)
    aggregate.add_argument("--bootstrap-seed", type=int, required=True)
    aggregate.set_defaults(func=aggregate_runs)
    return parser


def main() -> int:
    args = make_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
