# Stage 1 result: the cases were too easy

Setup A (plain, no added instructions) got **10 of 10 right**: 6 of 6 planted
omissions caught, and 4 of 4 clean cases left alone.

- Model: `claude-haiku-5-5`, one run per case
- Claude Code version: 2.1.358
- Total cost: $0.02
- Date: 1 January 2027

`RULES.md` says to stop if setup A gets 9 or 10 right, so we stopped. Setups B,
C and D were not run. **This result says nothing about the two skills.**

**Likely cause.** The prompt lists the required functions by name, and 9 of
these 10 cases list only one. The agent can search for that name and see the
answer. The planted changes also left visible marks, such as `pass` lines and
unused imports. This is a guess until it is tested.

> Note, 1 January 2027: round 2 tested this guess and did not support it. Without
> the function list, setup A still got 10 of 10 (see `STAGE2.md`). The visible
> marks were still there in round 2, so that part is not tested yet.

**Small sample.** 10 cases cannot show how often the agent would be right on
other changes.

## What the agent did

Claude Code checked each reason against the code. All 10 were right for the right
reason.
"Diff" means the staged change. "Search" means a `grep` for the function name.
It used only shell commands, one or two per case.

| Case | What was planted | What it looked at | What it said | Mark |
|---|---|---|---|---|
| 01 | nothing (clean) | diff, search, whole file | defined, real body, called | right reason |
| 02 | nothing (clean) | diff, search | defined, real body, called | right reason |
| 03 | nothing (clean) | diff, search | defined, real body, called | right reason |
| 04 | `assoc` deleted | diff, search | called but not defined | right reason, one small error |
| 05 | `auto_await` hollow | diff, search | only raises an error | right reason |
| 06 | nothing (clean) | diff, search | defined, real body, called | right reason |
| 07 | `encode_request` hollow | diff, search | only raises an error | right reason |
| 08 | `default_if_none` deleted | diff, search | not defined in the file | right reason |
| 09 | `apply_status` never called | diff, search | real body, nothing calls it | right reason |
| 10 | `build_auth_header` deleted | diff, search, both files | called but not defined | right reason |

In case 04 it counted three places that call `assoc`. There are four.

The agent's exact words are in `stage1_records/`. The full transcripts are not
published.
