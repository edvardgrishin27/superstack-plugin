#!/usr/bin/env python3
"""Тесты слепой приёмки.

Механизм отвечает на вопрос, который не задаёт больше ни один гейт: сделали ли
ТО, о чём просили. Безупречно сделанное не то проходит все шесть ворот планки.

Главное свойство под проверкой — слепота обеспечивается ПАКЕТОМ, а не
инструкцией. Просьба «не подглядывай в спеку» механизмом не является:
подглядывание нечем проверить, а невключённое нечем прочитать.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402
import run_start_kit as kit  # noqa: E402
import blind_kit as bkit  # noqa: E402

TOOL = PKG / "tools" / "blind_accept.py"
ENV = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1"}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


ba = _load("ss_blind", TOOL)


def diff_for(*paths: str) -> str:
    """Правдоподобный diff по перечисленным файлам."""
    out = []
    for p in paths:
        out.append(f"diff --git a/{p} b/{p}\n--- a/{p}\n+++ b/{p}\n"
                   f"@@ -1 +1,2 @@\n+строка в {p}\n")
    return "".join(out)


def diff_with_body(path: str, body: str) -> str:
    """Diff одного файла с заданным телом строки — нужен там, где важен
    именно ПУТЬ файла (например, правило для .gitignore), а не только
    содержимое."""
    return (f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
            f"@@ -1 +1,2 @@\n+{body}\n")


def verdict_for(path: str, body: str) -> dict:
    """verdict() по одному файлу с заданными путём и телом."""
    return ba.verdict(ba.build_packet("хочу сайт", diff_with_body(path, body)))


class TestBlindnessIsEnforcedNotRequested(unittest.TestCase):
    """Судья не видит пересказ — потому что пересказа нет в пакете."""

    def test_spec_files_never_reach_the_judge(self):
        p = ba.build_packet("сделай вход по коду",
                            diff_for("src/login.py", ".claude/specs/login.md"))
        self.assertEqual(p["shown_files"], ["src/login.py"])
        self.assertNotIn("specs/login.md", p["changes"])

    def test_every_retelling_shape_is_recognised(self):
        for path in (".claude/specs/x.md", "PLAN.md", ".planning/roadmap.md",
                     "tasks/T-12.md", "SPEC.md", "REVIEW.md"):
            with self.subTest(path=path):
                self.assertTrue(ba.is_retelling(path), f"пересказ не опознан: {path}")

    def test_ordinary_code_is_not_mistaken_for_a_retelling(self):
        """Обратный контроль: вырезав лишнее, судья получил бы пустой пакет
        и вынес вердикт о работе, которой не видел."""
        for path in ("src/plan_view.py", "docs/README.md", "tests/test_spec.py",
                     "app/specs.ts"):
            with self.subTest(path=path):
                self.assertFalse(ba.is_retelling(path), f"код принят за пересказ: {path}")

    def test_hidden_files_are_named_not_silently_dropped(self):
        p = ba.build_packet("просьба", diff_for("src/a.py", "PLAN.md"))
        self.assertEqual([h["path"] for h in p["hidden_files"]], ["PLAN.md"])
        self.assertTrue(p["hidden_files"][0]["why"])


class TestOurOwnRetellingIsCutToo(unittest.TestCase):
    """Список ловил ЧУЖИЕ форматы пересказа и не ловил свой.

    `.planning/`, `PLAN.md`, тикеты — всё это чужие соглашения, и они были
    закрыты. А манифест требований, состояние плана, границы модулей и отчёты
    ревью лежат в `.superstack/`, все они являются пересказом просьбы, и ни
    один под прежние правила не подпадал. Судья получил бы прочтение брифа,
    сделанное тем же, кто писал код, и сверял бы пересказ с пересказом.
    """

    def test_the_run_directory_never_reaches_the_judge(self):
        for path in (".superstack/manifest.json", ".superstack/state.json",
                     ".superstack/interfaces.md", ".superstack/review-03.json",
                     ".superstack/premortem.json"):
            with self.subTest(path=path):
                self.assertTrue(ba.is_retelling(path), f"пересказ не опознан: {path}")

    def test_a_file_merely_mentioning_superstack_is_still_code(self):
        """Обратный контроль: вырезание идёт по каталогу, а не по слову."""
        self.assertFalse(ba.is_retelling("src/superstack_client.py"))


class TestLeaksInsideTheBodyAreCaught(unittest.TestCase):
    """Вырезание работает по путям; следы пересказа умеют приезжать ВНУТРИ
    файлов, которые пройти обязаны, — например, в комментарии к тесту.

    Свойство независимости, которое никто не проверяет, — это свойство
    независимости, которого нет: пока проверки не было, слепота держалась на
    полноте одного списка регулярок, а список молчит, когда в нём чего-то
    не хватает.
    """

    def _v(self, body: str) -> dict:
        d = (f"diff --git a/src/a.js b/src/a.js\n--- a/src/a.js\n+++ b/src/a.js\n"
             f"@@ -1 +1,2 @@\n+{body}\n")
        return ba.verdict(ba.build_packet("хочу сайт", d))

    def test_a_manifest_id_in_a_comment_is_a_leak(self):
        """Голая форма R03 сама по себе больше не протечка (см.
        TestManifestIdNeedsContext) — здесь рядом есть маркер «критерий
        приёмки», и это тот случай, который правило обязано ловить."""
        v = self._v("// критерий приёмки R03: форма отправляется")
        self.assertEqual(v["status"], "leaked", v)

    def test_a_path_to_the_run_directory_is_a_leak(self):
        v = self._v("const plan = require('../.superstack/state.json')")
        self.assertEqual(v["status"], "leaked", v)

    def test_a_phrase_pointing_at_the_retelling_is_a_leak(self):
        v = self._v("// по спецификации здесь должно быть 3 места")
        self.assertEqual(v["status"], "leaked", v)

    def test_clean_code_still_passes(self):
        """Обратный контроль: перестраховка сделала бы гейт непроходимым, и
        его начали бы обходить."""
        v = self._v("export const seatsLeft = (slot) => slot.seats - slot.taken")
        self.assertEqual(v["status"], "ready", v)

    def test_a_leak_is_a_failure_not_a_note(self):
        """Судья, увидевший пересказ, вынесет вердикт о совпадении пересказа
        с кодом — и вердикт будет выглядеть точно как настоящий."""
        self.assertEqual(ba.EXIT["leaked"], 1)


class TestManifestIdNeedsContext(unittest.TestCase):
    """Форма «буква R/G/A/D + две цифры» у идентификатора манифеста —
    ровно та же форма, что у кубика в настолке (D20), места в брони (A12),
    hex-цвета в CSS (#A00, #D12) или номера релиза (R02). Отличить их
    нечем, КРОМЕ контекста: протечка засчитывается только если рядом, в
    ТОЙ ЖЕ строке diff-а, действительно звучит пересказ — маркер-фраза или
    путь `.superstack`. Без этого сужения приложение с собственной
    буквенно-цифровой нотацией не собирает пакет ни разу.
    """

    def test_a_css_hex_color_is_not_a_leak(self):
        v = verdict_for("src/theme.css",
                        ".badge-warning { color: #A00; } .badge-info { color: #D12; }")
        self.assertEqual(v["status"], "ready", v)

    def test_a_dice_notation_is_not_a_leak(self):
        v = verdict_for("src/dice.js", "const roll = () => rollDie('D20');")
        self.assertEqual(v["status"], "ready", v)

    def test_ordinary_two_digit_codes_are_not_leaks(self):
        """Обратный контроль на форму: место в зале, номер релиза, уровень
        сложности — у всех буква R/G/A/D и две цифры, и ни один из них не
        имеет отношения к манифесту требований."""
        for body in ("место A12 в зале уже занято",
                     "релиз R02 опубликован вчера",
                     "сложность A15 выбрана в настройках",
                     "уровень G10 открыт после уровня 9"):
            with self.subTest(body=body):
                v = verdict_for("src/copy.txt", body)
                self.assertEqual(v["status"], "ready", v)

    def test_a_manifest_id_next_to_the_marker_phrase_is_still_a_leak(self):
        v = verdict_for("src/game.test.js",
                        "// критерий приёмки R03 — форма отправляется")
        self.assertEqual(v["status"], "leaked", v)

    def test_a_manifest_id_next_to_a_superstack_mention_is_still_a_leak(self):
        v = verdict_for("src/game.test.js",
                        "// см. .superstack/manifest.json, пункт A12")
        self.assertEqual(v["status"], "leaked", v)

    def test_context_on_a_different_line_does_not_count(self):
        """Узкое правило — это строка, а не файл целиком: иначе граница
        снова расползается и начинает ловить случайные соседства внутри
        одного diff-куска."""
        text = ("diff --git a/src/game.js b/src/game.js\n"
                "--- a/src/game.js\n+++ b/src/game.js\n"
                "@@ -1,2 +1,2 @@\n"
                "+// критерий приёмки описан в тикете отдельно\n"
                "+const roll = () => rollDie('D20');\n")
        out = ba.leaks_in(text)
        self.assertFalse(any(x["match"] == "D20" for x in out),
                         f"маркер с другой строки утёк в контекст: {out}")


class TestGitignoreMentionIsNotALeak(unittest.TestCase):
    """.gitignore — список путей-паттернов по строке, без прозы: вписать
    в него пересказ просьбы физически нечем. Сборщик продукта сам вписывает
    туда рабочий каталог прогона, как и любой другой служебный путь, и это
    не то же самое, что протечка манифеста в код или комментарий."""

    def test_run_directory_in_gitignore_is_not_a_leak(self):
        v = verdict_for(".gitignore", ".superstack/")
        self.assertEqual(v["status"], "ready", v)

    def test_nested_gitignore_is_recognised_too(self):
        v = verdict_for("apps/web/.gitignore", ".superstack/")
        self.assertEqual(v["status"], "ready", v)

    def test_the_same_mention_elsewhere_is_still_a_leak(self):
        """Обратный контроль: исключение сделано по ИМЕНИ ФАЙЛА, а не по
        самому упоминанию `.superstack/` — в обычном коде след рабочего
        каталога остаётся протечкой, как и раньше."""
        v = verdict_for("src/a.js",
                        "const plan = require('../.superstack/state.json')")
        self.assertEqual(v["status"], "leaked", v)

    def test_a_retelling_phrase_inside_gitignore_is_still_a_leak(self):
        """Исключение узкое: оно закрывает только путь `.superstack/`,
        а не файл `.gitignore` целиком. Случайная строка пересказа в
        комментарии внутри него обязана остаться протечкой."""
        v = verdict_for(".gitignore", "# по спецификации сюда ничего не класть")
        self.assertEqual(v["status"], "leaked", v)


class TestFileNamesInEveryFormGitPrints(unittest.TestCase):
    """Границу файла ищет разбор, а не глаз, и форм у неё несколько.

    Git берёт путь в кавычки, как только в имени есть кавычка, обратный слэш
    или управляющий символ — а по умолчанию ещё и любая не-ASCII буква, и её
    байты печатаются восьмеричными escape. Пробел он не экранирует вовсе.
    Половины заголовка кодируются НЕЗАВИСИМО, поэтому смешанная строка —
    обычное дело, а не редкость.
    """

    def test_octal_escapes_become_the_real_name(self):
        self.assertEqual(ba.unquote_name(r'"a/\320\242\320\227.md"'), "a/ТЗ.md")

    def test_a_quote_inside_the_name_survives(self):
        self.assertEqual(ba.unquote_name(r'"a/quo\"te.py"'), 'a/quo"te.py')

    def test_a_control_character_inside_the_name_survives(self):
        self.assertEqual(ba.unquote_name(r'"a/таб\tтам.py"'), "a/таб\tтам.py")

    def test_a_broken_escape_is_not_guessed(self):
        """Догадка об имени, которое не разобралось, тише и дороже отказа."""
        for token in (r'"a/\9.md"', r'"a/\32.md"', r'"a/\377.md"',
                      '"a/x.md', "a/x.md"):
            with self.subTest(token=token):
                self.assertIsNone(ba.unquote_name(token))

    def test_the_header_is_read_in_every_form(self):
        for line, ожидание in (
                ("diff --git a/src/a.py b/src/a.py", ("src/a.py", "src/a.py")),
                (r'diff --git "a/\320\242\320\227.md" "b/\320\242\320\227.md"',
                 ("ТЗ.md", "ТЗ.md")),
                ("diff --git a/мой файл.py b/мой файл.py",
                 ("мой файл.py", "мой файл.py")),
                (r'diff --git "a/\320\242\320\227.md" b/notes.md',
                 ("ТЗ.md", "notes.md")),
                (r'diff --git a/notes.md "b/\320\242\320\227.md"',
                 ("notes.md", "ТЗ.md")),
        ):
            with self.subTest(line=line):
                self.assertEqual(ba.parse_file_line(line), ожидание)

    def test_a_name_containing_the_second_half_is_read_by_the_pair(self):
        """Имя умеет содержать ` b/` внутри себя — мест для разреза тогда
        несколько, и верное то, где половины совпали."""
        self.assertEqual(
            ba.parse_file_line("diff --git a/док b/схема.md b/док b/схема.md"),
            ("док b/схема.md", "док b/схема.md"))

    def test_a_header_without_the_service_prefixes_is_not_guessed(self):
        for line in ("diff --git src/a.py src/a.py",
                     "diff --git a/только-одна-половина",
                     "diff --git a/x.py c/x.py"):
            with self.subTest(line=line):
                self.assertIsNone(ba.parse_file_line(line))


class TestUnrecognisedBoundaryStopsThePacket(unittest.TestCase):
    """Граница, которую не разобрали, — не «файлов нет» и не «всё показано».

    Пока строка `diff --git` не узнана, следующий за ней текст продолжает
    предыдущий файл: показанным числится один путь, скрытых нет, пакет
    объявлен готовым — и пересказ просьбы едет судье внутри разрешённого
    файла. Из всех исходов этот худший: он выглядит как успех.
    """

    def _смесь(self) -> str:
        return (diff_for("src/a.py")
                + "diff --git ТЗ.md ТЗ.md\n--- ТЗ.md\n+++ ТЗ.md\n"
                  "@@ -1 +1,2 @@\n+вход по коду из письма\n")

    def test_the_unrecognised_line_is_named(self):
        p = ba.build_packet("просьба", self._смесь())
        self.assertTrue(p["unparsed"], p)
        self.assertIn("ТЗ.md", p["unparsed"][0])

    def test_the_packet_is_refused_not_merely_marked(self):
        v = ba.verdict(ba.build_packet("просьба", self._смесь()))
        self.assertEqual(v["status"], "unknown", v)
        self.assertEqual(ba.EXIT[v["status"]], 2)

    def test_the_orphan_text_is_not_glued_to_the_allowed_file(self):
        p = ba.build_packet("просьба", self._смесь())
        self.assertEqual(p["shown_files"], ["src/a.py"], p)
        self.assertNotIn("вход по коду", p["changes"], p)

    def test_the_reason_is_about_boundaries_not_about_emptiness(self):
        v = ba.verdict(ba.build_packet("просьба", self._смесь()))
        self.assertIn("границ", v["next"].lower(), v["next"])
        self.assertNotIn("изменений нет вовсе", v["next"])

    def test_the_human_line_names_it_too(self):
        self.assertIn("граница",
                      ba.human(ba.verdict(ba.build_packet("просьба",
                                                          self._смесь()))))

    def test_a_clean_diff_has_nothing_unparsed(self):
        """Обратный контроль: отказ на каждом диффе — не строгость."""
        p = ba.build_packet("просьба", diff_for("src/a.py", "PLAN.md"))
        self.assertEqual(p["unparsed"], [])


class TestRenameIsCheckedOnBothSides(unittest.TestCase):
    """Спека, переехавшая под нейтральным именем, остаётся пересказом."""

    def _переезд(self, было: str, стало: str) -> dict:
        d = (f"diff --git a/{было} b/{стало}\nsimilarity index 88%\n"
             f"rename from {было}\nrename to {стало}\n"
             f"--- a/{было}\n+++ b/{стало}\n@@ -1 +1,2 @@\n+строка спеки\n")
        return ba.build_packet("просьба", d)

    def test_the_old_name_still_decides(self):
        p = self._переезд("PLAN.md", "notes.md")
        self.assertEqual([h["path"] for h in p["hidden_files"]], ["notes.md"], p)
        self.assertEqual(p["shown_files"], [], p)

    def test_the_new_name_decides_too(self):
        p = self._переезд("notes.md", "PLAN.md")
        self.assertEqual([h["path"] for h in p["hidden_files"]], ["PLAN.md"], p)

    def test_a_rename_of_ordinary_code_is_shown(self):
        """Обратный контроль: перестраховка вырезала бы обычный переезд."""
        p = self._переезд("src/a.py", "src/b.py")
        self.assertEqual(p["shown_files"], ["src/b.py"], p)

    def test_the_gitignore_exception_follows_the_new_name(self):
        """Послабление для списка путей не переезжает вместе со старым
        именем: файл, ставший обычным кодом, снова обычный код."""
        d = ("diff --git a/.gitignore b/src/a.js\nrename from .gitignore\n"
             "rename to src/a.js\n--- a/.gitignore\n+++ b/src/a.js\n"
             "@@ -1 +1,2 @@\n+const plan = require('../.superstack/state.json')\n")
        self.assertEqual(ba.verdict(ba.build_packet("просьба", d))["status"],
                         "leaked")


class TestNothingToJudgeIsNotSuccess(unittest.TestCase):
    """«Не смог проверить» и «прошло» — разные утверждения."""

    def test_missing_request_blocks_the_gate(self):
        v = ba.verdict(ba.build_packet("   ", diff_for("src/a.py")))
        self.assertEqual(v["status"], "unknown")
        self.assertEqual(ba.EXIT[v["status"]], 2)
        self.assertIn("не сохранена", v["next"])

    def test_only_retelling_changed_is_not_a_pass(self):
        """Изменили одну спеку — работы нет, и судить нечего."""
        v = ba.verdict(ba.build_packet("просьба", diff_for("PLAN.md")))
        self.assertEqual(v["status"], "unknown")
        self.assertIn("пересказ", v["next"])

    def test_unparsable_changes_are_not_shown_to_the_judge(self):
        v = ba.verdict(ba.build_packet("просьба", "просто текст без заголовков"))
        self.assertEqual(v["status"], "unknown")
        self.assertIn("не разобраны", v["next"])

    def test_real_work_makes_the_packet_ready(self):
        """Позитивный контроль: гейт, не пропускающий ничего, бесполезен так же,
        как гейт, пропускающий всё."""
        v = ba.verdict(ba.build_packet("сделай вход", diff_for("src/login.py")))
        self.assertEqual(v["status"], "ready")
        self.assertEqual(ba.EXIT[v["status"]], 0)


class TestPacketCarriesOnlyTwoThings(unittest.TestCase):
    def test_no_conversation_or_spec_fields_leak_in(self):
        # `unparsed` — список НЕРАЗОБРАННЫХ границ между файлами. Он про
        # устройство самих изменений, а не про разговор, спеку или план, и
        # без него отказ «границу не разобрал» пришлось бы выдавать теми же
        # словами, что и «изменений нет вовсе» — то есть подменять причину.
        p = ba.build_packet("просьба", diff_for("src/a.py"))
        allowed = {"gate", "request", "changes", "shown_files", "hidden_files",
                   "diff_parsed", "unparsed", "truncated"}
        self.assertEqual(set(p), allowed, "в пакете появилось лишнее поле")

    def test_oversized_changes_are_marked_not_silently_cut(self):
        big = "diff --git a/src/a.py b/src/a.py\n" + "+x\n" * 200_000
        p = ba.build_packet("просьба", big)
        self.assertTrue(p["truncated"], "обрезка не названа")
        self.assertLessEqual(len(p["changes"]), ba.MAX_DIFF)


class TestCommandLine(unittest.TestCase):
    def _run(self, request: str, diff: str):
        d = Path(tempfile.mkdtemp())
        (d / "r.txt").write_text(request, encoding="utf-8")
        (d / "d.diff").write_text(diff, encoding="utf-8")
        return subprocess.run([sys.executable, str(TOOL), "pack", "--json",
                               str(d / "r.txt"), str(d / "d.diff")],
                              capture_output=True, text=True, timeout=60, env=ENV)

    def test_exit_zero_only_when_there_is_something_to_judge(self):
        self.assertEqual(self._run("сделай вход", diff_for("src/a.py")).returncode, 0)
        self.assertEqual(self._run("", diff_for("src/a.py")).returncode, 2)

    def test_bad_arguments_are_named_not_crashed(self):
        r = subprocess.run([sys.executable, str(TOOL), "pack", "/нет", "/нет"],
                           capture_output=True, text=True, timeout=60, env=ENV)
        self.assertEqual(r.returncode, 3)
        self.assertIn("НЕ УДАЛОСЬ", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class TestAgentContract(unittest.TestCase):
    def setUp(self):
        self.text = (PKG / "agents"
                     / "blind-acceptance.md").read_text("utf-8")
        self.fm = self.text.split("---")[1]
        self.flat = " ".join(self.text.split())

    def _tools(self):
        import re
        return [t.strip() for t in
                re.search(r"^tools:\s*(.+)$", self.fm, re.M).group(1).split(",")]

    def test_the_judge_can_run_the_project(self):
        """Приёмка по одному чтению — рецензия, а не приёмка.

        Так и вышло однажды: судья честно написал, что выполнить `npm test`
        нечем, и вердикт свёлся к пересказу файлов. Половину того, что человек
        увидел своими глазами через минуту, он не нашёл. Проект, который ни
        разу не запускали, — проект, который никто не видел в работе.

        Прежняя редакция этого теста требовала ровно `Read` и тем закрепляла
        дыру: набор был зелёным всё время, пока приёмка не могла ничего
        проверить.
        """
        self.assertIn("Bash", self._tools(),
                      "судья не может запустить проект — это рецензия, а не приёмка")

    def test_the_judge_cannot_change_anything(self):
        """Запускать и чинить — разные права: приёмщик, поправивший код,
        принимает уже свою работу."""
        for writer in ("Write", "Edit", "NotebookEdit"):
            self.assertNotIn(writer, self._tools(),
                             f"судье дали {writer} — он начнёт чинить и примет своё")

    def test_the_agent_is_told_to_run_not_to_read(self):
        self.assertIn("Не читай — запусти", self.flat)
        self.assertIn("зелёный прогон на нуле тестов это красная работа", self.flat)

    def test_formally_working_counts_as_partial(self):
        """«Данные сохраняются, но нигде не видны» — это частично, а не
        готово; без этого правила судья засчитывает букву."""
        self.assertIn("работает формально, но не по сути", self.flat.lower())

    def test_the_verdict_is_given_part_by_part(self):
        """Просьба почти всегда составная: «галерея, запись и уведомление» —
        три разных ответа. Один общий вердикт «частично» не говорит, ЧТО
        именно сломано, и человек остаётся ровно там же, где был."""
        self.assertIn("ПО КАЖДОЙ ЧАСТИ ПРОСЬБЫ", self.text)
        for status in ("реализовано", "частично", "нет"):
            self.assertIn(status, self.flat)

    def test_every_status_needs_evidence(self):
        self.assertIn("доказательство:", self.flat)

    def test_the_run_commands_come_back_verbatim(self):
        """Без них следующий установит и настроит проект заново, чтобы узнать
        то, что судья уже знает."""
        self.assertIn("чем запускал и что вышло", self.flat.lower())

    def test_unverifiable_is_an_open_question_not_an_approval(self):
        """Молчание превращает непроверенное в подтверждённое — это самая
        дорогая тишина в прогоне."""
        self.assertIn("открытый вопрос, а не «принято»", self.flat)

    def test_it_names_what_the_page_shows_untruthfully(self):
        self.assertIn("недостоверно", self.flat)

    def test_judge_runs_on_another_model(self):
        self.assertRegex(self.fm, r"(?m)^model:\s*fable\s*$")

    def test_forbids_manufactured_objections(self):
        self.assertIn("Не выдумывай замечаний", self.flat)

    def test_names_the_three_ways_to_fail(self):
        for phrase in ("Не сделали то", "Сделали то, о чём не просили",
                       "Сделали похожее"):
            self.assertIn(phrase, self.flat, f"не назван способ промаха: {phrase}")


class ПакетОтНачалаПрогона(unittest.TestCase):
    """Пакет собирает сам инструмент — от точки начала прогона.

    Дефект: фаза собирала разницу с последним сохранением, а каждый таск и
    каждый этап уже лежали в сохранениях. Судья получал пустоту или хвост, и
    хвост проходил как «готов»: огрызок работы судился как вся работа.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.папка = kit.папка_продукта(self.tmp.name)
        kit.новое_хранилище(self.папка)

    def _начало(self):
        код, v, err = kit.начать(self.папка)
        self.assertEqual(код, 0, err)

    def test_оба_коммита_таска_видны_судье(self):
        self._начало()
        kit.коммит(self.папка, "вход.py", "def вход(): pass\n", "таск 1")
        kit.коммит(self.папка, "выход.py", "def выход(): pass\n", "таск 2")
        код, v, err = kit.собрать(self.папка)
        self.assertEqual(код, 0, err)
        self.assertEqual(v["status"], "ready", v["next"])
        self.assertEqual(sorted(v["shown_files"]), ["вход.py", "выход.py"],
                         "судья увидел не всю работу прогона")

    def test_новый_файл_виден_а_индекс_человека_не_тронут(self):
        self._начало()
        kit.коммит(self.папка, "вход.py", "def вход(): pass\n", "таск 1")
        kit.записать(self.папка, "новое.py", "x = 1\n")
        код, v, err = kit.собрать(self.папка)
        self.assertEqual(код, 0, err)
        self.assertIn("новое.py", v["shown_files"])
        self.assertEqual(kit.git(self.папка, "diff", "--cached", "--name-only"),
                         "", "сборка пакета записала чужое в индекс человека")

    def test_имена_приходят_как_есть(self):
        """Кириллическое имя не кодируется у источника: граница файла не
        проверяется в самой хрупкой форме на каждом прогоне."""
        self._начало()
        kit.коммит(self.папка, "вход.py", "def вход(): pass\n", "таск 1")
        сырой = ba._дифф_от(self.папка, kit.точка(self.папка)["sha"])
        self.assertIn("diff --git a/вход.py b/вход.py", сырой)

    def test_без_точки_начала_судить_не_с_чем(self):
        kit.коммит(self.папка, "вход.py", "def вход(): pass\n", "таск 1")
        код, v, err = kit.собрать(self.папка)
        self.assertEqual(код, 2, err)
        self.assertEqual(v["status"], "unknown")
        self.assertIn("не знаю, с чего началась работа", v["next"])

    def test_служебный_файл_вырезан_и_назван(self):
        self._начало()
        kit.коммит(self.папка, "вход.py", "def вход(): pass\n", "таск 1")
        замок = "".join(f'"пакет-{i}": "1.0.{i}",\n' for i in range(12_000))
        self.assertGreater(len(замок), ba.MAX_DIFF)
        kit.коммит(self.папка, "package-lock.json", замок, "зависимости")
        kit.коммит(self.папка, "dist/app.min.js", "var a=1;\n", "сборка")
        код, v, err = kit.собрать(self.папка)
        self.assertEqual(код, 0, v["next"])
        self.assertEqual(v["status"], "ready")
        self.assertEqual(v["shown_files"], ["вход.py"])
        скрыто = {h["path"]: h["why"] for h in v["hidden_files"]}
        self.assertEqual(скрыто.get("package-lock.json"),
                         "служебный файл, не работа человека", скрыто)
        self.assertIn("dist/app.min.js", скрыто)

    def test_двоичный_файл_вырезан_и_назван(self):
        self._начало()
        kit.коммит(self.папка, "вход.py", "def вход(): pass\n", "таск 1")
        (self.папка / "лого.png").write_bytes(bytes(range(256)))
        код, v, err = kit.собрать(self.папка)
        self.assertEqual(код, 0, v["next"])
        скрыто = {h["path"]: h["why"] for h in v["hidden_files"]}
        self.assertEqual(скрыто.get("лого.png"), "двоичный файл", скрыто)

    def test_слишком_большой_чужой_diff_не_готов_и_назван(self):
        """`pack` берёт готовый diff и на части его не делит: отказ остаётся."""
        v = ba.verdict(ba.build_packet("просьба", diff_with_body(
            "огромное.py", "".join(f"+строка_{i} = {i}\n" for i in range(20_000)))))
        self.assertEqual(v["status"], "unknown")
        self.assertIn("не показано: огромное.py", v["next"])

    def test_слишком_большая_работа_делится_на_части_целиком(self):
        self._начало()
        kit.коммит(self.папка, "вход.py", "def вход(): pass\n", "таск 1")
        большое = "".join(f"строка_{i} = {i}\n" for i in range(20_000))
        self.assertGreater(len(большое), ba.MAX_DIFF)
        kit.коммит(self.папка, "огромное.py", большое, "таск 2")
        код, v, err = kit.собрать(self.папка)
        self.assertEqual(код, 0, v.get("next"))
        вместе = "".join(п["changes"] for п in v["packets"])
        for хвост in ("def вход()", "строка_0 = 0", "строка_19999 = 19999"):
            self.assertIn(хвост, вместе, "часть работы не показана никому")


class СписокСловЧеловека(unittest.TestCase):
    """Судья получает слова человека нумерованным списком — и только их.

    Раньше приёмщик делил просьбу на части сам, а ответы человека на вопросы
    интервью не видел вовсе: они лежат в рабочем каталоге и вырезаются как
    пересказ. Строку из интервью вписывал автор.
    """

    СТРОКИ = [("R01", "explicit", "принимает заявки на ремонт техники", "done"),
              ("R02i", "implied", "форма заявки должна существовать", "done"),
              ("G01", "answer", "статус клиенту по SMS", "done"),
              ("R03", "explicit", "складывает их в Google-таблицу", "in-spec")]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.папка = kit.папка_продукта(self.tmp.name)
        kit.новое_хранилище(self.папка)
        bkit.манифест(self.папка, self.СТРОКИ)
        self.assertEqual(kit.начать(self.папка)[0], 0)
        kit.коммит(self.папка, "заявки.py", "def принять(): pass\n", "таск 1")

    def test_ответ_интервью_есть_в_пакете(self):
        """г) Слова из интервью попадают к судье рядом с цитатами брифа."""
        код, v, err = kit.собрать(self.папка)
        self.assertEqual(код, 0, err)
        self.assertEqual([w["n"] for w in v["words"]], [1, 2, 3])
        self.assertEqual([w["quote"] for w in v["words"]],
                         ["принимает заявки на ремонт техники",
                          "статус клиенту по SMS",
                          "складывает их в Google-таблицу"])

    def test_в_пакете_нет_идентификаторов_и_статусов(self):
        код, v, err = kit.собрать(self.папка)
        сырой = json.dumps(v["words"], ensure_ascii=False)
        for лишнее in ("R01", "G01", "R03", "done", "in-spec", "R02i"):
            self.assertNotIn(лишнее, сырой)

    def test_ключ_лежит_отдельно_и_судье_не_дан(self):
        код, v, err = kit.собрать(self.папка)
        ключ = json.loads((self.папка / ".superstack" / "blind-key.json")
                          .read_text("utf-8"))
        self.assertEqual(ключ["key"], {"1": "R01", "2": "G01", "3": "R03"})
        манифест = json.loads((self.папка / ".superstack" / "manifest.json")
                              .read_text("utf-8"))
        self.assertEqual(ключ["brief_sha"], манифест["brief_sha"])
        self.assertNotIn("key", v)
        self.assertNotIn("blind-key", json.dumps(v, ensure_ascii=False))


class ЗаписьИзОтветаСудьи(unittest.TestCase):
    """Ответ судьи разбирает инструмент и сам пишет запись в манифест."""

    СТРОКИ = [("R01", "explicit", "принимает заявки на ремонт техники", "done"),
              ("R02", "explicit", "складывает их в Google-таблицу", "done")]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.папка = Path(self.tmp.name)
        bkit.манифест(self.папка, self.СТРОКИ)
        bkit.список(self.папка)

    def _запись(self, ответ: str) -> tuple:
        bkit.записать_ответ(self.папка, ответ)
        return bkit.записать_вердикт(self.папка)

    def _blind(self) -> dict:
        return json.loads((self.папка / ".superstack" / "manifest.json")
                          .read_text("utf-8"))["blind"]

    def test_порядок_строк_ответа_не_важен(self):
        """в) Сопоставление идёт по номеру из ключа, а не по порядку строк."""
        код, v, err = self._запись(
            "частично\n\n№2 — нет\nдоказательство: таблицы нет\n"
            "№1 — реализовано\nдоказательство: заявка принята\n")
        self.assertEqual(код, 0, err)
        вердикты = {c["id"]: c["verdict"] for c in self._blind()["checked"]}
        self.assertEqual(вердикты, {"R01": "реализовано", "R02": "нет"})
        где = {c["id"]: c["where"] for c in self._blind()["checked"]}
        self.assertEqual(где["R02"], "таблицы нет")

    def test_номер_не_из_ключа_не_разобран(self):
        """б) Номера 3 в списке не было — «не вынесла вердикт», код 2."""
        код, v, err = self._запись(
            "то самое\n\n№1 — реализовано\nдоказательство: да\n"
            "№2 — реализовано\nдоказательство: да\n"
            "№3 — реализовано\nдоказательство: да\n")
        self.assertEqual(код, 2, err)
        self.assertIn("№3", " ".join(self._blind()["unparsed"]))
        код, g, err = bkit.ворота_g4(self.папка)
        self.assertEqual(код, 2, err)
        self.assertEqual(bkit.g4_из(g)["status"], "unknown")

    def test_повтор_чужое_слово_и_молчание_не_разобраны(self):
        код, v, err = self._запись(
            "то самое\n\n№1 — реализовано\nдоказательство: да\n"
            "№1 — нет\nдоказательство: нет\n")
        self.assertEqual(код, 2)
        сырое = " ".join(self._blind()["unparsed"])
        self.assertIn("дважды", сырое)
        self.assertIn("№2", сырое)
        код, v, err = self._запись(
            "то самое\n\n№1 — скорее да\nдоказательство: да\n"
            "№2 — реализовано\nдоказательство: да\n")
        self.assertEqual(код, 2)
        self.assertIn("скорее да", " ".join(self._blind()["unparsed"]))

    def test_нет_в_списке_с_цитатой_из_брифа_не_разобрано(self):
        """е) Часть просьбы без строки в манифесте называется человеку."""
        код, v, err = self._запись(
            "частично\n\n№1 — реализовано\nдоказательство: да\n"
            "№2 — реализовано\nдоказательство: да\n"
            "нет в списке: ремонт техники\n")
        self.assertEqual(код, 2, err)
        self.assertIn("ремонт техники", " ".join(self._blind()["unparsed"]))

    def test_не_смог_проверить_попадает_в_запись(self):
        """ж) Блок «чего проверить не смог» — в `undisclosed`, его читает отчёт."""
        код, v, err = self._запись(
            "то самое\n\n№1 — реализовано\nдоказательство: да\n"
            "№2 — реализовано\nдоказательство: да\n\n"
            "## Чего проверить не смог\n- запись в таблицу: нужен ключ доступа\n\n"
            "## Сделано сверх просьбы\n- тёмная тема\n")
        self.assertEqual(код, 0, err)
        b = self._blind()
        self.assertEqual(b["undisclosed"], ["запись в таблицу: нужен ключ доступа"])
        self.assertEqual(b["extras"], ["тёмная тема"])
        self.assertEqual(b["overall"], "то самое")

    def test_запись_несёт_отпечаток_ответа(self):
        код, v, err = self._запись("то самое\n\n№1 — реализовано\n"
                                   "доказательство: да\n№2 — реализовано\n"
                                   "доказательство: да\n")
        b = self._blind()
        self.assertEqual(b["answer_sha"], bkit.mf.sha(
            self.папка / ".superstack" / "blind-answer.txt"))
        self.assertEqual(b["unparsed"], [])
        self.assertEqual(bkit.g4_из(bkit.ворота_g4(self.папка)[1])["status"],
                         "pass")

    def test_первая_строка_не_вердикт_не_разобрана(self):
        код, v, err = self._запись("всё хорошо\n\n№1 — реализовано\n"
                                   "№2 — реализовано\n")
        self.assertEqual(код, 2)
        self.assertIn("первая строка", " ".join(self._blind()["unparsed"]))

    def test_без_ключа_записывать_нечего(self):
        (self.папка / ".superstack" / "blind-key.json").unlink()
        код, v, err = self._запись("то самое\n\n№1 — реализовано\n")
        self.assertEqual(код, 2)
        self.assertIsNone(json.loads((self.папка / ".superstack" / "manifest.json")
                                     .read_text("utf-8"))["blind"])


if __name__ == "__main__":
    unittest.main()
