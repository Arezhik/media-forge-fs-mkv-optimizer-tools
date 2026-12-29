#!/usr/bin/env python3
"""Tests for scripts/quality-check.sh and the Phase 4 quality-gate config.

Temporary Git repositories and PATH stubs stand in for clang-format,
clang-format-diff, clang-tidy, and cppcheck. Each script test asserts the
exact arguments the gate passes. Config tests read the repo files the gate
owns and fail until those files implement issue #112.
"""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "scripts", "quality-check.sh")
PYTHON = sys.executable
BASH = shutil.which("bash")
if BASH is None:
    raise RuntimeError("bash is required")

DISPATCH = r"""#!%s
import json
import os
import sys

log = os.environ["STUB_LOG"]
name = os.path.basename(sys.argv[0])
with open(log, "a", encoding="utf-8") as handle:
    handle.write(json.dumps({"cmd": name, "args": sys.argv[1:]}) + "\n")

if name == "clang-format-diff":
    sys.stdin.read()
    sys.stdout.write(os.environ.get("STUB_FORMAT_DIFF_OUTPUT", ""))
    sys.exit(int(os.environ.get("STUB_FORMAT_DIFF_EXIT", "0")))

if name == "clang-format":
    sys.exit(int(os.environ.get("STUB_CLANG_FORMAT_EXIT", "0")))

if name == "clang-tidy":
    sys.stdout.write(os.environ.get("STUB_TIDY_STDOUT", ""))
    sys.stderr.write(os.environ.get("STUB_TIDY_STDERR", ""))
    sys.exit(int(os.environ.get("STUB_TIDY_EXIT", "0")))

if name == "cppcheck":
    sys.stdout.write(os.environ.get("STUB_CPPCHECK_STDOUT", ""))
    sys.stderr.write(os.environ.get("STUB_CPPCHECK_STDERR", ""))
    sys.exit(int(os.environ.get("STUB_CPPCHECK_EXIT", "0")))

sys.stderr.write("unexpected stub command: %%s\n" %% name)
sys.exit(127)
""" % PYTHON


class QualityCheckScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "repo")
        self.bindir = os.path.join(self.tmp.name, "bin")
        self.log_path = os.path.join(self.tmp.name, "commands.jsonl")
        os.makedirs(self.repo)
        os.makedirs(self.bindir)
        self.git_env = os.environ.copy()
        self.git_env.update(
            {
                "GIT_AUTHOR_NAME": "Test",
                "GIT_AUTHOR_EMAIL": "test@example.com",
                "GIT_COMMITTER_NAME": "Test",
                "GIT_COMMITTER_EMAIL": "test@example.com",
                "GIT_CONFIG_GLOBAL": "/dev/null",
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_CONFIG_SYSTEM": "/dev/null",
            }
        )
        self.write_stubs()
        self.link_tool("git")
        self.link_tool("mktemp")
        self.link_tool("rm")
        subprocess.check_call(
            ["git", "init", "-b", "master"],
            cwd=self.repo,
            env=self.git_env,
            stdout=subprocess.DEVNULL,
        )
        subprocess.check_call(
            ["git", "config", "user.email", "test@example.com"],
            cwd=self.repo,
            env=self.git_env,
            stdout=subprocess.DEVNULL,
        )
        subprocess.check_call(
            ["git", "config", "user.name", "Test"],
            cwd=self.repo,
            env=self.git_env,
            stdout=subprocess.DEVNULL,
        )

    def write_stubs(self):
        path = os.path.join(self.bindir, "dispatch.py")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(DISPATCH)
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        for name in ("clang-format", "clang-format-diff", "clang-tidy", "cppcheck"):
            os.symlink(path, os.path.join(self.bindir, name))

    def link_tool(self, name):
        source = shutil.which(name)
        if source is None:
            self.fail("required tool is not installed: %s" % name)
        os.symlink(source, os.path.join(self.bindir, name))

    def remove_stub(self, name):
        os.remove(os.path.join(self.bindir, name))

    def write(self, rel, content):
        path = os.path.join(self.repo, rel)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)

    def commit(self, message):
        subprocess.check_call(
            ["git", "add", "-A"],
            cwd=self.repo,
            env=self.git_env,
            stdout=subprocess.DEVNULL,
        )
        subprocess.check_call(
            ["git", "commit", "-m", message],
            cwd=self.repo,
            env=self.git_env,
            stdout=subprocess.DEVNULL,
        )
        out = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=self.repo, env=self.git_env, text=True
        )
        return out.strip()

    def run_script(self, *args, env_extra=None):
        env = self.git_env.copy()
        env["PATH"] = self.bindir
        env["STUB_LOG"] = self.log_path
        env.pop("CI", None)
        if env_extra:
            env.update(env_extra)
        return subprocess.run(
            [BASH, SCRIPT, *args],
            cwd=self.repo,
            env=env,
            capture_output=True,
            text=True,
        )

    def commands(self):
        if not os.path.exists(self.log_path):
            return []
        rows = []
        with open(self.log_path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        return rows

    def cmds(self, name):
        return [row for row in self.commands() if row["cmd"] == name]

    def test_unknown_option_exits_2(self):
        proc = self.run_script("--not-a-real-option")
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("unknown option", proc.stderr)

    def test_unknown_base_is_an_error(self):
        self.write("README.md", "base\n")
        self.commit("base")
        proc = self.run_script("--mode", "format", "--base", "does-not-exist")
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("unknown base", proc.stderr)

    def test_format_checks_added_file_with_spaces_as_one_argument(self):
        self.write("README.md", "base\n")
        base = self.commit("base")
        self.write("tests/unit/my file.c", "int my_file(void)\n{\n    return 0;\n}\n")
        self.commit("add")
        proc = self.run_script("--mode", "format", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            self.cmds("clang-format"),
            [
                {
                    "cmd": "clang-format",
                    "args": ["--dry-run", "--Werror", "--", "tests/unit/my file.c"],
                }
            ],
        )
        self.assertEqual(self.cmds("clang-format-diff"), [])
        self.assertEqual(self.cmds("clang-tidy"), [])
        with open(os.path.join(self.repo, "tests/unit/my file.c"), encoding="utf-8") as handle:
            self.assertIn("return 0;", handle.read())

    def test_format_modified_first_party_file_is_checked_whole(self):
        self.write("tests/unit/test_mkclean_unit.c", "int a(void)\n{\n    return 1;\n}\n")
        base = self.commit("base")
        self.write("tests/unit/test_mkclean_unit.c", "int a(void)\n{\n    return 2;\n}\n")
        self.commit("change")
        proc = self.run_script("--mode", "format", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            self.cmds("clang-format")[0]["args"],
            ["--dry-run", "--Werror", "--", "tests/unit/test_mkclean_unit.c"],
        )
        self.assertEqual(self.cmds("clang-format-diff"), [])

    def test_format_upstream_modifications_use_clang_format_diff_only(self):
        self.write("mkclean/mkclean.c", "int bad(  void)\n{\n    return 1;\n}\n")
        base = self.commit("base")
        self.write("mkclean/mkclean.c", "int bad(void)\n{\n    return 2;\n}\n")
        self.commit("change")
        proc = self.run_script("--mode", "format", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.cmds("clang-format"), [])
        self.assertEqual(len(self.cmds("clang-format-diff")), 1)
        self.assertIn("-p1", self.cmds("clang-format-diff")[0]["args"])
        self.assertNotIn("-i", self.cmds("clang-format-diff")[0]["args"])

    def test_format_diff_output_fails_the_gate(self):
        self.write("mkvalidator/mkvalidator.c", "int bad(  void)\n{\n    return 1;\n}\n")
        base = self.commit("base")
        self.write("mkvalidator/mkvalidator.c", "int bad(void)\n{\n    return 2;\n}\n")
        self.commit("change")
        proc = self.run_script(
            "--mode",
            "format",
            "--base",
            base,
            env_extra={"STUB_FORMAT_DIFF_OUTPUT": "--- a/mkvalidator/mkvalidator.c\n"},
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("quality-check: format: mkvalidator/mkvalidator.c", proc.stderr)

    def test_format_added_upstream_file_is_checked_whole(self):
        self.write("README.md", "base\n")
        base = self.commit("base")
        self.write("corec/new_helper.c", "int new_helper(void)\n{\n    return 0;\n}\n")
        self.commit("add")
        proc = self.run_script("--mode", "format", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            self.cmds("clang-format")[0]["args"],
            ["--dry-run", "--Werror", "--", "corec/new_helper.c"],
        )

    def test_format_modified_mf_sidecar_is_checked_whole(self):
        self.write("mkclean/mf_side.c", "int mf_side(void)\n{\n    return 1;\n}\n")
        base = self.commit("base")
        self.write("mkclean/mf_side.c", "int mf_side(void)\n{\n    return 2;\n}\n")
        self.commit("change")
        proc = self.run_script("--mode", "format", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(
            self.cmds("clang-format")[0]["args"],
            ["--dry-run", "--Werror", "--", "mkclean/mf_side.c"],
        )
        self.assertEqual(self.cmds("clang-format-diff"), [])

    def test_format_skips_vendored_trees(self):
        bodies = {
            "libmatroska2/tremor/block.c": "int tremor(void){return 1;}\n",
            "libmatroska2/lzokay/lzokay.c": "int lzokay(void){return 1;}\n",
            "libmatroska2/bzip2/bzlib.c": "int bzip(void){return 1;}\n",
            "tests/third_party/unity/unity.c": "int unity(void){return 1;}\n",
        }
        for rel, body in bodies.items():
            self.write(rel, body)
        base = self.commit("base")
        for rel in bodies:
            self.write(rel, bodies[rel].replace("1", "2"))
        self.commit("change")
        proc = self.run_script("--mode", "format", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.cmds("clang-format"), [])
        self.assertEqual(self.cmds("clang-format-diff"), [])

    def test_format_failure_on_first_party_file(self):
        self.write("README.md", "base\n")
        base = self.commit("base")
        self.write("tests/unit/bad file.c", "int bad(void){return 0;}\n")
        self.commit("add")
        proc = self.run_script(
            "--mode",
            "format",
            "--base",
            base,
            env_extra={"STUB_CLANG_FORMAT_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("quality-check: format: tests/unit/bad file.c", proc.stderr)

    def test_analyze_scope_is_changed_unit_tests_and_sidecars(self):
        files = {
            "tests/unit/test_mkclean_unit.c": "int test_clean(void){return 1;}\n",
            "tests/unit/test_mkvalidator_unit.c": "int test_valid(void){return 1;}\n",
            "mkclean/mf_side.c": "int mf_side(void){return 1;}\n",
            "mkclean/mkclean.c": "int mkclean_main(void){return 1;}\n",
            "corec/foo.c": "int corec_foo(void){return 1;}\n",
            "libmatroska2/tremor/block.c": "int tremor(void){return 1;}\n",
            "libmatroska2/lzokay/lzokay.c": "int lz(void){return 1;}\n",
            "libmatroska2/bzip2/bzlib.c": "int bz(void){return 1;}\n",
            "tests/third_party/unity/unity.c": "int unity(void){return 1;}\n",
        }
        for rel, body in files.items():
            self.write(rel, body)
        base = self.commit("base")
        for rel, body in files.items():
            self.write(rel, body.replace("1", "2"))
        self.commit("change")
        self.write("build/dev/compile_commands.json", "[]\n")
        proc = self.run_script("--mode", "analyze", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        expected = [
            "mkclean/mf_side.c",
            "tests/unit/test_mkclean_unit.c",
            "tests/unit/test_mkvalidator_unit.c",
        ]
        tidy_files = [row["args"][-1] for row in self.cmds("clang-tidy")]
        cpp_files = []
        for row in self.cmds("cppcheck"):
            filtered = [
                arg.split("=", 1)[1]
                for arg in row["args"]
                if arg.startswith("--file-filter=")
            ]
            self.assertEqual(filtered, [row["args"][-1].split("=", 1)[1]])
            cpp_files.append(filtered[0])
        self.assertEqual(tidy_files, expected)
        self.assertEqual(cpp_files, expected)
        for row, path in zip(self.cmds("clang-tidy"), expected):
            # clang-tidy uses "--" to start extra compiler arguments, so the
            # translation unit is a positional argument and is not placed after it.
            self.assertEqual(row["args"][:2], ["-p", "build/dev"])
            self.assertEqual(row["args"][-1], path)
            self.assertNotIn("--", row["args"])
        for row, path in zip(self.cmds("cppcheck"), expected):
            self.assertIn("--enable=warning,performance,portability", row["args"])
            self.assertIn("--error-exitcode=1", row["args"])
            self.assertIn("--std=c17", row["args"])
            self.assertIn("--template=gcc", row["args"])
            self.assertIn("--project=build/dev/compile_commands.json", row["args"])
            self.assertIn("--file-filter=" + path, row["args"])
            # A positional source next to --project makes cppcheck exit with an error.
            self.assertNotIn(path, row["args"])
        self.assertEqual(self.cmds("clang-format"), [])

    def test_analyze_pulls_in_unit_test_that_includes_changed_upstream(self):
        self.write(
            "tests/unit/test_mkclean_unit.c",
            '#include "mkclean.c"\nint test_clean(void){return 0;}\n',
        )
        self.write(
            "tests/unit/test_mkvalidator_unit.c",
            '#include "mkvalidator.c"\nint test_valid(void){return 0;}\n',
        )
        self.write("mkclean/mkclean.c", "int mkclean_main(void){return 1;}\n")
        base = self.commit("base")
        self.write("mkclean/mkclean.c", "int mkclean_main(void){return 2;}\n")
        self.commit("change")
        proc = self.run_script("--mode", "analyze", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        tidy_files = [row["args"][-1] for row in self.cmds("clang-tidy")]
        self.assertEqual(tidy_files, ["tests/unit/test_mkclean_unit.c"])

    def test_analyze_does_not_pull_unit_test_without_include(self):
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 0;}\n")
        self.write("mkclean/mkclean.c", "int mkclean_main(void){return 1;}\n")
        base = self.commit("base")
        self.write("mkclean/mkclean.c", "int mkclean_main(void){return 2;}\n")
        self.commit("change")
        proc = self.run_script("--mode", "analyze", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.cmds("clang-tidy"), [])
        self.assertEqual(self.cmds("cppcheck"), [])

    def test_analyze_file_with_spaces_is_one_argument(self):
        self.write("tests/unit/my file.c", "int my_file(void){return 1;}\n")
        base = self.commit("base")
        self.write("tests/unit/my file.c", "int my_file(void){return 2;}\n")
        self.commit("change")
        proc = self.run_script("--mode", "analyze", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.cmds("clang-tidy")[0]["args"][-1], "tests/unit/my file.c")
        self.assertEqual(self.cmds("cppcheck")[0]["args"][-1], "tests/unit/my file.c")

    def test_excludes_preexisting_upstream_finding(self):
        self.write("mkclean/mkclean.c", "int line1(void){return 1;}\nint line2(void){return 1;}\n")
        self.write(
            "tests/unit/test_mkclean_unit.c",
            '#include "mkclean.c"\nint test_clean(void){return 1;}\n',
        )
        base = self.commit("base")
        self.write(
            "tests/unit/test_mkclean_unit.c",
            '#include "mkclean.c"\nint test_clean(void){return 2;}\n',
        )
        self.commit("change")
        diag = "mkclean/mkclean.c:2:1: warning: legacy [bugprone-foo]\n"
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_TIDY_STDOUT": diag, "STUB_TIDY_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(
            "excluded pre-existing upstream finding: mkclean/mkclean.c:2:1: warning: legacy [bugprone-foo]",
            proc.stdout,
        )
        self.assertNotIn("quality-check: finding:", proc.stderr)

    def test_fails_on_changed_upstream_line(self):
        self.write("mkclean/mkclean.c", "int line1(void){return 1;}\nint line2(void){return 1;}\n")
        self.write(
            "tests/unit/test_mkclean_unit.c",
            '#include "mkclean.c"\nint test_clean(void){return 0;}\n',
        )
        base = self.commit("base")
        self.write("mkclean/mkclean.c", "int line1(void){return 1;}\nint line2(void){return 2;}\n")
        self.commit("change")
        diag = "mkclean/mkclean.c:2:1: warning: touched [bugprone-foo]\n"
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_TIDY_STDOUT": diag, "STUB_TIDY_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn(
            "quality-check: finding: mkclean/mkclean.c:2:1: warning: touched [bugprone-foo]",
            proc.stderr,
        )

    def test_fails_on_first_party_finding(self):
        self.write("tests/unit/test_mkparts_unit.c", "int test_parts(void){return 1;}\n")
        base = self.commit("base")
        self.write("tests/unit/test_mkparts_unit.c", "int test_parts(void){return 2;}\n")
        self.commit("change")
        diag = "tests/unit/test_mkparts_unit.c:1:1: warning: in-test [bugprone-foo]\n"
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_TIDY_STDOUT": diag, "STUB_TIDY_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("quality-check: finding: " + diag.strip(), proc.stderr)

    def test_normalizes_absolute_upstream_path(self):
        self.write("mkparts/mkparts.c", "int line1(void){return 1;}\nint line2(void){return 1;}\n")
        self.write(
            "tests/unit/test_mkparts_unit.c",
            '#include "mkparts.c"\nint test_parts(void){return 1;}\n',
        )
        base = self.commit("base")
        self.write(
            "tests/unit/test_mkparts_unit.c",
            '#include "mkparts.c"\nint test_parts(void){return 2;}\n',
        )
        self.commit("change")
        abs_path = os.path.join(self.repo, "mkparts", "mkparts.c")
        diag = "%s:1:1: warning: legacy [bugprone-foo]\n" % abs_path
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_TIDY_STDOUT": diag, "STUB_TIDY_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(
            "excluded pre-existing upstream finding: mkparts/mkparts.c:1:1: warning: legacy [bugprone-foo]",
            proc.stdout,
        )

    def test_normalizes_dotdot_upstream_include_path(self):
        self.write("mkparts/mkparts.c", "int line1(void){return 1;}\nint line2(void){return 1;}\n")
        self.write(
            "tests/unit/test_mkparts_unit.c",
            '#include "mkparts.c"\nint test_parts(void){return 1;}\n',
        )
        base = self.commit("base")
        self.write(
            "tests/unit/test_mkparts_unit.c",
            '#include "mkparts.c"\nint test_parts(void){return 2;}\n',
        )
        self.commit("change")
        abs_path = os.path.join(
            self.repo, "tests", "unit", "..", "..", "mkparts", "mkparts.c"
        )
        diag = "%s:1:1: warning: legacy [bugprone-foo]\n" % abs_path
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_TIDY_STDOUT": diag, "STUB_TIDY_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(
            "excluded pre-existing upstream finding: mkparts/mkparts.c:1:1: warning: legacy [bugprone-foo]",
            proc.stdout,
        )
        self.assertNotIn("quality-check: finding:", proc.stderr)

    def test_normalizes_symlink_temp_dir_absolute_and_dotdot(self):
        # macOS temp dirs live under /var, which is a symlink to /private/var.
        # A diagnostic that still contains the symlink must collapse to the
        # same repo-relative path as one that contains ".." through that link.
        base = self.tmp.name
        physical = os.path.join(base, "private", "var", "folders", "repo")
        os.makedirs(physical)
        link = os.path.join(base, "var")
        try:
            os.symlink(os.path.join("private", "var"), link)
        except OSError as exc:
            self.skipTest("symlink unavailable: %s" % exc)
        self.repo = os.path.join(link, "folders", "repo")
        subprocess.check_call(
            ["git", "init", "-b", "master"],
            cwd=self.repo,
            env=self.git_env,
            stdout=subprocess.DEVNULL,
        )
        subprocess.check_call(
            ["git", "config", "user.email", "test@example.com"],
            cwd=self.repo,
            env=self.git_env,
            stdout=subprocess.DEVNULL,
        )
        subprocess.check_call(
            ["git", "config", "user.name", "Test"],
            cwd=self.repo,
            env=self.git_env,
            stdout=subprocess.DEVNULL,
        )
        self.write("mkparts/mkparts.c", "int line1(void){return 1;}\nint line2(void){return 1;}\n")
        self.write(
            "tests/unit/test_mkparts_unit.c",
            '#include "mkparts.c"\nint test_parts(void){return 1;}\n',
        )
        base_rev = self.commit("base")
        self.write(
            "tests/unit/test_mkparts_unit.c",
            '#include "mkparts.c"\nint test_parts(void){return 2;}\n',
        )
        self.commit("change")
        logical = os.path.join(self.repo, "mkparts", "mkparts.c")
        dotdot = os.path.join(self.repo, "tests", "unit", "..", "..", "mkparts", "mkparts.c")
        logical_slash = logical.replace("\\", "/")
        self.assertTrue(os.path.isabs(logical), logical)
        self.assertIn("/var/folders/", logical_slash)
        self.assertNotIn("/private/var/", logical_slash)
        self.assertIn("..", dotdot)
        diag = (
            "%s:1:1: warning: legacy [bugprone-foo]\n%s:1:1: warning: legacy [bugprone-foo]\n"
            % (logical, dotdot)
        )
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base_rev,
            env_extra={"STUB_TIDY_STDOUT": diag, "STUB_TIDY_EXIT": "1"},
        )
        excluded = (
            "excluded pre-existing upstream finding: "
            "mkparts/mkparts.c:1:1: warning: legacy [bugprone-foo]"
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout.count(excluded), 2, proc.stdout + proc.stderr)
        self.assertNotIn("quality-check: finding:", proc.stderr)

    def test_vendored_finding_does_not_fail(self):
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 1;}\n")
        base = self.commit("base")
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 2;}\n")
        self.commit("change")
        diag = "tests/third_party/unity/unity.h:1:1: warning: vendored [bugprone-macro-parentheses]\n"
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_TIDY_STDOUT": diag, "STUB_TIDY_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("quality-check: finding:", proc.stderr)

    def test_cppcheck_first_party_finding_fails(self):
        self.write("mkvalidator/mf_tags.c", "int mf_tags(void){return 1;}\n")
        base = self.commit("base")
        self.write("mkvalidator/mf_tags.c", "int mf_tags(void){return 2;}\n")
        self.commit("change")
        diag = "mkvalidator/mf_tags.c:1:1: warning: from-cppcheck [knownConditionTrueFalse]\n"
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_CPPCHECK_STDERR": diag, "STUB_CPPCHECK_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("quality-check: finding: " + diag.strip(), proc.stderr)

    def test_cppcheck_preexisting_upstream_is_excluded(self):
        self.write("libebml2/ebmlmain.c", "int line1(void){return 1;}\nint line2(void){return 1;}\n")
        self.write(
            "mkclean/mf_side.c",
            '#include "ebmlmain.c"\nint mf_side(void){return 1;}\n',
        )
        base = self.commit("base")
        self.write(
            "mkclean/mf_side.c",
            '#include "ebmlmain.c"\nint mf_side(void){return 2;}\n',
        )
        self.commit("change")
        diag = "[libebml2/ebmlmain.c:1]: (warning) legacy upstream\n"
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_CPPCHECK_STDERR": diag, "STUB_CPPCHECK_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(
            "excluded pre-existing upstream finding: libebml2/ebmlmain.c:1: warning: legacy upstream",
            proc.stdout,
        )

    def test_tidy_crash_fails_the_gate(self):
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 1;}\n")
        base = self.commit("base")
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 2;}\n")
        self.commit("change")
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_TIDY_STDERR": "fatal: internal\n", "STUB_TIDY_EXIT": "3"},
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("clang-tidy", proc.stderr)

    def test_cppcheck_without_compile_commands_omits_project(self):
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 1;}\n")
        base = self.commit("base")
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 2;}\n")
        self.commit("change")
        proc = self.run_script("--mode", "analyze", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        args = self.cmds("cppcheck")[0]["args"]
        self.assertFalse(any(arg.startswith("--project=") for arg in args))
        self.assertIn("--std=c17", args)

    def test_missing_clang_format_notice_without_ci(self):
        self.remove_stub("clang-format")
        self.write("README.md", "base\n")
        base = self.commit("base")
        proc = self.run_script("--mode", "format", "--base", base)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("notice:", proc.stderr)
        self.assertIn("clang-format", proc.stderr)

    def test_missing_clang_format_fails_when_ci(self):
        self.remove_stub("clang-format")
        self.write("README.md", "base\n")
        base = self.commit("base")
        proc = self.run_script("--mode", "format", "--base", base, env_extra={"CI": "true"})
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("error:", proc.stderr)
        self.assertIn("clang-format", proc.stderr)

    def test_missing_tidy_require_tools_fails(self):
        self.remove_stub("clang-tidy")
        self.write("README.md", "base\n")
        base = self.commit("base")
        proc = self.run_script("--mode", "analyze", "--require-tools", "--base", base)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("error:", proc.stderr)
        self.assertIn("clang-tidy", proc.stderr)

    def test_missing_tidy_locally_still_runs_cppcheck(self):
        self.remove_stub("clang-tidy")
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 1;}\n")
        base = self.commit("base")
        self.write("tests/unit/test_mkclean_unit.c", "int test_clean(void){return 2;}\n")
        self.commit("change")
        diag = "tests/unit/test_mkclean_unit.c:1:1: warning: from-cppcheck [uninitvar]\n"
        proc = self.run_script(
            "--mode",
            "analyze",
            "--base",
            base,
            env_extra={"STUB_CPPCHECK_STDERR": diag, "STUB_CPPCHECK_EXIT": "1"},
        )
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("notice:", proc.stderr)
        self.assertIn("clang-tidy", proc.stderr)
        self.assertEqual(len(self.cmds("cppcheck")), 1)
        self.assertIn("quality-check: finding: " + diag.strip(), proc.stderr)

    def test_script_does_not_use_bash4_features(self):
        self.assertTrue(os.path.isfile(SCRIPT), "quality-check.sh is missing")
        with open(SCRIPT, encoding="utf-8") as handle:
            text = handle.read()
        for banned in ("declare -A", "mapfile", "readarray", "|&"):
            self.assertNotIn(banned, text)


