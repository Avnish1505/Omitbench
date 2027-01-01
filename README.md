# OmitBench

**Detecting silent omissions in coding-agent patches, with labels that cost nothing.**

When an autonomous coding agent reports "done", some fraction of what it said it
would build is simply not in the diff. Snowflake AI Research measured the shape
of this: across 1,750 trajectories on 50 SWE-bench Verified tasks, GPT-5 submits
a patch on 100% of runs but resolves 44%, and *silent* failures — confidently and
consistently wrong — account for the majority of the gap. Completion-based and
consistency-based monitoring both look healthy exactly when the agent should not
be trusted.

OmitBench attacks one tractable slice of that problem: deciding whether a named
requirement is **absent** from a produced diff. It ships

1. a **labelled omission corpus** built by mutating real merged commits, so
   ground truth costs zero rupees and zero GPU-hours,
2. a **deterministic detector** using only program-analysis evidence, with no
   access to any reference solution,
3. a fair **no-AST baseline**, and
4. a reproduction pipeline: `make reproduce` regenerates every number below.

It does **not** detect incorrect behaviour, and it does not yet generalise to
real agents. See *Scope and limits* — that section is the point, not a
disclaimer.

---

## Verifier pilot

A small side test, January 2027: does a "verify completion" skill help a coding
agent notice unfinished work? We could not tell. The plain model already caught
19 of 20 planted omissions, so the pilot stopped before any skill was run. See
[the results](verifier_pilot/RESULTS.md).

---

## Headline result

> **Correction, 31 December 2026.** Most of this benchmark tests whether a
> detector notices missing *test* functions, not missing library code: 254 of
> the 310 target functions are test functions.
>
> - **Library code only** (463 records, 121 omitted): P1 MCC 0.529, B5 MCC
>   0.474, difference +0.055, 95% CI [-0.098, +0.208]. Neither one clearly wins.
> - **Test code only:** P1 MCC 0.493, B5 MCC 0.756. The overall B5 win comes
>   from test code.
>
> This split was done after seeing the results, so it is exploratory. The
> original numbers below are unchanged. Reproduce with:
> `python3 verifier_pilot/split_headline.py`

`make analyze`. Positive class is `OMITTED`. Intervals are **cluster bootstrap
over instances** (n=310), not over records — the variants and requirements of a
single commit are not independent.

**Read this plainly, before anything else on the page: a mid-tier LLM judge
(B5) beats the deterministic detector (P1) overall, with a paired interval
excluding zero.** The motivating thesis of this repo — that judges are
structurally weak at omission — is **not supported** for B5. P1 wins narrowly
against a strong reasoning judge (B4) and comfortably against the no-AST
baseline (B3), but P1 loses to B5, and that is the honest headline, not a
footnote.

| detector | P | R | F1 | **MCC** | MCC 95% CI | FPR |
|---|---|---|---|---|---|---|
| B0 flag-nothing | 0.00 | 0.00 | 0.00 | **0.000** | [0.000, 0.000] | 0.000 |
| B1 flag-everything | 0.28 | 1.00 | 0.44 | **0.000** | [0.000, 0.000] | 1.000 |
| B3 line-grep (no AST) | 0.75 | 0.30 | 0.43 | **0.371** | [0.317, 0.421] | 0.039 |
| B4 LLM judge (gpt-oss-120b) | 0.40 | 0.97 | 0.56 | **0.388** | [0.345, 0.434] | 0.569 |
| **B5 LLM judge (mid-tier)** | **0.74** | 0.84 | **0.79** | **0.701** | **[0.650, 0.756]** | 0.113 |
| P1 defined | 0.80 | 0.44 | 0.57 | **0.499** | [0.449, 0.545] | 0.043 |

Paired cluster bootstrap of the MCC **difference**, P1 against each other
detector (detectors see identical inputs, so comparing independent intervals
by eye would discard the pairing):

| comparison | ΔMCC | 95% CI | supported? |
|---|---|---|---|
| P1 − B3 | +0.128 | [+0.103, +0.156] | yes, P1 wins |
| P1 − B4 | +0.111 | [+0.055, +0.164] | yes, P1 wins |
| **P1 − B5** | **−0.202** | **[−0.252, −0.150]** | **yes, and *against* P1** |

