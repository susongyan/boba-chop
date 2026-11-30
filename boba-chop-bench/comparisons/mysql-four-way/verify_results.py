#!/usr/bin/env python3
import csv
from collections import Counter
from pathlib import Path
import sys
raw = list(csv.DictReader(Path(sys.argv[1] if len(sys.argv) > 1 else 'historical/raw.csv').open()))
expected = {'SELECT','JOIN','Derived','UPDATE','IN100','IN1000','INSERT100','INSERT1000','MIX65'}
engines = {'chop','druid','jsql','antlr'}
assert len(raw) == 144
assert set(Counter((r['round'], r['engine'], r['shape']) for r in raw).items()) == {
    ((str(i),e,s),1) for i in range(1,5) for e in engines for s in expected}
for row in raw:
    assert 0 < int(row['p50_ns']) <= int(row['p95_ns']) <= int(row['p99_ns'])
    assert 0 < int(row['n']) <= 2000000
    assert float(row['bytes_per_op']) > 0
print('4 engines x 4 rounds x 9 workloads verified.')
