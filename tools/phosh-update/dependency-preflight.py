#!/usr/bin/env python3
"""Read-only build dependency preflight for the Debian 13 source-build lab.

Every source .dsc is fetched via authenticated APT by build-backports.sh.
Earlier *planned* binaries are recognized only in an isolated dpkg status file;
no fake DEB, real installation, Testing binary repository, or real dpkg database
is used. The result is a necessary, not sufficient, condition for a successful
build. The actual build-dep simulation, build, transaction and VM gates remain.
"""
from pathlib import Path
import argparse
import os
import re
import subprocess
import tempfile

FIELDS = ('Build-Depends', 'Build-Depends-Arch', 'Build-Depends-Indep')
CONFLICT_FIELDS = ('Build-Conflicts', 'Build-Conflicts-Arch', 'Build-Conflicts-Indep')
NAME = re.compile(r'[a-z0-9][a-z0-9+.-]*\Z')
VERSION = re.compile(r'[0-9][A-Za-z0-9.+:~_-]*\Z')
PROFILES = 'nocheck'
ENV = {**os.environ, 'LC_ALL': 'C', 'DEB_BUILD_PROFILES': PROFILES}
# The existing RC7 package alias is a packaging name correction, not an API
# version reduction. The real source build separately verifies the GCR GIR.
ALIASES = {'phosh': {'gir1.2-gcr-3-dev': 'libgcr-3-dev',
                     'libhandy-dev': 'libhandy-1-dev',
                     'libevince-gtk3-dev': 'libevince-dev'},
           'phosh-osk-stevia': {'libhandy-dev': 'libhandy-1-dev'}}
# 0.59 portal Cargo.toml enables gtk4's v4_20 feature, independently of
# the less restrictive Debian packaging declaration of libgtk-4-dev >= 4.17.
EXTRA = {'xdg-desktop-portal-phosh': ('libgtk-4-dev (>= 4.20)',)}


def run(args, timeout=90):
    p = subprocess.run([str(x) for x in args], env=ENV, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout, check=False)
    return p.returncode, p.stdout


def read_pins(path):
    pins = []
    seen = set()
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        bits = line.split()
        if (len(bits) != 2 or not NAME.fullmatch(bits[0]) or
                not VERSION.fullmatch(bits[1]) or bits[0] in seen):
            raise ValueError('Invalid/duplicate source pin: ' + line)
        seen.add(bits[0]); pins.append(tuple(bits))
    if not pins:
        raise ValueError('Empty source plan')
    return pins


def load_dsc(path):
    # Python-debian is already installed in the Debian 13 build container.
    # Imported lazily so the pure portable tests need no Python packages.
    from debian.deb822 import Dsc
    with path.open('rb') as f:
        return Dsc(f)


def dep_groups(fields, names):
    # Debian relation lists are comma-separated; version operators, arch lists,
    # and build-profile restrictions do not contain commas.
    return [g.strip() for n in names for g in fields.get(n, '').split(',') if g.strip()]


def normalized_groups(name, fields, has_package):
    result = []
    for group in dep_groups(fields, FIELDS) + list(EXTRA.get(name, ())):
        for old, new in ALIASES.get(name, {}).items():
            # Preserve aliases offered by stable/backports whenever available.
            if not has_package(old) and has_package(new):
                group = re.sub(r'(?<![A-Za-z0-9+.-])' + re.escape(old) +
                               r'(?![A-Za-z0-9+.-])', new, group)
        result.append(group)
    return list(dict.fromkeys(result))


def status_write(admin, planned):
    records = []
    for n, v in sorted(planned.items()):
        if not NAME.fullmatch(n) or not VERSION.fullmatch(v):
            raise ValueError('Unsafe planned package metadata')
        records.append(f'Package: {n}\nStatus: install ok installed\n'
                       f'Architecture: amd64\nVersion: {v}\n'
                       'Maintainer: TabletOS CI <ci@example.invalid>\n'
                       'Description: simulation-only planned binary\n\n')
    (admin / 'status').write_text(''.join(records))


def planned_or_inactive(group, admin):
    rc, out = run(['dpkg-checkbuilddeps', '--admindir=' + str(admin), '-I',
                   '-a', 'amd64', '-P', PROFILES, '-d', group, '-c', '', '/dev/null'])
    if rc not in (0, 1):
        raise RuntimeError('Cannot parse source dependency: ' + group + '\n' + out)
    return rc == 0


