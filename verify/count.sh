#!/bin/bash
# Prints the COUNT lines of zz-count.js on this commit, on 6d19b03da's grid and on the base (from the repository root).
f=frontend/src/components/views/ZzCount.test.js
cp verify/zz-count.js $f
one() { (cd frontend && ARM=$1 NO_COLOR=1 npx vitest run src/components/views/ZzCount.test.js > /tmp/c.txt 2>&1); rc=$?
  grep -a "COUNT \|Tests \|FAIL\|Error:" /tmp/c.txt | sed 's/^.*COUNT/COUNT/' | head -60; return $rc; }
bad=0
one repaired || bad=1
git apply verify/red-round1.patch && { one round1 || bad=1; git apply -R verify/red-round1.patch; }
git apply verify/to-develop.patch && { one base || bad=1; git apply -R verify/to-develop.patch; }
exit $bad
