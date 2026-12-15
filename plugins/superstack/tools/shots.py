#!/usr/bin/env python3
"""SUPERSTACK — снимки каждого экрана продукта на 375 и 1440 точках.

Зачем. Фаза «посмотри глазами» описывала снимок одной строкой прозы:
«подними страницу и сними с неё снимок». Размеров экрана, места хранения и
кода возврата не было, и первым результат видел человек. Теперь снимок —
файл с отпечатком исходников, и фаза не проходит без него.

  python3 shots.py <корень> [--check] [--timeout N] [--json]

Без `--check` инструмент поднимает продукт тем же способом, что и всё
остальное (`launch.поднятый`), открывает каждый экран из состояния на
ширине 375 и 1440 и кладёт снимки в `.superstack/shots/` вместе с
`index.json`: отпечаток исходников, время, список «экран, ширина, файл,
размер». С `--check` ничего не снимает и только сверяет то, что лежит, с
текущими исходниками.

Экраны и признак интерфейса лежат в состоянии (`state_fields.py set`):
`screens` — список вида `[{"name": "Главная", "path": "/"}]`, `has_ui` —
true или false. Экран без адреса называется «не снят», и «сняты все экраны»
не звучит, пока такой экран есть.

Отпечаток — хеш содержимого исходников, а не коммит: git есть не везде.
Правка исходника после снимков делает снимки устаревшими.

  код 0 — для текущего отпечатка есть непустой снимок каждого экрана на
          обеих ширинах;
  код 1 — снимков нет, они устарели, файла нет или он пустой, экран без
          адреса, продукт не поднялся;
  код 2 — смотреть нечем или нечего: браузера нет, у продукта нет
          интерфейса, у проекта нет ни одного экрана. Это не «снято»;
  код 3 — ошибка вызова.

Браузер — тот, что уже стоит на машине; ставить его инструмент не будет.
Путь можно задать переменной SUPERSTACK_BROWSER: это и шов для подставного
браузера в тестах. Профиль браузера — новая временная папка, процесс
гасится по группе, как продукт.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import atomic_store  # noqa: E402
import cdp_lite  # noqa: E402
import lang as языки  # noqa: E402
import launch  # noqa: E402
import invented_facts  # noqa: E402
import page_probe  # noqa: E402
import craft_check  # noqa: E402
import progress  # noqa: E402

OK, NOT_SHOT, NOTHING, CALL = 0, 1, 2, 3

#: Ширина телефона и ширина ноутбука. Высота окна — типичная для них; страница
#: снимается целиком, высота окна влияет только на то, что видно «над сгибом».
ШИРИНЫ = (375, 1440)
ВЫСОТА_ОКНА = {375: 812, 1440: 900}

#: Длиннее этого страница не снимается: бесконечная лента дала бы файл на
#: сотни мегабайт, а человеку нужен верх страницы, а не её хвост.
ВЫСОТА_ПРЕДЕЛ = 8000

BROWSER_ENV = "SUPERSTACK_BROWSER"

#: Где браузеры лежат на macOS и Windows. На Linux их находит `shutil.which`.
ИЗВЕСТНЫЕ_ПУТИ = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
)
ИМЕНА = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
         "microsoft-edge", "brave-browser", "chrome")

#: Чего нет в отпечатке: история, зависимости, сборка и сами снимки. Иначе
#: снимок устаревал бы от собственной записи.
ПРОПУСК = {".git", "node_modules", ".superstack", "dist", "build", ".next",
           "__pycache__"}

#: Почему снимков нет. Причины подъёма те же, что у `launch.py`; своя только
#: «браузер не ответил».
ПРИЧИНЫ = ("no_command", "died", "no_answer", "exit", "no_address", "browser", "busy")
#: Отдельная причина: смотреть нечем. Это код 2, а не «снимков нет».
НЕТ_БРАУЗЕРА = "no_browser"

ПАПКА = Path(".superstack") / "shots"
ОГЛАВЛЕНИЕ = "index.json"


def найти_браузер() -> "str | None":
    """Путь к браузеру или None. Переменная задана — только она.

    Заданная переменная с неверным путём не уступает место поиску: иначе тест
    «браузера нет» на машине с Chrome проходил бы через настоящий браузер.
    """
    задан = os.environ.get(BROWSER_ENV)
    if задан is not None:
        return задан if Path(задан).is_file() and os.access(задан, os.X_OK) else None
    for путь in ИЗВЕСТНЫЕ_ПУТИ:
        if Path(путь).is_file():
            return путь
    for имя in ИМЕНА:
        найден = shutil.which(имя)
        if найден:
            return найден
    return None


def отпечаток(root: Path) -> str:
    """Хеш путей и содержимого исходников, без папок из ПРОПУСК."""
    h = hashlib.sha256()
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ПРОПУСК)
        for name in sorted(filenames):
            f = Path(dirpath) / name
            try:
                данные = f.read_bytes()
            except OSError:
                continue
            h.update(f.relative_to(root).as_posix().encode("utf-8") + b"\0")
            h.update(hashlib.sha256(данные).digest())
    return h.hexdigest()


def экраны(data: dict) -> list:
    """Список (имя, путь или None). Строка в списке — путь, он же имя."""
    out = []
    for e in data.get("screens") or []:
        if isinstance(e, str):
            out.append((e, e if e.strip() else None))
        elif isinstance(e, dict):
            путь = str(e.get("path") or "").strip() or None
            out.append((str(e.get("name") or путь or "?"), путь))
    return out


def нечего(data: dict) -> "str | None":
    """Ключ причины «смотреть нечего» или None."""
    if data.get("has_ui") is False:
        return "shots_no_ui"
    if not экраны(data):
        return "shots_no_screens"
    return None


def _папка(root: Path) -> Path:
    return Path(root) / ПАПКА


def _имя_файла(n: int, ширина: int) -> str:
    return f"screen-{n + 1:02d}-{ширина}.png"


def _адрес(база: str, путь: str) -> str:
    if путь.startswith(("http://", "https://")):
        return путь
    return база.rstrip("/") + "/" + путь.lstrip("/")


def _поднять_браузер(путь: str, профиль: str) -> subprocess.Popen:
    # Песочница браузера остаётся включённой: страница чужая, и флаг
    # --no-sandbox на машине человека ему не нужен.
    return subprocess.Popen(
        [путь, "--headless=new", f"--user-data-dir={профиль}",
         "--remote-debugging-port=0", "--no-first-run",
         "--no-default-browser-check", "--disable-gpu", "--hide-scrollbars",
         "--mute-audio", "about:blank"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, start_new_session=(os.name == "posix"))


#: Сколько отрисованного текста хранить в оглавлении: на вердикт хватает,
#: а книга целиком раздула бы файл.
ТЕКСТ_ПРЕДЕЛ = 20000


def снять_страницу(вкладка: "cdp_lite.Соединение", адрес: str, ширина: int,
                   timeout: float) -> tuple:
    """(PNG, замер) страницы на этой ширине. Размер задаёт эмуляция, а не окно.

    Замер идёт в том же заходе, что снимок: вердикт и картинка говорят об
    одной и той же отрисовке.
    """
    вкладка.вызвать("Emulation.setDeviceMetricsOverride", {
        "width": ширина, "height": ВЫСОТА_ОКНА[ширина], "deviceScaleFactor": 1,
        "mobile": ширина < 600})
    вкладка.события.clear()
    итог = вкладка.вызвать("Page.navigate", {"url": адрес}, timeout)
    if итог.get("errorText"):
        raise cdp_lite.Ошибка(f"{адрес}: {итог['errorText']}")
    вкладка.ждать("Page.loadEventFired", timeout)
    # Шрифты догружаются после события загрузки; снимок до них — это
    # страница чужим шрифтом, а в свежем профиле и вовсе чёрный кадр.
    вкладка.вызвать("Runtime.evaluate", {
        "expression": "document.fonts ? document.fonts.ready.then(() => 1) : 1",
        "awaitPromise": True}, timeout)
    time.sleep(0.3)
    высота = вкладка.вызвать("Runtime.evaluate", {
        "expression": "Math.max(document.documentElement.scrollHeight,"
                      " document.body ? document.body.scrollHeight : 0)",
        "returnByValue": True}).get("result", {}).get("value") or ВЫСОТА_ОКНА[ширина]
    высота = max(1, min(int(высота), ВЫСОТА_ПРЕДЕЛ))
    снимок = вкладка.вызвать("Page.captureScreenshot", {
        "format": "png", "captureBeyondViewport": True,
        "clip": {"x": 0, "y": 0, "width": ширина, "height": высота, "scale": 1}},
        timeout)
    замер = вкладка.вызвать("Runtime.evaluate", {
        "expression": page_probe.ЗАМЕР, "returnByValue": True},
        timeout).get("result", {}).get("value") or {}
    # Замер дизайна (craft_check) в той же отрисовке, что снимок и вердикт.
    craft = вкладка.вызвать("Runtime.evaluate", {
        "expression": craft_check.ЗАМЕР, "returnByValue": True},
        timeout).get("result", {}).get("value")
    # Стресс-данные только на телефоне и только в браузере: после снимка и
    # обычного замера текст страницы подменяется длинным и меряется еще раз.
    # Следующая ширина грузит страницу заново, файлы проекта не трогаются.
    стресс = None
    if ширина < 600:
        вкладка.вызвать("Runtime.evaluate", {"expression": craft_check.СТРЕСС,
                                             "returnByValue": True}, timeout)
        стресс = вкладка.вызвать("Runtime.evaluate", {
            "expression": craft_check.ЗАМЕР, "returnByValue": True},
            timeout).get("result", {}).get("value")
        стресс = стресс if isinstance(стресс, dict) else None
    замер = {"text": str(замер.get("text") or "")[:ТЕКСТ_ПРЕДЕЛ],
             "media": int(замер.get("media") or 0),
             "scrollWidth": int(замер.get("scrollWidth") or 0),
             "viewport": int(замер.get("viewport") or ширина),
             "widest": замер.get("widest"),
             "errors": page_probe.ошибки_из_событий(вкладка.события),
             "craft": craft if isinstance(craft, dict) else None,
             "craft_stress": стресс,
             "sample": [str(s)[:ТЕКСТ_ПРЕДЕЛ] for s in замер.get("sample") or []]}
    return base64.b64decode(снимок.get("data") or ""), замер


def слова_человека(root: Path) -> str:
    """Всё, что человек написал и ответил, одним текстом (журнал said.py)."""
    import said
    return "\n".join(str(z.get("text") or "") for z in said.записи(root)
                     if z.get("kind") in ("user", "answer"))


def снять(root: Path, браузер: str, timeout: float = launch.TIMEOUT) -> dict:
    """Поднять продукт и браузер, снять все экраны, погасить оба.

    Итог: ok, причина и список снимков. Оглавление пишется даже при частичном
    успехе: снятое честно лежит, а недостающее сверка назовёт поимённо.
    """
    root = Path(root)
    data = progress.load(root / ".superstack" / "state.json")
    список = экраны(data)
    папка = _папка(root)
    папка.mkdir(parents=True, exist_ok=True)
    for старый in папка.glob("screen-*.png"):
        старый.unlink()
    снимки, причина = [], None
    слова = слова_человека(root)
    with launch.поднятый(root, timeout) as подъём:
        if not подъём.get("ok"):
            причина = подъём.get("reason") or "no_answer"
        elif not подъём.get("url"):
            причина = "no_address"
        else:
            профиль = tempfile.mkdtemp(prefix="superstack-browser-")
            p = _поднять_браузер(браузер, профиль)
            try:
                порт = cdp_lite.порт_отладки(Path(профиль), p)
                вкладка = cdp_lite.Соединение(cdp_lite.вкладка(порт), timeout)
                try:
                    # Без включения браузер не шлёт ни исключений страницы,
                    # ни ошибок консоли, и «ошибок нет» значило бы «не слушали».
                    for метод in ("Page.enable", "Runtime.enable", "Log.enable"):
                        вкладка.вызвать(метод)
                    # Сдвиги макета копятся с первой отрисовки каждой страницы.
                    вкладка.вызвать("Page.addScriptToEvaluateOnNewDocument",
                                    {"source": craft_check.CLS_НАБЛЮДАТЕЛЬ})
                    for n, (имя, путь) in enumerate(список):
                        if путь is None:
                            continue
                        for ширина in ШИРИНЫ:
                            png, замер = снять_страницу(
                                вкладка, _адрес(подъём["url"], путь), ширина, timeout)
                            замер["invented"] = invented_facts.непомеченные(
                                замер["text"], замер["sample"], слова)
                            f = папка / _имя_файла(n, ширина)
                            f.write_bytes(png)
                            снимки.append({"screen": имя, "path": путь, "width": ширина,
                                           "file": f.name, "bytes": len(png),
                                           "probe": замер})
                finally:
                    вкладка.закрыть()
            except (cdp_lite.Ошибка, OSError) as e:
                причина = "browser"
                print(f"браузер: {e}", file=sys.stderr)
            finally:
                launch.погасить(p)
                shutil.rmtree(профиль, ignore_errors=True)
    return _записать(root, {"fingerprint": отпечаток(root), "shots": снимки,
                            "failed": причина})


def _записать(root: Path, оглавление: dict) -> dict:
    оглавление = {**оглавление, "taken_at": datetime.now(timezone.utc)
                  .isoformat(timespec="seconds")}
    папка = _папка(root)
    папка.mkdir(parents=True, exist_ok=True)
    atomic_store.записать_json(папка / ОГЛАВЛЕНИЕ, оглавление)
    return оглавление


def сверить(root: Path) -> dict:
    """Код и строки для человека: что лежит против текущих исходников."""
    root = Path(root)
    data = progress.load(root / ".superstack" / "state.json")
    я = языки.from_state(data)
    причина = нечего(data)
    if причина:
        return {"code": NOTHING, "lines": [языки.t(причина, я)], "files": [],
                "reason": причина}
    try:
        огл = json.loads((_папка(root) / ОГЛАВЛЕНИЕ).read_text("utf-8"))
    except (OSError, ValueError):
        return {"code": NOT_SHOT, "lines": [языки.t("shots_missing", я)], "files": []}
    if огл.get("failed") == НЕТ_БРАУЗЕРА:
        return {"code": NOTHING, "lines": [языки.t("shots_no_browser", я)],
                "files": [], "reason": НЕТ_БРАУЗЕРА}
    строки, файлы = [], []
    if огл.get("failed"):
        вид = огл["failed"] if огл["failed"] in ПРИЧИНЫ else "browser"
        строки.append(языки.t("shots_failed_" + вид, я))
        if вид in ("no_command", "no_address"):
            строки.append("что делать: " + launch.ЧТО_ДЕЛАТЬ["no_command"].replace(
                "<tools>", str(Path(__file__).resolve().parent)))
    if огл.get("fingerprint") != отпечаток(root):
        строки.append(языки.t("shots_stale", я))
    есть = {(z.get("screen"), z.get("width")): z for z in огл.get("shots") or []}
    for n, (имя, путь) in enumerate(экраны(data)):
        if путь is None:
            строки.append(языки.t("shots_unshot", я, name=имя))
            continue
        for ширина in ШИРИНЫ:
            z = есть.get((имя, ширина))
            f = _папка(root) / (z or {}).get("file", _имя_файла(n, ширина))
            if not z or not f.is_file() or f.stat().st_size == 0:
                строки.append(языки.t("shots_missing_one", я, name=имя, width=ширина))
            else:
                файлы.append(str(f.relative_to(root)))
    провалы = page_probe.вердикт([{**(z.get("probe") or {}), "screen": z.get("screen"),
                                   "width": z.get("width")}
                                  for z in огл.get("shots") or [] if z.get("probe")])
    for п in провалы:
        строки.append(языки.t(п["why"], я, name=п["screen"], width=п["width"],
                              detail=п.get("detail", "")))
    if строки:
        return {"code": NOT_SHOT, "lines": строки, "files": файлы,
                "problems": провалы}
    return {"code": OK, "files": файлы, "lines": [языки.t(
        "shots_taken", я, count=len(экраны(data)), folder=str(ПАПКА))]}


def выполнить(root: Path, только_сверка: bool, timeout: float) -> dict:
    data = progress.load(Path(root) / ".superstack" / "state.json")
    я = языки.from_state(data)
    if not только_сверка and not нечего(data):
        браузер = найти_браузер()
        if браузер is None:
            # Запись остаётся: отчёт обязан назвать «нет браузера» отдельной
            # строкой, а не промолчать, будто смотреть и не требовалось.
            _записать(root, {"fingerprint": отпечаток(root), "shots": [],
                             "failed": НЕТ_БРАУЗЕРА})
            return {"code": NOTHING, "lines": [языки.t("shots_no_browser", я)],
                    "files": [], "reason": НЕТ_БРАУЗЕРА}
        снять(root, браузер, timeout)
    return сверить(root)


def main() -> int:
    progress.halt_if_paused()
    argv = sys.argv[1:]
    known = {"--check", "--timeout", "--json"}
    stray = [a for a in argv if a.startswith("--") and a not in known]
    plain = [a for i, a in enumerate(argv)
             if not a.startswith("--") and not (i and argv[i - 1] == "--timeout")]
    if stray or len(plain) != 1:
        print("вызов: shots.py <корень> [--check] [--timeout N] [--json]",
              file=sys.stderr)
        return CALL
    timeout = launch.TIMEOUT
    if "--timeout" in argv:
        try:
            timeout = float(argv[argv.index("--timeout") + 1])
        except (IndexError, ValueError):
            print("вызов: после --timeout нужно число секунд", file=sys.stderr)
            return CALL
    root = Path(plain[0])
    if not root.is_dir():
        print(f"вызов: нет папки {root}", file=sys.stderr)
        return CALL
    итог = выполнить(root, "--check" in argv, timeout)
    if "--json" in argv:
        print(json.dumps(итог, ensure_ascii=False))
    else:
        print("\n".join(итог["lines"] + итог["files"]))
    return итог["code"]


if __name__ == "__main__":
    sys.exit(main())
