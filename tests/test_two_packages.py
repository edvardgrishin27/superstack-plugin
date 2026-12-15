"""W8.S5: два пакета из одного дерева. Разошлись — выпуска нет, код 1."""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

REPO = PKG.parent.parent


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


rel = _load("ss_release_two", REPO / "tools" / "release.py")
bump = _load("ss_bump_two", REPO / "tools" / "bump.py")
sp = _load("ss_sync_two", REPO / "tools" / "sync_public.py")


class TestTwoPackagesAgree(unittest.TestCase):

    def test_the_real_tree_has_no_divergence(self):
        self.assertEqual(rel.сверить_пакеты(), [])

    def copy_tree(self) -> Path:
        d = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(d, ignore_errors=True))
        for part in (".claude-plugin", ".agents"):
            shutil.copytree(REPO / part, d / part)
        shutil.copytree(PKG, d / "plugins" / "superstack",
                        ignore=shutil.ignore_patterns("__pycache__"))
        return d

    def check(self, d: Path) -> list:
        with mock.patch.object(rel, "REPO", d), \
                mock.patch.object(rel, "ПАКЕТ", d / "plugins" / "superstack"):
            return rel.сверить_пакеты()

    def test_a_version_bumped_for_one_host_only_is_refused(self):
        d = self.copy_tree()
        f = d / "plugins" / "superstack" / "plugin.json"
        m = json.loads(f.read_text("utf-8"))
        m["version"] = "9.9.9"
        f.write_text(json.dumps(m), "utf-8")
        беды = self.check(d)
        self.assertTrue(any("version" in b for b in беды), беды)

    def test_codex_marketplace_pointing_elsewhere_is_refused(self):
        d = self.copy_tree()
        f = d / ".agents" / "plugins" / "marketplace.json"
        m = json.loads(f.read_text("utf-8"))
        m["plugins"][0]["source"]["path"] = "./plugins/other"
        f.write_text(json.dumps(m), "utf-8")
        self.assertTrue(any("маркетплейс Codex" in b for b in self.check(d)))

    def test_stale_codex_helpers_are_refused(self):
        d = self.copy_tree()
        f = d / "plugins" / "superstack" / "hosts" / "codex" / "agents" / "builder.toml"
        f.write_text(f.read_text("utf-8") + "\n# руками\n", "utf-8")
        self.assertTrue(any("помощники для Codex" in b for b in self.check(d)))

    def test_an_antigravity_package_with_another_version_is_refused(self):
        d = self.copy_tree()
        f = d / "plugins" / "superstack" / "tools" / "agy_package.py"
        текст = f.read_text("utf-8")
        self.assertIn('"version": версия(),', текст)
        f.write_text(текст.replace('"version": версия(),', '"version": "0.0.1",'), "utf-8")
        self.assertTrue(any("Antigravity" in b for b in self.check(d)), self.check(d))

    def test_plan_refuses_with_code_1(self):
        with mock.patch.object(rel, "проверить_запись", lambda *a, **k: None), \
                mock.patch.object(rel, "сверить_пакеты", lambda: ["version разошлось"]):
            код = rel.main(["plan", "9.9.9", "--public", tempfile.gettempdir()])
        self.assertEqual(код, 1)

    def test_go_refuses_before_bumping_anything(self):
        вызовы = []
        with mock.patch.object(rel, "проверить_запись", lambda *a, **k: None), \
                mock.patch.object(rel, "сверить_пакеты", lambda: ["version разошлось"]), \
                mock.patch.object(rel, "_sh", lambda *a, **k: вызовы.append(a) or (0, "")):
            with self.assertRaises(rel.Стоп) as c:
                rel.go("9.9.9", Path(tempfile.gettempdir()), "да", 1)
        self.assertEqual(c.exception.код, 1)
        self.assertEqual(вызовы, [])

    def test_version_bump_touches_both_manifests(self):
        имена = {p.relative_to(REPO).as_posix() for p in bump.manifests()}
        self.assertIn("plugins/superstack/plugin.json", имена)
        self.assertIn("plugins/superstack/.claude-plugin/plugin.json", имена)

    def test_codex_marketplace_ships_with_the_release(self):
        self.assertIn(".agents", sp.CARRY)


class TestTheInstallTextForCodex(unittest.TestCase):
    """Для человека — одна фраза агенту и одна фраза про доверие хукам."""

    @classmethod
    def setUpClass(cls):
        cls.t = (PKG / "hosts" / "codex" / "INSTALL.md").read_text("utf-8")

    def test_agent_phrase_names_the_real_marketplace(self):
        рынок = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text("utf-8"))
        self.assertIn("codex plugin marketplace add edvardgrishin27/superstack-plugin", self.t)
        self.assertEqual(рынок["name"], "superstack")

    def test_hook_trust_is_said_in_both_languages(self):
        self.assertIn("Settings > Hooks", self.t)
        self.assertIn("доверь хукам SUPERSTACK", self.t)
        self.assertIn("trust the SUPERSTACK hooks", self.t)

    def test_no_live_run_is_claimed_before_it_happened(self):
        self.assertIn("Живого прогона на Codex еще не было", self.t)


if __name__ == "__main__":
    unittest.main()
