"""tasks.py의 parity 작업(#408) 중 컴파일러 찾기와 건너뛰기 판정의 단위 검사.

    python -m unittest tests.test_hostcxx    `python tasks.py parity`와 `python tasks.py check`가 같이 돌린다

C++ 컴파일러, .venv, SB3 없이 돈다. 부원 PC(Windows)에서 컴파일러가 없어도 그대로 돈다.
검사하는 것: 컴파일러가 없으면 PC에서는 건너뛰고 CI에서는 실패한다. 이 판정이 틀리면 부원 PC의
`python tasks.py check`가 깨지거나, CI가 비교 검사를 조용히 빼먹는다.
"""
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import tasks


# find_host_cxx는 절대 경로를 돌려준다. Windows에서도 맞게 가짜 경로를 절대 경로로 만든다.
def at(name):
    return os.path.join(os.path.abspath(os.sep + "x"), name)


def fake_which(found):
    return lambda name: found.get(name)


class FindHostCxx(unittest.TestCase):
    def test_none_when_nothing_on_path(self):
        with mock.patch.object(tasks.shutil, "which", fake_which({})):
            self.assertIsNone(tasks.find_host_cxx())

    def test_uses_first_name_that_runs(self):
        ok = subprocess.CompletedProcess([], 0)
        with mock.patch.object(tasks.shutil, "which", fake_which({"g++": at("g++"), "clang++": at("clang++")})), \
                mock.patch.object(tasks.subprocess, "run", return_value=ok) as run:
            self.assertEqual(tasks.find_host_cxx(), at("g++"))
        self.assertEqual(run.call_args.args[0], [at("g++"), "--version"])

    def test_relative_path_entry_becomes_absolute(self):
        ok = subprocess.CompletedProcess([], 0)
        with mock.patch.object(tasks.shutil, "which", fake_which({"c++": os.path.join("rel", "c++")})), \
                mock.patch.object(tasks.subprocess, "run", return_value=ok):
            found = tasks.find_host_cxx()
        self.assertTrue(os.path.isabs(found))
        self.assertEqual(found, os.path.abspath(os.path.join("rel", "c++")))

    def test_skips_compiler_whose_version_fails(self):
        def run(cmd, **kwargs):
            return subprocess.CompletedProcess(cmd, 1 if cmd[0] == at("c++") else 0)
        with mock.patch.object(tasks.shutil, "which", fake_which({"c++": at("c++"), "g++": at("g++")})), \
                mock.patch.object(tasks.subprocess, "run", side_effect=run):
            self.assertEqual(tasks.find_host_cxx(), at("g++"))

    def test_skips_compiler_that_cannot_start(self):
        with mock.patch.object(tasks.shutil, "which", fake_which({"c++": at("c++")})), \
                mock.patch.object(tasks.subprocess, "run", side_effect=OSError("bad exe")):
            self.assertIsNone(tasks.find_host_cxx())

    def test_cl_is_accepted_without_version_flag(self):
        with mock.patch.object(tasks.shutil, "which", fake_which({"cl": at("cl")})), \
                mock.patch.object(tasks.subprocess, "run") as run:
            self.assertEqual(tasks.find_host_cxx(), at("cl"))
        run.assert_not_called()

    def test_fingerprint_changes_with_compiler(self):
        with mock.patch.object(tasks, "find_host_cxx", return_value=None):
            self.assertEqual(tasks.host_cxx_fingerprint(), "no-cxx")
        with mock.patch.object(tasks, "find_host_cxx", return_value="/x/cl"), \
                mock.patch.object(tasks, "_digest", side_effect=["aaa", "bbb"]), \
                mock.patch.object(tasks.subprocess, "run") as run:
            # cl은 --version이 없어서 실행 파일 해시로 업데이트를 알아챈다.
            self.assertEqual(tasks.host_cxx_fingerprint(), "/x/cl\naaa")
            self.assertEqual(tasks.host_cxx_fingerprint(), "/x/cl\nbbb")
        run.assert_not_called()

    def test_fingerprint_changes_with_version_at_same_path(self):
        def fingerprint(version):
            out = subprocess.CompletedProcess([], 0, stdout=version)
            with mock.patch.object(tasks, "find_host_cxx", return_value="/x/g++"), \
                    mock.patch.object(tasks.subprocess, "run", return_value=out):
                return tasks.host_cxx_fingerprint()
        self.assertEqual(fingerprint("g++ 13.2\n"), "/x/g++\ng++ 13.2")
        self.assertNotEqual(fingerprint("g++ 13.2"), fingerprint("g++ 14.1"))


class ParityWithoutCompiler(unittest.TestCase):
    def run_task(self, env):
        out = io.StringIO()
        with mock.patch.object(tasks, "find_host_cxx", return_value=None), \
                mock.patch.object(tasks, "run"), \
                mock.patch.object(tasks, "uv_run") as uv_run, \
                mock.patch.dict(os.environ, env), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            if "CI" not in env:
                os.environ.pop("CI", None)
            try:
                result = tasks.task_parity()
            except SystemExit as exit_info:
                return exit_info.code, out.getvalue(), uv_run
        return result, out.getvalue(), uv_run

    def test_skips_off_ci_and_says_why(self):
        result, out, uv_run = self.run_task({})
        self.assertIs(result, tasks.SKIPPED)
        self.assertIn("[건너뜀] parity", out)
        self.assertIn("컴파일러", out)
        uv_run.assert_not_called()

    def test_fails_on_ci(self):
        result, out, uv_run = self.run_task({"CI": "true"})
        self.assertEqual(result, 1)
        uv_run.assert_not_called()


