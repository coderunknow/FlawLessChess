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

# The modules enabled when `FLAWLESS_MODULES` is unset/blank (src/ablation.rs
# DEFAULT_MODULES). Keep in sync with the engine: since the 2026-12-06 evidence-driven
# upgrade the shipped default enables `king_attack`; every other module term stays
# opt-in. An empty spec selects THIS set — it no longer means "no modules".
DEFAULT_MODULE_TERMS = frozenset({"king_attack"})

# The ablation vocabulary (src/ablation.rs TERMS). Keep in sync with the engine. The ENGINE
# ignores unknown names in FLAWLESS_ABLATE (a typo can never silently disable a different
# term); the HARNESS fails closed instead, so a typo can never silently run the full engine
# and record it as an ablation.
ABLATION_VOCABULARY = (
    "space", "counter_move", "outpost", "pawn_structure", "fortress", "progress", "htn",
    "king_safety", "king_danger", "king_attack", "continuation_history", "capture_history",
    "internal_iterative_reduction",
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
    any unknown term, so the comparison is made on the effective set. An unset/blank spec
    selects the engine's shipped default, `DEFAULT_MODULES` (mirrored by
    ``DEFAULT_MODULE_TERMS``) — not the empty set.
    """
    text = (spec or "").strip()
    if text == "":
        return DEFAULT_MODULE_TERMS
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


def effective_configuration(
    modules_spec: str | None, ablate_spec: str | None
) -> tuple[frozenset[str], frozenset[str]]:
    """The two effective sets that ARE a running configuration (review 2026-12-05).

    * **enabled module terms** — the enabled modules minus the ablated terms: a
      term a side both enables and ablates is inactive (the engine's
      ``module_active`` is *enable and not ablate*).
    * **non-module ablations** — the ablated terms OUTSIDE the full
      ``MODULE_VOCABULARY``: the default-on behaviour a side switches off.
      An ablation of a module term whose module is not enabled changes nothing
      (that module is off either way), so it belongs to neither set. Since
      ``DEFAULT_MODULES`` enables ``king_attack``, ablating it IS an effective
      difference from the shipped default (2026-12-07 harness sync); ablating
      an opt-in module that the side did not enable remains a no-op.

    Two configurations run the same evaluation exactly when BOTH sets agree; the
    same-commit A/B guard refuses such a pair. Comparison is on these effective
    sets, never on the raw spellings (``all`` vs its expansion, stray separators,
    or a no-op ablation must not look like a difference).
    """
    mod = effective_module_terms(modules_spec)
    abl = effective_ablation_terms(ablate_spec)
    enabled = mod - abl
    nonmodule = abl - frozenset(MODULE_VOCABULARY)
    return enabled, nonmodule
