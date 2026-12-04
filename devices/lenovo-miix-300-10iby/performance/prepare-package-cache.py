#!/usr/bin/env python3
"""Opt-in Debian download cache for the disposable Performance CI checkout.
No cached installed filesystem, credentials, APT lists or build identity.
The existing Docker wrapper already binds RUNNER_TEMP at /out.
"""
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile


def prepare(root):
    f = root / 'common/system/build-rootfs.sh'
    text = f.read_text()
    changes = [
        ('debootstrap "${base[@]}" trixie "$root" https://deb.debian.org/debian', '''# Performance CI only: official debootstrap package cache (signed archive verification stays enabled).
if [[ -d /out/tabletos-deb-cache/bootstrap ]]; then
  base+=(--cache-dir=/out/tabletos-deb-cache/bootstrap)
fi
debootstrap "${base[@]}" trixie "$root" https://deb.debian.org/debian'''),
        ('run apt-get install -y --no-install-recommends "${packages[@]}"', '''# Reuse download files only, never cached apt indexes or a preinstalled rootfs.
if [[ -d /out/tabletos-deb-cache/apt ]]; then
  # APT may trust existing archives by size alone; explicitly check SHA256
  # and the canonical archive name against the current signed package indexes.
  python3 "$repo/devices/lenovo-miix-300-10iby/performance/prepare-package-cache.py" restore "$root" /out/tabletos-deb-cache/apt
  run apt-get -o APT::Keep-Downloaded-Packages=true -y --no-install-recommends --download-only install "${packages[@]}"
  run apt-get -o APT::Keep-Downloaded-Packages=true install -y --no-install-recommends "${packages[@]}"
  for deb in "$root"/var/cache/apt/archives/*.deb; do
    [[ -f $deb && ! -L $deb ]] || continue
    cp -- "$deb" /out/tabletos-deb-cache/apt/
  done
else
  run apt-get install -y --no-install-recommends "${packages[@]}"
fi''')]
    for old, new in changes:
        if text.count(old) != 1:
            raise ValueError('Review changed rootfs anchor: ' + old)
        text = text.replace(old, new, 1)
    f.write_text(text)


def indexed_archives(lines):
    """Only exact names and hashes from the freshly updated APT package index."""
    fields = {}
    def record():
        if not {'Package', 'Version', 'Architecture', 'SHA256', 'Size'} <= fields.keys():
            return None
        name = f"{fields['Package']}_{fields['Version'].replace(':', '%3a')}_{fields['Architecture']}.deb"
        if not re.fullmatch(r'[a-zA-Z0-9.+~_%:-]+[.]deb', name): return None
        if not re.fullmatch(r'[a-f0-9]{64}', fields['SHA256']) or not fields['Size'].isdigit(): return None
        return name, (int(fields['Size']), fields['SHA256'])
    for line in lines:
        if not line.strip():
            rec = record()
            if rec: yield rec
            fields = {}
        elif not line[0].isspace() and ': ' in line:
            k, v = line.rstrip('\n').split(': ', 1)
            if k in ('Package','Version','Architecture','SHA256','Size'): fields[k] = v
    rec = record()
    if rec: yield rec


def restore(cache, destination, index):
    destination.mkdir(parents=True, exist_ok=True)
    files = {f.name: f for f in cache.glob('*.deb') if f.is_file() and not f.is_symlink()}
    allowed = {}
    for name, spec in indexed_archives(index):
        if name in files: allowed.setdefault(name, set()).add(spec)
    count = 0
    for name, f in files.items():
        size = f.stat().st_size
        if not any(n == size for n, _ in allowed.get(name, ())): continue
        h = hashlib.sha256()
        with f.open('rb') as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b''): h.update(block)
        if (size, h.hexdigest()) not in allowed[name]: continue
        target = destination / name
        if target.is_symlink(): raise ValueError('Unsafe APT archive destination')
        shutil.copyfile(f, target); count += 1
    print(f'Reused {count} Debian APT archives with matching signed-index SHA256')
    return count


if __name__ == '__main__':
    if len(sys.argv) == 2:
        prepare(pathlib.Path(sys.argv[1]).resolve())
    elif len(sys.argv) == 4 and sys.argv[1] == 'restore':
        root = pathlib.Path(sys.argv[2]).resolve()
        cache = pathlib.Path(sys.argv[3]).resolve()
        with tempfile.TemporaryFile(mode='w+t', encoding='utf-8') as index:
            subprocess.run(['chroot', str(root), 'apt-cache', 'dumpavail'], stdout=index, check=True)
            index.seek(0)
            restore(cache, root/'var/cache/apt/archives', index)
    else:
        sys.exit('Usage: prepare-package-cache.py CHECKOUT | restore ROOT CACHE')
