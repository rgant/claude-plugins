#!/usr/bin/env python3
"""Check that check_prose.py applies the two registers and finds ste_structural.py in lib/.

Each case runs the script as a subprocess. The run gets an empty HOME, so a copy of
ste_structural.py in the author's own ~/.claude cannot make a case pass.
"""

import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECKER = ROOT / "skills" / "prose-gate" / "check_prose.py"

RULE_LINE = re.compile(r"^\S+:\d+  (\S+)  \(", re.MULTILINE)
SPLIT_MARK = "== READ AND JUDGE =="

# A sentence of 30 words with no other rule to break, as an explanation and as an instruction.
LONG_EXPLANATION = (
    "The scheduler stores every pending record in a shared table, and the table grows slowly over time"
    " because each record keeps a copy of its payload for the audit trail."
)
LONG_INSTRUCTION = (
    "Run the migration script on the staging host, then copy the resulting file to the shared drive,"
    " and send the team a short note that lists every table the script changed."
)
# The docstring opens with an imperative and holds 22 words in one sentence.
LONG_DOCSTRING = '"""Return the parsed value and then store the same value in the shared cache so that every later reader can find it."""'


@dataclass
class Case:
    name: str
    text: str
    exit_code: int
    hard: set[str] = field(default_factory=set)
    soft: set[str] = field(default_factory=set)
    absent: set[str] = field(default_factory=set)
    message: bool = False


