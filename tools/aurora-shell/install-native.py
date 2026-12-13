#!/usr/bin/env python3
"""Install the exact rebuilt Phosh package family into a fresh CI rootfs ONLY."""
import argparse
import ast
import hashlib
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
BASE='0.59.0-1'
VERSION=BASE+'+tabletosaurora080.2'
MARK='Aurora Shell 0.8.0-dev2 native app grid ready'
LOCAL_APT_OPTIONS=['--no-remove','--no-install-recommends','-o','Dir::Etc::sourcelist=/dev/null','-o','Dir::Etc::sourceparts=-','-o','Dir::Cache::pkgcache=','-o','Dir::Cache::srcpkgcache=','-o','Dpkg::Use-Pty=0']


def command(args,stream=False):
    env={**os.environ,'LC_ALL':'C','DEBIAN_FRONTEND':'noninteractive'}
    if stream:
        print('Executing:',repr(args),flush=True)
        subprocess.run(args,check=True,env=env)
        return ''
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',env=env)
    if p.returncode:
        print(p.stdout,file=sys.stderr,flush=True)
        p.check_returncode()
    return p.stdout


def diagnostics(root,run):
    # Read-only diagnostics; never configure or repair a failed rootfs in place.
    print('=== Failed Aurora rootfs transaction ===',file=sys.stderr,flush=True)
    for args in (('dpkg','--audit'),('dpkg-query','-W','-f=${Package}\t${Version}\t${db:Status-Status}\n','phosh','phosh-common','phosh-mobile-tweaks'),('df','-h','/','/var/tmp'),('apt-get','check')):
        try:print(run(*args),file=sys.stderr,flush=True)
        except (OSError,subprocess.SubprocessError) as err:print('Diagnostic failed:',err,file=sys.stderr,flush=True)
    for rel in ('var/log/apt/term.log','var/log/apt/history.log','var/log/dpkg.log'):
        try:
            with (root/rel).open('rb') as f:
                f.seek(max(0,f.seek(0,2)-65536));data=f.read().decode('utf-8','replace')
            print('=== '+rel+' (last 100 lines) ===',file=sys.stderr,flush=True)
            print('\n'.join(data.splitlines()[-100:]),file=sys.stderr,flush=True)
        except OSError as err:print('Diagnostic log unavailable:',rel,err,file=sys.stderr,flush=True)


def choose(installed,available):
    """All installed packages from the source 'phosh', no removals or new package names."""
    expected={}
    for line in installed.splitlines():
        fields=line.split('\t')
        if len(fields)!=5:raise ValueError('Malformed dpkg status row')
        name,status,source,sourcever,arch=fields
        if status!='installed' or source!='phosh':continue
        if sourcever!=BASE:raise ValueError(f'Installed source {name}={sourcever}; expected {BASE}')
        if arch not in ('amd64','all') or not re.fullmatch(r'[a-z0-9][a-z0-9+.-]*',name):raise ValueError('Unsupported installed package '+name)
        expected[name]=arch
    if not {'phosh','phosh-common'}.issubset(expected):raise ValueError('Missing base Phosh package family')
    result=[]
    for n,a in sorted(expected.items()):
        if (n,a) not in available:raise ValueError('Missing rebuilt sibling '+n)
        result.append(available[n,a])
    return expected,result


def verify_plan(plan,expected):
    names=[]
    for line in plan.splitlines():
        if line.startswith(('Remv ','Purg ')):raise ValueError('Unexpected removal in APT plan')
        if line.startswith('Inst '):
            m=re.match(r'Inst ([^ ]+)(?: \[[^]]+\])? \(([^ ]+)',line)
            if not m:raise ValueError('Unknown APT plan format: '+line)
            name=m[1].removesuffix(':amd64')
            if name not in expected or m[2]!=VERSION:raise ValueError('Unexpected APT change: '+line)
            names.append(name)
        elif line.startswith('Conf '):
            m=re.match(r'Conf ([^ ]+) \(([^ ]+)',line)
            if not m or m[1].removesuffix(':amd64') not in expected or m[2]!=VERSION:
                raise ValueError('Unexpected APT configuration: '+line)
    if sorted(names)!=sorted(expected):raise ValueError('APT plan did not upgrade exactly the expected family')


def dock_defaults(root):
    # XDG precedence: the 0.7.21 native Google catalog is installed in /usr/local/share.
    appdirs=(root/'usr/local/share/applications',root/'usr/share/applications')
    groups=(('brave-browser.desktop',),('thunar.desktop','org.xfce.Thunar.desktop'),('tabletos-google-gmail.desktop',),('tabletos-google-drive.desktop',),('tabletos-youtube.desktop',),('tabletos-update.desktop',))
    ids=[]
    for group in groups:
        found=next((x for x in group if any((apps/x).is_file() for apps in appdirs)),None)
        if found is None:raise ValueError('Missing dock desktop entry: '+str(group))
        ids.append(found)
    return ids


