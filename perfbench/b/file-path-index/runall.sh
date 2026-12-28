cd ~/.cache/pixlstash-work/fpi; PY=/home/msaad/projects/pixlstash-fork/.venv/bin/python
for s in 11 12 13; do bash fresh.sh; $PY mig.py > mig-$s.log 2>&1; $PY pair.py $s > pair-n$s.log 2>&1; done
for s in 21 22; do $PY writes.py $s > writes-n$s.log 2>&1; done
echo done > runall.done
