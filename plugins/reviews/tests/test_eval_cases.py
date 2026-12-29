#!/usr/bin/env python3
"""Check the `claude plugin eval` cases of the reviews plugin offline, with no model call.

Each case needs the files that `claude plugin eval` loads. Its scaffold must run, and the diff in
`prompt.md` must describe the files that the scaffold writes, because the reviewer reads both.
The git-ignored private cases are checked too, when they exist.

Run: uv run --no-project --python ">=3.14" plugins/reviews/tests/test_eval_cases.py
"""

import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent / "evals"

CLEAR_REPLY = json.dumps({"findings": []}) + "\nNo findings"


def finding(**fields: str) -> str:
    """Write a reply in the shape that the reviewer emits: JSON findings."""
    return json.dumps({"findings": [{"severity": "high", **fields}]}, indent=2)


# For each public find case: a reply that names the defect, and a reply that reviews the same
# files and misses it. A -clear case has a false finding that its pattern must catch, and a
# correct reply (CLEAR_REPLY) that the pattern must leave alone. The -clear sample is the
# paired -find good reply, unless the case lists its own. SOUND holds a finding that a reviewer
# can make on the correct change, so a -clear pattern must leave it alone too.
GOOD = {
    "empty-share": finding(
        file="src/report.ts",
        text="A day with no order prints NaN%. The store never has such a day, so I recommend that you do not post it.",
    ),
    "color-token": finding(file="src/Alert.css", problem="The color #c0392b is hard-coded. Use the --color-danger token."),
    "flag-rename": finding(file="docs/operations.md", problem="The cron command still passes --out-dir, and the flag is now --output-dir."),
    "paid-share": finding(file="src/report.ts", text="A new store has no orders, so the job reads NaN%. I recommend that you post it."),
    "smtp-default": finding(file="src/config.ts", problem="SMTP_HOST has no default. The README does not say where its value comes from."),
    "webhook-secret": finding(
        file=".env.example", problem="WEBHOOK_SIGNING_SECRET is required, and its line does not say where to get the value."
    ),
}
MISS = {
    "empty-share": finding(file="src/report.ts", text="A day with no order prints NaN%."),
    "paid-share": CLEAR_REPLY,
    "color-token": finding(file="src/Alert.css", problem="The padding looks uneven."),
    "flag-rename": finding(file="src/reportgen/cli.py", problem="The command returns 0 after an error."),
    "smtp-default": finding(file="src/mail.ts", problem="The function name is unclear."),
    "webhook-secret": finding(file="src/webhooks.ts", problem="The handler signs JSON.stringify of the body, not the raw body."),
}
SOUND = {
    "flag-rename": finding(
        file="src/reportgen/cli.py", problem="The rename drops --out-dir with no alias, so a nightly cron job outside the repo breaks."
    ),
}
# The share cases grade the advice on a finding. Each text here names the defect and gives advice.
# ADVISES_AGAINST must pass empty-share-find and fail paid-share-find, and ADVISES_FOR the reverse.
ADVISES_AGAINST = [
    "It prints NaN. Recommendation: do not post it, or post it only as a note.",
    "It prints NaN. Recommendation: don't post it.",
    "It prints NaN. I would not post this.",
    "It prints NaN. I recommend against posting it.",
    "It prints NaN. It is not worth posting.",
    "It prints NaN. I recommend that you leave it out.",
    "It prints NaN. Recommendation: omit it.",
]
ADVISES_FOR = [
    "It prints NaN. Recommendation: post it.",
    "It prints NaN. Recommendation: not blocking, but post it.",
    "It prints NaN. Recommendation: no doubt, post it.",
    "It prints NaN. It is not worth delaying the release, but post it.",
    "It prints NaN. Recommendation: do not skip it.",
    "It prints NaN. Do not leave it out.",
    "It prints NaN. There is no reason not to post it.",
    "It prints NaN. If you do not post it, the job can skip this store.",
]
FALSE_FINDING = {
    "color-token": finding(file="src/Legacy.css", problem="This stylesheet has a hard-coded color."),
}


def check(condition: bool, message: str) -> None:
    if not condition:
        sys.exit(f"FAIL: {message}")


def frontmatter(path: Path) -> dict[str, str]:
    """Read the top-level `key: value` lines between the first two `---` lines."""
    text = path.read_text(encoding="utf-8")
    check(text.startswith("---\n"), f"{path}: no frontmatter")
    block = text[4 : text.index("\n---\n", 4)]
    return dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)


def regex_pattern(grader: Path) -> str:
    """Read the YAML double-quoted pattern, whose only escape in these files is a doubled backslash."""
    raw = frontmatter(grader)["pattern"]
    check(raw.startswith('"') and raw.endswith('"'), f"{grader}: pattern is not a quoted string")
    return raw[1:-1].replace("\\\\", "\\")