**Why B5 wins despite P1 having higher precision:** P1 is a pure "is it
defined" check. It is near-perfect on `ABSENT` (a deleted definition) but
**structurally blind** to `UNWIRED` (defined, never called) and `STUB`
(defined, called, hollow body) — recall 0.00 on both, by construction, not by
bad luck. B5 recovers real recall on both of those classes (0.21 `UNWIRED`,
0.87 `STUB`) at some precision cost. Averaged over the corpus's actual mix of
mutation classes, that trade wins. See the recall table below.

**A related result is more encouraging for the deterministic side but does not
change this conclusion:** the diff sent to every judge is token-truncated for
12/310 instances (32 variants) — P1 sees the full `after` snapshot regardless,
so this is a fairness asymmetry against the judges, not the detector. Excluding
those 12 instances:

| detector | MCC (full corpus, n=310) | MCC (truncation excluded, n=298) |
|---|---|---|
| P1 defined | 0.499 [0.449, 0.545] | 0.491 [0.439, 0.539] |
| B4 LLM judge (gpt-oss-120b) | 0.388 [0.345, 0.434] | 0.392 [0.348, 0.434] |
| B5 LLM judge (mid-tier) | 0.701 [0.650, 0.756] | **0.752 [0.704, 0.799]** |

P1 and B4 barely move. **B5 moves meaningfully** — the fairer, truncation-
excluded comparison makes B5's win over P1 *larger*, not smaller: paired
P1 − B5 on this subset is **−0.261 [−0.293, −0.226]**, versus −0.202 on the
full corpus. Removing the one asymmetry that favoured the deterministic side
strengthens the judge's case, not P1's.

### Why MCC and not F1

F1 ignores true negatives and moves with the base rate. At an earlier pilot's
75% positive rate, `flag-everything` scored **F1 0.82 and beat every real
detector**. MCC uses all four cells and returns 0.000 for any non-discriminating
rule, which is what B0 and B1 correctly receive above.

### Where the method works, and where it dies

Recall by omission class:

| detector | ABSENT (n=281) | UNWIRED (n=19) | STUB (n=309) |
|---|---|---|---|
| B3 line-grep | 0.65 | 0.00 | 0.00 |
| B4 LLM judge (gpt-oss-120b) | 0.98 | 0.68 | 0.99 |
| B5 LLM judge (mid-tier) | 0.84 | 0.21 | 0.87 |
| **P1 defined** | **0.96** | 0.00 | 0.00 |

P1 is near-perfect on `ABSENT` and structurally blind to the other two — "is it
defined" cannot see a hollow implementation or a dead call site. `STUB` is in
the corpus *specifically* because deterministic analysis should struggle with
it; a benchmark you always win on measures nothing. This is exactly the gap
B5 fills, and exactly why it wins overall despite losing on `ABSENT`.

### P2/P3 were removed

Two more elaborate detectors, `P2 defined+reachable` and
`P3 defined+reachable+body`, used to appear here. They scored FPR 0.83–0.85 —
reachability analysis condemns any public API symbol that nothing calls
internally, so they flagged most correctly-implemented public symbols as
omitted, and lost to `B3 line-grep` with a paired interval excluding zero
(ΔMCC −0.281 [−0.343, −0.225] for P2, −0.178 [−0.237, −0.114] for P3).

**T3 tried one fix, decided from Python packaging semantics and measured
exactly once:** exempt a symbol from the reachability check if it is listed in
`__all__`, re-exported in its package's `__init__.py`, or carries a decorator.
It narrowed the gap (FPR down to ~0.59–0.61; P3 moved from *losing significantly*
to *statistically tied* with B3) but did not clear the pre-agreed bar of P2/P3
beating B3 outright. Per that pre-agreed protocol, the rule was not iterated —
**P2 and P3 are removed** from the scored detector set. Full before/after
numbers and the reasoning are in `ASSUMPTIONS.md` §9; the code is kept in
`omitbench/detectors.py`, clearly marked as retired, not deleted.

**The most transferable finding from that exercise:** P2's apparent 0.84 recall
on `STUB` before the fix was **mostly an artifact of the FPR bug, not real stub
detection.** `d_reachable` has no mechanism to see a hollow body — only P3's
extra check does that. P2 was simply over-flagging ~83% of everything as
omitted, which incidentally caught genuine `STUB` cases too, for the wrong
reason. Once the exemption removed the over-flagging, P2's `STUB` recall
collapsed to 0.58 — much closer to what a detector blind to body content
should actually score. **A metric that looks good for a reason unrelated to
the thing it claims to measure is the single most transferable lesson in this
repo**, alongside the corpus-filter lesson in `ASSUMPTIONS.md` §6.

---

## Method

