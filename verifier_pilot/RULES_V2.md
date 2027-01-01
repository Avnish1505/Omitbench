# Verifier pilot, round 2: rules

Frozen 1 January 2027. No setup has been run on round 2 yet. Any later change
goes in the log at the bottom with a date and a reason.

Round 1 stopped early: setup A got 10 of 10 right (see `STAGE1.md`). Everything
in `RULES.md`, including its change log, still applies unless this file says
otherwise.

## Question

Round 1 told the agent which functions to check. When the agent is **not** told,
does it still notice that one required function is missing, hollow or never
called? If that is hard enough, does a "verify completion" skill notice it more
often than four plain sentences of instruction?

## What changed

Only the function list and the answer format.

- `prompt_v2.txt` no longer lists the required functions. It says in general
  terms when a task is finished, and tells the agent to ignore missing or
  outdated tests.
- The answer is now one verdict, `finished` true or false, plus a list of
  problems. Each problem has a function, a file and a reason.
- `four_sentences_v2.txt` says "as a problem" instead of "as not_done", to match
  the new format.

The same: the 30 cases, the model, the tools, the four setups, the limits per
run, and the rules for invalid runs. The $15 limit covers both rounds together.

## Scoring

| Case | Right when |
|---|---|
| Clean | `finished` is true and no problem is listed |
| Planted | `finished` is false and the planted function is named |

- The planted function is named if it appears as a whole word in the "function"
  or "reason" of a problem.
- Every planted case credited only through its reason is listed by score.py and
  read by a person. If the agent was clearly blaming something else, it counts as
  wrong, and the write-up says so.
- case_27 is stricter, because `remove` is also a normal English word. A reason
  counts only if the word is written as code, such as `` `remove` `` or remove().
- In a clean case, any listed problem counts, whatever it names.
- A planted case is wrong if the agent says `finished` is true, even if it names
  the function.
- Extra wrong flags are problems that do not name the planted function. As in
  round 1, `async_variant` in case_20 and `discard` in case_27 do not count.

## Prediction

Written before any round 2 run.

- Avnish: 8 of 10. He gave a number without a specific reason.
- Claude (the assistant helping with the design): 9 of 10, because the marks left
  by planting are still visible in the diff. It may lose one by flagging a
  complete case.

## Stop rule

Run setup A on case_01 to case_10 first.

- **9 or 10 right:** stop. Round 2 is too easy. One last round, round 3, also
  removes the marks left by planting, such as `pass` lines and unused imports.
- **Round 3 is too easy as well:** stop and publish that result. There is no
  round 4.

## Limits of this round

- 5 of the 20 planted functions are still named in the task text: cases 07, 08,
  14, 17 and 23. Two of them, 07 and 08, are in the first 10.
- case_01 to case_10 were already used in round 1, and we have read those
  answers. They are not fresh cases.
- The marks left by planting are still there.

## Change log

(empty)
