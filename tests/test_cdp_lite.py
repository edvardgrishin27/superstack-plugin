#!/usr/bin/env python3
"""Клиент протокола отладки на стандартной библиотеке.

Ожидаемые значения — из стандарта websocket (RFC 6455, пример ключа в
разделе 1.3) и из подставного браузера, кадры которого написаны отдельно от
клиента. Ни одно ожидание не берётся из самого `cdp_lite.py`.
"""
from __future__ import annotations

import http.server
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from paths import PKG  # noqa: E402

sys.path.insert(0, str(PKG / "tools"))
import cdp_lite  # noqa: E402

FAKE = Path(__file__).resolve().parent / "fixtures" / "fake_browser.py"
PY = sys.executable


def unmask(frame: bytes) -> tuple:
    """Разобрать кадр клиента по стандарту: длина, маска, данные."""
    b1, b2 = frame[0], frame[1]
    n, i = b2 & 0x7F, 2
    if n == 126:
        n, i = struct.unpack(">H", frame[2:4])[0], 4
    elif n == 127:
        n, i = struct.unpack(">Q", frame[2:10])[0], 10
    mask = frame[i:i + 4]
    data = bytes(b ^ mask[k % 4] for k, b in enumerate(frame[i + 4:i + 4 + n]))
    return b1, bool(b2 & 0x80), n, data


class FramesTest(unittest.TestCase):
    def test_accept_key_matches_the_standard_example(self):
        self.assertEqual(cdp_lite.ключ_принятия("dGhlIHNh" "bXBsZSBu" "b25jZQ=="),
                         "s3pPLMBiTx" "aQ9kYGzzhZ" "RbK+xOo=")

    def test_client_frames_are_masked_at_every_length(self):
        for n in (5, 200, 70000):
            данные = bytes(range(256)) * (n // 256) + bytes(range(n % 256))
            b1, masked, length, got = unmask(cdp_lite.кадр(данные))
            self.assertEqual(b1, 0x81)
            self.assertTrue(masked, "кадр клиента без маски браузер рвёт")
            self.assertEqual(length, n)
            self.assertEqual(got, данные)

    def test_reads_a_long_server_frame(self):
        a, b = socket.socketpair()
        self.addCleanup(a.close)
        self.addCleanup(b.close)
        данные = b"x" * 70000
        threading.Thread(target=lambda: a.sendall(
            struct.pack(">BBQ", 0x81, 127, len(данные)) + данные)).start()
        код, got, конец = cdp_lite.прочитать_кадр(b)
        self.assertEqual((код, got, конец), (1, данные, True))


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        профиль = Path(self.tmp.name) / "профиль"
        self.p = subprocess.Popen([PY, str(FAKE), f"--user-data-dir={профиль}"],
                                  env={**os.environ, "FAKE_BROWSER_LIFE": "30"})
        self.addCleanup(self.p.wait)
        self.addCleanup(self.p.kill)
        порт = cdp_lite.порт_отладки(профиль, self.p)
        self.s = cdp_lite.Соединение(cdp_lite.вкладка(порт), timeout=10)
        self.addCleanup(self.s.закрыть)
        self.site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Quiet)
        threading.Thread(target=self.site.serve_forever, daemon=True).start()
        self.addCleanup(self.site.server_close)
        self.addCleanup(self.site.shutdown)

    def test_event_sent_before_the_answer_is_not_lost(self):
        # Подставной браузер шлёт «страница загрузилась» раньше ответа на
        # переход, как настоящий. Потерянное событие — вечное ожидание.
        порт = self.site.server_address[1]
        итог = self.s.вызвать("Page.navigate", {"url": f"http://127.0.0.1:{порт}/"})
        self.assertNotIn("errorText", итог)
        self.assertEqual(self.s.ждать("Page.loadEventFired", timeout=2),
                         {"timestamp": 1})

    def test_screenshot_comes_at_the_emulated_width(self):
        import base64
        self.s.вызвать("Emulation.setDeviceMetricsOverride",
                       {"width": 375, "height": 812, "deviceScaleFactor": 1,
                        "mobile": True})
        data = base64.b64decode(self.s.вызвать("Page.captureScreenshot")["data"])
        self.assertEqual(struct.unpack(">I", data[16:20])[0], 375)

    def test_unknown_method_is_an_error_not_an_empty_result(self):
        with self.assertRaises(cdp_lite.Ошибка):
            self.s.вызвать("Нет.такого")


class StartTest(unittest.TestCase):
    def test_browser_that_died_is_named_not_waited_for(self):
        p = subprocess.Popen([PY, "-c", "raise SystemExit(3)"])
        p.wait()
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(cdp_lite.Ошибка) as e:
                cdp_lite.порт_отладки(Path(d), p, timeout=10)
        self.assertIn("3", str(e.exception))


if __name__ == "__main__":
    unittest.main()
