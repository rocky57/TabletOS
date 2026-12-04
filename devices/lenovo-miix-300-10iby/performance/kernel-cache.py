#!/usr/bin/env python3
"""Content-addressed, exact-match cache for compiled kernel AND corresponding source."""
import argparse
import hashlib
import json
import pathlib
import platform
import re
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
RECIPES = ('build-kernel.sh', 'debian-config.sh', 'kernel.config', 'audit-config.py', 'kernel-cache.py')
PAYLOAD = {'kernel.tar.zst', 'kernel-release.txt'}
PACKAGES = ('build-essential', 'gcc', 'g++', 'binutils', 'make', 'bc', 'bison', 'flex', 'libssl-dev', 'libelf-dev', 'libncurses-dev', 'libc6-dev', 'linux-libc-dev', 'zstd', 'xz-utils', 'cpio', 'kmod', 'rsync')

def sha(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Not a regular file: {path}')
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def command(*args):
    return subprocess.check_output(args, text=True).strip()

def inputs(base, here=HERE, *, os_release_path=pathlib.Path('/etc/os-release')):
    recipe = (here / 'build-kernel.sh').read_text()
    ver = re.search(r'^version=([0-9.]+)$', recipe, re.M).group(1)
    commit = re.search(r'^commit=([a-f0-9]{40})$', recipe, re.M).group(1)
    local = re.search(r'^CONFIG_LOCALVERSION="([^"\n]+)"$', (here / 'kernel.config').read_text(), re.M).group(1)
    return {'schema': 1, 'source_commit': commit, 'version': ver, 'release': ver + local,
            'recipes': {n: sha(here / n) for n in RECIPES}, 'debian_config_sha256': sha(base),
            'arch': platform.machine(), 'os': os_release_path.read_text(),
            'gcc': command('gcc', '--version'),
            'gcc_target': command('gcc', '-dumpmachine'), 'gcc_version': command('gcc', '-dumpfullversion'),
            'binutils': command('ld', '--version'),
            'packages': command('dpkg-query', '-W', '-f=${binary:Package}=${Version}\\n', *PACKAGES)}

def canonical(data):
    return (json.dumps(data, sort_keys=True, separators=(',', ':')) + '\n').encode()

def cache_key(data):
    return 'miix-compiled-kernel-v1-' + hashlib.sha256(canonical(data)).hexdigest()

def check_manifest(directory, expected):
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError('Missing cache directory: ' + str(directory))
    if {p.name for p in directory.iterdir()} != expected | {'SHA256SUMS'}:
        raise ValueError('Unexpected files in ' + str(directory))
    manifest = directory / 'SHA256SUMS'
    sha(manifest)
    rows = {}
    for line in manifest.read_text().splitlines():
        m = re.fullmatch(r'([a-f0-9]{64}) [ *](?:\./)?([a-zA-Z0-9_.-]+)', line)
        if not m or m[2] in rows:
            raise ValueError('Invalid cache checksum manifest')
        rows[m[2]] = m[1]
    if set(rows) != expected:
        raise ValueError('Incomplete cache checksum manifest')
    for name, digest in rows.items():
        if sha(directory / name) != digest:
            raise ValueError('Invalid cached checksum: ' + name)
    return rows

def verify(bundle, data):
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError('Missing compiled cache')
    if {p.name for p in bundle.iterdir()} != {'source', 'payload', 'cache-inputs.json'}:
        raise ValueError('Incomplete or unexpected cache bundle')
    metadata = bundle / 'cache-inputs.json'
    sha(metadata)
    if metadata.read_bytes() != canonical(data):
        raise ValueError('Kernel cache inputs differ')
    source = {'linux-' + data['version'] + '.tar.zst', 'config-audit.txt', 'kernel.config', 'audit-config.py', 'build-kernel.sh', 'debian-base.config', 'kernel.config.resolved', 'COPYING', 'build-info.txt'}
    check_manifest(bundle / 'payload', PAYLOAD)
    sums = check_manifest(bundle / 'source', source)
    if sums['debian-base.config'] != data['debian_config_sha256']:
        raise ValueError('Wrong Debian baseline')
    for name in ('kernel.config', 'audit-config.py', 'build-kernel.sh'):
        if sums[name] != data['recipes'][name]:
            raise ValueError('Wrong cached build recipe: ' + name)
    if (bundle / 'payload/kernel-release.txt').read_text().strip() != data['release']:
        raise ValueError('Wrong cached kernel release')
    info = dict(line.split('=', 1) for line in (bundle / 'source/build-info.txt').read_text().splitlines())
    for k, expected in {'version': data['version'], 'commit': data['source_commit'], 'release': data['release'], 'compiler': data['gcc_version']}.items():
        if info.get(k) != expected:
            raise ValueError('Wrong corresponding source metadata: ' + k)
    return True

def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='cmd', required=True)
    k = sub.add_parser('key'); k.add_argument('baseline', type=pathlib.Path); k.add_argument('metadata', type=pathlib.Path)
    v = sub.add_parser('verify'); v.add_argument('bundle', type=pathlib.Path); v.add_argument('metadata', type=pathlib.Path)
    a = p.parse_args()
    if a.cmd == 'key':
        data = inputs(a.baseline); a.metadata.write_bytes(canonical(data)); print(cache_key(data))
    else:
        verify(a.bundle, json.loads(a.metadata.read_text())); print('Verified compiled kernel, modules, recipe and corresponding source')

if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, AttributeError, subprocess.SubprocessError) as exc:
        print('Kernel cache: ' + str(exc), file=sys.stderr); sys.exit(1)
