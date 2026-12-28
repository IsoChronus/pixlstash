"""Statistics panel: several windows ask for the same numbers at the same moment."""
from _a import h
from _a_stats import GRID, Panel
CLAIM = "several open windows made the server compute the same statistics once for each window; now once for all (no figures given)"
CASES = {
    "small": dict(pictures=2000, tags=20, preds=25, embeddings=False, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=20, preds=25, embeddings=False, faces=0, runs=10),
}
G = dict(role="guard", unit="ms", floor=30)
METRICS = {
    # Four windows: the claim is four computes against one.
    "four_windows_cpu": dict(role="claim", unit="ms CPU", need=2, floor=100), "four_windows": dict(role="claim", unit="ms", need=1.2, floor=100),
    "grid_beside_them": G, "one_window": G, "cached": dict(role="guard", unit="ms", floor=5),
    # Worst shapes: nothing to share, and a tag change while the shared read runs, which must start a new one.
    "four_different": G, "across_a_tag_change": dict(role="guard", unit="ms", floor=100),
}


def run(ctx):
    out, answers = {}, {}
    with ctx.serve() as s:
        p = Panel(ctx, s)
        p.get(p.fresh())
        out["one_window"] = ctx.time(lambda: p.get(p.fresh()), n=3)
        same = p.fresh(); answers["one"] = p.get(same); out["cached"] = ctx.time(lambda: p.get(same), n=9)
        wall, cpu, grid = [], [], []
        for k in range(3):
            path, c0 = p.fresh(), s.cpu(); b = p.burst([path] * 4); wall.append(b.end()); cpu.append((s.cpu() - c0) * 1e3)
            assert len({h(v) for v in b.body.values()}) == 1; answers["four"] = b.body[3]
        b = p.burst([p.fresh()] * 4); grid = p.grid_during(b)
        out.update(four_windows=sorted(wall)[1], four_windows_cpu=sorted(cpu)[1], grid_beside_them=max(grid))
        out["four_different"] = sorted(p.burst([p.fresh() for _ in range(4)]).end() for _ in range(3))[1]
        # A tag is added while four windows read; the read sent after it must hold the new tag.
        path = p.fresh(); b = p.burst([path] * 4); import time; time.sleep(out["one_window"] / 3000)
        t = time.perf_counter(); r = p.c.post(ctx.api + "/pictures/1/tags", json={"tag": "a new tag"}); assert r.status_code == 200, r.text
        answers["after"] = p.get(path); out["across_a_tag_change"] = (time.perf_counter() - t) * 1e3; b.end()
        assert answers["after"]["total_tags"] == answers["one"]["total_tags"] + 1, (answers["after"]["total_tags"], answers["one"]["total_tags"])
        mine = next(x["id"] for x in p.get("/pictures/1/tags")["tags"] if x["tag"] == "a new tag")  # the next run reads the same library
        r = p.c.delete(ctx.api + f"/pictures/1/tags/{mine}"); assert r.status_code == 200, r.text
    out["_check"] = {k: h(v) for k, v in answers.items()}
    return out
