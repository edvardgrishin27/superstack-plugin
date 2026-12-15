#!/usr/bin/env python3
"""Подставной браузер для снимков: говорит протоколом отладки, но не рисует.

Зачем. Тест снимков обязан краснеть и на машине без Chrome. Этот скрипт
принимает те же аргументы, что настоящий браузер, пишет порт в профиль
(`DevToolsActivePort`), отдаёт список вкладок и отвечает по websocket на
небольшой набор методов. Снимок — настоящий PNG той ширины, которую задала
эмуляция: так тест ловит подмену ширины, не веря на слово инструменту.

Кадры websocket здесь написаны отдельно от `cdp_lite.py`: общая ошибка в
одном коде сделала бы обе стороны согласными друг с другом и неправыми.

Переменные окружения:
  FAKE_BROWSER_PIDFILE — куда записать свой номер процесса (тест проверяет,
                         что процесс погашен);
  FAKE_BROWSER_LOG     — куда дописывать строку JSON на каждый снимок:
                         адрес, ширина, ответил ли адрес;
  FAKE_BROWSER_LIFE    — через сколько секунд выйти самому (по умолчанию 60):
                         сирота от сломанного инструмента не живёт вечно;
  FAKE_BROWSER_PAGES   — JSON-файл «путь страницы → что она отрисовала»:
                         text, media, errors, scrollWidth, widest. Настоящей
                         отрисовки здесь нет, поэтому отрисованное задаёт
                         фикстура. Страницы нет в файле — текст «Страница»,
                         одна картинка, ошибок нет, ширина по окну.
"""
import base64
import hashlib
import json
import os
import socketserver
import struct
import sys
import threading
import urllib.error
import urllib.request
import zlib
from pathlib import Path
from urllib.parse import urlparse

GUID = "258EAFA5-E91" "4-47DA-95CA-" "C5AB0DC85B11"


def png(width: int, height: int) -> bytes:
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    rows = b"".join(b"\0" + b"\xff" * (3 * width) for _ in range(height))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def read_exact(sock, n):
    buf = b""
    while len(buf) < n:
        part = sock.recv(n - len(buf))
        if not part:
            raise ConnectionError
        buf += part
    return buf


def read_frame(sock):
    b1, b2 = read_exact(sock, 2)
    n = b2 & 0x7F
    if n == 126:
        n = struct.unpack(">H", read_exact(sock, 2))[0]
    elif n == 127:
        n = struct.unpack(">Q", read_exact(sock, 8))[0]
    if not b2 & 0x80:
        raise ConnectionError("клиент прислал немаскированный кадр")
    mask = read_exact(sock, 4)
    data = bytes(b ^ mask[i % 4] for i, b in enumerate(read_exact(sock, n)))
    return b1 & 0x0F, data


def send_frame(sock, data: bytes, op=1):
    n = len(data)
    if n < 126:
        head = struct.pack(">BB", 0x80 | op, n)
    elif n < 65536:
        head = struct.pack(">BBH", 0x80 | op, 126, n)
    else:
        head = struct.pack(">BBQ", 0x80 | op, 127, n)
    sock.sendall(head + data)


def page(url):
    path = os.environ.get("FAKE_BROWSER_PAGES")
    pages = json.loads(Path(path).read_text("utf-8")) if path else {}
    return pages.get(urlparse(url or "").path or "/", {})


