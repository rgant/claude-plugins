#!/usr/bin/env bash
# Run a read-only Codex code review with the ChatGPT account that belongs to the repo.
#
# Each repo must use the right account, so the `origin` remote of the repo picks the Codex home. An
# environment variable cannot pick it, because a variable follows the session, and one session can
# review more than one repo. A repo with no entry in the accounts file gets no review.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: codex-review.sh [options] [--uncommitted | --base REF] [PATH...]

Run a read-only Codex review inside the current repo, with the ChatGPT
account that the accounts file gives for the repo.

Targets:
  --uncommitted          Review staged, unstaged and untracked changes.
  --base REF             Review the commits after the merge base of REF and
                         HEAD, as in a pull request worktree.
  PATH...                With --uncommitted or --base, review only the changes
                         under these paths. Alone, review these files or folders.

Options:
  --focus TEXT           Add review instructions, for example "check the retry logic".
  --model MODEL          Codex model (default: the Codex default).
  --effort LEVEL         Reasoning effort (default: high).
  --check-account        Check the account for this repo, and start no review.
  -h, --help             Show this help.

Environment:
  CODEX_REVIEW_GUIDE     Review style guide to add to the prompt (default: none).
  CODEX_REVIEW_STANDARDS Shared standards to add to the prompt (default: none).
                         Put a colon between two files.

Files:
  ~/.config/codex-review/accounts
                         One line for each owner or repo: the remote, then the
                         Codex home. For example:
                           github.com/example-org/       ~/.codex-work
                           github.com/example-org/blog   ~/.codex-personal
                         The longest match wins.

Output: the last line on stdout is the run folder. It holds review.md (the
review), events.jsonl (each step of the run), stderr.txt and the target.

Exit status: 0 on a complete review, 2 when Codex failed, 1 on a usage, input
or account error.
EOF
}

die() {
  echo "codex-review: $*" >&2
  exit 1
}

uncommitted=false
base=""
focus=""
model=""
effort="high"
check_account=false
paths=()

