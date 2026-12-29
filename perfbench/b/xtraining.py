"""The list of training runs parses its config files with the C parser, and the Train dialog reads tag texts and no tag objects."""
import json, os, threading, time
from _b import digest, put, server
CLAIM = "The Training page lists its runs at least twice as fast while a run trains, and the Train dialog opens faster for a large set"
CASES = {
    "small": dict(pictures=2000, tags=12, pairs=2, sets=0, members=50, folders=5, runs=6),
    "usual": dict(pictures=20_000, tags=12, pairs=2, sets=0, members=500, folders=60, runs=6),
    "large": dict(pictures=20_000, tags=12, pairs=2, sets=0, members=1700, folders=60, runs=10),
    # Added 2026-12-28 for the rule that nothing may get slower: the shape where each part has the least to gain, and a library of 100,000.
    # Handful: one run whose config is one short line, and a set of 5 pictures, beside a set with no picture at all.
    "handful": dict(pictures=2000, tags=12, pairs=2, sets=0, members=5, folders=1, tiny=True, runs=12),
    "huge": dict(pictures=100_000, tags=12, pairs=2, sets=0, members=1700, folders=60, runs=6),
}


def C(need, floor, unit="ms"): return dict(role="claim", unit=unit, need=need, floor=floor)
def G(floor, unit="ms"): return dict(role="guard", unit=unit, floor=floor)


METRICS = {
    # GET /model-folders/{id}/runs, asked every 5 s while a run trains and the page is visible.
    "list_ms": C(2, 100), "list_cpu_ms": C(2, 100),
    # GET /training/dataset and GET /training/sample-prompts, asked when the Train dialog opens.
    "facts_ms": C(1.5, 200), "prompts_ms": C(1.5, 200), "facts_mid_ms": C(1.3, 40), "prompts_mid_ms": C(1.3, 40),
    # The smallest case: 5 runs, a set of 50 pictures.
    "list_few_ms": G(10), "facts_few_ms": G(10), "prompts_few_ms": G(10),
    # The other half of the poll, the page of one run (every 2 s), and another client's small request while the list is asked.
    "jobs_ms": G(10), "live_ms": G(5), "wait_ms": G(30),
    # The case "handful".
    "list_one_ms": G(1), "facts_five_ms": G(1), "prompts_five_ms": G(1), "facts_none_ms": G(1), "prompts_none_ms": G(1),
}
TINY = "config: {process: [{network: {linear: 8}}]}\n"
STEPS, PROMPTS = (250, 500, 750, 1000, 1250, 1500), 8
OLD, DAY = 1_700_000_000, "2024-01-01T08:00:00+00:00"
MODELS = ("Tongyi-MAI/Z-Image-Turbo", "black-forest-labs/FLUX.1-dev", "stabilityai/stable-diffusion-xl-base-1.0")
SCENE = ("photo of ohwx smiling, outdoors in soft daylight", "ohwx reading a newspaper in an armchair, warm lamp light", "ohwx: a portrait, \"studio\" light & grey wall",
         "an elderly man at a café table, holding a cup", "ohwx walking along a beach at sunset, wide shot, wind in the hair, film grain", "a young woman on a snowy mountain trail in winter",
         "ohwx cooking in a bright kitchen, seen from the side", "two friends laughing at a table")


