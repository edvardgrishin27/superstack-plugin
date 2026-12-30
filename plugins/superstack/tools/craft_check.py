#!/usr/bin/env python3
"""SUPERSTACK — проверка дизайна кодом: правила из data/design-checks.json.

Основано на Impeccable (Copyright 2025 Paul Bakaus, Apache-2.0, коммит
2c8eadf) и Skills For Design Engineers (Copyright (c) 2026 Emil Kowalski, MIT,
коммит f2a50de). Изменено для SUPERSTACK: свой разбор CSS на Python вместо их
детектора, три уровня (блокирует / предупреждение / совет), исключения только
словами человека, русские правила. Подробности и тексты лицензий: NOTICE.md.

Зачем. Вкус, не переведенный в проверку, проигрывает первому же таску:
«не делай градиентный текст» в промпте строитель забывает, а находка с местом
и строкой не забывается. Проверка кодом не решает, красиво ли; она ловит то,
что точно плохо, и штампы, по которым видно сгенерированный интерфейс.

  craft_check.py files <папка проекта> [--json]   проход по файлам (CSS, HTML)
  craft_check.py all <папка проекта> [--json]     файлы и снимки фазы 5.5
  craft_check.py ignore <папка> --rule <id> [--value <знач.> | --file <путь>]
                 --quote "<слова человека>"        исключение его словами
  craft_check.py taste <папка> --rule "<правило вкуса>" --quote "<его да>"
                                                   правило вкуса проекта
  craft_check.py rules [--json]                    каталог правил

  код 0 — чисто (нет находок уровня «блокирует»); 2 — есть такие находки;
  1 — проверить не смог (это не «чисто»: сдача не проходит молча);
  3 — ошибка вызова. Коды как у Impeccable, чтобы их не путать.
"""
from __future__ import annotations

import colorsys
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import host  # noqa: E402,F401 — вывод в UTF-8 на любой системе

ЗДЕСЬ = Path(__file__).resolve().parent
КАТАЛОГ = ЗДЕСЬ.parent / "data" / "design-checks.json"
CLEAN, FAILED, FOUND, CALL = 0, 1, 2, 3
ИСКЛЮЧЕНИЯ = Path(".superstack") / "design" / "craft-ignore.json"
#: Правила вкуса проекта (по learn-taste Эмиля Ковальски): что человек
#: поправил во внешнем виде и сам утвердил правилом. Читает строитель.
ВКУС = Path(".superstack") / "design" / "taste.json"
МИМО = {"node_modules", ".git", ".superstack", "dist", "build", ".next", ".cache",
        "__pycache__", ".venv", "venv", "coverage"}
РАСШИРЕНИЯ = {".html", ".htm", ".css", ".vue", ".svelte", ".astro"}


# ------------------------------------------------------------------ каталог

def каталог() -> dict:
    d = json.loads(КАТАЛОГ.read_text("utf-8"))
    return {r["id"]: r for r in d["rules"]}


# ---------------------------------------------------------------- разбор CSS

def _без_комментариев(css: str) -> str:
    # Комментарий заменяется пробелами той же длины: номера строк не плывут.
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), css, flags=re.S)


def правила_css(css: str, начало: int = 1) -> list:
    """Плоский список (селектор, тело, медиа, строка). Вложенные @media и
    @supports раскрываются, медиа копится строкой условий."""
    css = _без_комментариев(css)
    out = []

    def обойти(текст: str, сдвиг: int, медиа: str) -> None:
        i, n = 0, len(текст)
        while i < n:
            j = текст.find("{", i)
            if j < 0:
                return
            голова = текст[i:j].strip()
            глубина, k = 1, j + 1
            while k < n and глубина:
                if текст[k] == "{":
                    глубина += 1
                elif текст[k] == "}":
                    глубина -= 1
                k += 1
            тело = текст[j + 1:k - 1]
            строка = сдвиг + текст.count("\n", 0, j)
            if голова.startswith("@media") or голова.startswith("@supports") \
                    or голова.startswith("@layer") or голова.startswith("@container"):
                обойти(тело, сдвиг + текст.count("\n", 0, j + 1),
                       (медиа + " " + голова).strip())
            elif голова.startswith("@keyframes") or голова.startswith("@-webkit-keyframes"):
                out.append((голова, тело, медиа, строка))
            elif голова.startswith("@font-face"):
                out.append(("@font-face", тело, медиа, строка))
            elif "{" in тело:  # вложенный CSS (nesting)
                out.append((голова, re.sub(r"[^{}]*\{[^{}]*\}", "", тело), медиа, строка))
                обойти(тело, сдвиг + текст.count("\n", 0, j + 1), медиа)
            else:
                out.append((голова, тело, медиа, строка))
            i = k
    обойти(css, начало, "")
    return out


def свойства(тело: str) -> dict:
    d = {}
    for часть in тело.split(";"):
        if ":" in часть:
            k, v = часть.split(":", 1)
            d[k.strip().lower()] = v.strip()
    return d


# ------------------------------------------------------------------- цвета

ИМЕНА = {"purple": (128, 0, 128), "violet": (238, 130, 238), "magenta": (255, 0, 255),
         "fuchsia": (255, 0, 255), "cyan": (0, 255, 255), "aqua": (0, 255, 255),
         "indigo": (75, 0, 130), "blueviolet": (138, 43, 226), "darkviolet": (148, 0, 211)}


