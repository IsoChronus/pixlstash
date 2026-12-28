#!/bin/bash
# The real page of a clone, on a throwaway copy of the repository's test-data (never the owner's library).
# usage: run.sh CLONE          needs: a built page (pixlstash/frontend/dist), 5 GB of free memory, no other browser.
# It starts two servers and one browser, stops only these, and takes its files out of the clone again.
set -u; export PAGE_ARM=${PAGE_ARM:-branch}  # which code the clone holds now: branch or develop
CLONE=$(cd "$1" && pwd); HERE=$(cd "$(dirname "$0")" && pwd); PY=${PY:-/home/msaad/projects/pixlstash-fork/.venv/bin/python}
[ -f "$CLONE/pixlstash/frontend/dist/index.html" ] || { echo "no built page in $CLONE"; exit 2; }
[ "$(free -g | awk '/^Mem/{print $7}')" -ge 5 ] || { echo "less than 5 GB of memory available"; exit 2; }
export TMPDIR=${TMPDIR:-/tmp}/grid-page-$$ PIXLSTASH_E2E_PORT=29641 PIXLSTASH_E2E_COMFYUI_PORT=29841 PYTHONPATH=$CLONE CUDA_VISIBLE_DEVICES= PIXLSTASH_TELEMETRY_DEV=1
export PIXLSTASH_E2E_COMFYUI_URL=http://127.0.0.1:$PIXLSTASH_E2E_COMFYUI_PORT PAGE_OUT=$TMPDIR/out
mkdir -p "$TMPDIR"; cd "$CLONE/frontend" || exit 2
cp "$HERE/playwright.page.config.js" .; cp "$HERE/zz-grid-page-check.spec.js" e2e/specs/
"$PY" e2e/fake_comfyui.py >"$TMPDIR/comfyui.log" 2>&1 & A=$!
"$PY" e2e/serve_e2e_backend.py >"$TMPDIR/backend.log" 2>&1 & B=$!
trap 'kill $A $B 2>/dev/null; wait $A $B 2>/dev/null; rm -f playwright.page.config.js e2e/specs/zz-grid-page-check.spec.js; rm -rf e2e/.auth "$TMPDIR"' EXIT
for i in $(seq 1 120); do
  kill -0 $B 2>/dev/null || { echo "the backend stopped"; tail -20 "$TMPDIR/backend.log"; exit 3; }
  ss -ltn | grep -q "127.0.0.1:$PIXLSTASH_E2E_PORT " && break; sleep 1
done
node node_modules/@playwright/test/cli.js test --config=playwright.page.config.js; rc=$?
[ $rc = 0 ] || grep -a -i -e traceback -e " ERROR " "$TMPDIR/backend.log" | tail -20
echo "Tests page $PAGE_ARM rc=$rc"; exit $rc
