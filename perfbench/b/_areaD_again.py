"""Area D, second round: every arm runs from compiled files, and an arm called ID_fix carries a small repair.

drive.py builds the library with the develop tree, so only that tree got compiled files. The snapshot routes load the 177
migration scripts on every call; the PR arm compiled them again each time, about 0.15 s per call that develop did not pay.
"""
import json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.argv[1] in ("--open", "--run"):
    import compileall
    code = sys.argv[2]; repair = f"{HERE}/_areaD_{os.path.basename(code)}.patch"; mark = f"{code}/.repaired"
    if os.path.exists(repair) and not os.path.exists(mark):
        subprocess.run(["patch", "-p1", "-s", "-d", code, "-i", repair], check=True); open(mark, "w").close()
    compileall.compile_dir(f"{code}/pixlstash", quiet=2)


def check_tests(ctx, *files):
    """The test files of the PR, run once on the repaired tree; the result goes into the library folder for run()."""
    if not os.path.exists(f"{ctx.code}/.repaired"): return
    env = {k: v for k, v in os.environ.items() if not k.startswith("XDG_")}; env["HOME"] = os.environ.get("PB_HOME", env["HOME"])
    p = subprocess.run([sys.executable, "-m", "pytest", "--force-cpu", "--fast-captions", "-q", "-x", "-p", "no:cacheprovider", *files], cwd=ctx.code, env=env, text=True, capture_output=True, timeout=1500)
    assert p.returncode == 0, p.stdout[-5000:] + p.stderr[-1000:]
    json.dump(p.stdout.strip().splitlines()[-1], open(f"{ctx.lib}/tests.json", "w"))


def tests_passed(ctx):
    import re
    f = f"{ctx.lib}/tests.json"
    if not os.path.exists(f): return 0
    ctx.notes["tests"] = json.load(open(f)); return int(re.search(r"(\d+) passed", ctx.notes["tests"])[1])
