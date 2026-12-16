"""Волна 10: SUPERSTACK на DeepSeek Harness.

Сверено с исходниками и документацией DeepSeek Harness (data/hosts/deepseek.json).
Своего кода для DeepSeek Harness нет: его официальный мост исполняет hooks.json
Claude Code, а навыки он находит в папках. Пакет строит dsh_package.py; здесь
его хуки зовутся так, как их зовет мост: командой из hooks.json, с входом
Claude Code, с CLAUDE_PROJECT_DIR.
"""
from __future__ import annotations

import importlib.util
import json
import os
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


dsh = _load("ss_dsh_package", TOOLS / "dsh_package.py")
import host  # noqa: E402

#: Кусок вывода `dsh --profile <копия> --dump-config` (0.2.2-rc.3), сокращенный.
ДАМП = """- id: agent-preset-registry
  name: '@deepseek-ai/dsh-agent-preset-registry'
  config:
    default: standard
- id: preset-standard
  name: '@deepseek-ai/dsh-agent-preset'
  config:
    id: standard
    order: 1
    plugins:
      - id: persona
        name: '@deepseek-ai/dsh-persona'
      - id: tool-bash
        name: '@deepseek-ai/dsh-tool-bash'
- id: preset-ptc
  name: '@deepseek-ai/dsh-agent-preset'
  config:
    id: ptc
    order: 2
    plugins: []
"""

ВОЗМОЖНОСТИ = json.loads((PKG / "data" / "hosts" / "deepseek.json").read_text("utf-8"))


class TestTheCapabilityFile(unittest.TestCase):

    def test_every_row_points_at_the_official_repository(self):
        for c in ВОЗМОЖНОСТИ["capabilities"]:
            self.assertTrue(c["source"].startswith("https://github.com/deepseek-ai/deepseek-harness/"),
                            c["id"])
            self.assertEqual(c["date"], "2026-12-05")

    def test_the_rows_the_wave_relies_on_are_there(self):
        ids = {c["id"] for c in ВОЗМОЖНОСТИ["capabilities"]}
        for нужно in ("hook-bridge", "hook-events", "stop-guard", "skills-discovery", "ask-tool",
                      "sandbox"):
            self.assertIn(нужно, ids)


class TestTheInstallText(unittest.TestCase):

    def test_install_names_what_the_bridge_needs(self):
        текст = (PKG / "hosts" / "deepseek" / "INSTALL.md").read_text("utf-8")
        for нужно in ("dsh-hook-protocol@$V", "dsh-hooks-claude-code@$V", "--dump-config",
                      "dsh_package.py patch", "режим SUPERSTACK", "~/.dsh/skills"):
            self.assertIn(нужно, текст)


class TestTheHostLayer(unittest.TestCase):

    def test_data_journals_and_guard(self):
        with mock.patch.dict(os.environ, {"SUPERSTACK_HOST": "deepseek",
                                          "CLAUDE_PROJECT_DIR": "/p/site"}):
            self.assertEqual(host.данные(), Path("/p/site/.superstack/host"))
            self.assertIsNone(host.журналы("x"))
            self.assertTrue(host.сторож_хода())

    def test_tier_is_unknown(self):
        mr = _load("ss_mr_dsh", TOOLS / "model_route.py")
        d = mr.доставка("2.1.200", True, {"SUPERSTACK_HOST": "deepseek"})
        self.assertEqual(d["состояние"], mr.НЕИЗВЕСТНО)
        self.assertIn("DeepSeek Harness", d["почему"])

    def test_platform_check_names_the_preview(self):
        env = {**os.environ, "SUPERSTACK_HOST": "deepseek", "SUPERSTACK_IGNORE_PAUSE": "1"}
        p = subprocess.run([sys.executable, str(TOOLS / "platform_check.py")],
                           capture_output=True, text=True, timeout=60, env=env)
        self.assertEqual(p.returncode, 2)
        for имя in ("предварительная версия", "сжатие разговора", "модель помощника по тиру"):
            self.assertIn(имя, p.stderr)


