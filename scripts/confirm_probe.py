"""Check key confirmation on a temporary virtual panel (stdlib only, runs on the HA host).

Creates the virtual panel "Confirm test", gives key 1 an action with confirmation, presses
it through the panel API, checks the notification it creates and the key images, and
removes the panel again. Usage (on the HA host): python3 confirm_probe.py [out-dir]
"""

import base64
import json
import os
import pathlib
import socket
import struct
import sys
import time
import urllib.request

TOKEN = os.environ["SUPERVISOR_TOKEN"]
NOTE = "sa_confirm_test"
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/confirm_probe")


def rest(method, path, body=None):
    request = urllib.request.Request(
        f"http://supervisor/core/api/{path}",
        data=json.dumps(body).encode() if body is not None else None,
        method=method,
        headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.loads(response.read() or b"null")


class Ws:
    def __init__(self):
        self.sock = socket.create_connection(("supervisor", 80), timeout=20)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(
            f"GET /core/websocket HTTP/1.1\r\nHost: supervisor\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode()
        )
        response = b""
        while b"\r\n\r\n" not in response:
            response += self.sock.recv(1)
        self.next_id = 1
        self.images = {}
        self._recv()
        self._send({"type": "auth", "access_token": TOKEN})
        assert self._recv()["type"] == "auth_ok"

    def _send(self, message):
        data = json.dumps(message).encode()
        header = bytearray([0x81])
        if len(data) < 126:
            header.append(0x80 | len(data))
        else:
            header.append(0x80 | 126)
            header += struct.pack(">H", len(data))
        mask = os.urandom(4)
        self.sock.sendall(bytes(header) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def _exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("closed")
            buf += chunk
        return buf

    def _recv(self):
        message = b""
        while True:
            b1, b2 = self._exact(2)
            length = b2 & 0x7F
            if length == 126:
                length = struct.unpack(">H", self._exact(2))[0]
            elif length == 127:
                length = struct.unpack(">Q", self._exact(8))[0]
            message += self._exact(length)
            if b1 & 0x80:
                return json.loads(message)

    def _handle(self, message):
        if message.get("type") == "event":
            event = message["event"]
            self.images.update(event.get("images") or {})
            if "key" in event and "image" in event:
                self.images[str(event["key"])] = event["image"]

    def call(self, **command):
        command["id"] = self.next_id
        self.next_id += 1
        self._send(command)
        while True:
            reply = self._recv()
            if reply.get("id") == command["id"] and reply["type"] == "result":
                assert reply["success"], reply
                return reply["result"]
            self._handle(reply)

    def wait(self, seconds):
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            self.sock.settimeout(left)
            try:
                self._handle(self._recv())
            except TimeoutError:
                break
        self.sock.settimeout(20)


def notified(ws):
    return any(n["notification_id"] == NOTE for n in ws.call(type="persistent_notification/get"))


flow = rest("POST", "config/config_entries/flow", {"handler": "stream_assistant"})
rest("POST", f"config/config_entries/flow/{flow['flow_id']}", {"next_step_id": "virtual"})
created = rest("POST", f"config/config_entries/flow/{flow['flow_id']}", {"name": "Confirm test", "cols": 3, "rows": 1})
entry_id = created["result"]["entry_id"]
print("panel", entry_id)
OUT.mkdir(parents=True, exist_ok=True)
results = {}
try:
    time.sleep(2)
    ws = Ws()
    action = {
        "type": "action",
        "action": "persistent_notification.create",
        "data": {"message": "Confirmation test", "notification_id": NOTE},
        "target": {},
    }
    layout = {
        "pages": [{"id": "main", "name": "Home", "keys": {"0": {"title": "Garage", "short": action, "confirm": True}}}]
    }
    ws.call(type="stream_assistant/layout/save", entry_id=entry_id, layout=layout)
    ws.call(type="stream_assistant/panel/subscribe", entry_id=entry_id)
    ws.wait(1.5)
    plain = ws.images.get("0")

    def dismiss():
        ws.call(
            type="call_service",
            domain="persistent_notification",
            service="dismiss",
            service_data={"notification_id": NOTE},
        )

    def tap():
        ws.call(type="stream_assistant/panel/press", entry_id=entry_id, key=0, pressed=True)
        ws.call(type="stream_assistant/panel/press", entry_id=entry_id, key=0, pressed=False)
        ws.wait(1)

    dismiss()
    tap()
    armed = ws.images.get("0")
    results["first press runs nothing"] = not notified(ws)
    results["first press shows confirmation"] = armed != plain
    tap()
    results["second press runs the action"] = notified(ws)
    results["key looks as before"] = ws.images.get("0") == plain
    dismiss()
    tap()
    ws.wait(3.5)
    results["without second press nothing runs"] = not notified(ws)
    results["key goes back after 3 s"] = ws.images.get("0") == plain
    for name, image in (("plain", plain), ("armed", armed)):
        (OUT / f"{name}.jpg").write_bytes(base64.b64decode(image))
finally:
    rest("DELETE", f"config/config_entries/entry/{entry_id}")
    print("panel removed")
print(json.dumps(results, indent=1))
