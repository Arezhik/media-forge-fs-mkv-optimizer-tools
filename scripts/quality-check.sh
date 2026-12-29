#!/usr/bin/env bash
# Formatting and static-analysis gate for first-party tests and mf_* sidecars.
#
# Bash 3.2 compatible. Paths with spaces stay one argument: git output is
# NUL-delimited and every tool invocation quotes its path.
#
#   ./scripts/quality-check.sh [--mode all|format|analyze]
#       [--base REF] [--build-dir DIR] [--require-tools]
#
# Format follows scripts/verify-tdd.sh: clang-format --dry-run --Werror on
# added files and on changed first-party files (including mf_* sidecars), and
# clang-format-diff without -i on changed lines of upstream files. Vendored
# trees are skipped.
#
# Analyze runs clang-tidy and cppcheck on changed tests/unit/*.c and mf_*.c
# files, and on a unit test or sidecar that includes a changed file. Findings
# in first-party code fail. Findings in included upstream code fail only on
# lines the diff changes; other upstream findings are recorded and excluded.
# A missing tool prints a notice unless --require-tools or CI=true.
#
# The caller owns nothing this script allocates. Temporary files are removed
# on exit.

set -eu
set -o pipefail

unset CDPATH
export LC_ALL=C

mode=all
require_tools=0
base_arg=""
build_dir=""

while [ $# -gt 0 ]; do
  case "$1" in
    --mode)
      if [ $# -lt 2 ]; then
        printf 'error: --mode requires a value\n' >&2
        exit 2
      fi
      shift
      mode=$1
      ;;
    --mode=*)
      mode=${1#--mode=}
      ;;
    --require-tools)
      require_tools=1
      ;;
    --base)
      if [ $# -lt 2 ]; then
        printf 'error: --base requires a ref\n' >&2
        exit 2
      fi
      shift
      base_arg=$1
      ;;
    --base=*)
      base_arg=${1#--base=}
      ;;
    --build-dir)
      if [ $# -lt 2 ]; then
        printf 'error: --build-dir requires a path\n' >&2
        exit 2
      fi
      shift
      build_dir=$1
      ;;
    --build-dir=*)
      build_dir=${1#--build-dir=}
      ;;
    --)
      shift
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
      printf 'error: unexpected argument: %s\n' "$1" >&2
      exit 2
      ;;
  esac
  shift
done

case "$mode" in
  all|format|analyze) ;;
  *)
    printf 'error: unknown mode: %s\n' "$mode" >&2
    exit 2
    ;;
esac

if [ "${CI:-}" = "true" ]; then
  require_tools=1
fi

root=$(git rev-parse --show-toplevel)
# pwd -P and git can disagree when a parent is a symlink (macOS /var ->
# /private/var, or a Git Bash drive mount). Compare diagnostics against the
# same physical path the shell uses for pwd -P.
if [ -d "$root" ]; then
  _root_phys=$(cd -P "$root" 2>/dev/null && pwd -P || true)
  if [ -n "$_root_phys" ]; then
    root=$_root_phys
  fi
fi
cd "$root"

if [ -z "$build_dir" ]; then
  build_dir="build/dev"
fi

if [ -n "$base_arg" ]; then
  base=$base_arg
elif git rev-parse --verify --quiet origin/master >/dev/null 2>&1; then
  base=$(git merge-base HEAD origin/master)
elif git rev-parse --verify --quiet master >/dev/null 2>&1; then
  base=$(git merge-base HEAD master)
else
  base=HEAD
fi

if ! git rev-parse --verify --quiet "${base}^{commit}" >/dev/null 2>&1; then
  printf 'error: unknown base: %s\n' "$base" >&2
  exit 1
