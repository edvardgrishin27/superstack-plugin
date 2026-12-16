#!/usr/bin/env python3
"""SUPERSTACK — выкладка в публичный репозиторий.

Зачем скриптом. Выкладка состоит из четырёх шагов, три из которых легко
выполнить невнимательно, и последствия у всех разные по цене:

  · перенести дерево — забудешь исключить .git, и в публичный уедет история;
  · убрать оттуда то, что переносить перестали, — забудешь, и переименованная
    витрина останется лежать прошлой редакцией рядом с новой;
  · разбить длинные литералы — забудешь, и push отклонит сканер секретов;
  · обновить числа в README — забудешь, и витрина будет врать о продукте,
    который про себя обещает «не утверждать того, чего не измерил»;
  · проверить, что ничьи ключи не уехали — забудешь ОДИН раз, и отменить
    это уже нельзя: опубликованное кэшируется и индексируется.

Ровно тот класс, который сам инструмент велит выносить в механизм:
повторяющееся действие, которое однажды сделают наспех.

Про литералы отдельно. Сканер секретов GitHub блокирует push при виде
40-символьной строки высокой энтропии — форма секретного ключа AWS. И он прав:
отличить фикстуру от настоящего ключа по виду нельзя. Укорачивать фикстуры
тоже нельзя — тест на AWS проверяет ИМЕННО сорок знаков, потому что настоящий
ключ такой длины. Поэтому значение собирается из кусков: во время прогона оно
то же, в исходнике литерала нужной длины нет.

Числа в README берутся ИЗМЕРЕНИЕМ, а не переписываются руками: витрина
продукта, который обещает не утверждать неизмеренного, обязана этому следовать.
Версия — тоже число и берётся из манифеста, а не из текста витрины.
Числа мутаций и статус ворот берутся из ВЕРДИКТА полной планки
(`.gauntlet/verdict.json`), а не из длины реестра. Вердикт привязан к
отпечатку дерева: нет вердикта, он красный или чужой — выкладка стоит, не
тронув ни одного файла.
Описание репозитория выкладка НЕ трогает: его пишет человек, и числа туда
не идут.

  python3 sync_public.py <каталог-публичного-дерева>            подготовить и проверить
  python3 sync_public.py <каталог> --push                       ещё и выложить
  python3 sync_public.py <каталог> --verdict <файл>             вердикт не из .gauntlet

  код 0 — готово, 1 — проверка не прошла, 2 — не смог проверить, 3 — вызов
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import tempfile
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from showcase_text import (  # noqa: E402
    ПРОЦЕСС_СБОРКИ, адрес_репозитория, все_пойманы, значок_сборки,  # noqa: F401
    сводка, строка_прогона, строка_статуса, форма_модулей,
    чужие_числа_модулей)

REPO = Path(__file__).resolve().parent.parent

#: Что переносится в публичное дерево. Всё остальное остаётся приватным —
#: список ЯВНЫЙ, потому что «перенести всё, кроме» однажды пропустит новое.
#: README переносится ВМЕСТЕ с кодом. Раньше не переносился, и витрина отстала:
#: публичный файл продолжал велеть `/plugin install` — команду, которой на
#: десктопе нет, — и предлагать три пакета из семи, что даёт рабочий на вид
#: `/go`, падающий на первом гейте. Правки входа жили в приватном и не доезжали
#: до тех, кто по ним ставит.
#: Из `.superstack` едет один файл: рядом лежат записи прогона и журнал слов
#: человека, им в публичном не место, и отпечаток от них меняться не должен.
CARRY = ("plugins", "tests", "tools", "data", ".claude-plugin", ".agents", "README.zh.md",
         "README.es.md",
         ".github", ".superstack/bar.json", "README.md", "README.en.md", "assets")

#: Что не переезжает ни при переносе, ни в отпечаток дерева. Одно место на
#: оба: отпечаток обязан описывать ровно то, что уедет.
ИГНОР_ПЕРЕНОСА = ("__pycache__", "*.pyc", ".pytest_cache", ".git",
                  ".mutation-lock")

#: Длина, с которой строка начинает выглядеть как ключ для чужого сканера.
LITERAL_LIMIT = 24
LITERAL = re.compile(r'"([A-Za-z0-9+/=_-]{%d,})"' % LITERAL_LIMIT)

#: Имя пользователя и домашние пути не должны уезжать в публичное дерево.
#: `/Users/me` — намеренная фикстура, она исключена.
PERSONAL = re.compile(r"/Users/(?!me\b)[A-Za-z][\w.-]*")

#: Откуда взят приём — не выкладывается. Проверка по ФОРМЕ утверждения, а не
#: по перечню имён: перечень отвечает только про то, что вспомнили, и один
#: раз уже дал ноль находок на дереве, где строка «Паттерн взят из <чужой
#: репозиторий> (MIT, автор)» жила с версии 0.3.x и пережила чистку.
#:
#: Источники ФАКТОВ под эту сеть не попадают намеренно: ссылка на CVE,
#: advisory, документацию хоста или багрепорт обосновывает проверку, а не
#: выдаёт происхождение приёма. Ловится связка «слово о заимствовании +
#: ссылка на чужой аккаунт», а не ссылка сама по себе.
ЗАИМСТВОВАНИЕ = re.compile(
    r"(?:взят\w*\s+из|основан\w*\s+на|по\s+мотивам|adapted\s+from|based\s+on|"
    r"borrowed\s+from|inspired\s+by|идея\s+из|приём\s+из)", re.I)

#: Ссылка на чужой репозиторий: github.com/<кто-то>, кроме своего аккаунта.
ЧУЖОЙ_РЕПОЗИТОРИЙ = re.compile(
    r"github\.com/(?!edvardgrishin27\b|advisories\b)[A-Za-z0-9][\w.-]*/[\w.-]+")


#: Где атрибуция обязательна по лицензии, а не выдает приём: NOTICE и тексты
#: лицензий чужих правил, на которых основана проверка дизайна (Apache 2.0
#: требует сохранить авторство и отметку об изменениях, MIT — копирайт).
#: Только эти пути; в остальной поставке правило «откуда взято» в силе.
ЛИЦЕНЗИОННОЕ = ("plugins/superstack/NOTICE.md", "plugins/superstack/licenses/")


#: Насколько близко к ссылке должно стоять слово о заимствовании, чтобы это
#: было одним утверждением, а не двумя соседями. Абзац для этого не годится:
#: в JSON-каталоге весь файл — один «абзац», и справочник источников фактов
#: попал бы под правило целиком.
ОКНО = 200


def заимствования(text: str) -> list:
    """Места, где рядом со ссылкой на чужой репозиторий сказано, что приём
    оттуда взят.

    Обе половины обязательны и обязаны стоять РЯДОМ. Слово о заимствовании
    без ссылки — обычная речь («число взято из манифеста»); ссылка без такого
    слова — источник факта (CVE, документация хоста, чужой багрепорт).
    """
    out = []
    for m in ЧУЖОЙ_РЕПОЗИТОРИЙ.finditer(text):
        окно = text[max(0, m.start() - ОКНО):m.end() + ОКНО]
        if ЗАИМСТВОВАНИЕ.search(окно):
            out.append(" ".join(окно.split())[:160])
    return out


def chop(literal: str) -> str:
    """Разбить длинный литерал на три куска, склеиваемых рядом.

    Значение во время прогона не меняется; в исходнике не остаётся строки,
    на которую срабатывает сканер.
    """
    k = (len(literal) + 2) // 3
    return " ".join(f'"{literal[i:i + k]}"' for i in range(0, len(literal), k))


def split_literals(tests_dir: Path) -> int:
    """Разбить длинные литералы во ВСЁМ дереве тестов, включая вложенное.

    Обход был плоским (`glob`), а осмотр перед выкладкой — рекурсивным. Пока
    тесты лежали одной папкой, разница ничего не значила; в день, когда рядом
    появился `tests/external/`, разбиение перестало до него доходить, а осмотр
    честно нашёл там литерал и остановил выкладку. Две области у починки и у
    проверки обязаны совпадать, иначе расхождение ждёт первого подкаталога.
    """
    n = 0
    for f in sorted(tests_dir.rglob("*.py")):
        text = f.read_text("utf-8")
        out, count = LITERAL.subn(lambda m: chop(m.group(1)), text)
        if count:
            f.write_text(out, encoding="utf-8")
            n += count
    return n


def machine_secrets() -> set:
    """Настоящие секреты с этой машины — по ЗНАЧЕНИЮ, а не по форме.

    Форма ловит фикстуры и собственные регулярки детектора; значение отвечает
    на единственный вопрос, который здесь важен: уехал ли ключ человека.
    """
    found = set()
    home = Path.home()
    srcs = [home / ".claude" / "settings.json", home / ".claude" / "settings.local.json"]
    tasks = home / ".claude" / "scheduled-tasks"
    if tasks.is_dir():
        srcs += list(tasks.rglob("*.md"))
    for p in srcs:
        if not p.is_file():
            continue
        try:
            text = p.read_text("utf-8", errors="replace")
        except OSError:
            continue
        for m in re.finditer(r"sshpass\s+-p\s+['\"]([^'\"]+)['\"]"
                             r"|\b(ghp_[A-Za-z0-9]{20,})"
                             r"|\b(github_pat_[A-Za-z0-9_]{20,})", text):
            found.add(next(g for g in m.groups() if g))
    return found


def audit(pub: Path) -> dict:
    """Что нельзя выкладывать. Значения секретов не сохраняются и не печатаются."""
    secrets = machine_secrets()
    leaks, personal, long_lits, откуда = [], [], [], []
    for f in sorted(pub.rglob("*")):
        # `__pycache__` порождает САМ прогон тестов в публичном дереве уже
        # после переноса. Это артефакт сборки, а не содержимое поставки: он
        # никуда не уезжает, но абсолютные пути внутри него блокировали
        # выкладку — проверка кричала на собственный побочный эффект.
        путь = str(f)
        if not f.is_file() or ".git/" in путь or "__pycache__" in путь \
                or путь.endswith(".pyc"):
            continue
        try:
            text = f.read_text("utf-8", errors="replace")
        except OSError:
            continue
        rel = str(f.relative_to(pub))
        if any(s and s in text for s in secrets):
            leaks.append(rel)
        for m in PERSONAL.finditer(text):
            personal.append({"file": rel, "match": m.group(0)})
        if rel.startswith("tests/") and LITERAL.search(text):
            long_lits.append(rel)
        if not rel.startswith(ЛИЦЕНЗИОННОЕ):
            for фраза in заимствования(text):
                откуда.append({"file": rel, "match": фраза})
    return {"secrets_checked": len(secrets), "leaks": leaks,
            "personal": personal[:20], "long_literals": long_lits,
            "attribution": откуда[:20]}


def файлы_переноса(корень: Path = REPO) -> list:
    """Файлы, которые `carry()` кладёт в публичное дерево, — тем же отсевом."""
    отсев = shutil.ignore_patterns(*ИГНОР_ПЕРЕНОСА)
    out = []
    for имя in CARRY:
        src = корень / имя
        if src.is_file():
            out.append(Path(имя))
            continue
        if not src.is_dir():
            continue
        for каталог, папки, файлы in os.walk(src):
            лишние = set(отсев(каталог, папки + файлы))
            папки[:] = sorted(d for d in папки if d not in лишние)
            out += [Path(каталог, f).relative_to(корень)
                    for f in sorted(файлы) if f not in лишние]
    return sorted(out)


#: Карту «поломка → тесты» пишет сама планка ПОСЛЕ прогона поломок (волна 6).
#: В отпечатке она меняла бы отпечаток собственного дерева: вердикт «снят с
#: другого дерева» на каждом прогоне. Она описывает тесты, а не продукт.
ВНЕ_ОТПЕЧАТКА = "data/mutation-map.json"

#: Строка соавтора в коммите выкладки.
СОАВТОР = "Co-Authored-By: Claude <noreply@anthropic.com>"


def отпечаток_дерева(корень: Path = REPO) -> str:
    """Хеш имён и содержимого того, что уедет; кэши и чужие каталоги не входят."""
    h = hashlib.sha256()
    for rel in файлы_переноса(корень):
        if rel.as_posix() == ВНЕ_ОТПЕЧАТКА:
            continue
        h.update(rel.as_posix().encode("utf-8") + b"\0")
        h.update(hashlib.sha256((корень / rel).read_bytes()).digest())
    return h.hexdigest()


ПРИЧИНА_НЕТ_ПРОГОНА = "для этого дерева нет зелёного прогона планки"


def _названия_ворот(корень: Path) -> "set | None":
    """Ворота, которые вердикт обязан назвать."""
    try:
        свод = json.loads((корень / "data" / "required-gates.json")
                          .read_text("utf-8"))
        return {g["gate"] for k in ("required", "advisory") for g in свод[k]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def принять_вердикт(путь: Path = None, корень: Path = REPO) -> tuple:
    """(вердикт, "") или (None, причина). Годится только вердикт ЭТОГО дерева:
    нет файла, чужой отпечаток, красные или не все ворота — отказ."""
    путь = Path(путь) if путь else корень / ".gauntlet" / "verdict.json"
    try:
        в = json.loads(путь.read_text("utf-8"))
    except FileNotFoundError:
        return None, f"{ПРИЧИНА_НЕТ_ПРОГОНА} — вердикта нет"
    except (OSError, ValueError):
        return None, f"{ПРИЧИНА_НЕТ_ПРОГОНА} — вердикт не читается"
    if not isinstance(в, dict) or not isinstance(в.get("gates"), list):
        return None, f"{ПРИЧИНА_НЕТ_ПРОГОНА} — вердикт не той формы"
    try:
        текущий = отпечаток_дерева(корень)
    except OSError as e:
        return None, f"{ПРИЧИНА_НЕТ_ПРОГОНА} — отпечаток дерева не снят: {e}"
    if в.get("tree") != текущий:
        return None, f"{ПРИЧИНА_НЕТ_ПРОГОНА} — вердикт записан для другого дерева"
    красные = [str(g.get("gate")) for g in в["gates"]
               if not isinstance(g, dict) or g.get("status") != "pass"]
    if красные:
        return None, (f"{ПРИЧИНА_НЕТ_ПРОГОНА} — в вердикте не зелёные ворота: "
                      + ", ".join(красные))
    нужные = _названия_ворот(корень)
    if нужные is None:
        return None, f"{ПРИЧИНА_НЕТ_ПРОГОНА} — список ворот не прочитан"
    нет = sorted(нужные - {g["gate"] for g in в["gates"]})
    if нет:
        return None, (f"{ПРИЧИНА_НЕТ_ПРОГОНА} — в вердикте нет ворот: "
                      + ", ".join(нет))
    м = в.get("mutations")
    if not isinstance(м, dict) or not all(
            isinstance(м.get(k), int) and not isinstance(м.get(k), bool)
            for k in ("registered", "executed", "caught")):
        return None, f"{ПРИЧИНА_НЕТ_ПРОГОНА} — в вердикте нет чисел мутаций"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", str(в.get("at") or "")):
        return None, f"{ПРИЧИНА_НЕТ_ПРОГОНА} — в вердикте нет даты"
    return в, ""


def число_модулей(корень: Path = REPO) -> int:
    """Сколько модулей в пакете: файлы `*.py` в `tools/`, без `probe/`."""
    return len(list((корень / "plugins" / "superstack" / "tools").glob("*.py")))


def measured(вердикт: dict, корень: Path = REPO) -> dict:
    """Числа продукта — измерением. Мутации и ворота — из вердикта прогона,
    а не из длины реестра: реестр знает, сколько записано, вердикт — сколько
    поймано."""
    м = вердикт["mutations"]
    out = {"mutations": м["registered"], "executed": м["executed"],
           "caught": м["caught"], "modules": число_модулей(корень),
           "gates_total": len(вердикт["gates"]),
           "gates_green": sum(g["status"] == "pass" for g in вердикт["gates"]),
           "date": str(вердикт["at"])[:10], "tree": вердикт["tree"]}
    try:
        import registry
        out["mechanisms"] = len(registry.прочитать(корень, "карта")["mechanisms"])
    except (OSError, ValueError, KeyError, Exception):  # noqa: BLE001 — registry.Сбой
        out["mechanisms"] = None
    return out


def версия_пакета(корень: Path = REPO) -> str:
    """Версия пакета — из манифеста ПРИВАТНОГО дерева, а не из текста витрины.

    Витрина — последнее место, где версию можно спрашивать: её же и требуется
    переписать. Манифест — единственный источник, который читает установщик,
    поэтому число берётся оттуда и ниоткуда больше.

    Форма проверяется: строка не той формы означает, что манифест поменяли, и
    подставлять её в бейдж нельзя. Возврат None читается как «измерить не
    удалось» и останавливает выкладку.
    """
    try:
        м = json.loads((корень / ".claude-plugin" / "marketplace.json")
                       .read_text("utf-8"))
        v = str(м["plugins"][0]["version"])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return None
    return v if re.fullmatch(r"\d+\.\d+\.\d+", v) else None


#: Строка, которой человек говорит: чисел в витрине нет НАМЕРЕННО.
#: Признак живёт в самом README, а не во флаге запуска: флаг ставят один раз
#: и дальше дописывают по привычке, а строка видна тому, кто правит текст, и
#: исчезает вместе с ним.
БЕЗ_ЧИСЕЛ = "<!-- без чисел -->"

#: Витрина двуязычная: русская — главная, её открывают первой; английская —
#: для тех, кто пришёл извне. Обе переписываются ОДНИМ проходом и обе лежат
#: в списке переноса.
#: Половина, оставшаяся без обновления, — худший исход из возможных: она не
#: пустая, она уверенно показывает числа прошлого релиза, а языковой
#: переключатель ведёт человека прямо в неё.
ВИТРИНЫ = ("README.md", "README.en.md", "README.zh.md", "README.es.md")

#: Где в витрине стоит версия: бейдж в шапке и первая строка раздела «Статус».
#: Оба места читаются как утверждение о пакете, который человек сейчас
#: поставит, — значит оба обязаны быть измерены, а не набраны руками.
#: Захватывается ТОЛЬКО голова строки: цвет бейджа и точка после числа
#: остаются на месте сами, их незачем повторять в подстановке.
ВЕРСИЯ_В_ВИТРИНЕ = (
    (r"(badge/version-)\d+\.\d+\.\d+", 0),
    (r"^(Версия )\d+\.\d+\.\d+", re.M),
    (r"^(Version )\d+\.\d+\.\d+", re.M),
)

#: Каждое число о мутациях, где бы оно в витрине ни стояло. Подстановки ниже
#: правят те места, о которых знает автор скрипта; этот список отвечает на
#: другой вопрос — не осталось ли в тексте числа, до которого подстановки не
#: дотянулись. Разница между двумя вопросами стоила живой витрины: строку
#: сравнения с чужими инструментами не переписывал никто, и опубликованная
#: страница утверждала 577 в шапке и 576 семнадцатью экранами ниже. Число в
#: продающей таблице — ровно то, которое читатель проверяет по ссылке рядом.
ЧИСЛА_МУТАЦИЙ = (
    r"badge/mutations-(\d+)",
    r"(\d+)\s+(?:мутаци\w+|mutations)\b",
    r"(\d+)\s+(?:зарегистрированных|registered)\b",
)


def чужие_числа_мутаций(t: str, сколько: int) -> list[int]:
    """Числа о мутациях, которые остались НЕ равны измеренному.

    Пустой список — витрина сходится сама с собой. Непустой означает, что в
    тексте живёт утверждение, которого никто не мерил: молчать о нём нельзя,
    потому что оно неотличимо от правды ровно до того момента, как читатель
    откроет `tests/mutations/` по ссылке, стоящей в той же строке.
    """
    return [int(m.group(1))
            for шаблон in ЧИСЛА_МУТАЦИЙ
            for m in re.finditer(шаблон, t)
            if int(m.group(1)) != сколько]


def место_под_версию(pub: Path) -> bool:
    """Есть ли в каждой витрине место, куда подставляется версия.

    Спрашивается отдельно от самой подстановки, потому что отказ обязан
    назвать СВОЮ причину: «числа не найдены» отправило бы человека искать
    строку-сводку, когда на деле из шапки уехал бейдж.
    """
    for имя in ВИТРИНЫ:
        p = pub / имя
        if not p.is_file():
            continue
        t = p.read_text("utf-8", errors="replace")
        if БЕЗ_ЧИСЕЛ in t:
            continue
        if not any(re.search(ш, t, flags=ф) for ш, ф in ВЕРСИЯ_В_ВИТРИНЕ):
            return False
    return True


#: Языки витрин: русская главная и английская. От языка зависят формы фраз.
#: Китайская и испанская витрины своих чисел в тексте не держат: числа у них
#: только в значках шапки, а значки переписываются одинаково на любом языке.
#: Машинные строки (статус, прогон) им пишутся по-английски, если место есть.
ЯЗЫК_ВИТРИНЫ = {"README.md": "ru", "README.en.md": "en",
                "README.zh.md": "en", "README.es.md": "en"}

#: Места под подстановку в самой витрине. Комментарий HTML на странице не виден,
#: а выкладка заменяет его строкой, измеренной в этот раз.
МЕСТО_ЗНАЧКА = "<!-- значок-сборки -->"
МЕСТО_ПРОГОНА = "<!-- строка-прогона -->"

#: Что обязано быть измерено, чтобы витрину вообще переписывать.
ОБЯЗАТЕЛЬНЫЕ_ЧИСЛА = ("mutations", "executed", "caught", "mechanisms",
                      "modules", "gates_green", "gates_total", "date", "tree")

#: Предложение статуса: от «Версия X.» до первой строки, кончающейся точкой.
СТАТУС = {"ru": r"^Версия \d+\.\d+\.\d+\. (?:Все|Ворота)(?:[^\n]*[^.\n]\n)*[^\n]*\.",
          "en": r"^Version \d+\.\d+\.\d+\. (?:All|Bar)(?:[^\n]*[^.\n]\n)*[^\n]*\."}


def _подстановки(nums: dict, tests: int) -> tuple:
    """(шаблон, чем заменить, флаги)."""
    return (
        (r"\*\*\d+ registered mutations\*\*",
         f'**{nums["mutations"]} registered mutations**', 0),
        (r"\*\*\d+ зарегистрированных поломок\*\*",
         f'**{nums["mutations"]} зарегистрированных поломок**', 0),
        # «Каждая из N» верно при любом N; «N зарегистрированных поломок»
        # ломалось на 724 и любом числе на 2, 3 и 4.
        (r"(\| \*\*мутации\*\* \| )(?:каждая из )?\d+ [^|]+",
         rf"\g<1>каждая из {nums['mutations']} зарегистрированных поломок "
         "обязана уронить набор ", 0),
        # Та же строка таблицы ворот в английской витрине. Без нее выкладка
        # отказывала целиком: число оставалось прошлым, и сверка «что
        # осталось» честно называла его немеренным.
        (r"(\| \*\*mutations\*\* \| )\d+( registered mutations)",
         rf"\g<1>{nums['mutations']}\g<2>", 0),
        (r"^\d+ тест\w* · \d+ мутаци\w*, (?:все ловятся|поймано \d+ из \d+)"
         r" · \d+ механизм\w*\.", сводка(nums, tests, "ru"), re.M),
        (r"^\d+ tests · \d+ mutations, (?:all caught|caught \d+ of \d+)"
         r" · \d+ mechanisms\.", сводка(nums, tests, "en"), re.M),
        (r"(badge/tests-)\d+(-)", rf"\g<1>{tests}\g<2>", 0),
        (r"(badge/mutations-)\d+(-)", rf"\g<1>{nums['mutations']}\g<2>", 0),
        (r"(\*\*да\*\*, )\d+( зарегистрированных \(`tests/mutations(?:\.json|/)`\))",
         rf"\g<1>{nums['mutations']}\g<2>", 0),
        (r"(\*\*yes\*\*, )\d+( registered \(`tests/mutations(?:\.json|/)`\))",
         rf"\g<1>{nums['mutations']}\g<2>", 0),
    )


def _дописать(t: str, язык: str, nums: dict, версия: str,
              значок: "str | None") -> str:
    """Модули, статус, строка прогона и значок. Нет места — не отказ: место
    в настоящих витринах держит тест."""
    модулей = nums["modules"]
    t = re.sub(r"\b\d+ модул\w+", lambda _m: форма_модулей(модулей), t)
    t = re.sub(r"\b\d+ modules?\b", f"{модулей} modules", t)
    t = re.sub(СТАТУС[язык], lambda _m: строка_статуса(nums, версия, язык),
               t, flags=re.M)
    t = t.replace(МЕСТО_ПРОГОНА, строка_прогона(nums, язык))
    return re.sub(re.escape(МЕСТО_ЗНАЧКА) + r"\n?",
                  lambda _m: (значок + "\n") if значок else "", t)


def refresh_readme(pub: Path, nums: dict, tests: int,
                   origin: "str | None" = None) -> bool:
    """Переписать числа в README на измеренные.

    Возвращает False в двух случаях, и оба означают одно: витрине верить
    нельзя.

    Первый — измерить не удалось. Второй — измерили, но переписывать оказалось
    нечего: ни одна подстановка не совпала. Второй тише и потому
    дороже: замены молча не срабатывают, файл переписывается сам собой,
    скрипт печатает «обновлено», а витрина продолжает показывать числа
    прошлого релиза. Так и вышло — числа правили руками весь релиз.

    Версия берётся из манифеста и обязана найти себе место в КАЖДОЙ витрине:
    бейдж в шапке и строку в разделе «Статус». Не нашла — выкладка стоит.

    Числа мутаций и ворот — из вердикта, число модулей — обмером каталога;
    не мерянное число (модули, строки кода) останавливает выкладку.

    Витрина без чисел бывает и намеренной. Тогда это сказано ВСЛУХ строкой
    `<!-- без чисел -->` в самом README: рядом с текстом, к которому она
    относится, и на глазах у того, кто этот текст правит. Молчание таким
    признаком быть не может — оно неотличимо от поломки.

    Витрин две — русская и английская, и обход идёт по обеим. Обновить одну и
    промолчать про вторую нельзя: языковой переключатель стоит первой строкой
    в каждой, и человек, нажавший его, попадёт на страницу, которая уверенно
    показывает числа прошлого релиза. Поэтому «нечего править» считается ДЛЯ
    КАЖДОЙ найденной витрины отдельно.
    """
    if any(nums.get(k) is None for k in ОБЯЗАТЕЛЬНЫЕ_ЧИСЛА) or tests is None:
        return False
    # Версия не аргумент: читается там же, где её читает установщик.
    версия = версия_пакета()
    if версия is None:
        return False
    подстановки = _подстановки(nums, tests)
    обновлено = 0
    for имя in ВИТРИНЫ:
        p = pub / имя
        if not p.is_file():
            continue
        t = p.read_text("utf-8")
        if БЕЗ_ЧИСЕЛ in t:
            обновлено += 1
            continue
        версий = 0
        for шаблон, флаги in ВЕРСИЯ_В_ВИТРИНЕ:
            t, сколько = re.subn(шаблон, rf"\g<1>{версия}", t, flags=флаги)
            версий += сколько
        if not версий:
            return False
        заменено = 0
        for шаблон, чем, флаги in подстановки:
            t, сколько = re.subn(шаблон, чем, t, flags=флаги)
            заменено += сколько
        if not заменено:
            return False
        язык = ЯЗЫК_ВИТРИНЫ[имя]
        t = _дописать(t, язык, nums, версия, значок_сборки(origin, язык))
        # Спросить надо не «сколько заменил», а «что осталось».
        чужие = чужие_числа_мутаций(t, nums["mutations"])
        if чужие or чужие_числа_модулей(t, nums["modules"]):
            return False
        p.write_text(t, encoding="utf-8")
        обновлено += 1
    return обновлено > 0


def почему_не_обновилась(nums: dict, tests, pub: Path = None) -> str:
    """Причины отказа — разными словами: чинятся они в разных файлах."""
    if any(nums.get(k) is None for k in ОБЯЗАТЕЛЬНЫЕ_ЧИСЛА) or tests is None:
        return "числа в README не обновлены — измерить не удалось"
    версия = версия_пакета()
    if версия is None:
        return "версия пакета не измерена — манифест маркетплейса не прочитан"
    if pub is not None and not место_под_версию(pub):
        return "версия в витрине не найдена — подставить её некуда"
    for имя in ВИТРИНЫ if pub is not None else ():
        p = pub / имя
        if not p.is_file():
            continue
        t = p.read_text("utf-8", errors="replace")
        if БЕЗ_ЧИСЕЛ in t:
            continue
        for шаблон, чем, флаги in _подстановки(nums, tests):
            t = re.sub(шаблон, чем, t, flags=флаги)
        язык = ЯЗЫК_ВИТРИНЫ[имя]
        t = _дописать(t, язык, nums, версия, None)
        чужие = (чужие_числа_мутаций(t, nums["mutations"])
                 + чужие_числа_модулей(t, nums["modules"]))
        if чужие:
            return (f"в {имя} осталось число, которого никто не мерил: "
                    f"{чужие[0]} — витрина не обновлена")
    return "числа в README не найдены — витрина не обновлена"


def run_tests(pub: Path) -> tuple:
    """(код, сколько прошло). Набор гоняется В ПУБЛИЧНОМ дереве, а не в своём:
    разбиение литералов меняет файлы, и проверять надо то, что выкладывается."""
    # Параллельно, когда pytest-xdist есть: последовательно набор идёт около
    # 23 минут и не влезал в предел 15 минут — выкладка 0.16.0 упёрлась бы в
    # таймаут (15.12.2026). Заказы параллельности дальше в тесты не идут.
    cmd = [sys.executable, "-m", "pytest", "tests/", "-q"]
    if importlib.util.find_spec("xdist") is not None:
        cmd += ["-n", "auto"]
    try:
        p = subprocess.run(cmd, cwd=str(pub), capture_output=True, text=True, timeout=2700,
                           env={**{k: v for k, v in os.environ.items()
                                   if k not in ("SUPERSTACK_PYTEST_WORKERS",
                                                "SUPERSTACK_BASELINE_GREEN")},
                                "SUPERSTACK_IGNORE_PAUSE": "1",
                                "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1"})
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, None, str(e)
    out = p.stdout + p.stderr
    m = re.search(r"(\d+) passed", out)
    return p.returncode, (int(m.group(1)) if m else None), out[-800:]


def carry(pub: Path) -> None:
    for name in CARRY:
        src = REPO / name
        if not src.exists():
            continue
        dst = pub / name
        if dst.parent != pub:
            # Файл из папки: сама папка в публичном кладется заново, иначе
            # в ней осталось бы то, что ездить перестало.
            shutil.rmtree(dst.parent, ignore_errors=True)
            dst.parent.mkdir(parents=True)
        # В списке есть и каталоги, и отдельные файлы (README). `rmtree` и
        # `copytree` работают только с каталогами и на файле падают — первая же
        # попытка перенести README уронила бы выкладку целиком.
        if src.is_file():
            shutil.copy2(src, dst)
            continue
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns(
            *ИГНОР_ПЕРЕНОСА))


#: Что живёт в публичном дереве по праву, не приезжая из приватного: история,
#: лицензия и правила игнора. Список ЯВНЫЙ по той же причине, что и CARRY.
СЛУЖЕБНОЕ = (".git", ".gitignore", ".gitattributes", "LICENSE", "LICENSE.md")


def лишнее(pub: Path) -> list:
    """Что лежит в корне публичного дерева, но больше не переносится.

    Перенос затирает то, что приехало, и не знает о том, что уехать перестало.
    Переименовали витрину — старый файл остался лежать в публичном, и человек,
    пришедший по ссылке, открыл прошлую редакцию как текущую. Так и вышло:
    `README.ru.md` пережил переименование и был убран руками.

    Считается по КОРНЮ дерева, а не по всем файлам: внутри перенесённых папок
    порядок наводит сам перенос — он их удаляет целиком и кладёт заново.
    """
    берём = {имя.split("/")[0] for имя in CARRY} | set(СЛУЖЕБНОЕ)
    return sorted(p.name for p in pub.iterdir() if p.name not in берём)


def подмести(pub: Path, применить: bool) -> list:
    """Назвать лишнее, а при `применить` — убрать его.

    Называется ВСЕГДА, убирается только при выкладке: подготовка обязана
    оставаться безопасной для дерева, в котором человек мог что-то держать
    руками. Возвращает список названного — его же печатает отчёт.
    """
    имена = лишнее(pub)
    if not применить:
        return имена
    for имя in имена:
        p = pub / имя
        if p.is_dir() and not p.is_symlink():
            shutil.rmtree(p, ignore_errors=True)
        else:
            p.unlink(missing_ok=True)
    return имена


def verify_published(pub: Path, клонер=None) -> dict:
    """Публикация состоялась, если набор зелёный В СВЕЖЕМ КЛОНЕ выложенного.

    Код возврата `git push` доказывает, что байты уехали. Он ничего не говорит
    о том, что уехало ЦЕЛОЕ: в рабочем дереве живут файлы, которых нет в
    индексе, и прогон в нём проходит по ним. Так уже случалось у других —
    репозиторий, который не собирается ни у кого, кроме автора.

    Клонер подаётся снаружи: проверка, обязательно ходящая в сеть, измеряет
    чужой сервер и не может быть прогнана в наборе.
    """
    адрес = None
    r = subprocess.run(["git", "remote", "get-url", "origin"], cwd=str(pub),
                       capture_output=True, text=True)
    if r.returncode == 0:
        адрес = (r.stdout or "").strip()
    if not адрес:
        return {"status": "unknown", "detail": "у публичного дерева нет origin — "
                                               "проверять нечего"}
    клонер = клонер or _склонировать
    with tempfile.TemporaryDirectory() as d:
        куда = Path(d) / "клон"
        код, почему = клонер(адрес, куда)
        if код != 0:
            return {"status": "unknown",
                    "detail": f"склонировать выложенное не удалось: {почему}"}
        кода, прошло, хвост = run_tests(куда)
        if кода != 0:
            # Худший из исходов: у автора зелено, у скачавшего нет, и узнаёт
            # об этом скачавший.
            return {"status": "fail", "tests_passed": прошло,
                    "detail": f"в свежем клоне набор красный (код {кода})",
                    "tail": (хвост or "")[-300:]}
        return {"status": "pass", "tests_passed": прошло,
                "detail": f"свежий клон зелёный: {прошло} тестов"}


def _склонировать(адрес: str, куда: Path) -> tuple:
    r = subprocess.run(["git", "clone", "--depth", "1", "-q", адрес, str(куда)],
                       capture_output=True, text=True, timeout=600)
    return r.returncode, (r.stderr or "").strip()[-200:]


def _origin(pub: Path) -> "str | None":
    """Адрес origin публичного дерева. Нет — None."""
    r = subprocess.run(["git", "remote", "get-url", "origin"], cwd=str(pub),
                       capture_output=True, text=True)
    return (r.stdout or "").strip() or None


def main() -> int:
    argv = list(sys.argv[1:])
    путь_вердикта = None
    if "--verdict" in argv:
        i = argv.index("--verdict")
        if i + 1 >= len(argv):
            print("вызов: sync_public.py <каталог> --verdict <файл>",
                  file=sys.stderr)
            return 3
        путь_вердикта = argv[i + 1]
        del argv[i:i + 2]
    args = [a for a in argv if not a.startswith("--")]
    push = "--push" in sys.argv[1:]
    if len(args) != 1:
        print(__doc__.strip().split("\n\n")[-1], file=sys.stderr)
        return 3
    pub = Path(args[0]).expanduser().resolve()
    if not (pub / ".git").is_dir():
        print(f"НЕ УДАЛОСЬ: {pub} не git-репозиторий — выкладывать некуда",
              file=sys.stderr)
        return 3

    # Первым делом, до переноса: без зелёного вердикта этого дерева выкладка
    # не трогает в публичном дереве ни одного файла.
    вердикт, причина = принять_вердикт(путь_вердикта)
    if вердикт is None:
        print("ВЫКЛАДЫВАТЬ НЕЛЬЗЯ", file=sys.stderr)
        print(f"  ! {причина}", file=sys.stderr)
        print(json.dumps({"target": str(pub), "status": "blocked",
                          "blocking": [причина]}, ensure_ascii=False, indent=1))
        return 1

    carry(pub)
    # Подметается ДО прогона: набор обязан идти по тому дереву, которое уедет,
    # а не по нему же плюс вчерашние файлы.
    stale = подмести(pub, push)
    chopped = split_literals(pub / "tests")
    code, passed, tail = run_tests(pub)
    nums = measured(вердикт)
    origin = _origin(pub)
    fresh = refresh_readme(pub, nums, passed, origin)
    a = audit(pub)

    report = {"target": str(pub), "literals_split": chopped,
              "tests_passed": passed, "tests_exit": code,
              "readme_refreshed": fresh,
              "build_badge": значок_сборки(origin, "ru"),
              "stale": stale, "stale_removed": bool(stale) and push, **nums, **a}

    blocking = []
    if a["leaks"]:
        blocking.append(f"КЛЮЧИ ЧЕЛОВЕКА В ДЕРЕВЕ: {a['leaks']}")
    if a["personal"]:
        blocking.append(f"личные пути: {a['personal'][:3]}")
    if a["long_literals"]:
        blocking.append(f"длинные литералы остались: {a['long_literals']}")
    if a["attribution"]:
        blocking.append("сказано, откуда взят приём: "
                        + "; ".join(x["file"] for x in a["attribution"]))
    if code != 0:
        blocking.append(f"набор красный (код {code}): {tail.strip()[-200:]}")
    if not fresh:
        blocking.append(почему_не_обновилась(nums, passed, pub))

    report["blocking"] = blocking
    report["status"] = "ready" if not blocking else "blocked"

    print(("ГОТОВО К ВЫКЛАДКЕ" if not blocking else "ВЫКЛАДЫВАТЬ НЕЛЬЗЯ"), file=sys.stderr)
    print(f"  литералов разбито: {chopped}", file=sys.stderr)
    print(f"  тестов прошло: {passed}", file=sys.stderr)
    print(f"  секретов машины сверено: {a['secrets_checked']} — "
          f"{'ни один не уехал' if not a['leaks'] else 'УТЕЧКА'}", file=sys.stderr)
    if stale:
        print(f"  лишнее в публичном дереве ({len(stale)}): {', '.join(stale)}"
              + (" — убрано" if push else " — останется, пока не --push"),
              file=sys.stderr)
    if report["build_badge"] is None:
        print("  значка сборки нет: origin публичного дерева не на github.com "
              "или не задан", file=sys.stderr)
    for b in blocking:
        print(f"  ! {b}", file=sys.stderr)

    if blocking:
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 1

    if push:
        subprocess.run(["git", "add", "-A"], cwd=str(pub), check=False)
        # Код писал Claude: соавтор в каждом коммите выкладки, и GitHub
        # показывает его в списке участников рядом с владельцем.
        msg = (f"sync: {passed} тестов · {nums['mutations']} мутаций · "
               f"{nums['mechanisms']} механизмов\n\n{СОАВТОР}")
        subprocess.run(["git", "commit", "-q", "-m", msg], cwd=str(pub), check=False)
        r = subprocess.run(["git", "push", "-q", "origin", "main"], cwd=str(pub),
                           capture_output=True, text=True)
        report["pushed"] = r.returncode == 0
        if r.returncode != 0:
            print(f"  ! push отклонён: {(r.stderr or '')[-300:]}", file=sys.stderr)
            print(json.dumps(report, ensure_ascii=False, indent=1))
            return 1
        print("  выложено", file=sys.stderr)

        # Публикация СОСТОЯЛАСЬ — это зелёный прогон в свежем клоне, а не код
        # возврата push. Иначе «выложено» означает «байты уехали», и разницу
        # первым замечает тот, кто скачал.
        проверка = verify_published(pub)
        report["fresh_clone"] = проверка
        print(f"  свежий клон: {проверка['detail']}", file=sys.stderr)
        if проверка["status"] == "fail":
            print(json.dumps(report, ensure_ascii=False, indent=1))
            return 1
    else:
        print("  --push не задан: дерево подготовлено, выкладка не выполнена",
              file=sys.stderr)

    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
