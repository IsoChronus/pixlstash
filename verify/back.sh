#!/bin/bash
# The three new tests on the branch, then on copies that each lose one repair.
set -u
new='reads_no_other_workflows_covers or opened_workflow_is_the_grids_card or needs_only_a_name_or_a_model'
run="python -m pytest -q --force-cpu --fast-captions --tb=short tests/test_workflows_api.py"
echo "Tests == green"
$run -k "$new"
echo "Tests green: rc=$?"
for p in b1 b2 b3 b4 b5 b6; do
  git apply "verify/$p.patch" || exit 9
  echo "Tests == $p"
  $run -k "$new"
  echo "Tests $p: rc=$?"
  git apply -R "verify/$p.patch" || exit 9
done
git diff --exit-code --stat -- pixlstash tests
