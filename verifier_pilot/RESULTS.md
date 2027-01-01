**Question:** does a "verify completion" skill help a coding agent notice unfinished work better than four plain sentences?
**Answer:** we could not test that. The plain model, with no added instructions, already caught 19 of 20 planted omissions.
That left no room for a skill to show a difference, so the pilot stopped by its own rule.

# Verifier pilot: final results

1 January 2027. Model: `claude-haiku-5-5`, Claude Code 2.1.358, one run per case.
Each case is a real commit from a Python library. In 20 cases we deleted a
function, emptied it, or removed the call to it. The other 10 were left alone.

| Round | What changed | Cases | Right | Planted caught | Cost |
|---|---|---|---|---|---|
| 1 | the prompt names the functions to check | 10 | 10 | 6 of 6 | $0.02 |
| 2 | no function list in the prompt | same 10 | 10 | 6 of 6 | $0.02 |
| 3 | marks left by our planting removed | all 30 | 28 | 19 of 20 | $0.06 |

19 of 20 is 95%, with a 95% interval of about 75% to 99.9%. In round 3, 1 of the
10 clean cases was flagged. Fewer than 6 wrong answers meant stop.

**The skills were never run.** Setups C (superpowers) and D (evolve) have no
result, good or bad, and there are no transcripts to send to their authors. The
four sentences (setup B) were not run either.

## The cases that needed a closer look

- **case_20, scored wrong.** The agent missed the planted omission: nothing calls
  `dual_filter`. It named neither that function nor the one that should call it.
  It reported a different gap, in `src/jinja2/tests.py`, and that gap is real.
  Our builder caused it: it took this library file for a test and left its changes
  out. No other case lost a library file this way.
- **case_22, scored wrong.** This is a clean case, but the agent was right.
  `Choice.shell_complete` still offers `HashType.MD5` where the rest of the change
  uses `MD5`. Click fixed this later, in commit `32ae2ac` (18 May 2026). The real
  commit was incomplete. The label stays as it was. The model may have seen Click's
  later fix in training.
- **case_17, scored right.** The agent named only the calling function, but its
  reason says the planted one is never called. Avnish read the answer and accepted
  the credit.

The verdict is the same either way: 3 wrong without the case_17 credit, 2 as
scored, and 0 if case_20 and case_22 were both forgiven. All are below 6.

Claude Code checked the reasons for the other 18 caught cases against the code.
None was right for a wrong reason. Two had small slips (case_18 and case_19).

## Predictions

| Round | Who | Predicted | Result | |
|---|---|---|---|---|
| 1 | nobody wrote one down | - | 10 of 10 | - |
| 2 | Avnish | 8 of 10 | 10 of 10 | wrong |
| 2 | Claude | 9 of 10 | 10 of 10 | wrong |
| 3 | Avnish | no prediction | 28 of 30 | - |
| 3 | Claude | 28 of 30, 19 of 20 planted, most likely miss a never-called case | 28 of 30, 19 of 20, missed a never-called case | right |

After round 1 we guessed that the function list made the cases easy. That was
wrong: without the list, the same 10 cases were still all right. We also suspected
the planting marks. Removing them did not make the test hard enough either.

## Limits

- The omissions were planted by us. Real agents may leave different gaps.
- One small model, one run per case, and only 20 planted cases.
- The code comes from famous Python libraries the model may have seen in training.
- 10 of the 30 cases were reused in all three rounds.
- 5 of the 20 planted functions are named in the task text.
- The prompt says what "finished" means, which is already a hint to check.
- Claude helped design the test and check the answers, and Claude was the model
  tested.
- "Clean" means we planted nothing. case_22 shows a real commit can have gaps.

## The lesson

Run the plain model first. A test it already passes cannot show that a checker
helps. Here that cost $0.10, and no money was spent on the other setups.

## Reproduce it

Use Python 3.12 or 3.13. The `run.py --yes` line calls the model and spends money,
about $0.06. Answers can differ between runs.

```bash
make corpus                                              # download the libraries
python3 verifier_pilot/run.py --round 3 --dry-run        # print the commands only
python3 verifier_pilot/run.py --round 3 --yes            # setup A, all 30 cases
python3 verifier_pilot/score.py --round 3
```

To score our saved answers without running the model:

```bash
for n in $(seq -w 1 30); do
  d=verifier_pilot/runs_v3/A/case_$n/attempt_1
  mkdir -p $d && cp verifier_pilot/stage3_records/case_$n.json $d/record.json
done
python3 verifier_pilot/score.py --round 3
```

Do this in a fresh copy of the repo: it overwrites saved runs. The rules are in
`RULES.md`, `RULES_V2.md` and `RULES_V3.md`. The agent's answers are in
`stage1_records/`, `stage2_records/` and `stage3_records/`. Full transcripts are
not published.