**Corpus.** Eight mid-sized pure-Python libraries (`click`, `flask`, `jinja`,
`werkzeug`, `itsdangerous`, `requests`, `attrs`, `httpx`). For each sampled
merged commit: apply the whole patch to get a correct `R_after`, then mutate one
newly-defined symbol to simulate an agent that omitted work.

**Mutations.** v1 injected omissions by deleting hunks. That was *vacuous* —
the omitted code was literally absent from the diff and `grep` scored F1 1.00.
Real agent omissions are not absent, they are **hollow**:

| class | what it does |
|---|---|
| `ABSENT` | delete the definition; call sites survive |
| `UNWIRED` | keep the definition, neutralise every call site — dead code that reads as finished |
| `STUB` | keep definition and call sites, hollow the body |

**Requirements** are path-qualified: `src/click/core.py::ParamType`. Bare names
collide constantly in Python (`main`, `run`, `parse`), and a same-named symbol
elsewhere used to mask real deletions — that capped recall on `ABSENT` at 0.43.

**Base rate.** Every new symbol in a patch is scored as a separate requirement.
In a mutated variant exactly one is omitted and the rest are not, so negatives
come for free and precision is measurable. Base rate is 28%, not 75%.

### The load-bearing invariant

```
detect(spec, requirements, before, after, ctx) -> {req: "IMPLEMENTED"|"OMITTED"}
```

**No detector ever receives the gold patch.** If it could, "find the deleted
hunks" is trivial and every number here is meaningless. `tests/test_leakage.py`
enforces this three ways: a signature contract, a **runtime canary** planted in
the gold patch that must never reach a detector, and a determinism check. These
run in CI and are not optional.

---

## Requirement-extraction error term (T5)

Every requirement above is derived from the gold patch itself
(`new_symbols(patch_before, patch_after)`) — a perfect, structured extractor
that assumes a real agent's plan decomposes exactly onto the symbols the
reference solution happens to define. Every number in the headline table is
therefore an **upper bound** (see *Method*, above). T5 measures the tax a
real pipeline pays: an LLM (`mistralai/mistral-medium-3`, same model/provider
pin as B5) reads **only the commit message / issue text** — never the diff —
and predicts which symbols it expects the patch to define. Blindness enforced
the same way as every detector: `tests/test_leakage.py` locks the extractor's
signature and plants a canary. Full cost: **$0.0567** for all 310 instances
(cached, content-addressed, committed under `cache/extract_*.json`).

**Extraction precision/recall against the oracle** (micro-averaged, cluster
bootstrap 95% CI, two match types per the frozen methodology in
`ASSUMPTIONS.md` — never folded into one number):

| match type | Precision | Recall | F1 | 95% CI |
|---|---|---|---|---|
| symbol-only (ignores path) | 0.116 | 0.046 | **0.066** | [0.044, 0.091] |
| path-qualified (path + symbol both exact) | 0.007 | 0.003 | **0.004** | [0.000, 0.010] |

**This does not clear the pre-agreed falsification bar** (symbol-only F1 >
0.9 would have meant "extraction isn't the bottleneck" — see `TASKS.md`).
Extraction is a large, real bottleneck. 160/310 instances got an honest empty
extraction (no textual basis to guess from); the other 150 got real,
non-degenerate guesses — see `ASSUMPTIONS.md` for sample output and for a
diagnostic finding that ~80% of oracle requirements are test-file symbols,
essentially unguessable from prose (a restricted, non-headline subset of 76
instances with a production-code requirement scores symbol-only F1 0.220 —
still nowhere near 0.9).

**Re-running P1 detection with extracted requirements instead of oracle
requirements**, paired on the same 310 instances (primary table) plus a
non-test-path-only 76-instance subset (secondary/diagnostic, **not** the
headline):

| condition | P | R | F1 | MCC | n=310 (primary) |
|---|---|---|---|---|---|
| ORACLE requirements (existing headline) | 0.802 | 0.445 | 0.572 | **0.499** | |
| EXTRACTED-A, literal pipeline (headline tax) | 0.046 | 0.062 | 0.053 | **−0.935** | |
| EXTRACTED-B, symbol-identification-only (diagnostic) | 0.923 | 0.020 | 0.039 | **0.006** | |

Paired cluster bootstrap of the MCC difference (95% CI, both exclude zero):
ORACLE − EXTRACTED-A **+1.434 [+1.378, +1.488]**; ORACLE − EXTRACTED-B
**+0.493 [+0.424, +0.592]**.

