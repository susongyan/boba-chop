#!/usr/bin/env python3
import csv, sys, statistics as S
from collections import defaultdict
groups=defaultdict(list)
with open(sys.argv[1], newline='') as f:
    for r in csv.DictReader(f): groups[r['shape'],r['engine']].append(r)
fields=('p50_ns','p95_ns','p99_ns','bytes_per_op')
out=csv.writer(sys.stdout, lineterminator="\n")
out.writerow(('shape','engine','forks','total_samples',*('median_'+x for x in fields),'p99_min_ns','p99_max_ns'))
for shape in ('SELECT','JOIN','Derived','UPDATE','IN100','IN1000','INSERT100','INSERT1000','MIX65'):
    for engine in ('chop','druid','jsql','antlr'):
        rows=groups[shape,engine]
        if not rows: continue
        f=lambda k:list(map(lambda r:float(r[k]),rows))
        out.writerow((shape,engine,len(rows),sum(map(lambda r:int(r['n']),rows)),*(round(S.median(f(k)),3) for k in fields),min(f('p99_ns')),max(f('p99_ns'))))
