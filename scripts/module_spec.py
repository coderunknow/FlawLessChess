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
