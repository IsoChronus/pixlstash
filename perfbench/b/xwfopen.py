"""Workflows: opening one workflow while the library holds pictures of many."""
import json, sqlite3
from itertools import count
from unittest import mock
from _b import digest, extras, server
CLAIM = "opening one workflow no longer waits for the covers and model names of every other workflow"
# *sizes*: pictures of the largest workflow, then of the next ones (a falling row that ends at about a hundred, or at a
# dozen in the small and the worst shape), and *ones* workflows of one picture. "one" is the shape in which the change
# does worst: nine pictures in ten are of the workflow that is opened.
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, largest=200, second=180, middling=14, ones=5, runs=6),
    "large": dict(pictures=100_000, tags=10, embeddings=False, largest=10_000, second=8600, middling=129, ones=20, runs=10),
    "one": dict(pictures=100_000, tags=10, embeddings=False, largest=90_000, second=900, middling=129, ones=20, runs=6),
}


def C(need, floor): return dict(role="claim", unit="ms", need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "open_ms": C(1.5, 100), "open_one_ms": C(1.5, 100), "open_manual_ms": C(1.5, 100), "export_ms": C(1.5, 100),
    "open_big_ms": G(50), "grid_ms": G(50), "grid_all_ms": G(50), "open_ksteps": G(50, "ksteps"), "open_peak": G(20, "MiB"), "grid_peak": G(20, "MiB"),
}
DAY = "2024-01-01T08:00:00+00:00"


def sizes(case):
    """How many pictures each workflow has, the largest first."""
    return [case["largest"]] + [max(2, int(case["second"] * k ** -.9)) for k in range(1, case["middling"] + 1)] + [1] * case["ones"]


def recipes(w):
    """The number of model combinations of workflow *w*: 12 of the largest, one to four of the others."""
    return 12 if w == 0 else 1 + w % 4


def models(w, r): return f"sd_xl_base_1.0_v{(w + r) % 40}.safetensors", f"lora-{(3 * w + r) % 200}.safetensors"


