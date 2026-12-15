"""Волна 9: SUPERSTACK на Antigravity.

Все сверено с документацией Antigravity (data/hosts/antigravity.json, адрес и
дата в каждой строке). Пакет строится из того же дерева (agy_package.py), его
хуки идут через мост (hooks/agy_bridge.py). Здесь пакет собирается во
временную папку и его хуки зовутся так, как их зовет Antigravity: командой из
hooks.json, из корня пакета, с JSON Antigravity на входе.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOLS = PKG / "tools"
sys.path.insert(0, str(TOOLS))


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


agy = _load("ss_agy_package", TOOLS / "agy_package.py")
bridge = _load("ss_agy_bridge", PKG / "hooks" / "agy_bridge.py")
import host  # noqa: E402

ВОЗМОЖНОСТИ = json.loads((PKG / "data" / "hosts" / "antigravity.json").read_text("utf-8"))
#: Ключи plugin.json, которые знает схема Antigravity (additionalProperties: false).
КЛЮЧИ = {"$schema", "name", "displayName", "description", "version", "logo", "author",
         "suggestedPrompts", "homepage", "license", "keywords", "skills", "disabled",
         "repository", "extensions"}


class TestTheCapabilityFile(unittest.TestCase):

    def test_every_row_has_source_date_and_status(self):
        for c in ВОЗМОЖНОСТИ["capabilities"]:
            self.assertTrue(c["source"].startswith("https://antigravity.google/docs/"), c["id"])
            self.assertEqual(c["date"], "2026-12-05")
            self.assertIn(c["status"], ("проверено", "не проверено", "расходится"))

    def test_the_rows_the_wave_relies_on_are_there(self):
        ids = {c["id"] for c in ВОЗМОЖНОСТИ["capabilities"]}
        for нужно in ("hook-events", "hook-input", "stop-guard", "hook-fail-open",
                      "hook-cwd", "plugin-manifest", "plugin-install", "subagent-model"):
            self.assertIn(нужно, ids)


class TestTheHostLayer(unittest.TestCase):

    def test_antigravity_is_named_only_explicitly(self):
        self.assertEqual(host.хост({"SUPERSTACK_HOST": "antigravity"}), host.ANTIGRAVITY)
        self.assertEqual(host.хост({}), host.CLAUDE)

    def test_data_and_journals_on_antigravity(self):
        with mock.patch.dict(os.environ, {"SUPERSTACK_HOST": "antigravity"}):
            self.assertEqual(host.данные(), Path.home() / ".gemini" / "superstack")
            self.assertIsNone(host.журналы("x"))
            self.assertTrue(host.сторож_хода())

    def test_tier_is_unknown_on_antigravity(self):
        mr = _load("ss_mr_agy", TOOLS / "model_route.py")
        d = mr.доставка("2.1.200", True, {"SUPERSTACK_HOST": "antigravity"})
        self.assertEqual(d["состояние"], mr.НЕИЗВЕСТНО)
        self.assertIn("Antigravity", d["почему"])

    def test_platform_check_names_what_differs(self):
        env = {**os.environ, "SUPERSTACK_HOST": "antigravity", "SUPERSTACK_IGNORE_PAUSE": "1"}
        p = subprocess.run([sys.executable, str(TOOLS / "platform_check.py")],
                           capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(p.returncode, 2)
        for имя in ("сжатие разговора", "сбой проверки в конце хода", "модель помощника по тиру"):
            self.assertIn(имя, p.stderr)


class Пакет(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.база = Path(self.tmp.name).resolve()
        self.пакет = self.база / "plugins" / "superstack"
        agy.собрать(self.пакет)


class TestThePackage(Пакет):

    def test_manifest_fits_the_antigravity_schema(self):
        m = json.loads((self.пакет / "plugin.json").read_text("utf-8"))
        self.assertLessEqual(set(m), КЛЮЧИ)
        self.assertRegex(m["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
        self.assertEqual(m["version"], agy.версия())

    def test_hooks_json_has_the_antigravity_shape(self):
        h = json.loads((self.пакет / "hooks.json").read_text("utf-8"))
        события = set()
        for имя, группа in h.items():
            self.assertTrue(группа["enabled"])
            for событие, обработчики in группа.items():
                if событие == "enabled":
                    continue
                события.add(событие)
                for о in обработчики:   # не инструментальные события: плоский список
                    self.assertEqual(о["type"], "command")
                    self.assertIn("SUPERSTACK_HOST=antigravity python3 ./hooks/agy_bridge.py", о["command"])
        self.assertEqual(события, {"SessionStart", "PreInvocation", "Stop"})

    def test_helpers_use_antigravity_fields(self):
        for md in (self.пакет / "agents").glob("*.md"):
            верх = md.read_text("utf-8").split("\n---\n", 1)[0]
            self.assertIn("\nmodel: inherit", верх, md.name)
            self.assertNotRegex(верх, r"\ntools:", md.name)
            json.loads(re.search(r"\ndescription: (.*)", верх).group(1))
        self.assertEqual({p.name for p in (self.пакет / "agents").glob("*.md")},
                         {p.name for p in (PKG / "agents").glob("*.md")})

    def test_skills_carry_the_real_path_and_the_host(self):
        текст = "".join(p.read_text("utf-8") for p in (self.пакет / "skills").rglob("*.md"))
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", текст)
        self.assertIn(f'SUPERSTACK_HOST=antigravity python3 "{self.пакет}/tools/', текст)
        for p in (self.пакет / "skills").glob("*/SKILL.md"):
            self.assertLess(p.stat().st_size, 24000, f"{p}: больше предзагрузки Antigravity")

    def test_check_catches_a_hand_edit_and_passes_a_fresh_build(self):
        self.assertEqual(agy.разошлось(self.пакет), [])
        f = self.пакет / "skills" / "go" / "SKILL.md"
        f.write_text(f.read_text("utf-8") + "\nруками\n", "utf-8")
        self.assertEqual(agy.разошлось(self.пакет), ["skills/go/SKILL.md"])

    def test_build_refuses_to_overwrite_the_source(self):
        # Проверяется на КОПИИ плагина, а не на настоящем: сломанная защита в
        # проверке поломок не должна стереть исходник (так однажды и случилось).
        копия = self.база / "копия" / "superstack"
        shutil.copytree(PKG, копия, ignore=shutil.ignore_patterns("__pycache__"))
        for куда in (копия, копия.parent, копия / "tools"):
            p = subprocess.run([sys.executable, str(копия / "tools" / "agy_package.py"), "build",
                                str(куда)], capture_output=True, text=True, timeout=60,
                               env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"})
            self.assertEqual(p.returncode, 3, f"{куда}: {p.stdout}{p.stderr}")
            self.assertTrue((копия / ".claude-plugin" / "plugin.json").is_file(), куда)


class TestTheHooksRunAsAntigravityRunsThem(Пакет):
    """Команда из hooks.json, из корня пакета, JSON Antigravity на входе."""

    def setUp(self):
        super().setUp()
        self.дом = self.база / "home"
        self.данные = self.дом / ".gemini" / "superstack"
        self.сайт = self.база / "site"
        (self.сайт / "tests").mkdir(parents=True)
        (self.сайт / ".superstack").mkdir()
        self.данные.mkdir(parents=True)
        (self.сайт / "tests" / "test_x.py").write_text("def test_x():\n    assert False\n", "utf-8")
        (self.данные / "projects").write_text(f"{self.сайт}\n", "utf-8")
        h = json.loads((self.пакет / "hooks.json").read_text("utf-8"))
        self.команды = {с: о[0]["command"] for г in h.values()
                        for с, о in г.items() if с != "enabled"}

    def событие(self, событие: str, **поля):
        вход = {"conversationId": "c1", "workspacePaths": [str(self.сайт)], "transcriptPath": "",
                "artifactDirectoryPath": "", "modelName": "pro", "lastUserInput": "готово?",
                "hookEventName": событие, "cwd": str(self.сайт), **поля}
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("SUPERSTACK_", "CLAUDE", "PLUGIN_"))}
        env["HOME"] = str(self.дом)
        p = subprocess.run(self.команды[событие], shell=True, cwd=str(self.пакет), env=env,
                           input=json.dumps(вход), capture_output=True, text=True, timeout=200)
        self.assertEqual(p.returncode, 0, p.stderr[-300:])
        return json.loads(p.stdout)

    def test_red_project_keeps_the_agent_working(self):
        ответ = self.событие("Stop", executionNum=1, terminationReason="NO_TOOL_CALL",
                         fullyIdle=True, continuationActive=False)
        self.assertEqual(ответ.get("decision"), "continue", ответ)
        self.assertTrue(ответ.get("reason"))

    def test_project_where_superstack_was_not_called_is_left_alone(self):
        (self.данные / "projects").write_text("", "utf-8")
        ответ = self.событие("Stop", executionNum=1, terminationReason="NO_TOOL_CALL",
                         fullyIdle=True, continuationActive=False)
        self.assertNotEqual(ответ.get("decision"), "continue")

    def test_the_human_words_are_written_once(self):
        self.событие("PreInvocation", invocationNum=1, initialNumSteps=0, lastUserInput="да, план годится")
        self.событие("PreInvocation", invocationNum=2, initialNumSteps=3, lastUserInput="да, план годится")
        журналы = list((self.данные / "said").glob("*.jsonl"))
        self.assertEqual(len(журналы), 1)
        записи = [json.loads(s) for s in журналы[0].read_text("utf-8").splitlines()]
        self.assertEqual([з["text"] for з in записи], ["да, план годится"])

    def test_the_same_words_after_the_turn_ended_are_a_new_reply(self):
        # «да» на первый план, ход отпущен, «да» на второй план — две записи.
        (self.данные / "projects").write_text(f"{self.сайт}\n", "utf-8")
        self.событие("PreInvocation", invocationNum=1, initialNumSteps=0, lastUserInput="да")
        (self.сайт / "tests" / "test_x.py").write_text("def test_x():\n    assert True\n", "utf-8")
        отпуск = self.событие("Stop", executionNum=1, terminationReason="NO_TOOL_CALL",
                              fullyIdle=True, continuationActive=False)
        self.assertNotEqual(отпуск.get("decision"), "continue", отпуск)
        self.событие("PreInvocation", invocationNum=1, initialNumSteps=9, lastUserInput="да")
        журнал = next((self.данные / "said").glob("*.jsonl"))
        self.assertEqual([json.loads(s)["text"] for s in журнал.read_text("utf-8").splitlines()],
                         ["да", "да"])

    def test_session_start_answers_with_inject_steps_or_nothing(self):
        ответ = self.событие("SessionStart")
        if ответ:
            шаг = ответ["injectSteps"][0]["systemMessage"]
            self.assertTrue(шаг["systemMessage"])


class TestTheBridgeNeverFailsOpenOnStop(unittest.TestCase):
    """Antigravity пропускает упавший хук: мост обязан ответить сам."""

    def вызвать(self, вход: dict, сломать: bool = True) -> dict:
        p = subprocess.run([sys.executable, "-c",
                            "import sys,runpy;sys.argv=['agy_bridge.py','Stop'];"
                            "import importlib.util as u;"
                            f"s=u.spec_from_file_location('b',{str(PKG / 'hooks' / 'agy_bridge.py')!r});"
                            "m=u.module_from_spec(s);s.loader.exec_module(m);"
                            + ("m.ХУКИ['Stop']='нет-такого.py';" if сломать else "")
                            + "sys.exit(m.main())"],
                           input=json.dumps(вход), capture_output=True, text=True, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr[-300:])
        return json.loads(p.stdout)

    def test_a_crashed_check_holds_the_turn_and_says_why(self):
        ответ = self.вызвать({"conversationId": "c", "cwd": "/", "continuationActive": False})
        self.assertEqual(ответ["decision"], "continue")
        self.assertIn("не запустилась", ответ["reason"])

    def test_the_second_crash_lets_go_instead_of_looping(self):
        self.assertEqual(self.вызвать({"cwd": "/", "continuationActive": True}), {})

    def test_only_the_json_block_becomes_continue(self):
        # Код 2 — еще и код упавшего Python («нет файла»): держать ход по нему
        # значило бы зациклиться на сбое. Наши хуки держат ход только JSON.
        self.assertEqual(bridge.ответ_stop(0, '{"decision": "block", "reason": "красное"}', ""),
                         {"decision": "continue", "reason": "красное"})
        self.assertEqual(bridge.ответ_stop(0, '{"systemMessage": "x"}', ""), {})
        with self.assertRaises(RuntimeError):
            bridge.ответ_stop(2, "", "can't open file")

    def test_context_becomes_an_injected_system_step(self):
        out = json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                 "additionalContext": "привет"}})
        self.assertEqual(bridge.ответ_session(out),
                         {"injectSteps": [{"systemMessage": {"systemMessage": "привет"}}]})


class TestTheInstallTextForAntigravity(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.t = (PKG / "hosts" / "antigravity" / "INSTALL.md").read_text("utf-8")

    def test_it_builds_into_the_folder_antigravity_reads(self):
        self.assertIn("agy_package.py build ~/.gemini/config/plugins/superstack", self.t)
        self.assertIn("git clone https://github.com/edvardgrishin27/superstack-plugin", self.t)

    def test_no_live_run_is_claimed_before_it_happened(self):
        self.assertIn("Живого прогона в Antigravity еще не\nбыло", self.t)


if __name__ == "__main__":
    unittest.main()
