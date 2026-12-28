# diag.sh "CASE" ROUNDS : develop, 4e3708228 and the checked commit, step by step
set -e
R=$PWD; W=$RUNNER_TEMP/pd; mkdir -p $W/work/arms $W/out; tar xzf $R/verify/diag.tgz -C $W
export PB_WORK=$W/work PB_REPO=$R PB_DEV=2d215bbefe9c97d82d260066b960431e4cc5e347 OMP_NUM_THREADS=2 PYTHONHASHSEED=0 CUDA_VISIBLE_DEVICES= BENCH=diag2 TAG=g
git fetch -q --depth 1 https://github.com/IsoChronus/pixlstash.git $PB_DEV 4e3708228f54e918489e2f823319ed0a681817aa
for a in v2:4e3708228f54e918489e2f823319ed0a681817aa v4:$(git rev-parse HEAD~1); do
  d=$PB_WORK/arms/${a%%:*}; mkdir -p $d; git archive ${a##*:} | tar x -C $d; python -m compileall -q -j 4 $d/pixlstash; done
lscpu | grep 'Model name'
cd $W; python go.py "$1" $2 develop v2 v4
python show_all.py "out/*.json"
