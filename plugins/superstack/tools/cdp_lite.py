#!/usr/bin/env python3
"""SUPERSTACK — маленький клиент протокола отладки браузера на стандартной библиотеке.

Зачем свой клиент. Снимок страницы на ширине телефона требует настоящей
эмуляции размера: флаги командной строки обрезают ширину 375 и в свежем
профиле дают чёрный первый кадр. Настоящую эмуляцию даёт только протокол
отладки (Emulation.setDeviceMetricsOverride), а он идёт по websocket.
Готовые клиенты — это пакеты, а у плагина правило «ни одной внешней
зависимости». Поэтому рукопожатие и кадры websocket написаны здесь руками,
ровно в том объёме, который нужен для разговора с одной вкладкой.

Что умеет:
  - найти порт отладки, который браузер записал в свой профиль
    (`DevToolsActivePort`; порт 0 при запуске значит «выбери свободный сам»,
    и угадывать занятость порта не нужно);
  - найти вкладку и открыть с ней соединение;
  - вызвать метод и дождаться ответа с тем же номером;
  - дождаться события, не теряя события, пришедшие раньше ответа.

Чего не умеет и не должен: сжатие кадров, шифрованное соединение, чужие
машины. Браузер всегда на этой же машине, адрес всегда 127.0.0.1.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import struct
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

#: Строка из стандарта websocket: сервер доказывает, что понял рукопожатие,
#: хешем ключа клиента с ней.
_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

#: Коды кадров.
_TEXT, _CLOSE, _PING, _PONG, _CONT = 0x1, 0x8, 0x9, 0xA, 0x0


class Ошибка(Exception):
    """Разговор с браузером не сложился: причина словами для журнала."""


def ключ_принятия(ключ: str) -> str:
    """Что сервер обязан вернуть в Sec-WebSocket-Accept на наш ключ."""
    return base64.b64encode(hashlib.sha1((ключ + _GUID).encode()).digest()).decode()


def кадр(данные: bytes, код: int = _TEXT) -> bytes:
    """Кадр от клиента. Клиент ОБЯЗАН маскировать: браузер рвёт соединение
    на немаскированном кадре, и ошибка выглядит как «браузер молчит»."""
    маска = os.urandom(4)
    n = len(данные)
    if n < 126:
        голова = struct.pack("!BB", 0x80 | код, 0x80 | n)
    elif n < 1 << 16:
        голова = struct.pack("!BBH", 0x80 | код, 0x80 | 126, n)
    else:
        голова = struct.pack("!BBQ", 0x80 | код, 0x80 | 127, n)
    тело = bytes(b ^ маска[i % 4] for i, b in enumerate(данные))
    return голова + маска + тело


def _ровно(sock: socket.socket, n: int) -> bytes:
    куски, есть = [], 0
    while есть < n:
        кусок = sock.recv(min(n - есть, 1 << 20))
        if not кусок:
            raise Ошибка("браузер закрыл соединение")
        куски.append(кусок)
        есть += len(кусок)
    return b"".join(куски)


def прочитать_кадр(sock: socket.socket) -> tuple:
    """(код, данные) одного кадра. Длина бывает 7, 16 и 64 бита: снимок
    страницы в base64 легко больше 64 килобайт."""
    b1, b2 = _ровно(sock, 2)
    код, n = b1 & 0x0F, b2 & 0x7F
    if n == 126:
        n = struct.unpack("!H", _ровно(sock, 2))[0]
    elif n == 127:
        n = struct.unpack("!Q", _ровно(sock, 8))[0]
    маска = _ровно(sock, 4) if b2 & 0x80 else None
    данные = _ровно(sock, n)
    if маска:
        данные = bytes(b ^ маска[i % 4] for i, b in enumerate(данные))
    return код, данные, bool(b1 & 0x80)


class Соединение:
    """Одно соединение с одной вкладкой."""

    def __init__(self, ws_url: str, timeout: float = 30.0):
        адрес = urlparse(ws_url)
        if адрес.scheme != "ws":
            raise Ошибка(f"адрес вкладки не websocket: {ws_url}")
        self.timeout = timeout
        self.sock = socket.create_connection(
            (адрес.hostname or "127.0.0.1", адрес.port or 80), timeout=timeout)
        self._номер = 0
        self.события: list = []
        self._рукопожатие(адрес.netloc, адрес.path or "/")

    def _рукопожатие(self, хост: str, путь: str) -> None:
        ключ = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((
            f"GET {путь} HTTP/1.1\r\nHost: {хост}\r\nUpgrade: websocket\r\n"
            f"Connection: Upgrade\r\nSec-WebSocket-Key: {ключ}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n").encode())
        ответ = b""
        while b"\r\n\r\n" not in ответ:
            кусок = self.sock.recv(4096)
            if not кусок:
                raise Ошибка("браузер не ответил на рукопожатие")
            ответ += кусок
        голова = ответ.split(b"\r\n\r\n", 1)[0].decode("latin-1")
        if " 101 " not in голова.split("\r\n", 1)[0] + " ":
            raise Ошибка(f"браузер отказал в соединении: {голова.splitlines()[0]}")
        принято = {k.strip().lower(): v.strip() for k, _, v in
                   (s.partition(":") for s in голова.split("\r\n")[1:])}
        if принято.get("sec-websocket-accept") != ключ_принятия(ключ):
            raise Ошибка("браузер ответил чужим ключом рукопожатия")

    def _сообщение(self, до: float) -> dict:
        """Следующее текстовое сообщение. Пинг получает понг, части кадра
        склеиваются: большой ответ браузер вправе прислать кусками."""
        части = []
        while True:
            осталось = до - time.monotonic()
            if осталось <= 0:
                raise Ошибка("браузер не ответил вовремя")
            self.sock.settimeout(осталось)
            try:
                код, данные, конец = прочитать_кадр(self.sock)
            except socket.timeout:
                raise Ошибка("браузер не ответил вовремя")
            if код == _PING:
                self.sock.sendall(кадр(данные, _PONG))
                continue
            if код == _CLOSE:
                raise Ошибка("браузер закрыл соединение")
            if код in (_TEXT, _CONT):
                части.append(данные)
                if конец:
                    return json.loads(b"".join(части).decode("utf-8"))

    def вызвать(self, метод: str, параметры: "dict | None" = None,
                timeout: "float | None" = None) -> dict:
        """Вызвать метод и вернуть его результат. События, пришедшие до
        ответа, не теряются: их ждут потом через `ждать`."""
        self._номер += 1
        номер = self._номер
        self.sock.sendall(кадр(json.dumps(
            {"id": номер, "method": метод, "params": параметры or {}}).encode()))
        до = time.monotonic() + (timeout or self.timeout)
        while True:
            m = self._сообщение(до)
            if m.get("id") == номер:
                if "error" in m:
                    raise Ошибка(f"{метод}: {m['error'].get('message', m['error'])}")
                return m.get("result") or {}
            if "method" in m:
                self.события.append(m)

    def ждать(self, метод: str, timeout: "float | None" = None) -> dict:
        """Параметры первого события с этим именем, в том числе пришедшего раньше."""
        for i, m in enumerate(self.события):
            if m.get("method") == метод:
                return self.события.pop(i).get("params") or {}
        до = time.monotonic() + (timeout or self.timeout)
        while True:
            m = self._сообщение(до)
            if m.get("method") == метод:
                return m.get("params") or {}
            if "method" in m:
                self.события.append(m)

    def закрыть(self) -> None:
        try:
            self.sock.sendall(кадр(b"", _CLOSE))
        except OSError:
            pass
        self.sock.close()


def порт_отладки(профиль: Path, p, timeout: float = 20.0) -> int:
    """Порт, который браузер выбрал сам и записал в профиль.

    `p` — процесс браузера: умер раньше, чем записал, значит ждать нечего,
    и причина «не запустился» честнее, чем «не ответил вовремя».
    """
    файл = Path(профиль) / "DevToolsActivePort"
    до = time.monotonic() + timeout
    while time.monotonic() < до:
        try:
            первая = файл.read_text("utf-8").splitlines()[0].strip()
            if первая.isdigit():
                return int(первая)
        except (OSError, IndexError):
            pass
        if p is not None and p.poll() is not None:
            raise Ошибка(f"браузер завершился с кодом {p.returncode} до начала работы")
        time.sleep(0.1)
    raise Ошибка("браузер не открыл порт отладки вовремя")


def вкладка(порт: int, timeout: float = 10.0) -> str:
    """Адрес websocket первой вкладки-страницы. Вкладок нет — открыть новую."""
    база = f"http://127.0.0.1:{порт}"
    до = time.monotonic() + timeout
    while True:
        try:
            with urllib.request.urlopen(f"{база}/json/list", timeout=2) as r:
                for t in json.loads(r.read().decode("utf-8")):
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        return t["webSocketDebuggerUrl"]
            запрос = urllib.request.Request(f"{база}/json/new?about:blank", method="PUT")
            with urllib.request.urlopen(запрос, timeout=2) as r:
                return json.loads(r.read().decode("utf-8"))["webSocketDebuggerUrl"]
        except (OSError, ValueError, KeyError):
            if time.monotonic() > до:
                raise Ошибка("у браузера не нашлось вкладки")
            time.sleep(0.2)
