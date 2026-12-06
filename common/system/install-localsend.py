#!/usr/bin/env python3
"""Install the pinned upstream LocalSend DEB into a fresh TabletOS build root.
Dependencies come from the target's existing Debian APT indexes only.
This helper is not a live-system updater and never changes APT sources.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

VERSION = '1.19.0'
ASSETS = {
    'amd64': ('x86-64', 'f2cc2d1f8a2542799576e4c1cc61ed1f35c6a7dba2f375870e8500eab6fbfe66'),
    'arm64': ('arm-64', '8a54f1dc0f70ef4d9fa3037a29e8713d5580c461675fae9a5ba59b39010513c3'),
}
MAX_BYTES = 64 * 1024 * 1024
HOSTS = {'github.com', 'release-assets.githubusercontent.com',
         'objects.githubusercontent.com', 'github-releases.githubusercontent.com'}
ENV = {k:v for k,v in os.environ.items() if not k.startswith(('APT_', 'DPKG_', 'LD_', 'PYTHON')) and k not in ('ENV', 'BASH_ENV')}
ENV.update(PATH='/usr/sbin:/usr/bin:/sbin:/bin', LC_ALL='C', DEBIAN_FRONTEND='noninteractive')


def asset(arch):
    suffix, digest = ASSETS[arch]
    name = f'LocalSend-{VERSION}-linux-{suffix}.deb'
    return name, f'https://github.com/localsend/localsend/releases/download/v{VERSION}/{name}', digest


def validate_url(url):
    u = urllib.parse.urlsplit(url)
    if u.scheme != 'https' or u.hostname not in HOSTS or u.username or u.password or u.port not in (None, 443):
        raise ValueError('Unexpected LocalSend download redirect')


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def copy_verified(source, dest, digest, maximum=MAX_BYTES):
    h = hashlib.sha256(); size = 0; created = False
    try:
        with dest.open('xb') as f:
            created = True
            for block in iter(lambda: source.read(1024 * 1024), b''):
                size += len(block)
                if size > maximum:
                    raise ValueError('LocalSend DEB exceeds download limit')
                h.update(block); f.write(block)
            if not size or h.hexdigest() != digest:
                raise ValueError('LocalSend SHA256 mismatch')
    except BaseException:
        if created:
            dest.unlink(missing_ok=True)
        raise
    dest.chmod(0o644)
    return size


def download(arch, dest):
    name, url, digest = asset(arch)
    if dest.name != name or dest.exists() or dest.is_symlink():
        raise ValueError('Unexpected download destination')
    opener = urllib.request.build_opener(ReleaseRedirect())
    for attempt in range(3):
        try:
            validate_url(url)
            req = urllib.request.Request(url, headers={'User-Agent':'TabletOS-CI/LocalSend'})
            with opener.open(req, timeout=90) as response:
                validate_url(response.geturl())
                size = copy_verified(response, dest, digest)
            print(f'PASS: LocalSend upstream SHA256 {digest} ({size} bytes)', flush=True)
            return
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if attempt == 2:
                raise
            print(f'LocalSend download retry: {e}', flush=True)
            time.sleep(2 * (attempt + 1))


def run(args, capture=False):
    print('+', ' '.join(map(str,args)), flush=True)
    p = subprocess.run([str(x) for x in args], env=ENV, text=True, check=True,
                       stdout=subprocess.PIPE if capture else None)
    return p.stdout if capture else None


def validate_metadata(package, arch, version, expected_arch):
    # The upstream Flutter release has a build number; Debian packaging may
    # include that number and/or a Debian revision. The bytes are independently pinned.
    if package != 'localsend' or arch != expected_arch or not re.fullmatch(
            re.escape(VERSION) + r'(?:\+[0-9]+)?(?:-[A-Za-z0-9.+~]+)?', version):
        raise ValueError(f'Unexpected LocalSend DEB metadata: {package} {arch} {version}')


def validate_plan(plan, version):
    found = False
    for line in plan.splitlines():
        if line.startswith(('Remv ', 'Purg ')):
            raise ValueError('LocalSend plan would remove a package: ' + line)
        if not line.startswith('Inst '):
            continue
        m = re.fullmatch(r'Inst ([a-z0-9][a-z0-9+.-]*(?::[a-z0-9]+)?) (?:\[([^]]+)\] )?\((\S+)(?: [^\r\n]*)?\)', line)
        if not m:
            raise ValueError('Unrecognized APT install plan: ' + line)
        name, old, target = m.groups()
        if old is not None:
            raise ValueError('LocalSend would change an existing package: ' + line)
        if name.split(':',1)[0] == 'localsend':
            if found or target != version:
                raise ValueError('Wrong LocalSend version in APT plan')
            found = True
    if not found:
        raise ValueError('APT plan did not install the verified LocalSend package')


def install(root, arch):
    root = root.resolve(strict=True)
    # Rootfs builder already created a fresh tree with policy-rc.d and
    # authenticated Debian indexes; do not allow this helper on the host OS.
    if os.geteuid() != 0 or root == Path('/') or not (root/'usr/sbin/policy-rc.d').is_file():
        raise ValueError('LocalSend installer is restricted to a fresh CI rootfs')
    if (root/'usr/share/tabletos/version').read_text().strip() != '0.4.0':
        raise ValueError('Unknown TabletOS rootfs format')
    def target(*args, capture=False):
        return run(['/usr/sbin/chroot',root,*args],capture)
    suite = target('/bin/sh','-ec','. /etc/os-release; test "$ID" = debian; printf "%s" "$VERSION_CODENAME"',capture=True).strip()
    if suite not in ('trixie','forky') or target('/usr/bin/dpkg','--print-architecture',capture=True).strip()!=arch:
        raise ValueError('Unexpected Debian suite or architecture')
    if suite == 'forky' and (root/'usr/share/tabletos/distribution-suite').read_text().strip()!='forky':
        raise ValueError('Missing Forky build identity')
    name, _, digest = asset(arch)
    with tempfile.TemporaryDirectory(prefix='tabletos-localsend-',dir=root/'var/tmp') as tmp:
        stage=Path(tmp); stage.chmod(0o755)
        deb=stage/name
        download(arch,deb)
        values=[run(['/usr/bin/dpkg-deb','-f',deb,k],True).strip() for k in ('Package','Architecture','Version')]
        validate_metadata(*values,arch)
        version=values[2]
        local='/' + str(deb.relative_to(root))
        args=['--no-remove','--no-install-recommends','install',local]
        plan=target('/usr/bin/apt-get','-s',*args,capture=True)
        print(plan,flush=True); validate_plan(plan,version)
        target('/usr/bin/apt-get','-y',*args)
        installed=target('/usr/bin/dpkg-query','-W','-f=${db:Status-Status} ${Version}','localsend',capture=True).strip()
        if installed != 'installed '+version:
            raise RuntimeError('LocalSend installation not confirmed')
        files=target('/usr/bin/dpkg-query','-L','localsend',capture=True).splitlines()
        desktop=[p for p in files if p.startswith('/usr/share/applications/') and p.endswith('.desktop')]
        if len(desktop)!=1 or not (root/desktop[0].lstrip('/')).is_file():
            raise RuntimeError('LocalSend desktop entry missing')
        exe='/opt/localsend_app/localsend_app'
        if exe not in files:
            raise RuntimeError('LocalSend application executable missing')
        target('/usr/bin/test','-x',exe)
        linked=target('/usr/bin/ldd',exe,capture=True)
        print(linked,flush=True)
        if 'not found' in linked:
            raise RuntimeError('LocalSend missing dynamic libraries')
        target('/usr/bin/apt-get','check')
    print(f'PASS: LocalSend {version} installed on {suite}/{arch}; official desktop entry and ELF dependencies checked; SHA256 {digest}',flush=True)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('arch',choices=tuple(ASSETS))
    a=p.parse_args();install(a.root,a.arch)
