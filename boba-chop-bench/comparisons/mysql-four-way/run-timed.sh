#!/usr/bin/env bash
set -euo pipefail
: "${CP:?Set CP to compiled benchmark and dependency classpath}"
: "${CORPUS:?Set CORPUS to BobaChop corpus/mysql}"
OUT=${1:-raw.csv}
WARM=${WARM:-650}; MEASURE=${MEASURE:-550}; PREWARM=${PREWARM:-2500}; CPUSET=${CPUSET:-2,3}
echo 'round,engine,shape,warm_ops,n,p50_ns,p95_ns,p99_ns,bytes_per_op,gc_count,elapsed_ns' > "$OUT"
orders=('chop druid jsql antlr' 'druid antlr chop jsql' 'antlr jsql druid chop' 'jsql chop antlr druid')
for ix in "${!orders[@]}"; do
 for engine in ${orders[$ix]}; do
  taskset -c "$CPUSET" java -Xms1g -Xmx1g -XX:+UseG1GC -XX:ActiveProcessorCount=2 -cp "$CP" ParserBench "$engine" "$((ix+1))" "$CORPUS" "$WARM" "$MEASURE" "$PREWARM" >> "$OUT"
 done
done
