"""Run PixlStash setups one after another over one library and check each result.

usage: downgrade.py [--floor-check] SETUP.exe=VERSION SETUP.exe=VERSION ...
VERSION is what must be installed and answering after that setup.
"""

import http.cookiejar
import json
import os
import sqlite3
import struct
import subprocess
import sys
import time
import urllib.request
import uuid
import zlib
from pathlib import Path

sys.path.insert(0, "scripts")
import smoke_install as smoke  # noqa: E402

APP = Path(os.environ["ProgramFiles"]) / "PixlStash"
WORK = Path(os.environ["RUNNER_TEMP"]) / "downgrade"
PORT = 19538
BASE = f"http://127.0.0.1:{PORT}"
API = f"{BASE}/api/v1"
USER = {"username": "tester", "password": "test-password-1"}
bad = []


def say(text):
    print(text, flush=True)


def check(name, ok, detail=""):
    say(f"CHECK {'ok  ' if ok else 'FAIL'} {name} {detail}")
    if not ok:
        bad.append(name)


def png():
    size = 256
    rows = b"".join(
        b"\0" + bytes(v for x in range(size) for v in (x, y, (x * y) % 256))
        for y in range(size)
    )

    def chunk(kind, data):
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    head = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", head)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def setup(exe):
    started = time.time()
    log = WORK / f"{Path(exe).stem}-{int(started)}.log"
    rc = subprocess.run(
        [exe, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/LOG={log}"],
        timeout=1500,
    ).returncode
    say(f"setup {Path(exe).name}: rc={rc} in {time.time() - started:.0f}s")
    if rc:
        say(log.read_text(encoding="utf-8", errors="replace")[-3000:])
    wheels = sorted(p.name for p in (APP / "dist").glob("*.whl"))
    say(f"  wheels left in dist: {wheels}")
    out = subprocess.run(
        [
            str(APP / "venv" / "Scripts" / "python.exe"),
            "-c",
            "import importlib.metadata as m; print(m.version('pixlstash'))",
        ],
        capture_output=True,
        text=True,
    )
    return rc, out.stdout.strip() or out.stderr[-500:]


class Server:
    def __init__(self, workers):
        self.log = WORK / f"server-{uuid.uuid4().hex[:6]}.log"
        config = WORK / "server-config.json"
        smoke.write_config(config, WORK / "images", PORT)
        if workers:
            data = json.loads(config.read_text(encoding="utf-8"))
            data["disable_background_workers"] = False
            config.write_text(json.dumps(data), encoding="utf-8")
        env = dict(os.environ, HOME=str(WORK), USERPROFILE=str(WORK))
        env["PIXLSTASH_TELEMETRY_DEV"] = "1"
        with self.log.open("w", encoding="utf-8") as out:
            self.process = subprocess.Popen(
                [
                    str(APP / "venv" / "Scripts" / "pixlstash-server.exe"),
                    "--server-config",
                    str(config),
                ],
                stdout=out,
                stderr=subprocess.STDOUT,
                env=env,
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP,
            )
        self.web = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
        )

    def __enter__(self):
        self.version = smoke.wait_for_ready(BASE, self.process, self.log)
        return self

    def __exit__(self, *_exc):
        try:
            smoke.stop_server(self.process, self.log)
        except smoke.SmokeFailure as exc:
            say(f"  note: {exc}")
        finally:
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(self.process.pid)],
                capture_output=True,
            )

    def call(self, path, data=None, kind="application/json"):
        if data is not None and kind == "application/json":
            data = json.dumps(data).encode()
        request = urllib.request.Request(API + path, data=data)
        if data is not None:
            request.add_header("Content-Type", kind)
        with self.web.open(request, timeout=60) as answer:
            return answer.read()

    def json(self, path, data=None, kind="application/json"):
        return json.loads(self.call(path, data, kind))


def make_library(picture):
    with Server(workers=True) as server:
        server.json("/login", USER)
        mark = uuid.uuid4().hex
        body = (
            f'--{mark}\r\nContent-Disposition: form-data; name="file"; '
            f'filename="kept.png"\r\nContent-Type: image/png\r\n\r\n'
        ).encode()
        body += picture + f"\r\n--{mark}--\r\n".encode()
        task = server.json(
            "/pictures/import", body, f"multipart/form-data; boundary={mark}"
        )["task_id"]
        for _ in range(240):
            state = server.json(f"/pictures/import/status?task_id={task}")
            if state["status"] in ("completed", "failed"):
                break
            time.sleep(0.5)
        check("import", state["status"] == "completed", json.dumps(state)[:300])


def vault():
    return next((WORK / "images").rglob("vault.db"))


def library_state():
    with sqlite3.connect(vault()) as db:
        revision = db.execute("SELECT version_num FROM alembic_version").fetchall()
        compat = db.execute(
            "SELECT key, substr(value, 1, 60) FROM schema_compat"
        ).fetchall()
    db.close()
    return revision, compat


def main():
    args = sys.argv[1:]
    floor_check = "--floor-check" in args
    steps = [a.rsplit("=", 1) for a in args if not a.startswith("--")]
    (WORK / "images").mkdir(parents=True)
    picture = png()
    made = False
    for exe, wanted in steps:
        rc, version = setup(exe)
        name = f"{Path(exe).stem} -> {wanted}"
        check(f"setup finished: {name}", rc == 0)
        check(f"installed version: {name}", version == wanted, f"got {version}")
        if not made:
            make_library(picture)
            made = True
        try:
            with Server(workers=False) as server:
                say(f"  /version: {server.version}")
                check(
                    f"answers as: {name}",
                    str(server.version.get("version")) == wanted,
                    str(server.version.get("version")),
                )
                server.json("/login", USER)
                pictures = server.json("/pictures")
                check(f"picture listed: {name}", len(pictures) == 1, len(pictures))
                kept = server.call(f"/pictures/{pictures[0]['id']}.png")
                check(f"picture unchanged: {name}", kept == picture, len(kept))
        except Exception as exc:  # noqa: BLE001 - reported as a failed check
            check(f"library opens: {name}", False, repr(exc)[:300])
        say(f"  library after: {library_state()}")
    if floor_check:
        # As if the newer version had raised the floor to its own migration.
        with sqlite3.connect(vault()) as db:
            db.execute(
                "UPDATE schema_compat SET value = "
                "(SELECT version_num FROM alembic_version) WHERE key = 'floor'"
            )
        db.close()
        say(f"  raised floor: {library_state()}")
        try:
            with Server(workers=False) as server:
                check("raised floor is refused", False, str(server.version))
        except smoke.SmokeFailure as exc:
            check("raised floor is refused", True, str(exc)[:200])
    say(f"RESULT {'red ' + str(bad) if bad else 'green'}")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
