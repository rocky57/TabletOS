#!/usr/bin/env python3
"""Fail on missing essential features after Kconfig dependency resolution."""
import pathlib, re, sys

def config(path):
    out = {}
    for line in pathlib.Path(path).read_text().splitlines():
        if line.startswith('CONFIG_') and '=' in line:
            key, val = line.split('=', 1)
            out[key] = val
        elif re.fullmatch(r'# CONFIG_\w+ is not set', line):
            out[line.split()[1]] = 'n'
    return out

def audit(requested, actual):
    want, got = config(requested), config(actual)
    failures = []
    for key, value in want.items():
        # A disabled dependency/choice may disappear completely. Built-in vs module
        # is deliberately exact for drivers included by initramfs and config gates.
        found = got.get(key, 'n')
        # Revocation keys may be unavailable on a particular configuration; empty is safe.
        if key == 'CONFIG_SYSTEM_REVOCATION_KEYS' and key not in got:
            found = '""'
        print(f'{key}: expected={value} actual={found}')
        if found != value:
            failures.append(key)
    if failures:
        raise ValueError('Kconfig mismatch: ' + ', '.join(failures))
    for key in ('CONFIG_CPU_MITIGATIONS','CONFIG_STACKPROTECTOR','CONFIG_SECCOMP','CONFIG_USER_NS','CONFIG_CGROUPS','CONFIG_MEMCG'):
        if got.get(key) != 'y':
            raise ValueError('Missing Debian security/userspace feature: ' + key)

if __name__ == '__main__':
    audit(*sys.argv[1:])
