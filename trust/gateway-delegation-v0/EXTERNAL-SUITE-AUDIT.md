# Auditing somebody else's exercise record

`exr_audit.py` asks one question of a **foreign** suite: for each check whose record
it publishes, has the rejecting outcome ever been observed? It is the mirror of our
own `exercise_matrix.py`. The point of running it on somebody else is that the
answer then comes from their file instead of our prose.

The first subject is `draft-he-agentproto-verifier-evidence-00`, whose own thesis
is that "a vector's existence is not its execution" (Appendix A, §9). If that
thesis is right, the same test should apply to its author's own record. It does.

## What was fetched, and from where

| Item | Value |
|---|---|
| Draft | `https://www.ietf.org/archive/id/draft-he-agentproto-verifier-evidence-00.txt` (48,833 B) |
| Implementation | `https://github.com/Silentpartnercoding/minority-prophet`, commit `b4ee46924ebe8fd0bee38b4986a01229e859764b` (the commit the draft itself pins) |
| Record audited | `research/verifier-evidence/results.json`, 4,537 B, `sha256 fb774f9de8c881ca…`; copied verbatim to `fixtures/external/he-ep00-results.json` |
| Test suite | `tests/test_verifier_evidence.py` |

## What a stranger gets, replayed

| Run | Result |
|---|---|
| `python -m pytest tests/test_verifier_evidence.py -q` after extracting the whole tree | **28 passed** |
| Same test file, with only `research/verifier-evidence/` extracted | **1 failed + 4 errors**: `run_vectors.py` reads `research/knowledge-ledger/experiments/KL-005/probe/first-gate.json`, which sits outside the sub-directory the draft points at. The suite is green; a reader who follows the pointer to the sub-directory alone is not. |
| `python research/verifier-evidence/run_vectors.py` then compare with the committed file | text-identical; on Windows the bytes are **4,697 B with 160 CRLF** against the committed **4,537 B with 0 CRLF** — `DIFFERS_ONLY_IN_LINE_ENDINGS`. The "rerunning must produce a byte-identical file" claim therefore holds on LF platforms, not on Windows. This repository lost one CI green to exactly this failure mode; the note is a shared lesson, not a complaint. |

## Their own EXR-1 arithmetic

`python3 exr_audit.py --file fixtures/external/he-ep00-results.json`

| Half | Status it declares | Observed outcomes | Classification |
|---|---|---|---|
| `V1/narrow` | `implemented-unexercised` | accept, accept | declared unexercised |
| `V1/sound` | `implemented` | accept, reject | exercised |
| `V2/constant` | `implemented-unexercised` | accept, accept (999, 999) | declared unexercised |
| `V2/counting` | `implemented` | reject, accept (0, 5) | exercised |

Verdict `NO_UNDECLARED_GAP`: 2 exercised, 2 declared unexercised, 0 silent gaps.
That is the honest reading — the document marks its own holes in the record rather
than in the prose — and it is also the number to hold against ours:

| | Theirs | Ours |
|---|---|---|
| Check halves in the published record | 4 | 10 |
| Halves whose rejecting path was observed | 2 | 10 |
| Halves declared unexercised | 2 | 0 |
| Halves silently unexercised | 0 | 0 |
| Rows behind that record | 28 cases over 4 halves | 122 rows (`exercise-matrix.json`) |

Two caveats, stated rather than buried. Their draft calls the set illustrative and
"not a conformance suite", so 2-of-4 is not a defect in their intent; and their two
unexercised halves are the *narrow* half of a deliberately mismatched pair, i.e. the
check that is supposed to fail to distinguish. Ours is a conformance corpus that
claims completeness, which is why 0-of-10 is the right number for us and 2-of-4 is
not the right number for them. What travels is the instrument, not the score.

## What this does not establish

- No ranking. This file grades nothing; the ten-dimension comparison lives elsewhere.
- No third-party status. The run was performed by the same operator who writes
  these claims, so it is a **first-party dry run** on a foreign artifact — not an
  unrelated outsider, and not evidence for our own S9/D5 rows.
- No claim about the draft's correctness. Only about what its public record shows
  and what a stranger can replay.

## Re-running

```
python3 exr_audit.py --selftest
python3 exr_audit.py --file fixtures/external/he-ep00-results.json
python3 exr_audit.py --compare-bytes fixtures/external/he-ep00-results.json <your-rerun.json>
```

Exit 1 only on `UNDECLARED_GAP` — a status of `implemented` with no rejecting
observation anywhere in its record. Blocks whose vocabulary is neither ours nor the
one named with `--accepting/--rejecting` are reported as `outside_vocabulary` and
left out of the verdict, because scoring them against terms they never used would
be an over-claim in both directions.
