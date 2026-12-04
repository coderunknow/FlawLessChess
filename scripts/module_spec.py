"""Dependency-free module-mask vocabulary and effective-configuration parser.

Shared by ``scripts/relative_benchmark.py`` (which imports ``chess``) and by the
``relative-benchmark`` request job (which runs plain ``python3``), so it must import nothing
outside the standard library.
"""
from __future__ import annotations

# The opt-in module vocabulary (src/ablation.rs MODULE_TERMS). Keep in sync with the engine.
MODULE_VOCABULARY = (
    "pawn_structure", "fortress", "progress", "htn", "king_safety", "king_danger", "king_attack",
)

# The ablation vocabulary (src/ablation.rs TERMS). Keep in sync with the engine. The ENGINE
# ignores unknown names in FLAWLESS_ABLATE (a typo can never silently disable a different
# term); the HARNESS fails closed instead, so a typo can never silently run the full engine
# and record it as an ablation.
ABLATION_VOCABULARY = (
    "space", "counter_move", "outpost", "pawn_structure", "fortress", "progress", "htn",
    "king_safety", "king_danger", "king_attack", "continuation_history", "capture_history",
    "history_lmr",
)


def effective_ablation_terms(spec: str | None) -> frozenset[str]:
    """The ablation terms a ``FLAWLESS_ABLATE`` / ``--candidate-ablate`` value disables.

    Mirrors the engine's parser (trim, empty tokens ignored) but fails closed on any
    unknown term: the engine would ignore the typo and run the full evaluation while the
    manifest claimed an ablation. Comparison and pooling are made on this effective set.
    """
    text = (spec or "").strip()
    if text == "":
        return frozenset()
    terms: set[str] = set()
    for raw in text.split(","):
        name = raw.strip()
        if not name:
            continue
        if name not in ABLATION_VOCABULARY:
            raise SystemExit(f"unknown ablation term {name!r} in ablation spec {spec!r}")
        terms.add(name)
    return frozenset(terms)


def effective_module_terms(spec: str | None) -> frozenset[str]:
    """The module terms an engine process ACTUALLY enables for a ``FLAWLESS_MODULES`` value.

    Two spellings can denote one configuration (``all`` and its explicit expansion, or a
    list with stray separators). Comparing raw strings can therefore call two identical
    configurations different, and an unknown name, which the engine silently ignores, can
    make two different manifests look the same. This mirrors the engine's parser (trim;
    ``all`` expands to the whole vocabulary; empty tokens are ignored) and fails closed on
    any unknown term, so the comparison is made on the effective set.
    """
    text = (spec or "").strip()
    if text == "":
        return frozenset()
    if text == "all":
        return frozenset(MODULE_VOCABULARY)
    terms: set[str] = set()
    for raw in text.split(","):
        name = raw.strip()
        if not name:
            continue
        if name not in MODULE_VOCABULARY:
            raise SystemExit(f"unknown module term {name!r} in module spec {spec!r}")
        terms.add(name)
    return frozenset(terms)
