"""How often two edits of one row, sent a short time apart, are stored in the other order."""

import http.client
import json
import threading
import time

import pytest

from tests.test_rv_person import Held, live, running, say
from tests.utils import API_PREFIX


@pytest.mark.parametrize("route", ["characters", "picture_sets"])
@pytest.mark.parametrize("busy", [False, True])
def test_order_of_two_edits(route, busy):
    with running() as (server, client):
        made = client.post(f"/{route}", json={"name": "Alma"}).json()
        row = made["character" if route == "characters" else "picture_set"]["id"]
        path = f"{API_PREFIX}/{route}/{row}"
        read = path + ("?info=true" if route == "picture_sets" else "")
        cookie = {"Cookie": f"session_id={client.cookies.get('session_id')}"}
        waits_in = "alter_char" if route == "characters" else "update_set"
        with live(server) as port:
            lines = [http.client.HTTPConnection("127.0.0.1", port, timeout=60) for _ in "abc"]

            def ask(line, method, where, body=None):
                head = dict(cookie, **({"Content-Type": "application/json"} if body else {}))
                line.request(method, where, body=body and json.dumps(body), headers=head)

            def answer(line):
                r = line.getresponse()
                text = r.read()
                assert r.status == 200, text
                return json.loads(text)

            for gap in (0, 0.001, 0.003, 0.01, 0.05):
                turned, times = 0, 40 if busy else 200
                for i in range(times):
                    pair = [{"description": f"{x}{i}"} for x in "ab"]

                    def both():
                        ask(lines[0], "PATCH", path, pair[0])
                        time.sleep(gap)
                        ask(lines[1], "PATCH", path, pair[1])

                    if busy:
                        with Held(server) as held:
                            both()
                            # On develop only the first one can get there.
                            held.wait_for(waits_in, 2, limit=0.3)
                    else:
                        both()
                    answer(lines[0])
                    answer(lines[1])
                    ask(lines[2], "GET", read)
                    now = answer(lines[2])["description"]
                    assert now in ("a%d" % i, "b%d" % i), now
                    turned += now != f"b{i}"
                say("gap", route=route, busy=busy, ms=gap * 1000, turned=turned, of=times)
            for line in lines:
                line.close()
        assert threading.active_count() < 200
