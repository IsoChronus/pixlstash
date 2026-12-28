# tim.sh SCRIPT ROUNDS ARG...: time, one process after the other, the order of the versions turns round every time
. verify/versions.sh
s=$1; n=$2; shift 2
for r in $(seq $n); do
  if [ $((r % 2)) = 1 ]; then o="dev old new"; else o="new old dev"; fi
  for l in $o; do run $l $V/$s $l $W/work-$l "$@" 2>> $W/err-$l.txt | sed "s/^{/{\"round\": $r, /" >> $W/time.txt; done
done
python verify/tsum.py $W/time.txt; tail -n 3 $W/err-*.txt
