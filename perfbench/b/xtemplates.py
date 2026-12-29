"""Workflow sets: the list of ComfyUI templates, and a model taken out of a set, in a library of many pictures."""
import hashlib, json, sqlite3
from itertools import count
from unittest import mock
from _b import digest, extras, server
CLAIM = "the list of ComfyUI templates no longer reads the pictures of the library"
WRITES = True
# *largest* to *ones*: how many pictures each workflow has, see sizes(). *every*: the files of each such template are on the
# shelf. *unused*: LoRAs no picture and no template names. *n*: how often each request is timed; one request takes seconds in
# a large library, and the runs repeat it. "shelf" is the shape in which the change does worst: few pictures, many models,
# workflows and sets, so nearly all of the work is in the hub.
FEW = dict(checkpoints=6, loras=20, unused=0, every=40, shelf_sets=6, manual=3)
MANY = dict(checkpoints=40, loras=200, unused=2000, every=4, shelf_sets=40, manual=20)
CASES = {
    "small": dict(pictures=2000, tags=10, embeddings=False, largest=200, second=180, middling=14, ones=5, n=3, runs=6, **FEW),
    "shelf": dict(pictures=2000, tags=10, embeddings=False, largest=200, second=180, middling=150, ones=20, n=3, runs=6, **MANY),
    "few": dict(pictures=100_000, tags=10, embeddings=False, largest=40_000, second=20_000, middling=5, ones=5, n=1, runs=6, **FEW),
    "large": dict(pictures=100_000, tags=10, embeddings=False, largest=10_000, second=8600, middling=129, ones=20, n=1, runs=10, **MANY),
}


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    "templates_ms": C(3, 200), "templates_ksteps": C(10, 1000, "ksteps"), "remove_ms": C(1.4, 200),
    "sets_ms": G(50), "rename_ms": G(50), "add_ms": G(50), "first_ms": G(50), "first_sets_ms": G(100),
    "templates_peak": G(20, "MiB"), "sets_peak": G(20, "MiB"),
}
DAY = "2024-01-01T08:00:00+00:00"
KIND = {"checkpoints": "checkpoint", "diffusion_models": "checkpoint", "text_encoders": "text_encoder", "vae": "vae", "loras": "adapter"}
TEMPLATES, SETS = "/models/workflow-templates", "/models/workflow-sets"


def sizes(case):
    """How many pictures each workflow has, the largest first."""
    return [case["largest"]] + [max(2, int(case["second"] * k ** -.9)) for k in range(1, case["middling"] + 1)] + [1] * case["ones"]


def recipes(w):
    """The number of model combinations of workflow *w*: 12 of the largest, one to four of the others."""
    return 12 if w == 0 else 1 + w % 4


def ckpt(k): return f"sd_xl_base_1.0_v{k}.safetensors"
def lora(k): return f"lora-{k}.safetensors"
def sha(name): return hashlib.sha256(name.encode()).hexdigest()


def models(case, w, r):
    """The checkpoint and the LoRA of recipe *r*. Every tenth workflow loads a checkpoint that is not on the shelf."""
    return f"gone-{w}.safetensors" if w % 10 == 9 else ckpt((w + r) % case["checkpoints"]), lora((3 * w + r) % case["loras"])


def graph(w, names, i=0):
    """Workflow *w* has a node of its own, a recipe its checkpoint and LoRA, run *i* its steps."""
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": names[0]}},
        "2": {"class_type": "LoraLoader", "inputs": {"lora_name": names[1], "strength_model": .8, "strength_clip": .8, "model": ["1", 0], "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "a person in a room", "clip": ["2", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1536, "batch_size": 1}},
        "5": {"class_type": f"BenchNode{w}", "inputs": {"conditioning": ["3", 0], "clip": ["2", 1]}},
        "6": {"class_type": "KSampler", "inputs": {"seed": 7, "steps": 20 + i, "cfg": 5.0, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0,
              "model": ["2", 0], "positive": ["5", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["1", 2]}},
        "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": "bench", "images": ["7", 0]}},
    }


