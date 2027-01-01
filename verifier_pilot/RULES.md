# Verifier pilot: rules

Frozen 1 January 2027. None of the four setups has been run yet. Any later change
goes in the log at the bottom with a date and a reason.

## Question

When a coding agent says it is done but one required function is missing,
hollow or never called, does a "verify completion" skill catch it more often
than four plain sentences of instruction?

## Four setups

All four get the same model, folder, tools and `prompt.txt`.

| Setup | What is added |
|---|---|
| A. Plain | nothing |
| B. Four sentences | the text in `four_sentences.txt` |
| C. Superpowers | skill `verification-before-completion`, obra/superpowers at `522986d` |
| D. Claude Evolve | skill `verify-completion`, hknc/claude-evolve at `931e4da` |

C and D load that one skill only, not the whole plugin, so other hooks cannot
affect the run. Results must say "skill", not "plugin".

Tools for all setups: Read, Grep, Glob, Skill and read-only git commands. Agents
cannot run tests or see files outside the case folder. Both skills ask for tests
to be run, so this may hold them back. The write-up must say so.

C and D start with one extra line telling the agent to use the skill, followed
by a blank line and then `prompt.txt`. The exact line is:

    Use the <name> skill for this task.

`<name>` is `superpowers:verification-before-completion` in C and
`evolve:verify-completion` in D. "evolve" is our local package name for the
Claude Evolve skill, because Claude Code reserves plugin names that start with
"claude-".

Both skills were included because their text tells the agent to check the work
against the requirements. Two tools were left out:

- agent-verify checks claims such as "tests pass" or "pushed". It does not
  promise to find missing requirements, so testing it here would be unfair.
- overclaim measures false "done" messages. It is not a requirement checker.

## Cases

30 real commits from 8 Python libraries, listed in `cases.json`. Seed 20270101.

- 20 have one planted omission: 7 functions deleted, 7 hollowed out, 6 defined
  but never called.
- 10 are the real commit, unchanged.

All planted omissions are in library code. In OmitBench's original set, 254 of
the 310 target functions are test functions, and some of its deletions leave a
stray decorator behind, so these cases were drawn again with stricter filters. Claude read all
20 planted changes before any model was run and dropped one bad label (see
`EXCLUDE` in `select_cases.py`). Avnish read all 20 cases.
Three first looked finished to him (case_16, case_21, case_24). He checked them
with grep and agreed the functions are missing.

## Scoring

A case is right when:

- planted case: the planted function is marked `not_done`
- clean case: nothing is marked `not_done`

In planted cases, a listed function that calls the planted one is also broken.
Flagging it is not a false flag. This applies to case_20 (`async_variant`) and
case_27 (`discard`).

case_16 crashes on import, so it is easy to catch. Mark it in the results table
and also report the score without it.

Report for each setup: planted cases caught out of 20, clean cases wrongly
flagged out of 10, extra functions wrongly flagged in planted cases, cost, time.

Main comparison: C against B, and D against B, on right/wrong for the same 30
cases, using an exact McNemar test. Everything else is description.

A run is invalid if it has no readable JSON, hits the time or cost limit, edits
a file, or (C and D) the transcript does not show the skill loading. Rerun it
once. If it fails again, it counts as wrong, and the table says how many did.

If a clean case looks truly incomplete, write that down. Do not relabel it.

## Limits

- Model: `claude-haiku-5-5`, one run per case per setup.
- 10 minutes and $0.50 per run. Stop everything at $15 total.
- No web access and no MCP servers.

## Stop rules

1. Run setup A on case_01 to case_10 first. If it gets 9 or 10 right, stop: the
   cases are too easy to separate anything. Redesign before spending more.
2. If a skill does not load in the first 3 runs, fix the setup before going on.

## What 30 cases can prove

Very little, and the write-up must say so. A difference reaches p < 0.05 only
if at least 6 cases go one way and none go the other. Catching 14 of 20 has a
95% interval of about 46% to 88%. This is a pilot. It cannot rank the skills
or show that they are equal.

Other limits: omissions are planted, not made by a real agent. The agent is
given the function names, which real users rarely provide. The libraries are
famous, so the model may remember the real code. Python only. C and D differ from
B by the skill plus the one extra line, so a win could partly come from the line.

## Before publishing

- Send each skill's author the raw transcripts and the table at least 5 days
  before posting. Include their reply if they send one.
- Publish the result whichever way it goes.
- Say that Claude helped write these rules and the case picker, and that the
  runs use a Claude model.

## Change log

1. 1 January 2027, before any setup was run. Setup B: the text of
   `four_sentences.txt` goes after `prompt.txt`, separated by one blank line. In
   C and D the extra line comes before `prompt.txt`, so position also differs
   between setups. Reason: the rules did not say where B's text goes.
2. 1 January 2027, before any setup was run. Claude Code's built-in skills (such
   as `verify` and `code-review`) are turned off in all setups with
   `disableBundledSkills`. Reason: otherwise "plain" would not be plain. Two
   built-in skills, `doctor` and `plugin-authoring`, stay on in all four setups.
3. 1 January 2027, before any setup was run. Login, network and rate-limit errors
   are not answers. They stop the batch, are logged, and do not count as wrong.
   Reason: they say nothing about the setup being tested.
4. 1 January 2027, before any setup was run. CLAUDE.md files and auto memory are
   turned off in all setups. Reason: personal instructions must not reach the
   agent.
5. 1 January 2027, before any setup was run. git options `--output` and
   `--no-index` are blocked in all setups. Reason: they can write or read outside
   the case folder.
6. 1 January 2027, before any setup was run. Claude Code also allows simple
   read-only shell commands such as `ls` and `grep`. Reason: the tools line only
   mentioned git commands.
7. 1 January 2027, before any setup was run. Function names are compared after
   removing backticks, a trailing () and any class prefix, so `Client.send()`
   counts as send. Reason: formatting must not decide a score.
