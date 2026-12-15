#!/usr/bin/env python3
"""Decide when a PR review gets a Gemini pass, and record what each review pass finds.

Gemini reviews only when the user sets `REVIEWS_GEMINI=on`, because each Gemini review sends the
changed files and the repository rules to Google. With it on, a risky change always gets Gemini. Of
the other changes, the gate picks the share `SAMPLE_RATE` from a seed that the commit sets. A rerun
on one commit keeps the risk areas of the earlier runs, so the answer stays the same while the
opt-in does. After Gemini ran on a commit, the gate prints `done`, so a repeat review does not spend
the quota again. The gate prints its reason, because the guide runs a second Claude pass only for a
sampled change.

The ledger is JSON Lines in the data folder of the plugin. `gate`, `add`, `outcome` and `status`
each append one record and never rewrite the file. An append first ends a cut last line, so an
interrupted write loses only its own record. Each command holds a lock file while it runs, so two
commands that run at once cannot take one finding id. `report` only reads. It shows, for each
source, how many findings it confirmed and how many no other source found. That count is the measure
of what a second pass or a second model adds.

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

SAMPLE_RATE = 0.25
OPT_IN = "REVIEWS_GEMINI"
RISKS = ("database", "iam", "auth", "secrets", "security")
SOURCES = ("claude-first", "claude-second", "gemini")
VERDICTS = ("confirmed", "rejected", "unverified")
GEMINI_STATUS = ("ran", "failed", "skipped-size")
# Gemini runs when the gate prints one of these reasons.
GEMINI_REASONS = frozenset({"risk", "sample"})
FALLBACK_DATA = Path.home() / ".claude" / "plugins" / "data" / "reviews-rgant"
# The fields that each kind of record needs. A record without them counts as a bad line.
REQUIRED = {
    "gate": ("at", "review", "reason"),
    "finding": ("at", "review", "id", "source", "verdict"),
    "outcome": ("at", "id", "posted"),
    "status": ("at", "review", "gemini"),
}


class Summary(TypedDict):
    sources: dict[str, dict[str, int]]
    gate: dict[str, int]
    gemini_status: dict[str, int]
    gemini_missing: int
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
    elif any(row["kind"] == "status" and row["review"] == key and row["gemini"] == "ran" for row in rows):
        reason = "done"
    elif risks:
        reason = "risk"
    else:
        reason = "sample" if sampled(key) else "none"
    append({"kind": "gate", "review": key, "reason": reason, "risks": risks})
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
    append({"kind": "status", "review": review_key(args), "gemini": args.gemini, "detail": args.detail or ""})
    return ""


def summarize(since: date | None) -> Summary:
    rows, bad = read_ledger()
    every_finding = [row for row in rows if row["kind"] == "finding"]
    by_id = {str(row["id"]): row for row in every_finding}
    posted = {str(row["id"]): bool(row["posted"]) for row in rows if row["kind"] == "outcome"}

    # Two confirmed findings from different sources that a `same_as` link joins are one defect, so
    # neither is unique. The links come from the whole ledger, because a link can point at a
    # record from before `since`.
    shared: set[str] = set()
    for row in every_finding:
        other = by_id.get(str(row.get("same_as") or ""))
        if other and row["verdict"] == "confirmed" and other["verdict"] == "confirmed" and other["source"] != row["source"]:
            shared.update({str(row["id"]), str(other["id"])})

    if since:
        # `at` is UTC, and the user gives a local date, so the cut is local midnight in UTC.
        cut = datetime.combine(since, time.min).astimezone().astimezone(UTC).isoformat(timespec="seconds")
        rows = [row for row in rows if str(row.get("at", "")) >= cut]
    findings = [row for row in rows if row["kind"] == "finding"]
    # A rerun prints `done` after Gemini ran, or `off` with the opt-in off. So a review counts by its
    # last gate that decided, and a review with no such gate counts by its last gate.
    gates = {str(row["review"]): str(row["reason"]) for row in rows if row["kind"] == "gate"}
    gates |= {str(row["review"]): str(row["reason"]) for row in rows if row["kind"] == "gate" and row["reason"] not in {"done", "off"}}
    # A Gemini run is missing when the last gate that called for one has no status record after it.
    called = {str(row["review"]): str(row["at"]) for row in rows if row["kind"] == "gate" and row["reason"] in GEMINI_REASONS}
    last_status = {str(row["review"]): str(row["at"]) for row in rows if row["kind"] == "status"}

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
        "gemini_status": dict(Counter(str(row["gemini"]) for row in rows if row["kind"] == "status")),
        "gemini_missing": sum(1 for key, at in called.items() if last_status.get(key, "") < at),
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
    lines.append(f"gemini status: {summary['gemini_status']}")
    lines.append(f"gates that printed gemini with no status record: {summary['gemini_missing']}")
    lines.append(f"lines that do not parse: {summary['bad_lines']}")
    return "\n".join(lines)


def review_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--repo", required=True, type=str.lower, help="owner/name")
    parser.add_argument("--pr", required=True, type=int)
    parser.add_argument("--sha", required=True, type=full_sha, help="the full hash of the head commit under review")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("gate", help="print the reason: risk or sample runs Gemini, none, off or done does not")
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

    command = commands.add_parser("status", help="record the result of one agy run")
    review_args(command)
    command.add_argument("--gemini", required=True, choices=GEMINI_STATUS)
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
