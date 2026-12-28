"""Deleting a project with many pictures."""
from _c import MS, WAIT, after, bulk, counted, settled

BASE = "f245"
CLAIM = "Deleting a project looks up the next project of all its pictures in one step: five extra reads for five pictures before, none now. Other changes no longer wait. Matters most for a large project."
WRITES = True
METRICS = {"delete": MS, "delete_wait": WAIT, "delete_50_statements": dict(role="claim", unit="statements", need=2, floor=20),
           "delete_shared": MS, "delete_mib": dict(role="guard", unit="MiB", floor=20)}
CASES = {
    "small": dict(pictures=2000, tags=5, faces=0, projects=0, pick=50, runs=6),
    "large": dict(pictures=100000, tags=5, faces=0, projects=0, pick=5000, runs=8),
}


def seed(db, rng, c):
    settled(db)
    n = c["pick"]
    db.executemany("INSERT INTO project(id, name, created_at) VALUES(?,?,'2024-01-01 08:00:00.000000')", [(i, f"Project {i}") for i in range(1, 8)])
    member = lambda project, first, k: db.executemany("INSERT INTO pictureprojectmember(picture_id, project_id) VALUES(?,?)", [(p, project) for p in range(first, first + k)])
    member(1, 1, n); db.execute("UPDATE picture SET project_id=1 WHERE id <= ?", (n,))  # in no other project
    member(5, n + 1, n); member(2, n + 1, n); member(4, n + 1, n // 2); member(3, n + 1, n // 4)  # in several others
    db.execute("UPDATE picture SET project_id=2 WHERE id BETWEEN ? AND ?", (n + 1, 2 * n))
    member(6, 2 * n + 1, 50); member(7, 2 * n + 1, 25); db.execute("UPDATE picture SET project_id=6 WHERE id BETWEEN ? AND ?", (2 * n + 1, 2 * n + 50))


def run(ctx):
    out = {}
    with ctx.server() as (srv, c):
        out["delete"], out["delete_wait"], out["delete_mib"], a = bulk(ctx, srv, c, "DELETE", "/projects/1")
        out["delete_shared"], _, _, b = bulk(ctx, srv, c, "DELETE", "/projects/2")
        out["delete_50_statements"], _, d = counted(ctx, c, "DELETE", "/projects/6")
        out["_check"] = [a, b, d, after(ctx)]
    return out
