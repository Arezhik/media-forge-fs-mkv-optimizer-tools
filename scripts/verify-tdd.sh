#!/usr/bin/env bash
# Configure, build, run CTest, and check C/H formatting without modifying files.
#
# Usage:
#   ./scripts/verify-tdd.sh [--sanitizers] [--require-format] [--base <ref>] [<test_filter>]
#
# On Windows, run this script under Git Bash. When MSYSTEM is set, or uname/OSTYPE
# identifies MINGW, MSYS, or Cygwin, the build uses --config Release and CTest
# uses -C Release so multi-config generators select the Release configuration.
# Job count is nproc on Linux, sysctl -n hw.ncpu on macOS, or 1 when neither is available.

set -euo pipefail

unset CDPATH
export LC_ALL=C

preset=dev
require_format=0
base_arg=""
filter=""

while [ $# -gt 0 ]; do
  case "$1" in
    --sanitizers)
      preset=asan-ubsan
      ;;
    --require-format)
      require_format=1
      ;;
    --base)
      if [ $# -lt 2 ]; then
        printf '%s\n' "error: --base requires a ref" >&2
        exit 2
      fi
      shift
      base_arg=$1
      ;;
    --base=*)
      base_arg=${1#--base=}
      ;;
    --)
      shift
      if [ $# -gt 0 ]; then
        if [ -n "$filter" ]; then
          printf 'error: unexpected argument: %s\n' "$1" >&2
          exit 2
        fi
        filter=$1
        shift
      fi
      if [ $# -gt 0 ]; then
        printf 'error: unexpected argument: %s\n' "$1" >&2
        exit 2
      fi
      break
      ;;
    -*)
      printf 'error: unknown option: %s\n' "$1" >&2
      exit 2
      ;;
    *)
      if [ -n "$filter" ]; then
        printf 'error: unexpected argument: %s\n' "$1" >&2
        exit 2
      fi
      filter=$1
      ;;
  esac
  shift
done

root=$(git rev-parse --show-toplevel)
cd "$root"

tmpfiles=()
cleanup() {
  i=0
  n=${#tmpfiles[@]}
  while [ "$i" -lt "$n" ]; do
    rm -f "${tmpfiles[$i]}"
    i=$((i + 1))
  done
}
trap cleanup EXIT

make_tmp() {
  make_tmp_path=$(mktemp "${TMPDIR:-/tmp}/verify-tdd.XXXXXX") || return $?
  tmpfiles[${#tmpfiles[@]}]="$make_tmp_path"
  return 0
}

resolve_base() {
  if [ -n "$base_arg" ]; then
    printf '%s\n' "$base_arg"
    return 0
  fi
  if git rev-parse --verify --quiet origin/master >/dev/null 2>&1; then
    git merge-base HEAD origin/master
    return 0
  fi
  if git rev-parse --verify --quiet master >/dev/null 2>&1; then
    git merge-base HEAD master
    return 0
  fi
  printf '%s\n' "HEAD"
}

job_count() {
  uname_s=$(uname -s 2>/dev/null || printf '%s' "unknown")
  jobs=1
  case "$uname_s" in
    Linux)
      if command -v nproc >/dev/null 2>&1; then
        jobs=$(nproc)
      fi
      ;;
    Darwin)
      if command -v sysctl >/dev/null 2>&1; then
        jobs=$(sysctl -n hw.ncpu)
      fi
      ;;
    *)
      if command -v nproc >/dev/null 2>&1; then
        jobs=$(nproc)
      elif command -v sysctl >/dev/null 2>&1; then
        jobs=$(sysctl -n hw.ncpu)
      fi
      ;;
  esac
  case "$jobs" in
    ''|*[!0-9]*) jobs=1 ;;
    0) jobs=1 ;;
  esac
  printf '%s\n' "$jobs"
}

use_release_config() {
  case "${OSTYPE:-}" in
    msys*|cygwin*|win32*)
      return 0
      ;;
  esac
  if [ -n "${MSYSTEM:-}" ]; then
    return 0
  fi
  case "$uname_s" in
    MINGW*|MSYS*|CYGWIN*)
      return 0
      ;;
  esac
  return 1
}

is_upstream() {
  case "$1" in
    corec/*|libebml2/*|libmatroska2/*|mkclean/*|mkvalidator/*|mkparts/*)
      return 0
      ;;
  esac
  return 1
}

is_mf_sidecar() {
  base_name=${1##*/}
  case "$base_name" in
    mf_*.c|mf_*.h)
      return 0
      ;;
  esac
  return 1
}