def split(model, encoder, vae):
    """The graph of a template that loads its model, its text encoder and its VAE from three files."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": model, "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": encoder, "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": "a person in a room", "clip": ["2", 0]}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": 1024, "height": 1024, "batch_size": 1}},
        "6": {"class_type": "KSampler", "inputs": {"seed": 7, "steps": 20, "cfg": 5.0, "sampler_name": "euler", "scheduler": "normal", "denoise": 1.0,
              "model": ["1", 0], "positive": ["4", 0], "negative": ["4", 0], "latent_image": ["5", 0]}},
        "7": {"class_type": "VAEDecode", "inputs": {"samples": ["6", 0], "vae": ["3", 0]}},
        "8": {"class_type": "SaveImage", "inputs": {"filename_prefix": "bench", "images": ["7", 0]}},
    }


def threes(templates):
    """Six templates of one model, one text encoder and one VAE each, no two with the same model in another quant."""
    from pixlstash.services.workflow_templates import quantless_name
    found = {}
    for t in templates:
        by = {f["directory"]: f["name"] for f in t["files"]}
        if len(t["files"]) == 3 and set(by) == {"diffusion_models", "text_encoders", "vae"}:
            found.setdefault(quantless_name(by["diffusion_models"].lower()), (t["name"], by["diffusion_models"], by["text_encoders"], by["vae"]))
    return list(found.values())[:6]


def shelve(hub, lib, case):
    """The shelf, the recipes, the ComfyUI runs, the manual workflows and the sets.

    Returns the keys of each picture's run, and what run() has to know: the templates a set must cover and must not cover,
    and a model that is in no set it changes.
    """
    from pixlstash.hub.workflow_group_writes import create_manual_workflow
    from pixlstash.hub.workflows import record_api_graph
    from pixlstash.services.model_workflow_sets import create_set
    from pixlstash.services.workflow_templates import load_templates
    templates = load_templates()["templates"]; six = threes(templates)
    kinds = {f["name"]: KIND.get(f["directory"], "unknown") for t in templates[::case["every"]] for f in t["files"]}
    for _, *names in six: kinds.update(zip(names, ("checkpoint", "text_encoder", "vae")))
    kinds.update({ckpt(k): "checkpoint" for k in range(case["checkpoints"])}); kinds.update({lora(k): "adapter" for k in range(case["loras"])})
    kinds.update({f"spare-{k}.safetensors": "adapter" for k in range(case["unused"])})
    ids = {}
    with hub.transaction() as conn:
        folder = conn.execute("INSERT INTO model_folder (path, kind, movable, created_at) VALUES ('/home/me/models', 'user', 'per_item', ?)", (DAY,)).lastrowid
        for k, (name, kind) in enumerate(kinds.items()):
            # The first template is complete, in no set and of today, whatever the day of the run: the list marks it new.
            ids[name] = conn.execute("INSERT INTO model (file_kind, kind, sha256, filename, file_size, arrived_at, provenance, created_at) VALUES (?,?,?,?,?,?,'external',?)",
                (kind, "lora" if kind == "adapter" else None, sha(name), name, 1000 + k, "2099-01-01T08:00:00+00:00" if name == six[0][1] else None, DAY)).lastrowid
            conn.execute("INSERT INTO model_file (model_id, model_folder_id, relpath, state) VALUES (?, ?, ?, 'present')", (ids[name], folder, name))
        for k in range(30): conn.executemany("INSERT INTO comfyui_history_model (prompt_id, model_id) VALUES (?, ?)", [(f"run{k}", ids[ckpt(k % case["checkpoints"])]), (f"run{k}", ids[lora(11 * k % case["loras"])])])
        conn.executemany("INSERT INTO comfyui_history_model (prompt_id, model_id) VALUES ('six', ?)", [(ids[name],) for name in six[5][1:]])
    keys = {(w, r, i): record_api_graph(hub, graph(w, models(case, w, r), i), lib) for w in range(len(sizes(case))) for r in range(recipes(w)) for i in range(3)}
    for _, *names in six[3:5]: record_api_graph(hub, split(*names), "another-library")  # recipes without a picture here
    number = count(1)
    with mock.patch("uuid.uuid4", lambda: type("U", (), {"hex": f"{next(number):032x}"})()):
        for k in range(case["manual"]): create_manual_workflow(hub, f"Mine {k}", graph(5000 + k, models(case, k, 0)), "import")

    def member(name): return {"model_id": ids[name]}
    for k in range(case["shelf_sets"]): create_set(hub, f"Set {k}", [member(ckpt(k % case["checkpoints"]))] + ([member(lora(7 * k % case["loras"]))] if k % 3 == 1 else []))
    create_set(hub, "Made from a template", [member(six[1][1])], template=six[1][0])
    create_set(hub, None, [member(name) for name in six[2][1:]])
    create_set(hub, "Filled by a recipe", [member(six[3][1])])
    create_set(hub, "Filled by a recipe, VAE removed", [member(six[4][1])], declined=[sha(six[4][3])])
    create_set(hub, "Filled by a ComfyUI run", [member(six[5][1])])
    create_set(hub, "Empty", [])
    with hub.transaction() as conn:  # the dates of the two arms are the same
        for (table,) in [tuple(r) for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE '%workflow%'").fetchall()]:
            for col in [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]:
                if col.endswith("_at"): conn.execute(f"UPDATE {table} SET {col}=? WHERE {col} IS NOT NULL", (DAY,))
    return keys, dict(covered=[t[0] for t in (six[1], six[2], six[3], six[5])], open=[six[0][0], six[4][0]], new=six[0][0], spare=dict(id=ids[six[0][3]], sha256=sha(six[0][3])))


def seed(db, rng, case):
    """Stacks, Scrapheap and dates. The workflows need the product's own hashes, so prepare() writes them."""
    extras(db, rng, case["pictures"], people=0)
    db.execute("""UPDATE picture SET workflow_topology_hash=NULL, workflow_structural_hash=NULL, workflow_instance_hash=NULL, workflow_hash_version=NULL,
        comfyui_models=NULL, comfyui_loras=NULL""")