CASES = [
    Case("phrasal verb is advisory", "The job spins up a worker.\n", 0, soft={"PHRASAL-VERB"}),
    Case("plain verb with up is no phrasal verb", "The job sets the worker count up front.\n", 0, absent={"PHRASAL-VERB"}),
    Case("nominalization is advisory", "The job performs an analysis of the log.\n", 0, soft={"NOMINALIZATION"}),
    Case("perform with a plain noun is no nominalization", "The job performs the work.\n", 0, absent={"NOMINALIZATION"}),
    Case("passive in an explanation is advisory", "The file was deleted by the agent.\n", 0, soft={"PASSIVE"}),
    Case("irregular passive in an instruction is advisory", "Read the file that was written.\n", 0, soft={"PASSIVE"}),
    Case("un- verb is a passive", "The lock was unlocked.\n", 0, soft={"PASSIVE"}),
    Case("thrown is a passive", "The error is thrown by the parser.\n", 0, soft={"PASSIVE"}),
    Case("color after be is no passive", "The status light is red.\n", 0, absent={"PASSIVE"}),
    Case("hyphenated adjective is no passive", "The file is read-only, and the tool is built-in.\n", 0, absent={"PASSIVE"}),
    Case("adjective after be is no passive", "The file is large, and the flag is unused.\n", 0, absent={"PASSIVE"}),
    # The text holds a structural defect. Only ste_structural.py reports it.
    Case(
        "structural defect reported from lib/",
        "Each hook must run on the server, not only on the laptop.\n",
        1,
        hard={"NOT-JUST"},
    ),
    Case("long explanation is advisory", LONG_EXPLANATION + "\n", 0, soft={"LENGTH-READ"}, absent={"LENGTH"}),
    Case("long imperative is a violation", LONG_INSTRUCTION + "\n", 1, hard={"LENGTH"}, absent={"LENGTH-READ"}),
    Case("long sentence under a procedure heading", f"## Setup\n\n{LONG_EXPLANATION}\n", 1, hard={"LENGTH"}),
    Case("soft modal in an explanation is advisory", "A default would carry a credential.\n", 0, soft={"MODAL-READ"}, absent={"MODAL"}),
    Case("firm modal in an explanation is a violation", "You should restart the worker.\n", 1, hard={"MODAL"}),
    Case("soft modal in an instruction is a violation", "Run it and it would recover.\n", 1, hard={"MODAL"}, absent={"MODAL-READ"}),
    Case(
        "em dash in an explanation is advisory",
        "The cache — which holds every entry — expires after an hour.\n",
        0,
        soft={"EM-DASH-READ"},
        absent={"EM-DASH"},
    ),
    Case(
        "em dash in an instruction is a violation", "Run the build — then check the output.\n", 1, hard={"EM-DASH"}, absent={"EM-DASH-READ"}
    ),
    Case("semicolon in an explanation is a violation", "The cache expires; the queue drains.\n", 1, hard={"SEMICOLON"}),
    Case("pending is not a verb", "The commit runs even if there are pending reads.\n", 0, absent={"ING-VERB"}),
    Case(
        "-ing modifier after be is advisory",
        "The design and the plan are working documents.\n",
        0,
        soft={"ING-READ"},
        absent={"ING-VERB"},
    ),
    Case("progressive verb is a violation", "The worker is failing.\n", 1, hard={"ING-VERB"}, absent={"ING-READ"}),
    Case("progressive verb before a quote mark", 'The log says "the worker is failing" again.\n', 1, hard={"ING-VERB"}),
    Case("progressive verb with an object is a violation", "The hook is checking the queue.\n", 1, hard={"ING-VERB"}),
    Case("trailing -ing clause is a violation", "The hook runs first, ensuring the data stays valid.\n", 1, hard={"ING-VERB"}),
    Case("trailing -ing clause with a bare noun", "The worker retries, ensuring consistency.\n", 1, hard={"ING-VERB"}, absent={"ING-READ"}),
    Case("trailing -ing clause with a pronoun", "The worker retries, ensuring nothing breaks.\n", 1, hard={"ING-VERB"}),
    Case("progressive verb before code", "The loop is running `make`.\n", 1, hard={"ING-VERB"}, absent={"ING-READ"}),
    Case("a count of members is a violation", "The importer skips four source tables.\n", 1, hard={"COUNT"}),
    Case("a count of a unit is a quantity", "The client retries three requests.\n", 0, absent={"COUNT", "COUNT-READ"}),
    Case("both is advisory", "Both readers parse the header.\n", 0, soft={"COUNT-READ"}, absent={"COUNT"}),
    Case("a number before a verb is no count", "Step three is next. Version four has the fix.\n", 0, absent={"COUNT", "COUNT-READ"}),
    Case("a number before a word like as is no count", "Set the limit to five as the default.\n", 0, absent={"COUNT", "COUNT-READ"}),
    Case("both does not hide a later count", "Both readers parse the four source tables.\n", 1, hard={"COUNT"}),
    Case("a unit does not hide a later count", "The client retries both requests and skips three tables.\n", 1, hard={"COUNT"}),
    Case("the first plural is the counted noun", "The note wrapped over three lines belongs to the header.\n", 0, absent={"COUNT"}),
    Case("a count in a message is advisory", "I fixed four source tables.\n", 0, soft={"COUNT-READ"}, absent={"COUNT"}, message=True),
    Case(
        "a parenthetical counts its words",
        "Run the job (on the staging host after the nightly backup finishes and the cache is cold) before noon today for the team.\n",
        1,
        hard={"LENGTH"},
    ),
    Case(
        "a fence nested in a list is code",
        "- a\n  - b\n    ```sh\n\n    The cache should be warm; it is simply robust.\n\n    ```\n",
        0,
        absent={"MODAL", "SEMICOLON", "SLOP"},
    ),
    Case(
        "a tab-indented fence is code",
        "- a\n\t```sh\n\tThe cache should be warm; it is simply robust.\n\t```\n",
        0,
        absent={"MODAL", "SEMICOLON", "SLOP"},
    ),
    Case(
        "a long fence holds a short fence",
        "The cache is per user.\n\n````markdown\n```suggestion\nx = 1; y = 2 should fail\n```\n````\n",
        0,
        absent={"MODAL", "SEMICOLON"},
    ),
    Case("noun opener is an explanation", "Name collisions would break the registry.\n", 0, soft={"MODAL-READ"}, absent={"MODAL"}),
    Case(
        "frontmatter is not prose",
        "---\nname: demo\ndescription: you should run it\n---\n\nThe cache is per user.\n",
        0,
        absent={"MODAL"},
    ),
    Case(
        "warning callout is a procedure",
        "> [!WARNING]\n> The command deletes the branch and every tag in the remote repository,"
        " so a mistake here can cost a full day of work to recover.\n",
        1,
        hard={"LENGTH"},
    ),
    Case(
        "a callout ends with the quote", "> [!WARNING]\n> Run it.\n" + LONG_EXPLANATION + "\n", 0, soft={"LENGTH-READ"}, absent={"LENGTH"}
    ),
    Case(
        "callout text on the opening line is a procedure",
        "> [!WARNING] Run the cleanup script, then remove every branch and tag that the migration created"
        " in the remote repository of the project today.\n",
        1,
        hard={"LENGTH"},
    ),
    Case(
        "a procedure reports a double modal once",
        "Run it, you should wait, and it would recover.\n",
        1,
        hard={"MODAL"},
    ),
    Case("a bold line does not set the register", f"**Setup**\n\n{LONG_EXPLANATION}\n", 0, soft={"LENGTH-READ"}, absent={"LENGTH"}),
    Case("present perfect is a violation", "The team has built the tests.\n", 1, hard={"PRESENT-PERFECT"}),
    Case("past perfect is not present perfect", "The team had built the tests.\n", 0, absent={"PRESENT-PERFECT"}),
    Case(
        "unreal past is not present perfect",
        "The variables would have been documented in the first PR.\n",
        0,
        soft={"MODAL-READ"},
        absent={"PRESENT-PERFECT"},
    ),
    Case(
        "negated unreal past is not present perfect",
        "The job would not have built the image.\n",
        0,
        soft={"MODAL-READ"},
        absent={"PRESENT-PERFECT"},
    ),
    Case("adverb inside a present perfect", "The team has not yet started the build.\n", 1, hard={"PRESENT-PERFECT"}),
    Case(
        "modal and adverb before have is not present perfect",
        "The tool would also have been slow.\n",
        0,
        soft={"MODAL-READ"},
        absent={"PRESENT-PERFECT"},
    ),
    Case(
        "message instruction keeps the ban on present perfect",
        "## Steps\n\nInstall the tool that has been built.\n",
        1,
        hard={"PRESENT-PERFECT"},
        message=True,
    ),
    Case("noun after has is not a perfect", "The service has speed limits.\n", 0, absent={"PRESENT-PERFECT"}),
    Case(
        "procedure keeps the past perfect",
        "## Steps\n\nRun the suite after the team had built the image.\n",
        1,
        hard={"PRESENT-PERFECT"},
    ),
    Case("message can use present perfect", "I have requested edit access.\n", 0, absent={"PRESENT-PERFECT"}, message=True),
    Case("message explanation can use should", "Yes, you should flag it.\n", 0, absent={"MODAL"}, message=True),
    Case("message keeps the ban on may", "They may not want a call.\n", 1, hard={"MODAL"}, message=True),
    Case("message instruction keeps the ban on should", "Run the tests and you should see a pass.\n", 1, hard={"MODAL"}, message=True),
]