fi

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
  make_tmp_path=$(mktemp "${TMPDIR:-/tmp}/quality-check.XXXXXX") || return $?
  tmpfiles[${#tmpfiles[@]}]=$make_tmp_path
}

failed=0
tools_failed=0
have_format=0
have_format_diff=0
have_tidy=0
have_cppcheck=0
format_diff_bin="clang-format-diff"

note_missing() {
  if [ "$require_tools" -eq 1 ]; then
    printf 'error: %s is not installed\n' "$1" >&2
    tools_failed=1
  else
    printf 'notice: %s is not installed; skipping\n' "$1" >&2
  fi
}

if [ "$mode" = "format" ] || [ "$mode" = "all" ]; then
  if command -v clang-format >/dev/null 2>&1; then
    have_format=1
  else
    note_missing clang-format
  fi
  if command -v clang-format-diff >/dev/null 2>&1; then
    format_diff_bin="clang-format-diff"
    have_format_diff=1
  elif command -v clang-format-diff.py >/dev/null 2>&1; then
    format_diff_bin="clang-format-diff.py"
    have_format_diff=1
  else
    have_format_diff=0
  fi
fi

if [ "$mode" = "analyze" ] || [ "$mode" = "all" ]; then
  if command -v clang-tidy >/dev/null 2>&1; then
    have_tidy=1
  else
    note_missing clang-tidy
  fi
  if command -v cppcheck >/dev/null 2>&1; then
    have_cppcheck=1
  else
    note_missing cppcheck
  fi
fi

is_vendored() {
  case "$1" in
    tests/third_party/*|libmatroska2/tremor/*|libmatroska2/lzokay/*|libmatroska2/bzip2/*)
      return 0
      ;;
  esac
  return 1
}

is_upstream_tree() {
  case "$1" in
    corec/*|libebml2/*|libmatroska2/*|mkclean/*|mkvalidator/*|mkparts/*)
      return 0
      ;;
  esac
  return 1
}

is_mf_sidecar() {
  _base=${1##*/}
  case "$_base" in
    mf_*.c|mf_*.h) return 0 ;;
  esac
  return 1
}

is_analysis_root() {
  case "$1" in
    corec/*) return 1 ;;
  esac
  if is_vendored "$1"; then
    return 1
  fi
  _base=${1##*/}
  case "$1" in
    tests/unit/*)
      _rest=${1#tests/unit/}
      case "$_rest" in
        */*) return 1 ;;
      esac
      case "$_base" in
        *.c) return 0 ;;
      esac
      return 1
      ;;
  esac
  case "$_base" in
    mf_*.c) return 0 ;;
  esac
  return 1
}

is_first_party_path() {
  if is_vendored "$1"; then
    return 1
  fi
  if is_mf_sidecar "$1"; then
    return 0
  fi
  if is_upstream_tree "$1"; then
    return 1
  fi
  return 0
}

