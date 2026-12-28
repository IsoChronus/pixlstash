# mem.sh SCRIPT REPEATS CASES: the peak of each version, each time in fresh processes
. verify/versions.sh
for r in $(seq $2); do
  for l in dev old new; do run $l $V/$1 $l $W/work-$l "$3" >> $W/out-$l.txt 2>> $W/err-$l.txt || echo "MEM $l failed" & done; wait
done
cat $W/out-*.txt > $W/out.txt; python verify/sum.py $W/out.txt; tail -n 3 $W/err-*.txt
