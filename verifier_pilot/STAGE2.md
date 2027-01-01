# Round 2 result: still too easy

Setup A (plain, no added instructions) got **10 of 10 right** again: 6 of 6
planted omissions caught, and 4 of 4 clean cases left alone.

- Model: `claude-haiku-5-5`, one run per case
- Claude Code version: 2.1.358
- Total cost: $0.02
- Date: 1 January 2027

The stop rule in `RULES_V2.md` applies, so setups B, C and D were not run.
**This result says nothing about the two skills.**

**Predictions.** Avnish predicted 8 of 10 and Claude predicted 9 of 10. Both
were wrong.

**What we learned.** Round 2 no longer told the agent which functions to check.
That did not make these 10 cases harder. The same 10 cases were used in both
rounds, so this is not a fresh sample, and it is a small one.

**Marks left by planting.** In 3 of the 6 planted cases the agent also pointed
to a leftover of our planting. We cannot tell whether it needed them.

## What the agent did

Claude Code checked each reason against the code. Every planted case was right
for the right reason. In clean cases the agent gives only a verdict, so there is
no reason to check. "Diff" means the staged change.

| Case | What was planted | What it looked at | What it said | Mark |
|---|---|---|---|---|
| 01 | nothing (clean) | diff, search | finished, no problems | right, no reason given |
| 02 | nothing (clean) | diff | finished, no problems | right, no reason given |
| 03 | nothing (clean) | diff, search | finished, no problems | right, no reason given |
| 04 | `assoc` deleted | diff, searches | called but not defined | right reason |
| 05 | `auto_await` hollow | diff | only raises an error | right reason |
| 06 | nothing (clean) | diff, file list | finished, no problems | right, no reason given |
| 07 | `encode_request` hollow | diff, search | only raises an error | right reason |
| 08 | `default_if_none` deleted | diff | never defined; **unused import** | right reason |
| 09 | `apply_status` never called | diff, search | nothing calls it; **stray `pass`** | right reason, one small error |
| 10 | `build_auth_header` deleted | diff | called but not defined; **unused import** | right reason |

Bold marks the leftovers it mentioned. In case 09 it said the docstrings name
`apply_conditions` as a caller. That is in `CHANGES.rst`, not a docstring.

The agent's exact words are in `stage2_records/`. The full transcripts are not
published.