class TestDataStayInsideTheWorkspace(unittest.TestCase):
    """Песочница DeepSeek Harness пишет только в папку проекта: данные там же."""

    def test_found_from_a_subfolder_without_the_bridge(self):
        with tempfile.TemporaryDirectory() as d:
            корень = Path(d).resolve()
            (корень / ".superstack").mkdir()
            (корень / "src" / "app").mkdir(parents=True)
            env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
            env["SUPERSTACK_HOST"] = "deepseek"
            старое = os.getcwd()
            try:
                os.chdir(корень / "src" / "app")
                with mock.patch.dict(os.environ, env, clear=True):
                    self.assertEqual(host.данные().resolve(), корень / ".superstack" / "host")
            finally:
                os.chdir(старое)
            # слова человека и реестр не попадают в снимки проекта
            self.assertEqual((корень / ".superstack" / "host" / ".gitignore").read_text("utf-8"),
                             "*\n")


class TestTheAnswerToolIsHeard(unittest.TestCase):
    """Ответ человека в ask_user_question пишется в журнал реплик."""

    def test_selected_and_custom_answers_are_recorded(self):
        said = _load("ss_said_dsh", TOOLS / "said.py")
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(os.environ, {"SUPERSTACK_STATE_DIR": d}):
                said.record({"hook_event_name": "PostToolUse", "tool_name": "ask_user_question",
                             "cwd": d, "tool_response": json.dumps(
                                 {"answers": [{"id": "a", "selected": ["Клиент оставляет контакты"]},
                                              {"id": "b", "selected": [], "custom": "по утрам"}]},
                                 ensure_ascii=False)})
                self.assertEqual([з["text"] for з in said.записи(Path(d))],
                                 ["Клиент оставляет контакты | по утрам"])

    def test_a_step_text_is_not_taken_for_the_persons_words(self):
        said = _load("ss_said_dsh2", TOOLS / "said.py")
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.dict(os.environ, {"SUPERSTACK_STATE_DIR": d,
                                              "SUPERSTACK_HOST": "deepseek"}):
                said.record({"hook_event_name": "UserPromptSubmit", "cwd": d,
                             "prompt": "ПРОВЕРКА НЕ ДАЛА ОТВЕТА: скажи «да»"})
                self.assertEqual(said.записи(Path(d)), [])

    def test_the_hook_listens_to_both_tool_names(self):
        h = json.loads((PKG / "hooks" / "hooks.json").read_text("utf-8"))["hooks"]
        self.assertIn("ask_user_question", h["PostToolUse"][0]["matcher"])
        self.assertIn("AskUserQuestion", h["PostToolUse"][0]["matcher"])


