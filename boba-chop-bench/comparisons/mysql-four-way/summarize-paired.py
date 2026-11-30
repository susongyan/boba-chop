#!/usr/bin/env python3
"""Validate the complete paired run and write per-condition summary CSV."""
import csv
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

d = Path(sys.argv[1] if len(sys.argv) > 1 else 'paired')
with (d / 'paired-raw.csv').open() as f:
    rows = list(csv.DictReader(f))
telemetry = [json.loads(line) for line in (d / 'fork-telemetry.jsonl').read_text().splitlines()]
env = json.loads((d / 'environment.json').read_text())
shapes = ('SELECT','JOIN','Derived','UPDATE','IN100','IN1000','INSERT100','INSERT1000','MIX65')
engines = ('chop','druid','jsql','antlr')
conditions = ('control','pressure')
expected = {(str(i), e, c) for i in range(1, env['rounds']+1) for e in engines for c in conditions}
seen = {(r['round'], r['engine'], r['condition'], r['shape']) for r in rows}
assert len(rows) == len(seen) == len(expected)*len(shapes)
assert seen == {t + (s,) for t in expected for s in shapes}
assert len(telemetry) == len(expected)
assert {(str(t['round']),t['engine'],t['condition']) for t in telemetry} == expected
for t in telemetry:
    assert t['fork_wall_s'] > 0 and t['fork_cpu_s'] > 0
    if t['condition'] == 'pressure':
        assert sorted(w['cpu'] for w in t['workers']) == sorted(env['benchmark_cpus'])
        assert all(0 < w['cpu_s'] <= w['wall_s'] for w in t['workers'])
    else:
        assert not t['workers']
for r in rows:
    assert 0 < int(r['p50_ns']) <= int(r['p95_ns']) <= int(r['p99_ns'])
    assert 0 < int(r['n']) <= 2_000_000 and float(r['bytes_per_op']) > 0
groups = defaultdict(list)
for r in rows:
    groups[r['shape'],r['engine'],r['condition']].append(r)
w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(('shape','engine','condition','forks','min_samples','p50_ns','p95_ns','p99_ns','p99_min_ns','p99_max_ns','bytes_per_op'))
for s in shapes:
    for e in engines:
        for c in conditions:
            r = groups[s,e,c]
            f = lambda k: [float(x[k]) for x in r]
            med = lambda k: round(statistics.median(f(k)),3)
            w.writerow((s,e,c,len(r),int(min(f('n'))),med('p50_ns'),med('p95_ns'),med('p99_ns'),
                        min(f('p99_ns')),max(f('p99_ns')),med('bytes_per_op')))