def run(args: list[str], text: str = "", cwd: Path | None = None) -> tuple[str, int]:
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home)
        proc = subprocess.run(
            [sys.executable, str(CHECKER), *args],
            input=text,
            capture_output=True,
            text=True,
            env=env,
            cwd=cwd,
        )
    return proc.stdout + proc.stderr, proc.returncode


def git(repo: Path, *args: str) -> None:
    """Run git in the scratch repository with its own identity, so no user config or signing applies."""
    _ = subprocess.run(
        ["git", "-c", "user.name=prose-gate test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false", *args],
        cwd=repo,
        check=True,
        capture_output=True,
    )


def stacked_repo(folder: Path) -> Path:
    """Build `main`, a `parent` branch on it, and a `child` branch on `parent`. Each branch adds one flawed file."""
    repo = folder / "repo"
    repo.mkdir()
    git(repo, "init", "--quiet", "--initial-branch=main")
    (repo / "base.md").write_text("The service reads one table.\n", encoding="utf-8")
    git(repo, "add", "base.md")
    git(repo, "commit", "--quiet", "-m", "base")
    git(repo, "switch", "--quiet", "-c", "parent")
    (repo / "parent.md").write_text("The importer skips four source tables.\n", encoding="utf-8")
    git(repo, "add", "parent.md")
    git(repo, "commit", "--quiet", "-m", "parent")
    git(repo, "switch", "--quiet", "-c", "child")
    (repo / "child.md").write_text("The exporter writes three output files.\n", encoding="utf-8")
    git(repo, "add", "child.md")
    git(repo, "commit", "--quiet", "-m", "child")
    return repo


def stacked_branch_results() -> list[bool]:
    """A run against `main` reports the parent's lines too. A run against the parent reports the child's lines alone."""
    results: list[bool] = []
    with tempfile.TemporaryDirectory() as folder:
        repo = stacked_repo(Path(folder))
        output, code = run(["--base", "main"], cwd=repo)
        ok = code == 1 and "parent.md:1" in output and "child.md:1" in output
        results.append(verdict("main as base includes the parent branch", ok, output))
        output, code = run(["--base", "parent"], cwd=repo)
        ok = code == 1 and "child.md:1" in output and "parent.md" not in output
        results.append(verdict("parent as base reports the child branch alone", ok, output))
    return results


def rules_of(output: str) -> tuple[set[str], set[str]]:
    """Return the rules under VIOLATIONS and the rules under READ AND JUDGE."""
    hard_part, _, soft_part = output.partition(SPLIT_MARK)
    return set(RULE_LINE.findall(hard_part)), set(RULE_LINE.findall(soft_part))


def verdict(name: str, ok: bool, output: str) -> bool:
    print(f"{'ok ' if ok else 'FAIL'} {name}")
    if not ok:
        print(output)
    return ok


def main() -> None:
    results: list[bool] = []
    for case in CASES:
        output, code = run(["--stdin", "--message"] if case.message else ["--stdin"], case.text)
        hard, soft = rules_of(output)
        ok = code == case.exit_code and case.hard <= hard and case.soft <= soft and not (case.absent & (hard | soft))
        results.append(verdict(case.name, ok, output))

    with tempfile.TemporaryDirectory() as folder:
        source = Path(folder) / "sample.py"
        source.write_text(f"def f() -> None:\n    {LONG_DOCSTRING}\n", encoding="utf-8")
        output, code = run(["--files", str(source)])
    hard, _ = rules_of(output)
    results.append(verdict("long docstring imperative is a violation", code == 1 and "LENGTH" in hard, output))
    results += stacked_branch_results()

    failures = results.count(False)
    print("ALL PASS" if not failures else f"FAILURES: {failures}")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
