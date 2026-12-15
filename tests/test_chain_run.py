#!/usr/bin/env python3
"""Сквозной прогон волны 1: настоящие инструменты подряд, без модели.

Это единственный тест цепочки. Тесты отдельных инструментов подкладывают
файлы руками и не видят, что один инструмент пишет запись под одним именем,
а другой читает под другим. Здесь цепочка идёт процессами: зелёная на целом
плагине и красная, с названной стадией, на плагине с разорванной стыковкой.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG, REPO  # noqa: E402

CHAIN = REPO / "tools" / "chain_run.py"


def run_chain(*args: str):
    return subprocess.run([sys.executable, str(CHAIN), *args],
                          capture_output=True, text=True, timeout=900)


class ChainTest(unittest.TestCase):
    def broken_copy(self, rel: str, old: str, new: str) -> Path:
        tmp = Path(tempfile.mkdtemp(prefix="chain-copy-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        copy = tmp / "superstack"
        shutil.copytree(PKG, copy, ignore=shutil.ignore_patterns("__pycache__"))
        f = copy / rel
        text = f.read_text("utf-8")
        self.assertEqual(text.count(old), 1, "якорь поломки пропал из файла")
        f.write_text(text.replace(old, new), "utf-8")
        return copy

    def test_whole_chain_is_green(self):
        r = run_chain()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("цепочка прошла", r.stdout)

    def test_whole_chain_is_green_in_a_codex_environment(self):
        # W8.S7: то же ядро в окружении Codex (PLUGIN_ROOT/PLUGIN_DATA, без
        # подмены каталога состояния). Не живой прогон на Codex — его нет.
        r = run_chain("--host", "codex")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("хост codex", r.stdout)

    def test_whole_chain_is_green_in_an_antigravity_environment(self):
        # Волна 9: хуки через мост пакета, данные там, где их найдет прослойка.
        r = run_chain("--host", "antigravity")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("хост antigravity", r.stdout)

    def test_codex_chain_catches_state_read_from_claude_home(self):
        copy = self.broken_copy(
            "tools/host.py",
            '        свой = os.environ.get("PLUGIN_DATA")',
            '        свой = None')
        r = run_chain("--plugin", str(copy), "--host", "codex")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия", r.stdout)

    def test_split_record_name_names_the_autonomy_stage(self):
        copy = self.broken_copy(
            "tools/verify.py", 'RECORD = ".superstack/verify-last.json"',
            'RECORD = ".superstack/verify-result.json"')
        r = run_chain("--plugin", str(copy))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия «автономия читает запись»", r.stdout)

    def test_report_trusting_claimed_names_the_report_stage(self):
        copy = self.broken_copy(
            "tools/report.py",
            '"проверено": [t for t in tasks if t.get("status") == PROVEN],',
            '"проверено": [t for t in tasks '
            'if t.get("status") in (PROVEN, CLAIMED)],')
        r = run_chain("--plugin", str(copy))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия «отчёт: слово только у доказанного»",
                      r.stdout)

    def test_wave2_chain_is_green_and_names_both_paths(self):
        r = run_chain()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("волна 2: зелёный путь до слова «Готово»»: ок", r.stdout)
        self.assertIn("волна 2: красный путь до слов «Сделано не всё»»: ок",
                      r.stdout)

    def test_split_blind_field_names_the_green_stage(self):
        copy = self.broken_copy(
            "tools/blind_answer.py", '"answer_sha": mf.sha(файл_ответа),',
            '"answer_digest": mf.sha(файл_ответа),')
        r = run_chain("--plugin", str(copy))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия «волна 2: зелёный путь", r.stdout)

    def test_split_result_name_names_the_green_stage(self):
        copy = self.broken_copy(
            "tools/close_run.py",
            "записать_json(run / derive_phase.ИТОГ, итог, indent=1)",
            'записать_json(run / "close-result.json", итог, indent=1)')
        r = run_chain("--plugin", str(copy))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия «волна 2:", r.stdout)

    def test_wave3_chain_is_green(self):
        r = run_chain()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for стадия in ("поднять и погасить", "снимки и вердикт по отрисованной странице",
                       "дизайн доезжает до строителя и перекраска",
                       "отчёт со снимками и без команды"):
            self.assertIn(f"волна 3: {стадия}»: ок", r.stdout)

    def test_split_screens_field_names_the_shots_stage(self):
        copy = self.broken_copy(
            "tools/shots.py", '    for e in data.get("screens") or []:',
            '    for e in data.get("screen_list") or []:')
        r = run_chain("--plugin", str(copy))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия «волна 3: снимки", r.stdout)

    def test_wave4_chain_is_green(self):
        r = run_chain()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for стадия in ("одна задача и программа для запуска", "старт волны и отказ без следов",
                       "сдача задачи своим прогоном", "тема и судья вида"):
            self.assertIn(f"волна 4: {стадия}»: ок", r.stdout)

    def test_wave5_chain_is_green(self):
        r = run_chain()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for стадия in ("починка называет поломку", "журнал реплик вне проекта и без ключей",
                       "передача ждёт «да» на план", "продолжение после сжатия и перерыва",
                       "красное принимается только его словами", "раунд интервью и одно «ок»"):
            self.assertIn(f"волна 5: {стадия}»: ок", r.stdout)

    def test_split_said_journal_names_the_journal_stage(self):
        # Хук пишет журнал по папке, откуда сказано, а сверка ищет по папке
        # прогона: тест хука и тест сверки по отдельности остаются зелёными.
        copy = self.broken_copy(
            "hooks/said-record.py", '        said.record({**событие, "cwd": str(корень)})',
            '        said.record(событие)')
        r = run_chain("--plugin", str(copy))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия «волна 5: журнал реплик", r.stdout)

    def test_split_resume_matcher_names_the_resume_stage(self):
        copy = self.broken_copy("hooks/hooks.json", '"matcher": "compact"',
                                '"matcher": "compaction"')
        r = run_chain("--plugin", str(copy))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия «волна 5: продолжение", r.stdout)

    def test_wave6_chain_is_green(self):
        r = run_chain()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for стадия in ("два шага в двух рабочих копиях", "поломки по карте",
                       "выпуск ждёт зелёной сборки"):
            self.assertIn(f"волна 6: {стадия}»: ок", r.stdout)
        self.assertIn("минуты поломок: целиком", r.stderr)

    def test_wave7_chain_is_green(self):
        r = run_chain()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for стадия in ("замер видит помощников, роли и цены", "бюджет, потолок и вопрос человеку"):
            self.assertIn(f"волна 7: {стадия}»: ок", r.stdout)

    def test_split_meta_name_names_the_measure_stage(self):
        # Подпись помощника ищется не под тем именем, под каким её кладёт хост:
        # тесты замера на своих фикстурах зелёные, роли в цепочке пропадают.
        copy = self.broken_copy(
            "tools/measure_run.py", '    meta = path.with_name(path.name[:-len(".jsonl")] + ".meta.json")',
            '    meta = path.with_name(path.name + ".meta.json")')
        r = run_chain("--plugin", str(copy))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("сорвалась стадия «волна 7: замер видит помощников", r.stdout)

    def test_bad_call_is_exit_3(self):
        self.assertEqual(run_chain("--nope").returncode, 3)
        self.assertEqual(run_chain("--plugin", "/нет/такой").returncode, 3)


if __name__ == "__main__":
    unittest.main()
