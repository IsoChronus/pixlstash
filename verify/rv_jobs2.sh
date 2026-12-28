#!/bin/bash
# The order of two edits, and the answers of odd uploads, on the branch and with develop's code put back
P="python -m pytest -q --force-cpu --fast-captions -p no:cacheprovider -s tests/test_rv_order.py tests/test_rv_person.py"
cp verify/test_rv_person.py verify/test_rv_order.py tests/
RV_LABEL=branch $P -k "order_of_two or odd_uploads" 2>&1 | grep -aE '^RV |passed|failed|^E  |^FAILED|^ERROR'
git apply verify/develop.patch || exit 1
RV_LABEL=develop $P -k "order_of_two or odd_uploads" 2>&1 | grep -aE '^RV |passed|failed|^E  |^FAILED|^ERROR'
diff /tmp/rv-uploads-develop.json /tmp/rv-uploads-branch.json
echo "RVDIFF uploads rc=$?"
