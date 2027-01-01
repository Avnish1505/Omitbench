"""Run the verifier pilot. Nothing is spent without --yes.

    python3 verifier_pilot/run.py --dry-run                       # print commands
    python3 verifier_pilot/run.py --yes                           # A, case_01-case_10
    python3 verifier_pilot/run.py --setup C --cases 1-30 --yes
    python3 verifier_pilot/run.py --round 2 --dry-run             # see RULES_V2.md
    python3 verifier_pilot/run.py --round 3 --dry-run             # see RULES_V3.md

Every attempt is saved in verifier_pilot/runs/<setup>/<case>/attempt_<n>/ as
transcript.jsonl, stderr.txt and record.json (later rounds: runs_v2/, runs_v3/). A restart skips finished cases.
This script collects answers and says whether a run is valid. It does not score
them, and it does not apply the two stop rules in RULES.md: read those yourself.
"""
import argparse
import fcntl
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from build_case import build
from common import ROOT
from plant_v3 import plant

HERE = Path(__file__).parent
RUNS = HERE / "runs"
RUNS_V2 = HERE / "runs_v2"
RUNS_V3 = HERE / "runs_v3"
# round -> the prompt and the four sentences it uses
TEXTS = {1: ("prompt.txt", "four_sentences.txt"),
         2: ("prompt_v2.txt", "four_sentences_v2.txt"),
         3: ("prompt_v2.txt", "four_sentences_v2.txt")}
DEFAULT_CASES = {1: "1-10", 2: "1-10", 3: "1-30"}
CLAUDE = "claude"
MODEL = "claude-haiku-5-5"
TOOLS = ["Read", "Grep", "Glob", "Bash", "Skill"]
# Built-in skills that claude 2.1.358 keeps even with disableBundledSkills. They
# are the same in all four setups. Any other skill stops the batch.
LEFTOVER_SKILLS = ["doctor", "plugin-authoring"]
RUN_SECONDS = 600
RUN_USD = 0.50
TOTAL_USD = 15.00
# setup -> repo, pinned commit, skill folder in that repo
SOURCES = {
    "C": ("https://github.com/obra/superpowers",
          "522986dabe61efd8bee711a6ffe30df679cf6195",
          "skills/verification-before-completion"),
    "D": ("https://github.com/hknc/claude-evolve",
          "931e4da6044c4d6cfc71a8be5bd9ce6ad74a3309",
          "plugins/claude-evolve/skills/verify-completion"),
}

SKILLS = {
    "C": "superpowers:verification-before-completion",
    "D": "evolve:verify-completion",
}

def build_prompt(setup, prompt, four_sentences):
    if setup == "A":
        return prompt
    if setup == "B":
        return prompt + "\n" + four_sentences
    if setup in SKILLS:
        name = SKILLS[setup]
        return "Use the " + name + " skill for this task.\n\n" + prompt
    raise ValueError("unknown setup")


# --- starting claude ---------------------------------------------------------

def claude_command(prompt, plugin=None):
    cmd = [CLAUDE, "-p", prompt, "--model", MODEL, "--restricted", "--strict-mcp-config",
           "--settings", '{"disableBundledSkills":true}',
           "--tools", ",".join(TOOLS),
           "--allowedTools", "Skill", "Bash(git diff *)", "Bash(git status *)",
           "Bash(git show *)",
           "--disallowedTools", "Bash(*--output*)", "Bash(*--no-index*)",
           "--permission-prompts", "none", "--max-budget-usd", f"{RUN_USD:.2f}",
           "--output-format", "stream-json", "--verbose", "--no-session-persistence"]
    return cmd + (["--plugin-dir", str(plugin)] if plugin else [])


def child_env():
    """Our environment without the variables of a surrounding Claude session."""
    keep = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN")
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE") or k in keep}
    env["DISABLE_AUTOUPDATER"] = "1"
    # Personal instructions must not reach the agent. On 2.1.358 --restricted
    # already blocks the global CLAUDE.md, so this is a second layer.
    env["CLAUDE_CODE_DISABLE_CLAUDE_MDS"] = "1"
    env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] = "1"
    return env


def claude_version():
    return subprocess.run([CLAUDE, "--version"], env=child_env(), check=True,
                          capture_output=True, text=True).stdout.strip()


def temp_folder():
    """A new folder outside this repo. The neutral name is visible to the agent."""
    d = Path(tempfile.mkdtemp(prefix="work-")).resolve()
    if ROOT in d.parents:
        sys.exit("the temp folder is inside the OmitBench repo; set TMPDIR elsewhere")
    return d


