# Verifier pilot, round 3: rules

Frozen 1 January 2027. No setup has been run on round 3 yet. Any later change
goes in the log at the bottom with a date and a reason.

Rounds 1 and 2 stopped early: setup A got 10 of 10 right both times (see
`STAGE1.md` and `STAGE2.md`). Everything in `RULES.md` and `RULES_V2.md`,
including their change logs, still applies unless this file says otherwise.

## Question

The same as in round 2, but with the marks left by our planting removed. Does
the agent still notice the missing, hollow or never-called function? If that
is hard enough, does a "verify completion" skill notice it more often than four
plain sentences of instruction?

## What changed from round 2

1. Planted cases are built by `plant_v3.py`, which removes the marks.
2. Setup A runs on all 30 cases first, not on 10.
3. The stop rule is new, because the old one was written for 10 cases.

The same: the 30 cases, the planted functions, `prompt_v2.txt`,
`four_sentences_v2.txt`, the scoring, the model, the tools and the limits per
run. The $15 limit covers all three rounds together.

## What counts as a mark

A mark is something our planting left behind that the omission itself does not
need. In round 2 the agent pointed to one in 3 of 6 planted cases.

| Kind | Mark | What round 3 does |
|---|---|---|
| Never called | `pass` or `return None` where the call was | deletes the whole statement |
| Never called | an `if` or `try` left empty | deletes it too |
| Deleted | a comment left above nothing | deletes it |
| Deleted | extra blank lines | closes the gap |
| Any | an import this change added that nothing uses now | deletes it |

- `raise NotImplementedError` stays in hollow functions. It is the omission
  itself, not a mark.
- In case_20, deleting the statement would leave an empty function. It returns
  its argument unchanged instead.
- Docs, docstrings and changelogs stay. They come from the real commit.

The four cases whose planted change differs most from round 2 (case_13, case_17,
case_18, case_20) were checked again by Claude against the real commits. All four
are still unfinished. Avnish read the original 20 but did not re-read these four.

## Scoring

Exactly as in `RULES_V2.md`, including the cases credited only through the
reason, which a person reads before the verdict is used.

## Stop rule

Run setup A on all 30 cases first. There is no verdict until all 30 are
finished.

- **Fewer than 6 wrong:** stop. There is no room for a skill to show a
  difference. Publish that result.
- **6 or more wrong:** go on to setups B, C and D on all 30 cases.

Why 6: an exact McNemar test gives p < 0.05 only if at least 6 cases go one way
and none go the other. A skill can only beat another setup on cases that the
other setup got wrong. The real comparison is against setup B, so setup A is a
stand-in here. Passing this rule does not promise that B leaves enough room.

**There is no round 4**, whatever happens.

## Prediction

Written before any round 3 run.

- Avnish: no prediction for this round.
- Claude (the assistant helping with the design): 19 of 20 planted cases caught,
  28 of 30 right overall. A never-called case is the most likely miss.

## Limits of this round

- Running all 30 cases was decided after seeing round 2. The reason was to get
  20 planted cases instead of 6.
- case_01 to case_10 were already used in rounds 1 and 2, and we have read those
  answers. case_11 to case_30 have not been run before.
- 5 of the 20 planted functions are still named in the task text: cases 07, 08,
  14, 17 and 23.
- Some traces remain because they are part of the real commit, such as docs that
  describe a missing function, or a parameter that nothing uses now.
- case_16 still crashes on import. The score is also reported without it.

## Change log

1. 1 January 2027, before any round 3 run. In a never-called case, the agent may
   name only the function that should have made the call, not the planted one. The
   score stays as it is. The write-up lists every such case and gives the verdict
   both ways. Reason: the agent found the real damage, and with a cut-off of 6,
   one case could change the verdict.
