#!/usr/bin/python3
import argparse
import json
import pathlib
import sys
from perf_core import *

p = argparse.ArgumentParser(description='TabletOS Performance Center CLI')
p.add_argument('command', choices=('status','profile','benchmark'), nargs='?', default='status')
p.add_argument('value', nargs='?', choices=PROFILES)
a = p.parse_args()
try:
    if a.command == 'profile':
        if not a.value: p.error('profile requires one of: ' + ', '.join(PROFILES))
        set_profile(a.value); print('Profile requested:', a.value)
    elif a.command == 'benchmark':
        if a.value: p.error('benchmark takes no profile argument')
        if memory().get('MemAvailable',0) < 256*MIB or (state_read() or {}).get('pressure'):
            raise RuntimeError('Insufficient memory headroom')
        if (cpu_temperature() or 0) >= 75:
            raise RuntimeError('CPU too warm')
        print(json.dumps(benchmark(pathlib.Path.home()), indent=2))
    else:
        if a.value: p.error('status takes no profile argument')
        status = state_read()
        if status is None: raise RuntimeError('Service unavailable or metrics stale')
        print(json.dumps(status, indent=2))
except (OSError, RuntimeError, ValueError) as exc:
    print(str(exc), file=sys.stderr); sys.exit(1)
