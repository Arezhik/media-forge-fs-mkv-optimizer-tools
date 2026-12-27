#!/usr/bin/env bash
# Run the strict CTest suite and record red/green for the Grok hook.
# A filtered run can record red. Only a full run can record green.
set -uo pipefail

root="$(cd "$(dirname "$0")/.." && pwd)"
log="$(mktemp)"
trap 'rm -f "$log"' EXIT

full=1
for arg in "$@"; do
  case "$arg" in
    -R|--filter|--filter=*|--skip|--skip=*) full=0 ;;
  esac
done

set +e
# Prefer verify-tdd.sh if present; otherwise plain ctest
if [ -x "$root/scripts/verify-tdd.sh" ]; then
  "$root/scripts/verify-tdd.sh" "$@" 2>&1 | tee "$log"
  code="${PIPESTATUS[0]}"
else
  ctest --test-dir build/dev --output-on-failure "$@" 2>&1 | tee "$log"
  code="${PIPESTATUS[0]}"
fi
set -e
python3 "$root/scripts/tdd_guard.py" record --log "$log" --exit "$code" --full-suite "$full"

# Optional TDD retrospective (only on full-suite closeouts)
if [ "$full" -eq 1 ] && [ -x "$root/scripts/run-tdd-retro.sh" ]; then
  "$root/scripts/run-tdd-retro.sh" || true
fi

exit "$code"