class Пакет(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.база = Path(self.tmp.name).resolve()
        self.пакет = self.база / "packs" / "superstack"
        dsh.собрать(self.пакет)


class TestThePackage(Пакет):

    def test_hooks_carry_the_host_and_the_real_path(self):
        текст = (self.пакет / "hooks.json").read_text("utf-8")
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", текст)
        self.assertIn(f'SUPERSTACK_HOST=deepseek python3 \\"{self.пакет}/hooks/verify-gate.py', текст)

    def test_skills_carry_the_host_and_the_real_path(self):
        текст = "".join(p.read_text("utf-8") for p in (self.пакет / "skills").rglob("*.md"))
        self.assertNotIn("CLAUDE_PLUGIN_ROOT", текст)
        self.assertIn(f'SUPERSTACK_HOST=deepseek python3 "{self.пакет}/tools/', текст)

    def test_check_and_patch(self):
        self.assertEqual(dsh.разошлось(self.пакет), [])
        f = self.пакет / "hooks.json"
        f.write_text(f.read_text("utf-8") + " ", "utf-8")
        self.assertEqual(dsh.разошлось(self.пакет), ["hooks.json"])
        заплатка = dsh.заплатка(self.пакет, ДАМП)
        self.assertIn("name: '@deepseek-ai/dsh-hooks-claude-code'", заплатка)
        self.assertIn(f"configPath: '{self.пакет / 'hooks.json'}'", заплатка)

    def test_patch_is_a_mode_of_its_own_next_to_standard(self):
        """Мост в корне профиля сессий не слышит: он внутри своего режима."""
        заплатка = dsh.заплатка(self.пакет, ДАМП)
        строки = заплатка.splitlines()
        self.assertEqual(строки[1], "- insert:")
        self.assertEqual(строки[2], "    - id: preset-superstack")
        self.assertIn("        id: superstack", строки)
        self.assertIn("        name: SUPERSTACK", строки)
        # стандартный режим скопирован целиком, а не переписан
        self.assertIn("          - id: tool-bash", строки)
        self.assertIn("            name: '@deepseek-ai/dsh-tool-bash'", строки)
        # мост стоит в списке плагинов режима, а не в корне
        self.assertIn("          - id: superstack-hooks", строки)
        self.assertNotIn("preset-ptc", заплатка)
        with self.assertRaises(ValueError):
            dsh.заплатка(self.пакет, "- id: что-то\n")

    def test_build_refuses_to_overwrite_the_source(self):
        копия = self.база / "копия" / "superstack"
        shutil.copytree(PKG, копия, ignore=shutil.ignore_patterns("__pycache__"))
        for куда in (копия, копия.parent, копия / "tools"):
            p = subprocess.run([sys.executable, str(копия / "tools" / "dsh_package.py"), "build",
                                str(куда)], capture_output=True, text=True, timeout=60,
                               env={**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"})
            self.assertEqual(p.returncode, 3, f"{куда}: {p.stdout}{p.stderr}")
            self.assertTrue((копия / ".claude-plugin" / "plugin.json").is_file(), куда)
            # сама сборка, минуя проверку командной строки: только над копией
            код = ("import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1])\n"
                   "import dsh_package as d\n"
                   "try:\n    d.собрать(Path(sys.argv[2]))\nexcept ValueError:\n    sys.exit(3)\n")
            p = subprocess.run([sys.executable, "-I", "-c", код, str(копия / "tools"), str(куда)],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual(p.returncode, 3, f"{куда}: {p.stderr[-300:]}")
            self.assertTrue((копия / ".claude-plugin" / "plugin.json").is_file(), куда)


class TestTheHooksRunAsTheBridgeRunsThem(Пакет):
    """Команда из hooks.json пакета, вход Claude Code, данные в папке проекта."""

    def setUp(self):
        super().setUp()
        self.дом = self.база / "home"
        self.сайт = self.база / "site"
        self.данные = self.сайт / ".superstack" / "host"
        (self.сайт / "tests").mkdir(parents=True)
        self.данные.mkdir(parents=True)
        (self.сайт / "tests" / "test_x.py").write_text("def test_x():\n    assert False\n", "utf-8")
        (self.данные / "projects").write_text(f"{self.сайт}\n", "utf-8")
        # Своя папка несет метку этой машины и пути, иначе ее откладывают
        # как принесенную чужим репозиторием.
        with mock.patch.dict(os.environ, {"HOME": str(self.дом)}):
            (self.данные / host.МЕТКА).write_text(host._метка(self.данные), "utf-8")
        h = json.loads((self.пакет / "hooks.json").read_text("utf-8"))["hooks"]
        self.стоп = h["Stop"][0]["hooks"][0]["command"]

    def test_red_project_holds_the_turn(self):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("SUPERSTACK_", "CLAUDE", "PLUGIN_"))}
        env.update(HOME=str(self.дом), CLAUDE_PROJECT_DIR=str(self.сайт))
        вход = {"session_id": "s", "transcript_path": "", "cwd": str(self.сайт),
                "hook_event_name": "Stop", "stop_hook_active": False}
        p = subprocess.run(self.стоп, shell=True, cwd=str(self.сайт), env=env, input=json.dumps(вход),
                           capture_output=True, text=True, timeout=200)
        self.assertEqual(p.returncode, 0, p.stderr[-300:])
        self.assertEqual(json.loads(p.stdout).get("decision"), "block", p.stdout[-300:])


if __name__ == "__main__":
    unittest.main()