def config(k):
    """A run's config as ai-toolkit saves it: the job that PixlStash renders from its own template, with a recipe's settings and 8 prompts."""
    return {"job": "extension", "meta": {"name": f"run_{k:02}", "version": "1.0"}, "config": {"name": f"run_{k:02}", "process": [{
        "type": "diffusion_trainer", "device": "cuda", "performance_log_every": 10, "sqlite_db_path": "/home/me/pictures/training/aitk_db.db", "training_folder": "/home/me/ai-toolkit/output", "trigger_word": "ohwx",
        "datasets": [{"cache_latents_to_disk": False, "caption_dropout_rate": .05, "caption_ext": "txt", "controls": [], "default_caption": "", "flip_x": False, "flip_y": False, "folder_path": f"/home/me/ai-toolkit/datasets/run_{k:02}",
                      "is_reg": False, "mask_min_value": .1, "mask_path": None, "network_weight": 1, "num_frames": 1, "num_repeats": 1, "resolution": [512, 768, 1024], "shrink_video_to_frames": True}],
        "logging": {"log_every": 1, "use_ui_logger": True},
        "model": {"arch": "zimage", "compile": False, "layer_offloading": False, "low_vram": True, "model_kwargs": {}, "name_or_path": MODELS[k % 3], "qtype": "qfloat8", "qtype_te": "qfloat8", "quantize": True, "quantize_te": True},
        "network": {"conv": 16, "conv_alpha": 16, "linear": 8 * (1 + k % 4), "linear_alpha": 8 * (1 + k % 4), "lokr_factor": -1, "lokr_full_rank": True, "type": "lora"},
        "sample": {"fps": 1, "guidance_scale": 1, "height": 1024, "neg": "", "num_frames": 1, "sample_every": 250, "sample_steps": 8, "sampler": "flowmatch", "samples": [{"prompt": f"{s}, take {k}"} for s in SCENE], "seed": 42, "walk_seed": False, "width": 1024},
        "save": {"dtype": "bf16", "max_step_saves_to_keep": 4, "push_to_hub": False, "save_every": 250, "save_format": "diffusers"},
        "train": {"batch_size": 1, "bypass_guidance_embedding": True, "content_or_style": "balanced", "diff_output_preservation": False, "diff_output_preservation_class": "person", "diff_output_preservation_multiplier": 1.0,
                  "disable_sampling": False, "dtype": "bf16", "ema_config": {"ema_decay": .99, "use_ema": False}, "force_first_sample": False, "gradient_accumulation": 1, "gradient_checkpointing": True, "loss_type": "mse",
                  "lr": 1e-4 if k % 2 else 5e-05, "noise_scheduler": "flowmatch", "optimizer": "adamw8bit", "optimizer_params": {"weight_decay": 1e-4}, "skip_first_sample": False, "steps": STEPS[-1], "switch_boundary_every": 1,
                  "timestep_type": "weighted", "train_text_encoder": False, "train_unet": True, "unload_text_encoder": False}}]}}


def folder(db):
    return os.path.join(os.path.dirname(next(r[2] for r in db.execute("PRAGMA database_list") if r[1] == "main")), "ai-toolkit-output")


def touch(path, data=b""):
    with open(path, "wb") as h: h.write(data)