def цвета(текст: str) -> list:
    out = []
    for m in re.finditer(r"#([0-9a-fA-F]{3,8})\b", текст):
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h[:3])
        if len(h) >= 6:
            out.append(tuple(int(h[i:i + 2], 16) for i in (0, 2, 4)))
    for m in re.finditer(r"rgba?\(\s*(\d+)[ ,]+(\d+)[ ,]+(\d+)", текст):
        out.append(tuple(int(x) for x in m.groups()))
    for m in re.finditer(r"hsla?\(\s*([\d.]+)(?:deg)?[ ,]+([\d.]+)%[ ,]+([\d.]+)%", текст):
        hh, s, l = (float(x) for x in m.groups())
        r, g, b = colorsys.hls_to_rgb(hh / 360, l / 100, s / 100)
        out.append((round(r * 255), round(g * 255), round(b * 255)))
    for name, rgb in ИМЕНА.items():
        if re.search(r"\b" + name + r"\b", текст):
            out.append(rgb)
    return out


def тон(rgb) -> tuple:
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
    return h * 360, s, l


def насыщенный(rgb, порог: float = .4) -> bool:
    _, s, l = тон(rgb)
    return s >= порог and .15 < l < .9


def фиолетовый(rgb) -> bool:
    h, s, l = тон(rgb)
    return 255 <= h <= 300 and s >= .4 and .15 < l < .85


def циан(rgb) -> bool:
    h, s, l = тон(rgb)
    return 170 <= h <= 200 and s >= .5 and l >= .35


# ----------------------------------------------------------------- находки

def находка(id: str, файл: str, строка: int, что: str) -> dict:
    return {"rule": id, "file": файл, "line": строка, "where": что}


def проверить_css(css: str, файл: str, начало: int = 1) -> list:
    F = []
    правила = правила_css(css, начало)
    есть_анимации = False
    есть_reduced = "prefers-reduced-motion" in css
    есть_active = ":active" in css
    есть_кнопки = False
    есть_dvh = "dvh" in css or "svh" in css or "-webkit-fill-available" in css
    for сел, тело, медиа, строка in правила:
        if сел.startswith("@keyframes") or сел.startswith("@-webkit-keyframes"):
            есть_анимации = True
            if re.search(r"scale\(\s*0(\.0+)?\s*\)", тело):
                F.append(находка("scale-zero", файл, строка, сел))
            continue
        p = свойства(тело)
        if re.search(r"\bbutton\b|\.btn|\[type=.?submit", сел):
            есть_кнопки = True
        # градиентный текст
        clip = p.get("background-clip", "") + " " + p.get("-webkit-background-clip", "")
        if "text" in clip and "gradient" in (p.get("background", "") + p.get("background-image", "")):
            F.append(находка("gradient-text", файл, строка, сел))
        # полоса по одному краю скругленного блока
        радиус = p.get("border-radius", "")
        if радиус and not re.fullmatch(r"0(px)?", радиус.strip()):
            for край in ("border-left", "border-right", "border-inline-start", "border-inline-end"):
                v = p.get(край, "") or p.get(край + "-width", "")
                m = re.search(r"(\d+(?:\.\d+)?)px", v)
                if m and float(m.group(1)) >= 2 and "border" not in p and not p.get("border-width"):
                    F.append(находка("side-tab", файл, строка, f"{сел}: {край} {v}"))
                    break
        фон = p.get("background", "") + " " + p.get("background-image", "")
        # «ИИ-палитра»: фиолетовый градиент или циан на темном
        if "gradient" in фон:
            cs = цвета(фон)
            if any(фиолетовый(c) for c in cs):
                F.append(находка("ai-color-palette", файл, строка, f"{сел}: фиолетовый градиент"))
            if "repeating-linear-gradient" in фон or "repeating-radial-gradient" in фон:
                F.append(находка("repeating-stripes", файл, строка, сел))
            if "radial-gradient" in фон and "transparent" in фон and any(насыщенный(c) for c in cs):
                F.append(находка("radial-halo", файл, строка, сел))
        # свечение: тень без сдвига, с размытием, цветная
        for k in ("box-shadow", "text-shadow"):
            v = p.get(k, "")
            for тень in re.split(r",(?![^(]*\))", v):
                m = re.match(r"\s*(-?\d*\.?\d+)(?:px)?\s+(-?\d*\.?\d+)(?:px)?\s+(\d*\.?\d+)(?:px)?", тень)
                if not m:
                    continue
                x, y, blur = (float(g) for g in m.groups())
                cs = цвета(тень)
                if x == 0 and y == 0 and blur > 0 and cs and насыщенный(cs[0]):
                    F.append(находка("dark-glow", файл, строка, f"{сел}: {k}"))
                if k == "box-shadow" and blur == 0 and max(abs(x), abs(y)) >= 4 \
                        and "inset" not in тень:
                    F.append(находка("hard-offset-shadow", файл, строка, f"{сел}: {тень.strip()}"))
        # движение
        tr = p.get("transition", "") + " " + p.get("transition-property", "")
        an = p.get("animation", "") + " " + p.get("animation-name", "")
        if tr.strip() or an.strip():
            есть_анимации = True
        if re.search(r"(^|[\s,])all(\s|$|,)", tr.strip()):
            F.append(находка("transition-all", файл, строка, сел))
        timing = " ".join(p.get(k, "") for k in ("transition", "transition-timing-function",
                                                  "animation", "animation-timing-function"))
        if re.search(r"\bease-in\b(?!-out)", timing):
            F.append(находка("ease-in-ui", файл, строка, сел))
        for m in re.finditer(r"(\d*\.?\d+)(ms|s)\b", p.get("transition", "") + " "
                             + p.get("transition-duration", "")):
            ms = float(m.group(1)) * (1 if m.group(2) == "ms" else 1000)
            if ms > 300:
                F.append(находка("slow-ui-motion", файл, строка, f"{сел}: {int(ms)} мс"))
                break
        if re.search(r"(^|[\s,])(width|height|top|left|right|bottom|margin[\w-]*|padding[\w-]*)(\s|,|$)",
                     tr.strip()):
            F.append(находка("layout-animation", файл, строка, сел))
        if "transform" in p and re.search(r"scale\(\s*0(\.0+)?\s*\)", p["transform"]):
            F.append(находка("scale-zero", файл, строка, сел))
        # hover без проверки мыши
        if ":hover" in сел and "hover: hover" not in медиа.replace("hover:hover", "hover: hover"):
            F.append(находка("hover-on-touch", файл, строка, сел))
        # поля ввода
        if re.search(r"\b(input|textarea|select)\b", сел):
            m = re.search(r"(\d*\.?\d+)px", p.get("font-size", ""))
            if m and float(m.group(1)) < 16:
                F.append(находка("input-zoom", файл, строка, f"{сел}: {m.group(0)}"))
        if p.get("text-align", "").strip() == "justify":
            F.append(находка("justified-text", файл, строка, сел))
        for k, v in p.items():
            if re.search(r"\b100vh\b", v) and not есть_dvh:
                F.append(находка("vh-on-mobile", файл, строка, f"{сел}: {k}"))
                break
    if есть_анимации and not есть_reduced:
        F.append(находка("no-reduced-motion", файл, начало, "весь файл"))
    if есть_кнопки and not есть_active:
        F.append(находка("no-active-state", файл, начало, "весь файл"))
    # одна находка hover на файл, а не на каждое правило: иначе шум
    hov = [f for f in F if f["rule"] == "hover-on-touch"]
    if len(hov) > 1:
        F = [f for f in F if f["rule"] != "hover-on-touch"] + \
            [{**hov[0], "where": f"{hov[0]['where']} и еще {len(hov) - 1}"}]
    return F


