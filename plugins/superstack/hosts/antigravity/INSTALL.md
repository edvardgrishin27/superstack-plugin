# SUPERSTACK на Antigravity

Статус: в работе (волна 9). Пакет, мост хуков и сквозной прогон ядра в
окружении Antigravity проверены тестами. Живого прогона в Antigravity еще не
было, поэтому витрина о нем пока молчит.

Все ниже сверено с документацией Antigravity 5 декабря 2026 года
(`data/hosts/antigravity.json`, адрес и дата в каждой строке).

## Фраза для агента

Antigravity берет плагин из папки `~/.gemini/config/plugins/`. Пакет для него
собирается из исходника прямо в эту папку. Дай агенту этот текст:

```
Поставь мне SUPERSTACK для Antigravity. Выполни в терминале:

git clone https://github.com/edvardgrishin27/superstack-plugin ~/superstack-plugin
python3 ~/superstack-plugin/plugins/superstack/tools/agy_package.py build ~/.gemini/config/plugins/superstack

Больше ничего не устанавливай. Когда закончишь, скажи человеку одной строкой
открыть в Antigravity раздел плагинов, вкладку Installed, и проверить, что
superstack включен.
```

Обновление: `git -C ~/superstack-plugin pull`, затем та же команда `build`.
Проверить, что пакет не разошелся с исходником:
`python3 ~/superstack-plugin/plugins/superstack/tools/agy_package.py check ~/.gemini/config/plugins/superstack`.

## Чем Antigravity отличается

- Отдельного доверия хукам нет: хуки работают, пока плагин включен.
- Хук, который упал, Antigravity пропускает молча. Поэтому мост SUPERSTACK
  всегда отвечает сам и на собственном сбое держит ход с названной причиной.
- Главный агент может работать на Claude Opus 5.5 или Sonnet 5.5 (тарифы
  Pro и Ultra) или на Gemini 4. Помощнику же задается только уровень
  (inherit, flash, pro), а не модель: тиры SUPERSTACK не доезжают, помощник
  берет модель главного. Выбери Claude Opus 5.5 главным, и помощники пойдут на нем.
- Сжатия разговора как события нет: сводку для продолжения после сжатия
  система не оставит.
- Холста дизайна нет: дизайн приходит картинками.
- Расход не измеряется: формат журнала разговора не описан, замер отвечает
  «не измерено».

---

# SUPERSTACK on Antigravity

Status: in progress (wave 9). The package, the hook bridge and the core
end-to-end run in an Antigravity environment are tested. No live run in
Antigravity yet, so the showcase does not mention it.

Everything below was checked against the Antigravity documentation on
5 December 2026 (`data/hosts/antigravity.json`, each row with its address and date).

## The sentence for the agent

Antigravity loads plugins from `~/.gemini/config/plugins/`. The package is built
from the source straight into that folder. Give the agent this text:

```
Install SUPERSTACK for Antigravity for me. Run in the terminal:

git clone https://github.com/edvardgrishin27/superstack-plugin ~/superstack-plugin
python3 ~/superstack-plugin/plugins/superstack/tools/agy_package.py build ~/.gemini/config/plugins/superstack

Install nothing else. When done, tell the person in one line to open the
plugins section in Antigravity, the Installed tab, and check that superstack is on.
```

Update: `git -C ~/superstack-plugin pull`, then the same `build` command.

## How Antigravity differs

- No separate hook trust: hooks run while the plugin is enabled.
- A crashed hook is skipped silently, so the SUPERSTACK bridge always answers
  itself and holds the turn with a named reason on its own failure.
- The main agent can run on Claude Opus 5.5 or Sonnet 5.5 (Pro and Ultra
  plans) or on Gemini 4. A helper only gets a tier (inherit, flash, pro), not
  a model: SUPERSTACK tiers do not reach it, it inherits the main model.
- No compaction event: no summary is left for resuming after compaction.
- No design canvas: design comes as pictures.
- Spend is not measured: the conversation log format is not documented.