def seed(db, rng, case):
    """One set with its files on disk, person 1 on a third of it, and the output folder of the trainer.

    One picture in twelve of the set has no tag, one in ten only a mark of the tagger, and one in ten has no description.
    "living" and "room" are side by side in some pictures: the prompts look for such words in the joined tags, so their order counts.
    """
    import yaml
    n, m = case["pictures"], case["members"]; root = os.path.dirname(folder(db)); files = os.path.join(root, "images") if os.path.isdir(os.path.join(root, "images")) else root
    put(db, "pictureset", ("id", "name", "locked"), [(1, "To train", 0)]); ids = [1 + i * (n // m) for i in range(m)]
    put(db, "picturesetmember", ("set_id", "picture_id"), [(1, p) for p in ids])
    for p in ids: touch(os.path.join(files, f"bench_{p:07}.jpg"))
    db.executemany("DELETE FROM tag WHERE picture_id=?", [(p,) for i, p in enumerate(ids) if i % 12 == 5 or i % 10 == 3])
    put(db, "tag", ("picture_id", "tag"), [(p, "__tagger_done") for i, p in enumerate(ids) if i % 10 == 3] + [(p, t) for i, p in enumerate(ids) if i % 7 == 0 for t in ("room", "living", "a man", "blue_eyes", "left, right")])
    db.executemany("UPDATE picture SET description=NULL WHERE id=?", [(p,) for i, p in enumerate(ids) if i % 10 == 7])
    if case.get("tiny"): put(db, "pictureset", ("id", "name", "locked"), [(2, "Empty", 0)])
    put(db, "character", ("id", "name"), [(1, "Person 1"), (2, "Person 2")])
    db.executemany("UPDATE face SET character_id=? WHERE picture_id=?", [(1 + i % 2, p) for i, p in enumerate(ids) if i % 3 != 2])
    out = folder(db)
    for k in range(case["folders"]):
        name, d = f"run_{k:02}", os.path.join(out, f"run_{k:02}"); os.makedirs(os.path.join(d, "samples"))
        for s in STEPS: touch(os.path.join(d, f"{name}_{s:09}.safetensors"))
        touch(os.path.join(d, name + ".safetensors"))
        for s in (0, *STEPS):
            for i in range(PROMPTS): touch(os.path.join(d, "samples", f"17123456{s:05}__{s:09}_{i}.jpg"))
        text = TINY if case.get("tiny") else yaml.dump(config(k))
        # Files that a trainer or its owner can leave behind: another layout of the prompts, no file, and an empty one.
        if k == 1: text = "job: extension\nconfig:\n  process:\n  - model: {name_or_path: some/model}\n    network: {linear: 16}\n    train: {steps: 2000, lr: 1e-4}\n    sample: {prompts: [ohwx on a beach, a café]}\n    trigger_word: [ohwx, person]\n"
        if k == 2: continue
        touch(os.path.join(d, "config.yaml"), b"" if k == 3 else text.encode())


def prepare(ctx):
    """The folder on the shelf, and one finished run in the hub for each folder on disk. Status "error" is an end that no start takes up again."""
    with server(ctx) as (srv, _), srv.vault.hub.transaction() as conn:
        import sqlite3
        with sqlite3.connect(f"file:{ctx.vault_file()}?mode=ro", uri=True) as db: out = folder(db)
        assert os.path.isdir(out), out
        for d, _, names in os.walk(out):  # the harness copies files without their dates, and the list shows the date of a run
            for f in names: os.utime(os.path.join(d, f), (OLD, OLD))
        conn.execute("INSERT INTO model_folder(id, path, kind, movable, created_at) VALUES(9, ?, 'source', 'root_only', ?)", (out, DAY))
        curve = json.dumps([{"step": s, "loss": round(.5 / (1 + s / 100), 5)} for s in range(0, STEPS[-1], 10)])
        for k in range(ctx.case["folders"]):
            conn.execute("""INSERT INTO training_run(id, uuid, library_uuid, name, status, set_id, base_model, trigger_word, preset, rendered_config, training_folder, step, total_steps, loss_curve, error, created_at, started_at, completed_at, trainer)
                VALUES(?, ?, ?, ?, 'error', 1, ?, 'ohwx', 'zimage-turbo', ?, ?, ?, ?, ?, 'stopped', ?, ?, ?, 'ai-toolkit')""",
                (k + 1, uuid(k), srv.vault.library_uuid, f"run_{k:02}", MODELS[k % 3], json.dumps(config(k)), out, STEPS[-1], STEPS[-1], curve, DAY, DAY, DAY))


def uuid(k): return f"00000000-0000-4000-8000-{k:012}"


def run(ctx):
    out, check = {}, {}; few, mid, tiny = ctx.case["folders"] < 60, ctx.case["members"] == 500, ctx.case.get("tiny")
    names = {"list": "list_one_ms" if tiny else "list_few_ms" if few else "list_ms", **{k: k + ("_five_ms" if tiny else "_few_ms" if few else "_mid_ms" if mid else "_ms") for k in ("facts", "prompts")}}
    paths = {"list": "/model-folders/9/runs", "jobs": "/training/jobs", "live": "/training/jobs/1/live", "facts": "/training/dataset?set_id=1", "prompts": "/training/sample-prompts?set_id=1&subject=thing"}
    if tiny: paths |= {"facts_none": "/training/dataset?set_id=2", "prompts_none": "/training/sample-prompts?set_id=2&subject=thing"}
    with server(ctx) as (srv, client):
        def get(path):
            r = client.get(ctx.api + path); assert r.status_code == 200, (path, r.status_code, r.text[:500]); return r
        for k, p in paths.items(): check[k] = digest(get(p).text)
        ctx.notes["bytes"] = {k: len(get(p).content) for k, p in paths.items()}
        for k in ("person", "style"): check["prompts_" + k] = digest(get(f"/training/sample-prompts?set_id=1&subject={k}&trigger_word=ohwx").text)
        for k in ("dataset", "sample-prompts"): check["person_" + k] = digest(get(f"/training/{k}?character_id=1").text)
        runs = get(paths["list"]).json()["runs"]; assert len(runs) == ctx.case["folders"] and runs[0]["rank"] == 8 and len(runs[0]["sample_prompts"]) == (0 if tiny else PROMPTS), runs[0]
        facts = get(paths["facts"]).json(); assert facts["count"] == ctx.case["members"] and facts["untagged"] > 0, facts; ctx.notes["facts"] = {k: v for k, v in facts.items() if not isinstance(v, list)}
        for k, p in paths.items(): out[names.get(k, k + "_ms")] = ctx.time(lambda: get(p), n=40 if tiny else 7 if k in ("list", "facts", "prompts") else 15, warm=2)
        if not few:
            ctx.tidy(); t = time.process_time()
            for _ in range(5): get(paths["list"])
            out["list_cpu_ms"] = (time.process_time() - t) / 5 * 1e3
    with ctx.serve() as s:
        owner = ctx.login(s); assert digest(owner.get(ctx.api + paths["list"]).text) == check["list"]
        with ctx.loop_probe(s) as w:
            for _ in range(8): assert owner.get(ctx.api + paths["list"]).status_code == 200
        out["wait_ms"] = w.longest; ctx.notes["waits"] = [len(w.waits), round(sum(w.waits) / len(w.waits), 1)]
    return {**out, "_check": check}
