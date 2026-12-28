"""Break the new method in several ways and see if the new test notices."""

import pathlib
import subprocess
import sys

target = pathlib.Path("pixlstash/server.py")
original = target.read_text()
M = {
    "no change": ("", ""),
    "encoding also on 304": (
        "if use_compressed and response.status_code != 304:",
        "if use_compressed:",
    ),
    "one etag for both": (
        '        response.headers.add_vary_header("Accept-Encoding")\n',
        '        response.headers.add_vary_header("Accept-Encoding")\n'
        '        response.headers["etag"] = \'"same"\'\n',
    ),
    "sent to everybody": (
        'use_compressed = "gzip" in Headers(scope=scope).get(\n'
        '            "accept-encoding", ""\n'
        "        ) and os.path.isfile(compressed)",
        "use_compressed = os.path.isfile(compressed)",
    ),
    "copy taken for granted": (
        ") and os.path.isfile(compressed)",
        ")",
    ),
    "size of the plain file": (
        "full_path, stat_result = compressed, os.stat(compressed)",
        "full_path = compressed",
    ),
    "plain file sent as gzip": (
        "full_path, stat_result = compressed, os.stat(compressed)",
        "pass",
    ),
}
bad = 0
for name, (old, new) in M.items():
    assert not old or original.count(old) == 1, (name, original.count(old))
    target.write_text(original.replace(old, new) if old else original)
    r = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "--force-cpu", "--fast-captions",
         "tests/test_server.py", "-k", "sends_the_gzip_copy"],
        capture_output=True, text=True,
    )
    lines = [x for x in r.stdout.splitlines() if x.startswith((">", "E  ", "FAILED"))]
    print("Tests mutant:", name, "->", "green" if r.returncode == 0 else "RED", "rc", r.returncode)
    for x in lines[:4]:
        print("Tests    ", x[:180])
target.write_text(original)
