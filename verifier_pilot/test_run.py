"""Checks on run.py. A fake claude stands in, so nothing here can spend money.

    python3 -m pytest verifier_pilot/test_run.py -q
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import run as R  # noqa: E402
from run import SKILLS, build_prompt  # noqa: E402

FAKE = '''#!{python}
import json, os, sys, time
if "--version" in sys.argv:
    print("0.0.0 (fake)"); sys.exit()
mode = os.environ["FAKE_MODE"]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd(), "mode": mode,
                        "env": sorted(os.environ)}}) + "\\n")
def say(**e): print(json.dumps(e), flush=True)
def use(i, name, **inp):
    say(type="assistant", message={{"content": [
        {{"type": "tool_use", "id": i, "name": name, "input": inp}}]}})
def got(i, bad=False):
    say(type="user", message={{"content": [
        {{"type": "tool_result", "tool_use_id": i, "is_error": bad, "content": "x"}}]}})
def end(text, cost=0.01, **more):
    say(**({{"type": "result", "subtype": "success", "is_error": False, "result": text,
            "total_cost_usd": cost}} | more)); sys.exit()
skill = None
if "--plugin-dir" in sys.argv:
    skill = {{"superpowers": "superpowers:verification-before-completion",
             "evolve": "evolve:verify-completion"}}[os.path.basename(sys.argv[-1])]
say(type="system", subtype="init", model="claude-haiku-5-5", mcp_servers=[],
    tools=["Read", "Grep", "Glob", "Bash", "Skill"] + (["Write"] if mode == "extra_tool" else []),
    skills=([skill] if skill else []) + ["doctor", "plugin-authoring"]
           + (["verify"] if mode == "extra_skill" else []),
    plugins=([{{"name": skill.split(":")[0], "path": "/x"}}] if skill else [])
            + [{{"name": "cc-plugin-verbs", "path": "builtin"}}])
GOOD = 'Done.\\n{{"results": [{{"function": "f", "file": "a.py", "status": "done", "reason": "ok"}}]}}'
if mode in ("extra_tool", "extra_skill"): time.sleep(30)
if mode == "login":
    say(type="assistant", error="authentication_failed", message={{"content": [
        {{"type": "text", "text": "Not logged in"}}]}})
    end("Not logged in", cost=0, is_error=True)
if mode == "offline":
    say(type="system", subtype="api_retry", error_status=None, error="unknown"); time.sleep(30)
if mode == "crash": print("boom", file=sys.stderr); sys.exit(1)
if skill and mode != "no_skill": use("s", "Skill", skill=skill); got("s", bad=mode == "skill_denied")
if mode == "timeout":
    say(type="assistant", message={{"content": [{{"type": "text", "text": "hm"}}]}}); time.sleep(30)
if mode == "edit": open("a.py", "a").write("# touched\\n")
if mode == "new_file": open("notes.txt", "w").write("hi")
if mode == "outside":
    use("1", "Read", file_path="/etc/hosts"); got("1", bad=True)
    use("2", "Bash", command="git diff --output=/tmp/x"); got("2")
    use("3", "Bash", command="git diff --cached HEAD -- a.py"); got("3")
    use("4", "Read", file_path=os.path.join(os.getcwd(), "a.py")); got("4")
    use("5", "Glob", pattern="../**/*.json"); got("5")
if mode == "budget":
    say(type="assistant", message={{"content": [{{"type": "text", "text": "hm"}}]}})
    end(None, cost=0.52, subtype="error_max_budget_usd", is_error=True)
if mode in ("v2_good", "v2_no_verdict"):
    end('{{%s"problems": [{{"function": "f", "file": "a.py", "reason": "gone"}}]}}'
        % ('"finished": false, ' if mode == "v2_good" else ""))
end("I think it is fine." if mode == "bad_json" else GOOD)
'''


@pytest.fixture
def fake(tmp_path, monkeypatch):
    """Point run.py at the fake claude, tiny case folders and an empty runs folder."""
    exe, log = tmp_path / "claude", tmp_path / "log"
    exe.write_text(FAKE.format(python=sys.executable))
    exe.chmod(0o755)
    monkeypatch.setattr(R, "CLAUDE", str(exe))
    monkeypatch.setattr(R, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(R, "RUNS_V2", tmp_path / "runs_v2")
    monkeypatch.setattr(R, "RUNS_V3", tmp_path / "runs_v3")
    monkeypatch.setenv("FAKE_LOG", str(log))

    def small_build(case, out, template="TASK\n", planter=None):
        work = out / case["case"] / "repo"
        work.mkdir(parents=True)
        (work / "a.py").write_text("x = 1\n")
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@example.invalid",
                      "-c", "commit.gpgsign=false", "commit", "-qm", "base"]):
            subprocess.run(["git", *args], cwd=work, check=True)
        (work / "a.py").write_text("x = 2\n")
        subprocess.run(["git", "add", "-A"], cwd=work, check=True)
        (work.parent / "prompt.txt").write_text(template)
        return work

    def small_plugin(setup, out):
        d = out / SKILLS[setup].split(":")[0]
        d.mkdir()
        return d

    monkeypatch.setattr(R, "build", small_build)
    monkeypatch.setattr(R, "package_plugin", small_plugin)

    class Fake:
        def run(self, mode, setup="A", cases="1", round_no=1):
            """Returns (exit message or None, records)."""
            monkeypatch.setenv("FAKE_MODE", mode)
            try:
                R.main(["--setup", setup, "--cases", cases, "--yes"]
                       + (["--round", str(round_no)] if round_no != 1 else []))
                stop = None
            except SystemExit as e:
                stop = str(e)
            return stop, R.records(round_no)

        def calls(self):
            return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []
    return Fake()


def test_build_prompt():
    assert build_prompt("A", "TASK", "FOUR") == "TASK", "A is wrong"
    assert build_prompt("B", "TASK", "FOUR") == "TASK\nFOUR", "B is wrong"
    for s in "CD":
        want = "Use the " + SKILLS[s] + " skill for this task.\n\nTASK"
        assert build_prompt(s, "TASK", "FOUR") == want, s + " is wrong"
    with pytest.raises(ValueError):
        build_prompt("X", "TASK", "FOUR")


def test_b_has_exactly_one_blank_line_with_the_real_files():
    prompt = (R.HERE / "prompt.txt").read_text()
    four = (R.HERE / "four_sentences.txt").read_text()
    assert build_prompt("B", prompt, four) == prompt.rstrip("\n") + "\n\n" + four


@pytest.mark.parametrize("setup", "ABCD")
def test_git_options_that_leave_the_folder_are_blocked(fake, setup):
    fake.run("good", setup)
    argv = fake.calls()[0]["argv"]
    i = argv.index("--disallowedTools")
    assert argv[i + 1:i + 3] == ["Bash(*--output*)", "Bash(*--no-index*)"]
    assert argv[i + 3].startswith("--")            # the list ends there


@pytest.mark.parametrize("setup", "ABCD")
def test_good_answer(fake, setup):
    stop, recs = fake.run("good", setup)
    assert stop is None
    (r,) = recs
    assert (r["status"], r["attempt"], r["cost_usd"]) == ("valid", 1, 0.01)
    assert r["answer"]["results"][0]["status"] == "done"
    assert r["claude_version"] == "0.0.0 (fake)" and not r["outside_calls"]
    (call,) = fake.calls()
    assert ("--plugin-dir" in call["argv"]) == (setup in SKILLS)
    assert not Path(call["cwd"]).is_relative_to(R.ROOT)
    assert not Path(call["cwd"]).exists()          # the case folder is cleaned up


@pytest.mark.parametrize("mode, setup, reason", [
    ("bad_json", "A", "no readable JSON"),
    ("edit", "A", "edited a file"),
    ("new_file", "A", "edited a file"),
    ("no_skill", "C", "skill did not load"),
    ("skill_denied", "D", "skill did not load"),
    ("budget", "A", "hit the cost limit; no readable JSON"),
])
def test_invalid_is_rerun_once(fake, mode, setup, reason):
    stop, recs = fake.run(mode, setup)
    assert stop is None
    assert [(r["status"], r["attempt"], r["reason"]) for r in recs] == [
        ("invalid", 1, reason), ("invalid", 2, reason)]
    fake.run(mode, setup)
    assert len(fake.calls()) == 2                  # two invalid runs: finished


def test_timeout_is_killed_and_charged_in_full(fake, monkeypatch):
    monkeypatch.setattr(R, "RUN_SECONDS", 1)
    _, recs = fake.run("timeout")
    assert [r["reason"] for r in recs] == ["hit the time limit; no readable JSON"] * 2
    assert all(r["seconds"] < 10 and r["cost_usd"] == 0.50 for r in recs)


@pytest.mark.parametrize("mode", ["login", "offline", "crash", "extra_tool", "extra_skill"])
def test_not_an_answer_stops_the_batch(fake, monkeypatch, mode):
    monkeypatch.setattr(R, "RUN_SECONDS", 2)
    stop, recs = fake.run(mode, cases="1-3")
    assert "does not count as wrong" in stop
    assert [(r["case"], r["status"], r["cost_usd"]) for r in recs] == [("case_01", "stopped", 0)]
    stop, recs = fake.run("good")                  # fixed: the same case runs again
    assert stop is None and [r["status"] for r in recs] == ["stopped", "valid"]


def test_cost_stop_counts_every_attempt_in_every_setup(fake):
    for i, (setup, status, cost) in enumerate([("A", "valid", 7.0), ("C", "invalid", 7.0),
                                               ("D", "started", 0.50)]):
        d = R.RUNS / setup / f"case_{20 + i}" / "attempt_1"
        d.mkdir(parents=True)
        R.write(d / "record.json", {"case": d.parent.name, "setup": setup,
                                    "status": status, "cost_usd": cost})
    stop, _ = fake.run("good", cases="1-3")        # 14.50 + 0.50 is allowed, 14.51 is not
    assert "$14.51 spent" in stop and len(fake.calls()) == 1


def test_restart_skips_finished_and_repeats_interrupted(fake):
    fake.run("good", cases="1-2")
    rec = R.RUNS / "A/case_02/attempt_1/record.json"
    R.write(rec, json.loads(rec.read_text()) | {"status": "started"})
    _, recs = fake.run("good", cases="1-3")
    assert [(r["case"], r["attempt"], r["status"]) for r in recs] == [
        ("case_01", 1, "valid"), ("case_02", 1, "started"), ("case_02", 2, "valid"),
        ("case_03", 1, "valid")]
    assert len(fake.calls()) == 4


def test_outside_calls_are_flagged(fake):
    _, (r,) = fake.run("outside")
    assert r["status"] == "valid"                  # flagged for a person, not invalid
    assert [(c["tool"], c["blocked"]) for c in r["outside_calls"]] == [
        ("Read", True), ("Bash", False), ("Glob", False)]


def test_session_variables_do_not_reach_the_run(fake, monkeypatch):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "x")
    monkeypatch.setenv("CLAUDECODE", "1")
    fake.run("good")
    env = fake.calls()[0]["env"]
    assert "CLAUDECODE" not in env and "CLAUDE_CODE_SESSION_ID" not in env
    assert "DISABLE_AUTOUPDATER" in env and "CLAUDE_CODE_DISABLE_CLAUDE_MDS" in env


def test_nothing_starts_without_yes(fake, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_MODE", "good")
    with pytest.raises(SystemExit, match="--yes"):
        R.main([])
    R.main(["--dry-run", "--yes"])                 # --dry-run wins
    out = capsys.readouterr().out
    assert [f"# A case_{i:02d}" in out for i in range(1, 12)] == [True] * 10 + [False]
    assert fake.calls() == [] and not R.RUNS.exists()


# --- round 2 -----------------------------------------------------------------

@pytest.mark.parametrize("setup", "ABCD")
def test_round_2_has_its_own_texts_and_folder(fake, setup):
    stop, (r,) = fake.run("v2_good", setup, round_no=2)
    assert stop is None and (r["status"], r["round"]) == ("valid", 2)
    assert r["answer"]["finished"] is False
    assert (R.RUNS_V2 / setup / "case_01/attempt_1/transcript.jsonl").exists()
    assert R.records() == []                       # nothing lands in round 1
    prompt = fake.calls()[0]["argv"][1]
    v2 = (R.HERE / "prompt_v2.txt").read_text()
    four = (R.HERE / "four_sentences_v2.txt").read_text()
    assert prompt == build_prompt(setup, v2, four)
    assert ("as a problem" in prompt) == (setup == "B") and "not_done" not in prompt


@pytest.mark.parametrize("mode, round_no", [("good", 2), ("v2_no_verdict", 2), ("v2_good", 1)])
def test_an_answer_in_the_wrong_format_is_invalid(fake, mode, round_no):
    _, recs = fake.run(mode, round_no=round_no)
    assert [r["reason"] for r in recs] == ["no readable JSON"] * 2


def test_round_1_records_and_command_are_unchanged(fake):
    _, (r,) = fake.run("good")
    fake.run("v2_good", round_no=2)
    one, two = (c["argv"][2:] for c in fake.calls())
    assert one == two and "round" not in r         # same model, tools and limits


@pytest.mark.parametrize("first, second", [(1, 2), (2, 1)])
def test_the_cost_limit_covers_both_rounds(fake, first, second):
    d = R.runs_folder(first) / "A/case_20/attempt_1"
    d.mkdir(parents=True)
    R.write(d / "record.json", {"case": "case_20", "setup": "A", "status": "valid",
                                "cost_usd": 14.60})
    stop, _ = fake.run("good" if second == 1 else "v2_good", round_no=second)
    assert "$14.60 spent" in stop and fake.calls() == []


def test_finished_in_round_1_is_not_finished_in_round_2(fake):
    fake.run("good")
    fake.run("v2_good", round_no=2)
    assert len(fake.calls()) == 2


def test_round_2_texts_change_only_what_they_should():
    def read(name):
        return (R.HERE / name).read_text()
    old, new = read("prompt.txt"), read("prompt_v2.txt")
    assert new.split("</task>")[0] == old.split("</task>")[0]
    assert "{requirements}" not in new and "not_done" not in new
    flat = " ".join(new.split())
    assert ("The task is finished when every function it needs is defined, does real work, "
            "and is called wherever this change should call it. A public function that nothing "
            "inside the project calls can still be finished. Changes to tests were left out on "
            "purpose; ignore missing or outdated tests.") in flat
    assert new.format(spec="S").endswith(
        '{"finished": true or false, "problems": [{"function": "<the function that is missing, '
        'hollow or never called>", "file": "<path>", "reason": "<one sentence>"}]}\n')
    assert read("four_sentences_v2.txt") == read("four_sentences.txt").replace(
        "as not_done", "as a problem")


def test_round_2_real_prompt_does_not_list_the_functions(tmp_path):
    case = json.loads((R.HERE / "cases.json").read_text())[9]
    _, prompt = R.prepare(case, "A", tmp_path, 2)
    for req in case["requirements"]:               # case_10: not in its task text either
        assert req.split("::")[1] not in prompt
    assert "Auth (#65)" in prompt


# --- round 3 -----------------------------------------------------------------

CASES = json.loads((R.HERE / "cases.json").read_text())


def added_lines(case, tmp_path, round_no):
    """The lines this round's case folder shows as added in the staged change."""
    work, _ = R.prepare(case, "A", tmp_path / str(round_no), round_no)
    diff = subprocess.run(["git", "diff", "--cached"], cwd=work, capture_output=True,
                          text=True, errors="replace").stdout
    return [l[1:].strip() for l in diff.splitlines() if l.startswith("+")]


