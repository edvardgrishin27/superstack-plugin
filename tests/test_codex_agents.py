"""W8.S4: помощники для Codex строятся из agents/*.md, расхождение — код 1."""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOL = PKG / "tools" / "codex_agents.py"
SHIPPED = PKG / "hosts" / "codex" / "agents"
ENV = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"}


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ca = _load("ss_codex_agents", TOOL)
mr = _load("ss_model_route_codex", PKG / "tools" / "model_route.py")


class TestOneSourceForBothHosts(unittest.TestCase):

    def run_tool(self, *a):
        return subprocess.run([sys.executable, str(TOOL), *a], capture_output=True,
                              text=True, timeout=60, env=ENV)

    def test_the_shipped_copy_matches_the_role_files(self):
        r = self.run_tool("check", str(SHIPPED))
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_a_hand_edit_is_caught(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(self.run_tool("build", d).returncode, 0)
            f = Path(d) / "blind-acceptance.toml"
            f.write_text(f.read_text("utf-8") + "\n# правка руками\n", "utf-8")
            self.assertEqual(self.run_tool("check", d).returncode, 1)

    def test_every_role_has_its_codex_file(self):
        роли = sorted(p.stem for p in (PKG / "agents").glob("*.md"))
        файлы = sorted(p.stem for p in SHIPPED.glob("*.toml"))
        self.assertEqual(роли, файлы)

    def test_files_parse_and_carry_the_whole_role(self):
        try:
            import tomllib
        except ImportError:
            self.skipTest("tomllib с Python 3.11")
        for md in (PKG / "agents").glob("*.md"):
            поля, тело = ca.frontmatter(md.read_text("utf-8"))
            d = tomllib.loads((SHIPPED / f"{поля['name']}.toml").read_text("utf-8"))
            self.assertEqual(d["name"], поля["name"])
            self.assertEqual(d["description"], поля["description"])
            self.assertEqual(d["developer_instructions"], тело, md.name)
            self.assertNotIn("model", d, "модель Claude не имеет смысла на Codex")


class TestModelChoiceOnCodexIsNamedUnknown(unittest.TestCase):

    def test_codex_delivery_is_unknown_not_delivered(self):
        v = mr.доставка("2.1.200", True, {"SUPERSTACK_HOST": "codex"})
        self.assertEqual(v["состояние"], mr.НЕИЗВЕСТНО)
        self.assertIn("Codex", v["почему"])

    def test_claude_delivery_is_unchanged(self):
        v = mr.доставка("2.1.200", True, {"SUPERSTACK_HOST": "claude"})
        self.assertEqual(v["состояние"], mr.ДОЕДЕТ)


if __name__ == "__main__":
    unittest.main()
