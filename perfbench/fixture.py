"""One generated library per size. Every value comes from a fixed seed; no real data."""
import json, os, shutil, sqlite3, subprocess, sys, time
import numpy as np

SEED = 20261226


def build(dst, live, develop, pictures, tags=20, preds=0, pairs=0, faces=1, sets=40, projects=5, embeddings=True, hashes=False, seed=None):
    """Make *dst*. It is built in *live*, where every run happens, because the hub stores absolute paths.

    *seed(db, rng)* adds what one bench needs on top.
    """
    if os.path.exists(f"{dst}/ok"):
        return
    t0 = time.monotonic()
    final, dst = dst, live
    shutil.rmtree(final, ignore_errors=True); shutil.rmtree(dst, ignore_errors=True)
    os.makedirs(f"{dst}/lib")
    # An empty library made by develop itself, with its owner account.
    here = os.path.dirname(os.path.abspath(__file__))
    subprocess.run([sys.executable, f"{here}/one.py", "--empty", develop, f"{dst}/lib"], check=True)
    rng = np.random.default_rng(SEED)
    vault = next(os.path.join(d, "vault.db") for d, _, f in os.walk(f"{dst}/lib") if "vault.db" in f)
    db = sqlite3.connect(vault)
    db.execute("PRAGMA foreign_keys=ON"); db.execute("PRAGMA synchronous=OFF"); db.execute("PRAGMA cache_size=-1000000")
    words = np.array(["".join(rng.choice(list("abcdefghijklmnoprstuvwy"), rng.integers(3, 10))) for _ in range(6000)])
    zipf = 1 / np.arange(1, 6001) ** .9; zipf /= zipf.sum()
    vocab = [f"{words[i]} {words[i + 1]}" for i in range(0, 4000, 2)]
    tz = 1 / np.arange(1, 2001) ** .8; tz /= tz.sum()

    def text(n): return " ".join(rng.choice(words, n, p=zipf))
    def unit(n, d):
        x = rng.standard_normal((n, d), dtype=np.float32); return x / np.linalg.norm(x, axis=1, keepdims=True)
    def hexs(n, w): return [rng.bytes(w).hex() for _ in range(n)]
    def day(k): return np.datetime_as_string(np.datetime64("2024-01-01T08:00:00") + np.timedelta64(int(k) * 311, "s")).replace("T", " ") + ".000000"
    def put(table, cols, rows): db.executemany(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", rows)

    put("project", ("id", "name", "created_at"), [(i, f"Project {i}", day(i)) for i in range(1, projects + 1)])
    put("pictureset", ("id", "name", "locked"), [(i, f"Set {i}", 0) for i in range(1, sets + 1)])
    for st in range(1, pictures + 1, 1000):
        ids = list(range(st, min(st + 1000, pictures + 1))); n = len(ids)
        te, ie, ff = (unit(n, 384), unit(n, 512), unit(n, 512)) if embeddings else (None,) * 3
        lp, f = rng.random((n, 11), dtype=np.float32), rng.random((n, 16))
        ph, px, fs, wf = hexs(n, 8), hexs(n, 32), hexs(n, 32), hexs(n, 32)
        has = f[:, 0] < .7
        put("picture", ("id", "file_path", "description", "format", "width", "height", "size_bytes", "size_bin_index", "created_at", "imported_at",
            "text_embedding", "image_embedding", "likeness_parameters", "perceptual_hash", "thumbnail_width", "thumbnail_height", "score", "aesthetic_score",
            "smart_score", "text_score", "prompt_match", "pixel_sha", "full_sha", "drawn_faces_checked", "deleted", "original_file_name", "comfyui_positive_prompt",
            "comfyui_models", "comfyui_loras", "workflow_topology_hash", "workflow_structural_hash", "workflow_instance_hash", "workflow_hash_version",
            "tag_uncertainty", "anomaly_tag_uncertainty", "ocr_text", "colour_shares"),
            [(p, f"bench_{p:07}.jpg", text(60), "jpg", 1024, 1536, int(4e5 + 2e6 * f[k, 1]), int(p % 40), day(p), day(p + 900),
              te[k].tobytes() if embeddings else None, ie[k].tobytes() if embeddings else None,
              lp[k].tobytes(), ph[k], 341, 512, int(f[k, 2] * 5) + 1 if f[k, 3] < .3 else None, 4 + 3 * f[k, 4], f[k, 5], f[k, 6], f[k, 7], px[k], fs[k], 1, 0,
              f"img_{p:07}.jpg", text(80) if has[k] else None, '["model-a.safetensors"]' if has[k] else None, '["lora-a.safetensors"]' if has[k] else None,
              wf[k] if has[k] else None, wf[k] if has[k] else None, wf[k] if has[k] else None, "1", f[k, 8], f[k, 9], "", json.dumps([round(float(x), 3) for x in f[k, :11]]))
             for k, p in enumerate(ids)])
        put("quality", ("picture_id", "sharpness", "edge_density", "contrast", "brightness", "noise_level", "colorfulness", "luminance_entropy", "dominant_hue"),
            [(p, *map(float, f[k, 1:9])) for k, p in enumerate(ids)])
        if faces and embeddings:
            put("face", ("picture_id", "frame_index", "face_index", "bbox", "features", "model_pack"),
                [(p, 0, q, f"[{100 + p % 200}, 120, {400 + p % 200}, 520]", ff[k].tobytes(), "buffalo_l") for k, p in enumerate(ids) for q in range(faces)])
        w = max(tags, preds)
        if w:
            tg = [rng.choice(2000, w, replace=False, p=tz) for _ in ids]
            put("tag", ("picture_id", "tag"), [(p, vocab[j]) for k, p in enumerate(ids) for j in tg[k][:tags]])
            if preds:
                cf = rng.random((n, preds))
                put("tag_prediction", ("picture_id", "tag", "confidence", "model_version", "status", "predicted_at", "label_state"),
                    [(p, vocab[j], float(cf[k, q]), "tagger-v1", "CONFIRMED" if q < tags else "PENDING", day(p + 950), "UNKNOWN") for k, p in enumerate(ids) for q, j in enumerate(tg[k][:preds])])
        if sets: put("picturesetmember", ("set_id", "picture_id"), [(1 + p % sets, p) for p in ids if p % 3 == 0])
        if projects: put("pictureprojectmember", ("picture_id", "project_id"), [(p, 1 + p % projects) for p in ids if p % 4 == 0])
        if pairs and st > 1:
            lo = rng.integers(1, st, (n, pairs)); lk = .82 + .18 * rng.random((n, pairs))
            put("picturelikeness", ("picture_id_a", "picture_id_b", "likeness", "metric"),
                [(int(x), p, float(lk[k, q]), "clip") for k, p in enumerate(ids) for q, x in enumerate(sorted(set(lo[k].tolist())))])
        db.commit()
    if seed: seed(db, rng); db.commit()
    if hashes:
        sys.path.insert(0, develop)
        from pixlstash.database import _compute_picture_metadata_hashes
        from sqlalchemy import create_engine
        from sqlmodel import Session
        eng = create_engine(f"sqlite:///{vault}")
        for st in range(1, pictures + 1, 2000):
            with Session(eng) as ses: hs = _compute_picture_metadata_hashes(ses, range(st, min(st + 2000, pictures + 1)))
            db.executemany("UPDATE picture SET metadata_hash=? WHERE id=?", [(h, p) for p, h in hs.items()]); db.commit()
        eng.dispose()
    db.execute("ANALYZE") if os.environ.get("PB_ANALYZE") else None
    db.commit(); db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    assert db.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    bad = db.execute("PRAGMA foreign_key_check").fetchone(); assert not bad, bad
    db.close()
    os.makedirs(os.path.dirname(final), exist_ok=True); shutil.move(live, final); dst = final
    json.dump({"seconds": round(time.monotonic() - t0, 1), "bytes": os.path.getsize(vault.replace(live, final))}, open(f"{dst}/ok", "w"))
    print("fixture", os.path.basename(dst), open(f"{dst}/ok").read(), flush=True)