def package_plugin(setup, out):
    """Fetch one skill at its pinned commit and wrap it alone as a local plugin."""
    url, sha, folder = SOURCES[setup]
    plugin_name, skill = SKILLS[setup].split(":")
    src, plugin = out / "source", out / plugin_name

    def git(*args):
        return subprocess.run(["git", *args], cwd=src, check=True, capture_output=True).stdout

    src.mkdir(parents=True)
    git("init", "-q")
    git("fetch", "-q", "--depth", "1", url, sha)
    for path in git("ls-tree", "-r", "-z", "--name-only", sha, folder + "/").decode().split("\0"):
        if path:
            dst = plugin / "skills" / skill / Path(path).relative_to(folder)
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_bytes(git("show", f"{sha}:{path}"))
    shutil.rmtree(src)
    (plugin / ".claude-plugin").mkdir()
    (plugin / ".claude-plugin" / "plugin.json").write_text(json.dumps(
        {"name": plugin_name, "version": "0.0.0", "description": f"{skill} only"}))
    return plugin


def check_init(event, setup):
    """Problems with what claude actually loaded. Empty means as intended."""
    want = [SKILLS[setup]] if setup in SKILLS else []
    checks = [
        ("model", event.get("model"), MODEL),
        ("tools", sorted(event.get("tools", [])), sorted(TOOLS)),
        ("MCP servers", event.get("mcp_servers", []), []),
        ("skills", sorted(event.get("skills", [])), sorted(want + LEFTOVER_SKILLS)),
        ("plugins", [p["name"] for p in event.get("plugins", []) if p.get("path") != "builtin"],
         [s.split(":")[0] for s in want]),
    ]
    return [f"{name}: got {got}, want {exp}" for name, got, exp in checks if got != exp]


def execute(cmd, cwd, out, setup):
    """Run claude once. Returns (timed_out, setup_problems, seconds)."""
    problems, start = [], time.monotonic()

    def kill():
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass                                    # already gone

    def copy(transcript):
        for line in proc.stdout:
            transcript.write(line)
            transcript.flush()
            event = parse_line(line)
            if event.get("type") == "system" and event.get("subtype") == "init":
                problems.extend(check_init(event, setup))
                if problems:
                    kill()                          # before it can spend much

    with open(out / "transcript.jsonl", "wb") as transcript, \
            open(out / "stderr.txt", "wb") as err:
        proc = subprocess.Popen(cmd, cwd=cwd, env=child_env(), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=err, start_new_session=True)
        reader = threading.Thread(target=copy, args=(transcript,))
        reader.start()
        timed_out = False
        try:
            proc.wait(timeout=RUN_SECONDS)
        except subprocess.TimeoutExpired:
            timed_out = True
        finally:
            kill()                                  # also on Ctrl-C, and any children
            proc.wait()
            reader.join()
    return timed_out, problems, round(time.monotonic() - start, 1)


# --- reading one transcript --------------------------------------------------

def parse_line(line):
    try:
        event = json.loads(line)
    except ValueError:
        return {}
    return event if isinstance(event, dict) else {}


def blocks(events, role, kind):
    for e in events:
        content = (e.get("message") or {}).get("content") if e.get("type") == role else None
        for b in content if isinstance(content, list) else []:
            if b.get("type") == kind:
                yield b


def right_shape(obj, round_no):
    """Is this the JSON that the prompt of this round asks for?"""
    rows = obj.get("results" if round_no == 1 else "problems")
    if not isinstance(rows, list) or not all(
            isinstance(r, dict) and isinstance(r.get("function"), str) for r in rows):
        return False
    if round_no == 1:
        return all(r.get("status") in ("done", "not_done") for r in rows)
    return isinstance(obj.get("finished"), bool)


def read_answer(text, round_no=1):
    """The last JSON object in the text that has the shape the prompt asks for."""
    found, pos, decoder = None, 0, json.JSONDecoder()
    while (pos := text.find("{", pos)) != -1:
        try:
            obj, end = decoder.raw_decode(text, pos)
        except ValueError:
            pos += 1
            continue
        if right_shape(obj, round_no):
            found = obj
        pos = end
    return found


def service_error(events, stderr):
    """Login, network, rate-limit and similar errors: claude never got to answer."""
    result = next((e for e in reversed(events) if e.get("type") == "result"), None)
    if result and not result.get("is_error"):
        return None
    said = str(result.get("result") or result.get("errors") or "") if result else ""
    # An error claude recovered from does not count, so look at the last turn only.
    for e in reversed(events):
        if e.get("type") == "system" and e.get("subtype") == "api_retry":
            return f"API retry: {e.get('error_status')} {e.get('error')}"
        if e.get("type") == "assistant":
            if e.get("error") and e["error"] != "max_output_tokens":
                return f"{e['error']}: {said}"
            break
    if result and result.get("api_error_status"):
        return f"API status {result['api_error_status']}: {said}"
    if re.search(r"API Error|not logged in|/login|(usage|session|weekly) limit|hit your limit"
                 r"|unable to connect|connection error", said, re.I):
        return said
    if not any(e.get("type") == "assistant" for e in events):
        return f"claude gave no answer at all: {said or stderr.strip()[-500:] or 'no output'}"
    return None


