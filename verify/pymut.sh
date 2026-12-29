#!/bin/bash
# pymut.sh TESTFILE PATCH... (from the repository root; names in verify/ without .patch)
# Run one pytest file on the unchanged code, then once per patch. Prints each failed test with its message.
# Exit code: how many patches made no test fail, or 99 when the unchanged code fails.
t=$1; shift
one() {
  python -m pytest -q -p no:cacheprovider --force-cpu --fast-captions --tb=no -rf "$t" >/tmp/py.txt 2>&1; local rc=$?
  grep -E '^(FAILED|ERROR)' /tmp/py.txt | sed -E "s#^(FAILED|ERROR) [^:]*::#FAILED $1 | #" | cut -c1-260
  echo "Tests $1: $(tail -1 /tmp/py.txt)"
  return $rc
}
one unchanged || { tail -40 /tmp/py.txt; exit 99; }
n=0
for p in "$@"; do
  git apply "verify/$p.patch" || { echo "error: $p does not apply"; n=$((n + 1)); continue; }
  one "$p"; rc=$?
  [ $rc -eq 1 ] || { n=$((n + 1)); echo "Tests $p: NOT RED (rc $rc)"; }
  git apply -R "verify/$p.patch" || exit 98
done
exit $n
