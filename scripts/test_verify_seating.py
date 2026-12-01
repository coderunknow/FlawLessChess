#!/usr/bin/env python3
"""Regression checks for the seating audit in verify_evidence.py.

The estimator decides which side is the focus engine from each record's
`white`/`black` fields. Every other gate check - identity hashes, the merged
digest, legal-move replay, provenance and merge identity - is blind to those
two fields, so a games.jsonl whose seating was inverted (an AB/BA label swapped,
or an anchor-vs-anchor control with its engines exchanged) would pass all of
them while silently inverting the score that feeds the absolute rating.
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import verify_evidence as ve  # noqa: E402


def games(white: str, black: str, pair: str | None = "AB", count: int = 4) -> list:
    out = []
    for k in range(count):
        record = {"counted": True, "white": white, "black": black,
                  "result": "1-0", "schedule_index": k}
        if pair is not None:
            record["color_pair"] = pair
        out.append(record)
    return out


def expect_error(label: str, fn, needle: str) -> None:
    try:
        fn()
    except ve.EvidenceError as exc:
        if needle not in str(exc):
            raise AssertionError(f"{label}: {exc!r} lacks {needle!r}") from exc
        print("PASS", label)
    else:
        raise AssertionError(label + " should have been rejected")


def check(condition: bool, label: str) -> None:
    if not condition:
        raise AssertionError(label)
    print("PASS", label)


def main() -> int:
    # A batch set: AB seats the focus white, BA seats it black.
    report = ve.verify_seating("batch", games("flawless", "anchor", "AB")
                               + games("anchor", "flawless", "BA"),
                               "flawless", "anchor")
    check(report["color_pairs"]["AB"] == ("flawless", "anchor")
          and report["color_pairs"]["BA"] == ("anchor", "flawless"),
          "registered AB/BA seating is accepted")

    expect_error("an inverted AB seating is rejected",
                 lambda: ve.verify_seating("batch", games("anchor", "flawless", "AB"),
                                           "flawless", "anchor"),
                 "the registered schedule seats 'flawless' / 'anchor'")
    expect_error("an inverted BA seating is rejected",
                 lambda: ve.verify_seating("batch", games("flawless", "anchor", "BA"),
                                           "flawless", "anchor"),
                 "the registered schedule seats")
    expect_error("two different seatings inside one colour pair are rejected",
                 lambda: ve.verify_seating(
                     "batch", games("flawless", "anchor", "AB")
                     + games("anchor", "flawless", "AB"), "flawless", "anchor"),
                 "more than one seating")
    expect_error("a third engine appearing in a seat is rejected",
                 lambda: ve.verify_seating("batch", games("flawless", "other", "AB"),
                                           "flawless", "anchor"),
                 "the registered schedule seats")
    expect_error("an unknown colour-pair label is rejected",
                 lambda: ve.verify_seating("batch", games("flawless", "anchor", "XY"),
                                           "flawless", "anchor"),
                 "unexpected colour_pair")
    expect_error("a set with no counted records fails closed",
                 lambda: ve.verify_seating(
                     "batch", [dict(g, counted=False) for g in games("a", "b", "AB")],
                     "a", "b"),
                 "no counted records")

    # Anchor-vs-anchor control: no AB/BA labels, both orders must occur.
    check(ve.verify_seating("ctl", games("topple-0.1.1", "topple-0.2.1", None)
                            + games("topple-0.2.1", "topple-0.1.1", None),
                            "topple-0.1.1", "topple-0.2.1",
                            color_pair_field=False)["color_pairs"]["AB+BA"]
          == [["topple-0.1.1", "topple-0.2.1"], ["topple-0.2.1", "topple-0.1.1"]],
          "colour-balanced anchor-vs-anchor control is accepted")
    expect_error("an anchor-vs-anchor control played with one fixed seating is rejected",
                 lambda: ve.verify_seating("ctl", games("topple-0.1.1", "topple-0.2.1", None),
                                           "topple-0.1.1", "topple-0.2.1",
                                           color_pair_field=False),
                 "colour-balanced")
    expect_error("an anchor-vs-anchor control naming an unregistered engine is rejected",
                 lambda: ve.verify_seating("ctl", games("topple-0.1.1", "other", None)
                                           + games("other", "topple-0.1.1", None),
                                           "topple-0.1.1", "topple-0.2.1",
                                           color_pair_field=False),
                 "not the registered")

    # Self-match control: one engine on both sides of every game.
    check(ve.verify_seating("self", games("flawless", "flawless", None),
                            "flawless", "flawless",
                            color_pair_field=False)["color_pairs"]["AB+BA"]
          == [["flawless", "flawless"]],
          "self-match control with one engine on both sides is accepted")

    # End to end through the gate: the committed canonical evidence must satisfy
    # the seating audit, and a single re-labelled record must break it.
    committed = os.path.join(HERE, os.pardir, "benches", "evidence", "batchA",
                             "topple-0.1.1", "games.jsonl")
    if os.path.exists(committed):
        rows = [json.loads(line) for line in open(committed, encoding="utf-8")
                if line.strip()]
        ve.verify_seating("committed", rows, "flawless", "topple-0.1.1")
        print("PASS committed canonical evidence satisfies the seating audit")
        target = next(i for i, r in enumerate(rows)
                      if r.get("counted") and r.get("color_pair") == "AB")
        tampered = [dict(r) for r in rows]
        tampered[target]["white"], tampered[target]["black"] = (
            tampered[target]["black"], tampered[target]["white"])
        expect_error("one re-labelled committed record breaks the seating audit",
                     lambda: ve.verify_seating("committed", tampered,
                                               "flawless", "topple-0.1.1"),
                     "more than one seating")

    print("\nall verify_seating checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