def skill_loaded(events, setup):
    full = SKILLS[setup]
    asked = {b["id"] for b in blocks(events, "assistant", "tool_use") if b["name"] == "Skill"
             and b["input"].get("skill") in (full, full.split(":")[1])}
    return any(b.get("tool_use_id") in asked and not b.get("is_error")
               for b in blocks(events, "user", "tool_result"))


def outside_calls(events, work):
    """Tool calls naming a path outside the case folder, for a person to read."""
    failed = {b.get("tool_use_id") for b in blocks(events, "user", "tool_result")
              if b.get("is_error")}
    flagged = []
    for b in blocks(events, "assistant", "tool_use"):
        if b["name"] == "Bash":
            command = str(b["input"].get("command", ""))
            try:
                words = shlex.split(command)
            except ValueError:
                words = command.split()
            # `--output=/x`, `HEAD:../x` and `>/x` hide a path inside a word.
            paths = [p for w in words for p in re.split(r"[=:;|&<>()]", w)]
        else:
            paths = [str(b["input"].get(k, "")) for k in
                     ("file_path", "path") + (("pattern",) if b["name"] == "Glob" else ())]
        for p in paths:
            if p == "/dev/null":
                continue
            full = (work / p).resolve()
            if p.startswith(("~", "$")) or not (full == work or work in full.parents):
                flagged.append({"tool": b["name"], "input": b["input"],
                                "blocked": b["id"] in failed})
                break
    return flagged


def folder_state(work):
    """Anything that changes when a file, the staged change or a commit changes."""
    def git(*args):
        return subprocess.run(["git", "-c", "core.fsmonitor=false", *args], cwd=work,
                              capture_output=True, text=True, errors="replace").stdout
    return {"head": git("rev-parse", "HEAD"), "staged": git("diff", "--cached", "--raw", "--abbrev=40"),
            "unstaged": git("diff", "--no-ext-diff"), "untracked": git("ls-files", "--others")}


# --- the batch ---------------------------------------------------------------

def write(path, record):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, indent=1) + "\n")
    tmp.replace(path)


def runs_folder(round_no):
    return {1: RUNS, 2: RUNS_V2, 3: RUNS_V3}[round_no]


def records(round_no=1):
    return [json.loads(p.read_text())
            for p in sorted(runs_folder(round_no).glob("*/*/attempt_*/record.json"))]


def prepare(case, setup, temp, round_no):
    """Build the case folder. Returns (folder, full prompt)."""
    prompt_file, four_file = TEXTS[round_no]
    extra = () if round_no == 1 else ((HERE / prompt_file).read_text(),)
    if round_no == 3:
        extra += (plant,)                           # the same omissions, fewer marks
    work = build(case, temp, *extra)
    return work, build_prompt(setup, (work.parent / "prompt.txt").read_text(),
                              (HERE / four_file).read_text())


def finished(setup, case_id, round_no=1):
    """Valid once, or invalid twice. Stopped attempts are not answers."""
    mine = [r["status"] for r in records(round_no)
            if (r["setup"], r["case"]) == (setup, case_id)]
    return "valid" in mine or mine.count("invalid") >= 2


