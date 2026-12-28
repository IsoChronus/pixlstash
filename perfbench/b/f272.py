"""A guest's scores through a share link while the library is busy: what everybody else waits."""
import json, os
from _c import digest, hold_writer, launch, others, rows, settled, together

CLAIM = "Sending guest scores no longer holds up other requests while the library is busy."
WRITES = True
G = dict(role="guard", unit="ms", floor=2)
METRICS = {
    "others_while_busy": dict(role="claim", unit="ms", need=5, floor=100),
    # Nothing else runs, but the shared set is very large: its pictures are looked up for every score. Only in the case "wide".
    "others_wide_set": dict(role="claim", unit="ms", need=2, floor=20),
    "submit": G, "submit_wide_set": {**G, "floor": 10},
    # Fifty guests of one link at once; and a normal read among them while the database is busy.
    "guests_50": dict(role="guard", unit="ms", floor=50), "read_in_burst": dict(role="guard", unit="ms", floor=100),
}
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, runs=6),
    "wide": dict(pictures=100000, tags=5, faces=0, wide=80000, runs=8),
}


def seed(db, rng, c):
    settled(db)
    db.execute("INSERT INTO pictureset(id, name, locked) VALUES(90, 'Shared', 0)")
    db.executemany("INSERT INTO picturesetmember(set_id, picture_id) VALUES(90, ?)", [(p,) for p in range(1, c.get("wide", 500) + 1)])


def prepare(ctx):
    # Fifty-one guests may be active on one link, so the fifty-second is refused.
    f = f"{ctx.lib}/server-config.json"; d = json.load(open(f)); d["guest_max_concurrent_sessions"] = 51; json.dump(d, open(f, "w")); assert os.path.getsize(f)


def run(ctx):
    import httpx
    out, chk, api = {}, [], ctx.api
    with launch(ctx, "f272") as s:
        c = ctx.login(s)
        def link(kind, i):
            r = c.post(api + "/users/me/token", json={"description": "link", "scope": "READ", "resource_type": kind, "resource_id": i}); assert r.status_code == 200, r.text
            g = httpx.Client(base_url=s.url, timeout=600, headers={"Authorization": "Bearer " + r.json()["token"]}); return g
        def send(g, name, scores): return g.post(api + "/pictures/guest-scores", json={"session_id": name, "scores": scores})
        small, wide = link("picture_set", 2), link("picture_set", 90); k = [0]
        # Set 2 holds pictures 3, 123, 243, ...
        # A guest's session belongs to one link, so each link has its own names.
        def one(g, name, i):
            k[0] += 1; r = send(g, name, {str(i): k[0] % 6}); assert r.status_code == 200, r.text
        out["submit"] = ctx.time(lambda: one(small, "a", 3), n=25, warm=5)
        out["submit_wide_set"] = ctx.time(lambda: one(wide, "w", 3), n=9, warm=2)
        with others(s) as w: s.ask("hold_writer", 1); r = send(small, "a", {"3": 5, "123": 4, "4": 1})  # 4 is not in the shared set
        chk.append([r.status_code, r.json()]); out["others_while_busy"] = w.longest
        if "wide" in ctx.case:
            with others(s) as w:
                for i in range(5): one(wide, "w", 10 + i)
            out["others_wide_set"] = w.longest
        out["guests_50"], r = together([lambda i=i: send(wide, f"guest{i}", {str(20 + i): 3, str(20): i % 6}).status_code for i in range(49)], 49); chk.append(sorted(r))
        # One place is left on this link and four new guests come at once.
        _, r = together([lambda i=i: send(wide, f"late{i}", {"21": 1}).status_code for i in range(4)], 4); chk.append(sorted(r))
        # Fifty scores of known guests while the database is busy, and one read of the owner.
        s.ask("hold_writer", 1)
        def read(): t = ctx.once(lambda: c.get(api + "/pictures/7/score")); assert t[1].status_code == 200, t[1].text; return t[0]
        _, r = together([lambda i=i: send(wide, f"guest{i % 49}", {str(100 + i): 2}).status_code for i in range(50)] + [read], 51); out["read_in_burst"] = r.pop(); chk.append(sorted(r))
        chk.append(send(small, "x" * 65, {"3": 1}).status_code); chk.append(send(small, "b", {"3": 9}).status_code)
    out["_check"] = chk + [digest(rows(ctx, "SELECT session_id, picture_id, score FROM guest_score WHERE session_id NOT LIKE 'late%' ORDER BY 1, 2")), rows(ctx, "SELECT count(*) FROM guest_score WHERE session_id LIKE 'late%'"),
                           rows(ctx, "SELECT picture_id, score FROM guest_score g JOIN guest_session s USING(session_id) WHERE session_id='a' ORDER BY 1, 2")[:3]]
    return out
