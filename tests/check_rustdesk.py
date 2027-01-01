#!/usr/bin/env python3
"""Tests a running RustDesk server the way the RustDesk app talks to it, and its entries in Tactical RMM.

Meant for the throwaway server of the CI. Usage: check_rustdesk.py SERVER PORT
"""

import json
import socket
import subprocess
import sys
import time
import uuid

server, port = sys.argv[1], int(sys.argv[2])
failed = False


def check(name, good, detail=""):
    global failed
    print(("PASS  " if good else "FAIL  ") + name + ("" if good else f": {detail}"))
    failed = failed or not good


def run(*command, **options):
    return subprocess.run(command, capture_output=True, text=True, **options)


# Just enough of protobuf: every message here is one field of RendezvousMessage
def field(number, value):
    kind = 2 if isinstance(value, bytes) else 0
    head = bytes([number << 3 | kind]) if number < 16 else bytes([(number << 3 | kind) & 0x7F | 0x80, number >> 4])
    return head + (bytes([len(value)]) + value if kind else bytes([value]))


def frame(message):
    size = len(message) << 2
    return (bytes([size]) if len(message) < 64 else bytes([size & 0xFF | 1, size >> 8])) + message


def connect(number):
    return socket.create_connection(("127.0.0.1", number), timeout=8)


def ask(number, message):
    with connect(number) as conn:
        conn.sendall(frame(message))
        return conn.recv(4096)[1:]


def attempt(name, test):
    try:
        good, detail = test()
    except OSError as error:
        good, detail = False, error
    check(name, good, detail)


with open("/opt/rustdesk/id_ed25519.pub", encoding="ascii") as file:
    key = file.read().strip()


def nat_test(number):
    answer = ask(number, field(20, b""))
    return answer[:2] == b"\xaa\x01", answer


def register():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conn:
        conn.settimeout(8)
        conn.sendto(field(6, field(1, b"123456789")), ("127.0.0.1", port))
        answer = conn.recv(4096)
    return answer[:1] == b"\x3a", answer


def punch_hole(licence):
    return ask(port, field(8, field(1, b"987654321") + field(3, licence.encode())))


def right_key():
    answer = punch_hole(key)
    return answer == b"\x5a\x00", answer  # the key is fine, but there is no such computer


def wrong_key():
    answer = punch_hole("wrong")
    return answer == b"\x5a\x02\x18\x03", answer  # LICENSE_MISMATCH


def relay(licence):
    request = frame(field(18, field(2, str(uuid.uuid4()).encode()) + field(6, licence.encode())))
    with connect(port + 1) as one, connect(port + 1) as two:
        one.sendall(request)
        time.sleep(0.5)
        two.sendall(request)
        time.sleep(0.5)
        two.sendall(b"hello")
        return one.recv(5)


def relay_works():
    answer = relay(key)
    return answer == b"hello", answer


def relay_refuses():
    try:
        answer = relay("wrong")
    except ConnectionError:
        answer = b""
    return answer == b"", answer


attempt("RustDesk answers the connection test", lambda: nat_test(port - 1))
attempt("RustDesk answers on its main port", lambda: nat_test(port))
attempt("RustDesk registers a computer over UDP", register)
attempt("RustDesk accepts the key", right_key)
attempt("RustDesk refuses another key", wrong_key)
attempt("the relay connects two computers", relay_works)
attempt("the relay refuses another key", relay_refuses)

for name in ("rustdesk", "rustdesk-relay"):
    state = run("docker", "inspect", name, "--format", "{{.State.Status}} {{.RestartCount}}").stdout.strip()
    check(f"{name} runs without restarts", state == "running 0", state)

result = run("docker", "exec", "-i", "-w", "/opt/tactical/api", "tactical-rmm-backend", "python", "manage.py", "shell", input="""
import json
from automation.models import Policy
from autotasks.models import AutomatedTask
from core.models import CustomField, URLAction
from scripts.models import Script
print("JSON " + json.dumps({
    "scripts": {s.name: s.script_body for s in Script.objects.filter(guid__startswith="saltbox-rustdesk-")},
    "script_count": Script.objects.filter(guid__startswith="saltbox-rustdesk-").count(),
    "fields": sorted(CustomField.objects.filter(model="agent").values_list("name", flat=True)),
    "actions": sorted(URLAction.objects.values_list("name", flat=True)),
    "policies": Policy.objects.filter(name="RustDesk", active=True).count(),
    "tasks": [[t.name, t.custom_field.name, t.schedule, t.generate_nats_task_payload() is not None] for t in AutomatedTask.objects.filter(policy__name="RustDesk").order_by("pk")],
}))
""")
line = next((line for line in result.stdout.splitlines() if line.startswith("JSON ")), None)
if line is None:
    check("Tactical RMM has the RustDesk entries", False, result.stdout[-800:] + result.stderr[-800:])
else:
    data = json.loads(line[5:])
    check("Tactical RMM has the two scripts once", data["script_count"] == 2, data["script_count"])
    script = data["scripts"].get("RustDesk - Install", "")
    check("the install script has this server and key",
          f"'{server}:{port}'" in script and f"'{server}:{port + 1}'" in script and f"'{key}'" in script and "@@" not in script)
    check("Tactical RMM has the two fields", data["fields"] == ["rustdeskid", "rustdeskpwd"], data["fields"])
    check("Tactical RMM has the three actions once",
          data["actions"] == ["RustDesk", "RustDesk - File Transfer", "RustDesk - Terminal"], data["actions"])
    check("Tactical RMM has the policy with its two tasks",
          data["policies"] == 1 and data["tasks"] == [
              ["RustDesk - Install", "rustdeskid", "Daily at 12:00PM", True],
              ["RustDesk - Set Password", "rustdeskpwd", "Daily at 12:20PM", True],
          ], data["tasks"])

sys.exit(failed)
