"""What a restore that fails late leaves behind: steps that lost prepared copies, and steps that changed anything else."""
import json, sys
lost = other = failed = 0
log = json.load(open(sys.argv[2]))["log"]
for seed, step, err, after, rows, before in log:
    failed += err is not None
    gone = {p for p in before if p not in after}
    lost += any(before[p].startswith("render") for p in gone)
    other += {p: c for p, c in before.items() if not c.startswith("render")} != {p: c for p, c in after.items() if not c.startswith("render")}
print("MEM fail", sys.argv[1], "steps", len(log), "failed", failed, "lost copies", lost, "other files changed", other)
