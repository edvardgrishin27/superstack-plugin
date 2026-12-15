#!/usr/bin/env python3
"""Работа продолжается после перерыва и сжатия: срез, задачи в очередь, одно слово.

Состояние пишет тот же `progress.py`, журнал строителя тест кладёт сам в
форме, которую читает `stall.py`. Домашняя папка подменена.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOLS, HOOKS = PKG / "tools", PKG / "hooks"
PY = sys.executable


class Проект(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir()
        self.root = Path(self.tmp.name) / "проект"
        (self.root / ".superstack").mkdir(parents=True)
        (self.root / ".superstack" / "spec.md").write_text("# спека\n", "utf-8")
        self.state = self.root / ".superstack" / "state.json"
        self.env = {**os.environ, "HOME": str(self.home), "SUPERSTACK_IGNORE_PAUSE": "1",
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "SUPERSTACK_STATE_DIR": str(self.home / "state")}
        давно = (datetime.now(timezone.utc) - timedelta(hours=2)).isoformat(timespec="seconds")
        self.tool("progress", "task", self.state, "01", "форма", "--wave", "2",
                  "--status", "running", "--zone", "src/", "--started", давно)

    def tool(self, имя, *a, stdin=None, hook=False):
        return subprocess.run([PY, str((HOOKS if hook else TOOLS) / f"{имя}.py"),
                               *map(str, a)], input=stdin, capture_output=True, text=True,
                              env=self.env, timeout=60, cwd=str(self.root))

    def статус(self):
        d = json.loads(self.state.read_text("utf-8"))
        return [t for w in d["waves"].values() for t in w][0]["status"]

    def свежий_журнал(self):
        sys.path.insert(0, str(TOOLS))
        import stall
        old = os.environ["HOME"]
        os.environ["HOME"] = str(self.home)
        try:
            d = stall.каталог_журналов(self.root) / "s1" / "subagents"
        finally:
            os.environ["HOME"] = old
        d.mkdir(parents=True)
        (d / "agent-a.jsonl").write_text(json.dumps({"cwd": str(self.root), "message": {
            "role": "user", "content": "# Таск 01 — форма"}}, ensure_ascii=False), "utf-8")

    def hook(self, source):
        return self.tool("resume-brief", stdin=json.dumps({"source": source,
                                                           "cwd": str(self.root)}), hook=True)


class BriefTest(Проект):
    def test_reset_returns_the_stale_task_and_names_the_place(self):
        r = self.tool("resume", "brief", self.root, "--reset", "--json")
        итог = json.loads(r.stdout)
        self.assertIn(r.returncode, (0, 1), r.stderr)
        self.assertEqual(self.статус(), "waiting")
        self.assertEqual(итог["reset"], ["01"])
        self.assertEqual(итог["wave"], 2)
        self.assertIn("прерваны; в зоне могли остаться правки", итог["text"])
        self.assertIn(итог["file"], итог["text"])

    def test_brief_without_reset_writes_nothing(self):
        до = hashlib.sha256(self.state.read_bytes()).hexdigest()
        self.tool("resume", "brief", self.root)
        self.assertEqual(hashlib.sha256(self.state.read_bytes()).hexdigest(), до)

    def test_live_builder_is_not_reset_even_when_old(self):
        self.свежий_журнал()
        d = json.loads(self.state.read_text("utf-8"))
        [t for w in d["waves"].values() for t in w][0]["started"] = \
            datetime.now(timezone.utc).isoformat(timespec="seconds")
        self.state.write_text(json.dumps(d, ensure_ascii=False), "utf-8")
        self.tool("resume", "brief", self.root, "--reset")
        self.assertEqual(self.статус(), "running")


class HookTest(Проект):
    def setUp(self):
        super().setUp()
        # Хук работает только там, где систему позвали.
        self.assertEqual(self.tool("enable", self.root).returncode, 0)

    def test_not_enabled_project_gets_nothing(self):
        self.tool("enable", self.root, "--forget")
        r = self.hook("resume")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, ""))
        self.assertEqual(self.статус(), "running")

    def test_compact_gives_the_brief_and_changes_nothing(self):
        self.свежий_журнал()
        до = hashlib.sha256(self.state.read_bytes()).hexdigest()
        r = self.hook("compact")
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "SessionStart")
        self.assertIn("Пишем код", out["additionalContext"])
        self.assertIn("4-работа.md", out["additionalContext"])
        self.assertEqual(hashlib.sha256(self.state.read_bytes()).hexdigest(), до)

    def test_resume_returns_the_stale_task(self):
        r = self.hook("resume")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.статус(), "waiting")

    def test_broken_state_or_empty_folder_is_silent(self):
        self.state.write_text("{битый", "utf-8")
        r = self.hook("compact")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, ""))
        r = subprocess.run([PY, str(HOOKS / "resume-brief.py")],
                           input=json.dumps({"source": "resume", "cwd": self.tmp.name}),
                           capture_output=True, text=True, env=self.env)
        self.assertEqual((r.returncode, r.stdout.strip()), (0, ""))

    def test_hooks_json_listens_to_compact_and_resume(self):
        d = json.loads((HOOKS / "hooks.json").read_text("utf-8"))
        matchers = {e.get("matcher") for e in d["hooks"]["SessionStart"]
                    if any("resume-brief.py" in h["command"] for h in e["hooks"])}
        self.assertEqual(matchers, {"compact", "resume"})


class CopiesTest(Проект):
    def test_copies_are_counted_and_removed_only_with_the_flag(self):
        d = self.home / "state" / "precompact"
        d.mkdir(parents=True)
        (d / "old.jsonl").write_bytes(b"x" * 2048)
        r = self.tool("resume", "copies")
        self.assertIn("копии разговоров", r.stdout)
        self.assertTrue((d / "old.jsonl").exists())
        self.tool("resume", "copies", "--remove")
        self.assertFalse((d / "old.jsonl").exists())


class OneWordTest(unittest.TestCase):
    def описания(self) -> dict:
        out = {}
        for f in (PKG / "skills").glob("*/SKILL.md"):
            m = re.search(r"^description:(.*)$", f.read_text("utf-8"), re.M)
            out[f.parent.name] = m.group(1) if m else ""
        return out

    def test_continue_has_one_address(self):
        скелет = (TOOLS / "memory_file.py").read_text("utf-8")
        self.assertIn("скажи «продолжи»", скелет)
        с_ним = [имя for имя, d in self.описания().items() if "«продолжи»" in d]
        self.assertEqual(с_ним, ["go"])
        self.assertNotIn("продолжаем", self.описания()["stop"])


if __name__ == "__main__":
    unittest.main()