def apt_sim(groups, conflicts=()):
    args = ['apt-get', '-s', '--no-remove', '--no-install-recommends',
            '-P', PROFILES, 'satisfy']
    if groups:
        args.append(', '.join(groups))
    if conflicts:
        args.append('Conflicts: ' + ', '.join(conflicts))
    if not groups and not conflicts:
        return 0, 'No external dependencies.\n'
    return run(args, 180)


def has_package(name):
    # apt-cache showpkg lists virtual providers, including GIR name aliases.
    rc, out = run(['apt-cache', 'showpkg', name])
    if rc:
        return False
    versions = out.partition('Versions:')[2].partition('Reverse Depends:')[0].strip()
    providers = out.partition('Reverse Provides:')[2].strip()
    return bool(versions or providers)


def suggest_source(group):
    # Suggestions are exact source records from the signed source index.
    # They are not added to sources.txt automatically or installed as binaries.
    for alt in group.split('|'):
        m = re.match(r'\s*([a-z0-9][a-z0-9+.-]*)', alt)
        if not m:
            continue
        pkg = m.group(1)
        rc, out = run(['apt-cache', 'showsrc', pkg], 30)
        if rc:
            continue
        for stanza in out.split('\n\n'):
            source = re.search(r'^Package:\s*(\S+)$', stanza, re.M)
            ver = re.search(r'^Version:\s*(\S+)$', stanza, re.M)
            if source and ver:
                print(f'SOURCE_CANDIDATE {pkg}: {source[1]} {ver[1]}', flush=True)


def inspect(pins, build_dir):
    planned = {}
    failures = []
    with tempfile.TemporaryDirectory(prefix='tabletos-rc12-status-') as tmp:
        admin = Path(tmp)
        for name, version in pins:
            files = list((build_dir / name).glob('*.dsc'))
            if len(files) != 1 or files[0].is_symlink():
                raise RuntimeError('Expected exactly one authenticated DSC for ' + name)
            dsc = load_dsc(files[0])
            if dsc.get('Source') != name or dsc.get('Version') != version:
                raise RuntimeError('Wrong source metadata: ' + name)
            status_write(admin, planned)
            groups = normalized_groups(name, dsc, has_package)
            external, pending = [], []
            for group in groups:
                (pending if planned_or_inactive(group, admin) else external).append(group)
            conflicts = dep_groups(dsc, CONFLICT_FIELDS)
            print(f'\n=== RC12 BUILD PREFLIGHT: {name} {version} ===', flush=True)
            print('PLANNED_OR_INACTIVE:', '; '.join(pending) or '(none)', flush=True)
            print('EXTERNAL_BUILD_DEPENDS:', '; '.join(external) or '(none)', flush=True)
            rc, out = apt_sim(external, conflicts)
            print(out, end='' if out.endswith('\n') else '\n', flush=True)
            if rc:
                failures.append(name)
                print('BUILD_DEPENDENCY_BLOCKED:', name, flush=True)
                # Probe every individual dependency, not just the first error
                # picked by APT's combined solver. Also retain combined output
                # for conflicts that occur only when packages are co-installed.
                for group in external:
                    r, diagnostic = apt_sim([group])
                    if r:
                        print(f'MISSING_BUILD_DEPENDENCY {name}: {group}', flush=True)
                        print(diagnostic, flush=True)
                        suggest_source(group)
            else:
                print('PASS: external build dependencies for', name, flush=True)
            # Only earlier source packages count as planned; this is not an
            # installed state or a proof that a future .deb can be built.
            for binary in dsc.get('Binary', '').split(','):
                binary = binary.strip()
                if not NAME.fullmatch(binary):
                    raise RuntimeError('Invalid binary package name in ' + name)
                planned[binary] = version + '+tabletos13.1'
    if failures:
        print('RC12 PREFLIGHT BLOCKED: ' + ', '.join(failures), flush=True)
        print('No source compilation or image package installation attempted.', flush=True)
        return 1
    print('PASS: preliminary external build-dependency simulations; actual builds still required.', flush=True)
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('pins', type=Path)
    p.add_argument('build_dir', type=Path)
    args = p.parse_args()
    if (os.environ.get('TABLETOS_BACKPORT_CONTAINER') != 'yes' or
            not Path('/.dockerenv').exists()):
        raise SystemExit('Preflight is restricted to the disposable source-build container.')
    return inspect(read_pins(args.pins), args.build_dir)


if __name__ == '__main__':
    raise SystemExit(main())
