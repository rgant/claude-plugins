#!/usr/bin/env bash
# Run a read-only Gemini code review through the Antigravity CLI (agy).
#
# agy runs in the real repo with the setup of the user, as in a manual run, so the reviewer can follow
# a change to its callers. A review must not edit, so the settings deny each file edit, and the agy
# sandbox refuses each write from a shell command. The sandbox allows such a write in the auto agent
# mode, so the settings below set the default mode. The script also reports a change in the repo, but
# not in a file that Git ignores.
# A headless run ends with no review when agy needs an approval, so the settings allow or deny each
# kind of action that a review can use. An MCP tool can write outside the repo, where neither the
# sandbox nor the report sees it, so the settings deny MCP calls.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: agy-review.sh [options] [--uncommitted | --base REF] [PATH...]

Run a read-only Gemini review with agy inside the current repo. agy uses
its own setup from the repo, as in a manual run.

Targets:
  --uncommitted        Review staged, unstaged and untracked changes.
  --base REF           Review the commits after the merge base of REF and HEAD,
                       as in a pull request worktree.
  PATH...              With --uncommitted or --base, review only the changes
                       under these paths. Alone, review these files or folders.

Options:
  --focus TEXT         Add review instructions, for example "check the retry logic".
  --model MODEL        agy model (default: the model in agy settings).
  --effort LEVEL       low, medium, high or max (default: agy settings).
  --timeout DURATION   Print-mode time limit (default: 600s).
  --max-bytes N        Refuse a target larger than N bytes (default: 400000). The
                       target is the diff and the untracked files, or the named
                       files.
  --min-quota N        Refuse to start with less than N percent of the Gemini
                       quota left (default: 10).
  -h, --help           Show this help.

Environment:
  AGY_REVIEW_GUIDE     Review style guide to add to the prompt (default: none).
  AGY_REVIEW_STANDARDS Shared standards to add to the prompt (default: none).
                       Put a colon between two files.

Output: the last line on stdout is the run folder. It holds review.md (the
review text), result.json (the agy result), events.ndjson (each step of the
run), stderr.txt, settings.json (the permissions), the target, and
state-before.txt and state-after.txt (the state of the repo around the run).

Exit status: 0 on a complete review, 2 when agy timed out or failed, 3 when
the target is over --max-bytes, 4 when the quota is under --min-quota or runs
out during the review, 1 on a usage or input error.
EOF
}

die() {
  echo "agy-review: $*" >&2
  exit 1
}

# Remove the Google key variables, so agy uses the subscription login and never a billed key.
run_agy() {
  env -u GEMINI_API_KEY -u GOOGLE_API_KEY -u GOOGLE_CLOUD_PROJECT \
    -u GOOGLE_CLOUD_QUOTA_PROJECT -u GOOGLE_APPLICATION_CREDENTIALS -u GOOGLE_MAPS_API_KEY \
    agy "$@" </dev/null
}

uncommitted=false
base=""
focus=""
model=""
effort=""
timeout="600s"
max_bytes=400000
min_quota=10
paths=()

while (($# > 0)); do
  case "$1" in
    -h | --help)
      usage
      exit 0
      ;;
    --uncommitted) uncommitted=true ;;
    --base)
      base="${2:?--base needs a value}"
      shift
      ;;
    --focus)
      focus="${2:?--focus needs a value}"
      shift
      ;;
    --model)
      model="${2:?--model needs a value}"
      shift
      ;;
    --effort)
      effort="${2:?--effort needs a value}"
      shift
      ;;
    --timeout)
      timeout="${2:?--timeout needs a value}"
      shift
      ;;
    --max-bytes)
      max_bytes="${2:?--max-bytes needs a value}"
      shift
      ;;
    --min-quota)
      min_quota="${2:?--min-quota needs a value}"
      shift
      ;;
    --)
      shift
      paths+=("$@")
      break
      ;;
    -*) die "unknown option: $1 (see --help)" ;;
    *) paths+=("$1") ;;
  esac
  shift
done