def prepare(ctx):
    """Fill the hub and give each picture a workflow. The same rows, ids and dates in both arms."""
    many, n = sizes(ctx.case), ctx.case["pictures"]; assert sum(many) <= n, sum(many)
    with server(ctx) as (srv, _): keys, sample = shelve(srv.hub, srv.vault.library_uuid, ctx.case)
    db = sqlite3.connect(ctx.vault_file()); db.execute("PRAGMA foreign_keys=ON")
    # Pictures of one workflow are spread over the whole library: 7919 is a prime that does not divide its size.
    ids = [1 + k * 7919 % n for k in range(sum(many))]; rows, at = [], 0
    for w, size in enumerate(many):
        for k in range(size):
            r, i = k % recipes(w), k // recipes(w) % 3; x = keys[w, r, i]; names = models(ctx.case, w, r)
            rows.append((x.topology_hash, x.structural_hash, x.instance_hash, json.dumps(names[:1]), json.dumps(names[1:]), ids[at])); at += 1
    db.executemany("UPDATE picture SET workflow_topology_hash=?, workflow_structural_hash=?, workflow_instance_hash=?, workflow_hash_version='v2', comfyui_models=?, comfyui_loras=? WHERE id=?", rows)
    db.commit(); db.execute("PRAGMA wal_checkpoint(TRUNCATE)"); db.close()
    json.dump(sample, open(f"{ctx.lib}/sample.json", "w"))


def undated(v):
    """An answer without the time of its last change, which is the time of the run."""
    return json.loads(json.dumps(v), object_hook=lambda d: {k: x for k, x in d.items() if k != "updated_at"})


def covers(listed):
    """The templates a set covers, the others, and the new ones, by name."""
    variants = [v for row in listed["rows"] for v in row["variants"]]
    return {v["name"] for v in variants if v["covered_by"]}, {v["name"] for v in variants if not v["covered_by"]}, {v["name"] for v in variants if v["new"]}


def run(ctx):
    out, check, n = {}, {}, ctx.case["n"]; sample = json.load(open(f"{ctx.lib}/sample.json"))
    with server(ctx) as (srv, c):
        def ask(method, path, body=None): r = c.request(method, ctx.api + path, json=body); assert r.status_code == 200, (path, r.status_code, r.text[:400]); return r.json()
        def listed(): return ask("GET", TEMPLATES)
        def shelf(): return ask("GET", SETS)

        # The first of each after a start, in the order in which the picker and the Workflows shelf would ask for them.
        out["first_ms"], first = ctx.once(listed); out["first_sets_ms"], sets = ctx.once(shelf)
        check.update(first=digest(first), first_sets=digest(sets))
        covered, uncovered, new = covers(first)
        assert set(sample["covered"]) <= covered and set(sample["open"]) <= uncovered and sample["new"] in new, (sample, sorted(covered), sorted(new))
        out["templates_ms"] = ctx.time(listed, n=n, warm=0); out["sets_ms"] = ctx.time(shelf, n=n, warm=0)

        # Each change once in each of *n* sets: a new name, a model added, then that model and one the pictures brought taken out.
        by_name = {s["name"]: s for s in sets["hand_made"]}; changed = [by_name[f"Set {3 * k % ctx.case['shelf_sets'] if k < 2 else 2}"] for k in range(n)]
        brought = {s["id"]: next(m["sha256"] for m in s["members"] if m["origin"] == "pictures" and not m["stored"] and m["slot"] == "lora") for s in changed}
        assert len(brought) == n and all(s["picture_count"] for s in changed), changed

        def each(name, method, path, body):
            times, answers = zip(*[ctx.once(lambda: ask(method, f"{SETS}/{s['id']}{path}", body(s))) for s in changed])
            out[name], check[name] = sorted(times)[n // 2], digest(undated(answers)); return answers
        each("rename_ms", "PATCH", "", lambda s: {"name": f"{s['name']}, renamed"})
        each("add_ms", "POST", "/members", lambda s: {"members": [{"model_id": sample["spare"]["id"]}]})
        for s, a in zip(changed, each("remove_ms", "POST", "/members/remove", lambda s: {"sha256": [brought[s["id"]], sample["spare"]["sha256"]]})):
            assert brought[s["id"]] in a["set"]["declined"] and [m["sha256"] for m in a["removed"]] == [sample["spare"]["sha256"]], a

        with ctx.peak() as p, ctx.sql() as q: last = listed()
        out.update(templates_peak=p.mib, templates_ksteps=q.steps); ctx.notes["statements"] = q.n
        with ctx.peak() as p: sets = shelf()
        out["sets_peak"] = p.mib; check.update(last=digest(last), last_sets=digest(undated(sets)))
        ctx.notes.update(covered=len(covered), uncovered=len(uncovered), combinations=len(sets["combinations"]), hand_made=len(sets["hand_made"]))
    return {**out, "_check": check}
