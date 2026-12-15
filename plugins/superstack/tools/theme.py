#!/usr/bin/env python3
"""SUPERSTACK — тема из утверждённых токенов и сверка цветов в коде продукта.

Зачем. Дизайн проверялся на досках, а продукт — нет. Строитель набирал цвета
руками и мог покрасить всё иначе, и код возврата этого не замечал: готовый
продукт выглядел не так, как утверждённый дизайн, и об этом никто не говорил.

  python3 theme.py <корень> --build [--json]
      пишет `<каталог дизайна>/theme.css`: переменные `:root` по закреплённой
      таблице `data/theme-vars.json` (роль → имя), и дописывает в планку
      проекта ворота «тема», если у продукта есть интерфейс;
  python3 theme.py <корень> [--json]
      сверяет исходники интерфейса (*.css *.html *.jsx *.tsx *.vue *.svelte
      *.astro) с токенами: цвет вне токенов, цвет токена числом вместо
      переменной, класс готовой палитры библиотеки, третье семейство шрифта.

  код 0 — всё из темы; код 1 — расхождение, с адресом «файл:строка»;
  код 2 — сверять нечего (нет токенов или исходников интерфейса) либо роли
          нет в таблице имён; код 3 — ошибка вызова.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import design_pull  # noqa: E402
import progress  # noqa: E402

OK, DIFF, NOTHING, CALL = 0, 1, 2, 3
ТАБЛИЦА = Path(__file__).resolve().parent.parent / "data" / "theme-vars.json"
ТЕМА = "theme.css"
РАСШИРЕНИЯ = (".css", ".html", ".jsx", ".tsx", ".vue", ".svelte", ".astro")
ПРОПУСК = {"node_modules", "dist", "build", ".git", ".superstack", ".next",
           "__pycache__"}
ВОРОТА = {"name": "тема", "builtin": "theme",
          "why": "цвета и шрифты продукта взяты из утверждённого дизайна"}

#: Перед `#` эти знаки значат «не цвет»: `&#123;` — символ, `.#поле` — поле
#: класса, `href="#о-нас"` — якорь.
_НЕ_ЦВЕТ = re.compile(r"(?:&|\.|\w|href=[\"']?|src=[\"']?|url\([\"']?)$", re.I)


def таблица() -> dict:
    return json.loads(ТАБЛИЦА.read_text("utf-8"))


def каталог(root: Path) -> Path:
    data = progress.load(root / ".superstack" / "state.json")
    заявлен = str(data.get("design_dir") or "").strip()
    if not заявлен:
        return root / ".superstack" / "design"
    p = Path(заявлен)
    return p if p.is_absolute() else root / p


def собрать(root: Path) -> dict:
    """Тема из токенов. Роль без имени в таблице — код 2 с её названием."""
    d = каталог(root)
    токены = design_pull._токены(d, None)
    if токены is None:
        return {"code": NOTHING, "lines": ["нет утверждённых цветов: тему собирать не из чего"]}
    имена = таблица()["vars"]
    роли = [р for р in design_pull.РОЛИ + design_pull.НЕОБЯЗАТЕЛЬНЫЕ if р in токены]
    нет = [р for р in токены if р not in имена]
    if нет:
        return {"code": NOTHING, "lines": [f"для цвета «{нет[0]}» нет имени переменной в теме"]}
    строки = ["/* Тема из утверждённого дизайна (tokens.json). Собрана кодом: правь",
              "   цвет через перекраску дизайна, а не здесь. */", ":root {"]
    for роль in роли:
        строки.append(f"  {имена[роль]}: {токены[роль]};")
    строки.append("}")
    atomic_store.записать(d / ТЕМА, "\n".join(строки) + "\n")
    _ворота(root)
    return {"code": OK, "lines": [f"тема собрана: {len(роли)} цветов"],
            "file": str(d / ТЕМА)}


def _ворота(root: Path) -> None:
    """Ворота «тема» в планке проекта: один раз и только у продукта со страницами."""
    if progress.load(root / ".superstack" / "state.json").get("has_ui") is False:
        return
    f = root / ".superstack" / "bar.json"
    try:
        планка = json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        return
    ворота = планка.get("gates") or []
    if any(g.get("builtin") == "theme" for g in ворота):
        return
    atomic_store.записать_json(f, {**планка, "gates": ворота + [ВОРОТА]})


def исходники(root: Path) -> list:
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(x for x in dirnames if x not in ПРОПУСК)
        for name in sorted(filenames):
            if name.lower().endswith(РАСШИРЕНИЯ) and name != ТЕМА:
                out.append(Path(dirpath) / name)
    return out


def _палитра() -> re.Pattern:
    п = таблица()["palette"]
    return re.compile(r"(?<![\w-])(?:%s)-(?:%s)-(?:%s)(?![\w-])" % (
        "|".join(map(re.escape, sorted(п["utilities"], key=len, reverse=True))),
        "|".join(п["families"]), "|".join(п["shades"])))


def сверить(root: Path) -> dict:
    """Расхождения кода продукта с утверждённым дизайном, с адресами."""
    токены = design_pull._токены(каталог(root), None)
    if токены is None:
        return {"code": NOTHING, "issues": [],
                "lines": ["нет утверждённых цветов: сверять код не с чем"]}
    файлы = исходники(root)
    if not файлы:
        return {"code": NOTHING, "issues": [],
                "lines": ["в проекте нет файлов интерфейса: сверять нечего"]}
    свои = {design_pull.нормальный(v) for v in токены.values() if isinstance(v, str)}
    имена = таблица()["vars"]
    переменные = {design_pull.нормальный(v): f"var({имена[р]})"
                  for р, v in токены.items() if isinstance(v, str) and р in имена}
    палитра = _палитра()
    находки, весь = [], []
    for f in файлы:
        текст = f.read_text("utf-8", errors="replace")
        весь.append(текст)
        адрес = f.relative_to(root).as_posix()
        for n, строка in enumerate(текст.splitlines(), 1):
            for шаблон in (design_pull._HEX, design_pull._ФУНК):
                for m in шаблон.finditer(строка):
                    if шаблон is design_pull._HEX and (
                            _НЕ_ЦВЕТ.search(строка[:m.start()])
                            or re.match(r"[\w-]", строка[m.end():m.end() + 1])):
                        # `#fade-in {` — селектор, а не цвет.
                        continue
                    вид = "hardcoded" if design_pull.нормальный(m.group(0)) in свои else "foreign"
                    находка = {"kind": вид, "file": адрес, "line": n, "value": m.group(0)}
                    замена = переменные.get(design_pull.нормальный(m.group(0)))
                    if вид == "hardcoded" and замена:
                        находка["use"] = замена
                    находки.append(находка)
            for m in палитра.finditer(строка):
                находки.append({"kind": "palette", "file": адрес, "line": n,
                                "value": m.group(0)})
    шрифты = design_pull.шрифты("\n".join(весь))["обычные"]
    if len(шрифты) > design_pull.СЕМЕЙСТВ:
        находки.append({"kind": "fonts", "file": "", "line": 0,
                        "value": ", ".join(шрифты)})
    строки = [_фраза(x) for x in находки] or ["цвета и шрифты продукта из утверждённого дизайна"]
    if находки:
        строки.append(_что_делать(каталог(root), root, переменные, находки))
    return {"code": DIFF if находки else OK, "issues": находки, "lines": строки}


def _что_делать(папка: Path, root: Path, переменные: dict, находки: list) -> str:
    """Один абзац: чем заменить найденное. Без него искали по исходнику, как
    называются переменные темы и откуда их брать."""
    тема = папка / ТЕМА
    try:
        тема_есть = тема.is_file()
        путь = тема.relative_to(root).as_posix()
    except ValueError:
        путь = str(тема)
    шаги = []
    if not тема_есть:
        шаги.append("тема ещё не собрана: theme.py . --build")
    шаги.append(f"подключи {путь} до своих стилей (в css: @import \"{путь}\"; в html: "
                f"<link rel=\"stylesheet\" href=\"{путь}\">; для сайта, который отдаёт "
                "одну папку, скопируй блок :root из theme.css в начало styles.css)")
    if переменные:
        шаги.append("замена: " + ", ".join(f"{ц} -> {v}" for ц, v in
                                           sorted(переменные.items())))
    if any(x["kind"] == "foreign" for x in находки):
        шаги.append("цвет вне дизайна: либо возьми ближайший из замен выше, либо "
                    "попроси человека добавить его в дизайн")
    return "что делать: " + "; ".join(шаги)


def _фраза(x: dict) -> str:
    где = f"{x['file']}:{x['line']}"
    if x["kind"] == "foreign":
        return f"в файлах стоит цвет, которого нет в утверждённом дизайне: {где} ({x['value']})"
    if x["kind"] == "hardcoded":
        return f"цвет из дизайна вписан числом, а не взят из темы: {где} ({x['value']})"
    if x["kind"] == "palette":
        return f"цвет взят из готовой палитры мимо дизайна: {где} ({x['value']})"
    return f"шрифтов больше двух: {x['value']}"


def main(argv: list) -> int:
    progress.halt_if_paused()
    plain = [a for a in argv if not a.startswith("--")]
    stray = [a for a in argv if a.startswith("--") and a not in ("--build", "--json")]
    if len(plain) != 1 or stray or not Path(plain[0]).is_dir():
        print("вызов: theme.py <корень> [--build] [--json]", file=sys.stderr)
        return CALL
    root = Path(plain[0])
    итог = собрать(root) if "--build" in argv else сверить(root)
    if "--json" in argv:
        print(json.dumps(итог, ensure_ascii=False))
    else:
        print("\n".join(итог["lines"]))
    return итог["code"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