def проверить_html(html: str, файл: str) -> list:
    F = []
    if re.search(r"<html[\s>]|<!doctype html", html, re.I):
        meta = re.search(r"<meta[^>]+name=[\"']viewport[\"'][^>]*>", html, re.I)
        if not meta:
            F.append(находка("no-viewport", файл, 1, "<head>"))
        else:
            c = meta.group(0)
            if re.search(r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b", c, re.I):
                F.append(находка("user-scalable-no", файл, html.count("\n", 0, meta.start()) + 1, c))
            if "viewport-fit=cover" in c.replace(" ", "") and "safe-area-inset" not in html:
                F.append(находка("safe-area", файл, html.count("\n", 0, meta.start()) + 1, c))
    if re.search(r"<marquee\b", html, re.I):
        F.append(находка("marquee", файл, 1, "<marquee>"))
    for m in re.finditer(r"<img\b[^>]*>", html, re.I):
        тег = m.group(0)
        src = re.search(r"\ssrc\s*=\s*[\"']([^\"']*)[\"']", тег)
        if not src or not src.group(1).strip() or src.group(1).strip() in ("#", "about:blank"):
            F.append(находка("broken-image", файл, html.count("\n", 0, m.start()) + 1, тег[:80]))
    for m in re.finditer(r"<style[^>]*>(.*?)</style>", html, re.I | re.S):
        F += проверить_css(m.group(1), файл, html.count("\n", 0, m.start(1)) + 1)
    return F


def файлы(папка: Path) -> list:
    out = []
    for p in sorted(папка.rglob("*")):
        # Скрытые папки (.claude, .autopilot, .github) держат файлы агентов и
        # служб, а не продукт: их панели не должны засчитываться сайту.
        if any(ч in МИМО or ч.startswith(".") for ч in p.relative_to(папка).parts[:-1]):
            continue
        if p.is_file() and p.suffix.lower() in РАСШИРЕНИЯ:
            out.append(p)
    return out


def проход_по_файлам(папка: Path) -> list:
    F = []
    for p in файлы(папка):
        имя = str(p.relative_to(папка))
        try:
            текст = p.read_text("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if p.suffix.lower() == ".css":
            F += проверить_css(текст, имя)
        else:
            F += проверить_html(текст, имя)
    return F


# --------------------------------------------------------------- исключения

def исключения(папка: Path) -> list:
    f = папка / ИСКЛЮЧЕНИЯ
    try:
        return json.loads(f.read_text("utf-8")).get("ignore", [])
    except (OSError, ValueError):
        return []


def снято(нх: dict, искл: list) -> "dict | None":
    for e in искл:
        if e.get("rule") != нх["rule"]:
            continue
        if e.get("file") and e["file"] != нх["file"]:
            continue
        if e.get("value") and e["value"] not in нх.get("where", ""):
            continue
        return e
    return None


def добавить_исключение(папка: Path, правило: str, цитата: str,
                        значение: "str | None", файл: "str | None") -> tuple:
    if правило not in каталог():
        return CALL, f"нет такого правила: {правило}"
    sys.path.insert(0, str(ЗДЕСЬ))
    import said
    if not цитата.strip() or not said.has(папка, цитата):
        return FAILED, ("таких слов в сообщениях человека нет: исключение пишется "
                        "только его словами")
    f = папка / ИСКЛЮЧЕНИЯ
    f.parent.mkdir(parents=True, exist_ok=True)
    d = {"ignore": исключения(папка)}
    запись = {"rule": правило, "quote": цитата}
    if значение:
        запись["value"] = значение
    if файл:
        запись["file"] = файл
    d["ignore"].append(запись)
    f.write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return CLEAN, f"исключение записано: {правило} · «{цитата}»"


# ------------------------------------------------------------ проход по снимкам

#: Сдвиги макета копятся с первой отрисовки: наблюдатель ставится до загрузки
#: страницы. Сдвиг сразу после действия человека не считается (hadRecentInput).
CLS_НАБЛЮДАТЕЛЬ = ("/*superstack-cls*/window.__ssCLS=0;try{new PerformanceObserver("
                   "l=>{for(const e of l.getEntries()){if(!e.hadRecentInput)"
                   "window.__ssCLS+=e.value}}).observe({type:'layout-shift',buffered:true})}"
                   "catch(e){}")

#: Выполняется внутри страницы тем же браузером, что снимает экраны фазы 5.5
#: (shots.py): второй подъем браузера удвоил бы время и разошелся бы со
#: снимком в том, какую страницу видели. Метка в начале нужна подставному
#: браузеру тестов.
ЗАМЕР = r"""/*superstack-craft*/(() => {
  const vw = window.innerWidth, out = {};
  const add = (id, where, value) => { (out[id] = out[id] || []).push({where, value}); };
  const name = (e) => e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') +
    (typeof e.className === 'string' && e.className.trim() ? '.' + e.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const vis = (e) => { const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity > 0.05; };
  const own = (e) => [...e.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join('').replace(/\s+/g, ' ').trim();
  const rgb = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return null;
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(parseFloat); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const lum = (c) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  // Фон текста — по стопке отрисовки под точкой текста (elementsFromPoint),
  // а не по предкам: картинка или видео позади текста лежат соседями, и по
  // предкам контраст считался бы против белого. Картинка, видео, svg или
  // градиент в стопке — «не смог измерить».
  const bgOf = (e, x, y) => { let base = {r: 255, g: 255, b: 255}; const stack = [];
    const под = document.elementsFromPoint(x, y);
    const i0 = под.indexOf(e); if (i0 < 0) return undefined;
    for (const n of под.slice(i0)) {
      if (/^(IMG|VIDEO|CANVAS|PICTURE|IFRAME)$/.test(n.tagName) || (n.tagName === 'svg' && n !== e)) return null;
      const s = getComputedStyle(n);
      if (s.backgroundImage && s.backgroundImage !== 'none') return null;
      if (+s.opacity < 1) return null;
      const c = rgb(s.backgroundColor); if (c && c.a > 0) { stack.push(c); if (c.a >= 0.99) break; }
    }
    const root = getComputedStyle(document.documentElement).backgroundColor, rc = rgb(root);
    if (rc && rc.a > 0 && !(stack.length && stack[stack.length - 1].a >= 0.99)) stack.push(rc);
    for (let i = stack.length - 1; i >= 0; i--) { const c = stack[i];
      base = {r: c.r * c.a + base.r * (1 - c.a), g: c.g * c.a + base.g * (1 - c.a), b: c.b * c.a + base.b * (1 - c.a)}; }
    return base; };
  // Видимый в окне и не спрятанный текст: скрытые для экранных чтецов
  // (1 на 1 точку), за краем окна и под обрезающими предками не меряются.
  const скрыт = (e) => { for (let n = e; n && n.nodeType === 1; n = n.parentElement) {
      const s = getComputedStyle(n); if (+s.opacity < 0.1 || s.visibility === 'hidden') return true; } return false; };
  const textRect = (e) => { const r = document.createRange(); let box = null;
    for (const n of e.childNodes) if (n.nodeType === 3 && n.textContent.trim()) { r.selectNodeContents(n);
      const b = r.getBoundingClientRect(); if (b.width && b.height) box = box ? {left: Math.min(box.left, b.left), right: Math.max(box.right, b.right), top: Math.min(box.top, b.top), bottom: Math.max(box.bottom, b.bottom)} : {left: b.left, right: b.right, top: b.top, bottom: b.bottom}; }
    return box; };
  const texts = [...document.querySelectorAll('body *')].filter(e => own(e).length > 0 && vis(e) && !скрыт(e)
    && e.getBoundingClientRect().width > 2 && e.getBoundingClientRect().height > 2);
  let hiddenChars = 0, allChars = 0, longLines = 0;
  for (const e of document.querySelectorAll('body *')) {
    const t = own(e); if (!t) continue; const s = getComputedStyle(e);
    allChars += t.length; if (+s.opacity <= 0.05 || s.visibility === 'hidden') hiddenChars += t.length; }
  if (allChars > 200 && hiddenChars / allChars > 0.3) add('content-hidden-at-rest', 'body', Math.round(100 * hiddenChars / allChars) + '%');
  const обрезан = (e) => { for (let n = e.parentElement; n && n !== document.body; n = n.parentElement) {
      const o = getComputedStyle(n).overflowX; if (o !== 'visible') return true; } return false; };
  const BODY = /^(p|li|dd|blockquote|td|figcaption|span|div)$/, UI = /^(a|button|label|th|td|small|nav|input|select|option)$/;
  for (const e of texts) {
    const s = getComputedStyle(e), t = own(e), fs = parseFloat(s.fontSize), tag = e.tagName.toLowerCase(), r = e.getBoundingClientRect();
    const tr = textRect(e);
    if (BODY.test(tag) && t.length > 40 && fs < 12 && s.textTransform !== 'uppercase') add('tiny-text', name(e), fs + 'px');
    else if (UI.test(tag) && fs < 11) add('undersized-ui-text', name(e), fs + 'px');
    const lh = parseFloat(s.lineHeight) || fs * 1.2;
    const lines = Math.max(1, Math.round(r.height / lh));
    if (t.length > 120 && t.length / lines > 80 && !/^(td|th|pre|code)$/.test(tag) && !e.closest('footer,table,pre')) longLines++;
    if (BODY.test(tag) && fs < 24 && lines >= 2 && t.length > 60 && lh / fs < 1.3) add('tight-leading', name(e), (lh / fs).toFixed(2));
    const ls = parseFloat(s.letterSpacing) || 0;
    if (t.length > 40 && ls / fs > 0.05 && s.textTransform !== 'uppercase') add('wide-tracking', name(e), (ls / fs).toFixed(2) + 'em');
    if (s.textTransform === 'uppercase' && t.length > 80 && !/^(button|a)$/.test(tag) && !e.closest('nav,button')) add('all-caps-body', name(e), t.length + ' знаков');
    if (BODY.test(tag) && t.length > 40 && tr && tr.right > 0 && tr.left < vw) { const edge = vw <= 480 ? 12 : 16;
      if (tr.left < edge - 0.5 || vw - tr.right < edge - 0.5) add('body-text-viewport-edge', name(e), Math.round(Math.min(tr.left, vw - tr.right)) + 'px'); }
    // Обрезка контейнером считается только на стресс-данных: на обычной
    // странице обрезают карусели и ленты нарочно.
    if (window.__ssStress && e.scrollWidth > e.clientWidth + 1 && s.overflowX !== 'visible' && s.textOverflow !== 'ellipsis' && !(s.webkitLineClamp && s.webkitLineClamp !== 'none') && s.overflowX !== 'auto' && s.overflowX !== 'scroll')
      add('clipped-overflow', name(e), (e.scrollWidth - e.clientWidth) + 'px');
    // Вылезает за край — только если страница правда уезжает вбок и текст
    // виден частично; спрятанное за краем (меню, карусель) не считается.
    if (document.documentElement.scrollWidth > vw + 1 && tr && tr.left < vw && tr.right > vw + 1 && !обрезан(e))
      add('text-overflow', name(e), Math.round(tr.right - vw) + 'px за край');
    const cx = r.left + Math.min(r.width, 40) / 2, cy = r.top + r.height / 2;
    if (cy > 0 && cy < innerHeight && cx > 0 && cx < vw) { const top = document.elementFromPoint(cx, cy);
      if (top && top !== e && !e.contains(top) && !top.contains(e)) { const ts = getComputedStyle(top), tb = rgb(ts.backgroundColor);
        if (tb && tb.a > 0.9 && ts.pointerEvents !== 'none') add('text-occlusion', name(e), 'под ' + name(top)); } }
  }
  // Контраст меряется по экранам: страница прокручивается по шагам, и текст
  // меряется, когда он в окне (стопка отрисовки видна только там).
  const меряно = new Set();
  const контраст = () => { for (const e of texts) { if (меряно.has(e)) continue;
    const s = getComputedStyle(e), fs = parseFloat(s.fontSize), tr = textRect(e);
    if (!(tr && tr.top >= 0 && tr.bottom <= innerHeight && tr.left >= 0 && tr.right <= vw)) continue;
    меряно.add(e);
    const fg = rgb(s.color), bg = bgOf(e, (tr.left + tr.right) / 2, (tr.top + tr.bottom) / 2);
    if (!fg || fg.a <= 0.05 || bg === undefined || e.closest('[disabled],[aria-disabled="true"]')) continue;
    if (!bg) { add('contrast-unmeasured', name(e), 'фон картинка или градиент'); continue; }
    const c = {r: fg.r * fg.a + bg.r * (1 - fg.a), g: fg.g * fg.a + bg.g * (1 - fg.a), b: fg.b * fg.a + bg.b * (1 - fg.a)};
    const L1 = lum(c), L2 = lum(bg), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
    const large = fs >= 24 || (fs >= 18.66 && +s.fontWeight >= 700);
    if (ratio < (large ? 3 : 4.5)) add('contrast', name(e), ratio.toFixed(2) + ':1'); } };
  const y0 = scrollY, H = Math.min(document.documentElement.scrollHeight, 8000);
  for (let y = 0; y < H; y += Math.max(200, innerHeight * 0.8)) { scrollTo(0, y); контраст(); }
  scrollTo(0, y0);
  if (longLines > 1) add('line-length', 'текст', longLines + ' блоков');
  const hs = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(vis);
  let prev = 0;
  for (const h of hs) { const lvl = +h.tagName[1]; if (prev && lvl > prev + 1) add('skipped-heading', name(h), 'h' + prev + ' → h' + lvl); prev = lvl;
    const k = h.previousElementSibling;
    if (k && vis(k)) { const ks = getComputedStyle(k), kt = (k.innerText || '').trim();
      const hfs = parseFloat(getComputedStyle(h).fontSize), kfs = parseFloat(ks.fontSize);
      if (kt.length > 0 && kt.length < 40 && kfs < hfs * 0.7 && (ks.textTransform === 'uppercase' || /^[^a-zа-яё]*$/.test(kt)) && (parseFloat(ks.letterSpacing) || 0) / kfs > 0.05) {
        const pill = parseFloat(ks.borderRadius) > 8 && ((rgb(ks.backgroundColor) || {a: 0}).a > 0 || parseFloat(ks.borderTopWidth) > 0);
        add(pill && h.tagName === 'H1' ? 'hero-eyebrow-chip' : 'kicker-above-heading', name(k), kt.slice(0, 30)); } } }
  const body = [...document.querySelectorAll('p')].filter(vis).map(p => parseFloat(getComputedStyle(p).fontSize));
  if (hs.length && body.length) { const b = body.sort((a, z) => a - z)[Math.floor(body.length / 2)];
    const strong = hs.some(h => parseFloat(getComputedStyle(h).fontSize) / b >= 1.25);
    if (!strong) add('flat-type-hierarchy', 'заголовки', 'шаг меньше 1.25'); }
  const card = (e) => { const s = getComputedStyle(e); return parseFloat(s.borderRadius) > 4 &&
    ((rgb(s.backgroundColor) || {a: 0}).a > 0.02 || parseFloat(s.borderTopWidth) > 0 || s.boxShadow !== 'none'); };
  for (const e of document.querySelectorAll('body *')) { if (!vis(e) || !card(e)) continue;
    const inner = [...e.querySelectorAll('*')].find(x => vis(x) && card(x) && x.getBoundingClientRect().width > 120 && x.getBoundingClientRect().height > 60);
    if (inner) { add('nested-cards', name(e), 'внутри ' + name(inner)); break; } }
  const nums = texts.filter(e => /^0\d$/.test(own(e)));
  if (nums.length >= 3) add('numbered-section-labels', name(nums[0]), nums.length + ' меток');
  // Цели касания: кнопки и поля. Ссылки текстом не считаются (у WCAG для них
  // исключение по отступам), спрятанные 1 на 1 точку тоже.
  // У галочки и переключателя палец попадает в подпись: зона нажатия — label
  // вокруг квадратика или по for=. Мерить один квадратик значило толкать
  // строителя раздувать его до 44 px (замер 07.12.2026: квадратик крупнее
  // подписи). Слишком крупный квадратик — отдельная находка.
  const галка = (e) => e.tagName === 'INPUT' && (e.type === 'checkbox' || e.type === 'radio');
  const зона = (e) => { const ls = [...(e.labels || [])].filter(vis).map(l => l.getBoundingClientRect());
    const r = e.getBoundingClientRect(); return ls.reduce((a, l) => ({width: Math.max(a.width, l.width), height: Math.max(a.height, l.height)}), {width: r.width, height: r.height}); };
  for (const e of document.querySelectorAll('input[type=checkbox],input[type=radio]')) {
    if (!vis(e) || скрыт(e)) continue; const r = e.getBoundingClientRect(); const l = [...(e.labels || [])].find(vis);
    const fs = parseFloat(getComputedStyle(l || e.parentElement || e).fontSize) || 16;
    if (r.height > 32 || r.height > fs * 2) add('checkbox-oversized', name(e), Math.round(r.width) + '×' + Math.round(r.height)); }
  if (vw < 600) for (const e of document.querySelectorAll('button,input,select,textarea,[role=button]')) {
    if (!vis(e) || скрыт(e)) continue; const r = галка(e) ? зона(e) : e.getBoundingClientRect();
    if (r.width <= 2 || r.height <= 2 || e.type === 'hidden') continue;
    if (r.width < 24 || r.height < 24) add('tap-target', name(e), Math.round(r.width) + '×' + Math.round(r.height));
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName) && parseFloat(getComputedStyle(e).fontSize) < 16) add('input-zoom', name(e), getComputedStyle(e).fontSize); }
  const txt = document.body ? document.body.innerText : '';
  if (/[а-яё]/i.test(txt)) { for (const e of [document.body, document.querySelector('h1')].filter(Boolean)) {
    const fam = getComputedStyle(e).fontFamily.split(',')[0].trim().replace(/["']/g, '');
    const faces = document.fonts ? [...document.fonts].filter(f => f.family.replace(/["']/g, '') === fam && f.status === 'loaded') : [];
    if (faces.length && faces.every(f => { const u = (f.unicodeRange || 'U+0-10FFFF').toUpperCase();
      return !u.split(',').some(p => { const m = p.trim().match(/U\+([0-9A-F?]+)(?:-([0-9A-F]+))?/); if (!m) return false;
        const a = parseInt(m[1].replace(/\?/g, '0'), 16), z = m[2] ? parseInt(m[2], 16) : parseInt(m[1].replace(/\?/g, 'F'), 16);
        return a <= 0x44F && z >= 0x410; }); }))
      add('cyrillic-font', name(e), fam); } }
  if (typeof window.__ssCLS === 'number' && window.__ssCLS > 0.1) add('layout-shift', 'страница', window.__ssCLS.toFixed(3));
  const keep = 12; for (const k in out) out[k] = out[k].slice(0, keep);
  return {findings: out, cls: typeof window.__ssCLS === 'number' ? window.__ssCLS : null, width: vw};
})()"""

#: Стресс-данные (по break-ui Эмиля Ковальски): длинные имена, большие суммы,
#: длинные списки подменяются ПРЯМО В БРАУЗЕРЕ перед вторым замером. Файлы
#: проекта не трогаются: подмена живет до следующей загрузки страницы.
СТРЕСС = r"""/*superstack-stress*/(() => {
  let n = 0; window.__ssStress = true;
  for (const e of [...document.querySelectorAll('body *')]) {
    if (n > 300 || /^(SCRIPT|STYLE|OPTION|TEXTAREA|NOSCRIPT)$/.test(e.tagName)) continue;
    // Подписи капсом, меню, шапка, подвал и кнопки — постоянный текст, а не данные.
    if (getComputedStyle(e).textTransform === 'uppercase' || e.closest('nav,header,footer,button,label')) continue;
    const t = [...e.childNodes].filter(x => x.nodeType === 3 && x.textContent.trim());
    if (!t.length) continue;
    const txt = t.map(x => x.textContent).join('').trim();
    if (/^\d[\d\s.,]*\s*(₽|руб\.?|\$|€)?$/.test(txt)) { t[0].textContent = '1 234 567 890 ₽';
      for (let i = 1; i < t.length; i++) t[i].textContent = ''; n++; continue; }
    if (txt.length >= 3 && txt.length <= 40) { const x = t[t.length - 1];
      x.textContent = x.textContent + ' Константинопольская-Длиннофамильная'; n++; }
  }
  for (const l of document.querySelectorAll('ul,ol')) { const it = l.querySelectorAll(':scope > li');
    if (it.length >= 2 && it.length < 8) for (let i = it.length; i < 12; i++) l.appendChild(it[i % it.length].cloneNode(true)); }
  return n;
})()"""

#: Что на стресс-данных считается поломкой: текст вылез, перекрыт, обрезан.
СТРЕСС_ПРАВИЛА = {"text-overflow", "text-occlusion", "clipped-overflow"}

#: Чего замер в браузере измерить не смог: это не находка и не «чисто».
НЕ_ИЗМЕРЕНО = {"contrast-unmeasured"}


def проход_по_снимкам(папка: Path) -> tuple:
    """(находки, не измерено, снято ли). Снимки пишет shots.py в фазе 5.5."""
    f = папка / ".superstack" / "shots" / "index.json"
    try:
        оглавление = json.loads(f.read_text("utf-8"))
    except (OSError, ValueError):
        return [], [], False
    F, нет = [], []
    снято = False
    for s in оглавление.get("shots") or []:
        craft = (s.get("probe") or {}).get("craft")
        if not isinstance(craft, dict):
            continue
        снято = True
        где = f"экран {s.get('screen', '?')} · {s.get('width', '?')}"
        стресс = (s.get("probe") or {}).get("craft_stress")
        if isinstance(стресс, dict):
            for правило, места in (стресс.get("findings") or {}).items():
                if правило in СТРЕСС_ПРАВИЛА:
                    for м in (места or [])[:3]:
                        F.append(находка("stress-overflow", где + " · стресс-данные", 0,
                                         f"{м.get('where', '')} {м.get('value', '')}".strip()))
        for правило, места in (craft.get("findings") or {}).items():
            for м in места or []:
                текст = f"{м.get('where', '')} {м.get('value', '')}".strip()
                if правило in НЕ_ИЗМЕРЕНО:
                    нет.append({"rule": правило, "file": где, "where": текст})
                elif правило == "contrast":
                    # Ниже 3:1 текст не читается совсем; от 3 до 4.5 — слабый
                    # контраст, но так делают и хорошие сайты (замер 06.12.2026).
                    try:
                        отношение = float(str(м.get("value", "")).split(":")[0])
                    except ValueError:
                        отношение = 0.0
                    F.append(находка("contrast" if отношение < 3 else "contrast-low", где, 0, текст))
                else:
                    F.append(находка(правило, где, 0, текст))
    return F, нет, снято


# ------------------------------------------------- Impeccable снаружи, если стоит

def найти_impeccable() -> "str | None":
    """Установленный Impeccable: исполняемый файл в папке скилла или в PATH.

    Через `npx -y` не зовем: это скачивание из сети без спроса. Не стоит —
    ничего не ставим и не предлагаем.
    """
    import shutil as sh
    sys.path.insert(0, str(ЗДЕСЬ))
    import host
    дом = host.профиль().parent  # домашняя папка: одно место, tools/host.py
    кандидаты = [Path.cwd() / ".claude" / "skills" / "impeccable" / "scripts" / "impeccable",
                 дом / ".claude" / "skills" / "impeccable" / "scripts" / "impeccable",
                 дом / ".agents" / "skills" / "impeccable" / "scripts" / "impeccable"]
    for к in кандидаты:
        if к.is_file():
            return str(к)
    return sh.which("impeccable")


def взгляд_со_стороны(папка: Path) -> "dict | None":
    """Проверка Impeccable как независимый взгляд. Сдачу не держит.

    Телеметрия выключена (по их документации она включена по умолчанию).
    Код 2 у них значит «есть находки», 1 — «не смог»: не путать со сбоем.
    """
    import os
    import subprocess
    exe = найти_impeccable()
    if not exe:
        return None
    env = {**os.environ, "DO_NOT_TRACK": "1", "IMPECCABLE_NO_TELEMETRY": "1"}
    try:
        p = subprocess.run([exe, "detect", "--json", str(папка)], capture_output=True,
                           encoding="utf-8", errors="replace", timeout=180, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"tool": "impeccable", "ok": False, "why": str(e)[:120]}
    try:
        находки = json.loads(p.stdout or "[]")
    except ValueError:
        находки = None
    if p.returncode not in (0, 2) or not isinstance(находки, list):
        return {"tool": "impeccable", "ok": False,
                "why": (p.stderr or p.stdout or "").strip()[:120] or f"код {p.returncode}"}
    версия = ""
    try:
        версия = subprocess.run([exe, "--version"], capture_output=True, encoding="utf-8", errors="replace",
                                timeout=20, env=env).stdout.strip()[:40]
    except (OSError, subprocess.TimeoutExpired):
        pass
    return {"tool": "impeccable", "ok": True, "version": версия, "count": len(находки),
            "rules": sorted({str(x.get("antipattern")) for x in находки if isinstance(x, dict)})}


# ------------------------------------------------------------------- вкус

def вкус(папка: Path) -> list:
    try:
        return json.loads((папка / ВКУС).read_text("utf-8")).get("rules", [])
    except (OSError, ValueError):
        return []


def добавить_вкус(папка: Path, правило: str, цитата: str) -> tuple:
    """Правило вкуса пишется только после «да» человека: предложи и остановись.

    Неверное правило повторялось бы в каждом следующем таске, поэтому его
    утверждает человек своими словами, а причину модель не выдумывает.
    """
    sys.path.insert(0, str(ЗДЕСЬ))
    import said
    if not правило.strip():
        return CALL, "правило пустое"
    if not цитата.strip() or not said.has(папка, цитата):
        return FAILED, ("правило вкуса пишется только после «да» человека: его слов "
                        "в сообщениях нет. Предложи правило и спроси")
    f = папка / ВКУС
    f.parent.mkdir(parents=True, exist_ok=True)
    правила = [r for r in вкус(папка) if r.get("rule") != правило.strip()]
    правила.append({"rule": правило.strip(), "quote": цитата})
    f.write_text(json.dumps({"rules": правила}, ensure_ascii=False, indent=1) + "\n", "utf-8")
    return CLEAN, f"правило вкуса записано: {правило.strip()}"


# ------------------------------------------------------------------- отчет

def итог(папка: Path, F: list) -> dict:
    R = каталог()
    искл = исключения(папка)
    живые, снятые = [], []
    for нх in F:
        e = снято(нх, искл)
        r = R.get(нх["rule"], {})
        нх = {**нх, "level": r.get("level", "advice"), "what": r.get("what", ""),
              "fix": r.get("fix", "")}
        (снятые.append({**нх, "quote": e.get("quote")}) if e else живые.append(нх))
    уровни = {л: sum(1 for x in живые if x["level"] == л) for л in ("blocks", "warn", "advice")}
    return {"findings": живые, "lifted": снятые, "counts": уровни,
            "code": FOUND if уровни["blocks"] else CLEAN}


def печать(отчет: dict) -> None:
    c = отчет["counts"]
    print(f"дизайн: держат сдачу {c['blocks']} · предупреждений {c['warn']} · советов {c['advice']}")
    for нх in отчет["findings"]:
        print(f"  [{нх['level']}] {нх['rule']} · {нх['file']}:{нх['line']} · {нх['what']} → {нх['fix']}")
    for нх in отчет["lifted"]:
        print(f"  исключено по твоей просьбе: {нх['what']} · «{нх['quote']}»")
    вн = отчет.get("external")
    if вн:
        print(f"  проверка Impeccable {вн.get('version', '')}: находок {вн['count']}" if вн.get("ok")
              else f"  проверка Impeccable не вышла: {вн.get('why')}")


def _опция(argv, имя):
    return argv[argv.index(имя) + 1] if имя in argv and argv.index(имя) + 1 < len(argv) else None


def main(argv: list) -> int:
    if not argv or argv[0] not in ("files", "all", "ignore", "taste", "rules"):
        print(__doc__.strip().split("\n\n")[-2], file=sys.stderr)
        return CALL
    if argv[0] == "rules":
        R = каталог()
        if "--json" in argv:
            print(json.dumps(list(R.values()), ensure_ascii=False, indent=1))
        else:
            for r in R.values():
                print(f"{r['id']:28} {r['level']:7} {r['check']:6} {r['what']}")
        return CLEAN
    if len(argv) < 2:
        return CALL
    папка = Path(argv[1])
    if not папка.is_dir():
        print(f"нет папки: {папка}", file=sys.stderr)
        return FAILED
    if argv[0] == "taste":
        правило, цитата = _опция(argv, "--rule"), _опция(argv, "--quote")
        if правило is None or цитата is None:
            return CALL
        код, текст = добавить_вкус(папка, правило, цитата)
        print(текст, file=sys.stderr if код else sys.stdout)
        return код
    if argv[0] == "ignore":
        правило, цитата = _опция(argv, "--rule"), _опция(argv, "--quote")
        if not правило or цитата is None:
            return CALL
        код, текст = добавить_исключение(папка, правило, цитата,
                                         _опция(argv, "--value"), _опция(argv, "--file"))
        print(текст, file=sys.stderr if код else sys.stdout)
        return код
    if not файлы(папка):
        print("проверять нечего: в папке нет HTML и CSS", file=sys.stderr)
        return FAILED
    F = проход_по_файлам(папка)
    нет, снято = [], None
    if argv[0] == "all":
        Fс, нет, снято = проход_по_снимкам(папка)
        F += Fс
    отчет = итог(папка, F)
    if argv[0] == "all":
        со_стороны = взгляд_со_стороны(папка)
        if со_стороны:
            отчет["external"] = со_стороны
        отчет["unmeasured"] = нет
        if not снято:
            # Без снимков половина правил не мерилась: это не «чисто».
            отчет["shots"] = "нет снимков фазы 5.5 с замером дизайна"
            отчет["code"] = FOUND if отчет["code"] == FOUND else FAILED
    if "--json" in argv:
        print(json.dumps(отчет, ensure_ascii=False, indent=1))
    else:
        печать(отчет)
    return отчет["code"]


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
