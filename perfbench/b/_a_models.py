"""A hub with recipes, workflows and models on the shelf; the pictures of the library were made with those recipes.

The graphs are filed by the product's own code (record_api_graph), because the workflow a recipe belongs to is worked out from its graph.
"""
import hashlib, os
from _a import DAY, h, ok, without

KINDS = ("adapter", None, "unknown", "engine", "vae", "text_encoder", "controlnet", "upscaler")  # the 8 lists that the Models tab asks for; None = /checkpoints
FOLDER = "bench_models"


def lists(api): return [api + ("/checkpoints" if k is None else "/adapters" if k == "adapter" else f"/adapters?file_kind={k}") for k in KINDS]


def graph(shape, checkpoint, steps, lora):
    """A text to image graph of about 20 nodes. *shape* (0-255) gives another chain of nodes, so another workflow."""
    g, n = {}, [0]
    def node(kind, links=(), **values): n[0] += 1; g[str(n[0])] = dict(class_type=kind, inputs={**{k: [str(a), s] for k, a, s in links}, **values}); return n[0]
    ck, vae, clip = node("CheckpointLoaderSimple", ckpt_name=checkpoint), node("VAELoader", vae_name="shared_vae.safetensors"), node("CLIPLoader", clip_name="shared_clip.safetensors", type="sdxl")
    model = node("LoraLoaderModelOnly", [("model", ck, 0)], lora_name=lora, strength_model=.8)
    pos, neg = (node("CLIPTextEncode", [("clip", clip, 0)], text=t) for t in ("a lighthouse at dusk", "blurry, low quality"))
    latent = node("EmptyLatentImage", width=1024, height=1024, batch_size=1)
    for bit in range(8):
        latent = node("KSampler", [("model", model, 0), ("positive", pos, 0), ("negative", neg, 0), ("latent_image", latent, 0)], seed=1, steps=steps, cfg=5.0, sampler_name="euler", scheduler="normal", denoise=1.0) if shape >> bit & 1 \
            else node("LatentFlip", [("samples", latent, 0)], flip_method="x-axis: vertically")
    latent = node("KSampler", [("model", model, 0), ("positive", pos, 0), ("negative", neg, 0), ("latent_image", latent, 0)], seed=1, steps=steps, cfg=6.0, sampler_name="euler", scheduler="normal", denoise=.5)
    image = node("VAEDecode", [("samples", latent, 0), ("vae", vae, 0)])
    node("SaveImage", [("images", image, 0)], filename_prefix="bench"); return g


def shelf(hub, folder, adapters=40, checkpoints=10):
    """Models on the shelf, each with a (one byte) file in one folder."""
    rows = [("adapter", f"lora_{i:03}") for i in range(adapters)] + [("checkpoint", f"here_{i:03}") for i in range(checkpoints)] + [("vae", "shared_vae"), ("text_encoder", "shared_clip"), ("controlnet", "depth"), ("upscaler", "x4")]
    os.makedirs(os.path.join(folder, "here"), exist_ok=True)
    with hub.transaction() as c:
        fid = c.execute("INSERT INTO model_folder(path, kind, movable, created_at) VALUES(?, 'user', 'per_item', ?)", (folder, DAY)).lastrowid
        for kind, name in rows:
            f = f"here/{name}.safetensors"; p = os.path.join(folder, f); open(p, "wb").write(b"x"); os.utime(p, (1_717_200_000,) * 2)  # the scan at the start reads no file whose size and time are the known ones
            mid = c.execute("INSERT INTO model(file_kind, kind, sha256, display_name, filename, base_model, base_model_canonical, base_model_source, weights_id, provenance, file_size, created_at) VALUES(?, ?, ?, ?, ?, 'SDXL', 'SDXL 1.0', 'user', ?, 'external', 1, ?)",
                            (kind, "lora" if kind == "adapter" else None, hashlib.sha256(f.encode()).hexdigest(), name, name + ".safetensors", "w_" + name, DAY)).lastrowid
            c.execute("INSERT INTO model_file(model_id, model_folder_id, relpath, state, seen_at, file_mtime) VALUES(?, ?, ?, 'present', ?, ?)", (mid, fid, f, DAY, os.stat(p).st_mtime_ns))
    return fid


def fill(ctx, workflows, recipes, missing, one_each=False, spread=True):
    """*recipes* recipes over *workflows* workflows. *missing* checkpoints are gone from the shelf: all of them were used in the first workflow, or (one_each) one in each workflow.
    The base model is part of a file's name ("sdxl"): recipes with a missing checkpoint that nothing identifies are each a workflow of their own.

    Then (spread) the pictures that were made with ComfyUI are spread over the recipes.
    """
    from sqlalchemy import text
    from pixlstash.hub.workflows import record_api_graph
    with ctx.server() as (srv, c):
        shelf(srv.hub, os.path.join(ctx.lib, FOLDER)); each, keys = recipes // workflows, []
        for i in range(recipes):
            w, r = i // each, i % each  # the steps are no part of a recipe: checkpoint and LoRA together make each one different
            gone = f"sdxl_gone_{w:03}" if one_each else f"sdxl_gone_{r % missing:03}" if missing and w == 0 else None
            name = gone if gone and (not one_each or w < missing) else f"here_{r % 10:03}"
            keys.append(record_api_graph(srv.hub, graph(w, name + ".safetensors", 10 + r, f"lora_{(r + r // 40) % 40:03}.safetensors"), srv.vault.library_uuid))
        assert len({k.structural_hash for k in keys}) == recipes and len({k.topology_hash for k in keys}) == workflows
        if not spread: return
        def go(session):
            session.exec(text("CREATE TEMP TABLE k(i INTEGER PRIMARY KEY, s TEXT, t TEXT)"))
            session.connection().execute(text("INSERT INTO k VALUES(:i, :s, :t)"), [dict(i=i, s=k.structural_hash, t=k.topology_hash) for i, k in enumerate(keys)])
            session.exec(text(f"UPDATE picture SET (workflow_structural_hash, workflow_topology_hash) = (SELECT s, t FROM k WHERE i = picture.id*7919 % {recipes}) WHERE workflow_structural_hash IS NOT NULL"))
            session.exec(text("DROP TABLE k")); session.commit()
        srv.vault.db.run_task(go)


def same(v): return h(without(v, "shelf", "fingerprint", "created_at", "changed_at"))  # a random id, a mark made with the folder's path, and when the bench filed the recipes


def folder_id(srv): return srv.hub.fetchone("SELECT id FROM model_folder WHERE path LIKE ?", ("%" + FOLDER,))["id"]


def removal(c, api, fid):
    """What the dialog asks before a folder with models is removed."""
    r = ok(c.post(f"{api}/model-folders/{fid}/dirs/remove", json=dict(path="here", dry_run=True))); return r
