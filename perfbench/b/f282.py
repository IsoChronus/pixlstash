"""Opening Settings, and then the tabs whose data it no longer loads in advance.

Reached by: the cog in the toolbar. open = the click on the cog, on the tab that opens first; the other metrics are the price: a click
on Compute, Server or Recovery now has to wait for its data. The library has the 28 snapshots that the product keeps by itself.
again = Settings opened a second time. beside = the user closes Settings
as soon as it shows and scrolls the grid to pictures not seen yet.
"""
import json, os

import _web

CLAIM = "Opening Settings loads the data of the Snapshots and the two Compute panes only when their tab is shown; the change is in how many requests are sent (no claim about speed)"
FRONTEND = True
S = dict(tags=6, sets=2, embeddings=False)
CASES = {"2k": dict(pictures=2000, runs=6, **S), "100k": dict(pictures=100000, runs=8, **S)}
METRICS = {"open_api": dict(role="claim", unit="", need=1.2, floor=1), "open_bytes": dict(role="claim", unit="B", need=1.2, floor=1000), "open_server_ms": dict(role="claim", unit="ms", need=1.2, floor=30),
           "open_ms": dict(role="claim", unit="ms", need=1.2, floor=50), "again_ms": dict(role="claim", unit="ms", need=1.2, floor=50), "beside_ms": dict(role="claim", unit="ms", need=1.2, floor=50),
           "compute_ms": dict(unit="ms", floor=100), "backend_ms": dict(unit="ms", floor=100), "recovery_ms": dict(unit="ms", floor=100), "all_api": dict(unit="", floor=1)}


KINDS = ["DAILY"] * 7 + ["WEEKLY"] * 4 + ["MONTHLY"] * 12 + ["OPPORTUNISTIC"] * 5


def seed(db, rng, case):
    import _b
    _web.seed(db, case); db.execute("DELETE FROM snapshot")
    _b.put(db, "snapshot", ("id", "kind", "created_at", "relative_path", "manifest_relative_path", "byte_size", "picture_count", "schema_version"),
           [(i + 1, k, f"2024-01-{i + 1:02} 08:00:00.000000", f"snapshots/{i}.sqlite.zst", f"snapshots/{i}.manifest.json", 10**8, case["pictures"], "0001") for i, k in enumerate(KINDS)])


def prepare(ctx):
    """The list that the product writes beside each snapshot: some counts and every picture id."""
    _web.prepare(ctx); d = os.path.join(os.path.dirname(ctx.vault_file()), "snapshots"); os.makedirs(d, exist_ok=True); n = ctx.case["pictures"]
    for i in range(len(KINDS)):
        with open(f"{d}/{i}.manifest.json", "w") as f: json.dump({"picture_count": n, "picture_ids": list(range(1, n + 1)), "picture_set_count": 2, "project_count": 5, "character_count": 100}, f, indent=2)


def run(ctx): return _web.web(ctx, "f282.mjs")
