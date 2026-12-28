"""Compare develop and the branch on odd input, waiting requests and lost clients.

Prints ``RV`` lines and writes one JSON file per label, so two runs can be diffed.
"""

import asyncio
import contextlib
import io
import json
import logging
import os
import re
import socket
import tempfile
import threading
import time
from collections import Counter

import httpx
import pytest
import uvicorn
from fastapi.testclient import TestClient
from PIL import Image

from pixlstash.database import DBPriority
from pixlstash.db_models import Character, Picture
from pixlstash.server import Server
from pixlstash.utils.request_origin import CLIENT_ID_HEADER
from tests.test_characters_api import _link_face
from tests.utils import API_PREFIX

LABEL = os.environ["RV_LABEL"]


def say(what, **facts):
    print("\nRV", LABEL, what, json.dumps(facts, default=str, sort_keys=True), flush=True)


@contextlib.contextmanager
def running(workers=False):
    with tempfile.TemporaryDirectory() as temp:
        os.makedirs(os.path.join(temp, "images"), exist_ok=True)
        path = os.path.join(temp, "server-config.json")
        with open(path, "w") as f:
            json.dump(
                {
                    "port": 8000,
                    "disable_background_workers": not workers,
                    "disable_rate_limit": True,
                },
                f,
            )
        server = Server(path)
        try:
            client = TestClient(server.api)
            r = client.post(
                "/login", json={"username": "testuser", "password": "example-password"}
            )
            assert r.status_code == 200, r.text
            yield server, client
        finally:
            server.close()


class Keep(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.rows = []
        self.seen = []

    def emit(self, record):
        if any(record is r for r in self.seen):
            return
        self.seen.append(record)
        if record.levelno < logging.INFO or not record.name.startswith("pixlstash"):
            return
        text = record.getMessage().splitlines()
        text = text[0] if text else ""
        text = re.sub(r"/\S*/(pixlstash|site-packages)/", r"\1/", text)
        text = re.sub(r":\d+", ":N", text)
        text = re.sub(r"\d+\.\d+", "F", text)
        text = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27}", "UUID", text)
        text = re.sub(r"/tmp/\S+", "TMP", text)
        self.rows.append(f"{record.levelname} {record.name} {text[:220]}")


def test_odd_input_gives_the_same_answers():
    rows = []
    with running() as (server, client):
        vault = server.vault
        quiet = TestClient(server.api, raise_server_exceptions=False)
        quiet.cookies.set("session_id", client.cookies.get("session_id"))
        cid = client.post("/characters", json={"name": "Alma"}).json()["character"]["id"]
        p1 = client.post("/projects", json={"name": "One"}).json()["id"]
        client.post("/characters", json={"name": "Dora", "project_ids": [p1]})

        def add_picture(session):
            pictures = [
                Picture(file_path=f"{n}.png", format="png", width=80, height=80)
                for n in ("a", "b")
            ]
            session.add_all(pictures)
            session.commit()
            return [p.id for p in pictures]

        mine, other = vault.db.run_task(add_picture)
        _link_face(server, mine, cid)
        events = []
        vault.add_event_listener(lambda e, d=None: events.append((str(e), d)))
        keep = Keep()
        logging.getLogger().addHandler(keep)
        logging.getLogger("pixlstash").addHandler(keep)

        bodies = [
            {},
            {"name": None},
            {"name": ""},
            {"name": 5},
            {"name": ["x"]},
            {"name": {"a": 1}},
            {"name": "../up"},
            {"name": "a/b"},
            {"name": "x" * 5000},
            {"name": "\u0000"},
            {"name": "\U0001f600"},
            {"description": 7},
            {"description": ["x"]},
            {"description": None},
            {"project_ids": "abc"},
            {"project_ids": 5},
            {"project_ids": [p1]},
            {"project_ids": [p1, p1]},
            {"project_ids": [999999]},
            {"project_ids": [10**30]},
            {"project_ids": [True]},
            {"project_ids": None},
            {"project_id": p1},
            {"project_id": "x"},
            {"project_id": None},
            {"name": "Dora", "project_ids": [p1]},
            {"thumbnail_picture_id": True},
            {"thumbnail_picture_id": "12x"},
            {"thumbnail_picture_id": 10**30},
            {"thumbnail_picture_id": mine},
            {"thumbnail_picture_id": other},
            {"thumbnail_picture_id": 999},
            {"thumbnail_picture_id": None},
            {"thumbnail_picture_id": [1]},
            {"name": "Last", "description": "d", "project_ids": [p1]},
        ]
        calls = [(f"/characters/{cid}", {"json": b}) for b in bodies]
        calls += [
            (f"/characters/{cid}", {"content": b"{"}),
            (f"/characters/{cid}", {"content": b"[1]"}),
            (f"/characters/{cid}", {"content": b""}),
            (f"/characters/{cid}", {"content": b'{"thumbnail_picture_id": 1e999}'}),
            (f"/characters/{cid}", {"content": b"\xff\xfe"}),
            ("/characters/999999", {"json": {"name": "Eve"}}),
            ("/characters/abc", {"json": {"name": "Eve"}}),
            ("/characters/99999999999999999999999", {"json": {"name": "Eve"}}),
            ("/characters/-1", {"json": {}}),
        ]
        for path, kwargs in calls:
            events.clear()
            keep.rows.clear()
            r = quiet.patch(
                f"{API_PREFIX}{path}", headers={CLIENT_ID_HEADER: "tab-one"}, **kwargs
            )
            after = vault.db.run_task(
                lambda s: s.get(Character, cid).model_dump(mode="json")
            )
            rows.append(
                {
                    "path": path,
                    "sent": str(kwargs)[:90],
                    "status": r.status_code,
                    "answer": r.text[:300],
                    "events": [str(e) for e in events],
                    "logs": list(keep.rows),
                    "after": {
                        k: str(after[k])[:60]
                        for k in ("name", "description", "thumbnail_picture_id")
                    },
                }
            )
        logging.getLogger().removeHandler(keep)
        logging.getLogger("pixlstash").removeHandler(keep)
    with open(f"/tmp/rv-odd-{LABEL}.json", "w") as f:
        json.dump(rows, f, indent=1)
    say("odd", rows=len(rows), statuses=Counter(r["status"] for r in rows))
    for r in rows:
        say("odd-row", sent=r["sent"], status=r["status"], events=len(r["events"]), logs=len(r["logs"]))


