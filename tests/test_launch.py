#!/usr/bin/env python3
"""Один инструмент поднимает продукт человека, ждёт ответа и гасит всё, что поднял.

Цепочка, а не функция: команду в состояние кладёт тот же `state_fields.py`,
который пишет её в бою; поднимает `launch.py`; отчёт собирает `report.py`.
Продукт — крошечный сервер на стандартной библиотеке в подпроцессе.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

TOOLS = PKG / "tools"
LAUNCH = TOOLS / "launch.py"
FIELDS = TOOLS / "state_fields.py"
sys.path.insert(0, str(TOOLS))
import report as rp  # noqa: E402

PY = sys.executable


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def kill_group(pgid: int) -> None:
    """Прибрать оставленный --keep сервер. Через os.killpg, а не программу
    `kill`: у неё «-9 -N» разбирается по-разному на разных системах."""
    try:
        os.killpg(pgid, 9)
    except OSError:
        pass


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # Зомби ещё отвечает на сигнал 0: смотрим состояние, если есть ps.
    r = subprocess.run(["ps", "-o", "stat=", "-p", str(pid)],
                       capture_output=True, text=True)
    return bool(r.stdout.strip()) and not r.stdout.strip().startswith("Z")


@unittest.skipUnless(os.name == "posix", "группы процессов — только POSIX")
class LaunchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        (self.root / ".superstack").mkdir()
        (self.root / "index.html").write_text("<h1>салон</h1>", "utf-8")
        self.state = self.root / ".superstack" / "state.json"
        self.port = free_port()
        self.env = {**os.environ, "SUPERSTACK_IGNORE_PAUSE": "1",
                    "PYTHONDONTWRITEBYTECODE": "1"}

    def field(self, name: str, value: str) -> None:
        r = subprocess.run([PY, str(FIELDS), "set", str(self.state), name, value],
                           capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)

    def launch(self, *args, env=None):
        return subprocess.run([PY, str(LAUNCH), str(self.root), *args, "--json"],
                              capture_output=True, text=True, timeout=120,
                              env={**self.env, **(env or {})})

    def server(self) -> str:
        # В кавычках: путь к интерпретатору бывает с пробелом.
        return f'"{PY}" -m http.server {self.port} --bind 127.0.0.1'

    def test_probe_answers_then_the_port_is_closed(self):
        self.field("launch_cmd", self.server())
        self.field("launch_url", f"http://127.0.0.1:{self.port}/")
        r = self.launch("--probe", "--timeout", "20")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["url"], f"http://127.0.0.1:{self.port}/")
        self.assertFalse(port_open(self.port), "после --probe сервер остался жить")

    def test_dead_address_is_code_2(self):
        # Процесс жив, а адрес не отвечает: «поднялся» без ответа — не успех.
        self.field("launch_cmd", "sleep 30")
        self.field("launch_url", f"http://127.0.0.1:{self.port}/")
        t0 = time.monotonic()
        r = self.launch("--probe", "--timeout", "2")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertLess(time.monotonic() - t0, 30, "ожидание не ограничено")

    def test_foreign_server_on_the_address_is_refused(self):
        """Замер 15.12.2026: команда-заглушка и чужой сервер на том же порту —
        снимки и «продукт открылся» мерили чужую страницу."""
        чужой = subprocess.Popen([PY, "-m", "http.server", str(self.port), "--bind",
                                  "127.0.0.1"], cwd=str(self.root),
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(чужой.wait)
        self.addCleanup(чужой.terminate)
        for _ in range(50):
            if port_open(self.port):
                break
            time.sleep(0.1)
        self.field("launch_cmd", "sleep 30")
        self.field("launch_url", f"http://127.0.0.1:{self.port}/")
        r = self.launch("--probe", "--timeout", "5")
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["reason"], "busy")

    def test_no_command_is_code_1(self):
        r = self.launch("--probe")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)

    def test_unknown_field_name_is_refused(self):
        r = subprocess.run([PY, str(FIELDS), "set", str(self.state),
                            "launch_comand", "x"], capture_output=True, text=True,
                           env=self.env)
        self.assertEqual(r.returncode, 3, r.stderr)

    def test_grandchild_dies_with_the_group(self):
        pidfile = self.root / "внук.pid"
        self.field("launch_cmd", f"sleep 60 & echo $! > '{pidfile}'; "
                                 f"exec {self.server()}")
        self.field("launch_url", f"http://127.0.0.1:{self.port}/")
        r = self.launch("--probe", "--timeout", "20")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        внук = int(pidfile.read_text().strip())
        for _ in range(40):
            if not alive(внук):
                break
            time.sleep(0.1)
        self.assertFalse(alive(внук), "внук пережил гашение — погашен один номер")

    def test_keep_opens_only_after_the_answer(self):
        opened = self.root / "открыто.txt"
        opener = self.root / "opener.sh"
        opener.write_text(f"#!/bin/sh\necho \"$1\" >> '{opened}'\n", "utf-8")
        opener.chmod(0o755)
        self.field("launch_cmd", "sleep 30")
        self.field("launch_url", f"http://127.0.0.1:{self.port}/")
        r = self.launch("--keep", "--timeout", "2",
                        env={"SUPERSTACK_OPENER": str(opener)})
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertFalse(opened.exists(), "открыто окно с адресом, который не ответил")

    def test_keep_opens_records_and_the_next_call_replaces_it(self):
        opened = self.root / "открыто.txt"
        opener = self.root / "opener.sh"
        opener.write_text(f"#!/bin/sh\necho \"$1\" >> '{opened}'\n", "utf-8")
        opener.chmod(0o755)
        self.field("launch_cmd", self.server())
        self.field("launch_url", f"http://127.0.0.1:{self.port}/")
        env = {"SUPERSTACK_OPENER": str(opener)}
        r = self.launch("--keep", "--timeout", "20", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        запись = json.loads((self.root / ".superstack" / "launch.json").read_text())
        first = запись["pgid"]
        self.addCleanup(kill_group, first)
        self.assertTrue(port_open(self.port))
        self.assertIn(str(self.port), opened.read_text())
        r = self.launch("--keep", "--timeout", "20", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        second = json.loads((self.root / ".superstack" / "launch.json").read_text())["pgid"]
        self.addCleanup(kill_group, second)
        self.assertNotEqual(first, second)
        self.assertFalse(alive(first), "прежний сервер не погашен")

    def test_report_after_launch_names_no_command(self):
        """Отчёт после удачного подъёма не называет команду и не рисует
        стрелку: выполнить её человеку нечем (решение владельца №13)."""
        opener = self.root / "opener.sh"
        opener.write_text("#!/bin/sh\nexit 0\n", "utf-8")
        opener.chmod(0o755)
        команда = self.server()
        self.field("launch_cmd", команда)
        self.field("launch_url", f"http://127.0.0.1:{self.port}/")
        import memory_file as mf
        p = self.root / mf.detect(self.root)["file"]
        mf.write_block(p, mf.apply_section("", "Команды", f"`{команда}`"))
        r = self.launch("--keep", "--timeout", "20",
                        env={"SUPERSTACK_OPENER": str(opener)})
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        pgid = json.loads((self.root / ".superstack" / "launch.json").read_text())["pgid"]
        self.addCleanup(kill_group, pgid)
        text = rp.human(rp.gather(self.root / ".superstack"))
        self.assertIn("открыл, вот адрес", text)
        self.assertNotIn("http.server", text, "команда снова в отчёте")
        self.assertNotIn("↑", text)


if __name__ == "__main__":
    unittest.main()
