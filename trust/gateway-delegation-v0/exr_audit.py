# -*- coding: utf-8 -*-
"""Audit an *external* suite's machine-readable exercise record.

Why this exists
---------------
Our own exercise matrix (`exercise_matrix.py`) answers "did each of *our*
checks ever reach its rejecting path". This script asks the same question of
somebody else's published record, so the answer is a measurement of their file
rather than a restatement of their prose. It is deliberately narrow:

  * it reads one JSON document and looks only for per-check blocks that carry
    a `status` string and observed outcomes;
  * a block is `exercised` when its record contains both an accepting and a
    rejecting observation, `declared_unexercised` when its own status says so,
    and `undeclared_gap` when the status claims the check is implemented but
    the record contains no rejecting observation at all;
  * `undeclared_gap` is the only condition that fails the run (exit 1). A
    suite that openly marks a check unexercised is a suite that told the
    truth; it is not an error. The gap we care about is the silent one.

The second mode, `--compare-bytes A B`, exists because a determinism claim is
a byte claim. It separates three outcomes that a text diff hides: identical,
differ only in line endings (the Windows-CRLF failure mode that already cost
this repository one false green), and differ in content.

Neither mode grades a suite. Scores, if any, are somebody else's business.

Usage
-----
    python3 exr_audit.py --file fixtures/external/he-ep00-results.json
    python3 exr_audit.py --compare-bytes a.json b.json
    python3 exr_audit.py --selftest
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

STATUS_PREFIX = "implemented"
ACCEPTING = "accept"
REJECTING = "reject"
OUTCOME_KEYS = ("positive", "negativeControl", "reported",
                "fullFieldOfView", "limitedFieldOfView")


def _outcomes(node: dict) -> list[str]:
    seen = []
    for key in OUTCOME_KEYS:
        value = node.get(key)
        if isinstance(value, list) and value and all(isinstance(x, str) for x in value):
            seen.extend(value)
        elif isinstance(value, dict) and isinstance(value.get("outcome"), str):
            seen.append(value["outcome"])
    return sorted(set(seen))


def collect(document: dict) -> list[dict]:
    """Every per-check block in the document, with where it sits."""
    halves: list[dict] = []

    def walk(node, path):
        if isinstance(node, dict):
            if isinstance(node.get("status"), str):
                halves.append({
                    "path": "/".join(str(p) for p in path),
                    "status": node["status"],
                    "observed": _outcomes(node),
                })
            for key, value in node.items():
                walk(value, path + [key])
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, path + [index])

    walk(document.get("vectors", document), ["vectors"] if "vectors" in document else [])
    return halves


def classify(halves: list[dict], accepting: str = ACCEPTING, rejecting: str = REJECTING) -> dict:
    rows = []
    for h in halves:
        obs = set(h["observed"])
        if {accepting, rejecting} <= obs:
            kind = "exercised"
        elif h["status"] != STATUS_PREFIX and "unexercised" in h["status"]:
            # The record declares its own hole. That is a statement we can read
            # whatever vocabulary the block happens to use.
            kind = "declared_unexercised"
        elif obs.isdisjoint({accepting, rejecting}):
            # The record speaks a different vocabulary. Judging it against ours
            # would be an over-claim in either direction, so it is reported and
            # left out of the verdict until the caller names the terms.
            kind = "outside_vocabulary"
        elif h["status"] == STATUS_PREFIX:
            kind = "undeclared_gap"
        else:
            kind = "other"
        rows.append({**h, "kind": kind})
    kinds = ("exercised", "declared_unexercised", "undeclared_gap", "outside_vocabulary", "other")
    counts = {k: sum(1 for r in rows if r["kind"] == k) for k in kinds}
    return {"halves": rows, "counts": counts, "vocabulary": {"accepting": accepting, "rejecting": rejecting},
            "verdict": "UNDECLARED_GAP" if counts["undeclared_gap"] else "NO_UNDECLARED_GAP"}


def compare_bytes(path_a: pathlib.Path, path_b: pathlib.Path) -> dict:
    a, b = path_a.read_bytes(), path_b.read_bytes()
    result = {"a": str(path_a), "b": str(path_b),
              "a_bytes": len(a), "b_bytes": len(b),
              "a_crlf": a.count(b"\r\n"), "b_crlf": b.count(b"\r\n")}
    if a == b:
        result["verdict"] = "IDENTICAL"
    elif a.replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n"):
        result["verdict"] = "DIFFERS_ONLY_IN_LINE_ENDINGS"
    else:
        result["verdict"] = "DIFFERS_IN_CONTENT"
    return result


def selftest() -> int:
    ok = True

    def check(name, got, want):
        nonlocal ok
        if got != want:
            ok = False
            print(f"FAIL {name}: got {got!r} want {want!r}")

    doc = {"vectors": [
        {"id": "A", "sound": {"status": "implemented", "positive": ["reject"], "negativeControl": ["accept"]},
         "narrow": {"status": "implemented-unexercised", "positive": ["accept"], "negativeControl": ["accept"]}},
        {"id": "B", "half": {"status": "implemented", "positive": ["accept"], "negativeControl": ["accept"]}},
        {"id": "C", "v4": {"status": "implemented", "fullFieldOfView": {"outcome": "established"},
                          "limitedFieldOfView": {"outcome": "failed"}}},
    ]}
    got = classify(collect(doc))
    check("halves", len(got["halves"]), 4)
    check("exercised", got["counts"]["exercised"], 1)      # A.sound
    check("declared", got["counts"]["declared_unexercised"], 1)
    check("gap", got["counts"]["undeclared_gap"], 1)       # B.half claims implemented, never rejects
    check("outside vocab", got["counts"]["outside_vocabulary"], 1)  # C.v4 speaks established/failed
    check("verdict", got["verdict"], "UNDECLARED_GAP")

    got3 = classify(collect(doc), accepting="established", rejecting="failed")
    check("named vocab exercised", got3["counts"]["exercised"], 1)      # C.v4 only
    check("named vocab outside", got3["counts"]["outside_vocabulary"], 2)  # A.sound and B.half
    check("named vocab declar", got3["counts"]["declared_unexercised"], 1)
    check("named vocab gap", got3["counts"]["undeclared_gap"], 0)

    # a suite that declares its holes must pass
    clean = {"vectors": [doc["vectors"][0]]}
    got2 = classify(collect(clean))
    check("clean verdict", got2["verdict"], "NO_UNDECLARED_GAP")

    # byte comparison: the three outcomes must not collapse into one
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        pc = pathlib.Path(d, "lf.txt")
        pcr = pathlib.Path(d, "crlf.txt")
        pd = pathlib.Path(d, "diff.txt")
        pc.write_bytes(b"a\nb\n")
        pcr.write_bytes(b"a\r\nb\r\n")
        pd.write_bytes(b"a\nc\n")
        check("identical", compare_bytes(pc, pc)["verdict"], "IDENTICAL")
        check("line-endings", compare_bytes(pc, pcr)["verdict"], "DIFFERS_ONLY_IN_LINE_ENDINGS")
        check("content", compare_bytes(pc, pd)["verdict"], "DIFFERS_IN_CONTENT")

    print("selftest", "PASS" if ok else "FAIL")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--file")
    ap.add_argument("--out", default="external-suite-audit.json")
    ap.add_argument("--compare-bytes", nargs=2)
    ap.add_argument("--accepting", default=ACCEPTING)
    ap.add_argument("--rejecting", default=REJECTING)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)

    if args.selftest:
        return selftest()
    if args.compare_bytes:
        r = compare_bytes(pathlib.Path(args.compare_bytes[0]), pathlib.Path(args.compare_bytes[1]))
        print(json.dumps(r, indent=2))
        return 0 if r["verdict"] == "IDENTICAL" else 1
    if not args.file:
        ap.error("one of --file, --compare-bytes, --selftest is required")

    document = json.loads(pathlib.Path(args.file).read_text(encoding="utf-8"))
    result = classify(collect(document), accepting=args.accepting, rejecting=args.rejecting)
    result["source"] = pathlib.Path(args.file).as_posix()  # platform-stable in the committed report
    result["note"] = ("Audits an external record for silent exercise gaps. Openly declared "
                      "unexercised checks do not fail this run; silently unexercised ones do.")
    # newline='\n' explicitly: a report whose bytes change with the platform is a
    # report whose determinism claim is false on that platform.
    with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(f"{result['verdict']}: {result['counts']} -> {args.out}")
    return 1 if result["verdict"] == "UNDECLARED_GAP" else 0


if __name__ == "__main__":
    raise SystemExit(main())