class QualityGateConfigTests(unittest.TestCase):
    def read(self, rel):
        with open(os.path.join(ROOT, rel), encoding="utf-8") as handle:
            return handle.read()

    def test_root_defines_strict_warnings_before_subdirectories(self):
        text = self.read("CMakeLists.txt")
        iface = text.find("add_library(mf_strict_warnings INTERFACE)")
        sub = text.find("add_subdirectory(")
        self.assertGreater(iface, -1)
        self.assertGreater(sub, -1)
        self.assertLess(iface, sub)
        for flag in (
            "-Wall",
            "-Wextra",
            "-Wpedantic",
            "-Wshadow",
            "-Wformat=2",
            "-Wundef",
            "-Wcast-align",
            "-Wwrite-strings",
            "-Wstrict-prototypes",
            "-Werror=implicit-function-declaration",
            "-Werror=incompatible-pointer-types",
            "/W4",
            "/we4013",
            "/we4133",
        ):
            self.assertIn(flag, text)
        self.assertIn("check_c_compiler_flag", text)
        self.assertIn("mf_apply_strict_warnings", text)
        self.assertIn("mf_add_sidecar_library", text)

    def test_unity_hook_links_strict_warnings(self):
        text = self.read("tests/CMakeLists.txt")
        self.assertIn("mf_apply_strict_warnings", text)
        self.assertIn("test_quality_check.py", text)

    def _find_directive(self, text, pos, name):
        """Index of a CMake if/endif, skipping identifier substrings.

        endif(CONFIG_CODEC_HELPER) and endif() both count. The "if" inside
        endif and names such as add_c_flag_if_supported do not.
        """
        length = len(text)
        while pos < length:
            index = text.find(name, pos)
            if index < 0:
                return -1
            prev = text[index - 1] if index else " "
            if prev.isalnum() or prev == "_":
                pos = index + len(name)
                continue
            cursor = index + len(name)
            while cursor < length and text[cursor] in " \t":
                cursor += 1
            if cursor < length and text[cursor] == "(":
                return index
            pos = index + len(name)
        return -1

    def _if_blocks(self, text):
        """Yield (condition, body) for each if/endif, respecting nesting."""
        pos = 0
        length = len(text)
        while pos < length:
            index = self._find_directive(text, pos, "if")
            if index < 0:
                break
            end = self._matching_endif(text, index)
            paren = text.find("(", index)
            close = text.find(")", paren)
            if end < 0 or paren < 0 or close < 0 or close > end:
                break
            yield text[paren + 1 : close], text[close + 1 : end]
            pos = index + 2

    def _matching_endif(self, text, if_index):
        depth = 0
        pos = if_index
        length = len(text)
        while pos < length:
            next_if = self._find_directive(text, pos, "if")
            next_end = self._find_directive(text, pos, "endif")
            if next_end < 0:
                return -1
            if next_if >= 0 and next_if < next_end:
                depth += 1
                pos = next_if + 2
                continue
            depth -= 1
            if depth == 0:
                return next_end
            pos = next_end + len("endif")
        return -1

    def _has_per_target_municode(self, text, target):
        plain = 'target_link_options(%s PRIVATE "-municode")' % target
        quoted = 'target_link_options("%s" PRIVATE "-municode")' % target
        for condition, body in self._if_blocks(text):
            if "MINGW" not in condition:
                continue
            if plain in body or quoted in body:
                return True
        return False

    def _links_stack_protector(self, condition, body):
        region = condition + "\n" + body
        links_flag = (
            "add_link_options" in body or "target_link_options" in body
        ) and "-fstack-protector-strong" in region
        links_ssp = (
            "-lssp" in body or '"ssp"' in body or " ssp" in body or "(ssp" in body
        ) and (
            "target_link_libraries" in body
            or "add_link_options" in body
            or "target_link_options" in body
        )
        return links_flag or links_ssp

    def _mingw_stack_protector_link(self, text, supported=False):
        for condition, body in self._if_blocks(text):
            here = supported or "HAVE_FLAG" in condition or "HAVE_FLAG" in body
            if "MINGW" in condition and here and self._links_stack_protector(condition, body):
                return True
            if self._mingw_stack_protector_link(body, supported=here):
                return True
        return False

    def test_mingw_per_target_municode_and_dev_stack_protector_link(self):
        # Issue #127: MinGW's startup calls main unless the target is linked
        # with -municode, and DEV_MODE's -fstack-protector-strong is compile-only
        # unless the link line repeats it (or links ssp) on MinGW.
        for rel, target in (
            ("mkclean/CMakeLists.txt", "mkclean"),
            ("mkvalidator/CMakeLists.txt", "mkvalidator"),
        ):
            with self.subTest(file=rel):
                text = self.read(rel)
                self.assertTrue(
                    self._has_per_target_municode(text, target),
                    '%s must add target_link_options(%s PRIVATE "-municode") under if(MINGW)'
                    % (rel, target),
                )
                self.assertNotIn("CMAKE_EXE_LINKER_FLAGS", text)
                self.assertNotIn("CMAKE_MODULE_LINKER_FLAGS", text)
                self.assertNotIn("CMAKE_SHARED_LINKER_FLAGS", text)
        with self.subTest(file="CMakeLists.txt"):
            text = self.read("CMakeLists.txt")
            dev_body = None
            for condition, body in self._if_blocks(text):
                if condition.strip() == "DEV_MODE":
                    dev_body = body
                    break
            self.assertIsNotNone(dev_body, "DEV_MODE block is missing")
            self.assertTrue(
                self._mingw_stack_protector_link(dev_body),
                "DEV_MODE must pass -fstack-protector-strong or ssp to the MinGW "
                "linker only when that compile flag is supported",
            )

    def test_clang_tidy_config(self):
        text = self.read(".clang-tidy")
        self.assertIn(
            "'-*,bugprone-*,clang-analyzer-*,cert-*,performance-*'",
            text,
        )
        self.assertIn("HeaderFilterRegex", text)
        for token in ("third_party", "corec", "tremor", "lzokay", "bzip2"):
            self.assertIn(token, text)
        self.assertNotIn("WarningsAsErrors", text)

    def test_unit_tests_suppress_additional_legacy_warnings(self):
        for name in (
            "tests/unit/test_mkclean_unit.c",
            "tests/unit/test_mkvalidator_unit.c",
            "tests/unit/test_mkparts_unit.c",
        ):
            text = self.read(name)
            for flag in ("-Wshadow", "-Wundef", "-Wcast-align", "-Wwrite-strings"):
                self.assertIn(flag, text, name)
            self.assertTrue(
                "-Wformat=2" in text or "-Wformat-security" in text,
                name,
            )
            self.assertIn("#pragma GCC diagnostic pop", text, name)
            self.assertIn("4456", text, name)
            self.assertIn("4668", text, name)

    def _job_block(self, raw, name):
        lines = raw.splitlines()
        start = None
        for index, line in enumerate(lines):
            if line == "  %s:" % name:
                start = index
                break
        if start is None:
            return ""
        block = [lines[start]]
        for line in lines[start + 1 :]:
            if len(line) > 2 and line[0] == " " and line[1] != " " and line.endswith(":"):
                break
            block.append(line)
        return "\n".join(block)

    def _codeql_action_refs(self, raw):
        refs = []
        for line in raw.splitlines():
            code = line.split("#", 1)[0].strip()
            if "github/codeql-action/" in code:
                refs.append(code)
        return refs

    def _codeql_action_major(self, ref):
        marker = "@v"
        index = ref.rfind(marker)
        self.assertGreater(index, -1, ref)
        digits = []
        for char in ref[index + len(marker) :]:
            if not char.isdigit():
                break
            digits.append(char)
        self.assertTrue(digits, ref)
        return int("".join(digits))

    def _workflow_permissions_block(self, raw):
        lines = raw.splitlines()
        start = None
        for index, line in enumerate(lines):
            if line.split("#", 1)[0].rstrip() == "permissions:":
                start = index
                break
        if start is None:
            return ""
        block = [lines[start]]
        for line in lines[start + 1 :]:
            stripped = line.split("#", 1)[0]
            if stripped.strip() and not stripped[0].isspace():
                break
            block.append(line)
        return "\n".join(block)

    def _codeql_permission_text(self, raw):
        granted = []
        for block in (self._job_block(raw, "analyze"), self._workflow_permissions_block(raw)):
            code = "\n".join(line.split("#", 1)[0] for line in block.splitlines())
            if "permissions:" in code:
                granted.append(code)
        return "\n".join(granted)

    def test_codeql_workflow_uses_supported_action_and_upload_permissions(self):
        raw = self.read(".github/workflows/codeql-analysis.yml")
        with self.subTest("codeql-action version"):
            refs = self._codeql_action_refs(raw)
            self.assertGreaterEqual(len(refs), 3, refs)
            for ref in refs:
                with self.subTest(ref):
                    major = self._codeql_action_major(ref)
                    self.assertFalse(
                        major in (1, 2),
                        "codeql-action @v1 and @v2 are deprecated: %s" % ref,
                    )
                    self.assertGreaterEqual(
                        major,
                        3,
                        "every github/codeql-action reference must use @v4 or at least @v3: %s" % ref,
                    )
        text = self._codeql_permission_text(raw)
        for grant in ("security-events: write", "actions: read", "contents: read"):
            with self.subTest(grant):
                self.assertIn(grant, text)

    def test_ci_has_one_quality_job(self):
        raw = self.read(".github/workflows/ci.yml")
        self.assertEqual(raw.count("\n  quality:"), 1)
        quality = self._job_block(raw, "quality")
        self.assertIn("runs-on: ubuntu-latest", quality)
        self.assertIn("timeout-minutes:", quality)
        self.assertIn("format", quality.lower())
        self.assertTrue("analy" in quality.lower() or "static" in quality.lower())
        self.assertIn("scripts/quality-check.sh", quality)
        self.assertIn("--mode format", quality)
        self.assertIn("--mode analyze", quality)
        self.assertIn("--require-tools", quality)
        self.assertIn("clang-tidy", quality)
        self.assertIn("clang-format", quality)
        self.assertIn("cppcheck", quality)
        self.assertIn("fetch-depth: 0", quality)
        self.assertIn("actions/checkout@v4", quality)

    def test_ci_sanitizer_test_enables_leak_and_halt_options(self):
        raw = self.read(".github/workflows/ci.yml")
        sanitizers = self._job_block(raw, "sanitizers")
        self.assertIn("detect_leaks=1:strict_string_checks=1:halt_on_error=1", sanitizers)
        self.assertIn("print_stacktrace=1:halt_on_error=1", sanitizers)
        self.assertIn("ASAN_OPTIONS", sanitizers)
        self.assertIn("UBSAN_OPTIONS", sanitizers)
        self.assertNotIn("continue-on-error", raw)

    def test_ci_macos_job_is_unchanged(self):
        raw = self.read(".github/workflows/ci.yml")
        build = self._job_block(raw, "build")
        self.assertIn("timeout-minutes: 20", build)
        self.assertEqual(build.count("name: macos-arm64"), 1)
        self.assertIn("os: macos-26", build)
        self.assertIn("preset: macos-arm64", build)
        self.assertEqual(raw.count("macos-26"), 1)
        self.assertNotIn("macos-x86_64", raw)

    def test_agents_sanitizer_job_is_blocking(self):
        text = self.read("AGENTS.md")
        self.assertNotIn("non-fatal", text)
        self.assertIn("quality-check.sh", text)

    def test_fork_conventions_document_the_gate(self):
        text = self.read("docs/fork-conventions.md")
        self.assertIn("quality-check.sh", text)
        self.assertIn("mf_apply_strict_warnings", text)
        self.assertIn("mf_add_sidecar_library", text)
        self.assertIn("bugprone-*", text)
        self.assertIn("cert-*", text)
        self.assertIn("performance-*", text)


if __name__ == "__main__":
    unittest.main()
