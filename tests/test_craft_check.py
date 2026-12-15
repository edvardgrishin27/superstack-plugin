#!/usr/bin/env python3
"""Волна 12: проверка дизайна кодом (craft_check.py) и каталог правил.

Каждое правило прохода по файлам: плохой образец ловится, хороший нет.
Исключение пишется только словами человека из журнала. Каталог правил
несет источник и уровень у каждого правила.
"""
from __future__ import annotations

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

sys.path.insert(0, str(PKG / "tools"))
import craft_check as cc  # noqa: E402

CLI = PKG / "tools" / "craft_check.py"
ГОЛОВА = '<!doctype html><html lang="ru"><head><meta name="viewport" content="width=device-width, initial-scale=1"><style>{css}</style></head><body><h1>Привет</h1></body></html>'


def правила(css: str) -> set:
    return {f["rule"] for f in cc.проверить_css(css, "x.css")}


class Плохое(unittest.TestCase):
    """Плохой образец ловится своим правилом."""

    СЛУЧАИ = {
        "gradient-text": "h1{background:linear-gradient(90deg,#f00,#00f);-webkit-background-clip:text;color:transparent}",
        "side-tab": ".card{border-radius:12px;border-left:4px solid #c00}",
        "ai-color-palette": ".hero{background:linear-gradient(135deg,#7c3aed,#2563eb)}",
        "repeating-stripes": ".bar{background:repeating-linear-gradient(45deg,#000 0 4px,#fff 4px 8px)}",
        "radial-halo": ".bg{background:radial-gradient(circle,#ff3d00 0%,transparent 60%)}",
        "dark-glow": ".btn{box-shadow:0 0 24px #22d3ee}",
        "hard-offset-shadow": ".box{box-shadow:6px 6px 0 #000}",
        "transition-all": ".a{transition:all 200ms ease-out}",
        "ease-in-ui": ".menu{transition:opacity 150ms ease-in}",
        "slow-ui-motion": ".menu{transition:opacity 600ms ease-out}",
        "layout-animation": ".acc{transition:height 200ms ease-out}",
        "scale-zero": ".pop{transform:scale(0)}",
        "hover-on-touch": "a:hover{color:red}",
        "input-zoom": "input{font-size:14px}",
        "justified-text": "p{text-align:justify}",
        "vh-on-mobile": ".hero{min-height:100vh}",
        "no-reduced-motion": ".a{transition:opacity 200ms ease-out}",
        "no-active-state": "button{background:#111;color:#fff}",
    }

    def test_each_bad_sample_is_caught(self):
        for правило, css in self.СЛУЧАИ.items():
            with self.subTest(правило=правило):
                self.assertIn(правило, правила(css))

    def test_scale_zero_in_keyframes(self):
        self.assertIn("scale-zero", правила("@keyframes in{from{transform:scale(0)}to{transform:scale(1)}}"))

    def test_html_rules(self):
        F = {f["rule"] for f in cc.проверить_html(
            '<!doctype html><html><head><meta name="viewport" content="width=device-width, user-scalable=no, viewport-fit=cover"></head>'
            '<body><img src=""><marquee>x</marquee></body></html>', "i.html")}
        for правило in ("user-scalable-no", "safe-area", "broken-image", "marquee"):
            self.assertIn(правило, F)
        F = {f["rule"] for f in cc.проверить_html("<!doctype html><html><head></head><body></body></html>", "i.html")}
        self.assertIn("no-viewport", F)