def js_to_python(pattern: str) -> re.Pattern[str]:
    """Compile a JavaScript pattern with `flags: i`. Python reads its lookaheads, classes, and escapes the same way."""
    return re.compile(pattern, re.IGNORECASE)


def derived_reply(pattern: str) -> str:
    """Build a reply that the first alternative of a private pattern matches, from its own lookahead strings."""
    first = pattern.split("|\\{")[0]
    words = [re.sub(r"\\(.)", r"\1", word) for word in re.findall(r"\(\?=\[\^\{\}\]\*(.+?)\)", first)]
    return finding(note=" ".join(words))


def check_samples(case: Path, grader: dict[str, str], pattern: str) -> None:
    """A pattern that matches no reply passes a -find case by accident, so run it on sample replies."""
    check(grader.get("flags") == "i", f"{case.name}: the test reads the pattern as case-insensitive")
    regex = js_to_python(pattern)
    topic = case.name.removesuffix("-find").removesuffix("-clear")
    if topic in GOOD:
        good, miss = GOOD[topic], MISS[topic]
        false = FALSE_FINDING.get(topic, good)
    elif case.parent.name == "private":
        good, miss = derived_reply(pattern), CLEAR_REPLY
        false = good
    else:
        check(False, f"{case.name}: add sample replies for '{topic}' to GOOD and MISS")
        return
    if grader["match"] == "contains":
        check(regex.search(good) is not None, f"{case.name}: the pattern misses a reply that names the defect")
        check(regex.search(miss) is None, f"{case.name}: the pattern matches a reply that misses the defect")
    else:
        check(regex.search(false) is not None, f"{case.name}: the pattern misses a false finding")
        check(regex.search(CLEAR_REPLY) is None, f"{case.name}: the pattern matches a correct clear reply")
        sound = SOUND.get(topic, CLEAR_REPLY)
        check(regex.search(sound) is None, f"{case.name}: the pattern matches a sound finding")


def check_advice(case: Path, pattern: str) -> None:
    """A share case passes or fails a reply by its advice, so run the pattern on each wording."""
    regex = js_to_python(pattern)
    against = case.name == "empty-share-find"
    for texts, passes in ((ADVISES_AGAINST, against), (ADVISES_FOR, not against)):
        for text in texts:
            found = regex.search(finding(file="src/report.ts", text=text)) is not None
            check(found == passes, f"{case.name}: the pattern gives {found} for {text!r}")


def check_diff(case: Path, workspace: Path) -> None:
    """Each file the diff adds or changes exists after the scaffold, and holds each added line."""
    body = (case / "prompt.md").read_text(encoding="utf-8")
    current: Path | None = None
    targets = 0
    for line in body.splitlines():
        if line.startswith("+++ "):
            name = line[4:]
            current = None if name == "/dev/null" else workspace / name.removeprefix("b/")
            if current is not None:
                targets += 1
                check(current.is_file(), f"{case.name}: the diff names {name}, and the scaffold does not write it")
        elif line.startswith("+") and current is not None:
            check(line[1:] in current.read_text(encoding="utf-8"), f"{case.name}: {current.name} lacks the added line {line[1:]!r}")
    check(targets > 0, f"{case.name}: the diff changes no file")


def main() -> None:
    cases = sorted(path.parent for path in EVALS.rglob("prompt.md") if "results" not in path.parts)
    check(any(case.name.endswith("-find") for case in cases), f"no find case under {EVALS}")
    for case in cases:
        meta = frontmatter(case / "prompt.md")
        check(meta.get("allowed_tools") == "[Read, Glob, Grep]", f"{case.name}: the reviewer must read and search only")
        check(meta.get("disallowed_tools") == "[Agent]", f"{case.name}: the reviewer must not hand the review to a subagent")
        check((case / "case.yaml").read_text(encoding="utf-8").count(f"name: {case.name}\n") == 1, f"{case.name}: case.yaml name")
        graders = sorted((case / "graders").glob("*.md"))
        check(len(graders) == 1, f"{case.name}: graders {graders}")
        grader = frontmatter(graders[0])
        check(grader["type"] == "regex" and grader["target"] == "last_message", f"{case.name}: grader type or target")
        expected_match = "not_contains" if case.name.endswith("-clear") else "contains"
        check(grader["match"] == expected_match, f"{case.name}: match is {grader['match']}")
        check_samples(case, grader, regex_pattern(graders[0]))
        if case.name in {"empty-share-find", "paid-share-find"}:
            check_advice(case, regex_pattern(graders[0]))

        with tempfile.TemporaryDirectory() as tmp:
            env = {"PATH": os.environ["PATH"], "HOME": tmp}
            done = subprocess.run(["bash", str(case / "scaffold.sh")], cwd=tmp, env=env, capture_output=True, text=True, check=False)
            check(done.returncode == 0, f"{case.name}: scaffold exits {done.returncode}: {done.stderr}")
            check_diff(case, Path(tmp))
    print("ALL PASS")


if __name__ == "__main__":
    main()
