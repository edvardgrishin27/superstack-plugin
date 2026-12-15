"""«Доказано» держится на коммите, который есть в истории (как у соседнего
автопилота: его `ap.py commits` ищет задачи, чьи коммиты пропали после
отката или перебазирования). Здесь сильнее: пропал — «доказано» снимается в
панели и отчете, а перебазированный коммит находится по пометке, без ложной
тревоги. Проект — настоящий временный git-репозиторий.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOLS = PKG / "tools"
sys.path.insert(0, str(TOOLS))


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, TOOLS / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tc = _load("ss_task_commits", "task_commits.py")
tr = _load("ss_task_return_tc", "task_return.py")
pf = _load("ss_panel_facts_tc", "panel_facts.py")
rp = _load("ss_report_tc", "report.py")

ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "h", "GIT_AUTHOR_EMAIL": "h@example.com",
       "GIT_COMMITTER_NAME": "h", "GIT_COMMITTER_EMAIL": "h@example.com"}


class Проект(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.get(k) for k in ENV}
        os.environ.update(ENV)
        self.addCleanup(self._вернуть_окружение)
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.g("init", "-q")
        (self.root / "base.txt").write_text("0\n", "utf-8")
        self.g("add", "base.txt")
        self.g("commit", "-q", "-m", "начало")
        (self.root / ".superstack").mkdir()

    def _вернуть_окружение(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def g(self, *a):
        r = subprocess.run(["git", "-C", str(self.root), *a], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def сдать(self, tid="T01", прогон="aaaabbbbcccc") -> dict:
        (self.root / f"{tid}.py").write_text("x = 1\n", "utf-8")
        хэш, почему = tr.коммит(self.root, tid, "часть " + tid, [f"{tid}.py"], ["R01"], прогон)
        self.assertTrue(хэш, почему)
        return {"id": tid, "name": "часть " + tid, "status": "proven", "commit": хэш}


class TestTheCommitCarriesItsTask(Проект):

    def test_trailers_name_the_task_requirements_and_run(self):
        self.сдать()
        сообщение = self.g("log", "-1", "--format=%B")
        self.assertIn("SUPERSTACK-Task: T01", сообщение)
        self.assertIn("SUPERSTACK-Requirements: R01", сообщение)
        self.assertIn("SUPERSTACK-Run: aaaabbbbcccc", сообщение)


class TestALostCommitWithdrawsProof(Проект):

    def test_a_commit_in_history_is_not_lost(self):
        t = self.сдать()
        self.assertEqual(tc.пропавшие(self.root, [t], "aaaabbbbcccc"), [])

    def test_an_old_commit_without_trailers_is_found_by_its_hash(self):
        # Задачи прошлых версий сдавались без пометок: их держит сам хэш.
        (self.root / "old.py").write_text("x = 1\n", "utf-8")
        self.g("add", "old.py")
        self.g("commit", "-q", "-m", "Задача T09: старая")
        t = {"id": "T09", "status": "proven", "commit": self.g("rev-parse", "HEAD").strip()}
        self.assertEqual(tc.пропавшие(self.root, [t], "aaaabbbbcccc"), [])

    def test_reset_away_is_lost(self):
        t = self.сдать()
        self.g("reset", "-q", "--hard", "HEAD~1")
        self.assertEqual([п["id"] for п in tc.пропавшие(self.root, [t], "aaaabbbbcccc")], ["T01"])

    def test_rebased_commit_is_found_by_its_trailer(self):
        t = self.сдать()
        self.g("commit", "-q", "--amend", "--no-edit", "--date", "2001-01-01T00:00:00")
        self.assertNotEqual(self.g("rev-parse", "HEAD").strip(), t["commit"])
        self.assertEqual(tc.пропавшие(self.root, [t], "aaaabbbbcccc"), [])

    def test_the_same_task_of_another_run_does_not_count(self):
        t = self.сдать(прогон="111122223333")
        self.g("commit", "-q", "--amend", "--no-edit", "--date", "2001-01-01T00:00:00")
        self.assertEqual(len(tc.пропавшие(self.root, [t], "aaaabbbbcccc")), 1)

    def test_withdrawn_proof_becomes_claimed(self):
        t = self.сдать()
        снято = tc.снять([t], [{"id": "T01"}])
        self.assertEqual(снято[0]["status"], "claimed")
        self.assertTrue(снято[0]["commit_lost"])


class TestPanelAndReportSayIt(Проект):

    def состояние(self, t: dict) -> dict:
        d = {"waves": {"1": [t]}, "run_start": {"sha": "aaaabbbbcccc" + "0" * 28}}
        (self.root / ".superstack" / "state.json").write_text(json.dumps(d), "utf-8")
        return d

    def test_panel_stops_counting_a_lost_commit_as_proven(self):
        t = self.сдать()
        d = self.состояние(t)
        self.assertEqual(pf.панель_факты(d, self.root / ".superstack", ("Записали",))
                         ["parts"]["proven"], 1)
        self.g("reset", "-q", "--hard", "HEAD~1")
        f = pf.панель_факты(d, self.root / ".superstack", ("Записали",))
        self.assertEqual((f["parts"]["proven"], f["parts"]["claimed"]), (0, 1))
        self.assertEqual(f["lost_commits"], ["часть T01"])

    def test_report_moves_it_to_said_and_names_why(self):
        t = self.сдать()
        self.состояние(t)
        self.g("reset", "-q", "--hard", "HEAD~1")
        g = rp.gather(self.root / ".superstack")
        self.assertEqual([x["id"] for x in g["со_слов"]], ["T01"])
        self.assertEqual(g["проверено"], [])
        self.assertIn("пропал из истории", " ".join(rp.не_проверено(g, "ru")))

    def test_cli_codes(self):
        t = self.сдать()
        self.состояние(t)
        cmd = [sys.executable, str(TOOLS / "task_commits.py"), str(self.root)]
        env = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"}
        self.assertEqual(subprocess.run(cmd, capture_output=True, env=env).returncode, 0)
        self.g("reset", "-q", "--hard", "HEAD~1")
        r = subprocess.run(cmd + ["--json"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1)
        self.assertEqual(json.loads(r.stdout)["lost"][0]["id"], "T01")
        with tempfile.TemporaryDirectory() as пусто:
            self.assertEqual(subprocess.run(
                [sys.executable, str(TOOLS / "task_commits.py"), пусто],
                capture_output=True, env=env).returncode, 2)


if __name__ == "__main__":
    unittest.main()
