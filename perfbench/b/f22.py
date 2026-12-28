"""Templates tab: how long it waits for ComfyUI, when ComfyUI answers and when it does not."""
from _areaF import Fake
CLAIM = "when ComfyUI did not answer at all, the Templates tab waited twice, about ten seconds longer than needed; now it asks for both lists at once and waits once"
CASES = {
    "quick": dict(pictures=200, tags=2, faces=0, templates=300, runs=10),               # both lists answer in 5 ms: two more threads bring nothing here
    "slow": dict(pictures=200, tags=2, faces=0, templates=20, delay=.3, runs=6),        # ComfyUI busy or far away
    "one_hangs": dict(pictures=200, tags=2, faces=0, templates=20, hang=["packs"], runs=3),       # ten-second timeouts: hardly vary
    "nothing": dict(pictures=200, tags=2, faces=0, templates=20, hang=["packs", "index", "object"], runs=4),  # a machine that is off
}
W = dict(unit="ms", floor=150)
METRICS = {
    "open_again": dict(role="claim", need=1.3, **W), "open_first": dict(role="claim", need=1.2, **W), "one_picture": dict(role="claim", need=1.3, **W),
    "list": dict(role="guard", unit="ms", floor=20), "slow_list": dict(role="guard", unit="ms", floor=20), "one_list_missing": dict(role="guard", **W),
    "cpu": dict(role="guard", unit="ms", floor=20), "requests": dict(role="guard", unit="requests", floor=0),
}


def run(ctx):
    import time
    from _areaD import digest, settle
    from pixlstash.services import comfyui_templates as T
    c = ctx.case; hang = c.get("hang", []); out, answers = {}, {}
    graph = dict(nodes=[dict(id=i, type="Loader", properties=dict(models=[dict(name=f"m{i}.safetensors", url=f"https://example.com/m{i}", directory="checkpoints")])) for i in range(10)])
    index = [dict(moduleName="default", title=f"Group {g}", templates=[dict(name=f"t{g}_{i}", title=f"T {g} {i}", mediaType="image", mediaSubtype="webp", description="example") for i in range(c["templates"] // 10)]) for g in range(10)]
    with Fake() as f, ctx.server() as (srv, client):
        settle(srv)
        def how(name): return dict(hang=True) if name in hang else dict(delay=c.get("delay", .005))
        f.rule("/object_info", body={"Loader": dict(python_module="custom_nodes.pack-a", input={})}, **how("object"))
        f.rule("/templates/", body=graph); f.rule("/templates/index.json", body=index, **how("index"))
        f.rule("/api/workflow_templates", body={"pack-a": ["one", "two"], "pack-b": ["three"]}, **how("packs")); f.rule("/api/workflow_templates/", body=graph)
        f.rule("/thumbs/", body="picture")
        T.BUNDLED_THUMBNAILS_URL = f.url + "/thumbs"  # never the internet
        r = client.patch(ctx.api + "/users/me/config", json={"comfyui_url": f.url}); assert r.status_code == 200, r.text
        def listing(refresh=True):
            r = client.get(ctx.api + "/comfyui/templates", params={"refresh": refresh}); assert r.status_code == 200, r.text; return r.json()
        def keep(name, a): answers[name] = dict(reachable=a["reachable"], n=len(a["templates"]), list=digest(a["templates"]))
        t, a = ctx.once(listing); keep("first", a)
        if len(hang) == 3:
            out["open_first"] = t
            out["open_again"], a = ctx.once(lambda: listing(False)); keep("again", a)  # within the minute in which the failed node list is kept
            x = next(x for x in a["templates"] if x["module"] == "default")
            out["one_picture"], r = ctx.once(lambda: client.get(ctx.api + "/comfyui/templates/thumbnail", params={"module": x["module"], "name": x["name"]})); answers["picture"] = r.status_code
        elif hang: out["one_list_missing"], a = ctx.once(listing); keep("again", a)
        else:
            f.reset(); listing(); out["requests"] = f.count()
            c0 = time.process_time(); out["slow_list" if "delay" in c else "list"] = ctx.time(listing, n=5, warm=0); out["cpu"] = (time.process_time() - c0) * 1e3 / 5
    out["_check"] = answers
    return out