normalize_path() {
  # clang-tidy prints included sources as ".../tests/unit/../../mkparts/mkparts.c"
  # or as an absolute path through a symlinked temp dir (/var vs /private/var).
  # Resolve an existing directory, then collapse "." and ".." so the path is
  # classified as upstream, not first-party. Bash 3.2: no realpath(1).
  _p=$1
  _p=${_p%$'\r'}
  _p=${_p//\\//}

  _rdir=${_p%/*}
  _rbase=${_p##*/}
  if [ "$_rdir" = "$_p" ]; then
    _rdir=.
  fi
  if [ -d "$_rdir" ]; then
    _rabs=$(cd -P "$_rdir" 2>/dev/null && pwd -P || true)
    if [ -n "$_rabs" ]; then
      if [ -z "$_rbase" ] || [ "$_rbase" = "." ]; then
        _p=$_rabs
      else
        _p="$_rabs/$_rbase"
      fi
    fi
  fi

  # Tools may print C:/repo/file.c while pwd -P prints /c/repo or
  # /cygdrive/c/repo. Rewrite only a drive-letter form so both sides match.
  _rootcmp=$root
  case "$_p" in
    [A-Za-z]:/*)
      _letter=$(printf '%.1s' "$_p" | tr '[:upper:]' '[:lower:]')
      _rest=${_p#?:}
      case "$_rootcmp" in
        /cygdrive/[A-Za-z]/*)
          _p="/cygdrive/$_letter$_rest"
          ;;
        /[A-Za-z]/*)
          _first=${_rootcmp#/}
          _first=${_first%%/*}
          if [ "$_first" = "$_letter" ]; then
            _p="/$_letter$_rest"
          fi
          ;;
        [A-Za-z]:/*)
          _rletter=$(printf '%.1s' "$_rootcmp" | tr '[:upper:]' '[:lower:]')
          _rootcmp="/$_rletter${_rootcmp#?:}"
          _p="/$_letter$_rest"
          ;;
      esac
      ;;
  esac

  case "$_p" in
    "$_rootcmp"/*) _p=${_p#"$_rootcmp"/} ;;
  esac
  case "$_p" in
    ./*) _p=${_p#./} ;;
  esac

  _absolute=0
  case "$_p" in
    //*) _absolute=2 ;;
    /*) _absolute=1 ;;
  esac

  _out=""
  _oldifs=$IFS
  IFS=/
  set -f
  # shellcheck disable=SC2086
  for _part in $_p; do
    case "$_part" in
      ""|.)
        continue
        ;;
      ..)
        case "$_out" in
          */*) _out=${_out%/*} ;;
          *) _out="" ;;
        esac
        ;;
      *)
        if [ -n "$_out" ]; then
          _out="$_out/$_part"
        else
          _out=$_part
        fi
        ;;
    esac
  done
  set +f
  IFS=$_oldifs
  if [ "$_absolute" -eq 2 ]; then
    _out="//$_out"
  elif [ "$_absolute" -eq 1 ]; then
    _out="/$_out"
  fi
  printf '%s\n' "$_out"
}

list_has() {
  _needle=$1
  shift
  _i=0
  _n=$#
  while [ "$_i" -lt "$_n" ]; do
    eval "_item=\${$((_i + 1))}"
    if [ "$_item" = "$_needle" ]; then
      return 0
    fi
    _i=$((_i + 1))
  done
  return 1
}

# Changed-line index. One "path:line" entry per added or edited new-file line.
changed_index=""
changed_ready=""

ensure_changed_lines() {
  _rel=$1
  case "
$changed_ready
" in
    *"
$_rel
"*) return 0 ;;
  esac
  changed_ready="$changed_ready
$_rel"
  _diff=$(git diff -U0 --no-color "$base" -- "$_rel" || true)
  _oldifs=$IFS
  IFS='
'
  # shellcheck disable=SC2086
  set -f
  for _hunk in $_diff; do
    case "$_hunk" in
      @@*) ;;
      *) continue ;;
    esac
    _rest=${_hunk#@@ }
    _rest=${_rest%% @@*}
    _plus=${_rest#* }
    _plus=${_plus%% *}
    _plus=${_plus#+}
    case "$_plus" in
      *,*)
        _start=${_plus%%,*}
        _count=${_plus#*,}
        ;;
      *)
        _start=$_plus
        _count=1
        ;;
    esac
    case "$_start" in
      ''|*[!0-9]*) continue ;;
    esac
    case "$_count" in
      ''|*[!0-9]*) continue ;;
    esac
    if [ "$_count" -eq 0 ]; then
      continue
    fi
    _k=0
    while [ "$_k" -lt "$_count" ]; do
      _ln=$((_start + _k))
      changed_index="$changed_index
${_rel}:${_ln}"
      _k=$((_k + 1))
    done
  done
  set +f
  IFS=$_oldifs
}

line_is_changed() {
  ensure_changed_lines "$1"
  case "
$changed_index
" in
    *"
$1:$2
"*) return 0 ;;
  esac
  return 1
}

record_diag() {
  _canon=$1
  _path=${_canon%%:*}
  _rest=${_canon#*:}
  _line=${_rest%%:*}
  if is_vendored "$_path"; then
    return 0
  fi
  if is_first_party_path "$_path"; then
    printf 'quality-check: finding: %s\n' "$_canon" >&2
    failed=1
    return 0
  fi
  if line_is_changed "$_path" "$_line"; then
    printf 'quality-check: finding: %s\n' "$_canon" >&2
    failed=1
    return 0
  fi
  printf 'excluded pre-existing upstream finding: %s\n' "$_canon"
}

handle_diag_line() {
  _line=$1
  _line=${_line%$'\r'}
  [ -n "$_line" ] || return 0
  case "$_line" in
    \[*\(*\)*)
      _inner=${_line#\[}
      _loc=${_inner%%]*}
      _rest=${_inner#*]:}
      _path=${_loc%%:*}
      _lineno=${_loc#*:}
      case "$_lineno" in
        *[!0-9]*) return 0 ;;
      esac
      _sev=${_rest#*(}
      _sev=${_sev%%)*}
      _msg=${_rest#*)}
      _msg=${_msg#" "}
      case "$_sev" in
        warning|error|performance|portability|style) ;;
        *) return 0 ;;
      esac
      _path=$(normalize_path "$_path")
      record_diag "$_path:$_lineno: $_sev: $_msg"
      return 0
      ;;
  esac
  if [[ "$_line" =~ ^(.+):([0-9]+):([0-9]+):[[:space:]]*(warning|error|performance|portability|style):[[:space:]]*(.*)$ ]]; then
    _path=$(normalize_path "${BASH_REMATCH[1]}")
    _lineno=${BASH_REMATCH[2]}
    _col=${BASH_REMATCH[3]}
    _sev=${BASH_REMATCH[4]}
    _msg=${BASH_REMATCH[5]}
    record_diag "$_path:$_lineno:$_col: $_sev: $_msg"
  fi
}

parse_diag_file() {
  while IFS= read -r _dline || [ -n "$_dline" ]; do
    handle_diag_line "$_dline"
  done < "$1"
}

run_tidy() {
  _path=$1
  make_tmp
  _out=$make_tmp_path
  make_tmp
  _err=$make_tmp_path
  set +e
  # The source path is positional. clang-tidy treats arguments after "--"
  # as extra compiler options, not as translation units.
  clang-tidy -p "$build_dir" "$_path" >"$_out" 2>"$_err"
  _status=$?
  set -e
  if [ "$_status" -ge 2 ]; then
    printf 'error: clang-tidy failed on %s (exit %s)\n' "$_path" "$_status" >&2
    failed=1
  fi
  parse_diag_file "$_out"
  parse_diag_file "$_err"
}

run_cppcheck() {
  _path=$1
  make_tmp
  _out=$make_tmp_path
  make_tmp
  _err=$make_tmp_path
  # __linux__ and __GNUC__ are compiler built-ins, not compile_commands -D
  # flags. Without them cppcheck hits portab.h's #error and stops.
  # normalCheckLevelMaxBranches is cppcheck's notice that an included upstream
  # translation unit has more branches than the default limit. It is not a
  # defect in the test or sidecar.
  _uname=$(uname -s 2>/dev/null || true)
  _def1=""
  _def2=""
  case "$_uname" in
    Linux)
      _def1="-D__linux__"
      _def2="-D__GNUC__"
      ;;
    Darwin)
      _def1="-D__APPLE__"
      _def2="-D__GNUC__"
      ;;
    MINGW*|MSYS*|CYGWIN*)
      _def1="-D_WIN32"
      ;;
  esac
  set -- \
    --enable=warning,performance,portability \
    --error-exitcode=1 \
    --std=c17 \
    --template=gcc \
    --suppress=normalCheckLevelMaxBranches
  if [ -n "$_def1" ]; then
    set -- "$@" "$_def1"
  fi
  if [ -n "$_def2" ]; then
    set -- "$@" "$_def2"
  fi
  if [ -f "$build_dir/compile_commands.json" ]; then
    # cppcheck rejects --project together with a positional source path.
    set -- "$@" --project="$build_dir/compile_commands.json" --file-filter="$_path"
  else
    set -- "$@" "$_path"
  fi
  set +e
  cppcheck "$@" >"$_out" 2>"$_err"
  _status=$?
  set -e
  if [ "$_status" -ge 2 ]; then
    printf 'error: cppcheck failed on %s (exit %s)\n' "$_path" "$_status" >&2
    failed=1
  fi
  parse_diag_file "$_out"
  parse_diag_file "$_err"
}

check_format_file() {
  _status=$1
  _path=$2
  if is_vendored "$_path"; then
    return 0
  fi
  if [ ! -f "$_path" ]; then
    return 0
  fi
  _whole=0
  case "$_status" in
    A*) _whole=1 ;;
  esac
  if [ "$_whole" -eq 0 ]; then
    if is_upstream_tree "$_path" && ! is_mf_sidecar "$_path"; then
      _whole=0
    else
      _whole=1
    fi
  fi
  if [ "$_whole" -eq 1 ]; then
    if [ "$have_format" -ne 1 ]; then
      return 0
    fi
    if ! clang-format --dry-run --Werror -- "$_path"; then
      printf 'quality-check: format: %s\n' "$_path" >&2
      failed=1
    fi
    return 0
  fi
  if [ "$have_format_diff" -ne 1 ]; then
    note_missing clang-format-diff
    return 0
  fi
  make_tmp
  _out=$make_tmp_path
  set +e
  git diff -U0 --no-color "$base" -- "$_path" | "$format_diff_bin" -p1 >"$_out"
  _status_diff=$?
  set -e
  if [ -s "$_out" ]; then
    printf 'quality-check: format: %s\n' "$_path" >&2
    failed=1
    return 0
  fi
  if [ "$_status_diff" -ne 0 ]; then
    printf 'error: clang-format-diff failed on %s (exit %s)\n' "$_path" "$_status_diff" >&2
    failed=1
  fi
}

file_includes_basename() {
  _file=$1
  _base=$2
  [ -f "$_file" ] || return 1
  while IFS= read -r _iline || [ -n "$_iline" ]; do
    case "$_iline" in
      *#*include*) ;;
      *) continue ;;
    esac
    case "$_iline" in
      *"\"$_base\""*|*"/${_base}\""*|*"/$_base\""*|*"<$_base>"*)
        return 0
        ;;
    esac
  done < "$_file"
  return 1
}

array_contains() {
  _needle=$1
  shift
  _i=0
  _n=$#
  while [ "$_i" -lt "$_n" ]; do
    eval "_item=\${$((_i + 1))}"
    if [ "$_item" = "$_needle" ]; then
      return 0
    fi
    _i=$((_i + 1))
  done
  return 1
}

sort_paths() {
  # Insertion sort. Prints one path per line. Bash 3.2, no external sort.
  _n=$#
  if [ "$_n" -eq 0 ]; then
    return 0
  fi
  _i=1
  while [ "$_i" -le "$_n" ]; do
    eval "_sorted_$_i=\${$_i}"
    _i=$((_i + 1))
  done
  _i=2
  while [ "$_i" -le "$_n" ]; do
    eval "_key=\$_sorted_$_i"
    _j=$((_i - 1))
    while [ "$_j" -ge 1 ]; do
      eval "_cur=\$_sorted_$_j"
      if [ "$_cur" \> "$_key" ]; then
        _next=$((_j + 1))
        eval "_sorted_$_next=\$_cur"
        _j=$((_j - 1))
      else
        break
      fi
    done
    _next=$((_j + 1))
    eval "_sorted_$_next=\$_key"
    _i=$((_i + 1))
  done
  _i=1
  while [ "$_i" -le "$_n" ]; do
    eval "printf '%s\n' \"\$_sorted_$_i\""
    _i=$((_i + 1))
  done
}

make_tmp
status_file=$make_tmp_path
git diff -z --name-status --diff-filter=ACMRT "$base" -- '*.c' '*.h' >"$status_file" || true

fmt_status=()
fmt_path=()
changed_bases=()
analysis=()

while true; do
  IFS= read -r -d '' st || break
  [ -n "$st" ] || break
  case "$st" in
    R*|C*)
      IFS= read -r -d '' newpath || break
      IFS= read -r -d '' oldpath || break
      path=$newpath
      ;;
    *)
      IFS= read -r -d '' path || break
      ;;
  esac
  [ -n "$path" ] || continue
  fmt_status[${#fmt_status[@]}]=$st
  fmt_path[${#fmt_path[@]}]=$path
  _bn=${path##*/}
  changed_bases[${#changed_bases[@]}]=$_bn
  case "$path" in
    *.c)
      if is_analysis_root "$path"; then
        analysis[${#analysis[@]}]=$path
      fi
      ;;
  esac
done <"$status_file"

if [ "$mode" = "analyze" ] || [ "$mode" = "all" ]; then
  make_tmp
  all_c=$make_tmp_path
  git ls-files -z -- '*.c' >"$all_c" || true
  while true; do
    IFS= read -r -d '' rel || break
    [ -n "$rel" ] || break
    if ! is_analysis_root "$rel"; then
      continue
    fi
    if [ ${#analysis[@]} -gt 0 ] && array_contains "$rel" "${analysis[@]}"; then
      continue
    fi
    _hit=0
    if [ ${#changed_bases[@]} -gt 0 ]; then
      _bi=0
      _bn=${#changed_bases[@]}
      while [ "$_bi" -lt "$_bn" ]; do
        if file_includes_basename "$rel" "${changed_bases[$_bi]}"; then
          _hit=1
          break
        fi
        _bi=$((_bi + 1))
      done
    fi
    if [ "$_hit" -eq 1 ]; then
      analysis[${#analysis[@]}]=$rel
    fi
  done <"$all_c"
fi

if [ "$mode" = "format" ] || [ "$mode" = "all" ]; then
  _i=0
  _n=${#fmt_path[@]}
  while [ "$_i" -lt "$_n" ]; do
    check_format_file "${fmt_status[$_i]}" "${fmt_path[$_i]}"
    _i=$((_i + 1))
  done
fi

if [ "$mode" = "analyze" ] || [ "$mode" = "all" ]; then
  if [ ${#analysis[@]} -gt 0 ]; then
    make_tmp
    sorted_file=$make_tmp_path
    sort_paths "${analysis[@]}" >"$sorted_file"
    while IFS= read -r apath || [ -n "$apath" ]; do
      [ -n "$apath" ] || continue
      if [ "$have_tidy" -eq 1 ]; then
        run_tidy "$apath"
      fi
      if [ "$have_cppcheck" -eq 1 ]; then
        run_cppcheck "$apath"
      fi
    done <"$sorted_file"
  fi
fi

if [ "$tools_failed" -ne 0 ] || [ "$failed" -ne 0 ]; then
  exit 1
fi
exit 0
