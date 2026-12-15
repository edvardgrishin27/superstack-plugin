#!/usr/bin/env python3
"""Сдача задачи своим прогоном: контракт, зона по git, verify.py, коммит зоны.

Проект — настоящий временный git-репозиторий с одним тестом pytest. Имя
автора задаётся настройкой самого репозитория, домашняя папка подменена:
журналы и общие настройки машины в тест не попадают. Ожидания — то, что
видно в git и в файле хода работ, а не ответ инструмента о себе.
"""
from __future__ import annotations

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
PY = sys.executable
ВОЗВРАТ = """STATUS: {st}
FILES: src/form.py
TESTS: pytest → 1 passed
INTERFACES: нет
REQUIREMENTS: R01 done
"""


class Проект(unittest.TestCase):
    git = True

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.root = Path(self.tmp.name) / "проект"
        (self.root / "tests").mkdir(parents=True)
        (self.root / "src").mkdir()
        (self.root / "tests" / "conftest.py").write_text("", "utf-8")
        (self.root / "tests" / "test_ok.py").write_text("def test_ok():\n    assert 1 == 1\n", "utf-8")
        (self.root / "src" / "human.py").write_text("x = 1\n", "utf-8")
        # Пакеты, поставленные пользователю, ищутся от домашней папки; она
        # подменена, поэтому место пакетов называется явно.
        import site
        self.env = {**os.environ, "HOME": str(self.home), "SUPERSTACK_IGNORE_PAUSE": "1",
                    "PYTHONUSERBASE": site.getuserbase(),
                    "PYTHONDONTWRITEBYTECODE": "1", "GIT_CONFIG_NOSYSTEM": "1"}
        self.env = {k: v for k, v in self.env.items() if not k.startswith("SUPERSTACK_STATE")}
        if self.git:
            self.g("init", "-q")
            self.g("config", "user.name", "Человек")
            self.g("config", "user.email", "h@example.com")
            (self.root / ".gitignore").write_text(".superstack/\n__pycache__/\n.pytest_cache/\n",
                                                 "utf-8")
            self.g("add", "-A")
            self.g("commit", "-qm", "начало")
        self.state = self.root / ".superstack" / "state.json"
        self.tool("progress", "task", self.state, "T1", "форма", "--wave", "1",
                  "--status", "running", "--requirements", "R01", "--zone", "src/,tests/")
        self.ret = Path(self.tmp.name) / "return.txt"
        self.ret.write_text(ВОЗВРАТ.format(st="DONE"), "utf-8")

    def g(self, *a):
        return subprocess.run(["git", "-C", str(self.root), *a], capture_output=True,
                              text=True, env=self.env)

    def tool(self, name, *a):
        return subprocess.run([PY, str(TOOLS / f"{name}.py"), *map(str, a)],
                              capture_output=True, text=True, env=self.env, timeout=300,
                              cwd=str(self.root))

    def begin(self):
        r = self.tool("task_return", self.root, "--begin")
        self.assertEqual(r.returncode, 0, r.stderr)

    def сдать(self, tid="T1"):
        return self.tool("task_return", self.root, tid, "--return", self.ret)

    def коммитов(self) -> int:
        return int(self.g("rev-list", "--count", "HEAD").stdout.strip() or 0)

    def задача(self, tid="T1") -> dict:
        d = json.loads(self.state.read_text("utf-8"))
        return next(t for w in d["waves"].values() for t in w if t["id"] == tid)


