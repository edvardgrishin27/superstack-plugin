# SUPERSTACK на DeepSeek Harness

Статус: в работе (волна 10). Пакет, мост хуков и ядро в окружении DeepSeek
Harness проверены тестами. Живой прогон в настольном приложении 0.2.2-rc.3
идет: навыки, проверка конца хода и ответы в окне вопросов работают.

Все ниже сверено с исходниками и документацией DeepSeek Harness 5 декабря
2026 года (`data/hosts/deepseek.json`, адрес и дата в каждой строке).

## Как это устроено

Своего кода для DeepSeek Harness нет. Его официальный мост
`@deepseek-ai/dsh-hooks-claude-code` исполняет `hooks.json` Claude Code, а
навыки он находит сам в папке `~/.dsh/skills`. В настольном приложении
сессии живут внутри режима, поэтому мост ставится в отдельный режим
SUPERSTACK: это копия стандартного режима плюс мост. Стандартный режим не
меняется.

## Фраза для агента

```
Поставь мне SUPERSTACK для DeepSeek Harness. Выполни в терминале:

DSH="/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh"
V=$("$DSH" --version)
git clone https://github.com/edvardgrishin27/superstack-plugin ~/superstack-plugin
python3 ~/superstack-plugin/plugins/superstack/tools/dsh_package.py build ~/.dsh/packs/superstack
"$DSH" plugin --profile desktop add @deepseek-ai/dsh-hooks-claude-code@$V @deepseek-ai/dsh-hook-protocol@$V
mkdir -p ~/.dsh/skills && cp -R ~/.dsh/packs/superstack/skills/. ~/.dsh/skills/
T=$(mktemp -d) && mkdir -p "$T/profiles" && cp -R ~/.dsh/profiles/desktop "$T/profiles/copy"
DSH_HOME="$T" "$DSH" --profile copy --dump-config > "$T/dump.yml"
cp ~/.dsh/profiles/desktop/cordis.patch.yml ~/.dsh/profiles/desktop/cordis.patch.yml.bak
python3 ~/superstack-plugin/plugins/superstack/tools/dsh_package.py patch ~/.dsh/packs/superstack "$T/dump.yml" >> ~/.dsh/profiles/desktop/cordis.patch.yml

Больше ничего не устанавливай. Когда закончишь, скажи человеку одной строкой:
закрыть и снова открыть DeepSeek Harness, а в новой сессии выбрать режим SUPERSTACK.
```

Мост и его библиотека ставятся той же версии, что приложение: у пакетов
предварительной версии нет обещания совместимости. Библиотеку
`dsh-hook-protocol` мост сам не тянет, без нее он молча не загружается.

Обновление: `git -C ~/superstack-plugin pull`, затем `build` и копия навыков.
После обновления самого DeepSeek Harness повтори все команды: режим
SUPERSTACK собран из стандартного режима этой версии.

## Чем DeepSeek Harness отличается

- Песочница «запись в рабочей области» не пускает писать вне папки проекта.
  Поэтому данные SUPERSTACK лежат в самом проекте, в `.superstack/host`, и в
  снимки и git не попадают.
- Хук сообщений получает весь шаг разом: слова человека вместе с текстом
  самой программы. Поэтому его слова засчитываются только из окна вопросов
  (`ask_user_question`), а не из чата.
- Проверка конца хода держит «готово» через мост. Предела подряд идущих
  удержаний у моста нет, его держит сама SUPERSTACK.
- Событие старта сессии в режиме до хуков не доходит: подсказка первого
  запуска не показывается.
- Сжатия разговора как события нет: сводку для продолжения после сжатия
  система не оставит.
- Помощники задаются режимом, а не файлами: тиры SUPERSTACK не доезжают.
- Холста дизайна нет: дизайн приходит файлами в `.superstack/design`.
- Расход не измеряется: журнал сессии сжат и хукам не отдается.

---

# SUPERSTACK on DeepSeek Harness

Status: in progress (wave 10). The package, the hook bridge and the core in a
DeepSeek Harness environment are tested. A live run in the desktop app
0.2.2-rc.3 is going: skills, the end-of-turn check and answers in the question
window work.

Everything below was checked against the DeepSeek Harness sources and
documentation on 5 December 2026 (`data/hosts/deepseek.json`, each row with its
address and date).

## How it works

There is no code of our own for DeepSeek Harness. Its official bridge
`@deepseek-ai/dsh-hooks-claude-code` runs the Claude Code `hooks.json`, and it
finds skills by itself in `~/.dsh/skills`. In the desktop app sessions live
inside a mode, so the bridge goes into a separate SUPERSTACK mode: a copy of the
standard mode plus the bridge. The standard mode is not changed.

## The sentence for the agent

Use the same commands as in the Russian section above. When done, tell the
person in one line to quit and reopen DeepSeek Harness and pick the SUPERSTACK
mode in a new session.

The bridge and its library are installed at the same version as the app.
`dsh-hook-protocol` is not pulled in by the bridge, and without it the bridge
silently does not load.

## How DeepSeek Harness differs

- The workspace-write sandbox blocks writes outside the project folder, so
  SUPERSTACK keeps its data in the project, in `.superstack/host`, outside
  snapshots and git.
- The prompt hook receives the whole step at once: the person's words together
  with the app's own text. So the person's words count only from the question
  window (`ask_user_question`), not from the chat.
- The end-of-turn check holds «done» through the bridge. The bridge has no cap
  on repeated holds; SUPERSTACK keeps its own.
- The session-start event does not reach hooks inside a mode: the first-run
  hint is not shown.
- There is no compaction event: no summary is left for continuing after it.
- Helpers are defined by the mode, not by files: SUPERSTACK tiers do not apply.
- There is no design canvas: design comes as files in `.superstack/design`.
- Usage is not measured: the session log is compressed and not given to hooks.