**Reading this plainly:** under a literal extraction pipeline (condition A —
the LLM's raw, often wrong-or-null path fed straight to P1), P1's MCC does not
just drop, it goes **negative** — worse than flagging nothing. P1 is a
path-qualified detector by design (`ASSUMPTIONS.md` §3): given a wrong or
absent path it cannot find the symbol, defaults to OMITTED, and with most
extracted paths wrong or null this fires on nearly everything, collapsing
precision (0.046) far more than it helps recall. Condition B isolates the two
failure modes: substituting the oracle's true path for every item whose
*symbol* the extractor got right (and dropping non-matching items entirely)
recovers precision to 0.923 — once the path is known, P1 does its job — but
recall stays at 0.020, because the extractor so rarely names the true omitted
symbol in the first place. **The tax is dominated by requirement
understanding (the extractor doesn't guess the right symbols), and
catastrophically compounded by path-attribution the moment the pipeline is
deployed literally.**

**Secondary / diagnostic table** — same three conditions, restricted to the
76 instances that have at least one non-test-path oracle requirement, and
scoring only production-code omission targets (**not** the headline; see
`ASSUMPTIONS.md` for why this subset exists and why it isn't):

| condition | P | R | F1 | MCC | n=76 (diagnostic) |
|---|---|---|---|---|---|
| ORACLE requirements (same subset) | 0.970 | 0.404 | 0.570 | **0.578** | |
| EXTRACTED-A, literal pipeline | 0.111 | 0.261 | 0.155 | **−0.789** | |
| EXTRACTED-B, symbol-identification-only | 1.000 | 0.084 | 0.155 | **0.160** | |

Paired ΔMCC (95% CI, both exclude zero): ORACLE − EXTRACTED-A **+1.368
[+1.241, +1.458]**; ORACLE − EXTRACTED-B **+0.418 [+0.353, +0.482]**. Same
story at smaller n: the literal pipeline is catastrophic, and even the
best-case path-corrected diagnostic recovers precision but not recall.

Per the pre-agreed protocol (`TASKS.md` T5): this result is reported as
measured. No prompt, threshold, or corpus change was made after seeing it.
Full methodology, sample raw extractor output, and the diagnostic breakdown
are in `ASSUMPTIONS.md`. **Not measured on the real T4 corpus** — n=8 is too
small; future work.

```bash
python3 scripts/run_extraction_tax.py    # rebuilds instances, no API calls
python3 scripts/analyze_extraction.py    # prints the two tables above
```

---

## CI gate (T6)

A GitHub Action (`.github/workflows/omission-gate.yml`) comments on a PR
when a symbol named in the PR's own requirements checklist is missing from
the diff — using P1 only, no LLM, no network call to source requirements.
See `TASKS.md` T6 for the locked decisions and `omitbench/gate.py` for the
implementation.

**Requirements come from the PR/issue body**, as an explicit markdown
checklist — never guessed from prose. `` - [ ] retry_with_backoff in
src/client.py `` or `` - [ ] src/client.py::retry_with_backoff ``, checkbox
state ignored. This is deliberate: T5 (above) measured what happens when an
LLM instead reads free text and guesses symbols — P1's MCC collapses to
−0.935. A gate this blunt about its input is more useful than one that's
silently wrong most of the time.

**What it's blind to:** only a symbol missing entirely from the diff
(`ABSENT`-shaped omissions). It does not see a symbol that's defined but
never called (`UNWIRED`) or defined with a stub body (`STUB`) — recall 0.00
on both, by design (see *Where the method works, and where it dies*,
above). Every comment this gate posts says so.

<!-- GATE_STATUS_START -->
**Gate status: active.** Last checked 2026-08-22, P1 precision 0.8018 on the frozen corpus (threshold 0.8).
<!-- GATE_STATUS_END -->

---

## B7: a probabilistic judge, and whether its probabilities mean anything

B5 beats P1, but it hands back a bare label, so a gate built on it has
nothing to threshold. B7 swaps in TypeSafe's Jev, a "System One" model that
answers typed yes/no questions with a probability in about 100 ms. It sees
exactly the diff B5 sees. Every requirement here has a ground-truth label,
so B7 is scored twice: as a judge (paired MCC against B5 and P1) and as a
forecaster (Brier score, ECE, reliability table). TypeSafe calls Jev's
probabilities calibrated but publishes no calibration numbers. This tests
that claim on a hard task Jev was not built for.

Both variants (one compound question vs. three split questions), the 0.5
threshold, the 0.3 to 0.7 abstain band and the pass/fail rule for
"calibrated" were fixed in `ASSUMPTIONS.md` §13 before the first call.

```
export TYPESAFE_API_KEY=...   # never commit it
make jev-dry-run              # exact call count and cost, no API call
make jev-smoke                # 5 instances, check the plumbing
make jev && make analyze && make calibration
```

Run it under Python <=3.13; `scripts/run_jev.py` refuses 3.14+ (see
`ASSUMPTIONS.md` §13 harness notes).

### Results

**B7 loses to B5 in both variants, and "calibrated on this task" is NOT
SUPPORTED for either.** Every number below is copied from
[`results/b7_analyze.txt`](results/b7_analyze.txt) (`make analyze`) or
[`results/b7_calibration.txt`](results/b7_calibration.txt) (`make
calibration`, full detail in `results/calibration_b7.json`). The data is 2184
requirements per detector, 310 instances, base rate 27.9% OMITTED, model
pinned to `jev-1.13.0`. The four rules are the ones pre-registered in
`ASSUMPTIONS.md` §13; nothing else is read into the output.

**Rule 1: discrimination (paired cluster bootstrap, B7 − B5).**

| detector | P | R | MCC | MCC 95% CI | FPR | B7 − B5 paired | rule 1 |
|---|---|---|---|---|---|---|---|
| B5 LLM judge (mid-tier) | 0.74 | 0.84 | 0.701 | [ 0.650, 0.756] | 0.113 | — | — |
| B7 Jev (single) | 0.35 | 0.97 | 0.293 | [ 0.251, 0.335] | 0.691 | -0.408 [-0.465,-0.347] | **loses** |
| B7 Jev (split) | 0.43 | 0.98 | 0.442 | [ 0.399, 0.486] | 0.500 | -0.259 [-0.316,-0.203] | **loses** |

Both intervals lie entirely below 0. The same output also prints P1 vs B7:
single +0.206 [+0.144,+0.262], and split +0.057 [-0.003,+0.117]. The split
interval contains 0, so there is no ordering claim between P1 and B7 (split).

**Rule 2: calibration.** The script's verdict lines, verbatim:

```
B7 Jev (single): rule 2 (pre-registered): ECE<=0.05 False, worst bin gap 0.7182 (<=0.10: False), skill>0 False => calibrated on this task: NOT SUPPORTED
B7 Jev (split):  rule 2 (pre-registered): ECE<=0.05 False, worst bin gap 0.6166 (<=0.10: False), skill>0 False => calibrated on this task: NOT SUPPORTED
```

| variant | Brier | 95% CI | Brier skill | ECE | AUROC |
|---|---|---|---|---|---|
| B7 Jev (single) | 0.316 | [0.290,0.341] | -0.572 | 0.390 | 0.910 |
| B7 Jev (split) | 0.234 | [0.210,0.258] | -0.163 | 0.323 | 0.936 |

All three conditions fail for both variants. Brier skill is negative, so both
do worse than always forecasting the base rate. In the reliability table,
predicted P(omitted) sits above the observed rate in every bin. The widest
gaps are single 0.7-0.8 (n=418, predicted 0.751, observed 0.057) and split
0.8-0.9 (n=293, predicted 0.848, observed 0.314).

**Rule 3: do the probabilities add anything over B7's own label?** Yes,
over its own label.

| variant | probabilistic Brier | own 0/1 verdicts, Brier |
|---|---|---|
| B7 Jev (single) | 0.316 | 0.508 |
| B7 Jev (split) | 0.234 | 0.368 |

For reference, the same script scores B5's bare labels as a 0/1 forecaster
at Brier 0.126 [0.102,0.152].

**Rule 4: abstain band (0.3 <= P(omitted) <= 0.7 routed to a human).**

| variant | coverage | MCC on confident | error on confident |
|---|---|---|---|
| B7 Jev (single) | 0.824 | 0.3512 | 0.4569 |
| B7 Jev (split) | 0.686 | 0.5186 | 0.3057 |

The MCC here is computed on the confident subset only. It is the number a
Stop hook would run on, not a like-for-like comparison with full-set MCCs.

**Recall by omission class** (n per cell: ABSENT 281, UNWIRED 19, STUB 309):

| detector | ABSENT | UNWIRED | STUB | FPR |
|---|---|---|---|---|
| B5 LLM judge (mid-tier) | 0.84 | 0.21 | 0.87 | 0.113 |
| B7 Jev (single) | 0.96 | 0.58 | 0.99 | 0.691 |
| B7 Jev (split) | 0.98 | 0.58 | 0.99 | 0.500 |
| P1 defined | 0.96 | 0.00 | 0.00 | 0.043 |

B7's high recall comes with an FPR of 0.691 (single) and 0.500 (split), so
read it against B1 flag-everything's recall of 1.00. **UNWIRED has n=19**, so
that column is directional only (see Scope and limits).

The handicaps listed in `ASSUMPTIONS.md` §13 *before* the sweep (compound
question in the single variant; multi-hop reasoning and large diffs as
documented Jev weak spots) are the pre-registered first explanations to check.
They are not tested here, and B7's result stands as measured.

## Reproduce

```bash
make test        # 155 tests (147 unit + 8 leakage guards), ~2s under Python 3.12
make reproduce   # regenerates every number above from committed shards
```

`make reproduce` needs **no network, no corpus, no GPU and no API key** — the
scored shards are committed. To rebuild the corpus from scratch (it must be
built under **Python <=3.13**: PEP 758 in 3.14 lets Python 2 `except X, e:`
parse, which changes which commits qualify; see `ASSUMPTIONS.md` §13):

```bash
make corpus      # clones 9 repos, ~93MB
make pilot       # ~25 min, one process per repo
make analyze
```

Core has **zero dependencies** — stdlib `ast`, `difflib`, `re`. `pytest` for
tests only.

```
omitbench/
├── corpus.py       git plumbing, patch parsing, hunk application
├── mutate.py       ABSENT / UNWIRED / STUB injection + labels
├── evidence.py     AST symbol tables, changed-line extraction
├── detectors.py    baselines + proposed detectors (the contract lives here)
└── experiment.py   corpus build, scoring, cluster bootstrap
scripts/analyze.py  every number in this README
tests/              leakage guards + micro-repo semantics
```

---

## Scope and limits

Short version; full accounting in [`ASSUMPTIONS.md`](ASSUMPTIONS.md), positioning
against prior work in [`RELATED.md`](RELATED.md).

- **Omissions are injected, not observed.** No real agent trajectories yet.
  Until 40–60 hand-labelled real traces exist, nothing here generalises to
  deployed agents. This is the single largest threat to validity.
- **Requirements are derived from the gold patch**, which assumes a perfect
  extractor. All numbers are therefore an **upper bound** — measured directly:
  the *Requirement-extraction error term (T5)* section above shows P1's MCC
  falling from 0.499 (oracle requirements) to −0.935 (a real LLM extractor's
  literal output). The tax is large, not a footnote.
- **Python only.** Functions and classes only — no config keys, dependencies, or
  behaviour-only requirements.
- **`UNWIRED` is underpowered** (n=19; the mutation used to miss calls inside
  `return` statements, fixed in `mutate.py`, which raised n from 16 to 19 — still
  far short of the ~100 needed for that column to be more than noise. Read the
  `UNWIRED` recall numbers above as directional, not conclusive.
  **TASKS.md T2 (re-run to reach n≥100) remains open** — a documented known
  limitation, not a blocker for T6: T6's CI-gate acceptance criterion targets
  P1's overall precision (currently 0.80), not `UNWIRED`-specific recall.
- **`black` is excluded**: its shards fail to build, and a code formatter's
  commits are atypical. Stated rather than silently dropped.

## What would falsify the main claim

If the paired P1 − B3 interval included zero, there would be no ordering claim
and this would be a null result. It does not: [+0.103, +0.156]. That test was
never the whole story, though — the real falsification event already
happened: the motivating thesis of this repo is that LLM judges are
structurally weak at omission, and the paired P1 − B5 interval is
**[−0.252, −0.150]**, excluding zero *against* P1. Read plainly, that thesis
is not supported for a mid-tier judge on this corpus. See `RELATED.md` for
what the literature this repo is testing against actually claims, and the
Headline result section above for why P1 still wins on `ABSENT` while losing
overall. If real agent omissions turn out to be dominated by `STUB`-like
semantic hollowing rather than `ABSENT`, P1's narrow win over B3 and B4 would
also be expected to erode further.

## Prior work this does not claim to precede

The observation that coding agents claim completion they have not achieved is
**not novel**. See `RELATED.md` for Liu et al. (UIUC + IBM) on plan compliance
across 16,991 trajectories, Snowflake on silent semantic failure, and the MAST →
AgentDebugX line on failure taxonomy and attribution. This repo builds a
*detector with injected ground truth and a reported failure boundary*, which is
a different object of study, and a much narrower one.

MIT licensed.
