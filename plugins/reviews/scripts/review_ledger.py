#!/usr/bin/env python3
"""Decide when a PR review gets a Gemini pass, and record what each review pass finds.

Gemini reviews only when the user sets `REVIEWS_GEMINI=on`, because each Gemini review sends code of
the repository to Google. With it on, Gemini reviews each pull request. The gate also picks the share
`SAMPLE_RATE` of the changes that are not risky for a second Claude pass, from a seed that the commit
sets. The ledger can then compare the value of a second pass with the value of a second model. A
rerun on one commit keeps the risk areas of the earlier runs, so the answer stays the same while the
opt-in does. After Gemini ran on a commit, the gate prints `done`, so a repeat review does not spend
the quota again.

The ledger is JSON Lines in the data folder of the plugin. `gate`, `add`, `outcome` and `status`
each append one record and never rewrite the file. An append first ends a cut last line, so an
interrupted write loses only its own record. Each command holds a lock file while it runs, so two
commands that run at once cannot take one finding id.

Each review pass records a `status`, so a pass that found nothing differs from a pass that never ran.
A pass that ran gives its count of findings, and `status` refuses a count over the findings that the
ledger holds since the last gate of the review, so a finding that nobody recorded shows at once.

`report` only reads. It shows, for each source, how many findings it confirmed and how many no other
source found. That count is the measure of what a second pass or a second model adds. It also shows
the last result of each pass, and each pass that a gate called for and that left no record.

Run: uv run --no-project --quiet --python ">=3.14" review_ledger.py <command> --help
"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import TypedDict

# The share of the changes with no risk area that also get a second Claude pass.
SAMPLE_RATE = 0.25
OPT_IN = "REVIEWS_GEMINI"
RISKS = ("database", "iam", "auth", "secrets", "security")
SOURCES = ("claude-first", "claude-second", "gemini")
VERDICTS = ("confirmed", "rejected", "unverified")
RESULTS = ("ran", "failed", "skipped-size", "skipped-quota")
# The passes that each word of the gate calls for.
PASSES = {
    "off": ("claude-first",),
    "done": ("claude-first",),
    "gemini": ("claude-first", "gemini"),
    "risk": ("claude-first", "gemini"),
    "sample": SOURCES,
}
FALLBACK_DATA = Path.home() / ".claude" / "plugins" / "data" / "reviews-rgant"
# The fields that each kind of record needs. A record without them counts as a bad line.
REQUIRED = {
    "gate": ("at", "review", "reason"),
    "finding": ("at", "review", "id", "source", "verdict"),
    "outcome": ("at", "id", "posted"),
    "status": ("at", "review", "source", "result"),
}


class Summary(TypedDict):
    sources: dict[str, dict[str, int]]
    gate: dict[str, int]
    passes: dict[str, dict[str, int]]
    missing: dict[str, int]
    gemini_models: dict[str, int]
    bad_lines: int


def ledger_path() -> Path:
    data = os.environ.get("CLAUDE_PLUGIN_DATA") or str(FALLBACK_DATA)
    return Path(data) / "review-ledger.jsonl"


def full_sha(value: str) -> str:
    """Take only a full hash, because a short hash and a full hash would give one commit two keys."""
    sha = value.lower()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise argparse.ArgumentTypeError(f"give the full 40-character commit hash, not {value!r}")
    return sha


def review_key(args: argparse.Namespace) -> str:
    return f"{args.repo}#{args.pr}@{args.sha}"


@contextmanager
def locked() -> Iterator[None]:
    path = ledger_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with (path.parent / "review-ledger.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def append(record: dict[str, object]) -> None:
    path = ledger_path()
    record = {"at": datetime.now(UTC).isoformat(timespec="seconds"), **record}
    # A write that stopped part way leaves a line with no newline. End it, so this record starts on
    # a line of its own.
    cut = False
    if path.exists() and path.stat().st_size > 0:
        with path.open("rb") as tail:
            tail.seek(-1, os.SEEK_END)
            cut = tail.read(1) != b"\n"
    with path.open("a", encoding="utf-8") as file:
        file.write(("\n" if cut else "") + json.dumps(record) + "\n")


def read_ledger() -> tuple[list[dict[str, object]], int]:
    """Return the records that parse, and the count of lines that do not."""
    path = ledger_path()
    if not path.exists():
        return [], 0
    rows: list[dict[str, object]] = []
    bad = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except ValueError:
            bad += 1
            continue
        kind = row.get("kind") if isinstance(row, dict) else None
        # An early status record holds the result of a Gemini run in the field `gemini`.
        if kind == "status" and "gemini" in row:
            row = {"source": "gemini", "result": row["gemini"], **row}
        if isinstance(kind, str) and kind in REQUIRED and all(key in row for key in REQUIRED[kind]):
            rows.append(row)
        else:
            bad += 1
    return rows, bad


def sampled(key: str) -> bool:
    """Pick the share `SAMPLE_RATE` of review keys, the same way on every run."""
    digest = hashlib.sha256(key.encode()).hexdigest()
    return int(digest[:15], 16) / 16**15 < SAMPLE_RATE


def gemini_on() -> bool:
    return os.environ.get(OPT_IN, "").strip().lower() in {"on", "1", "true", "yes"}


def finding_ids() -> set[str]:
    rows, _ = read_ledger()
    return {str(row["id"]) for row in rows if row["kind"] == "finding"}


def gate(args: argparse.Namespace) -> str:
    key = review_key(args)
    rows, _ = read_ledger()
    earlier = (row.get("risks") for row in rows if row["kind"] == "gate" and row["review"] == key)
    risks = sorted(set(args.risk or []).union(*(set(r) for r in earlier if isinstance(r, list))))
    if not gemini_on():
        reason = "off"
    elif any(row["kind"] == "status" and row["review"] == key and (row["source"], row["result"]) == ("gemini", "ran") for row in rows):
        reason = "done"
    elif risks:
        reason = "risk"
    else:
        reason = "sample" if sampled(key) else "gemini"
    append({"kind": "gate", "review": key, "reason": reason, "risks": risks, "passes": PASSES[reason]})
    return reason


def add(args: argparse.Namespace) -> str:
    key = review_key(args)
    rows, _ = read_ledger()
    if args.same_as and args.same_as not in {str(row["id"]) for row in rows if row["kind"] == "finding"}:
        sys.exit(f"no finding has the id {args.same_as!r}")
    text = (sys.stdin.read() if args.finding == "-" else args.finding).strip()
    if not text:
        sys.exit("the finding text is empty")
    number = 1 + sum(1 for row in rows if row.get("kind") == "finding" and row.get("review") == key)
    finding_id = f"{args.repo}#{args.pr}@{args.sha[:7]}-{number}"
    append(
        {
            "kind": "finding",
            "review": key,
            "id": finding_id,
            "source": args.source,
            "finding": text,
            "verdict": args.verdict,
            "same_as": args.same_as or "",
        }
    )
    return finding_id


def outcome(args: argparse.Namespace) -> str:
    if args.id not in finding_ids():
        sys.exit(f"no finding has the id {args.id!r}")
    append({"kind": "outcome", "id": args.id, "posted": args.posted == "yes"})
    return ""


def status(args: argparse.Namespace) -> str:
    key = review_key(args)
    if (args.result == "ran") != (args.findings is not None):
        sys.exit("give --findings with the result ran, and only then")
    if args.findings is not None:
        # Each review of a commit starts with a gate, so a finding before the last gate is from an
        # earlier review.
        held = 0
        for row in read_ledger()[0]:
            if row.get("review") != key:
                continue
            if row["kind"] == "gate":
                held = 0
            elif row["kind"] == "finding" and row["source"] == args.source:
                held += 1
        if not 0 <= args.findings <= held:
            sys.exit(
                f"the ledger holds {held} findings of {args.source} since the last gate, not {args.findings}. "
                "Record each one with `add` first."
            )
    append(
        {
            "kind": "status",
            "review": key,
            "source": args.source,
            "result": args.result,
            "findings": args.findings,
            "model": args.model or "",
            "detail": args.detail or "",
        }
    )
    return ""


def missing_passes(rows: list[dict[str, object]]) -> dict[str, int]:
    """Count, for each source, the reviews whose last gate that called for it has no record of it after.

    A gate record names the passes that it called for. A gate with no such field asked for no status
    records, so it counts no pass as missing. A finding proves that a Claude pass ran, so it counts as
    a record. A Gemini run always needs a status, because its script can fail after a partial review.
    The order of the records decides, not their times, because two records can share a second.
    """
    called: dict[tuple[str, str], bool] = {}
    for row in rows:
        review = str(row.get("review", ""))
        if row["kind"] == "gate":
            passes = row.get("passes")
            for source in passes if isinstance(passes, list) else ():
                called[review, str(source)] = True
        elif row["kind"] == "status" or (row["kind"] == "finding" and row["source"] != "gemini"):
            called[review, str(row["source"])] = False
    return {source: sum(1 for (_, name), waits in called.items() if name == source and waits) for source in SOURCES}


def shared_ids(findings: list[dict[str, object]]) -> set[str]:
    """Return the confirmed findings that another source also confirmed.

    A `same_as` link names one defect, whatever the verdict or the source of the finding that holds it.
    So findings that a chain of links joins are one defect, as when C repeats B and B repeats A.
    """
    groups = {str(row["id"]): {str(row["id"])} for row in findings}
    for row in findings:
        mine, other = groups[str(row["id"])], groups.get(str(row.get("same_as") or ""))
        if other is not None and other is not mine:
            mine |= other
            groups.update(dict.fromkeys(other, mine))
    confirmed = {str(row["id"]): str(row["source"]) for row in findings if row["verdict"] == "confirmed"}
    return {key for key in confirmed if len({confirmed[member] for member in groups[key] if member in confirmed}) > 1}


def summarize(since: date | None) -> Summary:
    rows, bad = read_ledger()
    every_finding = [row for row in rows if row["kind"] == "finding"]
    posted = {str(row["id"]): bool(row["posted"]) for row in rows if row["kind"] == "outcome"}

    # The links come from the whole ledger, because a link can point at a record from before `since`.
    shared = shared_ids(every_finding)

    if since:
        # `at` is UTC, and the user gives a local date, so the cut is local midnight in UTC.
        cut = datetime.combine(since, time.min).astimezone().astimezone(UTC).isoformat(timespec="seconds")
        rows = [row for row in rows if str(row.get("at", "")) >= cut]
    findings = [row for row in rows if row["kind"] == "finding"]
    # A rerun prints `done` after Gemini ran, or `off` with the opt-in off. So a review counts by its
    # last gate that decided, and a review with no such gate counts by its last gate.
    gates = {str(row["review"]): str(row["reason"]) for row in rows if row["kind"] == "gate"}
    gates |= {str(row["review"]): str(row["reason"]) for row in rows if row["kind"] == "gate" and row["reason"] not in {"done", "off"}}
    # A repeated `status` call for one pass must not count twice, so only the last one counts.
    last = {(str(row["review"]), str(row["source"])): row for row in rows if row["kind"] == "status"}
    gemini_ran = [row for (_, source), row in last.items() if source == "gemini" and row["result"] == "ran"]

    sources: dict[str, Counter[str]] = {source: Counter() for source in SOURCES}
    for row in findings:
        counts = sources.setdefault(str(row["source"]), Counter())
        counts[str(row["verdict"])] += 1
        if row["verdict"] == "confirmed":
            counts["unique"] += str(row["id"]) not in shared
            counts["dropped"] += posted.get(str(row["id"])) is False
            counts["no_outcome"] += str(row["id"]) not in posted
    return {
        "sources": {
            source: {name: counts[name] for name in (*VERDICTS, "unique", "dropped", "no_outcome")} for source, counts in sources.items()
        },
        "gate": dict(Counter(gates.values())),
        "passes": {source: dict(Counter(str(row["result"]) for (_, name), row in last.items() if name == source)) for source in SOURCES},
        "missing": missing_passes(rows),
        "gemini_models": dict(Counter(str(row.get("model") or "not recorded") for row in gemini_ran)),
        "bad_lines": bad,
    }


def report(args: argparse.Namespace) -> str:
    summary = summarize(args.since)
    if args.json:
        return json.dumps(summary, indent=2)
    columns = (*VERDICTS, "unique", "dropped", "no_outcome")
    lines = ["source         " + "  ".join(f"{name:>10}" for name in columns)]
    for source, counts in summary["sources"].items():
        lines.append(f"{source:<15}" + "  ".join(f"{counts[name]:>10}" for name in columns))
    lines.append(f"gate reasons: {summary['gate']}")
    lines.append(f"last result of each pass: {summary['passes']}")
    lines.append(f"passes that a gate called for, with no record: {summary['missing']}")
    lines.append(f"models of the Gemini runs: {summary['gemini_models']}")
    lines.append(f"lines that do not parse: {summary['bad_lines']}")
    return "\n".join(lines)


def review_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", required=True, type=str.lower, help="owner/name")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--sha", required=True, type=full_sha, help="the full hash of the head commit under review")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("gate", help="print the reason: risk, sample or gemini runs Gemini, off or done does not")
    review_args(command)
    command.add_argument("--risk", action="append", choices=RISKS)
    command.set_defaults(run=gate)

    command = commands.add_parser("add", help="record one checked finding, and print its id")
    review_args(command)
    command.add_argument("--source", required=True, choices=SOURCES)
    command.add_argument("--finding", required=True, help="the finding text, or - to read it from stdin")
    command.add_argument("--verdict", required=True, choices=VERDICTS)
    command.add_argument("--same-as", help="the id of the same defect from another source")
    command.set_defaults(run=add)

    command = commands.add_parser("outcome", help="record whether a finding went into the posted review")
    command.add_argument("--id", required=True)
    command.add_argument("--posted", required=True, choices=("yes", "no"))
    command.set_defaults(run=outcome)

    command = commands.add_parser("status", help="record the result of one review pass")
    review_args(command)
    command.add_argument("--source", required=True, choices=SOURCES)
    command.add_argument("--result", required=True, choices=RESULTS)
    command.add_argument("--findings", type=int, help="the count of findings that the pass gave, for the result ran")
    command.add_argument("--model", help="the model that agy-review.sh printed")
    command.add_argument("--detail")
    command.set_defaults(run=status)

    command = commands.add_parser("report", help="count the findings of each source")
    command.add_argument("--since", type=date.fromisoformat, help="a local date, YYYY-MM-DD")
    command.add_argument("--json", action="store_true", help="print the counts as JSON")
    command.set_defaults(run=report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    with locked():
        output = args.run(args)
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
