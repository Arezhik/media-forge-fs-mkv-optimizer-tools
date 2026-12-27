#!/usr/bin/env python3
"""Self-test for scripts/outline.py. Ranges are start-end inclusive."""

import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "outline.py")

ONLY_C = textwrap.dedent(
    """\
    int only(void)
    {
        return 1;
    }
    """
)


def parse_outline(stdout):
    """Return (start, end, name) tuples. Raise AssertionError on a bad line."""
    if stdout == "":
        return []
    if not stdout.endswith("\n"):
        raise AssertionError("outline stdout must end with a newline")
    items = []
    for line in stdout.splitlines():
        try:
            span, name = line.split(" | ")
            start_s, end_s = span.split("-")
            start, end = int(start_s), int(end_s)
        except ValueError as exc:
            raise AssertionError("bad outline line: %r" % (line,)) from exc
        if name != name.strip() or not name or "-" in name or " " in name:
            raise AssertionError("bad function name: %r" % (name,))
        items.append((start, end, name))
    return items


class OutlineTests(unittest.TestCase):
    def setUp(self):
        if not os.path.isfile(SCRIPT):
            raise FileNotFoundError(SCRIPT)

    def run_outline(self, args, cwd=None, env=None, direct=False):
        cmd = [SCRIPT if direct else sys.executable, SCRIPT] if not direct else [SCRIPT]
        if not direct:
            cmd = [sys.executable, SCRIPT, *args]
        else:
            cmd = [SCRIPT, *args]
        proc = subprocess.run(
            cmd,
            cwd=cwd or ROOT,
            env=env,
            capture_output=True,
            text=True,
        )
        return proc

    def outline_file(self, source, suffix=".c", extra_args=None, env=None, direct=False):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample" + suffix)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(source)
            args = list(extra_args or [])
            args.append(path)
            proc = self.run_outline(args, cwd=tmp, env=env, direct=direct)
            self.assertFalse(os.path.exists(os.path.join(tmp, "tags")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "TAGS")))
            self.assertFalse(os.path.exists(os.path.join(ROOT, "tags")))
            return proc

    def assert_ranges(self, source, expected, extra_args=None, env=None, suffix=".c"):
        proc = self.outline_file(source, suffix=suffix, extra_args=extra_args, env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stderr, "")
        self.assertEqual(parse_outline(proc.stdout), expected)
        keys = [(start, end, name) for start, end, name in expected]
        self.assertEqual(keys, sorted(keys))

    def test_script_is_executable(self):
        mode = os.stat(SCRIPT).st_mode
        self.assertTrue(mode & stat.S_IXUSR)

    def test_fallback_ranges_sorted_by_start_line(self):
        source = textwrap.dedent(
            """\
            int beta(void)
            {
                return 2;
            }

            int alpha(void)
            {
                return 1;
            }
            """
        )
        self.assert_ranges(
            source,
            [
                (1, 4, "beta"),
                (6, 9, "alpha"),
            ],
            extra_args=["--no-ctags"],
        )

    def test_ignores_braces_in_comments_strings_and_chars(self):
        source = textwrap.dedent(
            """\
            /* int fake(void) { return 0; } */
            int tricky(void)
            {
                char *s = "brace } still { in func";
                char c = '}';
                /* comment with { and } */
                // line comment with }
                return (c == '{') ? 1 : 0;
            }

            int escapes(void)
            {
                const char *s = "say \\"hello } {\\" now";
                char q = '\\'';
                char braces = '}';
                return s[0] == q || braces == '{';
            }

            int multi(void)
            {
                /*
                 * still inside { }
                 */
                return 0;
            }
            """
        )
        self.assert_ranges(
            source,
            [
                (2, 9, "tricky"),
                (11, 17, "escapes"),
                (19, 25, "multi"),
            ],
            extra_args=["--no-ctags"],
        )

    def test_skips_prototypes_and_initializers(self):
        source = textwrap.dedent(
            """\
            int proto(int a,
                      int b);

            int values[] = { {1}, {2, 3} };

            struct point { int x; int y; };

            int (*fp)(int x);

            int helper(void)
            {
                return 1;
            }

            int (*assigned)(void) = helper;

            int real(void)
            {
                return values[0];
            }
            """
        )
        self.assert_ranges(
            source,
            [
                (10, 13, "helper"),
                (17, 20, "real"),
            ],
            extra_args=["--no-ctags"],
        )
        only_proto = self.outline_file("int proto(int x);\n", extra_args=["--no-ctags"])
        self.assertEqual(only_proto.returncode, 0, only_proto.stderr)
        self.assertEqual(only_proto.stdout, "")
        self.assertEqual(only_proto.stderr, "")

    def test_allman_multiline_typedef_and_macro_prefix(self):
        source = textwrap.dedent(
            """\
            static int allman(int a, int b)
            {
                return a + b;
            }

            int
            multiline(int a,
                      int b)
            {
                return a - b;
            }

            int commented_allman(void) /* note { } */
            {
                return 0;
            }

            static int apply(int *index, const char *name,
                             const char *next, int *dest)
            {
                return 0;
            }

            stream *open_stream(int flags)
            {
                return 0;
            }

            NOINLINE int marked(void)
            {
                return 1;
            }

            static inline int one(int x) { return x + 1; }
            """
        )
        self.assert_ranges(
            source,
            [
                (1, 4, "allman"),
                (7, 11, "multiline"),
                (13, 16, "commented_allman"),
                (18, 22, "apply"),
                (24, 27, "open_stream"),
                (29, 32, "marked"),
                (34, 34, "one"),
            ],
            extra_args=["--no-ctags"],
        )

    def test_header_and_nested_control_flow(self):
        source = textwrap.dedent(
            """\
            static inline int one(int x) { return x + 1; }

            int nested(int x)
            {
                if (x)
                {
                    for (;;)
                    {
                        while (0)
                        {
                            switch (x)
                            {
                            case 1:
                                return 1;
                            }
                        }
                    }
                }
                return 0;
            }
            """
        )
        self.assert_ranges(
            source,
            [
                (1, 1, "one"),
                (3, 20, "nested"),
            ],
            extra_args=["--no-ctags"],
            suffix=".h",
        )

    def test_conditional_entry_points_share_one_body(self):
        source = textwrap.dedent(
            """\
            #if defined(TARGET_WIN) && defined(UNICODE)
            int wmain(int argc, const wchar_t *argv[])
            #else
            int main(int argc, const char *argv[])
            #endif
            {
                return 0;
            }
            """
        )
        self.assert_ranges(
            source,
            [
                (2, 8, "wmain"),
                (4, 8, "main"),
            ],
            extra_args=["--no-ctags"],
        )

    def test_conditional_entry_points_with_separate_bodies(self):
        source = textwrap.dedent(
            """\
            #ifdef _WIN32
            int wmain(int argc, wchar_t **argv)
            {
                return 0;
            }
            #else
            int main(int argc, char **argv)
            {
                return 1;
            }
            #endif
            """
        )
        self.assert_ranges(
            source,
            [
                (2, 5, "wmain"),
                (7, 10, "main"),
            ],
            extra_args=["--no-ctags"],
        )

    def test_tool_entry_points_no_ctags(self):
        cases = [
            ("mkclean/mkclean.c", [(1570, 3383, "wmain"), (1572, 3383, "main")]),
            ("mkvalidator/mkvalidator.c", [(856, 1444, "wmain"), (858, 1444, "main")]),
            ("mkparts/mkparts.c", [(144, 343, "main")]),
        ]
        for rel, expected in cases:
            proc = self.run_outline(["--no-ctags", rel])
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stderr, "")
            items = parse_outline(proc.stdout)
            keys = [(start, end, name) for start, end, name in items]
            self.assertEqual(keys, sorted(keys))
            for want in expected:
                self.assertIn(want, items)
                self.assertEqual(
                    [item for item in items if item[2] == want[2] and item[0] == want[0]],
                    [want],
                )
            self.assertFalse(os.path.exists(os.path.join(ROOT, "tags")))

    def test_direct_executable_and_flag_after_path(self):
        proc = self.outline_file(ONLY_C, extra_args=["--no-ctags"], direct=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(parse_outline(proc.stdout), [(1, 4, "only")])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sample.c")
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(ONLY_C)
            proc = self.run_outline([path, "--no-ctags"], cwd=tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(parse_outline(proc.stdout), [(1, 4, "only")])
            self.assertFalse(os.path.exists(os.path.join(tmp, "tags")))

    def test_undecodable_bytes_are_replaced(self):
        payload = (
            b"int ok(void)\n{\n    char s[] = \""
            + bytes([0xFF, 0xFE])
            + b"\";\n    return 1;\n}\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ok.c")
            with open(path, "wb") as handle:
                handle.write(payload)
            proc = self.run_outline(["--no-ctags", path], cwd=tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(parse_outline(proc.stdout), [(1, 5, "ok")])
            self.assertFalse(os.path.exists(os.path.join(tmp, "tags")))

    def test_missing_file_and_bad_arguments(self):
        missing = self.run_outline(["--no-ctags", "no-such-file.c"])
        self.assertNotEqual(missing.returncode, 0)
        self.assertEqual(missing.stdout, "")
        self.assertIn("no-such-file.c", missing.stderr)

        no_args = self.run_outline([])
        self.assertNotEqual(no_args.returncode, 0)
        self.assertEqual(no_args.stdout, "")
        self.assertIn("usage", no_args.stderr.lower())

        only_flag = self.run_outline(["--no-ctags"])
        self.assertNotEqual(only_flag.returncode, 0)
        self.assertEqual(only_flag.stdout, "")
        self.assertNotEqual(only_flag.stderr, "")

        unknown = self.run_outline(["--bogus", "mkparts/mkparts.c"])
        self.assertNotEqual(unknown.returncode, 0)
        self.assertEqual(unknown.stdout, "")
        self.assertIn("--bogus", unknown.stderr)

        two = self.outline_file(ONLY_C, extra_args=["other.c"])
        self.assertNotEqual(two.returncode, 0)
        self.assertEqual(two.stdout, "")
        self.assertNotEqual(two.stderr, "")

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "notes.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("int not_c(void) { return 0; }\n")
            bad_ext = self.run_outline([path], cwd=tmp)
            self.assertNotEqual(bad_ext.returncode, 0)
            self.assertEqual(bad_ext.stdout, "")
            self.assertIn(path, bad_ext.stderr)

            nested = os.path.join(tmp, "subdir")
            os.mkdir(nested)
            not_file = self.run_outline([nested], cwd=tmp)
            self.assertNotEqual(not_file.returncode, 0)
            self.assertEqual(not_file.stdout, "")
            self.assertNotEqual(not_file.stderr, "")

    def test_missing_ctags_falls_back(self):
        env = isolated_env(None)
        self.assert_ranges(ONLY_C, [(1, 4, "only")], env=env)

    def test_incompatible_ctags_falls_back_without_tags_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = os.path.join(tmp, "invoked.txt")
            script = "\n".join(
                [
                    "#!/bin/sh",
                    'if [ "$1" = "--version" ]; then',
                    '  echo "Exuberant Ctags 5.8, Copyright (C) 1996-2009 Darren Hiebert"',
                    "  exit 0",
                    "fi",
                    'echo "$@" > "%s"' % marker,
                    "echo not-a-tag > tags",
                    "exit 0",
                    "",
                ]
            )
            env = isolated_env(write_ctags(tmp, script))
            proc = self.outline_file(ONLY_C, env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(parse_outline(proc.stdout), [(1, 4, "only")])
            self.assertFalse(os.path.exists(marker))
            self.assertFalse(os.path.exists(os.path.join(tmp, "tags")))

    def test_universal_ctags_failure_or_no_functions_falls_back(self):
        failing = "\n".join(
            [
                "#!/bin/sh",
                'if [ "$1" = "--version" ]; then',
                '  echo "Universal Ctags 6.0.0, Copyright (C) 2015-2022 Universal Ctags Team"',
                "  exit 0",
                "fi",
                'echo "ctags: boom" >&2',
                "exit 1",
                "",
            ]
        )
        empty = "\n".join(
            [
                "#!/bin/sh",
                'if [ "$1" = "--version" ]; then',
                '  echo "Universal Ctags 6.0.0, Copyright (C) 2015-2022 Universal Ctags Team"',
                "  exit 0",
                "fi",
                'echo \'{"_type": "tag", "name": "not_a_function", "kind": "variable", "line": 1}\'',
                "exit 0",
                "",
            ]
        )
        for body in (failing, empty):
            with tempfile.TemporaryDirectory() as tmp:
                env = isolated_env(write_ctags(tmp, body))
                proc = self.outline_file(ONLY_C, env=env)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertEqual(parse_outline(proc.stdout), [(1, 4, "only")])
                self.assertFalse(os.path.exists(os.path.join(tmp, "tags")))

    def test_universal_ctags_command_and_missing_end_filled(self):
        with tempfile.TemporaryDirectory() as tmp:
            argv_path = os.path.join(tmp, "argv.txt")
            script = "\n".join(
                [
                    "#!/bin/sh",
                    'if [ "$1" = "--version" ]; then',
                    '  echo "Universal Ctags 6.0.0, Copyright (C) 2015-2022 Universal Ctags Team" >&2',
                    "  exit 0",
                    "fi",
                    "printf '%%s\\n' \"$@\" > \"%s\"" % argv_path,
                    "found=0",
                    "prev=",
                    'for arg in "$@"; do',
                    '  if [ "$prev" = "-f" ] && [ "$arg" = "-" ]; then',
                    "    found=1",
                    "  fi",
                    "  prev=$arg",
                    "done",
                    'if [ "$found" != "1" ]; then',
                    "  echo wrote > tags",
                    "  exit 0",
                    "fi",
                    'echo \'{"_type": "tag", "name": "only", "path": "sample.c", "kind": "function", "line": 1}\'',
                    "exit 0",
                    "",
                ]
            )
            env = isolated_env(write_ctags(tmp, script))
            proc = self.outline_file(ONLY_C, env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(parse_outline(proc.stdout), [(1, 4, "only")])
            with open(argv_path, "r", encoding="utf-8") as handle:
                args = [line.rstrip("\n") for line in handle.readlines()]
            self.assertEqual(
                args[:6],
                [
                    "--output-format=json",
                    "--fields=+ne",
                    "--c-kinds=f",
                    "-f",
                    "-",
                    "--",
                ],
            )
            self.assertTrue(args[6].endswith("sample.c"))
            self.assertFalse(os.path.exists(os.path.join(tmp, "tags")))

    def test_universal_ctags_results_are_used_when_present(self):
        bogus = "\n".join(
            [
                "#!/bin/sh",
                'if [ "$1" = "--version" ]; then',
                '  echo "Universal Ctags 6.0.0, Copyright (C) 2015-2022 Universal Ctags Team"',
                "  exit 0",
                "fi",
                "echo '{\"_type\": \"tag\", \"name\": \"from_ctags\", \"path\": \"sample.c\", \"kind\": \"f\", \"line\": 3, \"end\": 9}'",
                "exit 0",
                "",
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            env = isolated_env(write_ctags(tmp, bogus))
            proc = self.outline_file(ONLY_C, env=env)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(parse_outline(proc.stdout), [(3, 9, "from_ctags")])
            forced = self.outline_file(ONLY_C, extra_args=["--no-ctags"], env=env)
            self.assertEqual(forced.returncode, 0, forced.stderr)
            self.assertEqual(parse_outline(forced.stdout), [(1, 4, "only")])

    def test_tool_entry_points_without_ctags_on_path(self):
        env = isolated_env(None)
        proc = self.run_outline(["mkvalidator/mkvalidator.c"], env=env)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        items = parse_outline(proc.stdout)
        self.assertIn((856, 1444, "wmain"), items)
        self.assertIn((858, 1444, "main"), items)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "tags")))


def isolated_env(bin_dir):
    env = os.environ.copy()
    if bin_dir:
        env["PATH"] = bin_dir
    else:
        env["PATH"] = os.pathsep
    return env


def write_ctags(directory, body):
    bin_dir = os.path.join(directory, "bin")
    os.makedirs(bin_dir, exist_ok=True)
    path = os.path.join(bin_dir, "ctags")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(body)
    os.chmod(path, 0o755)
    return bin_dir


if __name__ == "__main__":
    if not os.path.isfile(SCRIPT):
        sys.stderr.write("missing script: %s\n" % SCRIPT)
    unittest.main(verbosity=2)
