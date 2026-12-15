"""Витрина на четырех языках: русская, английская, китайская, испанская.

Русская README.md главная, английская полная, китайская и испанская короче:
продукт, схема, установка, команды, сравнение, границы. Своих чисел в тексте
у этих двух нет, числа стоят только в значках шапки, и значки переписывает
та же выкладка, что и у первых двух.

Переключатель языка стоит первой строкой в каждой. Ссылка на файл, которого
нет, на GitHub выглядит рабочей и ведет на 404. Витрина, которую выкладка не
переносит или не обновляет, уверенно показывает числа прошлого релиза.
"""
from __future__ import annotations

import importlib.util
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import REPO  # noqa: E402

ВИТРИНЫ = ("README.md", "README.en.md", "README.zh.md", "README.es.md")
НОВЫЕ = ("README.zh.md", "README.es.md")
КОЛОНКИ = ("SUPERSTACK", "Superpowers", "Skills Matt Pocock", "Spec Kit")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


sp = _load("ss_sync_langs", REPO / "tools" / "sync_public.py")


def текст(имя: str) -> str:
    return (REPO / имя).read_text("utf-8")


class TestEveryShowcaseLeadsToTheOtherThree(unittest.TestCase):

    def test_all_four_files_exist(self):
        for имя in ВИТРИНЫ:
            self.assertTrue((REPO / имя).is_file(), f"{имя} нет в дереве")

    def test_first_line_links_every_other_language(self):
        for имя in ВИТРИНЫ:
            первая = текст(имя).splitlines()[0]
            for другая in ВИТРИНЫ:
                if другая == имя:
                    continue
                self.assertIn(f"]({другая})", первая,
                              f"{имя}: первая строка не ведет в {другая}")


class TestTheShortShowcasesKeepTheSamePromises(unittest.TestCase):

    def test_no_other_agent_is_offered_for_the_install(self):
        """Cursor не предлагается нигде. Codex назван только вместе со своей
        установкой: у него теперь свой пакет и свои команды, общий текст
        установки (`claude plugin …`) ему не подходит."""
        for имя in НОВЫЕ:
            self.assertNotIn("Cursor", текст(имя),
                             f"{имя} зовет ставить плагин в Cursor")
            if "Codex" in текст(имя):
                self.assertIn("plugins/superstack/hosts/codex/INSTALL.md",
                              текст(имя),
                              f"{имя} называет Codex без ссылки на его установку")

    def test_install_commands_match_the_main_showcase(self):
        команды = re.findall(r"^CLAUDECODE= claude plugin .+$", текст("README.md"), re.M)
        self.assertEqual(len(команды), 3)
        for имя in НОВЫЕ:
            for команда in команды:
                self.assertIn(команда, текст(имя),
                              f"{имя}: команда установки разошлась с главной")

    def test_every_showcase_compares_against_all_four_sets(self):
        for имя in ВИТРИНЫ:
            шапки = [s for s in re.findall(r"^\|[^\n]*\|$", текст(имя), re.M)
                     if "SUPERSTACK" in s]
            self.assertTrue(шапки, f"{имя}: таблицы сравнения нет")
            for колонка in КОЛОНКИ:
                self.assertIn(колонка, шапки[0],
                              f"{имя}: в сравнении нет колонки {колонка}")

    def test_short_showcases_type_no_count_of_our_own(self):
        """Числа о себе в китайском и испанском тексте выкладка не перепишет,
        поэтому вне значков их там нет. Число из значка, встреченное в тексте,
        набрано руками и устареет с первым релизом."""
        for имя in НОВЫЕ:
            t = текст(имя)
            значки = re.findall(r"badge/(?:tests|mutations)-(\d+)-", t)
            self.assertEqual(len(значки), 2, f"{имя}: нет значков тестов и мутаций")
            без_значков = re.sub(r"https://img\.shields\.io/\S+", "", t)
            for число in значки:
                self.assertNotRegex(без_значков, rf"(?<!\d){число}(?!\d)",
                                    f"{имя}: число {число} набрано руками")


class TestTheReleaseServesAllFour(unittest.TestCase):

    def test_all_four_are_carried_and_refreshed(self):
        for имя in ВИТРИНЫ:
            self.assertIn(имя, sp.CARRY, f"{имя} не уезжает в публичное дерево")
            self.assertIn(имя, sp.ВИТРИНЫ, f"{имя} выкладка не обновляет")
            self.assertIn(имя, sp.ЯЗЫК_ВИТРИНЫ, f"у {имя} не задан язык")

    def test_the_real_showcases_pass_a_release_and_get_fresh_badges(self):
        pub = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: shutil.rmtree(pub, ignore_errors=True))
        for имя in ВИТРИНЫ:
            shutil.copy(REPO / имя, pub / имя)
        числа = {"mutations": 777, "executed": 777, "caught": 777,
                 "mechanisms": 555, "modules": 91, "gates_green": 9,
                 "gates_total": 9, "date": "2026-12-05", "tree": "b" * 64}
        self.assertTrue(sp.refresh_readme(pub, числа, 3333),
                        "настоящие витрины не прошли выкладку")
        версия = sp.версия_пакета()
        for имя in ВИТРИНЫ:
            t = (pub / имя).read_text("utf-8")
            self.assertIn("badge/tests-3333-", t, f"{имя}: значок тестов старый")
            self.assertIn("badge/mutations-777-", t, f"{имя}: значок мутаций старый")
            self.assertIn(f"badge/version-{версия}-", t, f"{имя}: версия старая")


if __name__ == "__main__":
    unittest.main()


class TestEveryShowcaseShowsTheRealPanel(unittest.TestCase):
    """Галерея настоящей панели в каждой витрине: темная и светлая тема.

    Как у соседнего автопилота (dash-*.png), только в двух темах: GitHub
    подставляет снимок под тему читателя. Китайская и испанская витрины берут
    английские снимки: панель говорит по-русски и по-английски.
    """
    КАДРЫ = ("now", "waiting", "done", "words")
    ЯЗЫК = {"README.md": "ru", "README.en.md": "en", "README.zh.md": "en", "README.es.md": "en"}

    def test_every_frame_in_both_themes_is_shown_and_exists(self):
        корень = Path(__file__).resolve().parent.parent
        for имя, язык in self.ЯЗЫК.items():
            текст = (корень / имя).read_text("utf-8")
            for кадр in self.КАДРЫ:
                for тема in ("dark", "light"):
                    путь = f"assets/dash-{кадр}-{язык}-{тема}.jpg"
                    self.assertIn(путь, текст, f"{имя}: в галерее нет {путь}")
                    self.assertTrue((корень / путь).is_file(), f"{путь}: файла нет")
            self.assertIn('media="(prefers-color-scheme: dark)" srcset="assets/dash-now', текст)

    def test_the_old_single_screenshot_is_gone(self):
        корень = Path(__file__).resolve().parent.parent
        for имя in self.ЯЗЫК:
            текст = (корень / имя).read_text("utf-8")
            self.assertNotIn("assets/panel-ru.jpg", текст)
            self.assertNotIn("assets/panel-en.jpg", текст)
