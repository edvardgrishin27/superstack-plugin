[🇷🇺 Русский](README.md) · 🇬🇧 English · [🇨🇳 中文](README.zh.md) · [🇪🇸 Español](README.es.md)

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark-en.png">
  <img src="assets/logo-light-en.png" alt="SUPERSTACK" width="620">
</picture>
</p>

### Claude Code that never says "done" until it is proven

**Describe a product in your own words. Get a working version and the address to open it. A check calls it done, not the model.**

[![version](https://img.shields.io/badge/version-0.17.0-1f6feb)](.claude-plugin/marketplace.json)
[![tests](https://img.shields.io/badge/tests-3273-2ea043)](tests)
[![mutations](https://img.shields.io/badge/mutations-1153-8957e5)](tests/mutations/)
[![python](https://img.shields.io/badge/python-3.8%2B-3776ab)](#requirements-and-platforms)
[![dependencies](https://img.shields.io/badge/dependencies-none-555555)](#under-the-hood)
[![license](https://img.shields.io/badge/license-MIT-97ca00)](LICENSE)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-d97757)](#quick-start)
[![build](https://github.com/edvardgrishin27/superstack-plugin/actions/workflows/gates.yml/badge.svg)](https://github.com/edvardgrishin27/superstack-plugin/actions/workflows/gates.yml)

## What it is and why

SUPERSTACK is a plugin for Claude Code. You write one sentence, for example
*"I want a site where people book a haircut"*, and you get a working version.
No programming needed. At the end comes a report with a **How to open it**
section. It holds the link that opens the product in a browser.

An AI agent writes code fast, but it decides on its own when the work is
finished. That is where the familiar trouble comes from. SUPERSTACK closes each
one with a separate mechanism, and each sits in a file you can open.

| What usually goes wrong | How it is solved |
| --- | --- |
| The agent says "done", and the site does not open | The agent cannot finish until the project's automatic checks pass. Words in the chat do not count. After three failed attempts it stops and writes "not fixed" into the report |
| Half of the request got lost on the way | Your sentence is written down verbatim, requirements get numbers. A requirement can be dropped only in your own words |
| The reviewer agrees with the plan the work was built from | The acceptance agent sees only your request and the result. It gets no plan |
| An edit broke something that worked | A snapshot before every edit. "Put it back" restores it in one sentence |
| No idea what is going on or how much is left | A progress page in the browser. Its main number counts only what the machine verified |
| The site presents made-up facts about your business as true | A fact you never stated (credentials, address, prices, reviews) carries an «Example» label or stays a visible blank. The page check catches an unlabelled one |
| Answers full of words you do not know | Answers aim for plain language. In Russian, banned jargon is caught by code |

## What the work looks like

<p align="center">
<a href="assets/dash-now-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-now-en-dark.jpg"><img src="assets/dash-now-en-light.jpg" alt="Writing the code: which part is being built and how long is left" width="32%"></picture></a>
<a href="assets/dash-waiting-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-waiting-en-dark.jpg"><img src="assets/dash-waiting-en-light.jpg" alt="You are needed: the panel calls you when it is your turn" width="32%"></picture></a>
<a href="assets/dash-done-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-done-en-dark.jpg"><img src="assets/dash-done-en-light.jpg" alt="Report: both parts verified by a machine" width="32%"></picture></a>
</p>

The progress panel opens in the Claude Code built-in browser and updates by itself. Left: what is happening and how long is left. Middle: the panel calls you when it is your turn. Right: the report, every part verified by a machine. This is the real page on data from a benchmark run (a sign-up form, two parts), translated for these shots. One button switches the dark and light theme.

<p align="center">
<a href="assets/dash-words-en-dark.jpg"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/dash-words-en-dark.jpg"><img src="assets/dash-words-en-light.jpg" alt="The ledger: your words on the left, how the machine confirmed them on the right" width="100%"></picture></a>
</p>

The ledger lives on the same page. Your request on the left, word for word; what the system inferred is marked apart. The check's exit code and time on the right. The "on the assistant's word" figure stands apart and is never added to the verified one.

## How it works

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/how-it-works-dark.gif">
  <img src="assets/how-it-works-light.gif" alt="The SUPERSTACK inspection line. An order box rides from the request past a requirements stamp, a builder, a test stand and blind acceptance into the done tray" width="100%">
</picture>
</p>

The order box rides along the line. **1** your request, **2** the stamp adds numbered requirements, **3** the builder builds, **4** the test stand, the gate opens only at zero, otherwise the box rides back to the builder, **5** blind acceptance in a closed booth, the reviewer sees only the request slip, **6** done, with the link in the report. At the back, the stop brake and the snapshot reel for put it back.

The plugin takes six steps between the sentence and the address.

1. It writes your sentence down verbatim and asks only what you alone know.
   Who books, what happens on a double booking, what the client sees afterwards.
2. It turns the answers into a requirements list and a description of how the
   product should work. It draws the interface on a canvas and carries colors
   and sizes into the code as exact values.
3. It shows a plan. The first line of code appears after your yes.
4. It hands tasks to a coding agent one at a time. The agent does each one from
   a clean slate, without the tail of earlier conversations.
5. It runs the project's own checks. Until they pass, the work does not count as
   finished.
6. It asks a separate agent to read only your original request and the changes.
   The agent answers one question. Is this what was asked for?

The `/superstack` command checks how your Claude Code is set up, separately, and
changes nothing without your consent.

### When something goes wrong

Three sentences that get you out. No special words to learn.

```mermaid
flowchart LR
    U(["You"]) -- "put it back" --> O["/oops<br/>shows what will return<br/>and rolls back after your yes"]
    U -- "it does not work" --> X["/fix<br/>finds the first<br/>broken link"]
    U -- "stop" --> S["/stop<br/>no new step starts<br/>until you say switch on"]
```

## Quick start

### Without opening a terminal

The plugin runs only in Claude Code. Paste this text into your Claude Code and
it does the rest itself.

```
Install SUPERSTACK for me. Run exactly these three commands in the terminal, one
at a time, and do not stop if the first one comes back red:

CLAUDECODE= claude plugin marketplace add edvardgrishin27/superstack-plugin
CLAUDECODE= claude plugin marketplace update superstack
CLAUDECODE= claude plugin install superstack@superstack

If the first command answers "Marketplace 'superstack' is already installed",
that is not an error, keep going. Always run the second command, it refreshes
the package list. The CLAUDECODE= prefix is required. Install nothing else.
When you are finished, say in one line that it is done and tell the person to
quit the whole application (Cmd+Q on a Mac) and open it again. A new chat in the
same window will not do, plugins are read at startup.
```

Tested on a clean computer and on top of an earlier install.

<details id="inside-this-text">
<summary>What is inside this text</summary>

The first command adds the plugin catalog. If it is already added, the command
exits with code 1, and that is normal. The second command refreshes the package
list. Without it, a computer with an earlier install takes the old list from its
cache and installs the previous version while everything looks successful. The
`CLAUDECODE=` prefix is needed because `claude` refuses to start from inside
another session. Both sequences were run against an isolated config
(`CLAUDE_CONFIG_DIR`).

</details>

### From a terminal

```bash
claude plugin marketplace add edvardgrishin27/superstack-plugin
claude plugin marketplace update superstack
claude plugin install superstack@superstack
```

No prefix is needed here, you are already outside a session. If the catalog is
already added, the first line exits with code 1. That is normal, and
the second line fixes the rest.

Quit Claude Code completely (Cmd+Q on a Mac) and open it again. After that,
write what you need in plain words, no special words to learn. A hint on where
to start arrives together with the answer to your first sentence.

## Commands

There are seven. You do not have to type them, each also answers to plain words.

| Command | Say it in words | What it does |
|---|---|---|
| `/go` | "I want a booking site", "build a bot that…" | Carries a new product or a large part from a sentence to a checked version. Requirements list, spec, canvas design, a plan with your yes, builders at work, exit-code check, security, blind acceptance, project memory, a "How to open it" report |
| `/change` | "fix the button", "change the text", "add a field" | One small edit to something that already works. Snapshot before, edit by a builder, check, snapshot after. If a snapshot fails, it asks "this cannot be undone, continue?" and waits for a yes |
| `/what` | "where am I", "what next", "where did I stop" | One line of state and one next step, which a tool reads from the project files |
| `/stop` | "stop", "switch superstack off", and back with "switch it on" | A pause from one sentence, no terminal commands. While the brake file exists, no new step starts. It does not interrupt work already running |
| `/oops` | "undo", "put it back" | Returns the project folder to its state before the edit, or the Claude Code settings the system changed itself. It shows what will come back first and rolls back after your consent. If there is nothing to return to, it answers "nowhere to go back to" |
| `/fix` | "it does not work", "nothing happens", "error again" | Checks the links of the system itself in order and stops at the first broken one. Is Python there, are the plugin files in place, are the checks on in this folder, is a pause active, can the state folder be written. It answers with one link and one action. When the system is whole, it looks at your product. It runs its checks, starts it and names the break in plain words. It says "fixed" only after a green check |
| `/superstack` | "check my install", "what do I have installed", "why does the agent behave like this" | A machine profile. Probes read settings, count skills and checks, look at memory and connections. The verdict opens as a page where every finding carries its origin, measured, derived or ambiguous |

## How it compares to well-known sets

People ask how it differs before they install. The SUPERSTACK cells point to a
file you can open. The data on the others comes from their code and descriptions
on 5 December 2026. Where a check was not possible, the cell says so.
The rows follow what SUPERSTACK promises, so it leads in most of them. Where
the others are stronger shows in the last row and in the table below.

| What is compared | SUPERSTACK | Superpowers | Skills Matt Pocock | Spec Kit |
| --- | --- | --- | --- | --- |
| Made for | whoever describes a product in words, and developers | developers | engineers, as their description says | developers and teams |
| Who decides "done" | **an exit code**, non-zero means the turn is not closed; during the build for up to three attempts (`hooks/verify-gate.py`) | the model, from rule text | the model, from rule text | the model, the reconcile command prints "Converged" |
| Breaks that must fail the suite | **yes**, 1153 registered (`tests/mutations/`) | no | no | no |
| Tests for the tool itself | **yes**, the full suite passes in a clean environment (`tools/gauntlet.py`) | 79 files | not found | 401 files, tests of the installer program |
| Blind acceptance | **yes**, the checker gets only the request and the changes (`tools/blind_accept.py`) | no, the reviewer is given the plan | no, the reviewer is given the spec | no, it checks against spec, plan and tasks |
| Numbers on the panel | **from files**, "on its word" kept apart (`tools/progress.py`) | no panel | no panel | no panel |
| "Put it back" | **yes**, in one sentence, a snapshot at every stage (`tools/checkpoint.py`) | through a separate git branch, no dedicated command | no | no |
| Stop in one word | **yes** (`tools/pause.py`) | no | no | no |
| Your requirements list | **yes**, verbatim and numbered, dropped only with your own quote (`tools/manifest.py`) | plan tasks | numbered tickets | numbered requirements written by the model |
| How it starts | one plugin install, then seven commands and plain words | a plugin, skills switch on by themselves | a plugin plus a setup in every project | a separate `specify` program in Python, then step by step commands |
| Where it runs | Claude Code | Claude Code and other agents | Claude Code and other agents | Claude Code and other agents |

### When another set fits better

| Your situation | What fits better |
| --- | --- |
| You do not work in Claude Code | The others install into other agents too |
| You need one technique, test-driven development for example, without the whole path | A single skill from Matt Pocock's set or Superpowers |
| You want to run the spec and every task by hand | Spec Kit gives you a frame for that |

## Why you can trust it

3273 tests · 1153 mutations, caught 239 of 1153 · 637 mechanisms.

Bar run of 2026-12-15, tree 3e7433aa9216.

These are project numbers. Tests check the code. A mutation breaks the code on
purpose, and the test suite has to notice. A mechanism is a separately checkable
part of the plugin.

**An exit code closes the turn.** The end-of-turn check
(`hooks/verify-gate.py`) runs the project's own commands. While they return
non-zero the turn stays open, and no wording in the chat changes that. When a
turn is closed without a fresh check, the check says so aloud, once per session.

**"Proven" comes from a run record.** The check leaves a record with the exit
code, the test count, the time and a fingerprint of the project. Without a fresh
green record carrying the same fingerprint, the report says "on its word".

**Blind acceptance.** The agent in `agents/blind-acceptance.md` gets your
original request and the changes, with no description and no plan. It compares
the result with the request, and it has no plan to agree with.

**"Put it back" in one sentence.** `tools/checkpoint.py` snapshots the product
folder before and after every edit. `/oops` returns the state from before the
edit and shows what will come back first. No Claude Code setting is deleted.
Removals go to quarantine, and a copy is written before the first change.

**Answers are written without jargon.** The list of banned words lives in
`tools/plain_ru.py`, and a text containing one fails the check.

**The plugin holds itself to a bar.** `tools/gauntlet.py` runs nine gates. The
strictest are the mutation gates. Each of the **1153 registered mutations**
breaks the code on purpose and must turn the test suite red. A check that cannot
fail does not count as a check.

**No third-party dependencies.** Python 3 and the standard library. Nothing to
install, nothing to audit downstream.

## How it is built

`/go` runs in phases. Code is written in the fourth. Every phase before it works
out **what** to build, every phase after it proves that **this** is what got
built.

```mermaid
flowchart TD
    A["Your sentence"]
    B["0 Set up"]
    C["1 Understand · G1"]
    D["2 Spec · G2"]
    E["2.5 Design"]
    F["3 Plan · G3, you approve"]
    G["4 Build"]
    H["5 Verify · non-zero code holds the turn"]
    I["5.4 Security"]
    J["5.5 By eye"]
    K["6 Blind acceptance · G4"]
    L["7 Project memory"]
    M["8 Report · How to open it"]
    A --> B --> C --> D --> E --> F --> G
    G --> H --> I --> J --> K --> L --> M
```

A phase may be skipped, never silently. When design or security is not needed,
one line says so.

## Under the hood

Python 3 and the standard library. 117 modules, 7 skills, 3 agents and three automatic checks
in a session. They fire at start, before context compaction and at the end of a
turn. Every mechanism sits in a file you can open.

| Mechanism | Where it lives | What it does |
|---|---|---|
| Verification closes the turn | `hooks/verify-gate.py`, `tools/verify.py` | "Done" means exit code zero. During the build a red check holds the turn for up to three attempts, then it stops and writes it into the report |
| Blind acceptance | `agents/blind-acceptance.md`, `tools/blind_accept.py` | A verdict on the original request and the diff, with no plan |
| Snapshots and rollback | `tools/checkpoint.py`, `tools/oops.py` | Every stage boundary is a return point |
| Plain-Russian dictionary | `tools/plain_ru.py` | Jargon in text for a person is caught by code |
| Progress panel | `tools/live_panel.py`, `tools/progress.py` | A page on `localhost:8787` with an estimate of how much is left |
| Turn notification | `tools/notify.py` | You are told when the turn is back with you |
| Builder watchdog | `tools/watchdog.py`, `tools/stall.py` | A frozen agent is noticed by the system |
| Design as values | `tools/design_pull.py` | Canvas values go into code as they are, contrast below `4.5:1` is refused |
| Security pack | `tools/security_pack.py`, `tools/data_rollback.py` | For products that reach people. The data rollback path is declared as commands |
| Builder contracts | `tools/contract.py` | "Done" with red tests is caught by code |
| Brake file | `tools/pause.py`, `~/.claude/superstack/PAUSE` | No new step starts while the file exists |
| Settings are not deleted | `tools/apply.py` | An edit is reversible, secrets are not copied even into the backup |

### The bar the plugin holds itself to

Nine gates, run by `tools/gauntlet.py`. The numbers at the top of this page are
measured. The release script (`tools/sync_public.py`) rewrites
them in every language version.

| Gate | What it proves |
|---|---|
| **suite** | the whole test suite is green |
| **hermetic** | the same suite is green under any `HOME` |
| **mutations** | 1153 registered mutations, each must turn the suite red |
| **wiring** | every tool is reachable from a skill or an automatic check |
| **rules** | the rule files are intact |
| **manifest** | marketplace entries match the tree, versions agree, schemas are valid |
| **plan** | every mechanism on the map is in place, and most are checked by a real break |
| **reconciled** | the map was read against the plan, and the plan has not changed since |
| **weight** | every skill fits under the size ceiling |

The numbers at the top of this page come from the verdict of a full green
run of the bar. No green run on this tree, no release. "All caught" is printed
only while caught equals registered.

## What SUPERSTACK never does

Only what a file backs is listed here. What the lead (the main agent of the
session) follows as a working rule is called a rule.

- **Closes the turn on the check's exit code.** During the build a red check
  holds the turn for up to three attempts while files change. At the ceiling it
  stops and writes "not fixed" into the report. Outside the build a red check
  holds once. Every release without a green check is named aloud by the hook
  (`hooks/verify-gate.py`, `tools/verify.py`).
- **Does not write code without your yes on the plan.** The yes is recorded by
  code from your words in the log of your messages, after the plan is shown; a
  task is not handed over without it at any level (`tools/said.py`,
  `tools/handoff.py`).
- **Does not drop your requirement without your words.** The quote is checked
  against the log of your messages; an invented one is refused
  (`tools/manifest.py`, `tools/said.py`).
- **Does not delete Claude Code settings.** Quarantine instead of deletion, a
  copy before the first edit (`tools/apply.py`). "Put it back" returns the
  product folder.
- **Does not copy your keys.** A backup keeps the file without the password
  value, and the value never reaches the log (`tools/apply.py`, `tools/log.py`).
- **Does not start new steps after "stop".** The brake is a file on disk.
  It does not interrupt work already running (`tools/pause.py`).
- **Does not switch on the forbidden-command list without your consent**
  (`tools/deny_list.py`).
- **Does not print a number it did not measure.** The progress page counts from
  files, and the figures on this page are rewritten at release time
  (`tools/progress.py`, `tools/sync_public.py`).

## Requirements and platforms

- **Claude Code**, desktop app or terminal. `claude plugin …` exists nowhere
  else.
- **Other hosts.** Besides Claude Code, SUPERSTACK runs in **Google
  Antigravity** and **DeepSeek Harness**: both had a live run on 5 December 2026,
  from the request to a finished site, passed by every check. How to install
  and how each host differs: `plugins/superstack/hosts/`.
- **Python 3.8 or newer**, whatever the system already has. The floor comes from
  the syntax in the code, which uses assignment expressions (`:=`) and nothing
  newer. No third-party packages.
- **pytest**, if you want to run the test suite.
- **macOS and Linux** are verified end to end.
- **Windows**. The code paths are there, but no live run has ever been done.
- **Language.** The product answers in the language you write in. Messages
  printed straight by the hooks and by several tools are in Russian.

## Status

Version 0.17.0. Bar gates: 9 of 9 green, run of 2026-12-15, tree 3e7433aa9216.

## Contributing

One order for everything new.

> **mechanism → map → test → mutation → code.**

A mechanism is done when it is recorded in `data/plan-coverage.json` with an
evidence file and a literal substring of the executable text, has a test in
`tests/`, and has a registered mutation in `tests/mutations/` that
turns the suite red.

```bash
python3 -m pytest tests/ -q          # the suite
python3 tools/gauntlet.py --quick    # fast loop, no mutations or hermetic gate
python3 tools/gauntlet.py            # everything, about two hours
```

`--quick` returns code 2 on purpose. Two gates do not run in it, and "skipped"
must look different from "passed".

## License

MIT, see [LICENSE](LICENSE).

Parts of the design checks are based on work under Apache 2.0 (Impeccable) and
MIT (Emil Kowalski's skills), see [NOTICE](plugins/superstack/NOTICE.md).

<details>
<summary>If you installed before version 0.3.0</summary>

Before version 0.3.0 the system shipped as seven packages (`superstack-core`,
`-install`, `-spec`, `-guard`, `-build`, `-brain`, `-control`). It is one package
now, and the old seven must be removed. Otherwise two copies of the same skills
sit side by side, and either one can be picked up by description.

In the desktop app open **settings → plugins**, remove each of the seven old
ones, then press **update** on the `superstack` marketplace and install
`superstack`. The order matters. Without the marketplace update the old list
comes from the cache, where there are seven packages, and the previous version
gets installed, looking the same as the new one.

**The `/plugin` slash command will not work.** It exists only in terminal Claude
Code. The desktop app answers "isn't available in this environment". Verified on
the desktop.

</details>
