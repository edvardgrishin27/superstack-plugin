#!/usr/bin/env python3
"""Старт и возврат волны одной командой, сторож по зонам задач, заход задачи.

Проект — настоящий git-репозиторий из теста сдачи задачи; домашняя папка
подменена, журналы строителей тест пишет сам в той форме, в какой их читает
`stall.py` (поля `cwd`, `timestamp`, `message.model`, `message.content`).
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402
from test_task_return import ВОЗВРАТ, Проект  # noqa: E402
import said_kit  # noqa: E402

TOOLS = PKG / "tools"
sys.path.insert(0, str(TOOLS))
import crew  # noqa: E402
import derive_phase  # noqa: E402
import stall  # noqa: E402
import watchdog  # noqa: E402

PY = sys.executable


def sha(f: Path) -> str:
    return hashlib.sha256(f.read_bytes()).hexdigest()


class Волна(Проект):
    def setUp(self):
        super().setUp()
        self.tool("state_fields", "set", self.state, "test_cmd", "pytest")
        run = self.root / ".superstack"
        (run / "spec.md").write_text("## Форма\n\nформа\n", "utf-8")
        (run / "interfaces.md").write_text("пока пусто\n", "utf-8")
        for tid, имя, зона in (("T1", "форма", "src/"), ("T2", "список", "lib/")):
            self.tool("progress", "task", self.state, tid, имя, "--wave", "1",
                      "--status", "waiting", "--requirements", "R01", "--zone", зона,
                      "--goal", f"{имя} работает", "--acceptance", f"{имя} открывается",
                      "--spec-sections", "Форма")
        self.addCleanup(lambda: self.tool("watchdog", self.root, "--stop"))
        # Волна 5: передача задач ждёт «да» на план из журнала реплик.
        said_kit.согласиться(self.root, self.env)

    def wave(self, *a):
        r = self.tool("wave", *a)
        return r, (json.loads(r.stdout) if r.stdout.strip() else {})

    def журнал(self, tid: str, модель: str, когда: str, путь: str = "src/x.py"):
        old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        try:
            каталог = stall.каталог_журналов(self.root) / "s1" / "subagents"
        finally:
            os.environ["HOME"] = old
        каталог.mkdir(parents=True, exist_ok=True)
        записи = [{"cwd": str(self.root), "timestamp": когда, "type": "user",
                   "message": {"role": "user", "content": f"# Таск {tid} — часть\n\nстрой"}}]
        for i in range(7):
            записи.append({"timestamp": когда, "type": "assistant", "message": {
                "role": "assistant", "model": модель, "content": [{
                    "type": "tool_use", "id": f"u{i}", "name": "Write",
                    "input": {"file_path": str(self.root / путь)}}]}})
            записи.append({"timestamp": когда, "type": "user", "message": {
                "role": "user", "content": [{"type": "tool_result",
                                             "tool_use_id": f"u{i}", "is_error": False}]}})
        записи.append({"timestamp": когда, "type": "assistant", "message": {
            "role": "assistant", "model": модель,
            "content": [{"type": "text", "text": ВОЗВРАТ.format(st="DONE")}]}})
        f = каталог / f"agent-{tid}.jsonl"
        f.write_text("\n".join(json.dumps(z, ensure_ascii=False) for z in записи), "utf-8")
        return f


class StartTest(Волна):
    def test_one_untransferable_task_changes_nothing(self):
        d = json.loads(self.state.read_text("utf-8"))
        for t in d["waves"]["1"]:
            if t["id"] == "T2":
                t.pop("zone")
        self.state.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
        до = sha(self.state)
        r, итог = self.wave("start", self.root, "T1,T2")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertEqual([x["id"] for x in итог["refused"]], ["T2"])
        self.assertEqual(sha(self.state), до)

    def test_start_puts_the_wave_to_work(self):
        r, итог = self.wave("start", self.root, "T1,T2")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual([x["id"] for x in итог["tasks"]], ["T1", "T2"])
        for x in итог["tasks"]:
            self.assertIn(x["model"], ("opus", "sonnet", "haiku"))
            self.assertIn(f"# Таск {x['id']}", Path(x["prompt_file"]).read_text("utf-8"))
        self.assertEqual(self.задача("T1")["status"], "running")
        self.assertTrue(self.задача("T1").get("started"))
        self.assertEqual(derive_phase.derive(self.root / ".superstack")["name"], "Пишем код")
        v = crew.check(json.loads(self.state.read_text("utf-8")))
        self.assertFalse(any("отметок старта" in u for u in v.get("unmeasured") or []), v)


class BackTest(Волна):
    def test_back_takes_start_and_model_from_the_journal(self):
        r, итог = self.wave("start", self.root, "T1")
        выбрана = итог["tasks"][0]["model"]
        чужая = "opus" if выбрана != "opus" else "haiku"
        self.журнал("T1", f"claude-{чужая}-test", "2026-12-01T10:00:00+00:00")
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r, итог = self.wave("back", self.root, "T1")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertTrue(any("не доехало" in x for x in итог["lines"]), итог)
        self.assertEqual(self.задача("T1")["started"], "2026-12-01T10:00:00+00:00")
        выбор = [з for з in json.loads(self.state.read_text("utf-8"))["model_routing"]
                 if з["task"] == "T1"][-1]
        self.assertIs(выбор["ran_ok"], False)
        sys.path.insert(0, str(TOOLS))
        import report
        self.assertIn("шла на другой модели",
                      report.human(report.gather(self.root / ".superstack")))

    def test_same_model_hands_the_task_over(self):
        r, итог = self.wave("start", self.root, "T1")
        self.журнал("T1", f"claude-{итог['tasks'][0]['model']}-test", "2026-12-01T10:00:00+00:00")
        (self.root / "src" / "form.py").write_text("форма = 1\n", "utf-8")
        r, итог = self.wave("back", self.root, "T1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.задача("T1")["status"], "proven")

    def test_task_without_a_journal_is_missing(self):
        self.wave("start", self.root, "T1")
        r, итог = self.wave("back", self.root, "T1")
        self.assertEqual(r.returncode, 1)
        self.assertTrue(any("исполнитель пропал" in x for x in итог["lines"]), итог)


class WatchdogPairsTest(Волна):
    def test_write_into_the_neighbours_zone_is_caught(self):
        f = self.журнал("T1", "claude-sonnet", "2026-12-01T10:00:00+00:00", путь="lib/list.py")
        общий = stall.вердикт_журнала(f, ["src/", "lib/"])
        self.assertFalse(any("чужая зона" in п for п in общий["причины"]))
        old = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        try:
            срез = watchdog._срез(self.root, ["src/", "lib/"], set(),
                                  {"T1": ["src/"], "T2": ["lib/"]})
        finally:
            os.environ["HOME"] = old
        self.assertTrue(any("чужая зона" in п for a in срез["агенты"] for п in a["причины"]),
                        срез)


class AttemptTest(Проект):
    def route(self, attempts_file=None):
        env_extra = {"SUPERSTACK_VERIFY_STATE": str(attempts_file)} if attempts_file else {}
        r = subprocess.run([PY, str(TOOLS / "model_route.py"), str(self.state), "T1",
                            "--dry-run", "--json"], capture_output=True, text=True,
                           env={**self.env, **env_extra}, cwd=str(self.root))
        return json.loads(r.stdout)

    def test_project_failures_do_not_raise_a_new_task(self):
        f = Path(self.tmp.name) / "attempts.json"
        f.write_text(json.dumps({str(self.root.resolve()): {"attempt": 2}}), "utf-8")
        v = self.route(f)
        self.assertEqual(v["attempt"], 1)
        self.assertNotEqual(v["tier"], "opus")

    def test_a_repeat_of_this_task_raises_the_tier(self):
        (self.root / ".superstack" / "review-T1.json").write_text(
            json.dumps({"retries": 1}), "utf-8")
        v = self.route()
        self.assertEqual(v["attempt"], 2)
        self.assertEqual(v["tier"], "opus")


class PhaseTest(unittest.TestCase):
    def test_phase_4_starts_and_returns_the_wave_with_two_commands(self):
        t = (PKG / "skills" / "go" / "phases" / "4-работа.md").read_text("utf-8")
        self.assertIn('wave.py" start .', t)
        self.assertIn('wave.py" back .', t)
        self.assertNotIn('model_route.py" .superstack/state.json', t)


if __name__ == "__main__":
    unittest.main()
