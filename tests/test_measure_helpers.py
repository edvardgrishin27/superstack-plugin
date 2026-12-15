#!/usr/bin/env python3
"""Волна 7, шаг 1: замер видит каждого помощника.

Журналы помощников (`<сессия>/subagents/agent-*.jsonl`) читаются вместе с
ведущим; роль — из подписи `agentType`, модель — из подписи или сообщения;
окно — от `run_start`; «прочитано N из M», N < M — код 1."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import measure_run as mr  # noqa: E402

TOOL = PKG / "tools" / "measure_run.py"


def запись(mid: str, out: int, когда: datetime, model: str = "") -> str:
    msg = {"id": mid, "usage": {"output_tokens": out, "input_tokens": 0,
                                "cache_read_input_tokens": 0, "cache_cre" "ation_inp" "ut_tokens": 0}}
    if model:
        msg["model"] = model
    return json.dumps({"timestamp": когда.isoformat(), "message": msg}) + "\n"


class Помощники(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.проект = Path(self.tmp.name) / "проект"
        (self.проект / ".superstack").mkdir(parents=True)
        патч = mock.patch.dict(os.environ, {"HOME": str(self.home)})
        патч.start()
        self.addCleanup(патч.stop)
        self.d = mr.logs_dir(self.проект)
        (self.d / "s1" / "subagents").mkdir(parents=True)
        self.сейчас = datetime.now(timezone.utc)
        (self.d / "s1.jsonl").write_text(запись("m1", 100, self.сейчас, "claude-opus-5-5"), "utf-8")
        h = self.d / "s1" / "subagents"
        (h / "agent-a.jsonl").write_text(запись("a1", 1000, self.сейчас), "utf-8")
        (h / "agent-a.meta.json").write_text(json.dumps({"agentType": "builder",
                                                         "model": "claude-sonnet-5-5"}), "utf-8")
        (h / "agent-b.jsonl").write_text(запись("b1", 300, self.сейчас, "claude-haiku-5-5"), "utf-8")

    def test_помощники_видны_с_ролью_и_моделью(self):
        v = mr.measure(self.проект)
        self.assertEqual((v["status"], v["read"], v["found"]), ("pass", 3, 3))
        self.assertEqual(v["total"]["tokens"]["out"], 1400)
        self.assertEqual(set(v["by_role"]), {"ведущий", "builder", "помощник"})
        self.assertEqual(v["by_role"]["builder"]["out"], 1000)
        self.assertEqual(set(v["by_model"]), {"claude-opus-5-5", "claude-sonnet-5-5",
                                              "claude-haiku-5-5"})
        self.assertIn("Журналов прочитано 3 из 3", mr.human(v))

    def test_окно_от_точки_начала(self):
        давно = self.сейчас - timedelta(days=3)
        старый = self.d / "s0.jsonl"
        старый.write_text(запись("o1", 5000, давно), "utf-8")
        os.utime(старый, (давно.timestamp(), давно.timestamp()))
        with (self.d / "s1.jsonl").open("a", encoding="utf-8") as f:
            f.write(запись("m0", 7000, давно))
        (self.проект / ".superstack" / "state.json").write_text(json.dumps(
            {"run_start": (self.сейчас - timedelta(hours=1)).isoformat()}), "utf-8")
        v = mr.measure(self.проект)
        self.assertEqual(v["total"]["tokens"]["out"], 1400, "до точки начала посчитано")
        self.assertEqual(v["found"], 3)

    @unittest.skipIf(os.name != "posix" or os.geteuid() == 0, "права файла не держат root")
    def test_непрочитанный_журнал_код_один(self):
        f = self.d / "s1" / "subagents" / "agent-b.jsonl"
        f.chmod(0)
        self.addCleanup(f.chmod, 0o644)
        v = mr.measure(self.проект)
        self.assertEqual((v["status"], v["read"], v["found"]), ("fail", 2, 3))
        r = subprocess.run([sys.executable, str(TOOL), str(self.проект)], capture_output=True,
                           text=True, env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"}, timeout=60)
        self.assertEqual(r.returncode, 1)
        self.assertIn("НЕ ВСЕ", r.stdout)

    def test_чтения_инструкций_посчитаны(self):
        фаза = self.проект / "skills" / "go" / "phases" / "0-завести.md"
        фаза.parent.mkdir(parents=True)
        фаза.write_text("x" * 1234, "utf-8")
        чтение = {"timestamp": self.сейчас.isoformat(), "message": {"id": "r1", "content": [
            {"type": "tool_use", "id": "t1", "name": "Read", "input": {"file_path": str(фаза)}},
            {"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "/x/app.py"}}]}}
        with (self.d / "s1.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(чтение) + "\n")
        v = mr.measure(self.проект)
        self.assertEqual(v["instructions"], {"reads": 1, "bytes": 1234})
        self.assertIn("Инструкций прочитано: 1 раз", mr.human(v))

    def test_служебные_команды_ведущего_на_задачу(self):
        (self.проект / ".superstack" / "state.json").write_text(json.dumps(
            {"waves": {"1": [{"id": "01"}, {"id": "02"}]}}), "utf-8")
        вызовы = {"timestamp": self.сейчас.isoformat(), "message": {"id": "c1", "content": [
            {"type": "tool_use", "id": f"t{i}", "name": "Bash",
             "input": {"command": cmd}} for i, cmd in enumerate((
                'python3 "$CLAUDE_PLUGIN_ROOT/tools/wave.py" start . 01,02',
                'python3 "$CLAUDE_PLUGIN_ROOT/tools/wave.py" back . 01,02',
                'python3 "$CLAUDE_PLUGIN_ROOT/tools/verify.py" .', "npm test"))]}}
        with (self.d / "s1.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(вызовы) + "\n")
        # Команда помощника — не команда ведущего.
        помощник = json.loads(json.dumps(вызовы))
        помощник["message"]["id"] = "h1"
        with (self.d / "s1" / "subagents" / "agent-a.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(помощник) + "\n")
        v = mr.measure(self.проект)
        self.assertEqual(v["lead"], {"service_commands": 3, "tasks": 2, "per_task": 1.5})
        self.assertIn("на одну задачу 1.5", mr.human(v))

    def test_последние_n_берут_помощников_своих_сессий(self):
        (self.d / "s2" / "subagents").mkdir(parents=True)
        (self.d / "s2" / "subagents" / "agent-z.jsonl").write_text(
            запись("z1", 50, self.сейчас), "utf-8")
        v = mr.measure(self.проект, last=1)
        self.assertEqual(len(v["helpers"]), 2)


if __name__ == "__main__":
    unittest.main()
