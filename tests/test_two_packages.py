"""W8.S5: два пакета из одного дерева. Разошлись — выпуска нет, код 1."""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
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
        f = d / "plugins" / "superstack" / ".codex-plugin" / "plugin.json"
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
        self.assertIn("plugins/superstack/.codex-plugin/plugin.json", имена)
        self.assertIn("plugins/superstack/.claude-plugin/plugin.json", имена)

    def test_codex_marketplace_ships_with_the_release(self):
        self.assertIn(".agents", sp.CARRY)


class TestCodexLoadsTheHooks(unittest.TestCase):
    """16.12.2026: с переносимым plugin.json в корне Codex не видел ни одного
    хука и молчал об этом. Без хуков модель прошла мимо отказа «нет твоего да»."""

    def test_no_portable_manifest_hides_the_hooks(self):
        self.assertFalse((PKG / "plugin.json").exists(),
                         "корневой plugin.json отключает хуки на Codex 0.174 и 0.178")

    def test_the_codex_manifest_names_the_real_hooks_file(self):
        м = json.loads((PKG / ".codex-plugin" / "plugin.json").read_text("utf-8"))
        self.assertEqual(м["hooks"], "./hooks/hooks.json")
        self.assertTrue((PKG / м["hooks"]).is_file())
        self.assertTrue((PKG / м["skills"]).is_dir())

    def test_a_returned_root_manifest_stops_the_release(self):
        d = TestTwoPackagesAgree.copy_tree(self)
        (d / "plugins" / "superstack" / "plugin.json").write_text("{}", "utf-8")
        беды = TestTwoPackagesAgree.check(self, d)
        self.assertTrue(any("хуки" in b for b in беды), беды)

    @unittest.skipUnless(shutil.which("codex"), "codex не установлен: живой список хуков не проверить")
    def test_the_real_codex_lists_every_hook(self):
        d = self.copy_tree_for_codex()
        дом = d / "codex-home"
        дом.mkdir()
        env = {**os.environ, "CODEX_HOME": str(дом)}
        for args in (["marketplace", "add", str(d)], ["add", "superstack@superstack"]):
            r = subprocess.run(["codex", "plugin", *args], env=env, capture_output=True,
                               text=True, timeout=120)
            self.assertEqual(r.returncode, 0, r.stderr[-300:])
        запросы = [
            {"id": 1, "method": "initialize", "params": {"clientInfo": {
                "name": "superstack-test", "title": "t", "version": "0"}}},
            {"method": "initialized"},
            {"id": 2, "method": "hooks/list", "params": {"cwds": [str(d)]}}]
        p = subprocess.Popen(["codex", "app-server"], env=env, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        сторож = threading.Timer(60, p.kill)
        сторож.start()
        try:
            for з in запросы:
                p.stdin.write(json.dumps(з) + "\n")
            p.stdin.flush()
            ответ = next((o for o in map(json.loads, p.stdout) if o.get("id") == 2), {})
        finally:
            сторож.cancel()
            p.kill()
            p.communicate()
        видит = [h["eventName"] for x in ответ["result"]["data"] for h in x["hooks"]
                 if h.get("pluginId") == "superstack@superstack"]
        объявлено = json.loads((PKG / "hooks" / "hooks.json").read_text("utf-8"))["hooks"]
        self.assertEqual(len(видит), sum(len(г["hooks"]) for гг in объявлено.values() for г in гг))

    def copy_tree_for_codex(self) -> Path:
        return TestTwoPackagesAgree.copy_tree(self)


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

    def test_the_live_run_is_told_with_what_it_did_not_show(self):
        self.assertIn("16 декабря 2026 года живой прогон", self.t)
        self.assertIn("«Сделано не всё»", self.t)
        self.assertIn("not all done", self.t)


if __name__ == "__main__":
    unittest.main()
