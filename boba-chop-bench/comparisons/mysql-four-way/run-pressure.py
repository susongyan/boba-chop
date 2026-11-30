#!/usr/bin/env python3
"""Paired, same-host JVM benchmark with optional CPU contention."""
import argparse
import csv
import datetime
import json
import os
from pathlib import Path
import platform
import resource
import signal
import subprocess
import sys
import time

HEADER = 'round,engine,shape,warm_ops,n,p50_ns,p95_ns,p99_ns,bytes_per_op,gc_count,elapsed_ns'
ORDERS = [('chop', 'druid', 'jsql', 'antlr'), ('druid', 'antlr', 'chop', 'jsql')]
JVM = ['-Xms1g', '-Xmx1g', '-XX:+UseG1GC', '-XX:ActiveProcessorCount=2']

def proc(path):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return None

def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def worker(cpu, duty):
    os.sched_setaffinity(0, {cpu})
    start = time.monotonic()
    started_cpu = time.process_time()
    running, count = True, 0
    def stop(*_):
        nonlocal running
        running = False
    signal.signal(signal.SIGTERM, stop)
    while running:
        wall = time.monotonic()
        end = time.process_time() + duty * .05
        while running and time.process_time() < end:
            count += 1
        time.sleep(max(0., wall + .05 - time.monotonic()))
    print(json.dumps({'cpu': cpu, 'wall_s': time.monotonic()-start,
                      'cpu_s': time.process_time()-started_cpu, 'iterations': count}))

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--cpus', default='2,3')
    p.add_argument('--duty', type=float, default=0.5)
    p.add_argument('--warm', type=int, default=650)
    p.add_argument('--measure', type=int, default=550)
    p.add_argument('--prewarm', type=int, default=2500)
    a = p.parse_args()
    cpus = [int(c) for c in a.cpus.split(',')]
    if len(cpus) != 2 or len(set(cpus)) != 2 or not set(cpus) <= os.sched_getaffinity(0):
        p.error('choose two distinct allowed logical CPUs')
    if not 0 < a.duty <= 1 or min(a.warm, a.measure, a.prewarm) <= 0:
        p.error('invalid duty or durations')
    cp, corpus = os.environ['CP'], os.environ['CORPUS']
    a.out.mkdir(parents=True, exist_ok=True)
    info = proc('/proc/cpuinfo') or ''
    java = subprocess.run(['java', '-version'], capture_output=True, text=True, check=True).stderr.strip()
    fields = {'recorded_utc': utc(), 'os': platform.system(), 'release': platform.release(),
              'arch': platform.machine(), 'cpu_model': next((l.split(':',1)[1].strip() for l in info.splitlines() if l.startswith('model name')), None),
              'allowed_cpus': sorted(os.sched_getaffinity(0)), 'benchmark_cpus': cpus,
              'mem_total': next((l.split(':',1)[1].strip() for l in (proc('/proc/meminfo') or '').splitlines() if l.startswith('MemTotal:')), None),
              'cpu_quota': proc('/sys/fs/cgroup/cpu.max'), 'memory_limit': proc('/sys/fs/cgroup/memory.max'),
              'java': java, 'jvm_flags': JVM, 'prewarm_ms': a.prewarm, 'warm_ms': a.warm, 'sample_ms': a.measure,
              'conditions': {'control': 'no injected worker', 'pressure': {'workers':2,'target_duty_per_cpu':a.duty}},
              'rounds': len(ORDERS)}
    (a.out / 'environment.json').write_text(json.dumps(fields, indent=2) + '\n')
    with (a.out/'paired-raw.csv').open('w') as raw, (a.out/'fork-telemetry.jsonl').open('w') as telemetry:
        raw.write('condition,'+HEADER+'\n')
        raw.flush()
        for i, order in enumerate(ORDERS, 1):
            for j, engine in enumerate(order):
                conditions = ('control','pressure') if (i+j)%2 else ('pressure','control')
                for cond in conditions:
                    workers = []
                    statuses = []
                    try:
                        if cond == 'pressure':
                            for cpu in cpus:
                                workers.append(subprocess.Popen([sys.executable, __file__, 'worker', str(cpu), str(a.duty)],
                                                                stdout=subprocess.PIPE, text=True))
                            time.sleep(.4)
                            if any(w.poll() is not None for w in workers):
                                raise RuntimeError('pressure worker did not start')
                        before_wall, started = time.monotonic(), utc()
                        load_before = proc('/proc/loadavg')
                        before_cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
                        result = subprocess.run(['taskset','-c',a.cpus,'java',*JVM,'-cp',cp,'ParserBench',engine,str(i),corpus,
                                                 str(a.warm),str(a.measure),str(a.prewarm)],
                                                capture_output=True, text=True, check=True, timeout=120)
                        after_cpu = resource.getrusage(resource.RUSAGE_CHILDREN)
                        load_after, ended = proc('/proc/loadavg'), utc()
                        elapsed = time.monotonic()-before_wall
                    finally:
                        for w in workers:
                            if w.poll() is None:
                                w.terminate()
                        for w in workers:
                            try:
                                stdout, _ = w.communicate(timeout=3)
                            except subprocess.TimeoutExpired:
                                w.kill()
                                stdout, _ = w.communicate()
                            statuses.append(json.loads(stdout) if stdout.strip() else {'returncode': w.returncode})
                    if cond == 'pressure' and (len(statuses) != 2 or any(w.get('cpu_s', 0) <= 0 for w in statuses)):
                        raise RuntimeError('missing actual pressure telemetry')
                    rows=list(csv.reader(result.stdout.splitlines()))
                    if len(rows)!=9 or any(len(r)!=11 or r[:2]!=[str(i),engine] for r in rows):
                        raise RuntimeError('unexpected benchmark output')
                    for row in result.stdout.splitlines():
                        raw.write(cond+','+row+'\n')
                    raw.flush()
                    telemetry.write(json.dumps({'round':i, 'engine':engine, 'condition':cond, 'started_utc':started,
                        'ended_utc':ended, 'fork_wall_s':elapsed,
                        'fork_cpu_s':after_cpu.ru_utime+after_cpu.ru_stime-before_cpu.ru_utime-before_cpu.ru_stime,
                        'host_loadavg_start':load_before, 'host_loadavg_end':load_after, 'workers':statuses})+'\n')
                    telemetry.flush()
                    print(f'{i} {engine} {cond}: {elapsed:.1f}s', flush=True)

if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'worker':
        worker(int(sys.argv[2]), float(sys.argv[3]))
    else:
        main()
