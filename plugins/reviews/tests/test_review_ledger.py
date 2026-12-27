#!/usr/bin/env python3
"""Run `review_ledger.py` as a review runs it, against a ledger in a temporary folder.

The gate must print `off` until the user turns Gemini on, decide the same way for one commit, send
each change to Gemini, and pick about `SAMPLE_RATE` of the changes that are not risky for a second
Claude pass. `add` and `outcome`
must refuse an id that the ledger does not hold. The report must count a confirmed finding as
unique only when no confirmed finding from another source links to it, and it must skip a line that
does not parse.

Run: uv run --no-project --python ">=3.14" plugins/reviews/tests/test_review_ledger.py
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "review_ledger.py"
SHA = "abcdef1234567890abcdef1234567890abcdef12"
REVIEW = ["--repo", "acme/app", "--pr", "7", "--sha", SHA]

SPEC = importlib.util.spec_from_file_location("review_ledger", SCRIPT)
assert SPEC and SPEC.loader
LEDGER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LEDGER)


GEMINI_RAN = ("--source", "gemini", "--result", "ran", "--findings", "0")


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def run(data: Path, *args: str, gemini: bool = True, stdin: str = "") -> subprocess.CompletedProcess[str]:
    env = dict(os.environ, CLAUDE_PLUGIN_DATA=str(data))
    env.pop(LEDGER.OPT_IN, None)
    if gemini:
        env[LEDGER.OPT_IN] = "on"
    command = ["uv", "run", "--no-project", "--quiet", "--python", ">=3.14", str(SCRIPT), *args]
    return subprocess.run(command, env=env, input=stdin, capture_output=True, text=True, check=False)


def ledger(data: Path, *args: str, stdin: str = "") -> str:
    done = run(data, *args, stdin=stdin)
    check(done.returncode == 0, f"{args[0]} exits {done.returncode}: {done.stderr}")
    return done.stdout.strip()


def records(data: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in (data / "review-ledger.jsonl").read_text(encoding="utf-8").splitlines()]


def second_opinion() -> str:
    guide = (SCRIPT.parent.parent / "guides" / "review-checks.md").read_text(encoding="utf-8")
    return guide.partition("\n## Second opinion\n")[2]


def test_gate(data: Path) -> None:
    check(ledger(data, "gate", *REVIEW, "--risk", "database") == "risk", "a risky change does not get Gemini")
    check(records(data)[-1]["reason"] == "risk", f"gate record: {records(data)[-1]}")
    # A rerun that leaves out the risk areas keeps them, so the answer for the commit stays the same.
    check(ledger(data, "gate", *REVIEW) == "risk", "a rerun drops the risk")

    off = run(data, "gate", *REVIEW, "--risk", "auth", gemini=False)
    check(off.stdout.strip() == "off" and records(data)[-1]["reason"] == "off", f"Gemini runs while it is off: {off.stdout!r}")

    # After Gemini ran on a commit, a repeat review of that commit does not spend the quota again.
    ledger(data, "status", *REVIEW, "--source", "claude-first", "--result", "ran", "--findings", "0")
    check(ledger(data, "gate", *REVIEW) == "risk", "a Claude pass counts as a Gemini run")
    ledger(data, "status", *REVIEW, *GEMINI_RAN)
    check(ledger(data, "gate", *REVIEW, "--risk", "database") == "done", "a commit that Gemini reviewed gets Gemini again")
    # The reruns print `off` and `done`, so the review counts by the gate that decided.
    check(json.loads(ledger(data, "report", "--json"))["gate"] == {"risk": 1}, "a rerun changes the gate count")
    printed = {"risk", "off", "done"}

    sha = "f00d" * 10
    keys = {LEDGER.sampled(f"acme/app#{n}@{sha}"): n for n in range(50)}
    for picked, word in ((True, "sample"), (False, "gemini")):
        args = ("gate", "--repo", "acme/app", "--pr", str(keys[picked]), "--sha", sha)
        check(ledger(data, *args) == word, f"a key that sampled() gives {picked} does not print {word}")
        check(ledger(data, *args) == word, "one commit gets two answers")
        printed.add(word)
    picks = [LEDGER.sampled(f"acme/app#{n}@{sha}") for n in range(2000)]
    share = picks.count(True) / len(picks)
    check(abs(share - LEDGER.SAMPLE_RATE) < 0.05, f"the gate picks {share:.2f} of changes, not {LEDGER.SAMPLE_RATE}")
    step_two = second_opinion().partition("\n2. ")[2].partition("\n3. ")[0]
    check(all(f"`{word}`" in step_two for word in printed), f"the guide does not explain each word that the gate prints: {printed}")


def test_report(data: Path) -> None:
    first = ledger(data, "add", *REVIEW, "--source", "claude-first", "--finding", "Stale runbook", "--verdict", "confirmed")
    check(first == "acme/app#7@abcdef1-1", f"the first id is {first}")
    ledger(data, "add", *REVIEW, "--source", "gemini", "--finding", "Runbook flag", "--verdict", "confirmed", "--same-as", first)
    alone = ledger(data, "add", *REVIEW, "--source", "gemini", "--finding", "Race in retry", "--verdict", "confirmed")
    ledger(data, "add", *REVIEW, "--source", "gemini", "--finding", "-", "--verdict", "rejected", stdin="$(rm -rf /) -x\n")
    check(records(data)[-1]["finding"] == "$(rm -rf /) -x", f"stdin text: {records(data)[-1]['finding']!r}")
    check(records(data)[-1]["same_as"] == "", f"an absent link is not the empty string: {records(data)[-1]}")
    empty = run(data, "add", *REVIEW, "--source", "gemini", "--finding", "-", "--verdict", "confirmed", stdin=" \n")
    check(empty.returncode == 1 and "empty" in empty.stderr, f"empty finding: exit {empty.returncode}, {empty.stderr!r}")
    unposted = ledger(data, "add", *REVIEW, "--source", "claude-first", "--finding", "No outcome", "--verdict", "confirmed")
    ledger(data, "outcome", "--id", first, "--posted", "yes")
    ledger(data, "outcome", "--id", alone, "--posted", "no")
    ledger(data, "status", *REVIEW, "--source", "gemini", "--result", "failed", "--detail", "quota")
    with (data / "review-ledger.jsonl").open("a", encoding="utf-8") as file:
        file.write("not json\n")

    report = json.loads(ledger(data, "report", "--json"))
    sources = report["sources"]
    check(sources["claude-first"]["unique"] == 1, f"a linked finding counts as unique: {sources['claude-first']}")
    check(sources["gemini"]["confirmed"] == 2 and sources["gemini"]["unique"] == 1, f"gemini: {sources['gemini']}")
    check(sources["gemini"]["rejected"] == 1, f"gemini: {sources['gemini']}")
    check(sources["gemini"]["dropped"] == 1, f"a finding posted no is not dropped: {sources['gemini']}")
    # A skipped `outcome` step must show, or the report would read as zero drops.
    check(sources["claude-first"]["no_outcome"] == 1, f"{unposted} has no outcome: {sources['claude-first']}")
    check(sources["gemini"]["no_outcome"] == 1, f"gemini: {sources['gemini']}")
    check(report["passes"]["gemini"] == {"failed": 1}, f"passes: {report['passes']}")
    check(report["bad_lines"] == 1, f"bad lines: {report['bad_lines']}")
    check("gemini" in ledger(data, "report"), "the text report does not name the sources")


def test_linked_findings(data: Path) -> None:
    def add(source: str, verdict: str = "confirmed", same_as: str = "") -> str:
        link = ("--same-as", same_as) if same_as else ()
        return ledger(data, "add", *REVIEW, "--source", source, "--finding", "A", "--verdict", verdict, *link)

    def unique() -> dict[str, int]:
        sources = json.loads(ledger(data, "report", "--json"))["sources"]
        return {source: counts["unique"] for source, counts in sources.items()}

    # The last finding links to a finding of its own source, and only the chain reaches `claude-first`.
    second = add("claude-second", same_as=add("claude-first"))
    add("claude-second", same_as=second)
    check(unique() == {"claude-first": 0, "claude-second": 0, "gemini": 0}, f"a chain leaves a unique finding: {unique()}")
    # A rejected finding still says which defect it repeats.
    add("gemini", same_as=add("claude-second", "rejected", add("claude-first")))
    check(unique() == {"claude-first": 0, "claude-second": 0, "gemini": 0}, f"a rejected link breaks a chain: {unique()}")
    # One source that repeats itself, and a source that only rejected the defect, are no second source.
    add("gemini", same_as=add("gemini"))
    add("claude-second", "rejected", add("claude-first"))
    check(unique() == {"claude-first": 1, "claude-second": 0, "gemini": 2}, f"one source counts as two: {unique()}")


def test_unknown_id(data: Path) -> None:
    """A mistyped id would count a shared defect as unique, so the script refuses it."""
    ledger(data, "add", *REVIEW, "--source", "claude-first", "--finding", "A", "--verdict", "confirmed")
    linked = run(data, "add", *REVIEW, "--source", "gemini", "--finding", "A", "--verdict", "confirmed", "--same-as", "typo")
    check(linked.returncode == 1 and "typo" in linked.stderr, f"--same-as typo: exit {linked.returncode}, {linked.stderr!r}")
    posted = run(data, "outcome", "--id", "typo", "--posted", "yes")
    check(posted.returncode == 1 and "typo" in posted.stderr, f"--id typo: exit {posted.returncode}, {posted.stderr!r}")
    check(len(records(data)) == 1, f"a refused command wrote a record: {records(data)}")


def missing(data: Path) -> dict[str, int]:
    return json.loads(ledger(data, "report", "--json"))["missing"]


def test_missing_passes(data: Path) -> None:
    """A gate that called for a pass with no record after it is a pass that never happened."""
    ledger(data, "gate", *REVIEW, "--risk", "iam")
    check(missing(data) == {"claude-first": 1, "claude-second": 0, "gemini": 1}, f"a skipped pass does not show: {missing(data)}")
    run(data, "gate", *REVIEW, gemini=False)
    check(missing(data)["gemini"] == 1, "a later gate hides a skipped Gemini run")
    ledger(data, "status", *REVIEW, *GEMINI_RAN)
    check(missing(data) == {"claude-first": 1, "claude-second": 0, "gemini": 0}, f"a Gemini run counts as missing: {missing(data)}")

    # A status record from before the gate does not cover the gate.
    path = data / "review-ledger.jsonl"
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    path.write_text("".join(json.dumps(row | {"at": f"2026-01-0{i + 1}T00:00:00+00:00"}) + "\n" for i, row in enumerate(rows[::-1])))
    check(missing(data)["gemini"] == 1, "a status before the gate covers it")


def test_gate_without_passes(data: Path) -> None:
    """A report counts no pass for an early gate record, which names no passes and asked for no status."""
    early = {"at": "2026-01-01T00:00:00+00:00", "kind": "gate", "review": "r", "reason": "sample", "risks": []}
    (data / "review-ledger.jsonl").write_text(json.dumps(early) + "\n", encoding="utf-8")
    check(missing(data) == {"claude-first": 0, "claude-second": 0, "gemini": 0}, f"an early gate: {missing(data)}")


def test_missing_second_pass(data: Path) -> None:
    sha = "f00d" * 10
    number = next(n for n in range(50) if LEDGER.sampled(f"acme/app#{n}@{sha}"))
    review = ("--repo", "acme/app", "--pr", str(number), "--sha", sha)
    ledger(data, "gate", *review)
    ledger(data, "add", *review, "--source", "claude-first", "--finding", "A", "--verdict", "confirmed")
    check(missing(data) == {"claude-first": 0, "claude-second": 1, "gemini": 1}, f"after one finding: {missing(data)}")
    # A clean second pass leaves no finding, so only its status shows that it ran.
    ledger(data, "status", *review, "--source", "claude-second", "--result", "ran", "--findings", "0")
    check(missing(data) == {"claude-first": 0, "claude-second": 0, "gemini": 1}, f"a clean pass counts as missing: {missing(data)}")


def test_status(data: Path) -> None:
    short = run(data, "status", *REVIEW, "--source", "gemini", "--result", "ran", "--findings", "1")
    message = "the ledger holds 0 findings of gemini since the last gate, not 1. Record each one with `add` first.\n"
    check((short.returncode, short.stderr) == (1, message), f"an unrecorded finding: exit {short.returncode}, {short.stderr!r}")
    negative = run(data, "status", *REVIEW, "--source", "gemini", "--result", "ran", "--findings", "-1")
    check(negative.stderr == message.replace("not 1", "not -1"), f"a negative count: {negative.stderr!r}")
    for args in (("--result", "ran"), ("--result", "failed", "--findings", "0")):
        done = run(data, "status", *REVIEW, "--source", "gemini", *args)
        check(done.stderr == "give --findings with the result ran, and only then\n", f"{args}: {done.stderr!r}")
    ledger(data, "add", *REVIEW, "--source", "gemini", "--finding", "A", "--verdict", "rejected")
    # Two calls for one run count once.
    for _ in range(2):
        ledger(data, "status", *REVIEW, "--source", "gemini", "--result", "ran", "--findings", "1", "--model", "Gemini X")
    # A second review of the commit starts with a gate, so a finding of the first does not cover it.
    ledger(data, "gate", *REVIEW, "--risk", "iam")
    repeat = run(data, "status", *REVIEW, "--source", "gemini", "--result", "ran", "--findings", "1")
    check((repeat.returncode, repeat.stderr) == (1, message), f"an old finding covers a new one: {repeat.stderr!r}")
    old = {"at": "2026-01-01T00:00:00+00:00", "kind": "status", "review": "r", "gemini": "failed", "detail": ""}
    with (data / "review-ledger.jsonl").open("a", encoding="utf-8") as file:
        file.write(json.dumps(old) + "\n")
    report = json.loads(ledger(data, "report", "--json"))
    check(report["passes"]["gemini"] == {"ran": 1, "failed": 1}, f"passes: {report['passes']}")
    check(report["gemini_models"] == {"Gemini X": 1}, f"models: {report['gemini_models']}")
    check(report["bad_lines"] == 0, "an early status record does not parse")


def test_guide_names(_data: Path) -> None:
    """The guide tells the model which values to pass, so each list there must match the script."""
    section = second_opinion()
    step_one = section.partition("\n1. ")[2].partition("\n2. ")[0]
    risks = tuple(re.findall(r"^ {3}- `([a-z-]+)`", step_one, flags=re.MULTILINE))
    check(risks == LEDGER.RISKS, f"the guide lists the risk areas {risks}, the script {LEDGER.RISKS}")
    for names in (LEDGER.SOURCES, LEDGER.VERDICTS, LEDGER.RESULTS, (LEDGER.OPT_IN,)):
        missing = [name for name in names if f"`{name}" not in section]
        check(not missing, f"the guide does not name {missing}")


def test_review_key(data: Path) -> None:
    """A short hash would give one commit a second key, so the script takes only the full hash."""
    done = run(data, "gate", "--repo", "acme/app", "--pr", "7", "--sha", SHA[:7])
    check(done.returncode != 0 and "40" in done.stderr, f"a short hash: exit {done.returncode}, {done.stderr!r}")
    upper = ledger(data, "gate", "--repo", "Acme/App", "--pr", "7", "--sha", SHA.upper())
    check(upper == ledger(data, "gate", *REVIEW), "case changes the gate answer")
    check(records(data)[0]["review"] == records(data)[1]["review"], "case changes the review key")
    check(run(data, "report", "--since", "12/15/2026").returncode != 0, "a --since that is not a date is accepted")


def test_damaged_ledger(data: Path) -> None:
    path = data / "review-ledger.jsonl"
    damaged = (
        '{"kind": "finding", "id": "x"}',
        '{"kind": ["gate"], "review": "r"}',
        '{"kind": "gate", "review": "r", "reason": "risk"}',
        '{"kind": "gate", "trunc',
    )
    path.write_text("\n".join(damaged), encoding="utf-8")
    ledger(data, "add", *REVIEW, "--source", "gemini", "--finding", "Race", "--verdict", "confirmed")
    report = json.loads(ledger(data, "report", "--json"))
    check(report["sources"]["gemini"]["confirmed"] == 1, f"the record after a cut line is lost: {report}")
    check(report["bad_lines"] == len(damaged), f"bad lines: {report['bad_lines']}")


def test_parallel_ids(data: Path) -> None:
    """A review can record its findings with calls that run at once, so each call must get its own id."""
    env = dict(os.environ, CLAUDE_PLUGIN_DATA=str(data))
    command = ["uv", "run", "--no-project", "--quiet", "--python", ">=3.14", str(SCRIPT), "add", *REVIEW]
    calls = [
        subprocess.Popen(
            [*command, "--source", "gemini", "--finding", f"F{n}", "--verdict", "confirmed"], env=env, stdout=subprocess.PIPE, text=True
        )
        for n in range(8)
    ]
    ids = [call.communicate()[0].strip() for call in calls]
    check(len(set(ids)) == len(ids), f"calls at once share an id: {sorted(ids)}")


def test_since_and_repeats(data: Path) -> None:
    path = data / "review-ledger.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    old = {"at": "2026-01-01T12:00:00+00:00", "kind": "finding", "review": "r", "id": "r-1"}
    path.write_text(json.dumps(old | {"source": "claude-first", "finding": "A", "verdict": "confirmed", "same_as": None}) + "\n")
    ledger(data, "add", *REVIEW, "--source", "gemini", "--finding", "A again", "--verdict", "confirmed", "--same-as", "r-1")
    ledger(data, "gate", *REVIEW)
    ledger(data, "gate", *REVIEW)
    report = json.loads(ledger(data, "report", "--json", "--since", "2026-06-01"))
    check(report["sources"]["claude-first"]["confirmed"] == 0, f"--since keeps an old record: {report['sources']}")
    check(report["sources"]["gemini"]["unique"] == 0, f"a link to an old record makes a unique finding: {report['sources']}")
    check(sum(report["gate"].values()) == 1, f"a repeated gate counts twice: {report['gate']}")


def main() -> None:
    tests = (
        test_gate,
        test_report,
        test_linked_findings,
        test_unknown_id,
        test_missing_passes,
        test_gate_without_passes,
        test_missing_second_pass,
        test_status,
        test_guide_names,
        test_review_key,
        test_damaged_ledger,
        test_parallel_ids,
        test_since_and_repeats,
    )
    for test in tests:
        with tempfile.TemporaryDirectory() as tmp:
            test(Path(tmp))
    print("ALL PASS")


if __name__ == "__main__":
    main()
