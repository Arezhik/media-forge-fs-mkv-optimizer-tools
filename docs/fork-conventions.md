# Fork conventions

This tree is a fork of [Matroska-Org/foundation-source](https://github.com/Matroska-Org/foundation-source). The rules here cover new fork work. Upstream files keep the layout they already have.

How to pull upstream fixes is in [upstream-sync.md](upstream-sync.md).

## Where notes live

`docs/` holds fork decisions and other prose:

- design and convention notes live in `docs/`
- benchmarks (buffer sizes, timings, and similar results) live in `docs/benchmarks/`
- upstream pull, rebase, and cherry-pick notes live in [upstream-sync.md](upstream-sync.md)

Keep the repo root free of notes. Do not add `NOTES`, `TODO`, or design write-ups next to `CMakeLists.txt`. The root keeps the build files, the upstream `README.md`, and the lint config (`.clang-format`, `.clang-tidy`).

## Leave upstream files whole

Do not split an existing upstream `.c` or `.h`, and do not reformat one. Moving functions into a new file breaks blame and makes a rebase onto `upstream/master` harder. A behavior change inside an upstream file is limited to the lines that must change.

That includes the upstream trees:

- `corec/`
- `libebml2/`
- `libmatroska2/`
- `mkclean/`
- `mkvalidator/`
- `mkparts/`

Vendored code stays untouched. Do not edit, reformat, or tidy:

- `libmatroska2/tremor/`
- `libmatroska2/lzokay/`

`.clang-format` describes new and changed fork files. It is not a request to restyle upstream history. Upstream sources often use tabs and their own brace layout. Leave that layout in place.

When a change touches an upstream file, format and tidy only the changed lines. Do not run `clang-format -i` on the whole upstream file. A new inline edit in an upstream file is wrapped as described in `AGENTS.md` (`MEDIA-FORGE FORK START` / `MEDIA-FORGE FORK END`). Do not add those markers to fork edits that are already in the tree.

## Modules: one `.c` and one `.h`

A module is a `.c` file plus its `.h`. There are no classes. `static` functions and `static` file-scope variables are private to that `.c`. Names declared in the header are the public surface.

Put new fork logic in a small, focused pair of files, and register the `.c` in the existing `CMakeLists.txt` for that directory. Do this for:

- CLI shims
- platform and UTF-8 helpers
- buffering
- tests

Place the files beside the tool that uses them (`mkclean/`, `mkvalidator/`, `mkparts/`) or under `corec/tests/` when they are tests. Do not grow an upstream `.c` to hold that logic, and do not add a second build system.

Name a substantial new feature `mf_<feature>.c` and `mf_<feature>.h`, and register the `.c` on the tool executable that uses it. Keep the `FORK_<MODULE>_H` include guard from the section below. A module that already has another name stays as it is.

Register a helper by adding its `.c` to the existing executable in that tool's `CMakeLists.txt`:

```cmake
add_executable("mkclean" mkclean.c utf8_path.c)
```

Register a test in `corec/tests/CMakeLists.txt` the same way the current tests are registered:

```cmake
add_executable("buf_test" buf_test.c)
target_link_libraries("buf_test" PUBLIC "corec")
```

Name the pair together (`utf8_path.c`, `utf8_path.h`). The `.c` includes its own header first.

### Prefixes and header guards

Public functions, types, and macros use a short module prefix (`utf8_`, `cli_`, `buf_`) so they do not collide with corec, libebml2, or libmatroska2.

Each public header has one include guard, `FORK_<MODULE>_H`:

```c
#ifndef FORK_UTF8_PATH_H
#define FORK_UTF8_PATH_H
/* declarations */
#endif
```

Do not start a guard with an underscore. Identifiers like `__UTF8_PATH_H` are reserved. Upstream headers use an older guard style; new fork headers use `FORK_<MODULE>_H`.

### Ownership and memory

The header comment on every allocating function says who allocates and who frees.

- Pair a create function with a free function, or state that the caller owns the pointer and must `free` it.
- Check every `malloc`, `calloc`, and `realloc` result before use.
- On `realloc` failure the original block is still valid. Keep the old pointer until the returned pointer is non-NULL. Assigning `p = realloc(p, n)` drops the only copy of `p` when allocation fails.
- If a later step in the same function fails, free every block that function already allocated, then return an error.
- Free only memory this call owns. Do not free stack memory or string literals.

### C17, macOS, and Windows 10

New code is C17. The root `CMakeLists.txt` sets `CMAKE_C_STANDARD` to 17 and `CMAKE_C_STANDARD_REQUIRED` to `ON`. The `dev` preset sets the same values. `DEV_MODE` turns compiler extensions off. Fork code compiles as ISO C17.

Ship both macOS and Windows 10.

- Prefer the C standard library.
- A platform-only call sits behind `#if defined(_WIN32)` or `#if defined(__APPLE__)`, and the other OS has a real branch in that module or a sibling file.
- POSIX-only calls (`unistd.h`, `open`, `mmap`) stay in the non-Windows branch. Win32-only calls (`CreateFileW`, `MultiByteToWideChar`) stay in the `_WIN32` branch.
- Stay within the macOS deployment floor in `CMAKE_OSX_DEPLOYMENT_TARGET` (10.11 unless the cache sets another value). A newer OS API needs a guard and a fallback.
- Treat UTF-8 as the encoding for paths and CLI text. Keep Windows wide-character APIs inside the guarded helper.

## Local TDD verification

`./scripts/verify-tdd.sh` is the local build, CTest, and `clang-format --dry-run` check. It does not modify files. On Windows, run it under Git Bash. Multi-config builds there use `cmake --config Release` and `ctest -C Release`.

Focused red-green loop:

```sh
./scripts/verify-tdd.sh test_mkclean_unit
```

Before a pull request:

```sh
./scripts/verify-tdd.sh
./scripts/verify-tdd.sh --sanitizers
```

New fork `.c` and `.h` files are checked whole. Existing upstream files under `corec/`, `libebml2/`, `libmatroska2/`, `mkclean/`, `mkvalidator/`, and `mkparts/` are checked only on the changed lines. A newly added `mf_*` sidecar in those directories is checked whole. `tests/third_party/`, `libmatroska2/tremor/`, `libmatroska2/lzokay/`, and `libmatroska2/bzip2/` are left out. If `clang-format` is not installed, the script prints a notice and continues; `--require-format` or `CI=true` fails instead. The manual format and tidy commands below are the rule the script applies.

## Scoped strict warnings

`mf_strict_warnings` is an INTERFACE library defined in the root `CMakeLists.txt` before the subdirectories. Each C flag is added only when `check_c_compiler_flag` accepts it. MSVC gets `/W4`, `/we4013`, and `/we4133` the same way.

`mf_apply_strict_warnings(target)` links that interface onto one fork target. `mf_add_sidecar_library(name sources...)` creates a static library for an `mf_*` sidecar and applies the strict flags to that library only. Link the sidecar library into the CLI executable. Do not link `mf_strict_warnings` onto `corec`, `libebml2`, `libmatroska2`, vendored Unity, or an upstream CLI target. There is no `mf_*` sidecar in the tree yet; the helper is the way to add one.

Unity tests call `mf_apply_strict_warnings`. The included upstream `.c` file is wrapped in a diagnostic push/pop that suppresses `-Wshadow`, `-Wformat=2`, `-Wundef`, `-Wcast-align`, and `-Wwrite-strings`, plus the MSVC equivalents, for that include only. Code after the pop keeps the strict warnings. Do not pass `-w` and do not disable warnings for a whole target.

## Quality gate

`./scripts/quality-check.sh` is the formatting and static-analysis gate. The CI `quality` job runs it in two steps after installing `clang-format`, `clang-tidy`, and `cppcheck`.

```sh
./scripts/quality-check.sh --mode format --require-tools --base <ref>
./scripts/quality-check.sh --mode analyze --require-tools --base <ref>
```

Formatting matches `scripts/verify-tdd.sh`. Added files and changed first-party files, including `mf_*` sidecars, get `clang-format --dry-run --Werror` on the whole file. Changed lines of upstream files go through `clang-format-diff` without `-i`. Vendored trees are skipped.

Analysis runs `clang-tidy -p build/dev <file>` and `cppcheck --enable=warning,performance,portability --error-exitcode=1 --std=c17` on changed `tests/unit/*.c` and `mf_*.c` files. The source path is a positional `clang-tidy` argument: text after `--` is extra compiler options, not a translation unit. When `build/dev/compile_commands.json` exists, cppcheck uses `--project` and `--file-filter` and does not also take the source path, because that combination is an error. A unit test or sidecar that `#include`s a changed file is analyzed as well. `HeaderFilterRegex` shows an included upstream `.c` file; `ExcludeHeaderFilterRegex` drops `tests/third_party/`, `corec/`, and vendored libraries. Findings in the first-party file fail the gate. Findings on changed lines of upstream files fail the gate. Other upstream findings are printed as `excluded pre-existing upstream finding` and do not fail. A path such as `tests/unit/../../mkclean/mkclean.c` is normalized before that decision. cppcheck is given `--suppress=normalCheckLevelMaxBranches` because that id is its notice that an included upstream translation unit exceeds the default branch limit, not a defect in the test. A missing tool prints a notice and continues unless `--require-tools` or `CI=true`.

## clang-format and clang-tidy on changed files only

Both tools read the config at the repo root. Run them on files added or changed relative to `origin/master`. The diff filter `ACMRT` is added, copied, modified, renamed, and type changed. Deleted paths are left out.

`.clang-format` sets:

- `BasedOnStyle: LLVM`
- `IndentWidth: 4`
- `UseTab: Never`
- `BreakBeforeBraces: Allman`
- `ColumnLimit: 100`
- `AllowShortFunctionsOnASingleLine: Empty` (a function shares one line only when its body is empty)

`.clang-tidy` enables `bugprone-*`, `clang-analyzer-*`, `cert-*`, and `performance-*`, and starts from `-*` so `readability-*` and `modernize-*` stay off. Disable an extra check only with a documented reason. `HeaderFilterRegex` is `.*` because the option is a POSIX extended regex and does not support lookahead. `ExcludeHeaderFilterRegex` excludes `tests/third_party/`, `corec/`, and vendored `libmatroska2` libraries (`tremor/`, `lzokay/`, `bzip2/`). The tidy config does not promote findings to process errors; `scripts/quality-check.sh` decides which diagnostics fail.

### clang-format

From the repo root, with a POSIX shell. An added file is new fork code: format the whole file. A modified file, including an upstream source, is formatted only on the changed lines so the rest of that file keeps its layout. `clang-format-diff` ships with Clang (sometimes as `clang-format-diff.py`). Vendored trees are skipped.

```sh
git diff --name-only --diff-filter=ACMRT origin/master -- '*.c' '*.h' |
while IFS= read -r f; do
  [ -n "$f" ] || continue
  case "$f" in
    libmatroska2/tremor/*|libmatroska2/lzokay/*) continue ;;
  esac
  [ -f "$f" ] || continue
  status=$(git diff --name-status --diff-filter=ACMRT origin/master -- "$f")
  case "$status" in
    A*) clang-format -i -- "$f" ;;
    *) git diff -U0 --no-color origin/master -- "$f" | clang-format-diff -i -p1 ;;
  esac
done
```

To check an added file and write nothing:

```sh
clang-format --dry-run --Werror -- path/to/new_file.c
```

To check a modified upstream file and write nothing, drop `-i` from the `clang-format-diff` command. Do not run `clang-format -i` on a modified upstream file. That rewrites lines the diff did not touch.

### clang-tidy

`clang-tidy` needs the compilation database. The hidden `base` preset sets `CMAKE_EXPORT_COMPILE_COMMANDS` to `ON`, and `dev` inherits it, so configure once:

```sh
cmake --preset dev
```

That writes `build/dev/compile_commands.json` when the generator is Makefile or Ninja. Visual Studio generators do not write `compile_commands.json`. No extra `-DCMAKE_EXPORT_COMPILE_COMMANDS=ON` argument is required.

Then check changed `.c` files. Headers are analyzed when a changed `.c` includes them. Running tidy on a header alone has no compile command and is the wrong target. Tidy an added `.c` file as a whole. For a modified file, pass `--line-filter` so the report is limited to the changed lines.

```sh
git diff --name-only --diff-filter=ACMRT origin/master -- '*.c' '*.h' |
while IFS= read -r f; do
  [ -n "$f" ] || continue
  case "$f" in
    *.h) continue ;;
    libmatroska2/tremor/*|libmatroska2/lzokay/*) continue ;;
  esac
  [ -f "$f" ] || continue
  status=$(git diff --name-status --diff-filter=ACMRT origin/master -- "$f")
  case "$status" in
    A*) clang-tidy -p build/dev -- "$f" ;;
    *)
      filter=$(git diff -U0 --no-color origin/master -- "$f" | python3 -c '
import json, sys
path = sys.argv[1]
ranges = []
for line in sys.stdin:
    if not line.startswith("@@"):
        continue
    plus = line.split()[2][1:]
    if "," in plus:
        start_s, count_s = plus.split(",", 1)
        start, count = int(start_s), int(count_s)
    else:
        start, count = int(plus), 1
    if count > 0:
        ranges.append([start, start + count - 1])
print(json.dumps([{"name": path, "lines": ranges}]))
' "$f")
      clang-tidy -p build/dev --line-filter="$filter" -- "$f"
      ;;
  esac
done
```

Findings for a modified file are the changed lines (and the headers included while compiling that file), not the rest of the tree.

### PowerShell on Windows 10

Format added files as a whole. Format only the changed lines of a modified file:

```powershell
git diff --name-only --diff-filter=ACMRT origin/master -- '*.c' '*.h' | ForEach-Object {
  if (-not $_) { return }
  if ($_ -like 'libmatroska2/tremor/*' -or $_ -like 'libmatroska2/lzokay/*') { return }
  if (-not (Test-Path -LiteralPath $_)) { return }
  $status = git diff --name-status --diff-filter=ACMRT origin/master -- $_
  if ($status -like 'A*') {
    clang-format -i -- $_
  } else {
    git diff -U0 --no-color origin/master -- $_ | clang-format-diff -i -p1
  }
}
```

Tidy, after `cmake --preset dev` (the `base` preset already exports compile commands for Makefile and Ninja generators; Visual Studio does not write `compile_commands.json`):

```powershell
git diff --name-only --diff-filter=ACMRT origin/master -- '*.c' '*.h' | ForEach-Object {
  if (-not $_ -or $_ -notlike '*.c') { return }
  if ($_ -like 'libmatroska2/tremor/*' -or $_ -like 'libmatroska2/lzokay/*') { return }
  if (-not (Test-Path -LiteralPath $_)) { return }
  $status = git diff --name-status --diff-filter=ACMRT origin/master -- $_
  if ($status -like 'A*') {
    clang-tidy -p build/dev -- $_
  } else {
    $filter = git diff -U0 --no-color origin/master -- $_ | python3 -c @'
import json, sys
path = sys.argv[1]
ranges = []
for line in sys.stdin:
    if not line.startswith("@@"):
        continue
    plus = line.split()[2][1:]
    if "," in plus:
        start_s, count_s = plus.split(",", 1)
        start, count = int(start_s), int(count_s)
    else:
        start, count = int(plus), 1
    if count > 0:
        ranges.append([start, start + count - 1])
print(json.dumps([{"name": path, "lines": ranges}]))
'@ $_
    clang-tidy -p build/dev --line-filter="$filter" -- $_
  }
}
```

### Do not format the tree

Never run `clang-format -i` across the whole tree, and never run it on a whole modified upstream file. Do not use any of these:

```sh
clang-format -i .
find . \( -name '*.c' -o -name '*.h' \) -exec clang-format -i {} +
git ls-files '*.c' '*.h' | xargs clang-format -i
```

Whole-file format is only for added fork files. Changed-line format and tidy stay on the `git diff --name-only --diff-filter=ACMRT origin/master` list, with vendored `tremor/` and `lzokay/` skipped.
