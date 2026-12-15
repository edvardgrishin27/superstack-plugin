#!/usr/bin/env python3
"""SUPERSTACK — разбор цвета: запись, яркость, прозрачность, контраст.

Вынесено из `design_pull.py`, когда разбор вырос: гейт дизайна держит
правила, а этот модуль только считает. Считает честно в одном месте, где
раньше врал: прозрачность. `rgba(255,255,255,0.3)` на почти чёрном фоне
давал 19.78:1, хотя на экране такой текст едва виден. Теперь полупрозрачный
цвет сперва смешивается с тем, на чём лежит, и только потом считается
контраст. Смешать не с чем (фон тоже прозрачен) или альфа не разобрана —
ответ «не вычислен», а не лучший возможный результат.
"""
from __future__ import annotations

import math
import re

_HEX = re.compile(r"#[0-9a-fA-F]{3,8}(?![0-9a-fA-F])")
_ФУНК = re.compile(r"\b(?:rgba?|hsla?|oklch|oklab)\(\s*[^()]*?\)", re.I)


def нормальный(цвет: str) -> str:
    """Одно и то же значение, записанное по-разному, — одно значение.

    `#0A0A0C` и `#0a0a0c`, `rgb(10, 10, 12)` и `rgb(10 10 12)` различаются
    только записью. Без нормализации проверка «объявленное встречается в
    дизайне» проваливалась бы на регистре — то есть ровно там, где всё верно.
    """
    c = цвет.strip().lower()
    if c.startswith("#"):
        h = c[1:]
        if len(h) in (3, 4):
            h = "".join(ch * 2 for ch in h)
        return "#" + h
    c = re.sub(r"[\s,]+", " ", c)
    return c.replace("( ", "(").replace(" )", ")")


def _канал(v: float) -> float:
    v = max(0.0, min(255.0, v)) / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def _из_oklch(L: float, C: float, H: float) -> float:
    """OKLCH → яркость по WCAG. Переход точный, а не приблизительный.

    Токены в oklch — не экзотика: так их пишут в свежих проектах. Отказ считать
    их означал бы, что контраст не проверяется ровно там, где палитра новее.
    """
    h = math.radians(H)
    a, b = C * math.cos(h), C * math.sin(h)
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.2914855480 * b
    l, m, s = l_ ** 3, m_ ** 3, s_ ** 3
    r = 4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s
    зажать = lambda x: 0.0 if x < 0 else (1.0 if x > 1 else x)   # noqa: E731
    return 0.2126 * зажать(r) + 0.7152 * зажать(g) + 0.0722 * зажать(bl)


