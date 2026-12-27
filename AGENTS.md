# Agent Instructions

## Repository goal

This repository contains C17 tools and libraries for EBML and Matroska:

- `corec/`: shared runtime helpers
- `libebml2/`: EBML reading, writing, elements, and memory primitives
- `libmatroska2/`: Matroska elements and the parser
- `mkclean/`: remuxes and cleans Matroska files
- `mkvalidator/`: validates EBML and Matroska structure
- `mkparts/`: splits Matroska files
- `spectool/`: schema and code-generation tools
- `tests/`: CMake/CTest integration tests

Read `CMakeLists.txt`, `CMakePresets.json`, `docs/fork-conventions.md`, and the nearest `CMakeLists.txt` before changing code. This fork is separate from the upstream layout. Read the fork convention and upstream sync notes before touching an upstream directory.

## Work as a feature engineer

1. Restate the exact behavior or bug, including the expected exit code, output, and file behavior.
2. Map, then slice. Before reading a large C or H file, run `python3 scripts/outline.py <file>` and read only the needed slice, at most 400 lines at a time. Read each named slice once, then edit.
3. Write a short plan for a concrete change and test. For ambiguous or high-risk work, wait for approval before editing.
4. Use existing patterns and make a small, focused change. Do not add dependencies or refactor unrelated code.
5. Add or update the smallest test that proves the changed behavior.
6. Build and test with `./scripts/verify-tdd.sh`. Use a focused CTest name during a red-green loop, then the dev and sanitizer commands below before a pull request.
7. Summarize the changed files, commands run, and pass/fail results.

Do not change CI or release configuration unless the task explicitly asks for it. Do not add debug prints as a test-discovery technique.

## Fork and C rules

- Substantial new fork behavior belongs in an `mf_<feature>.c` / `mf_<feature>.h` pair beside the tool that uses it (`mkclean/`, `mkvalidator/`, or `mkparts/`) and must be registered in that tool's existing CMake target. Include guards stay `FORK_<MODULE>_H`. Existing unprefixed or already-prefixed fork modules do not need renaming.
- Do not split or reformat existing upstream files. Keep changes inside an upstream file limited to the lines that must change.
- Wrap each new inline modification in an upstream file with:

```c
// --- MEDIA-FORGE FORK START: <brief reason> ---
// ... modified code ...
// --- MEDIA-FORGE FORK END ---
```

Do not retroactively mark existing fork changes.

- Do not modify vendored `libmatroska2/tremor/` or `libmatroska2/lzokay/`.
- Do not edit generated `libmatroska2/` sources by hand. Change the corresponding generator in `spectool/` and regenerate. Do not edit generated `*_project.h` files; edit the `.h.in` templates.
- Use C17. Keep GCC, Clang, MinGW, and MSVC behavior compatible.
- Use platform guards for platform-specific code. Preserve macOS deployment and Windows path/UTF-8 behavior.
- Never mix standard `malloc` / `free` with corec-managed objects. Create and destroy corec nodes with `NodeCreate` / `NodeDelete` (`corec/corec/node/nodebase.h`). Init and release corec arrays with `ArrayInit` / `ArrayClear` (`corec/corec/array/array.h`). Free each allocation with the API that owns it.
- Check every allocation result. State which function owns and frees an allocating result.
- On `realloc` failure, preserve the original pointer. Clean up partial allocations on later failure.
- Use `tchar_t` and `T("...")` for cross-platform strings. Keep UTF-8 as the encoding for paths and CLI text, and keep Windows wide-character APIs inside guarded helpers.
- Keep exit codes and existing CLI wording unchanged unless the task explicitly requests a change.
- CLI output should be clear and deterministic. Errors should identify the relevant file, element, or position without exposing internal debug traces.

## Unit tests

Phase 2 vendors ThrowTheSwitch/Unity v2.7.0 in `tests/third_party/unity/` and builds it as the `unity` static library. `tests/CMakeLists.txt` registers `test_mkclean_unit`, `test_mkvalidator_unit`, and `test_mkparts_unit` through `mf_add_unity_test`. Each test defines `UNIT_TESTING` and includes one tool `.c` file. That tool's entry point stays in the upstream file, wrapped in `#ifndef UNIT_TESTING`. Do not define `UNIT_TESTING` on the CLI targets.

Focused run:

```sh
ctest --test-dir build/dev -R '^test_mk(clean|validator|parts)_unit$' --output-on-failure
```

## Local TDD verification

`scripts/verify-tdd.sh` configures a CMake preset when its cache is missing, builds, runs CTest, and checks formatting without modifying files. On Windows, run it under Git Bash so the Bash script and the multi-config `--config Release` / `-C Release` flags work.

During a red-green loop, pass the focused test name or regex:

```sh
./scripts/verify-tdd.sh test_mkclean_unit
```

Before opening a pull request:

```sh
./scripts/verify-tdd.sh
./scripts/verify-tdd.sh --sanitizers
./scripts/quality-check.sh --require-tools
```

The default preset is `dev`. `--sanitizers` selects `asan-ubsan`. A test filter that matches nothing is a failure. If `clang-format` is not installed, the script prints a notice and continues; `--require-format` or `CI=true` fails instead.

`scripts/quality-check.sh` is the formatting and static-analysis gate. It reuses the `verify-tdd.sh` format rules and runs `clang-tidy` and `cppcheck` on changed `tests/unit/*.c` and `mf_*.c` files. Findings in included upstream code fail only on lines the diff changes. `mf_apply_strict_warnings` and `mf_add_sidecar_library` attach the `mf_strict_warnings` interface to those fork targets only.

## Build and test

Map a file before editing it:

```sh
python3 scripts/outline.py path/to/file.c
```

Configure, build, and run one test:

```sh
cmake --preset dev
cmake --build --preset dev --parallel
ctest --test-dir build/dev -R <test_name> --output-on-failure
```

The full `dev` suite is the same `ctest` command without `-R`.

AddressSanitizer and UndefinedBehaviorSanitizer:

```sh
cmake --preset asan-ubsan
cmake --build --preset asan-ubsan --parallel
ctest --test-dir build/asan-ubsan --output-on-failure
```

The same configure, build, and `ctest --test-dir` pattern applies to `macos-arm64`, `macos-x86_64`, `windows-msvc`, and `mingw`. For a multi-config generator, pass `--config Release` to `cmake --build` and `-C Release` to `ctest`.

Keep LeakSanitizer enabled where supported. The sanitizer job is blocking. Its test step sets `ASAN_OPTIONS=detect_leaks=1:strict_string_checks=1:halt_on_error=1` and `UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1`, and the job fails when the built binary has no AddressSanitizer symbols. A task change must not add a leak or sanitizer failure.

On Windows, use the `windows-msvc` or `mingw` preset that matches the task. Do not assume a Windows toolchain is available locally.

The hidden `base` preset sets `CMAKE_EXPORT_COMPILE_COMMANDS` to `ON`, and every other preset inherits it. `cmake --preset dev` writes `build/dev/compile_commands.json` for Makefile and Ninja generators. Visual Studio generators do not write that file.

## Validation

- Run the smallest relevant CTest test for focused work, then the relevant preset suite.
- When changing corec helpers, also consider direct corec test binaries.
- Run `clang-format` and `clang-tidy` only on changed C/H files, never across the whole tree. On a modified upstream file, check or format only the changed lines. Do not reformat the rest of an upstream file.
- Run `clang-tidy` on changed `.c` files with `build/dev/compile_commands.json` available.
- Follow `docs/fork-conventions.md` for exact formatting and tidy commands.