class Хорошее(unittest.TestCase):
    """Хороший образец не дает ложных находок."""

    СЛУЧАИ = {
        "ease-in-out не ease-in": ".m{transition:transform 200ms ease-in-out}@media (prefers-reduced-motion:reduce){.m{transition:none}}",
        "полная рамка у скругленного": ".card{border-radius:12px;border:1px solid #ccc;border-left:4px solid #c00}",
        "быстрая анимация": ".m{transition:transform 180ms cubic-bezier(.23,1,.32,1)}@media (prefers-reduced-motion:reduce){.m{transition:opacity 180ms}}",
        "hover под мышью": "@media (hover: hover) and (pointer: fine){a:hover{color:red}}",
        "поле 16px": "input{font-size:16px}",
        "мягкая тень": ".box{box-shadow:0 4px 12px rgba(0,0,0,.12)}",
        "dvh рядом": ".hero{min-height:100vh;min-height:100dvh}",
        "scale 0.95": ".pop{transform:scale(0.95)}",
        "кнопка с нажатием": "button{background:#111}button:active{transform:scale(.97)}",
        "терракотовый градиент": ".hero{background:linear-gradient(135deg,#c9643f,#ea9271)}",
    }

    def test_good_samples_are_clean(self):
        for что, css in self.СЛУЧАИ.items():
            with self.subTest(что=что):
                self.assertEqual(правила(css), set(), что)

    def test_good_page_is_clean(self):
        F = cc.проверить_html(ГОЛОВА.format(css="h1{font-size:40px}"), "i.html")
        self.assertEqual(F, [])


