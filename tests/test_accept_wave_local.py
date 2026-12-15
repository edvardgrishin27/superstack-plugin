#!/usr/bin/env python3
"""Приёмка волны с полной планкой долями на этой машине (`--local K`).

Зачем. Полная планка шла по одной поломке на одном ядре: волна 1 около 9
часов, волна 2 не уложилась в 12 и осталась без итога. Доли в копиях дерева
режут это в разы, но открывают три новых способа принять непринятое:
  · сведение долей закрывает одни мутации, остальные ворота могли не мериться;
  · дерево правили, пока шли часы долей;
  · копия унесла чужой замок и отказалась мерить.
Каждый закрыт тестом ниже, а тест закреплён поломкой в `tests/mutations.json`.

Все запуски подставные (`fixtures/accept/fake_run.py`): настоящие доли здесь
не идут, иначе тест ждал бы часы.
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402

TOOL = REPO / "tools" / "accept_wave.py"
FAKE = REPO / "tests" / "fixtures" / "accept" / "fake_run.py"

WAVES = {"W1.S1": {"mutations": ["a.one", "a.two"],
                   "tests": ["tests/test_accept_wave_local.py"]}}

#: Ворота быстрой планки (без мутаций и герметичности). Список здесь, а не из
#: планки: ожидаемое значение теста не берётся из проверяемого кода.
QUICK_GATES = ("проводка", "правила", "манифест", "план", "сверка", "вес")
ALL_GATES = ["набор", "герметичность", "мутации", *QUICK_GATES]


def fake(*args) -> str:
    return json.dumps([sys.executable, str(FAKE), *map(str, args)])


def load_tool():
    spec = importlib.util.spec_from_file_location("accept_wave_local_probe", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def green(*names):
    return [{"gate": n, "status": "pass", "detail": ""} for n in names]


class LocalVerdictTest(unittest.TestCase):
    """Вердикт по долям: взята, только когда зелёное ВСЁ."""

    def setUp(self):
        self.tool = load_tool()
        self.merge = {"status": "pass", "detail": "долей 2 из 2"}
        self.others = green(*[g for g in ALL_GATES if g != "мутации"])

    def verdict(self, others=None, merge="same", before="t", after="t",
                names=None):
        return self.tool.local_verdict(
            self.others if others is None else others,
            self.merge if merge == "same" else merge,
            ALL_GATES if names is None else names, before, after)

    def test_everything_green_is_taken(self):
        done, why = self.verdict()
        self.assertTrue(done, why)

    def test_a_gate_that_was_not_measured_is_not_taken(self):
        others = [g for g in self.others if g["gate"] != "герметичность"]
        done, why = self.verdict(others=others)
        self.assertFalse(done)
        self.assertIn("герметичность", why)

    def test_a_red_gate_is_not_taken_and_its_reason_is_named(self):
        others = [dict(g) for g in self.others]
        for g in others:
            if g["gate"] == "план":
                g.update(status="fail", detail="нет механизма X")
        done, why = self.verdict(others=others)
        self.assertFalse(done)
        self.assertIn("план", why)
        self.assertIn("нет механизма X", why)

    def test_unswept_shards_are_not_taken(self):
        for merge in (None, {"status": "fail", "detail": "долей не хватает"},
                      {"status": "unknown", "detail": "доля не прочитана"}):
            done, why = self.verdict(merge=merge)
            self.assertFalse(done, merge)

    def test_tree_edited_during_the_run_is_not_taken(self):
        done, why = self.verdict(before="a", after="b")
        self.assertFalse(done)
        self.assertIn("дерево", why)

    def test_empty_gate_list_is_not_taken(self):
        done, why = self.verdict(names=[])
        self.assertFalse(done)


class CopyTreeTest(unittest.TestCase):
    """Копия для доли не несёт чужого замка, итогов приёмки и истории."""

    def test_copy_drops_lock_results_and_git_dir(self):
        tool = load_tool()
        tmp = Path(tempfile.mkdtemp(prefix="accept-copy-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, True))
        src = tmp / "src"
        (src / "tools").mkdir(parents=True)
        (src / "tools" / "x.py").write_text("x = 1\n", "utf-8")
        (src / ".mutation-lock").write_text("123 планка\n", "utf-8")
        (src / ".gauntlet").mkdir()
        (src / ".gauntlet" / "accept-1.json").write_text("{}", "utf-8")
        (src / ".git").mkdir()
        (src / ".git" / "HEAD").write_text("ref\n", "utf-8")
        tool.ROOT = src
        dst = tmp / "dst"
        tool.copy_tree(dst)
        self.assertTrue((dst / "tools" / "x.py").is_file())
        self.assertFalse((dst / ".mutation-lock").exists(),
                         "копия унесла замок и откажется мерить")
        self.assertFalse((dst / ".gauntlet").exists())
        self.assertFalse((dst / ".git").exists())

    def test_copy_carries_the_mutation_map_the_fingerprint_ignores(self):
        tool = load_tool()
        tmp = Path(tempfile.mkdtemp(prefix="accept-copy-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, True))
        src = tmp / "src"
        (src / "data").mkdir(parents=True)
        (src / "data" / "mutation-map.json").write_text('{"mutations": {"a": 1}}', "utf-8")
        (src / "tools").mkdir()
        (src / "tools" / "x.py").write_text("x = 1\n", "utf-8")
        tool.ROOT = src
        before = tool.tree_fingerprint(src)
        (src / "data" / "mutation-map.json").write_text('{"mutations": {"a": 2}}', "utf-8")
        self.assertEqual(before, tool.tree_fingerprint(src),
                         "карта, которую пишет сама планка, сдвинула отпечаток")
        tool.copy_tree(tmp / "dst")
        self.assertEqual((tmp / "dst" / "data" / "mutation-map.json").read_text("utf-8"),
                         '{"mutations": {"a": 2}}',
                         "доля без карты гоняет весь набор на каждую поломку: часы вместо минут")

    def test_git_pointer_file_of_a_worktree_is_kept(self):
        tool = load_tool()
        tmp = Path(tempfile.mkdtemp(prefix="accept-copy-"))
        self.addCleanup(lambda: shutil.rmtree(tmp, True))
        src = tmp / "src"
        src.mkdir()
        (src / ".git").write_text("gitdir: /где-то\n", "utf-8")
        tool.ROOT = src
        tool.copy_tree(tmp / "dst")
        self.assertTrue((tmp / "dst" / ".git").is_file())


class LocalRunTest(unittest.TestCase):
    """`--local K`: фоновый прогон долями, журнал, ход и итог."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="accept-local-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, True))
        self.waves = self.tmp / "waves.json"
        self.waves.write_text(json.dumps(WAVES), "utf-8")
        self.dir = self.tmp / "gauntlet"
        self.env = {
            "SUPERSTACK_ACCEPT_WAVES": str(self.waves),
            "SUPERSTACK_ACCEPT_DIR": str(self.dir),
            "SUPERSTACK_ACCEPT_LOCK": str(self.tmp / "lock"),
            "SUPERSTACK" "_ACCEPT_CM" "D_PYTEST": fake("exit", 0),
            "SUPERSTACK_" "ACCEPT_CMD_" "MUTATIONS": fake(
                "gate", "мутации", "partial", 0, "auto"),
            "SUPERSTAC" "K_ACCEPT_" "CMD_QUICK": fake(
                "gate", "набор", "pass", 0, 0, *QUICK_GATES),
            "SUPERSTACK" "_ACCEPT_CM" "D_HERMETIC": fake(
                "gate", "герметичность", "pass", 0, 0),
            "SUPERSTAC" "K_ACCEPT_" "CMD_SHARD": fake("shard", "pass", 5, 10),
            "SUPERSTAC" "K_ACCEPT_" "CMD_MERGE": fake("merge", "pass"),
        }
        self.tool = load_tool()

    def run_tool(self, *args, **over):
        env = {**os.environ, **self.env, **over}
        return subprocess.run([sys.executable, str(TOOL), *args], env=env,
                              capture_output=True, text=True, timeout=120)

    def wait_record(self):
        rec = self.dir / "accept-1.json"
        for _ in range(300):
            if rec.is_file() and not (self.dir / "accept-1.running").is_file():
                return json.loads(rec.read_text("utf-8"))
            time.sleep(0.2)
        self.fail("фоновый прогон долями не оставил итог")

    def test_local_run_writes_a_log_and_the_next_call_accepts(self):
        r = self.run_tool("1", "--local", "2")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertTrue(r.stdout.startswith("Волна 1 ждёт полную планку"))
        rec = self.wait_record()
        self.assertTrue(rec["done"], rec)
        self.assertEqual((rec["source"], rec["shards"]), ("local", 2))
        log = (self.dir / "accept-1.log").read_text("utf-8")
        self.assertIn("запущено долей: 2", log,
                      "фоновый прогон снова молчит: журнал пуст")
        r = self.run_tool("1")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.strip(), "Волна 1 принята")

    def test_red_hermetic_gate_in_a_local_run_is_not_accepted(self):
        r = self.run_tool("1", "--local", "2",
                          SUPERSTACK_ACCEPT_CMD_HERMETIC=fake(
                              "gate", "герметичность", "fail", 0, 0))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        rec = self.wait_record()
        self.assertFalse(rec["done"], rec)
        r = self.run_tool("1")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("герметичность", r.stdout)

    def test_waiting_line_names_the_progress_of_the_shards(self):
        shards = self.dir / "accept-1-доли"
        shards.mkdir(parents=True)
        for i, (st, ex) in enumerate((("partial", 4), ("running", 3)), 1):
            (shards / f"доля-{i:02d}.json").write_text(json.dumps(
                {"gate": "мутации", "status": st, "executed": ex,
                 "registry_total": 10, "shard": {"index": i, "of": 2}}),
                "utf-8")
        # Свой номер процесса: «прогон идёт» без настоящего прогона.
        (self.dir / "accept-1.running").write_text(f"{os.getpid()} 0\n", "utf-8")
        r = self.run_tool("1")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("долей готово 1 из 2", r.stdout)
        self.assertIn("поломок проверено 7 из 10", r.stdout)

    def test_unknown_quick_gate_names_its_reason(self):
        self.dir.mkdir(parents=True)
        r = self.run_tool("1", SUPERSTACK_ACCEPT_CMD_QUICK=fake(
            "gate", "набор", "unknown", 0, 0))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("подставные ворота", r.stdout,
                      "причина unknown снова спрятана")

    def test_unknown_mutation_sample_names_its_reason(self):
        r = self.run_tool("1", SUPERSTACK_ACCEPT_CMD_MUTATIONS=fake(
            "gate", "мутации", "unknown", 0, 0))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("подставные ворота", r.stdout)

    def test_local_sample_in_copies_still_rejects_a_survived_mutation(self):
        r = self.run_tool("1", "--local", "2",
                          SUPERSTACK_ACCEPT_CMD_MUTATIONS=fake(
                              "gate", "мутации", "partial", 1, "auto"))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("полом", r.stdout)

    def test_local_sample_in_copies_counts_every_named_mutation(self):
        # Кусок отчитался, не проверив своё (выполнено 0 из 1): выборка не
        # поймана, хотя ничего не выжило.
        r = self.run_tool("1", "--local", "2",
                          SUPERSTACK_ACCEPT_CMD_MUTATIONS=fake(
                              "gate", "мутации", "partial", 0, 0))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("выполнено поломок 0", r.stdout)

    def test_bad_local_calls_are_code_3(self):
        for args in (["1", "--local", "0"], ["1", "--local", "99"],
                     ["1", "--run-local"]):
            r = self.run_tool(*args)
            self.assertEqual(r.returncode, 3, (args, r.stdout, r.stderr))


if __name__ == "__main__":
    unittest.main()
