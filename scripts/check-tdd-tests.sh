#!/usr/bin/env bash
# Fail when production C/H changes without a test change.
set -euo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
cd "$root"

message_file=""
staged=0
base=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --staged) staged=1 ;;
    --message-file)
      shift
      message_file="${1:-}"
      ;;
    -h|--help)
      echo "usage: scripts/check-tdd-tests.sh [--staged] [--message-file PATH] [base-ref]"
      exit 0
      ;;
    *)
      if [[ -n "$base" ]]; then
        echo "unexpected argument: $1" >&2
        exit 2
      fi
      base="$1"
      ;;
  esac
  shift
done

message=""
if [[ -n "$message_file" && -f "$message_file" ]]; then
  message="$(cat "$message_file")"
elif [[ "$staged" -eq 1 && -f .git/COMMIT_EDITMSG ]]; then
  message="$(cat .git/COMMIT_EDITMSG)"
fi
if printf '%s\n' "$message" | grep -q '^TDD-exception:'; then
  echo "tdd-check: skipped (TDD-exception in commit message)"
  exit 0
fi

if [[ "$staged" -eq 1 ]]; then
  files="$(git diff --cached --name-only --diff-filter=ACMR)"
else
  if [[ -z "$base" ]]; then
    if git rev-parse --verify origin/master >/dev/null 2>&1; then
      base="$(git merge-base HEAD origin/master)"
    elif git rev-parse --verify origin/main >/dev/null 2>&1; then
      base="$(git merge-base HEAD origin/main)"
    elif git rev-parse --verify HEAD~1 >/dev/null 2>&1; then
      base="HEAD~1"
    else
      echo "tdd-check: no base commit; nothing to compare"
      exit 0
    fi
  fi
  files="$(git diff --name-only --diff-filter=ACMR "$base" HEAD)"
fi

sources="$(printf '%s\n' "$files" | grep -E '\.(c|h)$' | grep -v '^tests/' | grep -v 'third_party' || true)"
tests="$(printf '%s\n' "$files" | grep -E '^tests/.*\.(c|h)$' || true)"

if [[ -z "$sources" ]]; then
  echo "tdd-check: no production C/H changes"
  exit 0
fi

if [[ -n "$tests" ]]; then
  echo "tdd-check: production C/H and tests both change"
  exit 0
fi

echo "tdd-check: production C/H changed without a tests/ change:" >&2
printf '%s\n' "$sources" | sed 's/^/  /' >&2
echo "Add a failing test first, or put 'TDD-exception: <reason>' in the commit message." >&2
exit 1