class КодыИИсключения(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="craft-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, True))
        self.state = self.tmp / "state"
        self.p = self.tmp / "proj"
        self.p.mkdir()
        self.env = mock.patch.dict(os.environ, {"SUPERSTACK_STATE_DIR": str(self.state)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_cli(self, *a):
        return subprocess.run([sys.executable, str(CLI), *a], capture_output=True, text=True,
                              env={**os.environ, "SUPERSTACK_STATE_DIR": str(self.state)})

    def test_blocking_finding_gives_code_2(self):
        (self.p / "index.html").write_text('<!doctype html><html><head></head><body></body></html>', "utf-8")
        self.assertEqual(self.run_cli("files", str(self.p)).returncode, 2)

    def test_warnings_alone_do_not_block(self):
        (self.p / "index.html").write_text(ГОЛОВА.format(css="h1{background:linear-gradient(90deg,#f00,#00f);-webkit-background-clip:text}@media (prefers-reduced-motion:reduce){}"), "utf-8")
        r = self.run_cli("files", str(self.p), "--json")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("gradient-text", {f["rule"] for f in json.loads(r.stdout)["findings"]})

    def test_hidden_folders_of_agents_are_not_the_product(self):
        """Панель агента в .autopilot или скилл в .claude не засчитываются сайту."""
        плохо = ГОЛОВА.format(css=".card{border-radius:12px;border-left:4px solid #c00}")
        for d in (".claude/skills/x", ".autopilot", ".github"):
            (self.p / d).mkdir(parents=True)
            (self.p / d / "panel.html").write_text(плохо, "utf-8")
        (self.p / "index.html").write_text(ГОЛОВА.format(css="h1{color:#111}"), "utf-8")
        self.assertEqual([p.name for p in cc.файлы(self.p)], ["index.html"])

    def test_nothing_to_check_is_not_clean(self):
        self.assertEqual(self.run_cli("files", str(self.p)).returncode, 1)

    def test_ignore_needs_the_humans_own_words(self):
        import said
        r = self.run_cli("ignore", str(self.p), "--rule", "gradient-text", "--quote", "градиент в заголовке хочу")
        self.assertEqual(r.returncode, 1, "исключение без слов человека записалось")
        self.assertFalse((self.p / cc.ИСКЛЮЧЕНИЯ).exists())
        said._дописать(self.p, {"kind": "user", "text": "Да, градиент в заголовке хочу, оставь"})
        r = self.run_cli("ignore", str(self.p), "--rule", "gradient-text", "--quote", "градиент в заголовке хочу")
        self.assertEqual(r.returncode, 0, r.stderr)
        (self.p / "index.html").write_text(ГОЛОВА.format(css="h1{background:linear-gradient(90deg,#f00,#00f);background-clip:text}"), "utf-8")
        отчет = json.loads(self.run_cli("files", str(self.p), "--json").stdout)
        self.assertNotIn("gradient-text", {f["rule"] for f in отчет["findings"]})
        self.assertEqual(отчет["lifted"][0]["quote"], "градиент в заголовке хочу",
                         "в отчете у исключения нет цитаты человека")

    def test_unknown_rule_is_a_call_error(self):
        self.assertEqual(self.run_cli("ignore", str(self.p), "--rule", "nope", "--quote", "x").returncode, 3)


class Каталог(unittest.TestCase):
    def test_every_rule_has_level_check_and_source(self):
        d = json.loads((PKG / "data" / "design-checks.json").read_text("utf-8"))
        self.assertIn("Copyright 2025 Paul Bakaus", d["about"])
        self.assertIn("Copyright (c) 2026 Emil Kowalski", d["about"])
        for r in d["rules"]:
            with self.subTest(r=r["id"]):
                self.assertIn(r["level"], ("blocks", "warn", "advice"))
                self.assertIn(r["check"], ("code", "judge"))
                self.assertTrue(r["source"].get("project"))
                self.assertTrue(r["what"] and r["fix"])

    def test_blocking_list_is_short_and_objective(self):
        d = json.loads((PKG / "data" / "design-checks.json").read_text("utf-8"))
        блок = {r["id"] for r in d["rules"] if r["level"] == "blocks"}
        self.assertEqual(блок, {"broken-image", "script-error", "content-hidden-at-rest",
                                "text-overflow", "text-occlusion", "no-viewport", "user-scalable-no",
                                "cyrillic-font"})

    def test_every_code_rule_of_the_file_pass_is_in_the_catalog(self):
        R = cc.каталог()
        for правило in list(Плохое.СЛУЧАИ) + ["user-scalable-no", "safe-area", "broken-image", "marquee", "no-viewport"]:
            self.assertIn(правило, R)

    def test_tool_header_names_both_sources(self):
        текст = (PKG / "tools" / "craft_check.py").read_text("utf-8")[:900]
        self.assertIn("Paul Bakaus", текст)
        self.assertIn("Emil Kowalski", текст)


if __name__ == "__main__":
    unittest.main()


class СвояПанель(unittest.TestCase):
    """Продукт, который учит дизайну, сам проходит свою проверку: у панели хода
    нет ни находок «блокирует», ни предупреждений. Совет один, осознанный:
    штриховка линейки «со слов» несет смысл (названо, но не доказано)."""

    def test_panel_page_passes_its_own_design_check(self):
        F = cc.итог(PKG / "data", cc.проверить_html(
            (PKG / "data" / "panel-page.html").read_text("utf-8"), "panel-page.html"))
        self.assertEqual(F["counts"]["blocks"], 0, F["findings"])
        self.assertEqual(F["counts"]["warn"], 0, [f for f in F["findings"] if f["level"] == "warn"])
        self.assertEqual({f["rule"] for f in F["findings"]}, {"repeating-stripes"})


class ПроходПоСнимкам(unittest.TestCase):
    """Замер дизайна идет в браузере фазы 5.5 и ложится в оглавление снимков."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="craft-shots-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, True))
        (self.tmp / "index.html").write_text(ГОЛОВА.format(css="h1{font-size:40px}"), "utf-8")

    def shots(self, craft):
        d = self.tmp / ".superstack" / "shots"
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.json").write_text(json.dumps({"shots": [
            {"screen": "главная", "width": 375, "probe": {"craft": craft}}]}, ensure_ascii=False), "utf-8")

    def run_all(self):
        r = subprocess.run([sys.executable, str(CLI), "all", str(self.tmp), "--json"],
                           capture_output=True, text=True)
        return r.returncode, json.loads(r.stdout)

    def test_page_findings_join_the_report(self):
        self.shots({"findings": {"text-overflow": [{"where": "p", "value": "40px за край"}],
                                 "tap-target": [{"where": "button", "value": "20×20"}],
                                 "contrast-unmeasured": [{"where": "h1", "value": "фон картинка"}]}})
        код, отчет = self.run_all()
        self.assertEqual(код, 2, "текст за краем экрана не держит сдачу")
        правила = {f["rule"] for f in отчет["findings"]}
        self.assertEqual(правила, {"text-overflow", "tap-target"})
        self.assertEqual(отчет["unmeasured"][0]["rule"], "contrast-unmeasured",
                         "неизмеренный контраст выдан за «чисто» или за находку")

    def test_stress_overflow_is_a_warning_with_its_screen(self):
        d = self.tmp / ".superstack" / "shots"
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.json").write_text(json.dumps({"shots": [
            {"screen": "главная", "width": 375, "probe": {
                "craft": {"findings": {}},
                "craft_stress": {"findings": {"text-overflow": [{"where": "span.name", "value": "368px за край"}],
                                              "contrast": [{"where": "p", "value": "1.1:1"}]}}}}]},
            ensure_ascii=False), "utf-8")
        код, отчет = self.run_all()
        self.assertEqual(код, 0, "переполнение на выдуманных данных задержало сдачу")
        F = [f for f in отчет["findings"] if f["rule"] == "stress-overflow"]
        self.assertEqual(len(F), 1)
        self.assertIn("стресс-данные", F[0]["file"])
        self.assertNotIn("contrast", {f["rule"] for f in отчет["findings"]},
                         "контраст на подмененном тексте засчитан как настоящий")

    def test_contrast_below_three_warns_and_above_is_advice(self):
        self.shots({"findings": {"contrast": [{"where": "p.a", "value": "2.40:1"},
                                              {"where": "p.b", "value": "3.21:1"}]}})
        код, отчет = self.run_all()
        self.assertEqual(код, 0, "контраст держит сдачу, хотя после замера на сайтах он предупреждение")
        уровни = {f["where"].split()[0]: (f["rule"], f["level"]) for f in отчет["findings"]}
        self.assertEqual(уровни["p.a"], ("contrast", "warn"))
        self.assertEqual(уровни["p.b"], ("contrast-low", "advice"),
                         "контраст 3.2 у хорошего сайта держит сдачу новичка")

    def test_tap_target_skips_text_links_and_hidden(self):
        self.assertIn("querySelectorAll('button,input,select,textarea,[role=button]')", cc.ЗАМЕР)
        self.assertIn("r.width <= 2 || r.height <= 2", cc.ЗАМЕР)

    def test_contrast_reads_the_painted_stack_not_ancestors(self):
        self.assertIn("document.elementsFromPoint(x, y)", cc.ЗАМЕР,
                      "фон текста ищется по предкам: картинка позади текста не видна")
        self.assertIn("IMG|VIDEO|CANVAS|PICTURE|IFRAME", cc.ЗАМЕР)

    def test_validated_rules_record_why_they_were_lowered(self):
        R = cc.каталог()
        for правило in ("contrast", "contrast-low", "input-zoom", "tight-leading", "body-text-viewport-edge",
                        "nested-cards", "tap-target", "layout-shift"):
            self.assertIn("10 хороших сайтах", R[правило].get("changed", ""), правило)

    def test_no_shots_is_not_clean(self):
        код, отчет = self.run_all()
        self.assertEqual(код, 1, "без снимков половина правил не мерилась, а итог «чисто»")
        self.assertIn("shots", отчет)

    def test_stress_skips_labels_and_fixed_copy(self):
        self.assertTrue(cc.СТРЕСС.startswith("/*superstack-stress*/"))
        self.assertIn("textTransform === 'uppercase'", cc.СТРЕСС)
        self.assertIn("nav,header,footer,button,label", cc.СТРЕСС)

    def test_probe_is_labelled_and_names_only_catalog_rules(self):
        import re
        self.assertTrue(cc.ЗАМЕР.startswith("/*superstack-craft*/"))
        R = cc.каталог()
        for правило in set(re.findall(r"add\('([a-z-]+)'", cc.ЗАМЕР)) - cc.НЕ_ИЗМЕРЕНО:
            self.assertIn(правило, R, правило)
        self.assertTrue(cc.CLS_НАБЛЮДАТЕЛЬ.startswith("/*superstack-cls*/"))
        self.assertIn("hadRecentInput", cc.CLS_НАБЛЮДАТЕЛЬ,
                      "сдвиг после действия человека засчитан как прыжок макета")


class ГалочкаСогласия(unittest.TestCase):
    """Замер 07.12.2026: квадратик согласия 44 px, крупнее подписи. Правило
    «нажимаемое 44» строитель выполнил размером квадратика, потому что проверка
    мерила сам квадратик, а палец попадает в подпись."""

    def test_rule_says_tap_zone_is_the_label(self):
        правила = " ".join(json.loads((PKG / "data" / "craft-rules.json")
                                      .read_text("utf-8"))["rules"])
        self.assertIn("зона нажатия (label вокруг квадратика и подписи)", правила)
        self.assertIn("квадратик 18-24 px", правила)

    def test_probe_measures_label_zone_and_flags_big_box(self):
        self.assertIn("e.labels", cc.ЗАМЕР, "зона нажатия галочки не берётся из подписи")
        self.assertIn("const r = галка(e) ? зона(e) : e.getBoundingClientRect();", cc.ЗАМЕР)
        self.assertIn("add('checkbox-oversized'", cc.ЗАМЕР)
        self.assertIn("r.height > 32 || r.height > fs * 2", cc.ЗАМЕР)
        self.assertEqual(cc.каталог()["checkbox-oversized"]["level"], "warn")


@unittest.skipUnless(os.environ.get("SUPERSTACK_REAL_BROWSER") == "1",
                     "настоящий браузер — SUPERSTACK_REAL_BROWSER=1")
class ГалочкаВНастоящемБраузере(unittest.TestCase):
    def мерить(self, тело: str) -> dict:
        import re
        import subprocess
        import tempfile
        sys.path.insert(0, str(PKG / "tools"))
        import shots
        html = ("<!doctype html><html lang=ru><head><meta charset=utf-8>"
                "<meta name=viewport content='width=device-width'></head>"
                f"<body style='font:16px sans-serif'>{тело}<pre id=out></pre><script>"
                f"Promise.resolve({cc.ЗАМЕР}).then(v => document.getElementById('out')"
                ".textContent = 'RESULT' + JSON.stringify(v));</script></body></html>")
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "p.html"
            f.write_text(html, "utf-8")
            p = subprocess.run([shots.найти_браузер(), "--headless=new", "--disable-gpu",
                                f"--user-data-dir={d}/u", "--window-size=375,800",
                                "--virtual" "-time-bud" "get=3000", "--dump-dom", f.as_uri()],
                               capture_output=True, text=True, timeout=60)
        m = re.search(r"RESULT(\{.*?\})</pre>", p.stdout, re.S)
        self.assertIsNotNone(m, p.stderr[-300:])
        return json.loads(m.group(1).replace("&amp;", "&").replace("&lt;", "<")
                          .replace("&gt;", ">"))["findings"]

    def test_big_box_flagged_small_box_in_label_clean_bare_box_tap(self):
        метка = ("<label style='display:flex;gap:12px;align-items:center;min-height:44px;"
                 "width:300px'><input type=checkbox style='width:{0}px;height:{0}px;margin:0'>"
                 "<span>Согласен</span></label>")
        self.assertIn("checkbox-oversized", self.мерить(метка.format(44)))
        чисто = self.мерить(метка.format(20))
        self.assertNotIn("checkbox-oversized", чисто)
        self.assertNotIn("tap-target", чисто, "квадратик 20 px в подписи 44 px ругается за размер")
        self.assertIn("tap-target", self.мерить("<input type=checkbox style='width:16px;height:16px'>"))


class ЗнаниеВФазах(unittest.TestCase):
    """Правила источников доходят до строителя и до выбора направления."""

    def test_builder_rules_carry_motion_touch_text_and_cyrillic(self):
        d = json.loads((PKG / "data" / "craft-rules.json").read_text("utf-8"))
        текст = "\n".join(d["rules"])
        for кусок in ("cubic-bezier(0.23, 1, 0.32, 1)", "никогда ease-in",
                      "(hover: hover) and (pointer: fine)", "scale(0.97)",
                      "мягче, но не ноль", "100dvh", "65-75 знаков", "4.5:1",
                      "градиентный текст", "кириллиц"):
            self.assertIn(кусок, текст, кусок)
        self.assertIn("Paul Bakaus", d["about"])
        self.assertIn("Emil Kowalski", d["about"])

    def test_direction_picks_boldness_by_mode_and_theme_by_scene(self):
        t = (PKG / "skills" / "go" / "phases" / "direction.md").read_text("utf-8")
        self.assertIn("Смелость по режиму", t)
        self.assertIn("Тема — из сцены", t)


class Атрибуция(unittest.TestCase):
    """Чужие правила едут вместе с авторами и лицензиями во все пакеты."""

    def test_notice_and_licenses_are_in_the_plugin(self):
        notice = (PKG / "NOTICE.md").read_text("utf-8")
        for кусок in ("Copyright 2025 Paul Bakaus", "Copyright (c) 2026 Emil Kowalski",
                      "2c8eadf", "f2a50de", "Что изменено", "не относятся"):
            self.assertIn(кусок, notice, кусок)
        apache = (PKG / "licenses" / "Apache-2.0-impeccable.txt").read_text("utf-8")
        self.assertIn("Apache License", apache)
        self.assertIn("Copyright 2025 Paul Bakaus", apache)
        mit = (PKG / "licenses" / "MIT-emil-kowalski.txt").read_text("utf-8")
        self.assertIn("Copyright (c) 2026 Emil Kowalski", mit)
        self.assertIn("Permission is hereby granted", mit)

    def test_antigravity_and_deepseek_packages_carry_notice_and_licenses(self):
        import importlib.util
        for имя in ("agy_package", "dsh_package"):
            with self.subTest(пакет=имя):
                spec = importlib.util.spec_from_file_location(имя, PKG / "tools" / f"{имя}.py")
                мод = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(мод)
                tmp = Path(tempfile.mkdtemp(prefix="pkg-"))
                self.addCleanup(lambda t=tmp: shutil.rmtree(t, True))
                мод.собрать(tmp / "пакет")
                self.assertTrue((tmp / "пакет" / "NOTICE.md").is_file())
                self.assertTrue((tmp / "пакет" / "licenses" / "Apache-2.0-impeccable.txt").is_file())
                self.assertTrue((tmp / "пакет" / "licenses" / "MIT-emil-kowalski.txt").is_file())

    def test_readme_points_to_notice_in_every_language(self):
        корень = PKG.parent.parent
        for f in ("README.md", "README.en.md", "README.es.md", "README.zh.md"):
            self.assertIn("plugins/superstack/NOTICE.md", (корень / f).read_text("utf-8"), f)

    def test_derived_files_say_what_they_are_based_on(self):
        for f in ("tools/craft_check.py", "data/design-checks.json", "data/craft-rules.json"):
            текст = (PKG / f).read_text("utf-8")[:3000]
            self.assertIn("Paul Bakaus", текст, f)
            self.assertIn("Emil Kowalski", текст, f)


class ImpeccableСнаружи(unittest.TestCase):
    """Если Impeccable уже стоит, его проверка идет вторым взглядом."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="craft-ext-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, True))
        self.proj = self.tmp / "proj"
        self.proj.mkdir()
        (self.proj / "index.html").write_text(ГОЛОВА.format(css="h1{font-size:40px}"), "utf-8")
        d = self.proj / ".superstack" / "shots"
        d.mkdir(parents=True)
        (d / "index.json").write_text(json.dumps({"shots": [{"screen": "г", "width": 375,
                                      "probe": {"craft": {"findings": {}}}}]}), "utf-8")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()

    def run_all(self, path):
        env = {**os.environ, "PATH": f"{self.bin}:{path}", "HOME": str(self.tmp)}
        r = subprocess.run([sys.executable, str(CLI), "all", str(self.proj), "--json"],
                           capture_output=True, text=True, env=env, cwd=str(self.tmp))
        return r.returncode, json.loads(r.stdout)

    def test_installed_impeccable_runs_without_telemetry_and_code_2_means_findings(self):
        журнал = self.tmp / "env.txt"
        exe = self.bin / "impeccable"
        exe.write_text("#!/bin/sh\n"
                       f'if [ "$1" = "--version" ]; then echo 4.13.1; exit 0; fi\n'
                       f'echo "$DO_NOT_TRACK $IMPECCABLE_NO_TELEMETRY" > "{журнал}"\n'
                       'echo \'[{"antipattern": "side-tab"}, {"antipattern": "gradient-text"}]\'\n'
                       "exit 2\n", "utf-8")
        exe.chmod(0o755)
        код, отчет = self.run_all("/usr/bin:/bin")
        self.assertEqual(код, 0, "чужая проверка задержала сдачу")
        вн = отчет["external"]
        self.assertTrue(вн["ok"], "код 2 Impeccable прочитан как сбой")
        self.assertEqual(вн["count"], 2)
        self.assertEqual(вн["version"], "4.13.1")
        self.assertEqual(журнал.read_text().split(), ["1", "1"], "телеметрия не выключена")

    def test_not_installed_means_nothing_offered(self):
        код, отчет = self.run_all("/usr/bin:/bin")
        self.assertEqual(код, 0)
        self.assertNotIn("external", отчет)


class ВкусПроекта(unittest.TestCase):
    """Правило вкуса пишется только после «да» человека и доходит до строителя."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="taste-"))
        self.addCleanup(lambda: shutil.rmtree(self.tmp, True))
        self.state = self.tmp / "state"
        self.p = self.tmp / "proj"
        (self.p / ".superstack" / "design").mkdir(parents=True)
        self.env = mock.patch.dict(os.environ, {"SUPERSTACK_STATE_DIR": str(self.state)})
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_cli(self, *a):
        return subprocess.run([sys.executable, str(CLI), *a], capture_output=True, text=True,
                              env={**os.environ, "SUPERSTACK_STATE_DIR": str(self.state)})

    def test_rule_needs_his_yes_and_reaches_the_builder(self):
        import said
        r = self.run_cli("taste", str(self.p), "--rule", "заголовки крупные, без тонких начертаний",
                         "--quote", "да, запомни")
        self.assertEqual(r.returncode, 1, "правило вкуса записано без «да» человека")
        said._дописать(self.p, {"kind": "user", "text": "Да, запомни это для проекта"})
        r = self.run_cli("taste", str(self.p), "--rule", "заголовки крупные, без тонких начертаний",
                         "--quote", "да, запомни")
        self.assertEqual(r.returncode, 0, r.stderr)
        sys.path.insert(0, str(PKG / "tools"))
        import design_context
        with mock.patch.object(design_context.design_pull, "_токены", return_value={}), \
             mock.patch.object(design_context.design_pull, "артборды", return_value={}), \
             mock.patch.object(design_context.design_pull, "намерение", return_value={}):
            блок = design_context.блок(self.p / ".superstack" / "design")
        self.assertIn("заголовки крупные, без тонких начертаний", блок,
                      "утвержденное правило вкуса не дошло до строителя")

    def test_change_skill_asks_before_writing(self):
        t = (PKG / "skills" / "change" / "SKILL.md").read_text("utf-8")
        self.assertIn("craft_check.py\" taste", t)
        self.assertIn("только после его «да»", t)
