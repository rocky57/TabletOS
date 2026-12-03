#!/usr/bin/env python3
import os
import subprocess


def choose(event, target, paths=None):
    all_targets = {'x505f', 'miix', 'shell'}
    if event == 'workflow_dispatch':
        if target in ('', 'all'):
            return all_targets
        if target not in all_targets:
            raise ValueError(f'Unknown target {target}')
        return {target}
    if paths is None:
        return all_targets
    out = set()
    for path in paths:
        if path.startswith(('.github/workflows/', 'tests/')):
            return all_targets
        if path.startswith('devices/lenovo-x505f/'):
            out.add('x505f')
        elif path.startswith('devices/lenovo-miix-300-10iby/'):
            out.add('miix')
        elif path.startswith('common/tablet-shell/'):
            out.add('shell')
        elif path.startswith('common/'):
            return all_targets
    return out


def main():
    event = os.environ.get('EVENT', 'workflow_dispatch')
    before = os.environ.get('BEFORE', '')
    paths = None
    if event == 'push' and before and set(before) != {'0'}:
        result = subprocess.run(['git', 'diff', '--name-only', '-z', before, 'HEAD'], capture_output=True)
        if result.returncode == 0:
            paths = result.stdout.decode('utf-8', 'surrogateescape').split('\0')
    selected = choose(event, os.environ.get('TARGET', ''), paths)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
        for name in ['x505f', 'miix', 'shell']:
            print(f'{name}={str(name in selected).lower()}', file=f)
    print('Selected:', ', '.join(sorted(selected)))


if __name__ == '__main__':
    main()