def log(entry):
    path = os.environ.get("FAKE_BROWSER_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry) + "\n")


class Handler(socketserver.BaseRequestHandler):
    def handle(self):
        sock = self.request
        head = b""
        while b"\r\n\r\n" not in head:
            part = sock.recv(4096)
            if not part:
                return
            head += part
        lines = head.split(b"\r\n\r\n")[0].decode("latin-1").split("\r\n")
        path = lines[0].split(" ")[1]
        headers = {k.strip().lower(): v.strip() for k, _, v in
                   (s.partition(":") for s in lines[1:])}
        if path.startswith("/json/list"):
            port = self.server.server_address[1]
            body = json.dumps([{"type": "page", "id": "1",
                                "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/page/1"}]).encode()
            sock.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                         + f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
            return
        if headers.get("upgrade", "").lower() != "websocket":
            sock.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return
        accept = base64.b64encode(hashlib.sha1(
            (headers["sec-websocket-key"] + GUID).encode()).digest()).decode()
        sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                      f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        self.session(sock)

    def session(self, sock):
        width, height, url, answered = 800, 600, None, False
        while True:
            try:
                op, data = read_frame(sock)
            except (ConnectionError, OSError):
                return
            if op == 8:
                return
            if op != 1:
                continue
            msg = json.loads(data)
            method, params, events = msg["method"], msg.get("params") or {}, []
            result = {}
            if method == "Emulation.setDeviceMetricsOverride":
                width, height = int(params["width"]), int(params["height"])
            elif method == "Page.navigate":
                url = params["url"]
                try:
                    with urllib.request.urlopen(url, timeout=5):
                        answered = True
                except urllib.error.HTTPError:
                    answered = True
                except (OSError, ValueError):
                    answered = False
                result = {"frameId": "1"}
                if not answered:
                    result["errorText"] = "net::ERR_CONNECTION_REFUSED"
                else:
                    for err in page(url).get("errors") or []:
                        events.append({"method": "Runtime.exceptionThrown", "params": {
                            "exceptionDetails": {"text": "Uncaught",
                                                 "exception": {"description": err}}}})
                    events.append({"method": "Page.loadEventFired",
                                   "params": {"timestamp": 1}})
            elif method == "Runtime.evaluate":
                expr = params.get("expression", "")
                value = 1000 if "scrollHeight" in expr else 1
                if expr.startswith("/*superstack-craft*/"):
                    value = page(url).get("craft", {"findings": {}, "cls": 0, "width": width})
                if expr.startswith("/*superstack-probe*/"):
                    spec = page(url)
                    value = {"text": spec.get("text", "Страница"),
                             "media": spec.get("media", 1),
                             "scrollWidth": max(spec.get("scrollWidth", 0), width),
                             "viewport": width, "widest": spec.get("widest")}
                result = {"result": {"type": "object" if isinstance(value, dict) else "number", "value": value}}
            elif method == "Page.captureScreenshot":
                log({"url": url, "width": width, "answered": answered})
                result = {"data": base64.b64encode(png(width, 2)).decode()}
            elif method == "Page.addScriptToEvaluateOnNewDocument":
                result = {"identifier": "1"}
            elif method not in ("Page.enable", "Runtime.enable", "Log.enable"):
                send_frame(sock, json.dumps({"id": msg["id"], "error": {
                    "code": -32601, "message": f"'{method}' wasn't found"}}).encode())
                continue
            # Событие загрузки нарочно идёт РАНЬШЕ ответа: настоящий браузер
            # так тоже делает, и клиент обязан его не потерять.
            for e in events:
                send_frame(sock, json.dumps(e).encode())
            send_frame(sock, json.dumps({"id": msg["id"], "result": result}).encode())


def main():
    profile = None
    for a in sys.argv[1:]:
        if a.startswith("--user-data-dir="):
            profile = Path(a.split("=", 1)[1])
    if profile is None:
        print("fake_browser: нет --user-data-dir", file=sys.stderr)
        return 2
    pidfile = os.environ.get("FAKE_BROWSER_PIDFILE")
    if pidfile:
        Path(pidfile).write_text(str(os.getpid()))
    threading.Timer(float(os.environ.get("FAKE_BROWSER_LIFE", "60")),
                    lambda: os._exit(0)).start()
    socketserver.ThreadingTCPServer.daemon_threads = True
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    profile.mkdir(parents=True, exist_ok=True)
    (profile / "DevToolsActivePort").write_text(f"{port}\n/devtools/browser/fake\n")
    server.serve_forever()


if __name__ == "__main__":
    sys.exit(main())
