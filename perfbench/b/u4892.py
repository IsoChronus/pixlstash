"""Export a project: one query per set or person instead of one per picture."""
import io, json, os, zipfile
from _b import digest, extras, put, server
CLAIM = "a project export looks its pictures up with one query per set instead of one per picture (no time given)"
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, runs=6),
    "large": dict(pictures=100_000, tags=5, faces=0, runs=8),
}
C, G = dict(role="claim", unit="ms", need=1.2, floor=200), dict(role="guard", unit="ms", floor=100)
# all_missing: a big project whose files are gone, so nothing hides the look-up (the most the change can give).
# with_files: 60 pictures of 500 KB, what a person sees. tiny_sets: 500 sets of three, where one query per set saves the least.
METRICS = {"all_missing": C, "statements": dict(role="claim", unit="count", need=5, floor=100), "with_files": G, "tiny_sets": G, "visitor": G}


def seed(db, rng, case):
    n = case["pictures"]; extras(db, rng, n)
    put(db, "project", ("id", "name", "created_at"), [(i, f"Project {i}", "2024-01-01 08:00:00.000000") for i in (6, 7, 8)])
    put(db, "picturesetprojectmember", ("set_id", "project_id"), [(s, 6) for s in range(1, 11)]); put(db, "characterprojectmember", ("character_id", "project_id"), [(p, 6) for p in range(1, 6)])
    put(db, "pictureset", ("id", "name", "locked"), [(100, "With files", 0)] + [(s, f"Tiny {s}", 0) for s in range(101, 601)])
    put(db, "picturesetprojectmember", ("set_id", "project_id"), [(100, 7)] + [(s, 8) for s in range(101, 601)])
    real = [i for i in range(1, 200) if i % 50][:60]
    put(db, "picturesetmember", ("set_id", "picture_id"), [(100, i) for i in real] + [(s, 1 + (s * 7 + k * 601) % n) for s in range(101, 601) for k in range(3)])
    folder = os.path.dirname(db.execute("PRAGMA database_list").fetchone()[2])
    for i in real: open(f"{folder}/bench_{i:07}.jpg", "wb").write(rng.bytes(500_000 + i))


def shape(data):
    """Per folder what is in it. The numbers in the file names have no fixed order, in develop either."""
    z = zipfile.ZipFile(io.BytesIO(data)); out = {}
    for i in z.infolist():
        name = i.filename.rsplit("/", 1)
        if i.filename.endswith("project.json"): v = json.loads(z.read(i)); v.pop("exported_at", None); out["project"] = v
        elif i.filename.endswith(".txt"): out[i.filename] = sorted(z.read(i).decode().splitlines())
        else: out.setdefault(name[0], []).append((i.file_size, i.CRC))
    return digest({k: sorted(v) if isinstance(v, list) else v for k, v in out.items()}), len(z.infolist())


def run(ctx):
    with server(ctx) as (srv, c):
        out, check, size = {}, {}, {}
        def get(project, client=None):
            r = (client or c).get(f"{ctx.api}/projects/{project}/export?include_pictures=true"); assert r.status_code == 200, r.text[:500]; return r.content
        def one(name, project, client=None, n=3):
            data = get(project, client); check[name], k = shape(data); size[name] = [k, len(data)]; out[name] = ctx.time(lambda: get(project, client), n=n, warm=0)
        one("all_missing", 6); one("with_files", 7); one("tiny_sets", 8); one("visitor", 6, ctx.visitor(srv, c, "project", 6))
        with ctx.sql() as q: get(6)
        out["statements"] = q.n; ctx.notes["sizes"] = size
        return {**out, "_check": check}