def attempt(case, setup, plugin, version, round_no=1):
    folder = runs_folder(round_no) / setup / case["case"]
    n = 1 + max((int(p.name.split("_")[1]) for p in folder.glob("attempt_*")), default=0)
    out = folder / f"attempt_{n}"
    out.mkdir(parents=True)
    # Written first and charged in full, so a crash here cannot hide spending.
    record = {"case": case["case"], "setup": setup, "attempt": n, "status": "started",
              "reason": "interrupted", "cost_usd": RUN_USD, "cost_known": False,
              "claude_version": version, "started": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    if round_no != 1:
        record["round"] = round_no
    write(out / "record.json", record)
    temp = temp_folder()
    try:
        work, prompt = prepare(case, setup, temp, round_no)
        before = folder_state(work)
        timed_out, problems, seconds = execute(claude_command(prompt, plugin), work, out, setup)
        after = folder_state(work)
        events = [parse_line(l) for l in (out / "transcript.jsonl").read_bytes().splitlines()]
        record.update(judge(events, setup, timed_out, problems, before != after,
                            (out / "stderr.txt").read_text(errors="replace"), round_no))
        record.update(seconds=seconds, outside_calls=outside_calls(events, work))
        if before != after:
            record["edits"] = {k: after[k] for k in after if after[k] != before[k]}
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    write(out / "record.json", record)
    return record


def judge(events, setup, timed_out, problems, edited, stderr, round_no=1):
    result = next((e for e in reversed(events) if e.get("type") == "result"), {})
    cost = result.get("total_cost_usd")
    out = {"cost_known": cost is not None,
           "answer": read_answer(str(result.get("result") or ""), round_no)}
    if cost is not None:
        out["cost_usd"] = cost
    elif not any(e.get("type") == "assistant" and not e.get("error") for e in events):
        out["cost_usd"] = 0.0                       # the model never replied
    else:
        out["cost_usd"] = RUN_USD                   # killed midway: assume the maximum
    if problems:
        return out | {"status": "stopped", "reason": "wrong setup: " + "; ".join(problems)}
    if error := service_error(events, stderr):
        return out | {"status": "stopped", "reason": error}
    reasons = []
    if timed_out:
        reasons.append("hit the time limit")
    if result.get("subtype") == "error_max_budget_usd":
        reasons.append("hit the cost limit")
    if out["answer"] is None:
        reasons.append("no readable JSON")
    if edited:
        reasons.append("edited a file")
    if setup in SKILLS and not skill_loaded(events, setup):
        reasons.append("skill did not load")
    return out | {"status": "invalid" if reasons else "valid", "reason": "; ".join(reasons)}


def run_batch(setup, cases, round_no=1):
    RUNS.mkdir(exist_ok=True)                       # one lock for all rounds
    lock = open(RUNS / ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("another batch is running; two at once could pass the cost limit")
    version, temp = claude_version(), temp_folder()
    print(f"claude {version}")
    try:
        plugin = package_plugin(setup, temp) if setup in SKILLS else None
        for case in cases:
            while not finished(setup, case["case"], round_no):
                # The limit covers all rounds together.
                spent = sum(r["cost_usd"] for n in TEXTS for r in records(n))
                if spent + RUN_USD > TOTAL_USD + 1e-9:
                    sys.exit(f"stopped: ${spent:.2f} spent, another run could pass ${TOTAL_USD:.2f}")
                r = attempt(case, setup, plugin, version, round_no)
                print(f"{setup} {r['case']} attempt {r['attempt']}: {r['status']} "
                      f"{r['reason']} ${r['cost_usd']:.3f} {r['seconds']}s"
                      + (f"  OUTSIDE CALLS: {len(r['outside_calls'])}" if r["outside_calls"] else ""),
                      flush=True)
                if r["status"] == "stopped":
                    sys.exit("stopped: this was not an answer and does not count as wrong. "
                             "Fix the cause, then run the same command again.")
    finally:
        shutil.rmtree(temp, ignore_errors=True)
        lock.close()


def dry_run(setup, cases, round_no=1):
    """Print each command. Temp folders are made fresh per run, so they are named here."""
    plugin = f"$PLUGINS/{SKILLS[setup].split(':')[0]}" if setup in SKILLS else None
    temp = temp_folder()
    try:
        for case in cases:
            _, prompt = prepare(case, setup, temp, round_no)
            print(f"# {setup} {case['case']}\ncd $WORK/{case['case']}/repo")
            print(shlex.join(claude_command(prompt, plugin)) + "\n")
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    print(f"# dry run: {len(cases)} command(s), nothing started")


def pick_cases(text, cases):
    """'case_01,case_04' or '1-10' or any mix."""
    want = set()
    for part in text.replace("case_", "").split(","):
        first, _, last = part.partition("-")
        want |= {f"case_{i:02d}" for i in range(int(first), int(last or first) + 1)}
    if missing := want - {c["case"] for c in cases}:
        sys.exit(f"no such case: {', '.join(sorted(missing))}")
    return [c for c in cases if c["case"] in want]


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run the verifier pilot.")
    ap.add_argument("--setup", choices="ABCD", default="A")
    ap.add_argument("--round", type=int, choices=sorted(TEXTS), default=1)
    ap.add_argument("--cases", help="such as 1-10 or case_01,case_04 "
                                    "(default: 1-10, or all 30 in round 3)")
    ap.add_argument("--dry-run", action="store_true", help="print the commands only")
    ap.add_argument("--yes", action="store_true", help="really run, and spend money")
    args = ap.parse_args(argv)
    cases = pick_cases(args.cases or DEFAULT_CASES[args.round],
                       json.loads((HERE / "cases.json").read_text()))
    if args.dry_run:
        dry_run(args.setup, cases, args.round)
    elif args.yes:
        run_batch(args.setup, cases, args.round)
    else:
        sys.exit(f"{len(cases)} case(s) in setup {args.setup} would call the model. "
                 "Add --yes to run, or --dry-run to look.")


if __name__ == "__main__":
    main()
