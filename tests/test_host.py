"""W8.S2: прослойка среды. Одна копия проверки паузы, пути хоста в одном месте.

На Claude Code поведение прежнее до байта: те же ~/.claude/superstack и тот же
флаг. На Codex — каталог данных плагина. Новый Path.home() мимо прослойки
ловит храповик: число таких мест может только падать.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

REPO = PKG.parent.parent
sys.path.insert(0, str(PKG / "tools"))
import host  # noqa: E402

ЧИСТО = {k: v for k, v in os.environ.items()
         if k not in ("SUPERSTACK_HOST", "CLAUDECODE", "PLUGIN_ROOT", "PLUGIN_DATA")}


class TestWhichHost(unittest.TestCase):

    def test_default_is_claude_with_the_old_paths(self):
        with mock.patch.dict(os.environ, ЧИСТО, clear=True):
            self.assertEqual(host.хост(), host.CLAUDE)
            self.assertEqual(host.данные(), Path.home() / ".claude" / "superstack")
            self.assertEqual(host.флаг_паузы(), Path.home() / ".claude" / "superstack" / "PAUSE")

    def test_plugin_root_without_claudecode_is_codex(self):
        with mock.patch.dict(os.environ, {**ЧИСТО, "PLUGIN_ROOT": "/x"}, clear=True):
            self.assertEqual(host.хост(), host.CODEX)
        with mock.patch.dict(os.environ, {**ЧИСТО, "PLUGIN_ROOT": "/x", "CLAUDECODE": "1"}, clear=True):
            self.assertEqual(host.хост(), host.CLAUDE)

    def test_codex_writes_into_plugin_data(self):
        with mock.patch.dict(os.environ, {**ЧИСТО, "SUPERSTACK_HOST": "codex",
                                          "PLUGIN_DATA": "/tmp/pd"}, clear=True):
            self.assertEqual(host.данные(), Path("/tmp/pd"))
            self.assertEqual(host.флаг_паузы(), Path("/tmp/pd/PAUSE"))
        with mock.patch.dict(os.environ, {**ЧИСТО, "SUPERSTACK_HOST": "codex"}, clear=True):
            self.assertEqual(host.данные(), Path.home() / ".codex" / "superstack")

    def test_codex_journals_are_unknown_not_guessed(self):
        with mock.patch.dict(os.environ, {**ЧИСТО, "SUPERSTACK_HOST": "codex"}, clear=True):
            self.assertIsNone(host.журналы("proj"))


class TestOnePauseCheck(unittest.TestCase):

    def test_no_second_copy_of_the_pause_check(self):
        копии = [str(p.relative_to(REPO)) for p in list((PKG / "tools").rglob("*.py"))
                 + list((PKG / "hooks").glob("*.py")) + [REPO / "tools" / "gauntlet.py"]
                 if p.name != "host.py" and "def halt_if_paused" in p.read_text("utf-8")
                 and "_тормоз(STATE / \"PAUSE\")" not in p.read_text("utf-8")]
        self.assertEqual(копии, [], f"вторая копия проверки паузы: {копии}")

    def test_a_tool_stops_on_the_host_flag(self):
        with tempfile.TemporaryDirectory() as d:
            флаг = Path(d) / ".claude" / "superstack" / "PAUSE"
            флаг.parent.mkdir(parents=True)
            флаг.write_text("2026-12-05T10:00", "utf-8")
            env = {**ЧИСТО, "HOME": d}
            env.pop("SUPERSTACK_IGNORE_PAUSE", None)
            r = subprocess.run([sys.executable, str(PKG / "tools" / "verify.py"), d],
                               capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(r.returncode, 10, r.stderr[-300:])
            self.assertIn("ОСТАНОВЛЕНО: система на паузе с 2026-12-05T10:00", r.stderr)

    def test_on_codex_the_flag_lives_in_plugin_data(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "PAUSE").write_text("x", "utf-8")
            env = {**ЧИСТО, "HOME": d, "SUPERSTACK_HOST": "codex", "PLUGIN_DATA": d}
            env.pop("SUPERSTACK_IGNORE_PAUSE", None)
            r = subprocess.run([sys.executable, str(PKG / "tools" / "verify.py"), d],
                               capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(r.returncode, 10, r.stderr[-300:])


class TestHomeRatchet(unittest.TestCase):
    """Path.home() вне прослойки: число может только падать."""

    def test_the_count_only_goes_down(self):
        записано = json.loads((REPO / "data" / "home-ratchet.json").read_text("utf-8"))["count"]
        места = [f"{p.relative_to(PKG)}:{i}" for p in list((PKG / "tools").rglob("*.py"))
                 + list((PKG / "hooks").glob("*.py")) if p.name != "host.py"
                 for i, l in enumerate(p.read_text("utf-8").splitlines(), 1)
                 if "Path.home()" in l]
        self.assertLessEqual(len(места), записано,
                             f"новый Path.home() мимо tools/host.py: {места}")
        self.assertEqual(len(места), записано,
                         f"мест стало {len(места)}, меньше записанных {записано}: "
                         "запиши новое число в data/home-ratchet.json")


if __name__ == "__main__":
    unittest.main()