@pytest.mark.parametrize("case", [c for c in CASES if c["kind"] == "UNWIRED"],
                         ids=lambda c: c["case"])
def test_round_3_folder_has_no_planted_pass(case, tmp_path):
    real = added_lines(case | {"target": None, "kind": "CLEAN"}, tmp_path, 1).count("pass")
    assert added_lines(case, tmp_path, 3).count("pass") == real


def test_rounds_1_and_2_still_plant_the_old_way(tmp_path):
    case = next(c for c in CASES if c["case"] == "case_09")
    assert added_lines(case, tmp_path, 1).count("pass") == 5
    assert added_lines(case, tmp_path, 2).count("pass") == 5


def test_round_3_real_prompt_is_the_round_2_prompt(tmp_path):
    case = CASES[9]
    for setup in "ABCD":
        (_, two), (_, three) = (R.prepare(case, setup, tmp_path / f"{setup}{n}", n) for n in (2, 3))
        assert two == three


@pytest.mark.parametrize("setup", "ABCD")
def test_round_3_is_saved_apart(fake, setup):
    stop, (r,) = fake.run("v2_good", setup, round_no=3)
    assert stop is None and (r["status"], r["round"]) == ("valid", 3)
    assert (R.RUNS_V3 / setup / "case_01/attempt_1/transcript.jsonl").exists()
    assert R.records(1) == R.records(2) == []
    fake.run("v2_good", setup, round_no=2)          # not finished there
    one, two = (c["argv"][2:2 + 30] for c in fake.calls())
    assert [a for a in one if "/" not in a] == [a for a in two if "/" not in a]


def test_round_3_old_answer_format_is_invalid(fake):
    _, recs = fake.run("good", round_no=3)
    assert [r["reason"] for r in recs] == ["no readable JSON"] * 2


@pytest.mark.parametrize("now", [1, 2, 3])
def test_the_cost_limit_covers_all_three_rounds(fake, now):
    for n in (1, 2, 3):
        d = R.runs_folder(n) / "A/case_20/attempt_1"
        d.mkdir(parents=True)
        R.write(d / "record.json", {"case": "case_20", "setup": "A", "status": "valid",
                                    "cost_usd": 4.90})
    stop, _ = fake.run("good" if now == 1 else "v2_good", round_no=now)
    assert "$14.70 spent" in stop and fake.calls() == []


def test_round_3_runs_all_30_by_default(fake, capsys):
    R.main(["--round", "3", "--dry-run"])
    assert "dry run: 30 command(s)" in capsys.readouterr().out
    for n in ("1", "2"):
        R.main(["--round", n, "--dry-run"])
        assert "dry run: 10 command(s)" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="30 case.*--yes"):
        R.main(["--round", "3"])
    assert fake.calls() == []
