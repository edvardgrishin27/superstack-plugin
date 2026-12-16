# SUPERSTACK на Codex

Статус: 16 декабря 2026 года живой прогон на Codex дошел от просьбы до
готового сайта, хуки записали слова человека и держали конец хода. Браузер
для просмотра страницы Codex запускает только с твоего разрешения: в этом
прогоне разрешить было некому, и итог честно вышел «Сделано не всё».

Остальное взято из документации Codex и сверено 5 декабря 2026 года
(`data/hosts/codex.json`, строки с адресом и датой).

## Фраза для агента

Дай Codex этот текст, он сделает сам.

```
Поставь мне SUPERSTACK. Выполни в терминале:

codex plugin marketplace add edvardgrishin27/superstack-plugin

Потом скопируй файлы помощников из пакета в мою папку помощников Codex:
plugins/superstack/hosts/codex/agents/*.toml в ~/.codex/agents/
(папку создай, если ее нет; файлы с теми же именами замени).
Больше ничего не устанавливай. Когда закончишь, скажи человеку одной строкой
открыть в приложении ChatGPT раздел Plugins, выбрать маркетплейс superstack и
нажать Install.
```

## Фраза про доверие хукам

Codex не запускает хуки плагина, пока ты их не проверишь. Без этого «готово»
держит только инструмент сдачи, а не проверка в конце хода.

> Открой Settings > Hooks (или «Review hooks») и доверь хукам SUPERSTACK.

После обновления плагина Codex попросит доверить их заново: доверие хукам
идет по их содержимому.

## Чем Codex отличается

- Модель помощников: на Codex помощник наследует модель главного. Тиры
  SUPERSTACK названы моделями Claude, и сопоставления с моделями Codex нет.
- Ограничение инструментов помощника на Codex не описано, поэтому приемщик
  «только читает» по своему тексту роли, а не по запрету хоста.
- Журналы сессий Codex в документации не описаны: замер расхода на Codex
  честно отвечает «не измерено».

---

# SUPERSTACK on Codex

Status: on 16 December 2026 a live run on Codex went from the request to a
finished site; the hooks recorded the person's words and held the end of the
turn. Codex starts a browser to look at the page only with your permission:
nobody could grant it in that run, so the result honestly read "not all done".

The rest comes from the Codex documentation, checked on 5 December
2026 (`data/hosts/codex.json`, each row with its address and date).

## The sentence for the agent

```
Install SUPERSTACK for me. Run in the terminal:

codex plugin marketplace add edvardgrishin27/superstack-plugin

Then copy the helper files from the package into my Codex helpers folder:
plugins/superstack/hosts/codex/agents/*.toml into ~/.codex/agents/
(create the folder if missing; replace files with the same names).
Install nothing else. When done, tell the person in one line to open Plugins
in the ChatGPT app, choose the superstack marketplace and press Install.
```

## The sentence about trusting hooks

Codex does not run plugin hooks until you review them. Without that, only the
hand-over tool holds "done", not the end-of-turn check.

> Open Settings > Hooks (or "Review hooks") and trust the SUPERSTACK hooks.

After a plugin update Codex asks again: hook trust follows their content.