class ParityWithCompiler(unittest.TestCase):
    def test_runs_unit_test_then_parity_with_that_compiler(self):
        with mock.patch.object(tasks, "find_host_cxx", return_value="/x/g++"), \
                mock.patch.object(tasks, "run"), \
                mock.patch.object(tasks, "uv_run") as uv_run, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertIsNone(tasks.task_parity())
        self.assertEqual([c.args[0] for c in uv_run.call_args_list],
                         [["python", "test_normalization.py"],
                          ["python", "check_parity.py", "--cxx", "/x/g++"]])
        self.assertTrue(all(c.kwargs["cwd"] == tasks.DEPLOY for c in uv_run.call_args_list))

    def test_normalization_test_gets_the_chosen_compiler(self):
        seen = []

        def record(args, cwd=None):
            seen.append((args[1], os.environ.get(tasks.PARITY_CXX_ENV)))
        with mock.patch.object(tasks, "find_host_cxx", return_value="/x/g++"), \
                mock.patch.object(tasks, "run"), \
                mock.patch.object(tasks, "uv_run", side_effect=record), \
                mock.patch.dict(os.environ, {}), \
                contextlib.redirect_stdout(io.StringIO()):
            os.environ.pop(tasks.PARITY_CXX_ENV, None)
            tasks.task_parity()
            self.assertNotIn(tasks.PARITY_CXX_ENV, os.environ)
        self.assertEqual(seen[0], ("test_normalization.py", "/x/g++"))


class ParityCache(unittest.TestCase):
    """캐시가 맞아도 결과물 헤더가 통과 뒤에 바뀌었으면 다시 돈다(#408 교차 리뷰)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for target, value in (("ROOT", self.root), ("CACHE_DIR", self.root / ".cache")):
            patcher = mock.patch.object(tasks, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.header = self.root / tasks.TASKS["parity"].outputs[0]
        self.header.parent.mkdir(parents=True)

    def test_hit_only_while_header_is_unchanged(self):
        self.header.write_text("passed", encoding="ascii")
        tasks.cache_write("parity", "k")
        self.assertTrue(tasks.cache_hit("parity", "k"))
        self.header.write_text("episodes 2", encoding="ascii")
        self.assertFalse(tasks.cache_hit("parity", "k"))
        self.header.unlink()
        self.assertFalse(tasks.cache_hit("parity", "k"))

    def test_old_record_without_digests_is_a_miss(self):
        self.header.write_text("passed", encoding="ascii")
        (tasks.CACHE_DIR / "parity").mkdir(parents=True)
        (tasks.CACHE_DIR / "parity" / "k").write_text('{"at": "x"}', encoding="utf-8")
        self.assertFalse(tasks.cache_hit("parity", "k"))

    def test_task_without_outputs_still_hits(self):
        tasks.cache_write("compile", "k")
        self.assertTrue(tasks.cache_hit("compile", "k"))

    def test_deck_keeps_hand_edits(self):
        # deck은 결과물 내용을 보지 않는다. 손으로 고친 pptx를 다시 만들어 덮어쓰지 않는다.
        deck = self.root / tasks.TASKS["deck"].outputs[0]
        deck.parent.mkdir(parents=True, exist_ok=True)
        deck.write_text("generated", encoding="utf-8")
        tasks.cache_write("deck", "k")
        deck.write_text("edited by hand", encoding="utf-8")
        self.assertTrue(tasks.cache_hit("deck", "k"))
        deck.unlink()
        self.assertFalse(tasks.cache_hit("deck", "k"))


class ParityEnv(unittest.TestCase):
    """컴파일러가 없으면 parity만 돌릴 때 .venv와 VC++ 런타임을 준비하지 않는다(#408 교차 리뷰)."""

    def ensure_env(self, name, cxx):
        order = mock.Mock()
        with mock.patch.object(tasks, "find_host_cxx", return_value=cxx), \
                mock.patch.object(tasks, "sync_to_lock", order.sync), \
                mock.patch.object(tasks, "ensure_vc_runtime", order.vc):
            tasks.ensure_env(name)
        return [c[0] for c in order.mock_calls]

    def test_parity_without_compiler_prepares_nothing(self):
        self.assertEqual(self.ensure_env("parity", None), [])

    def test_parity_with_compiler_prepares_env_and_runtime(self):
        self.assertEqual(self.ensure_env("parity", "/x/g++"), ["sync", "vc"])

    def test_check_without_compiler_still_prepares_for_smoke(self):
        self.assertEqual(self.ensure_env("check", None), ["sync", "vc"])


class ParityWiring(unittest.TestCase):
    def test_check_depends_on_parity(self):
        self.assertIn("parity", tasks.TASKS["check"].deps)

    def test_parity_cache_sees_normalization_stats(self):
        self.assertIn("sim/sim_stage1/*.pkl", tasks.TASKS["parity"].inputs)

    def test_parity_makes_the_bench_header(self):
        header = tasks.PARITY_HEADER.relative_to(tasks.ROOT).as_posix()
        self.assertIn(header, tasks.TASKS["parity"].outputs)


if __name__ == "__main__":
    unittest.main()
