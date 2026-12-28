#!/bin/bash
# The reviewer's probe and the four changed test files, then copies that each lose one repair.
set -u
files="src/stores/useWorkflowsStore.test.js src/composables/useWorkflowNames.test.js src/components/panels/TasksPanel.test.js src/components/views/WorkflowsView.test.js"
cp verify/probeWorkflows.test.js frontend/src/stores/probeWorkflows.test.js
cd frontend || exit 9
echo "Tests == probe"
npx vitest run src/stores/probeWorkflows.test.js
echo "Tests probe: rc=$?"
rm src/stores/probeWorkflows.test.js
echo "Tests == green"
npx vitest run $files
echo "Tests green: rc=$?"
for p in f1 f2 f3 f4 f5 f6 f7 f8 f9 f10 f11; do
  (cd .. && git apply "verify/$p.patch") || exit 9
  echo "Tests == $p"
  npx vitest run $files
  echo "Tests $p: rc=$?"
  (cd .. && git apply -R "verify/$p.patch") || exit 9
done
git diff --exit-code --stat -- src
