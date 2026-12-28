#!/bin/bash
# Every step prints "Tests <step>: rc=N (wanted M)". The job is green only when
# each step ended as wanted: 0 on the branch, 1 on each broken copy.
set -u
export NO_COLOR=1
bad=0
cd frontend || exit 9

step() {
  local want=$1 name=$2 rc
  shift 2
  echo "Tests == $name"
  "$@" > /tmp/step.log 2>&1
  rc=$?
  if [ "$rc" = 0 ]; then
    tail -n 8 /tmp/step.log
  else
    grep -E 'FAIL |(Assertion|Type|Reference)?Error:|Tests |problem' /tmp/step.log \
      | grep -v '^::' | sed -E 's/^ *FAIL/FAILED/; s/^ *([A-Za-z]*Error:)/E  \1/' | uniq
  fi
  echo "Tests $name: rc=$rc (wanted $want)"
  [ "$rc" = "$want" ] || bad=1
}

step 0 green npx vitest run
step 0 lint npm run lint -- --quiet

for p in ../verify/red-f*.patch; do
  git -C .. apply "${p#../}" || exit 9
  step 1 "red $(basename "$p" .patch)" npx vitest run src/stores/useWorkflowsStore.test.js \
    src/composables/useWorkflowNames.test.js src/components/panels/TasksPanel.test.js \
    src/components/views/WorkflowsView.test.js
  git -C .. apply -R "${p#../}" || exit 9
done
step 0 "sources restored" git diff --exit-code --stat -- src

echo "Tests all steps as wanted: $([ $bad = 0 ] && echo yes || echo no)"
exit $bad
