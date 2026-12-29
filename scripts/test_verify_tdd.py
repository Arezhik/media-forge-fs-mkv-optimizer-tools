#!/usr/bin/env python3
"""Tests for scripts/verify-tdd.sh.

Temporary Git repositories and PATH stubs stand in for cmake, ctest,
clang-format, nproc, sysctl, and uname. Each test asserts the exact
arguments the script passes. Ranges are start:end inclusive.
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
SCRIPT = os.path.join(ROOT, "scripts", "verify-tdd.sh")
PYTHON = sys.executable
BASH = shutil.which("bash")
if BASH is None:
    raise RuntimeError("bash is required")

DISPATCH = r"""
import json
import os
import sys

log = os.environ["STUB_LOG"]
name = os.path.basename(sys.argv[0])
with open(log, "a", encoding="utf-8") as handle:
    handle.write(json.dumps({"cmd": name, "args": sys.argv[1:]}) + "\n")

args = sys.argv[1:]
if name == "cmake":
    fail = os.environ.get("STUB_CMAKE_FAIL", "")
    if fail == "build" and "--build" in args:
        sys.exit(1)
    if fail == "configure" and "--build" not in args:
        sys.exit(1)
    sys.exit(int(os.environ.get("STUB_CMAKE_EXIT", "0")))

if name == "ctest":
    if "-N" in args:
        total = os.environ.get("STUB_CTEST_TOTAL", "3")
        sys.stdout.write("Total Tests: %s\n" % total)
        sys.exit(0)
    sys.exit(int(os.environ.get("STUB_CTEST_EXIT", "0")))

if name == "nproc":
    sys.stdout.write(os.environ.get("STUB_NPROC", "4") + "\n")
    sys.exit(0)

if name == "sysctl":
    sys.stdout.write(os.environ.get("STUB_NCPU", "8") + "\n")
    sys.exit(0)

if name == "uname":
    sys.stdout.write(os.environ.get("STUB_UNAME", "Linux") + "\n")
    sys.exit(0)

if name == "clang-format":
    sys.exit(int(os.environ.get("STUB_CLANG_FORMAT_EXIT", "0")))

