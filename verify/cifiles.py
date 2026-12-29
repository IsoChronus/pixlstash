"""Print the test files of CI's backend gate, read from the given ci.yml."""

import re
import sys

text = open(sys.argv[1], encoding="utf-8").read()
start = text.index('--ci-shard "$CI_SHARD/8"')
block = re.match(r"[^\n]*\n((?:\s+tests/\S+\n)+)", text[start:])[1]
files = block.split()
assert len(files) > 100, len(files)
print(" ".join(files))