def install(root,packages):
    root=root.resolve();packages=packages.resolve()
    if os.geteuid()!=0 or root==Path('/') or not os.environ.get('GITHUB_RUN_ID','').isdigit():raise ValueError('Fresh GitHub Actions rootfs only')
    if (root/'usr/share/tabletos/image-version').read_text().strip()!='0.7.1' or (root/'usr/share/tabletos/distribution-suite').read_text().strip()!='forky':raise ValueError('Expected Forky image ABI 0.7.1')
    if (root/'usr/share/tabletos/shell-version').read_text().strip()!='0.7.21':raise ValueError('Unexpected companion shell version')
    def run(*a,stream=False):return command(['chroot',str(root),*a],stream=stream)
    # Exact artifact inventory and checksums. No package is selected by filename alone.
    listed={}
    for line in (packages/'SHA256SUMS').read_text().splitlines():
        m=re.fullmatch(r'([a-f0-9]{64})  ([a-zA-Z0-9_.+~-]+\.deb)',line)
        if not m or m[2] in listed:raise ValueError('Malformed package manifest')
        listed[m[2]]=m[1]
    if not listed or set(listed)!={p.name for p in packages.glob('*.deb')}:raise ValueError('Package inventory mismatch')
    available={}
    for name,digest in sorted(listed.items()):
        p=packages/name
        if p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('Checksum mismatch '+name)
        vals=[command(['dpkg-deb','-f',str(p),k]).strip() for k in ('Package','Architecture','Version','Source')]
        n,a,v,s=vals
        if v!=VERSION or (s and s.split()[0]!='phosh') or (not s and n!='phosh') or a not in ('amd64','all') or (n,a) in available:raise ValueError('Unexpected package metadata '+name)
        available[n,a]=p
    fmt='${Package}\t${db:Status-Status}\t${source:Package}\t${source:Version}\t${Architecture}\n'
    if run('dpkg','--audit').strip():raise ValueError('Incomplete dpkg transaction before Aurora install')
    expected,selected=choose(run('dpkg-query','-W','-f='+fmt),available)
    temp=Path(tempfile.mkdtemp(prefix='aurora-native-',dir=root/'var/tmp'))
    try:
        temp.chmod(0o755)
        args=[]
        for p in selected:
            dst=temp/p.name;shutil.copyfile(p,dst);dst.chmod(0o644);args.append('/'+str(dst.relative_to(root)))
        # --no-download breaks local-DEB acquisition on APT 3.x. Disable
        # repository sources and binary caches only for this exact transaction.
        apt=['apt-get',*LOCAL_APT_OPTIONS]
        plan=run(*apt,'-s','install',*args);print(plan);verify_plan(plan,expected)
        # Package maintainer scripts already supplied by Debian. No modifications
        # to PAM, lockscreen, or vendor unit; inhibit service starts in the image.
        policy=root/'usr/sbin/policy-rc.d'
        if policy.exists() or policy.is_symlink():raise ValueError('Existing policy-rc.d: review CI rootfs policy')
        policy.write_text('#!/bin/sh\nexit 101\n');policy.chmod(0o755)
        try:run(*apt,'-y','install',*args,stream=True)
        except (OSError,subprocess.SubprocessError):
            diagnostics(root,run)
            raise
        finally:policy.unlink()
        for n in expected:
            if run('dpkg-query','-W','-f=${Version}',n).strip()!=VERSION:raise ValueError('Rebuilt version mismatch '+n)
        if run('dpkg','--audit').strip():raise ValueError('Incomplete dpkg transaction')
        run('apt-get','check')
        if MARK.encode() not in (root/'usr/libexec/phosh').read_bytes():raise ValueError('Native binary marker absent')
        # Fresh image only: native favorites are already editable in Phosh.
        ids=dock_defaults(root)
        override=root/'usr/share/glib-2.0/schemas/99-z-tabletos-aurora-dock.gschema.override'
        data='[mobi.phosh.shell]\nfavorites='+repr(ids)+'\n'
        if override.exists() or override.is_symlink():raise ValueError('Conflicting dock defaults')
        override.write_text(data)
        run('glib-compile-schemas','--strict','/usr/share/glib-2.0/schemas')
        value=run('env','GSETTINGS_BACKEND=memory','XDG_CURRENT_DESKTOP=Phosh','gsettings','get','mobi.phosh.shell','favorites').strip()
        if ast.literal_eval(value)!=ids:raise ValueError('Native dock defaults not verified')
        # Preserve existing build metadata/installer ABI; explicit lab marker only.
        (root/'usr/share/tabletos/aurora-native-version').write_text('0.8.0-dev2\n')
        menu=runpy.run_path(str(Path(__file__).resolve().parent/'live-menu/deploy.py'))
        menu['deploy'](root)
        (root/'usr/share/tabletos-packages.tsv').write_text(run('dpkg-query','-W','-f=${Package}\t${Version}\n'))
        print('PASS: native Aurora installed, exact Phosh family, no other package changes')
    finally:shutil.rmtree(temp)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('root',type=Path);p.add_argument('packages',type=Path);a=p.parse_args();install(a.root,a.packages)