sys.stderr.write("unexpected stub command: %s\n" % name)
sys.exit(127)
"""

UPSTREAM_BEFORE = (
    "int bad(  void)\n"
    "{\n"
    "    return 1;\n"
    "}\n"
    "\n"
    "int changed(void)\n"
    "{\n"
    "    return 2;\n"
    "}\n"
    "\n"
    "int also(void)\n"
    "{\n"
    "    return 3;\n"
    "}\n"
)

UPSTREAM_AFTER = (
    "int bad(  void)\n"
    "{\n"
    "    return 1;\n"
    "}\n"
    "\n"
    "int changed(void)\n"
    "{\n"
    "    return 9;\n"
    "}\n"
    "\n"
    "int also(void)\n"
    "{\n"
    "    return 8;\n"
    "}\n"
)

ONE_LINE_BEFORE = "int bad(  void)\n{\n    return 1;\n}\n"
ONE_LINE_AFTER = "int bad(  void)\n{\n    return 2;\n}\n"


class VerifyTddTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = os.path.join(self.tmp.name, "repo")
        self.bindir = os.path.join(self.tmp.name, "bin")
        self.log_path = os.path.join(self.tmp.name, "commands.jsonl")
        os.makedirs(self.repo)
        os.makedirs(self.bindir)
        self.write_stubs()
        self.link_tool("git")
        self.link_tool("mktemp")
        self.link_tool("rm")
        self.init_repo()

    def write_stubs(self):
        dispatch = os.path.join(self.bindir, "stub-dispatch.py")
        with open(dispatch, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("#!%s\n" % PYTHON)
            handle.write(DISPATCH.lstrip("\n"))
        os.chmod(dispatch, 0o755)
        for name in ("cmake", "ctest", "clang-format", "nproc", "sysctl", "uname"):
            os.symlink(dispatch, os.path.join(self.bindir, name))

    def link_tool(self, name):
        path = shutil.which(name)
        if path is None:
            raise AssertionError("required tool not found: %s" % name)
        os.symlink(path, os.path.join(self.bindir, name))

    def init_repo(self):
        self.git("init", "-b", "master")
        self.git("config", "user.email", "verify-tdd@example.com")
        self.git("config", "user.name", "verify-tdd")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "tag.gpgsign", "false")
        self.git("config", "core.autocrlf", "false")
        self.write("README.md", "temp\n")
        self.git("add", "README.md")
        self.git("commit", "-m", "initial")
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")

    def git(self, *args):
        proc = subprocess.run(
            ["git", *args],
            cwd=self.repo,
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise AssertionError("git %s failed: %s" % (" ".join(args), proc.stderr))
        return proc

    def write(self, rel, content):
        path = os.path.join(self.repo, rel)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)

    def read(self, rel):
        with open(os.path.join(self.repo, rel), encoding="utf-8") as handle:
            return handle.read()

    def commit_paths(self, paths, message):
        self.git("add", "--", *paths)
        self.git("commit", "-m", message)

    def advance_origin_master(self):
        self.git("update-ref", "refs/remotes/origin/master", "HEAD")

    def make_env(self, **overrides):
        env = os.environ.copy()
        env["PATH"] = self.bindir
        env["STUB_LOG"] = self.log_path
        env["STUB_UNAME"] = "Linux"
        env["STUB_NPROC"] = "4"
        env["STUB_NCPU"] = "8"
        env["STUB_CTEST_TOTAL"] = "3"
        env["STUB_CTEST_EXIT"] = "0"
        env["STUB_CMAKE_EXIT"] = "0"
        env["STUB_CMAKE_FAIL"] = ""
        env["STUB_CLANG_FORMAT_EXIT"] = "0"
        env.pop("CI", None)
        env.pop("MSYSTEM", None)
        env.update(overrides)
        return env

    def run_script(self, args, cwd=None, env=None):
        self.assertTrue(os.path.isfile(SCRIPT), "scripts/verify-tdd.sh is missing")
        merged = self.make_env()
        if env:
            merged.update(env)
        return subprocess.run(
            [BASH, SCRIPT, *args],
            cwd=cwd or self.repo,
            env=merged,
            capture_output=True,
            text=True,
            check=False,
        )

    def invocations(self):
        if not os.path.exists(self.log_path):
            return []
        items = []
        with open(self.log_path, encoding="utf-8") as handle:
            for line in handle:
                line = line.strip()
                if line:
                    items.append(json.loads(line))
        return items

    def args_for(self, cmd):
        return [item["args"] for item in self.invocations() if item["cmd"] == cmd]

    def assert_ok(self, proc):
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(proc.stdout, "verify-tdd: ok\n")
        self.assertEqual(proc.stderr, "")

    def assert_failed(self, proc, stderr_text):
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(stderr_text, proc.stderr)
        self.assertNotIn("verify-tdd: ok", proc.stdout)

    def assert_cmake(self, preset="dev", jobs="4", release=False, configure=True):
        expected = []
        if configure:
            expected.append(["--preset", preset])
        build = ["--build", "--preset", preset]
        if release:
            build.extend(["--config", "Release"])
        build.extend(["--parallel", jobs])
        expected.append(build)
        self.assertEqual(self.args_for("cmake"), expected)

    def assert_ctest(self, preset="dev", release=False, regex=None):
        prefix = ["--test-dir", "build/%s" % preset]
        if regex is None:
            run = list(prefix)
            if release:
                run.extend(["-C", "Release"])
            run.append("--output-on-failure")
            self.assertEqual(self.args_for("ctest"), [run])
            return
        listing = list(prefix)
        if release:
            listing.extend(["-C", "Release"])
        listing.extend(["-N", "-R", regex])
        run = list(prefix)
        if release:
            run.extend(["-C", "Release"])
        run.extend(["--output-on-failure", "-R", regex])
        self.assertEqual(self.args_for("ctest"), [listing, run])

    def assert_full_format(self, paths):
        expected = [["--dry-run", "--Werror", "--", path] for path in paths]
        self.assertEqual(self.args_for("clang-format"), expected)

    def test_script_is_executable(self):
        self.assertTrue(os.path.isfile(SCRIPT), "scripts/verify-tdd.sh is missing")
        mode = os.stat(SCRIPT).st_mode
        self.assertTrue(mode & stat.S_IXUSR)

    def test_script_sets_pipefail(self):
        self.assertTrue(os.path.isfile(SCRIPT), "scripts/verify-tdd.sh is missing")
        with open(SCRIPT, encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("set -euo pipefail", text)

    def test_no_changed_files(self):
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_cmake()
        self.assert_ctest()
        self.assertEqual(self.args_for("clang-format"), [])

    def test_committed_change_is_formatted(self):
        self.git("checkout", "-b", "work")
        self.write("tests/unit/committed.c", "int committed(void){return 1;}\n")
        self.commit_paths(["tests/unit/committed.c"], "add committed")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/committed.c"])

    def test_staged_change_is_formatted(self):
        self.write("tests/unit/staged.c", "int staged(void){return 1;}\n")
        self.git("add", "--", "tests/unit/staged.c")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/staged.c"])

    def test_unstaged_change_is_formatted(self):
        self.write("tests/unit/unstaged.c", ONE_LINE_BEFORE)
        self.commit_paths(["tests/unit/unstaged.c"], "add unstaged")
        self.advance_origin_master()
        self.write("tests/unit/unstaged.c", ONE_LINE_AFTER)
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/unstaged.c"])

    def test_untracked_change_is_formatted(self):
        self.write("tests/unit/untracked.c", "int untracked(void){return 1;}\n")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/untracked.c"])

    def test_collects_committed_staged_unstaged_and_untracked(self):
        self.write("tests/unit/unstaged.c", ONE_LINE_BEFORE)
        self.commit_paths(["tests/unit/unstaged.c"], "base unstaged")
        self.advance_origin_master()
        self.git("checkout", "-b", "work")
        self.write("tests/unit/committed.c", "int committed(void){return 1;}\n")
        self.commit_paths(["tests/unit/committed.c"], "add committed")
        self.write("tests/unit/staged.c", "int staged(void){return 1;}\n")
        self.git("add", "--", "tests/unit/staged.c")
        self.write("tests/unit/unstaged.c", ONE_LINE_AFTER)
        self.write("tests/unit/untracked.c", "int untracked(void){return 1;}\n")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(
            [
                "tests/unit/committed.c",
                "tests/unit/staged.c",
                "tests/unit/unstaged.c",
                "tests/unit/untracked.c",
            ]
        )

    def test_deleted_file_is_not_formatted(self):
        self.write("tests/unit/gone.c", "int gone(void){return 1;}\n")
        self.commit_paths(["tests/unit/gone.c"], "add gone")
        self.advance_origin_master()
        self.git("checkout", "-b", "work")
        self.git("rm", "tests/unit/gone.c")
        self.write("tests/unit/keep.c", "int keep(void){return 1;}\n")
        self.git("add", "--", "tests/unit/keep.c")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/keep.c"])

    def test_filenames_with_spaces_and_glob_characters(self):
        self.write("tests/my file.c", "int space_name(void){return 1;}\n")
        self.write("tests/name[abc].c", "int bracket_name(void){return 1;}\n")
        self.write("tests/star*.c", "int star_name(void){return 1;}\n")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(
            [
                "tests/my file.c",
                "tests/name[abc].c",
                "tests/star*.c",
            ]
        )

    def test_excludes_vendored_trees(self):
        self.write("tests/third_party/unity/unity.c", "int unity(void){return 1;}\n")
        self.write("libmatroska2/tremor/block.c", "int tremor(void){return 1;}\n")
        self.write("libmatroska2/lzokay/lzokay.c", "int lzokay(void){return 1;}\n")
        self.write("libmatroska2/bzip2/blocksort.c", "int bzip2(void){return 1;}\n")
        self.write("tests/unit/keep.c", "int keep(void){return 1;}\n")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/keep.c"])

    def test_upstream_changed_lines_ignore_preexisting_format(self):
        self.write("corec/sample.c", UPSTREAM_BEFORE)
        self.commit_paths(["corec/sample.c"], "base sample")
        self.advance_origin_master()
        self.write("corec/sample.c", UPSTREAM_AFTER)
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assertEqual(
            self.args_for("clang-format"),
            [
                [
                    "--dry-run",
                    "--Werror",
                    "--lines=8:8",
                    "--lines=13:13",
                    "--",
                    "corec/sample.c",
                ]
            ],
        )

    def test_each_upstream_tree_uses_changed_lines(self):
        roots = [
            "corec",
            "libebml2",
            "libmatroska2",
            "mkclean",
            "mkvalidator",
            "mkparts",
        ]
        for root in roots:
            self.write("%s/file.c" % root, ONE_LINE_BEFORE)
        self.commit_paths(["%s/file.c" % root for root in roots], "base upstream")
        self.advance_origin_master()
        for root in roots:
            self.write("%s/file.c" % root, ONE_LINE_AFTER)
        proc = self.run_script([])
        self.assert_ok(proc)
        expected = []
        for root in sorted(roots):
            expected.append(
                ["--dry-run", "--Werror", "--lines=3:3", "--", "%s/file.c" % root]
            )
        self.assertEqual(self.args_for("clang-format"), expected)

    def test_new_mf_sidecar_is_full_file_format(self):
        self.git("checkout", "-b", "work")
        self.write("mkclean/mf_demo.c", "int mf_demo(void)\n{\n    return 1;\n}\n")
        self.write("mkvalidator/mf_other.h", "int mf_other(void);\n")
        self.commit_paths(
            ["mkclean/mf_demo.c", "mkvalidator/mf_other.h"],
            "add mf sidecars",
        )
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(
            [
                "mkclean/mf_demo.c",
                "mkvalidator/mf_other.h",
            ]
        )

    def test_untracked_upstream_file_is_full_file_format(self):
        self.write("corec/brand_new.c", "int brand_new(void){return 1;}\n")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["corec/brand_new.c"])

    def test_filter_matching_no_tests(self):
        proc = self.run_script(["no_such_test"], env={"STUB_CTEST_TOTAL": "0"})
        self.assert_failed(proc, "error: no tests matched filter: no_such_test")
        self.assertEqual(
            self.args_for("ctest"),
            [["--test-dir", "build/dev", "-N", "-R", "no_such_test"]],
        )
        self.assertEqual(self.args_for("clang-format"), [])

    def test_filter_is_passed_to_ctest(self):
        regex = "^test_mk(clean|validator|parts)_unit$"
        proc = self.run_script([regex])
        self.assert_ok(proc)
        self.assert_cmake()
        self.assert_ctest(regex=regex)

    def test_missing_clang_format_skips_locally(self):
        os.remove(os.path.join(self.bindir, "clang-format"))
        self.write("tests/unit/untracked.c", "int untracked(void){return 1;}\n")
        proc = self.run_script([])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "verify-tdd: ok\n")
        self.assertEqual(
            proc.stderr,
            "notice: clang-format not found; formatting step skipped\n",
        )
        self.assertEqual(self.args_for("clang-format"), [])
        self.assert_cmake()
        self.assert_ctest()

    def test_require_format_fails_when_clang_format_missing(self):
        os.remove(os.path.join(self.bindir, "clang-format"))
        proc = self.run_script(["--require-format"])
        self.assert_failed(proc, "error: clang-format is required but was not found")
        self.assert_cmake()
        self.assert_ctest()

    def test_ci_true_fails_when_clang_format_missing(self):
        os.remove(os.path.join(self.bindir, "clang-format"))
        proc = self.run_script([], env={"CI": "true"})
        self.assert_failed(proc, "error: clang-format is required but was not found")

    def test_sanitizers_preset(self):
        proc = self.run_script(["--sanitizers"])
        self.assert_ok(proc)
        self.assert_cmake(preset="asan-ubsan")
        self.assert_ctest(preset="asan-ubsan")

    def test_skips_configure_when_cache_exists(self):
        cache_dir = os.path.join(self.repo, "build", "dev")
        os.makedirs(cache_dir)
        with open(os.path.join(cache_dir, "CMakeCache.txt"), "w", encoding="utf-8") as handle:
            handle.write("CMAKE_GENERATOR:INTERNAL=Ninja\n")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_cmake(configure=False)

    def test_windows_multiconfig_release(self):
        proc = self.run_script(["unit_tests"], env={"MSYSTEM": "MINGW64"})
        self.assert_ok(proc)
        self.assert_cmake(release=True)
        self.assert_ctest(release=True, regex="unit_tests")

    def test_darwin_uses_sysctl_for_jobs(self):
        proc = self.run_script([], env={"STUB_UNAME": "Darwin"})
        self.assert_ok(proc)
        self.assert_cmake(jobs="8")
        self.assertEqual(self.args_for("nproc"), [])
        self.assertEqual(self.args_for("sysctl"), [["-n", "hw.ncpu"]])

    def test_jobs_fallback_is_one(self):
        os.remove(os.path.join(self.bindir, "nproc"))
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_cmake(jobs="1")
        self.assertEqual(self.args_for("sysctl"), [])

    def test_git_error_is_propagated(self):
        proc = self.run_script(["--base", "this-ref-does-not-exist"])
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("verify-tdd: ok", proc.stdout)
        self.assertIn("fatal:", proc.stderr.lower() + proc.stdout.lower())

    def test_base_flag_overrides_merge_base(self):
        self.git("checkout", "-b", "work")
        self.write("tests/unit/committed.c", "int committed(void){return 1;}\n")
        self.commit_paths(["tests/unit/committed.c"], "add committed")
        proc = self.run_script(["--base", "HEAD"])
        self.assert_ok(proc)
        self.assertEqual(self.args_for("clang-format"), [])

    def test_fallback_base_is_master_without_origin(self):
        self.git("checkout", "-b", "work")
        self.write("tests/unit/committed.c", "int committed(void){return 1;}\n")
        self.commit_paths(["tests/unit/committed.c"], "add committed")
        self.git("update-ref", "-d", "refs/remotes/origin/master")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/committed.c"])

    def test_fallback_base_is_head_when_no_master(self):
        self.git("checkout", "-b", "work")
        self.write("tests/unit/committed.c", "int committed(void){return 1;}\n")
        self.commit_paths(["tests/unit/committed.c"], "add committed")
        self.git("update-ref", "-d", "refs/remotes/origin/master")
        self.git("branch", "-D", "master")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assertEqual(self.args_for("clang-format"), [])

    def test_deduplicates_files(self):
        self.git("checkout", "-b", "work")
        self.write("tests/unit/twice.c", "int twice(void){return 1;}\n")
        self.commit_paths(["tests/unit/twice.c"], "add twice")
        self.write("tests/unit/twice.c", "int twice(void){return 2;}\n")
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/twice.c"])

    def test_does_not_modify_the_worktree(self):
        content = "int spaced(  void){return 1;}\n"
        self.write("tests/unit/dirty.c", content)
        self.git("add", "--", "tests/unit/dirty.c")
        status_before = self.git("status", "--porcelain").stdout
        proc = self.run_script([])
        self.assert_ok(proc)
        self.assertEqual(self.git("status", "--porcelain").stdout, status_before)
        self.assertEqual(self.read("tests/unit/dirty.c"), content)

    def test_runs_from_repository_root(self):
        self.write("tests/unit/from_subdir.c", "int from_subdir(void){return 1;}\n")
        nested = os.path.join(self.repo, "nested", "dir")
        os.makedirs(nested)
        proc = self.run_script([], cwd=nested)
        self.assert_ok(proc)
        self.assert_full_format(["tests/unit/from_subdir.c"])

    def test_format_failure_exits_nonzero(self):
        self.write("tests/unit/bad.c", "int bad(void){return 1;}\n")
        proc = self.run_script([], env={"STUB_CLANG_FORMAT_EXIT": "1"})
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("verify-tdd: ok", proc.stdout)
        self.assert_full_format(["tests/unit/bad.c"])

    def test_configure_failure_exits_nonzero(self):
        proc = self.run_script([], env={"STUB_CMAKE_EXIT": "1"})
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("verify-tdd: ok", proc.stdout)
        self.assertEqual(self.args_for("cmake"), [["--preset", "dev"]])
        self.assertEqual(self.args_for("ctest"), [])

    def test_build_failure_exits_nonzero(self):
        proc = self.run_script([], env={"STUB_CMAKE_FAIL": "build"})
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("verify-tdd: ok", proc.stdout)
        self.assert_cmake()
        self.assertEqual(self.args_for("ctest"), [])

    def test_ctest_failure_exits_nonzero(self):
        self.write("tests/unit/skip_format.c", "int skip_format(void){return 1;}\n")
        proc = self.run_script([], env={"STUB_CTEST_EXIT": "1"})
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("verify-tdd: ok", proc.stdout)
        self.assertEqual(self.args_for("clang-format"), [])

    def test_sanitizers_and_filter_together(self):
        proc = self.run_script(["--base", "HEAD", "--sanitizers", "focused"])
        self.assert_ok(proc)
        self.assert_cmake(preset="asan-ubsan")
        self.assert_ctest(preset="asan-ubsan", regex="focused")


if __name__ == "__main__":
    unittest.main()
