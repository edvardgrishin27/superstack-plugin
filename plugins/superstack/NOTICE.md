# NOTICE

SUPERSTACK (MIT, Copyright (c) 2026 Edvard Grishin) включает части, основанные
на чужой открытой работе. Они переписаны своими словами и изменены для
SUPERSTACK. Авторы ниже SUPERSTACK не одобряли и за него не отвечают; их
имена названы только как источник.

## Impeccable

- Автор: Paul Bakaus. Copyright 2025 Paul Bakaus.
- Источник: https://github.com/pbakaus/impeccable, версия 4.13.1, коммит 2c8eadf.
- Лицензия: Apache License 2.0, полный текст в `licenses/Apache-2.0-impeccable.txt`.
- Что взято: правила проверки дизайна (идентификаторы правил, пороги, условия
  срабатывания) из реестра детектора `crates/foundation/src/registry.rs`;
  базовый уровень качества и список «не делай без просьбы» из
  `reference/craft-floor.md`; режимы страницы из `SKILL.md`.
- Что изменено: правила переписаны на русском своими словами; детектор не
  используется, проверка написана заново на Python (`tools/craft_check.py`);
  введены три уровня (блокирует, предупреждение, совет), часть уровней
  изменена (каждое изменение записано полем `changed` в
  `data/design-checks.json`); исключения только словами человека; добавлены
  свои правила (шрифт без кириллицы).
- NOTICE самого Impeccable называет сторонние части (ios и android из
  platform-design-skills, шрифты расширения, autoconsent). К взятому
  SUPERSTACK они не относятся: эти части не использовались.

## Skills For Design Engineers

- Автор: Emil Kowalski. Copyright (c) 2026 Emil Kowalski.
- Источник: https://github.com/emilkowalski/skills, коммит f2a50de.
- Лицензия: MIT, полный текст в `licenses/MIT-emil-kowalski.txt`.
- Что взято: правила движения и касания (длительности, кривые, scale(0.95),
  отклик на нажатие, hover при мыши, prefers-reduced-motion, поля ввода
  16 px, 44 px, 100dvh, safe-area), замер сдвигов макета.
- Что изменено: переписано своими словами, превращено в проверки кодом и в
  правила свода ремесла (`data/craft-rules.json`, правила 6-14); порог
  сдвига макета 0.1 наш.

## Где это лежит

| Файл SUPERSTACK | Основан на |
|---|---|
| `tools/craft_check.py` | Impeccable (реестр правил), Emil Kowalski (движение, касание, сдвиги макета) |
| `data/design-checks.json` | то же, по правилу: поле `source` |
| `data/craft-rules.json`, правила 6-14 | Impeccable craft-floor, Emil Kowalski emil-design-eng и mobile-native |
| `skills/go/phases/direction.md`, режимы и тема из сцены | Impeccable SKILL.md, craft-floor |
| `skills/change/SKILL.md`, правило вкуса с «да» человека | Emil Kowalski learn-taste |
| `tools/craft_check.py`, стресс-данные | Emil Kowalski break-ui |
| `data/template-signs.json`, признаки hero-metric, emoji-icons, mono-costume, icon-tile-stack, monotonous-spacing | Impeccable craft-floor и реестр правил |