def png(colour=(9, 8, 7)):
    out = io.BytesIO()
    Image.new("RGB", (32, 32), colour).save(out, "PNG")
    return out.getvalue()


def test_odd_uploads_give_the_same_answers():
    rows = []
    with running(workers=True) as (server, client):
        quiet = TestClient(server.api, raise_server_exceptions=False)
        quiet.cookies.set("session_id", client.cookies.get("session_id"))
        one = ("file", ("a.png", png(), "image/png"))
        calls = [
            ("no file", {}),
            ("no file, bad project", {"data": {"project_id": "999999"}}),
            ("bad project", {"files": [one], "data": {"project_id": "999999"}}),
            ("project is text", {"files": [one], "data": {"project_id": "x"}}),
            ("project too large", {"files": [one], "data": {"project_id": str(10**30)}}),
            ("project is 0", {"files": [one], "data": {"project_id": "0"}}),
            ("empty file", {"files": [("file", ("a.png", b"", "image/png"))]}),
            ("only text", {"files": [("file", ("a.txt", b"x", "text/plain"))]}),
            ("bad zip", {"files": [("file", ("a.zip", b"PKx", "application/zip"))]}),
        ]
        for name, kwargs in calls:
            r = quiet.post(f"{API_PREFIX}/pictures/import", **kwargs)
            rows.append({"what": name, "status": r.status_code, "answer": r.text[:300]})
        rows.append({"tasks": len(server.import_tasks)})
        for name, body in [
            ("unknown plugin", ("nope", {"picture_ids": [1]})),
            ("skin, no ids", ("skin_detail", {"picture_ids": []})),
            ("skin, unknown id", ("skin_detail", {"picture_ids": [987654]})),
            ("skin, huge id", ("skin_detail", {"picture_ids": [10**30]})),
            ("skin, many ids", ("skin_detail", {"picture_ids": list(range(10**6, 10**6 + 40000))})),
            ("skin, bad people", ("skin_detail", {"picture_ids": [1], "parameters": {"people": "x" * 9_000_000}})),
            ("skin, parameters text", ("skin_detail", {"picture_ids": [1], "parameters": "x"})),
        ]:
            r = quiet.post(f"{API_PREFIX}/pictures/plugins/{body[0]}", json=body[1])
            rows.append({"what": name, "status": r.status_code, "answer": r.text[:300]})
    with open(f"/tmp/rv-uploads-{LABEL}.json", "w") as f:
        json.dump(rows, f, indent=1)
    for r in rows:
        say("upload-row", row=r)