class GreenTest(Проект):
    def test_green_return_is_proven_and_commits_only_the_zone(self):
        self.begin()
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r = self.сдать()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("контракт со слов ведущего", r.stdout)
        self.assertEqual(self.коммитов(), 2)
        self.assertEqual(self.g("show", "--name-only", "--format=", "HEAD").stdout.split(),
                         ["src/form.py"])
        self.assertIn("Задача T1: форма", self.g("log", "-1", "--format=%s").stdout)
        t = self.задача()
        self.assertEqual(t["status"], "proven")
        self.assertEqual(t["commit"], self.g("rev-parse", "HEAD").stdout.strip())

    def test_untouched_human_edit_is_not_committed(self):
        (self.root / "src" / "human.py").write_text("x = 2\n", "utf-8")
        self.begin()
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        self.assertEqual(self.сдать().returncode, 0)
        self.assertEqual(self.g("show", "--name-only", "--format=", "HEAD").stdout.split(),
                         ["src/form.py"])
        self.assertIn("src/human.py", self.g("status", "--porcelain").stdout)

    def test_human_file_dirty_before_the_wave_stays_out(self):
        (self.root / "src" / "human.py").write_text("x = 2\n", "utf-8")
        self.begin()
        (self.root / "src" / "human.py").write_text("x = 3\n", "utf-8")
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r = self.сдать()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.коммитов(), 1, "смешанное с правками человека ушло в коммит")
        self.assertIn("смешано с твоими правками", self.задача()["commit_note"])

    def test_begin_twice_keeps_the_run_start_and_the_blind_packet_sees_both(self):
        r = self.tool("checkpoint", self.root, "start")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        начало = json.loads(self.state.read_text("utf-8"))["run_start"]
        self.tool("progress", "task", self.state, "T2", "список", "--wave", "2",
                  "--status", "running", "--requirements", "R01", "--zone", "lib/")
        self.begin()
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        self.assertEqual(self.сдать().returncode, 0)
        self.begin()
        (self.root / "lib").mkdir()
        (self.root / "lib" / "list.py").write_text("список = 1\n", "utf-8")
        self.ret.write_text(ВОЗВРАТ.format(st="DONE").replace("src/form.py", "lib/list.py"),
                            "utf-8")
        r = self.сдать("T2")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(self.state.read_text("utf-8"))["run_start"], начало)
        просьба = Path(self.tmp.name) / "просьба.txt"
        просьба.write_text("форма и список\n", "utf-8")
        r = self.tool("blind_accept", "collect", "--json", self.root, просьба)
        показано = json.loads(r.stdout).get("shown_files") or []
        self.assertTrue({"src/form.py", "lib/list.py"} <= {Path(x).as_posix() for x in показано},
                        показано)


class RedTest(Проект):
    def test_red_tests_are_1_and_nothing_is_committed(self):
        self.begin()
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        (self.root / "tests" / "test_red.py").write_text("def test_red():\n    assert 1 == 2\n",
                                                         "utf-8")
        r = self.сдать()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("review.py repair", r.stderr)
        self.assertEqual(self.коммитов(), 1)
        self.assertEqual(self.задача()["status"], "running")

    def test_file_outside_the_zone_is_1(self):
        self.begin()
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        (self.root / "README.md").write_text("правка\n", "utf-8")
        r = self.сдать()
        self.assertEqual(r.returncode, 1)
        self.assertIn("файл вне зоны: README.md", r.stderr)
        self.assertEqual(self.коммитов(), 1)

    def test_no_tests_is_2(self):
        for f in ("test_ok.py", "conftest.py"):
            (self.root / "tests" / f).unlink()
        self.g("add", "-A")
        self.g("commit", "-qm", "без тестов")
        self.begin()
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        self.assertEqual(self.сдать().returncode, 2)

    def test_blocked_does_not_hand_over(self):
        self.begin()
        self.ret.write_text("STATUS: BLOCKED\nBLOCKERS: нет ключа\n", "utf-8")
        r = self.сдать()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.задача()["status"], "running")

    def test_proven_by_hand_without_a_record_is_claimed(self):
        r = self.tool("progress", "task", self.state, "T1", "форма", "--status", "proven")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.задача()["status"], "claimed")


class JournalTest(Проект):
    def test_contract_is_read_from_the_builder_journal(self):
        sys.path.insert(0, str(TOOLS))
        import stall
        old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        try:
            каталог = stall.каталог_журналов(self.root) / "s1" / "subagents"
        finally:
            os.environ["HOME"] = old
        каталог.mkdir(parents=True)
        записи = [{"cwd": str(self.root), "message": {"role": "user",
                                                      "content": "# Таск T1 — форма\n\nстрой"}},
                  {"message": {"role": "assistant", "content": [
                      {"type": "text", "text": ВОЗВРАТ.format(st="DONE")}]}}]
        (каталог / "agent-a.jsonl").write_text(
            "\n".join(json.dumps(z, ensure_ascii=False) for z in записи), "utf-8")
        self.begin()
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r = self.tool("task_return", self.root, "T1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("со слов ведущего", r.stdout)


class NoGitTest(Проект):
    git = False

    def test_without_git_it_is_handed_over_with_a_note(self):
        self.begin()
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r = self.сдать()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("без коммита", r.stdout)
        t = self.задача()
        # Без истории запись проверки не к чему привязать (правило волны 1):
        # задача сдана, но «доказано» не ставится, и это сказано.
        self.assertEqual(t["status"], "claimed")
        self.assertIn("«доказано» не поставлено", r.stdout)
        self.assertIn("истории нет", t["commit_note"])


if __name__ == "__main__":
    unittest.main()
