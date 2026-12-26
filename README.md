# Media Forge Matroska Tools

This repository is a C17 fork of [Matroska-Org/foundation-source](https://github.com/Matroska-Org/foundation-source).
It contains the EBML and Matroska libraries and command-line tools used to parse, validate,
clean, remux, and split Matroska/WebM files.

The main components are:

- `corec/` - shared runtime helpers
- `libebml2/` - EBML reading, writing, elements, and memory primitives
- `libmatroska2/` - Matroska elements and the EBML/Matroska parser
- `mkvalidator` - checks a Matroska or WebM file for structural and specification problems
- `mkclean` - reads, cleans, optimizes, and rewrites an existing Matroska or WebM file
- `mkparts` - separates concatenated Matroska segments
- `spectool/` - schema and code-generation support files

## Build

The recommended developer build uses the CMake preset in `CMakePresets.json`:

```sh
cmake --preset dev
cmake --build --preset dev
```

The executables are written to the tool-specific build directories. On Linux, they are commonly
found at:

```text
build/dev/mkvalidator/pkg_bin/mkvalidator
build/dev/mkclean/pkg_bin/mkclean
build/dev/mkparts/mkparts
```

To build with AddressSanitizer and UndefinedBehaviorSanitizer:

```sh
cmake --preset asan-ubsan
cmake --build --preset asan-ubsan
```

Windows MinGW and MSVC presets are available as `mingw` and `windows-msvc`. macOS can be built
with the `macos-arm64` or `macos-x86_64` preset.

## Test

Run the developer suite after building:

```sh
ctest --test-dir build/dev --output-on-failure
```

Run the sanitizer suite with the sanitizer build:

```sh
ctest --test-dir build/asan-ubsan --output-on-failure
```

## Command-line tools

Run any tool with `-h` or `--help` to print its built-in usage text.

| Tool | Use it when | Typical command |
| --- | --- | --- |
| `mkvalidator` | You need to verify EBML/Matroska structure or find malformed elements | `mkvalidator file.mkv` |
| `mkclean` | You need to rewrite or optimize an already-muxed file | `mkclean --optimize --remux input.mkv output.mkv` |
| `mkparts` | A file contains multiple concatenated Matroska segments | `mkparts recording.mkv` |

A tool normally returns `0` on success. Validation and processing errors return a non-zero
result and write a diagnostic describing the relevant file or element.

### `mkvalidator`

`mkvalidator` validates a Matroska or WebM file without modifying it.

```sh
mkvalidator file.mkv
mkvalidator --quick file.mkv
mkvalidator --details --divx file.mkv
```

Useful options:

- `--quick` - stop after the first error or warning
- `--no-warn` - report errors only
- `--details` - include details for valid files
- `--live` - limit output to checks relevant to live streams
- `--divx` - assume DivX-specific Matroska extensions
- `--quiet` - suppress progress and file information

`--details` is useful for confirming what the parser understood. `--quick` is useful for scripts
and CI jobs that only need the first failure. Without `--quick`, the validator continues through
the file and may report more than one problem.

### `mkclean`

`mkclean` performs a non-destructive read and writes a cleaned file. Put options before the input
and optional output paths.

```sh
mkclean input.mkv
mkclean --optimize --remux input.mkv cleaned.mkv
mkclean --doctype 4 input.webm
```

When no destination is supplied, the output is written beside the source using the `clean.<name>`
naming convention. For example, `mkclean movie.mkv` writes `clean.movie.mkv`.

Layout and format options include:

- `--remux` - rebuild the cluster layout
- `--keep-cues` - preserve cue data and move it to the front
- `--live` - produce a non-seekable live-stream representation
- `--doctype <v>` - choose the output profile (`4` is WebM)
- `--alt-3d <track-id>` - mark an alternate 3D track and imply `--remux`

Time, size, and buffering options include:

- `--timecodescale <ns>` - set the global timestamp scale
- `--optimize` - enable all optimizations
- `--optimize_nv` - optimize everything except video tracks
- `--no-optimize` - disable optimizations and take precedence over optimization flags
- `--compalgo 0` - force zlib compression where it is accepted
- `--unsafe` - omit recovery elements such as CRC data
- `--read-buffer [KB]` - enable input buffering
- `--write-buffer [KB]` - enable output buffering

Use `--regression` for stable writing application and date fields in test output. Use `--quiet`
for error-only output.

### `mkparts`

`mkparts` scans a Matroska file for concatenated segments and writes each segment to a separate
file.

```sh
mkparts recording.mkv
mkparts --quiet recording.mkv
```

The `--split` option is always accepted for compatibility, but splitting is the only `mkparts`
mode. For `recording.mkv`, output names have the form:

```text
recording.0.mkv
recording.1.mkv
recording.2.mkv
```

If the file contains only one segment, `mkparts` does not create an output file and returns a
warning status. Files with no Segment element report an error.

## Suggested validation workflow

1. Validate the source with `mkvalidator --details source.mkv`.
2. Clean or remux it with `mkclean --remux --optimize source.mkv cleaned.mkv`.
3. Validate the result again with `mkvalidator cleaned.mkv`.
4. Use `mkparts` only when the input or output is known to contain concatenated segments.

Preserve a copy of the original until the cleaned and validated output is checked.

## Contributor documentation

- [Fork conventions](docs/fork-conventions.md) - C17, formatting, ownership, and fork layout rules
- [Upstream sync](docs/upstream-sync.md) - pulling upstream fixes without losing fork changes

## Code of conduct

Please note that this project is released with a Contributor Code of Conduct. By participating
in this project you agree to abide by its terms.