def graph(w, r, i):
    """Workflow *w* has a node of its own, recipe *r* its checkpoint and LoRA, run *i* its steps."""
    ckpt, lora = models(w, r)
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "LoraLoader", "inputs": {"lora_name": lora, "strength_model": .8, "strength_clip": .8, "model": ["1", 0], "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "a person in a room", "clip": ["2", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1536, "batch_size": 1}},
        "5": {"class_type": f"BenchNode{w}", "inputs": {"conditioning": ["3", 0], "clip": ["2", 1]}},
        "6": {"class_type": "KSampler", "inputs": {"seed": 7, "steps": 20 + i, "cfg": 5.0, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0,
              "model": ["2", 0], "positive": ["5", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": "bench", "images": ["7", 0]}},
    }


def seed(db, rng, case):
    """Stacks, Scrapheap and dates. The workflows need the product's own hashes, so prepare() writes them."""
    extras(db, rng, case["pictures"], people=0)
    db.execute("""UPDATE picture SET workflow_topology_hash=NULL, workflow_structural_hash=NULL, workflow_instance_hash=NULL, workflow_hash_version=NULL,
        comfyui_models=NULL, comfyui_loras=NULL""")


def prepare(ctx):
    """File the workflows in the hub and give each picture one. The same rows, ids and dates in both arms."""
    from pixlstash.hub import workflow_versions
    from pixlstash.hub.workflow_cards import auto_workflow_id
    from pixlstash.hub.workflow_group_writes import create_manual_workflow, set_group_hidden
    from pixlstash.hub.workflows import record_api_graph
    many, n = sizes(ctx.case), ctx.case["pictures"]; assert sum(many) <= n, sum(many)
    with server(ctx) as (srv, owner):
        hub, lib = srv.hub, srv.vault.library_uuid
        keys = {(w, r, i): record_api_graph(hub, graph(w, r, i), lib) for w in range(len(many)) for r in range(recipes(w)) for i in range(3)}

        def auto(w):
            core = hub.fetchone("SELECT core_hash FROM workflow_topology_core WHERE topology_hash=?", (keys[w, 0, 0].topology_hash,))["core_hash"]
            families = hub.fetchone("SELECT families FROM workflow_variant_family WHERE structural_hash=?", (keys[w, 0, 0].structural_hash,))["families"]
            return auto_workflow_id(core, families)

        number = count(1)
        with mock.patch("uuid.uuid4", lambda: type("U", (), {"hex": f"{next(number):032x}"})()):
            manual = [create_manual_workflow(hub, name, graph(500 + k, 0, 0), "import") for k, name in enumerate(("Mine", "Empty"))]
        last = ctx.case["middling"]; saved_over, hidden = auto(2), auto(3)
        with hub.transaction() as conn: workflow_versions.append_version(conn, saved_over, graph(2, 0, 9), source="models", first=graph(2, 0, 0))
        set_group_hidden(hub, hidden, True, lib)
        sample = dict(largest=auto(0), second=auto(1), middle=auto(last), one=auto(last + 1), binned=auto(last + 2), manual=manual[0], empty=manual[1], saved_over=saved_over, hidden=hidden)
        with hub.transaction() as conn:  # the dates of the two arms are the same
            for (table,) in [tuple(r) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'workflow%'").fetchall()]:
                for col in [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]:
                    if col.endswith("_at"): conn.execute(f"UPDATE {table} SET {col}=? WHERE {col} IS NOT NULL", (DAY,))
    db = sqlite3.connect(ctx.vault_file()); db.execute("PRAGMA foreign_keys=ON")
    # Pictures of one workflow are spread over the whole library: 7919 is a prime that does not divide its size.
    ids = [1 + k * 7919 % n for k in range(sum(many))]; rows, at = [], 0
    for w, size in enumerate(many):
        for k in range(size):
            r, i = k % recipes(w), k // recipes(w) % 3; x = keys[w, r, i]; ckpt, lora = models(w, r)
            filed = manual[0] if w == 4 and k % 2 else saved_over if w == 5 and k % 3 == 0 else None
            rows.append((x.topology_hash, x.structural_hash, x.instance_hash, json.dumps([ckpt]), json.dumps([lora]), filed, ids[at])); at += 1
    db.executemany("UPDATE picture SET workflow_topology_hash=?, workflow_structural_hash=?, workflow_instance_hash=?, workflow_hash_version='v2', comfyui_models=?, comfyui_loras=?, run_workflow_id=? WHERE id=?", rows)
    db.execute("UPDATE picture SET deleted=1, deleted_at='2099-01-01 08:00:00.000000' WHERE workflow_structural_hash=?", (keys[last + 2, 0, 0].structural_hash,))
    db.commit(); db.execute("PRAGMA wal_checkpoint(TRUNCATE)"); db.close()
    json.dump(sample, open(f"{ctx.lib}/sample.json", "w"))


def run(ctx):
    out, check, sample = {}, {}, json.load(open(f"{ctx.lib}/sample.json"))
    with server(ctx) as (srv, c):
        def get(path): r = c.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:400]); return r.json()
        def opened(kind): return get(f"/workflows/{sample[kind]}")

        # Every answer once, which also warms each route up for the timed calls below.
        for kind in sample: check[kind] = digest(opened(kind))
        grid, everything, export = "/workflows", "/workflows?include_hidden=true&include_one_offs=true", f"/workflows/{sample['middle']}/export"
        listed = {"grid": get(grid), "everything": get(everything)}; check.update({k: digest(v) for k, v in listed.items()}, export=digest(get(export)))
        cards = {x["id"]: x for x in listed["everything"]["cards"]}; assert set(sample.values()) <= set(cards), set(sample.values()) - set(cards)
        found = {kind: cards[i]["picture_count"] for kind, i in sample.items()}; ctx.notes.update(pictures=found, workflows=len(cards))
        assert found["binned"] == found["empty"] == 0 < found["one"] <= found["manual"] and found["largest"] > .8 * ctx.case["largest"], found
        for name, kind in (("open_ms", "middle"), ("open_one_ms", "one"), ("open_manual_ms", "manual"), ("open_big_ms", "largest")):
            out[name] = ctx.time(lambda: opened(kind), n=3, warm=0)
        for name, path in (("export_ms", export), ("grid_ms", grid), ("grid_all_ms", everything)): out[name] = ctx.time(lambda: get(path), n=3, warm=0)
        with ctx.sql() as q: opened("middle")
        out["open_ksteps"] = q.steps; ctx.notes["statements"] = q.n
        with ctx.peak() as p: opened("middle")
        out["open_peak"] = p.mib
        with ctx.peak() as p: get(grid)
        out["grid_peak"] = p.mib
    return {**out, "_check": check}