def _из_hsl(H: float, S: float, L: float) -> "tuple | None":
    """HSL → sRGB. Формат живой: так пишут палитры в половине шаблонов.

    Без перевода контраст на таком токене остался бы «не вычислен» — то есть
    самый частый случай попадал бы в непроверенные.
    """
    c = (1 - abs(2 * L - 1)) * S
    x = c * (1 - abs(((H / 60.0) % 2) - 1))
    m = L - c / 2
    сектор = int((H % 360) // 60)
    таблица = ((c, x, 0), (x, c, 0), (0, c, x), (0, x, c), (x, 0, c), (c, 0, x))
    r, g, b = таблица[сектор]
    return ((r + m) * 255, (g + m) * 255, (b + m) * 255)


def _части(внутри: str) -> list:
    return [p for p in re.split(r"[ /]+", внутри.strip()) if p and p != "/"]


def _вещественное(s: str, из_ста: bool = False) -> "float | None":
    s = s.strip().rstrip("deg").strip()
    try:
        if s.endswith("%"):
            v = float(s[:-1])
            return v / 100.0 if из_ста else v * 255.0 / 100.0
        return float(s)
    except ValueError:
        return None


def яркость(цвет: str) -> "float | None":
    """Относительная яркость по WCAG. Не смогли разобрать — None, а не ноль.

    Ноль вместо «не знаю» — это чёрный: контраст к белому фону вышел бы 21:1, и
    непонятый цвет проезжал бы ворота с лучшим возможным результатом.
    """
    c = нормальный(цвет)
    if c.startswith("#"):
        h = c[1:]
        if len(h) not in (6, 8):
            return None
        try:
            r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return None
        return 0.2126 * _канал(r) + 0.7152 * _канал(g) + 0.0722 * _канал(b)
    m = re.match(r"rgba?\((.*)\)$", c)
    if m:
        ч = _части(m.group(1))
        if len(ч) < 3:
            return None
        n = [_вещественное(x) for x in ч[:3]]
        if any(x is None for x in n):
            return None
        return 0.2126 * _канал(n[0]) + 0.7152 * _канал(n[1]) + 0.0722 * _канал(n[2])
    m = re.match(r"hsla?\((.*)\)$", c)
    if m:
        ч = _части(m.group(1))
        if len(ч) < 3:
            return None
        H = _вещественное(ч[0])
        S = _вещественное(ч[1], из_ста=True)
        L = _вещественное(ч[2], из_ста=True)
        if H is None or S is None or L is None:
            return None
        rgb = _из_hsl(H, S, L)
        return (0.2126 * _канал(rgb[0]) + 0.7152 * _канал(rgb[1])
                + 0.0722 * _канал(rgb[2]))
    m = re.match(r"oklch\((.*)\)$", c)
    if m:
        ч = _части(m.group(1))
        if len(ч) < 3:
            return None
        L = _вещественное(ч[0], из_ста=True)
        C = _вещественное(ч[1])
        H = _вещественное(ч[2])
        if L is None or C is None or H is None:
            return None
        return _из_oklch(L, C, H)
    return None


def контраст(a: str, b: str) -> "float | None":
    la, lb = яркость(a), яркость(b)
    if la is None or lb is None:
        return None
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _rgb(цвет: str) -> "tuple | None":
    """(r, g, b) в 0..255 для hex, rgb и hsl. oklch сюда не переводится."""
    c = нормальный(цвет)
    if c.startswith("#"):
        h = c[1:]
        if len(h) not in (6, 8):
            return None
        try:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        except ValueError:
            return None
    m = re.match(r"rgba?\((.*)\)$", c)
    if m:
        ч = _части(m.group(1))
        n = [_вещественное(x) for x in ч[:3]]
        return None if len(ч) < 3 or any(x is None for x in n) else tuple(n)
    m = re.match(r"hsla?\((.*)\)$", c)
    if m:
        ч = _части(m.group(1))
        if len(ч) < 3:
            return None
        H, S, L = (_вещественное(ч[0]), _вещественное(ч[1], из_ста=True),
                   _вещественное(ч[2], из_ста=True))
        return None if None in (H, S, L) else _из_hsl(H, S, L)
    return None


def альфа(цвет: str) -> "float | None":
    """Непрозрачность 0..1. Нет альфы — 1. Не разобрать — None.

    Читается во всех записях: `#rrggbbaa`, `rgba(r,g,b,0.3)`,
    `rgb(r g b / 30%)`, `hsla(...)`, `oklch(L C H / a)`.
    """
    c = нормальный(цвет)
    if c.startswith("#"):
        h = c[1:]
        if len(h) == 6:
            return 1.0
        if len(h) == 8:
            try:
                return int(h[6:8], 16) / 255.0
            except ValueError:
                return None
        return None
    m = re.match(r"(?:rgba?|hsla?|oklch|oklab)\((.*)\)$", c)
    if not m:
        return None
    ч = _части(m.group(1))
    if len(ч) < 4:
        return 1.0
    a = _вещественное(ч[3], из_ста=True)
    return None if a is None else max(0.0, min(1.0, a))


def смешать(верх: str, низ: str) -> "str | None":
    """Цвет `верх`, положенный на непрозрачный `низ`, как его видит глаз.

    Непрозрачный верх возвращается как есть. Прозрачный низ или неразобранная
    запись — None: смешанное значение придумывать нельзя.
    """
    а_верх, а_низ = альфа(верх), альфа(низ)
    if а_верх is None or а_низ is None:
        return None
    if а_верх >= 1.0:
        return верх
    if а_низ < 1.0:
        return None
    в, н = _rgb(верх), _rgb(низ)
    if в is None or н is None:
        return None
    смесь = [round(а_верх * x + (1 - а_верх) * y) for x, y in zip(в, н)]
    return "#" + "".join(f"{max(0, min(255, v)):02x}" for v in смесь)


def контраст_на(текст: str, фон: str) -> "float | None":
    """Контраст текста, лежащего на фоне, с учётом прозрачности текста.

    Прозрачный фон — None: на чём он сам лежит, токены не знают.
    """
    а_фон = альфа(фон)
    if а_фон is None or а_фон < 1.0:
        return None
    видимый = смешать(текст, фон)
    return None if видимый is None else контраст(видимый, фон)