[[ "$uncommitted" == true && -n "$base" ]] && die "use --uncommitted or --base, not both"
if [[ "$uncommitted" == false && -z "$base" && ${#paths[@]} -eq 0 ]]; then
  usage >&2
  exit 1
fi
command -v agy >/dev/null || die "agy is not installed. Run: brew install --cask antigravity-cli"
command -v jq >/dev/null || die "jq is not installed"
# Git gives the target, and it shows a change that the reviewer makes.
root="$(git rev-parse --show-toplevel 2>/dev/null)" || die "run this inside a git repo"
root="$(cd "$root" && pwd -P)"

run_dir="$(mktemp -d "${TMPDIR:-/tmp}/agy-review.XXXXXX")"
run_dir="$(cd "$run_dir" && pwd -P)"
file_list="$run_dir/files.txt"
diff_file="$run_dir/REVIEW-DIFF.patch"

# Convert each path to a path relative to $root. A diff review can name a
# deleted file or folder, so only a full review needs the path to exist.
# Without paths, "." stands for the whole repo. The array is never empty,
# because macOS Bash 3.2 rejects an empty array expansion under set -u.
prefix="$(git rev-parse --show-prefix)"
rel_paths=(.)
if ((${#paths[@]} > 0)); then
  rel_paths=()
  for p in "${paths[@]}"; do
    [[ "$uncommitted" == false && -z "$base" && ! -e "$p" ]] && die "no such path: $p"
    case "$p" in
      "$root") rel="." ;;
      /*)
        rel="${p#"$root"/}"
        [[ "$rel" == "$p" ]] && die "path is outside $root: $p"
        ;;
      *) rel="${prefix}${p}" ;;
    esac
    rel_paths+=("${rel%/}")
  done
fi

# Add the size of each file that a list on stdin names, relative to $root. A submodule path is not a
# file, so the loop skips it.
total=0
add_sizes() {
  local f
  while IFS= read -r f; do
    [[ -f "$root/$f" ]] && total=$((total + $(wc -c <"$root/$f")))
  done
  return 0
}

# Write the target. The lists come from `git -z`, because Git quotes a non-ASCII name in its default
# output.
if [[ "$uncommitted" == true ]]; then
  git -C "$root" rev-parse --verify --quiet HEAD >/dev/null || die "the repo has no commit to diff against"
  git -C "$root" diff HEAD -- "${rel_paths[@]}" >"$diff_file"
  git -C "$root" ls-files -z --others --exclude-standard -- "${rel_paths[@]}" | tr '\0' '\n' >"$file_list"
  [[ -s "$file_list" || -s "$diff_file" ]] || die "no uncommitted changes to review"
  total=$(($(wc -c <"$diff_file")))
  add_sizes <"$file_list"
  target="the uncommitted changes in this repo. ${diff_file} holds the diff of the tracked files against HEAD. ${file_list} lists the untracked files, one on each line. No diff shows an untracked file, so read each one in full"
elif [[ -n "$base" ]]; then
  git -C "$root" rev-parse --verify --quiet "$base^{commit}" >/dev/null || die "no such commit: $base"
  git -C "$root" diff "$base...HEAD" -- "${rel_paths[@]}" >"$diff_file" ||
    die "git cannot diff $base...HEAD. A shallow clone can lack the merge base."
  [[ -s "$diff_file" ]] || die "no commits after $base change these paths"
  total=$(($(wc -c <"$diff_file")))
  target="the commits of a pull request. ${diff_file} holds the diff of the commits after the base. HEAD is the last commit of the pull request"
  if [[ -n "$(git -C "$root" status --porcelain)" ]]; then
    echo "agy-review: the working tree holds changes that are not in the pull request." >&2
    target+=". The working tree also holds changes that are not in the pull request. Do not review them"
  fi
else
  git -C "$root" ls-files -z --cached --others --exclude-standard -- "${rel_paths[@]}" | tr '\0' '\n' | sort -u >"$file_list"
  [[ -s "$file_list" ]] || die "the paths hold no files to review. Git ignores a file that is missing here."
  add_sizes <"$file_list"
  target="the files that ${file_list} lists, one on each line, relative to the repo root"
fi

if ((total > max_bytes)); then
  echo "agy-review: the target of $total bytes is over the --max-bytes limit of $max_bytes." >&2
  exit 3
fi

# `/usage` costs no tokens. A reply that the script cannot read does not stop the review, because agy
# reports a used-up quota itself.
quota="$(run_agy --output-format json -p /usage 2>/dev/null |
  jq -r '[.command.data.groups[] | select(.name == "Gemini Models") | .buckets[].remaining_fraction] | min * 100 | floor' 2>/dev/null)" || quota=""
if [[ ! "$quota" =~ ^[0-9]+$ ]]; then
  echo "agy-review: agy gave no quota, so the review starts without the check." >&2
elif ((quota < min_quota)); then
  echo "agy-review: $quota percent of the Gemini quota is left, under the --min-quota limit of $min_quota." >&2
  exit 4
fi

# `useG1Credits` stays off, so a review never spends paid credits.
jq -n '{
  agentMode: "",
  useG1Credits: false,
  permissions: {allow: ["command(*)", "read_file(*)"], deny: ["write_file(*)", "edit_file(*)", "mcp(*)"]}
}' >"$run_dir/settings.json"

# agy loads AGENTS.md and GEMINI.md from the repo, but not CLAUDE.md. It does not follow a Claude `@`
# import, so the shared text goes into the prompt in whole. The writing rules that the standards
# point to sit in guides/writing-for-people.md next to the standards file, so that guide goes in too.
rules=""
add_rules() {
  [[ -r "$1" ]] || die "no rules file: $1"
  rules+=$'\n\n'"<rules file=\"$(basename "$1")\">"$'\n'"$(cat "$1")"$'\n</rules>'
}
if [[ -n "${AGY_REVIEW_STANDARDS:-}" ]]; then
  IFS=: read -r -a standards <<<"$AGY_REVIEW_STANDARDS"
  for file in "${standards[@]}"; do
    [[ -n "$file" ]] || continue
    add_rules "$file"
    people="$(dirname "$file")/guides/writing-for-people.md"
    if [[ -f "$people" ]]; then add_rules "$people"; fi
  done
fi
if [[ -f "$root/CLAUDE.md" ]]; then add_rules "$root/CLAUDE.md"; fi
if [[ -n "${AGY_REVIEW_GUIDE:-}" ]]; then add_rules "$AGY_REVIEW_GUIDE"; fi

# Only a finished review holds this line, so the script can tell it from a reply that stopped early.
end_line="REVIEW COMPLETE"
prompt="You are a read-only code reviewer of the git repo at ${root}. Use absolute paths, and use 'git -C ${root}' for each git command. Do not edit any file, and do not run a command that writes. A write fails. Do the whole review yourself. Do not start a subagent, because this run ends before a subagent reports.

Review ${target}.

Read the code around each change. Search the repo for the callers of the code that changed, and for the docs and the tests that name it. Report a defect in other code only if the change causes it.

Report only real defects: wrong behavior, wrong logic, unsafe error handling, security problems, a broken project rule, new behavior without a test, and docs that contradict the code. Skip formatting and anything a linter reports.

For each finding, give:
- severity: high, medium or low
- the file path relative to the repo root, and the line number
- a verbatim quote of the code or text
- the failure: the input or state, and the wrong result it causes
- one preferred fix

Rank the findings by severity. If you cannot read a file you need, name it under a heading 'Missing context'. If you find no defect, write 'No findings'. Put the complete review in your final message. After the whole review, end that message with this line, alone: ${end_line}"
[[ -n "$rules" ]] && prompt+=$'\n\nObey these project rules and review rules. A rule can name a file that you cannot read. Do not look for it.'"$rules"
[[ -n "$focus" ]] && prompt+=$'\n\nThe author also asks: '"$focus"

args=(--sandbox --output-format stream-json --print-timeout "$timeout" --settings "$run_dir/settings.json")
[[ -n "$model" ]] && args+=(--model "$model")
[[ -n "$effort" ]] && args+=(--effort "$effort")

# Print the hash of each regular file that a NUL-separated list on stdin names. The list can also name
# a folder, such as a nested repo, or a broken link, and `shasum` fails on both.
hash_files() {
  local f
  while IFS= read -r -d '' f; do
    [[ -f "$f" ]] && printf '%s\0' "$f"
  done | xargs -0 -r shasum
}

# Print the state of the repo: the commit, the changes, and a hash of each untracked file.
repo_state() {
  git -C "$root" rev-parse --verify --quiet HEAD || true
  git -C "$root" status --porcelain --untracked-files=all
  git -C "$root" diff --binary
  git -C "$root" diff --binary --cached
  (cd "$root" && git ls-files -z --others --exclude-standard | hash_files)
}
# A snapshot that fails must not end the script, because the review costs quota.
repo_state >"$run_dir/state-before.txt" || true

echo "agy-review: reviewing a target of $total bytes in $root" >&2
status=0
(cd "$root" && run_agy "${args[@]}" -p "$prompt") >"$run_dir/events.ndjson" 2>"$run_dir/stderr.txt" || status=$?

repo_state >"$run_dir/state-after.txt" || true
if ! cmp -s "$run_dir/state-before.txt" "$run_dir/state-after.txt"; then
  echo "agy-review: WARNING: the repo changed during the review. Compare state-before.txt with state-after.txt in $run_dir. An edit by you or by another session also shows here." >&2
fi
refused="$(jq -Rr 'fromjson? | select(.event == "step_update") | .step_update.tool_info.error.message // empty
  | capture("Permission denied for (?<edit>(write|edit)_file\\([^)]*\\))").edit' "$run_dir/events.ndjson" | sort -u)"
[[ -n "$refused" ]] && echo "agy-review: the reviewer tried to edit files, and agy refused: ${refused//$'\n'/, }" >&2

# The run failed. Print the error of agy, because it names the cause. The quota can run out during a
# review, after the check above passed, so a quota error gets the exit code of that check.
fail() {
  if grep -qE '^error: .*quota reached|RESOURCE_EXHAUSTED' "$run_dir/stderr.txt"; then
    echo "agy-review: Gemini did not finish the review, because the quota ran out." >&2
    grep -m1 -i '^error' "$run_dir/stderr.txt" >&2 || true
    echo "$run_dir"
    exit 4
  fi
  echo "agy-review: $*" >&2
  grep -m1 -i '^error' "$run_dir/stderr.txt" >&2 || true
  echo "$run_dir"
  exit 2
}

jq -Rc 'fromjson? | select(.event == "result") | .result' "$run_dir/events.ndjson" | tail -n 1 >"$run_dir/result.json"
[[ -s "$run_dir/result.json" ]] || fail "agy exited with status $status and no result. See $run_dir/stderr.txt"
jq -r '.response // ""' "$run_dir/result.json" >"$run_dir/review.md"

denied="$(jq -r '[.denied_actions[]?.action] | join(", ")' "$run_dir/result.json")"
[[ -n "$denied" ]] && echo "agy-review: agy needed an approval that a headless run cannot give: $denied." >&2

reason="$(jq -r '.finished_reason // ""' "$run_dir/result.json")"
result_status="$(jq -r '.status // ""' "$run_dir/result.json")"
if [[ "$reason" == "print_timeout" || "$result_status" != "SUCCESS" ]]; then
  fail "the review is incomplete (status: $result_status, finished_reason: ${reason:-none}). review.md holds the partial text."
fi

# A complete review rates each finding or says "No findings", and it ends with $end_line. The reviewer
# can write a rating as "Medium" with no "severity" label, and can put marks such as `**` or a fence
# around the line.
last_line="$(tr -d '*_`#.\r[:blank:]' <"$run_dir/review.md" | grep -v '^$' | tail -n 1)" || last_line=""
if [[ "$last_line" != "${end_line// /}" ]] || ! grep -qiwE 'severity|high|medium|low|no findings' "$run_dir/review.md"; then
  fail "the review is incomplete. Gemini stopped before it gave a result. review.md holds the partial text."
fi

# The ledger stores the model, so a report does not mix two models. `/config` costs no tokens.
[[ -n "$model" ]] || model="$(run_agy --output-format json -p /config 2>/dev/null |
  jq -r '.command.data.config.model // empty' 2>/dev/null)" || model=""
echo "agy-review: model: ${model:-unknown}" >&2
jq -r '"agy-review: tokens in \(.usage.input_tokens), out \(.usage.output_tokens), \(.duration_seconds | floor)s"' "$run_dir/result.json" >&2
echo "$run_dir"