add_file() {
  rel=$1
  [ -n "$rel" ] || return 0
  case "$rel" in
    tests/third_party/*|libmatroska2/tremor/*|libmatroska2/lzokay/*|libmatroska2/bzip2/*)
      return 0
      ;;
  esac
  [ -f "$rel" ] || return 0
  i=0
  while [ "$i" -lt "${#files[@]}" ]; do
    if [ "${files[$i]}" = "$rel" ]; then
      return 0
    fi
    i=$((i + 1))
  done
  files[${#files[@]}]="$rel"
  return 0
}

read_nul_paths() {
  nul_path=$1
  while IFS= read -r -d '' rel; do
    add_file "$rel"
  done < "$nul_path"
  return 0
}

sort_files() {
  n=${#files[@]}
  i=0
  while [ "$i" -lt "$n" ]; do
    j=$((i + 1))
    while [ "$j" -lt "$n" ]; do
      if [[ "${files[$j]}" < "${files[$i]}" ]]; then
        swap="${files[$i]}"
        files[$i]="${files[$j]}"
        files[$j]="$swap"
      fi
      j=$((j + 1))
    done
    i=$((i + 1))
  done
  return 0
}

collect_files() {
  files=()
  make_tmp || return $?
  tracked=$make_tmp_path
  git -c color.ui=false diff -z --name-only --diff-filter=ACMRT "$base" -- '*.c' '*.h' > "$tracked" || return $?
  read_nul_paths "$tracked" || return $?
  make_tmp || return $?
  untracked=$make_tmp_path
  git -c color.ui=false ls-files -z --others --exclude-standard -- '*.c' '*.h' > "$untracked" || return $?
  read_nul_paths "$untracked" || return $?
  sort_files
  return 0
}

format_changed_lines() {
  rel=$1
  make_tmp || return $?
  diff_tmp=$make_tmp_path
  git -c color.ui=false diff -U0 --no-color "$base" -- "$rel" > "$diff_tmp" || return $?
  range_flags=()
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%$'\r'}
    case "$line" in
      @@*)
        plus=${line#*+}
        plus=${plus%% *}
        start=${plus%%,*}
        count=1
        case "$plus" in
          *,*) count=${plus#*,} ;;
        esac
        case "$start" in
          ''|*[!0-9]*) continue ;;
        esac
        case "$count" in
          ''|*[!0-9]*) continue ;;
        esac
        if [ "$count" -gt 0 ]; then
          end=$((start + count - 1))
          range_flags[${#range_flags[@]}]="--lines=${start}:${end}"
        fi
        ;;
    esac
  done < "$diff_tmp"
  if [ "${#range_flags[@]}" -eq 0 ]; then
    return 0
  fi
  clang-format --dry-run --Werror "${range_flags[@]}" -- "$rel"
  return $?
}

format_file() {
  rel=$1
  if is_upstream "$rel" && ! is_mf_sidecar "$rel" && git cat-file -e "${base}:${rel}" >/dev/null 2>&1; then
    format_changed_lines "$rel"
    return $?
  fi
  clang-format --dry-run --Werror -- "$rel"
  return $?
}

format_tree() {
  base=$(resolve_base) || return $?
  collect_files || return $?
  i=0
  while [ "$i" -lt "${#files[@]}" ]; do
    format_file "${files[$i]}" || return $?
    i=$((i + 1))
  done
  return 0
}

uname_s=$(uname -s 2>/dev/null || printf '%s' "unknown")
jobs=$(job_count)

if [ ! -f "build/${preset}/CMakeCache.txt" ]; then
  cmake --preset "$preset" || exit $?
fi

if use_release_config; then
  cmake --build --preset "$preset" --config Release --parallel "$jobs" || exit $?
else
  cmake --build --preset "$preset" --parallel "$jobs" || exit $?
fi

ctest_cmd=(--test-dir "build/${preset}")
if use_release_config; then
  ctest_cmd[${#ctest_cmd[@]}]=-C
  ctest_cmd[${#ctest_cmd[@]}]=Release
fi

if [ -n "$filter" ]; then
  make_tmp || exit $?
  list_tmp=$make_tmp_path
  ctest "${ctest_cmd[@]}" -N -R "$filter" > "$list_tmp" || exit $?
  count=""
  while IFS= read -r line || [ -n "$line" ]; do
    line=${line%$'\r'}
    case "$line" in
      "Total Tests:"*)
        count=${line#Total Tests:}
        count=${count#" "}
        ;;
    esac
  done < "$list_tmp"
  if [ -z "$count" ] || [ "$count" -eq 0 ]; then
    printf 'error: no tests matched filter: %s\n' "$filter" >&2
    exit 1
  fi
  ctest "${ctest_cmd[@]}" --output-on-failure -R "$filter" || exit $?
else
  ctest "${ctest_cmd[@]}" --output-on-failure || exit $?
fi

if ! command -v clang-format >/dev/null 2>&1; then
  if [ "$require_format" -eq 1 ] || [ "${CI:-}" = "true" ]; then
    printf '%s\n' "error: clang-format is required but was not found" >&2
    exit 1
  fi
  printf '%s\n' "notice: clang-format not found; formatting step skipped" >&2
else
  format_tree || exit $?
fi

printf '%s\n' "verify-tdd: ok"
# Optional TDD retrospective (only on full-suite runs / closeout)
if [ -z "$filter" ] && [ -x "./scripts/run-tdd-retro.sh" ]; then
  ./scripts/run-tdd-retro.sh || true
fi
