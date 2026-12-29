"""Put develop's queued read back one place at a time and show which new test fails."""
import re
import subprocess
import sys

STACKS = "pixlstash/routes/stacks.py"
T = "tests/test_pictures_stream.py::"
CREATE = T + "test_a_saved_stack_change_answers_while_the_writer_is_held[create]"
ADD = T + "test_a_saved_stack_change_answers_while_the_writer_is_held[add]"
LOOKUP = T + "test_a_new_stack_looks_up_its_pictures_while_the_writer_is_held"
IMPORT = T + "test_opening_an_import_answers_while_the_writer_is_held"
ATTACH = T + "test_an_attachment_looks_up_its_project_while_the_writer_is_held"
ALL = [IMPORT, LOOKUP, CREATE, ADD, ATTACH]
SITES = {
    "none": (None, None, 0, set()),
    "import check": ("pixlstash/routes/pictures/_import.py", r"run_immediate_read_task\(_check\)", 0, {IMPORT}),
    "project lookup": ("pixlstash/routes/projects.py", r"run_immediate_read_task\(\s*project_created_at", 0, {ATTACH}),
    "stack lookup": (STACKS, r"run_immediate_read_task\(\s*fetch_affected_ids", 0, {LOOKUP}),
    "create: pictures": (STACKS, r"run_immediate_read_task\(\s*_fetch_stack_pictures", 0, {CREATE}),
    "create: stack": (STACKS, r"run_immediate_read_task\(\s*fetch_stack_payload", 0, {CREATE}),
    "add: pictures": (STACKS, r"run_immediate_read_task\(\s*_fetch_stack_pictures", 1, {ADD}),
}
bad = 0
for name, (path, pattern, nth, expected) in SITES.items():
    old = None
    if path:
        old = open(path).read()
        found = [m for m in re.finditer(pattern, old)]
        m = found[nth]
        print(name, "places:", len(found))
        open(path, "w").write(
            old[: m.start()] + m.group(0).replace("run_immediate_read_task", "run_task") + old[m.end():]
        )
    try:
        out = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "--force-cpu", "--fast-captions", "-rfE", *ALL],
            capture_output=True, text=True,
        ).stdout
    finally:
        if path:
            open(path, "w").write(old)
    failed = set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M))
    ok = failed == expected
    bad += not ok
    print("OK " if ok else "BAD", name, "| failed:", sorted(f.split("::")[1] for f in failed), "|", out.strip().splitlines()[-1], flush=True)
sys.exit(bool(bad))
