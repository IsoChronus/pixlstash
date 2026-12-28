"""How many pictures each model made: counted from two indexes instead of from every picture's row."""
from _a import h, ok
from _a_models import fill, lists, removal, same
CLAIM = "one count over 40,000 pictures reads 2.6 MiB instead of 174 MiB, and 2.8 instead of 115 MiB with half of them in the Scrapheap; the Models tab asks 8 times for it (the PR says itself: not a measurement of time)"
CASES = {
    "small": dict(pictures=2000, faces=0, workflows=4, recipes=100, runs=6),
    "large": dict(pictures=100_000, faces=0, workflows=20, recipes=800, runs=10),
    "half_bin": dict(pictures=40_000, faces=0, workflows=20, recipes=800, bin=2, runs=8),  # the PR's second figure; the change leaves the Scrapheap out by its ids
    # The worst shape for the change: nearly everything is in the Scrapheap, so almost no row was read before, and now the whole list of ids is built.
    "all_bin": dict(pictures=100_000, faces=0, workflows=20, recipes=800, bin=50, runs=8),
    # As many recipes as pictures: every picture is its own group.
    "own_recipe": dict(pictures=100_000, faces=0, workflows=4, recipes=100, unfiled=1, runs=8),
}
T, G = dict(role="claim", unit="ms", need=1.2, floor=30), dict(role="guard", unit="ms", floor=30)
METRICS = {
    "mib": dict(role="claim", unit="MiB", need=4, floor=2),  # read from the database file by one count
    "tab_cold": T, "tab": T,  # all requests of the tab together: right after the start, and again
    "one_list": T, "sets": G, "workflows": G, "removal": G, "facts": G,
    "one_list_all_bin": G, "tab_all_bin": G,
}


def seed(db, rng, case):
    b = case.get("bin")
    if b: db.execute(f"UPDATE picture SET deleted=1, deleted_at=imported_at WHERE id % {b} " + ("= 0" if b == 2 else "!= 0"))


def prepare(ctx):
    k = ctx.case; fill(ctx, k["workflows"], k["recipes"], 0, spread=not k.get("unfiled"))


def run(ctx):
    from concurrent.futures import ThreadPoolExecutor
    out, a, all_bin = {}, ctx.api, ctx.case.get("bin") == 50; n = 5
    paths = [*lists(a), a + "/models/workflow-sets", a + "/models/base-models"]
    with ctx.serve() as s, ThreadPoolExecutor(8) as pool:
        c = ctx.login(s)
        tab = lambda: list(pool.map(lambda p: ok(c.get(p)), paths))
        cold, answers = ctx.once(tab)
        if not all_bin: out["tab_cold"] = cold
        out["tab_all_bin" if all_bin else "tab"] = ctx.time(tab, n)
        one = lambda: ok(c.get(lists(a)[0])); out["one_list_all_bin" if all_bin else "one_list"] = ctx.time(one, n)
        for name, path in (("sets", "/models/workflow-sets"), ("workflows", "/workflows")): out[name] = ctx.time(lambda: ok(c.get(a + path)), n)
        page = ok(c.get(a + "/workflows"))
        plan = lambda: removal(c, a, ok(c.get(a + "/model-folders"))["folders"][-1]["id"]); gone = plan(); out["removal"] = ctx.time(plan, n)
        lora = next(x for x in answers[0]["adapters"] if x["filename"] == "lora_001.safetensors")["sha256"]
        fact = ok(c.get(f"{a}/adapters/{lora}")); out["facts"] = ctx.time(lambda: ok(c.get(f"{a}/adapters/{lora}")), n)
    # One count through a new database connection, as the PR measured it.
    from sqlmodel import Session, create_engine
    from pixlstash.services.workflow_library_service import recipe_picture_counts
    def read(): return int(next(l.split()[1] for l in open("/proc/self/io") if l.startswith("rchar"))) / 2**20
    with Session(create_engine("sqlite:///" + ctx.vault_file())) as x: before = read(); counts = recipe_picture_counts(x); mib = read() - before
    if not all_bin: out["mib"] = mib
    out["_check"] = dict(tab=[same(x) for x in answers], workflows=same(page), plan=same(gone), fact=same(fact), pictures=gone["pictures"], counts=h(counts), made=sum(counts.values()))
    return out
