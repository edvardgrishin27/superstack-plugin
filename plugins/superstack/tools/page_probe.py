#!/usr/bin/env python3
"""SUPERSTACK — замер отрисованной страницы и вердикт по нему.

Зачем. Проверка по исходникам (`page_check.py`) видит текст файлов, а не
страницу. Страница, которая отрисовалась белой, упала с ошибкой при загрузке
или на телефоне уезжает вбок, по исходникам выглядит нормально и проходит.
Здесь меряется то, что видит человек: отрисованный текст, картинки, ошибки
загрузки и ширина документа.

Модуль из двух частей:
  - ЗАМЕР — выражение, которое браузер выполняет внутри страницы; оно
    возвращает видимый текст, число видимых картинок, ширину документа и
    самый широкий элемент селектором;
  - `вердикт` — чистая функция: замеры всех экранов и ширин на входе,
    причины провала на выходе. Браузер ей не нужен, и тест кормит её
    напрямую.

Снимает и зовёт замер `shots.py` в том же браузере, что делает снимки:
второй подъём браузера удвоил бы время и разошёлся бы со снимком в том,
какую страницу видели.

Провал (код 1) на любой из двух ширин:
  (а) белый экран: нет видимого текста и нет картинок, svg, canvas, video;
  (б) ошибка при загрузке: исключение страницы или ошибка в консоли;
  (в) заглушек в отрисованном тексте больше порога `page_check.PLACEHOLDER_LIMIT`;
  (г) на ширине 375 документ шире окна: страница уезжает вбок;
  (д) факт о бизнесе, которого нет в словах человека и который не помечен
      «Пример» (`data-sample`) — см. `invented_facts.py`.

Движение, состояния, фокус, подписи картинок здесь не меряются: для этого
нужна договорённость, как перевести чужое приложение в «ошибку» или
«загрузку», а её нет.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import page_check  # noqa: E402

#: Ширина телефона: на ней меряется прокрутка вбок. На ноутбуке широкая
#: таблица со своей прокруткой — нормальное дело, на телефоне — поломка.
ТЕЛЕФОН = 375

#: Выполняется внутри страницы. Метка в начале — чтобы подставной браузер
#: узнал замер среди прочих выражений.
ЗАМЕР = r"""/*superstack-probe*/(() => {
  const видим = (e) => {
    const r = e.getBoundingClientRect(), s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none';
  };
  const media = [...document.querySelectorAll('img, svg, canvas, video, picture')]
    .filter(видим).length;
  const vw = window.innerWidth;
  let widest = null, max = vw;
  for (const e of document.querySelectorAll('body *')) {
    const right = e.getBoundingClientRect().right;
    if (right > max + 1) {
      max = right;
      widest = e.tagName.toLowerCase() + (e.id ? '#' + e.id : '')
        + (typeof e.className === 'string' && e.className.trim()
           ? '.' + e.className.trim().split(/\s+/).join('.') : '');
    }
  }
  const sample = [...document.querySelectorAll('[data-sample]')].filter(видим)
    .map(e => e.innerText || '');
  return {text: document.body ? document.body.innerText : '', media,
          scrollWidth: document.documentElement.scrollWidth, viewport: vw,
          widest, sample};
})()"""


def ошибки_из_событий(события: list) -> list:
    """Тексты ошибок: исключения страницы, console.error, ошибки журнала."""
    out = []
    for m in события:
        метод, p = m.get("method"), m.get("params") or {}
        if метод == "Runtime.exceptionThrown":
            d = p.get("exceptionDetails") or {}
            out.append(((d.get("exception") or {}).get("description")
                        or d.get("text") or "исключение").splitlines()[0])
        elif метод == "Runtime.consoleAPICalled" and p.get("type") == "error":
            out.append(" ".join(str(a.get("value", a.get("description", "")))
                                for a in p.get("args") or []) or "console.error")
        elif метод == "Log.entryAdded" and (p.get("entry") or {}).get("level") == "error":
            out.append((p.get("entry") or {}).get("text") or "ошибка")
    return out


def заглушки(текст: str) -> list:
    """Разные заглушки в отрисованном тексте; метка и образец — из page_check."""
    found = set()
    for m in re.finditer(re.escape(page_check.PLACEHOLDER) + r"([^\]]*)", текст or ""):
        что = m.group(1).strip()
        if что and что != "...":
            found.add(что)
    return sorted(found)


def вердикт(замеры: list) -> list:
    """Причины провала по всем замерам. Пусто — страница годится.

    Замер: screen, width, text, media, errors, scrollWidth, viewport, widest.
    Причина: screen, width, why (ключ надписи), detail, и selector для
    прокрутки — он остаётся в JSON и в строку для человека не идёт.
    """
    out = []
    for z in замеры:
        где = {"screen": z.get("screen"), "width": z.get("width")}
        текст = (z.get("text") or "").strip()
        if not текст and not z.get("media"):
            out.append({**где, "why": "probe_white_screen"})
        if z.get("errors"):
            out.append({**где, "why": "probe_errors", "detail": z["errors"][0]})
        найдено = заглушки(текст)
        if len(найдено) > page_check.PLACEHOLDER_LIMIT:
            out.append({**где, "why": "probe_placeholders", "detail": len(найдено)})
        if z.get("invented"):
            # Факт о бизнесе, которого человек не говорил и который не помечен
            # «Пример» (invented_facts.py): правдоподобная выдумка уезжает на
            # сайт как правда (замер 07.12.2026).
            out.append({**где, "why": "probe_invented_facts",
                        "detail": "; ".join(f"«{ф['text']}» ({ф['kind']})"
                                            for ф in z["invented"][:3])})
        if (z.get("width") == ТЕЛЕФОН
                and int(z.get("scrollWidth") or 0) > int(z.get("viewport") or ТЕЛЕФОН)):
            out.append({**где, "why": "probe_scrolls_sideways",
                        "selector": z.get("widest")})
    return out
