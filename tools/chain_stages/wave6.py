"""Стадии цепочки волны 6: два шага в двух рабочих копиях, слияние каталогов,
поломка по карте, выжившая на части и пойманная целым набором, устаревшая
запись карты, выпуск против поддельного хранилища с красной сборкой.

Инструменты разработки — настоящие (`tools/` этого дерева): реестр, полосы,
планка, выпуск. Модели нет. Минуты прогона поломок до карты и по карте
пишутся в стадию.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from chain_stages.wave3 import _bad

ROOT = Path(__file__).resolve().parent.parent.parent
TOOLS = ROOT / "tools"
ЖИВОЙ = "МЕХАНИЗМ = 'живой'"


def _git(p: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(p), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          capture_output=True, text=True, check=True).stdout.strip()


def _шаг(p: Path, шаг: str, файл: str) -> None:
    for d in ("tests/mutations", "data/waves"):
        (p / d).mkdir(parents=True, exist_ok=True)
    (p / "tests" / "mutations" / f"{шаг}.json").write_text(json.dumps({"mutations": [
        {"id": f"{шаг}.m", "file": файл, "find": "a", "replace": "b", "why": "w"}]}), "utf-8")
    (p / "data" / "waves" / f"{шаг}.json").write_text(json.dumps({шаг: {
        "mutations": [f"{шаг}.m"], "tests": [], "files": [файл]}}), "utf-8")


def stage_two_steps_in_two_copies(c):
    p = c.home / "w6repo"
    for d in ("tests/mutations", "data/waves", "data/plan-coverage"):
        (p / d).mkdir(parents=True)
    (p / "data" / "plan-coverage" / "_meta.json").write_text('{"schema": "x"}', "utf-8")
    _git(p, "init", "-q")
    _git(p, "add", "-A")
    _git(p, "commit", "-qm", "база")
    # Каждый шаг — в своей рабочей копии git, как велят полосы.
    for шаг, файл in (("W9.S1", "tools/a.py"), ("W9.S2", "tools/b.py")):
        копия = c.home / f"w6-{шаг}"
        _git(p, "worktree", "add", "-q", "-b", шаг, str(копия), "HEAD")
        _шаг(копия, шаг, файл)
        _git(копия, "add", "-A")
        _git(копия, "commit", "-qm", шаг)
    for шаг in ("W9.S1", "W9.S2"):
        r = subprocess.run(["git", "-C", str(p), "-c", "user.name=t", "-c", "user.email=t@t",
                            "merge", "-q", "--no-edit", шаг], capture_output=True, text=True)
        if r.returncode != 0:
            return _bad(r, f"слияние шага {шаг} конфликтует")
    r = c.run(TOOLS / "registry.py", "check", str(p))
    if r.returncode != 0:
        return _bad(r, "каталоги после слияния не читаются")
    план = c.home / "lanes.json"
    план.write_text(json.dumps({"W9.S1": ["tools/a.py"], "W9.S2": ["tools/b.py"],
                                "W9.S3": ["tools/"]}), "utf-8")
    r = c.run(TOOLS / "lanes.py", "--plan", str(план), "--json")
    полосы = json.loads(r.stdout or "{}").get("lanes")
    return "" if r.returncode == 1 and полосы == [["W9.S1", "W9.S2"], ["W9.S3"]] else \
        _bad(r, f"полосы шагов {полосы}")


def _проект(c) -> Path:
    p = c.home / "w6plug"
    (p / "tests").mkdir(parents=True, exist_ok=True)
    (p / "src.py").write_text(ЖИВОЙ + "\n", "utf-8")
    (p / "tests" / "test_src.py").write_text(
        "from pathlib import Path\n\n\ndef test_alive():\n"
        "    assert \"МЕХАНИЗМ = 'живой'\" in (Path(__file__).parent.parent / 'src.py').read_text()\n",
        "utf-8")
    (p / "tests" / "test_other.py").write_text("def test_other():\n    assert True\n", "utf-8")
    (p / "tests" / "mutations.json").write_text(json.dumps({"mutations": [
        {"id": "w6.alive", "file": "src.py", "find": ЖИВОЙ, "replace": "МЕХАНИЗМ = 'мёртвый'",
         "why": "w"}]}, ensure_ascii=False), "utf-8")
    return p


def _мутации(c, p: Path) -> dict:
    sys.path.insert(0, str(TOOLS))
    import gauntlet as gt
    было = gt.PLUG
    gt.PLUG = p
    try:
        return gt.gate_mutations()
    finally:
        gt.PLUG = было


def stage_mutation_map(c):
    import gauntlet as gt  # noqa: F401 — путь добавляет _мутации
    p = _проект(c)
    v1 = _мутации(c, p)
    v2 = _мутации(c, p)
    if (v1.get("map_runs") or {}).get("full") != 1 or (v2.get("map_runs") or {}).get("by_map") != 1:
        return f"карта не записалась или не сработала: {v1.get('map_runs')} → {v2.get('map_runs')}"
    карта = json.loads((p / "data" / "mutation-map.json").read_text("utf-8"))
    карта["mutations"]["w6.alive"]["tests"] = ["tests/test_other.py::test_other"]
    (p / "data" / "mutation-map.json").write_text(json.dumps(карта), "utf-8")
    v3 = _мутации(c, p)
    if v3.get("status") != "pass" or (v3.get("map_runs") or {}).get("fallback_full") != 1:
        return f"выжившая на части не ушла к целому набору: {v3.get('map_runs')}"
    карта = json.loads((p / "data" / "mutation-map.json").read_text("utf-8"))
    карта["mutations"]["w6.alive"]["anchor"] = "устарел"
    (p / "data" / "mutation-map.json").write_text(json.dumps(карта), "utf-8")
    v4 = _мутации(c, p)
    if (v4.get("map_runs") or {}).get("full") != 1:
        return f"устаревшая запись карты не дала целый набор: {v4.get('map_runs')}"
    import gauntlet
    до = gauntlet.tree_fingerprint(p)
    _мутации(c, p)
    if gauntlet.tree_fingerprint(p) != до:
        return "запись карты изменила отпечаток дерева"
    print(f"  минуты поломок: целиком {v1.get('minutes')}, по карте {v2.get('minutes')}",
          file=sys.stderr)
    return ""


def stage_release_waits_for_green(c):
    pub, bare = c.home / "w6pub", c.home / "w6remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(bare)], check=True)
    pub.mkdir()
    (pub / "README.md").write_text("x\n", "utf-8")
    _git(pub, "init", "-q")
    _git(pub, "add", "-A")
    _git(pub, "commit", "-qm", "выкладка")
    url = "https://github.com/edvard/superstack-plugin.git"
    _git(pub, "remote", "add", "origin", url)
    _git(pub, "config", "user.name", "t")
    _git(pub, "config", "user.email", "t@t")
    _git(pub, "config", f"url.{bare}.insteadOf", url)
    фикс = ROOT / "tests" / "fixtures" / "release"
    шаг = json.dumps([sys.executable, str(фикс / "fake_step.py")])
    состояние = c.home / "gh-state"
    env = {"FAKE_GH_STATE": str(состояние), "FAKE_STEP_LOG": str(c.home / "steps.log"),
           "SUPERSTACK_RELEASE_CMD_GH": json.dumps([sys.executable, str(фикс / "fake_gh.py")]),
           "SUPERSTACK_RELEASE_CMD_CHECK": шаг, "SUPERSTACK_RELEASE_CMD_SYNC": шаг,
           "SUPERSTACK_RELEASE_POLL": "0"}
    версия = next(l.split()[1] for l in (ROOT / "plugins" / "superstack" / "CHANGELOG.md")
                  .read_text("utf-8").splitlines() if l.startswith("## "))
    теги = lambda: subprocess.run(["git", "--git-dir", str(bare), "tag"],  # noqa: E731
                                  capture_output=True, text=True).stdout.split()
    состояние.write_text("red")
    r = c.run(TOOLS / "release.py", "go", версия, "--public", str(pub), "--owner", "да",
              extra_env=env)
    if r.returncode != 1 or теги():
        return _bad(r, "выпуск на красной сборке не остановлен")
    состояние.write_text("green")
    r = c.run(TOOLS / "release.py", "go", версия, "--public", str(pub), "--owner", "да",
              extra_env=env)
    return "" if r.returncode == 0 and теги() == [f"v{версия}"] else _bad(r, "зелёная сборка без тега")


STAGES = [
    ("волна 6: два шага в двух рабочих копиях", stage_two_steps_in_two_copies),
    ("волна 6: поломки по карте", stage_mutation_map),
    ("волна 6: выпуск ждёт зелёной сборки", stage_release_waits_for_green),
]
