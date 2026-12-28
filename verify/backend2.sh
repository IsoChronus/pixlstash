#!/bin/bash
# Every step prints "Tests <step>: rc=N (wanted M)". The job is green only when
# each step ended as wanted: 0 on the branch, 1 on each broken copy, and in a
# broken copy exactly the wanted rows failed.
set -u
bad=0
run="python -m pytest -q --force-cpu --fast-captions --tb=short"
file=tests/test_workflows_api.py
new=test_a_read_that_needs_only_a_name_or_a_model_opens_no_picture

step() {
  local want=$1 name=$2 rc
  shift 2
  echo "Tests == $name"
  "$@" 2>&1 | tee /tmp/step.log
  rc=${PIPESTATUS[0]}
  echo "Tests $name: rc=$rc (wanted $want)"
  [ "$rc" = "$want" ] || bad=1
}

# red PATCH ROWS: the patch makes exactly these rows fail, on the step count.
red() {
  local p=verify/$1.patch want=$2 got
  git apply "$p" || exit 9
  step 1 "red $1" $run "$file::$new"
  git apply -R "$p" || exit 9
  got=$(grep '^FAILED' /tmp/step.log | sed -E 's/^[^[]*\[([^]]*)\].*/\1/' | sort | paste -sd,)
  echo "Tests rows red with $1: $got (wanted $want)"
  [ "$got" = "$want" ] || bad=1
  echo "Tests other errors than the assertion: $(grep -c '^E  *[A-Za-z]*Error' /tmp/step.log)"
}

red red-b3-export-route "export"
red red-b4-people-route "people"
step 0 "sources restored" git diff --exit-code --stat -- pixlstash tests

echo "Tests all steps as wanted: $([ $bad = 0 ] && echo yes || echo no)"
exit $bad