@contextlib.contextmanager
def live(server):
    """The app under uvicorn on a loopback port, as a person's browser reaches it."""
    front = uvicorn.Server(
        uvicorn.Config(
            server.api, host="127.0.0.1", port=0, log_level="warning", lifespan="off"
        )
    )
    thread = threading.Thread(target=front.run, daemon=True)
    thread.start()
    until = time.monotonic() + 30
    while not front.started and time.monotonic() < until:
        time.sleep(0.05)
    assert front.started
    try:
        yield front.servers[0].sockets[0].getsockname()[1]
    finally:
        front.should_exit = True
        thread.join(30)


class Held:
    """The writer, busy from now until ``go``."""

    def __init__(self, server):
        self.db = server.vault.db
        self.go = threading.Event()
        self.count = Counter()

    def __enter__(self):
        started = threading.Event()

        def rv_hold(session):
            started.set()
            self.go.wait(60)

        real = self.db.submit_task

        def spy(func, *args, **kwargs):
            future = real(func, *args, **kwargs)
            self.count[getattr(func, "__qualname__", "?").split(".")[-1]] += 1
            return future

        self.holding = real(rv_hold, priority=DBPriority.IMMEDIATE)
        assert started.wait(30)
        self.db.submit_task = spy
        return self

    def wait_for(self, name, number, limit=10):
        until = time.monotonic() + limit
        while self.count[name] < number and time.monotonic() < until:
            time.sleep(0.02)
        return self.count[name]

    def __exit__(self, *exc):
        self.go.set()
        self.holding.result(60)
        del self.db.submit_task


def test_a_lost_client_still_has_the_edit_stored():
    with running() as (server, client):
        cid = client.post("/characters", json={"name": "Alma"}).json()["character"]["id"]
        events = []
        server.vault.add_event_listener(lambda e, d=None: events.append((str(e), d)))
        cookie = client.cookies.get("session_id")
        with live(server) as port, Held(server) as held:
            body = json.dumps({"name": "Berta"}).encode()
            head = (
                f"PATCH {API_PREFIX}/characters/{cid} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                f"Cookie: session_id={cookie}\r\nContent-Type: application/json\r\n"
                f"{CLIENT_ID_HEADER}: tab-one\r\nContent-Length: {len(body)}\r\n\r\n"
            ).encode()
            s = socket.create_connection(("127.0.0.1", port), timeout=10)
            s.sendall(head + body)
            waiting = held.wait_for("alter_char", 1)
            s.close()
            time.sleep(1.5)
            leases = dict(server.library_coordinator._readers)
            held.go.set()
            until = time.monotonic() + 15
            while not events and time.monotonic() < until:
                time.sleep(0.05)
        name = server.vault.db.run_task(lambda s: s.get(Character, cid).name)
        say("lost-client", waiting=waiting, leases_while_waiting=leases, name=name, events=events)


@pytest.mark.skipif(LABEL != "branch", reason="develop holds the loop, so no cancel can arrive")
@pytest.mark.parametrize("route", ["edit", "sync"])
def test_a_cancelled_request(route):
    with running() as (server, client):
        cid = client.post("/characters", json={"name": "Alma"}).json()["character"]["id"]
        events = []
        server.vault.add_event_listener(lambda e, d=None: events.append((str(e), d)))
        with Held(server) as held:

            async def scenario():
                async with httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=server.api),
                    base_url="http://testserver",
                    cookies={"session_id": client.cookies.get("session_id")},
                ) as c:
                    if route == "edit":
                        sent = c.patch(f"{API_PREFIX}/characters/{cid}", json={"name": "Berta"})
                    else:
                        sent = c.delete(f"{API_PREFIX}/characters/{cid}")
                    task = asyncio.create_task(sent)
                    name = "alter_char" if route == "edit" else "clear_character_and_nullify_faces"
                    waiting = await asyncio.to_thread(held.wait_for, name, 1)
                    before = dict(server.library_coordinator._readers)
                    task.cancel()
                    [answer] = await asyncio.gather(task, return_exceptions=True)
                    after = dict(server.library_coordinator._readers)
                    held.go.set()
                    await asyncio.sleep(2)
                    return waiting, before, repr(answer)[:80], after

            waiting, before, answer, after = asyncio.run(scenario())
        row = server.vault.db.run_task(lambda s: getattr(s.get(Character, cid), "name", None))
        say(
            "cancelled",
            route=route,
            waiting=waiting,
            leases_before=before,
            leases_after_cancel=after,
            answer=answer,
            name=row,
            events=events,
        )