while (($# > 0)); do
  case "$1" in
    -h | --help)
      usage
      exit 0
      ;;
    --uncommitted) uncommitted=true ;;
    --base | --focus | --model | --effort)
      # An option in place of the value is a mistake, and `--focus --help` must not start a review.
      [[ -n "${2:-}" && "$2" != -* ]] || die "$1 needs a value"
      case "$1" in
        --base) base="$2" ;;
        --focus) focus="$2" ;;
        --model) model="$2" ;;
        --effort) effort="$2" ;;
      esac
      shift
      ;;
    --check-account) check_account=true ;;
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
if [[ "$check_account" == false && "$uncommitted" == false && -z "$base" && ${#paths[@]} -eq 0 ]]; then
  usage >&2
  exit 1
fi
command -v codex >/dev/null || die "codex is not installed. Run: brew install --cask codex"
command -v jq >/dev/null || die "jq is not installed"
command -v realpath >/dev/null || die "realpath is not installed"
root="$(git rev-parse --show-toplevel 2>/dev/null)" || die "run this inside a git repo"
root="$(cd "$root" && pwd -P)"

# --- The account ---

# Print a remote as host/owner/repo in lowercase, so the SSH and HTTPS forms of one remote are equal.
# Only a URL with a scheme can hold a port. In `git@host:2024/repo`, `2024` is the owner.
normalize_remote() {
  printf '%s\n' "$1" | tr '[:upper:]' '[:lower:]' |
    sed -E 's#^([a-z+]+://[^/]*):[0-9]+/#\1/#; s#^[a-z+]+://##; s#^[^/@]*@##; s#^([^/:]+):#\1/#; s#/+$##; s#\.git$##'
}

accounts="$HOME/.config/codex-review/accounts"
[[ -r "$accounts" ]] || die "no accounts file: $accounts (see --help)"
remote_url="$(git -C "$root" remote get-url origin 2>/dev/null)" || die "this repo has no origin remote, so no account matches it"
remote="$(normalize_remote "$remote_url")"

home=""
matched=""
ambiguous=false
# `read` fails on a last line with no newline, but it still sets `entry`.
while read -r entry entry_home || [[ -n "$entry" ]]; do
  [[ -z "$entry" || "$entry" == \#* ]] && continue
  entry="$(normalize_remote "$entry")"
  # The slash stops an entry for `org` from matching the owner `org-other`.
  [[ "$remote/" == "$entry/"* ]] || continue
  if ((${#entry} > ${#matched})); then
    matched="$entry"
    home="$entry_home"
    ambiguous=false
  elif [[ "$entry" == "$matched" && "$entry_home" != "$home" ]]; then
    ambiguous=true
  fi
done <"$accounts"
[[ -n "$home" ]] || die "no Codex account for $remote. Add a line to $accounts (see --help)"
[[ "$ambiguous" == false ]] || die "$matched has two Codex homes in $accounts. Remove the wrong line"
# The file holds a literal `~`, which the shell does not expand in a value.
# shellcheck disable=SC2088
[[ "$home" == "~/"* ]] && home="$HOME/${home#"~/"}"
# The checks run in the folder of the caller, but Codex starts in the repo root. A relative path would
# name one login for the checks and another for the review.
[[ "$home" == /* ]] || die "the Codex home must start with / or ~/: $home"
[[ -d "$home" ]] || die "no such Codex home: $home"

# Print a top-level string setting of config.toml. A setting under a [table] is a different setting.
setting() {
  [[ -r "$home/config.toml" ]] || return 0
  awk -v key="$1" '/^[[:space:]]*\[/ {exit} $1 == key || index($1, key "=") == 1 {print; exit}' "$home/config.toml" |
    sed -nE 's/^[^=]*=[[:space:]]*"([^"]*)".*$/\1/p'
}

# Codex refuses a login to a workspace other than the locked one. The script also compares the lock
# with the stored login, so a login that is older than the lock cannot get the code.
[[ "$(setting forced_login_method)" == chatgpt ]] || die "$home/config.toml must set forced_login_method = \"chatgpt\""
workspace="$(setting forced_chatgpt_workspace_id)"
[[ -n "$workspace" ]] || die "$home/config.toml must set forced_chatgpt_workspace_id"

export CODEX_HOME="$home"
# Remove these variables, so Codex can use only the ChatGPT login and the OpenAI server.
unset OPENAI_API_KEY CODEX_API_KEY CODEX_ACCESS_TOKEN OPENAI_BASE_URL
codex login status >/dev/null 2>&1 || die "no Codex login in $home. Run: CODEX_HOME=$home codex login"
account="$(jq -r '.tokens.account_id // empty' "$home/auth.json" 2>/dev/null)" || account=""
[[ -n "$account" ]] || die "cannot read the account ID in $home/auth.json. Codex must store the login in that file, not in a keyring"
[[ "$account" == "$workspace" ]] || die "the login in $home is not for the workspace in its config.toml. Run: CODEX_HOME=$home codex login"
# A link to a file that moved would drop the user's rules, and the review would still look complete.
[[ -r "$home/AGENTS.md" ]] || die "no rules file: $home/AGENTS.md"

echo "codex-review: $remote uses the account in $home" >&2
[[ "$check_account" == true ]] && exit 0

# --- The target ---

run_dir="$(mktemp -d "${TMPDIR:-/tmp}/codex-review.XXXXXX")"
run_dir="$(cd "$run_dir" && pwd -P)"
file_list="$run_dir/files.txt"
diff_file="$run_dir/REVIEW-DIFF.patch"

# A path is a name here, never a pattern.
repo_git() { git --literal-pathspecs -C "$root" "$@"; }

# Print a diff of the text that Git stores. A `textconv` filter can decrypt a secret, and an external
# diff, a color, or a submodule setting in the user's Git config can change what the reviewer reads.
repo_diff() { repo_git diff --no-textconv --no-ext-diff --no-color --submodule=short "$@"; }

# Read file names that end in NUL, and print the names of the files of this repo. A nested repo or a
# submodule can belong to another account, and a link can lead out of the repo.
own_files() {
  local name full
  while IFS= read -r -d '' name; do
    full="$root/$name"
    if [[ -d "$full" ]] || [[ -L "$full" && "$(realpath "$full" 2>/dev/null)" != "$root"/* ]]; then
      echo "codex-review: skipped $name, which is another repo, a link to a folder, or a link out of the repo." >&2
    else
      printf '%s\n' "$name"
    fi
  done
}

# Print an absolute path with each `.` and `..` resolved. The path can be a deleted file or folder, so
# the function resolves links only in a folder that exists.
absolute() {
  local path="$1" part out="" parts
  if [[ -d "$path" ]]; then
    (cd "$path" && pwd -P)
    return
  fi
  if [[ -d "$(dirname "$path")" ]]; then
    echo "$(cd "$(dirname "$path")" && pwd -P)/$(basename "$path")"
    return
  fi
  [[ "$path" == /* ]] || path="$(pwd -P)/$path"
  IFS=/ read -r -a parts <<<"$path"
  for part in "${parts[@]}"; do
    case "$part" in
      "" | .) ;;
      ..) out="${out%/*}" ;;
      *) out+="/$part" ;;
    esac
  done
  echo "$out"
}

if [[ -n "$base" ]]; then
  commit="$(git -C "$root" rev-parse --verify --quiet --end-of-options "$base^{commit}")" || die "no such commit: $base"
  range="$commit...HEAD"
else
  git -C "$root" rev-parse --verify --quiet HEAD >/dev/null || [[ "$uncommitted" == false ]] || die "the repo has no commit to diff against"
  range="HEAD"
fi

# Without paths, "." stands for the whole repo. The array is never empty, because macOS Bash 3.2
# rejects an empty array expansion under set -u.
rel_paths=(.)
if ((${#paths[@]} > 0)); then
  rel_paths=()
  for p in "${paths[@]}"; do
    full="$(absolute "$p")"
    case "$full" in
      "$root") rel="." ;;
      "$root"/*) rel="${full#"$root"/}" ;;
      *) die "path is outside $root: $p" ;;
    esac
    # A path that is not on disk is a deleted file or a typing mistake. Only a deleted file is in the diff.
    if [[ ! -e "$p" && ! -L "$p" ]]; then
      [[ "$uncommitted" == true || -n "$base" ]] || die "no such path: $p"
      [[ -n "$(repo_git diff --name-only "$range" -- "$rel")" ]] || die "no such path: $p"
    fi
    rel_paths+=("$rel")
  done
fi

# The lists come from `git -z`, because Git quotes a non-ASCII name in its default output.
if [[ "$uncommitted" == true ]]; then
  repo_diff "$range" -- "${rel_paths[@]}" >"$diff_file" || die "git cannot diff the working tree"
  repo_git ls-files -z --others --exclude-standard -- "${rel_paths[@]}" | own_files >"$file_list"
  [[ -s "$file_list" || -s "$diff_file" ]] || die "no uncommitted changes to review"
  target="the uncommitted changes in this repo. ${diff_file} holds the diff of the tracked files against HEAD. ${file_list} lists the untracked files, one on each line. No diff shows an untracked file, so read each one in full"
elif [[ -n "$base" ]]; then
  repo_diff "$range" -- "${rel_paths[@]}" >"$diff_file" ||
    die "git cannot diff $base...HEAD. A shallow clone can lack the merge base."
  [[ -s "$diff_file" ]] || die "no commits after $base change these paths"
  target="the commits of a pull request. ${diff_file} holds the diff of the commits after the base. HEAD is the last commit of the pull request"
  if [[ -n "$(git -C "$root" status --porcelain)" ]]; then
    echo "codex-review: the working tree holds changes that are not in the pull request." >&2
    target+=". The working tree also holds changes that are not in the pull request. Do not review them"
  fi
else
  repo_git ls-files -z --cached --others --exclude-standard -- "${rel_paths[@]}" | own_files | sort -u >"$file_list"
  [[ -s "$file_list" ]] || die "the paths hold no files to review. Git ignores a file that is missing here."
  target="the files that ${file_list} lists, one on each line, relative to the repo root"
fi

# --- The review ---

# Codex loads AGENTS.md but not CLAUDE.md, and it does not follow a Claude `@` import. So the text of
# each rules file goes into the prompt in whole.
rules=""
add_rules() {
  [[ -r "$1" ]] || die "no rules file: $1"
  rules+=$'\n\n'"<rules file=\"$(basename "$1")\">"$'\n'"$(cat "$1")"$'\n</rules>'
}
if [[ -n "${CODEX_REVIEW_STANDARDS:-}" ]]; then
  IFS=: read -r -a standards <<<"$CODEX_REVIEW_STANDARDS"
  for file in "${standards[@]}"; do
    [[ -n "$file" ]] || continue
    add_rules "$file"
    # The writing standards point to this guide for the writing rules.
    people="$(dirname "$file")/guides/writing-for-people.md"
    if [[ -f "$people" ]]; then add_rules "$people"; fi
  done
fi
if [[ -f "$root/CLAUDE.md" ]]; then
  add_rules "$root/CLAUDE.md"
fi
[[ -n "${CODEX_REVIEW_GUIDE:-}" ]] && add_rules "$CODEX_REVIEW_GUIDE"

prompt="You are a read-only code reviewer of the git repo at ${root}. Do not edit any file. Do not read a file outside this repo, except the review files named below, or a file of another git repo inside it.

Review ${target}.

Read the code around each change. Search the repo for the callers of the code that changed, and for the docs and the tests that name it. Report a defect in other code only if the change causes it.

Report only real defects: wrong behavior, wrong logic, unsafe error handling, security problems, a broken project rule, new behavior without a test, and docs that contradict the code. Skip formatting and anything a linter reports.

For each finding, give:
- severity: high, medium or low
- the file path relative to the repo root, and the line number
- a verbatim quote of the code or text
- the failure: the input or state, and the wrong result it causes
- one preferred fix

Rank the findings by severity. If you cannot read a file you need, name it under a heading 'Missing context'. If you find no defect, write 'No findings'. Put the complete review in your final message."
[[ -n "$rules" ]] && prompt+=$'\n\nObey these project rules and review rules. A rule can name a file that you cannot read. Do not look for it.'"$rules"
[[ -n "$focus" ]] && prompt+=$'\n\nThe author also asks: '"$focus"

# `codex exec` has no flag for the approval policy, so that setting needs `-c`.
args=(--sandbox read-only -c 'approval_policy="never"' --effort "$effort" --ephemeral --json --color never -o "$run_dir/review.md")
[[ -n "$model" ]] && args+=(--model "$model")

# The prompt goes in on stdin, because a long set of rules can pass the size limit of an argument.
status=0
(cd "$root" && printf '%s' "$prompt" | codex exec "${args[@]}" -) >"$run_dir/events.jsonl" 2>"$run_dir/stderr.txt" || status=$?

if ((status != 0)) || [[ ! -s "$run_dir/review.md" ]] ||
  ! jq -Re 'fromjson? | select(.type == "turn.completed")' "$run_dir/events.jsonl" >/dev/null; then
  echo "codex-review: the review failed (exit status $status)." >&2
  # With --json, Codex reports the cause as an event, not on stderr.
  cause="$(jq -Rr 'fromjson? | select(.type == "error" or .type == "turn.failed") | .message // .error.message // empty' \
    "$run_dir/events.jsonl" | sort -u)" || cause=""
  [[ -n "$cause" ]] || cause="$(tail -n 5 "$run_dir/stderr.txt")"
  echo "$cause" >&2
  echo "$run_dir"
  exit 2
fi
echo "$run_dir"