@pytest.mark.parametrize(
    ("kind", "number"), [("edit", 1), ("edit", 45), ("sync", 45), ("upload", 1)]
)
def test_what_still_answers_while_many_wait(kind, number):
    with running(workers=kind == "upload") as (server, client):
        cid = client.post("/characters", json={"name": "Alma"}).json()["character"]["id"]

        def add_picture(session):
            picture = Picture(file_path="a.png", format="png", width=32, height=32)
            session.add(picture)
            session.commit()
            return picture.id

        pid = server.vault.db.run_task(add_picture)
        with open(os.path.join(server.vault.image_root, "a.png"), "wb") as f:
            f.write(png())
        cookies = {"session_id": client.cookies.get("session_id")}
        with live(server) as port:
            base = f"http://127.0.0.1:{port}"
            # Warm, so the probes below measure waiting and not a first use.
            with httpx.Client(base_url=base, cookies=cookies, timeout=30) as c:
                for path in ("/version", f"{API_PREFIX}/characters", f"{API_PREFIX}/pictures/thumbnails/{pid}.webp"):
                    say("warm", path=path, status=c.get(path).status_code)
            answers = []
            waits_in = {"edit": "alter_char", "sync": "create_character_and_reference_set", "upload": "_check"}[kind]
            with Held(server) as held:

                def send(i):
                    with httpx.Client(base_url=base, cookies=cookies, timeout=90) as c:
                        if kind == "edit":
                            r = c.patch(f"{API_PREFIX}/characters/{cid}", json={"description": f"d{i}"})
                        elif kind == "sync":
                            r = c.post(f"{API_PREFIX}/characters", json={"name": f"N{i}"})
                        else:
                            r = c.post(
                                f"{API_PREFIX}/pictures/import",
                                files=[("file", (f"{i}.png", png((i, 1, 1)), "image/png"))],
                            )
                        answers.append(r.status_code)

                threads = [threading.Thread(target=send, args=(i,)) for i in range(number)]
                for t in threads:
                    t.start()
                held.wait_for(waits_in, min(number, 40), limit=8)
                time.sleep(1)
                got = {}
                for path in ("/version", f"{API_PREFIX}/characters", f"{API_PREFIX}/pictures/thumbnails/{pid}.webp"):
                    try:
                        with httpx.Client(base_url=base, cookies=cookies, timeout=4) as c:
                            got[path.split("/")[-1]] = c.get(path).status_code
                    except httpx.TimeoutException:
                        got[path.split("/")[-1]] = "no answer"
                waiting = dict(held.count)
                held.go.set()
                for t in threads:
                    t.join(90)
            say("many", kind=kind, number=number, at_the_writer=waiting, answered=got, after=Counter(answers))


def test_two_edits_sent_together_keep_their_order():
    with running() as (server, client):
        cid = client.post("/characters", json={"name": "Alma"}).json()["character"]["id"]
        sid = client.post("/picture_sets", json={"name": "S"}).json()
        sid = sid.get("id") or sid["picture_set"]["id"]

        async def scenario(path, times=300):
            turned = 0
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=server.api),
                base_url="http://testserver",
                cookies={"session_id": client.cookies.get("session_id")},
            ) as c:
                for i in range(times):
                    pair = [
                        asyncio.create_task(c.patch(path, json={"description": f"{x}{i}"}))
                        for x in "ab"
                    ]
                    answers = await asyncio.gather(*pair)
                    assert [r.status_code for r in answers] == [200, 200], answers[0].text
                    now = (await c.get(path)).json()
                    turned += now["description"] != f"b{i}"
            return turned

        say("order", route="PATCH /characters", turned=asyncio.run(scenario(f"{API_PREFIX}/characters/{cid}")), of=300)
        say("order", route="PATCH /picture_sets", turned=asyncio.run(scenario(f"{API_PREFIX}/picture_sets/{sid}")), of=300)

