#!/usr/bin/python3 -I
"""TabletOS 0.7.0 RC: build/test exact graphical package transactions, offline upgrade and recovery.

This never upgrades Debian, edits APT sources on a real device, or touches a block device.
The lab's assemble operation runs only inside a disposable image chroot in GitHub CI.
"""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

TARGET = '0.59.0-1+tabletos13.1'
# AURORA_070_RC4_XKB_COHERENCE: match the build-time signed Debian backport.
XKB_BACKPORT_VERSION = '1.13.1-1~bpo13+1'
XKB_RUNTIME_REQUIRED = ('libxkbcommon0','libxkbregistry0','libxkbcommon-x11-0')
XKB_RUNTIME_OPTIONAL = ('libxkbcommon-tools',)
# AURORA_070_RC8_DCONF_BACKPORT: keep the library, writer and backend in sync.
DCONF_BACKPORT_VERSION = '51.0-2+tabletos13.1'
DCONF_RUNTIME_REQUIRED = ('libdconf1','dconf-service','dconf-gsettings-backend')
DCONF_RUNTIME_OPTIONAL = ('dconf-cli',)
STATE = Path('/var/lib/tabletos/phosh-070-rollback')
APT = '/usr/bin/apt-get'
PKG = re.compile(r'[a-z0-9][a-z0-9+.-]*\Z')
VER = re.compile(r'[A-Za-z0-9.+:~_-]+\Z')
FILE = re.compile(r'[A-Za-z0-9.+_%~-]+\.deb\Z')
ENV = {k:v for k,v in os.environ.items() if not k.startswith(('APT_', 'DPKG_', 'LD_', 'PYTHON')) and k not in ('BASH_ENV', 'ENV')}
ENV.update(PATH='/usr/sbin:/usr/bin:/sbin:/bin', LC_ALL='C', DEBIAN_FRONTEND='noninteractive')
# AURORA_070_RC12_DESKTOP_FAMILY
RC12_REQUIRED = {
    'phosh-mobile-settings': TARGET,
    'libpms-1.0-0': TARGET,
    'libpms-1.0-common': TARGET,
    'phosh-osk-stevia': TARGET,
    'phosh-osk-stevia-common': TARGET,
    'gnome-settings-daemon': '51.0-2+tabletos13.1',
    'gnome-settings-daemon-common': '51.0-2+tabletos13.1',
    'libnotify4': '0.8.9-1+tabletos13.1',
    'libcellbroadcast-0.0-0': '0.0.3-2+tabletos13.1',
    'libdisplay-info3': '0.3.0-1+tabletos13.1',
}
# Deliberately exact names, not an unrestricted GTK/GNOME/Rust prefix.
# Optional stable dependencies may only enter via the validated APT plan.
RC12_ALLOWED = set(RC12_REQUIRED) | {
    'xdg-desktop-portal-phosh',  # signed Debian stable portal only in RC14
    'gir1.2-pms-1.0', 'gir1.2-notify-0.7', 'libnotify-bin',
    'cellbroadcastd', 'cellbroadcastd-common',
    'libyaml-0-2', 'libgovarnam1', 'libhunspell-1.7-0',
    'libpresage1v5', 'libuim8', 'libuim-data', 'libuim-custom2',
    'libuim-scm0', 'libuim-plugins', 'libgcroots0',
}


# AURORA_070_RC14_STABLE_PORTAL
RC14_PORTAL = 'xdg-desktop-portal-phosh'
RC14_PORTAL_VERSION = '0.46.0-2'


def verify_rc14_portal(baseline, ops):
    actual = ops[RC14_PORTAL][1] if RC14_PORTAL in ops else baseline.get(RC14_PORTAL)
    if actual != RC14_PORTAL_VERSION:
        raise RuntimeError(f'RC14 stable portal mismatch: {actual!r}; expected {RC14_PORTAL_VERSION}')


def select_rc14_portal(baseline, targets):
    # Do not silently downgrade an already newer portal, nor accept a locally
    # rebuilt portal under the stable version. Assembly downloads the exact
    # Debian package through the authenticated configured APT sources.
    old = baseline.get(RC14_PORTAL)
    if old is not None and old != RC14_PORTAL_VERSION:
        raise RuntimeError(f'RC14 requires stable portal baseline {RC14_PORTAL_VERSION}, found {old}')
    if RC14_PORTAL in targets:
        raise RuntimeError('Unexpected locally built portal; RC14 uses Debian stable')
    targets[RC14_PORTAL] = RC14_PORTAL_VERSION


def require_rc12_targets(targets):
    for name,version in RC12_REQUIRED.items():
        if targets.get(name) != version:
            raise RuntimeError('Missing exact RC12 runtime build: '+name+'='+version)


# Deliberately narrow. New dependencies outside this list require human review.
EXACT = {'phosh','phosh-common','phosh-mobile-tweaks','phosh-plugins','phoc',
         'libxcb-errors0','libqrcodegen1','callaudiod','libcallaudio-tools',
         'feedbackd','feedbackd-common','libgmobile-common','gir1.2-gm-0',
         'gir1.2-phosh-0','libliftoff0','libdisplay-info2','libdisplay-info3',
         'wayland-protocols','libevdocument3-4t64','libevview3-3t64',
         *DCONF_RUNTIME_REQUIRED,*DCONF_RUNTIME_OPTIONAL}
PREFIX = ('libphosh-','libgmobile','libdrm','libpixman-','libwayland-',
          'libxkbcommon','libxkbregistry','libcallaudio-','libfeedback-',
          'libdisplay-info','libevdocument','libevview','libportal-','libwlroots-')

def allowed(name):
    if not isinstance(name,str) or not PKG.fullmatch(name): return False
    if name.endswith(('-dev','-doc','-dbgsym','-udeb','-examples','-tests')): return False
    return name in EXACT or name in RC12_ALLOWED or name.startswith(PREFIX)

def run(args, capture=False, cwd=None):
    print('+', ' '.join(map(str,args)), file=sys.stderr, flush=True)
    try:
        q = subprocess.run([str(x) for x in args], cwd=cwd, env=ENV, check=True,
                           text=True, stdout=subprocess.PIPE if capture else None)
    except subprocess.CalledProcessError as exc:
        # Never discard the solver's stdout on failure (also useful offline).
        if capture and exc.stdout: print(exc.stdout, file=sys.stderr, flush=True)
        raise
    return q.stdout if capture else None

def name_only(name):
    bits = name.split(':')
    if len(bits)>2 or (len(bits)==2 and bits[1] not in ('amd64','all')) or not PKG.fullmatch(bits[0]):
        raise ValueError('Unexpected package name/architecture: '+name)
    return bits[0]

def plan_ops(text, rollback=False):
    """Only parse APT operations. Reject removals except during explicit rollback."""
    ops = {}
    for line in text.splitlines():
        if line.startswith(('Remv ', 'Purg ')):
            if not rollback or line.startswith('Purg '): raise RuntimeError('APT removal prohibited: '+line)
            m = re.match(r'^Remv (\S+) \[([^]]+)\]', line)
            if not m: raise ValueError('Cannot parse: '+line)
            name, old, new = name_only(m[1]), m[2], None
        elif line.startswith('Inst '):
            m = re.match(r'^Inst (\S+) (?:\[([^]]+)\] )?\(([^\s()]+)', line)
            if not m: raise ValueError('Cannot parse: '+line)
            name, old, new = name_only(m[1]), m[2], m[3]
        else: continue
        if not allowed(name) or name in ops or any(v is not None and not VER.fullmatch(v) for v in (old,new)):
            raise RuntimeError('Unapproved package operation: '+line)
        ops[name] = (old,new)
    return ops

def installed():
    data = run(['/usr/bin/dpkg-query','-W','-f=${binary:Package}\t${Version}\t${db:Status-Status}\n'], True)
    result = {}
    for line in data.splitlines():
        name, version, status = line.split('\t')
        if status != 'installed': continue
        # Non-native foreign packages are irrelevant and may never be changed.
        if ':' in name and not name.endswith(':amd64'): continue
        result[name_only(name)] = version
    return result

def sha(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def deb_fields(path):
    def field(key): return run(['/usr/bin/dpkg-deb','-f',path,key], True).strip()
    name, version, arch = field('Package'), field('Version'), field('Architecture')
    if not allowed(name) or not VER.fullmatch(version) or arch not in ('all','amd64'):
        raise ValueError('Unapproved DEB metadata: '+str(path))
    if field('Essential').lower() == 'yes' or field('Protected').lower() == 'yes':
        raise ValueError('Essential/protected DEB: '+name)
    return name, version, arch

def metadata(path):
    if path.is_symlink() or not path.is_file() or not FILE.fullmatch(path.name):
        raise ValueError('Invalid DEB file: '+str(path))
    name, ver, arch = deb_fields(path)
    size=path.stat().st_size
    if not 0<size<=128*1024**2: raise ValueError('Unexpected package size')
    return {'file':path.name,'name':name,'version':ver,'arch':arch,'size':size,'sha256':sha(path)}

def verified(folder, item):
    if not isinstance(item,dict) or not FILE.fullmatch(str(item.get('file',''))):
        raise ValueError('Invalid package filename')
    p=folder/item['file']
    if metadata(p)!=item: raise ValueError('DEB checksum/metadata mismatch: '+p.name)
    return p

def write_json(path, obj):
    tmp=path.with_suffix('.tmp')
    with tmp.open('x') as f:
        json.dump(obj,f,indent=2,sort_keys=True);f.write('\n');f.flush();os.fsync(f.fileno())
    tmp.replace(path)
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)

def read_manifest(bundle, require_vm=True):
    p=bundle/'manifest.json'
    if p.is_symlink() or p.stat().st_size>256*1024: raise ValueError('Invalid manifest')
    data=json.loads(p.read_text())
    if data.get('schema')!=1 or data.get('channel')!='phosh-070-rc' or data.get('target')!=TARGET:
        raise ValueError('Wrong graphics update channel/version')
    if require_vm:
        mark=bundle/'VM-PASSED.json'
        if mark.is_symlink() or mark.stat().st_size>4096: raise ValueError('Missing VM gate')
        gate=json.loads(mark.read_text())
        if gate.get('manifest_sha256')!=sha(p) or gate.get('target')!=TARGET or gate.get('result')!='PASS':
            raise ValueError('No matching successful VM gate')
    entries=data.get('packages')
    if not isinstance(entries,list) or not 1<=len(entries)<=60: raise ValueError('Unexpected package count')
    expected={}; files=set(); total=0
    for e in entries:
        if not isinstance(e,dict) or set(e)!={'name','old','new','backup'}: raise ValueError('Malformed package entry')
        name=e['name']; new=e['new']; old=e['old']; backup=e['backup']
        if not allowed(name) or name in expected or not isinstance(new,dict) or new.get('name')!=name:
            raise ValueError('Unapproved/duplicate package')
        if old is not None and (not isinstance(old,str) or not VER.fullmatch(old)):
            raise ValueError('Invalid original version')
        if old==new.get('version'): raise ValueError('No-op entry')
        if old is not None and (not isinstance(backup,dict) or backup.get('name')!=name or backup.get('version')!=old):
            raise ValueError('Missing exact rollback package: '+name)
        if old is None and backup is not None: raise ValueError('Unexpected rollback package')
        for folder,item in ((bundle/'new',new),(bundle/'old',backup)):
            if item is None:continue
            v=verified(folder,item);key=str(v)
            if key in files:raise ValueError('Duplicate DEB')
            files.add(key);total+=item['size']
        expected[name]=(old,new['version'])
    if total>512*1024**2:raise ValueError('Bundle too large')
    if any(expected.get(n,(None,None))[1]!=TARGET for n in ('phosh','phoc')):
        raise ValueError('Both exact new versions required')
    return data,expected,total

def compare(actual,expected):
    if actual!=expected:
        raise RuntimeError('APT plan differs from approved transaction.\nExpected: '+str(expected)+'\nActual: '+str(actual))

def simulate(args, expected, rollback=False):
    out=run([APT,'-s',*args],True);print(out,flush=True)
    compare(plan_ops(out,rollback),expected)

def current_matches(expected, after=False):
    actual=installed()
    for name,pair in expected.items():
        want=pair[1 if after else 0]
        if actual.get(name)!=want:
            raise RuntimeError(f'{name}: installed {actual.get(name)!r}, expected {want!r}. RC baseline mismatch; no package changes.')

def apt_args(bundle,data,rollback=False):
    if rollback:
        files=[str((bundle/'old'/e['backup']['file']).resolve()) for e in data['packages'] if e['old'] is not None]
        files += [e['name']+'-' for e in data['packages'] if e['old'] is None]
        return ['--no-download','--allow-downgrades','--no-install-recommends','install',*files]
    return ['--no-download','--no-remove','--no-install-recommends','install',*[str((bundle/'new'/e['new']['file']).resolve()) for e in data['packages']]]

def check_device(lab=False):
    info=Path('/etc/os-release').read_text()
    if not re.search(r'^VERSION_CODENAME=trixie\s*$',info,re.M) or run(['/usr/bin/dpkg','--print-architecture'],True).strip()!='amd64':
        raise RuntimeError('Only Debian 13 amd64')
    p=Path('/usr/share/tabletos')
    if (p/'version').read_text().strip()!='0.4.0' or (p/'image-version').read_text().strip()!='0.6.6' or not re.fullmatch(r'6\.12\.\d+-tabletos-miix-p\d+', (p/'miix-performance-kernel').read_text().strip()):
        raise RuntimeError('Miix Performance image required')
    v=(p/'shell-version').read_text().strip()
    run(['/usr/bin/dpkg','--compare-versions',v,'ge','0.6.15'])
    if not lab:
        tty=os.ttyname(0) if os.isatty(0) else ''
        if not re.fullmatch(r'/dev/tty[1-6]',tty):raise RuntimeError('Use a physical text console (Ctrl+Alt+F3), not a GTK terminal')
        for unit in ('greetd.service','phosh.service'):
            q=subprocess.run(['/usr/bin/systemctl','is-active',unit],env=ENV,text=True,capture_output=True)
            if q.stdout.strip() not in ('inactive','failed','unknown'):raise RuntimeError('Stop graphical session first: sudo systemctl stop greetd')
    if run(['/usr/bin/dpkg','--audit'],True).strip():raise RuntimeError('DPKG needs repair before this RC')

def approve(lab,word):
    if not lab and input('Type '+word+' to continue: ').strip()!=word:raise RuntimeError('Cancelled')

def safe_copy(bundle, dest, data, lab):
    dest.mkdir(mode=0o700)
    for sub in ('new','old'): (dest/sub).mkdir(mode=0o700)
    for e in data['packages']:
        for sub,item in (('new',e['new']),('old',e['backup'])):
            if item:
                shutil.copyfile(verified(bundle/sub,item),dest/sub/item['file'])
                verified(dest/sub,item)
    shutil.copyfile(bundle/'manifest.json',dest/'manifest.json')
    if not lab:shutil.copyfile(bundle/'VM-PASSED.json',dest/'VM-PASSED.json')
    shutil.copyfile(Path(__file__).resolve(),dest/'recover.py');(dest/'recover.py').chmod(0o700)
    # The independent staged copy is verified again before invoking APT as root.
    return read_manifest(dest,not lab)

def apply(bundle,lab=False,check=False):
    check_device(lab)
    data,expected,total=read_manifest(bundle,not lab)
    current_matches(expected)
    verify_dconf_plan(installed(),expected)
    verify_wayland_plan(installed(),expected)
    verify_rc14_portal(installed(),expected)
    for name,(old,new) in expected.items():
        if old:run(['/usr/bin/dpkg','--compare-versions',new,'gt',old])
    if shutil.disk_usage('/').free<max(2*1024**3,total*3+512*1024**2):raise RuntimeError('At least 2 GiB free required for graphics RC and rollback')
    if check:
        simulate(apt_args(bundle,data),expected)
        print('PASS: offline APT plan (nothing installed)');return
    if STATE.exists() or STATE.is_symlink():raise RuntimeError('Existing rollback state: '+str(STATE))
    approve(lab,'INSTALL')
    STATE.parent.mkdir(parents=True,exist_ok=True)
    data2,expected2,_=safe_copy(bundle,STATE,data,lab)
    compare(expected2,expected)
    if data2!=data:raise RuntimeError('Manifest changed during staging')
    args=apt_args(STATE,data2)
    current_matches(expected);verify_dconf_plan(installed(),expected);simulate(args,expected)
    verify_wayland_plan(installed(),expected)
    verify_rc14_portal(installed(),expected)
    # Store rollback information before APT changes anything. No network downloads.
    write_json(STATE/'transaction.json',{'phase':'prepared','target':TARGET})
    run([APT,'-y',*args])
    current_matches(expected,True);verify_dconf_plan(installed(),{});run([APT,'check'])
    verify_wayland_plan(installed(),{})
    verify_rc14_portal(installed(),{})
    write_json(STATE/'transaction.json',{'phase':'installed','target':TARGET})
    print('PASS: installed exact Phosh/Phoc RC; reboot manually. Rollback: sudo python3 '+str(STATE/'recover.py')+' rollback')

def rollback(lab=False):
    check_device(lab)
    if not STATE.is_dir() or STATE.is_symlink():raise RuntimeError('No rollback directory')
    if STATE.stat().st_uid!=0 or STATE.stat().st_mode & 0o077:raise RuntimeError('Unsafe rollback directory')
    data,forward,_=read_manifest(STATE,not lab)
    # Initial RC supports verified completed transaction rollback only. For a
    # partial dpkg failure use the spare original SD, not a blind forced downgrade.
    current_matches(forward,True)
    inverse={n:(v[1],v[0]) for n,v in forward.items()}
    args=apt_args(STATE,data,True)
    simulate(args,inverse,True);approve(lab,'ROLLBACK');simulate(args,inverse,True)
    run([APT,'-y',*args]);current_matches(forward);run([APT,'check'])
    write_json(STATE/'transaction.json',{'phase':'rolled-back','target':TARGET})
    # Keep recovery files; explicit operator cleanup after successful rollback.
    print('PASS: original package versions restored. Restart manually. Backup retained at '+str(STATE))

def download(name,version,folder):
    with tempfile.TemporaryDirectory(prefix='phosh-download-') as tmp:
        d=Path(tmp);run([APT,'download',name+'='+version],cwd=d)
        files=list(d.glob('*.deb'))
        if len(files)!=1:raise RuntimeError('Cannot retrieve exact DEB: '+name+'='+version)
        item=metadata(files[0]);
        if item['name']!=name or item['version']!=version:raise RuntimeError('Downloaded wrong package')
        dest=folder/item['file'];shutil.copyfile(files[0],dest);verified(folder,item)
        return item

def xkb_targets(baseline):
    # No -dev packages on the tablet. Keep the three coupled runtime libraries
    # coherent, plus the command-line tools only if they were already installed.
    return {n:XKB_BACKPORT_VERSION for n in XKB_RUNTIME_REQUIRED+XKB_RUNTIME_OPTIONAL
            if n in XKB_RUNTIME_REQUIRED or n in baseline}


def verify_xkb_plan(baseline,targets,ops):
    # APT may omit an already installed exact version from its transaction.
    # Require the final package family to match, whether changed or unchanged.
    for n,v in targets.items():
        actual=ops[n][1] if n in ops else baseline.get(n)
        if actual!=v:raise RuntimeError('XKB plan version mismatch: '+n)


def dconf_targets(baseline):
    # The backend and writer are runtime siblings, not just build dependencies.
    return {n:DCONF_BACKPORT_VERSION for n in DCONF_RUNTIME_REQUIRED+DCONF_RUNTIME_OPTIONAL
            if n in DCONF_RUNTIME_REQUIRED or n in baseline}


def verify_dconf_plan(baseline,ops):
    # Also validate an optional CLI if the solver newly introduces it.
    for n,v in dconf_targets({**baseline,**ops}).items():
        actual=ops[n][1] if n in ops else baseline.get(n)
        if actual!=v:raise RuntimeError('DConf plan version mismatch: '+n)


# RC10_WAYLAND_RUNTIME
WAYLAND_VERSION = '1.26.0-1~bpo13+1'
WAYLAND_REQUIRED = ('libwayland-server0', 'libwayland-client0')
WAYLAND_OPTIONAL = ('libwayland-cursor0', 'libwayland-egl1', 'libwayland-bin')

def wayland_targets(baseline):
    return {n: WAYLAND_VERSION for n in WAYLAND_REQUIRED + WAYLAND_OPTIONAL
            if n in WAYLAND_REQUIRED or n in baseline}

def verify_wayland_plan(baseline, ops):
    for n,v in wayland_targets({**baseline, **ops}).items():
        actual = ops[n][1] if n in ops else baseline.get(n)
        if actual != v:
            raise RuntimeError('Wayland plan version mismatch: '+n)

# AURORA_070_RC11_APT_NO_REMOVE
# These helpers are used exclusively by assemble() in the disposable CI image.
# An unrestricted diagnostic is ALWAYS a simulation; its plan is never used
# as an approved transaction. Actual install, offline checks and rollback keep
# their original safeguards.
def lab_apt_probe(targets, solver=None, strict=True, keep=None):
    if solver not in (None, 'internal', '3.0'):
        raise ValueError('Unknown APT solver')
    selected = dict(targets)
    for name,version in (keep or {}).items():
        if name in selected and selected[name] != version:
            raise ValueError('Conflicting keep target: '+name)
        selected[name] = version
    for n,v in selected.items():
        if not PKG.fullmatch(n) or not VER.fullmatch(v):
            raise ValueError('Invalid package/version selector')
    args = [APT, '-s', '--no-install-recommends']
    if strict: args.append('--no-remove')
    else: args += ['-o', 'APT::Get::Remove=true']
    if solver is not None: args += ['--solver', solver]
    args += ['install', *[n+'='+v for n,v in sorted(selected.items())]]
    print('+', ' '.join(args), file=sys.stderr, flush=True)
    try:
        q = subprocess.run(args, env=ENV, check=False, text=True,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=180)
    except subprocess.TimeoutExpired as exc:
        raw=exc.stdout or ''
        if isinstance(raw,bytes):raw=raw.decode('utf-8','replace')
        print(raw,flush=True)
        print('APT simulation timed out',file=sys.stderr,flush=True)
        return 124,raw
    output = q.stdout or ''
    print(output,flush=True)
    return q.returncode,output


def checked_assembly_plan(output, baseline, targets):
    # Reject every removal, purge, unknown package, architecture and duplicate.
    ops=plan_ops(output)
    for n,(old,new) in ops.items():
        if baseline.get(n)!=old or new is None:
            raise RuntimeError('APT baseline differs: '+n)
    for n,v in targets.items():
        actual=ops[n][1] if n in ops else baseline.get(n)
        if actual!=v:raise RuntimeError('APT target not satisfied: '+n)
    return ops


def diagnostic_removals(output):
    # Read-only diagnostic extraction; do NOT call plan_ops(rollback=True).
    # A proposed removal of a foreign-architecture or unknown package is
    # logged but not eligible for an automated exact-version retry.
    names=set()
    for line in output.splitlines():
        if not line.startswith(('Remv ', 'Purg ')):continue
        print('APT_PROPOSED_REMOVAL:',line,flush=True)
        try:names.add(name_only(line.split()[1]))
        except (ValueError,IndexError):continue
    return names


def report_apt_conflicts(names,baseline,targets):
    print('=== APT conflict diagnostics (read only) ===',flush=True)
    def report(args):
        try:
            q=subprocess.run(args,env=ENV,check=False,text=True,stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT,timeout=30)
            print('+', ' '.join(args),flush=True);print(q.stdout or '',flush=True)
        except (OSError,subprocess.TimeoutExpired) as exc:
            print('Diagnostic unavailable:',exc,flush=True)
    # Always print the key package candidates; also inspect proposed removals.
    packages=sorted(set(names)|{'phosh','phoc','phosh-common','phosh-mobile-tweaks',
                                'phosh-mobile-settings','squeekboard','libwayland-server0'})
    report(['/usr/bin/apt-cache','policy',*packages[:32]])
    for n in sorted(names)[:20]:
        if n not in baseline:continue
        report(['/usr/bin/dpkg-query','-W',
                '-f=${binary:Package} ${Version}\nDepends: ${Depends}\nPre-Depends: ${Pre-Depends}\nBreaks: ${Breaks}\nConflicts: ${Conflicts}\n',n])
        report(['/usr/bin/apt-cache','rdepends','--installed',n])
    for n in ('phosh','phoc','phosh-common','phosh-mobile-tweaks'):
        if n in targets:report(['/usr/bin/apt-cache','show',n+'='+targets[n]])
    print('=== End APT conflict diagnostics ===',flush=True)


def resolve_assembly_plan(baseline,targets):
    # Try normal and alternative solvers with exactly the same strict safety
    # rules. The only possible return is a validated no-removal transaction.
    def strict_attempt(solver,keep=None):
        rc,output=lab_apt_probe(targets,solver,True,keep)
        if rc:return None
        try:return checked_assembly_plan(output,baseline,{**targets,**(keep or {})})
        except (RuntimeError,ValueError) as exc:
            print('Rejected APT plan:',exc,flush=True);return None
    for solver in (None,'3.0','internal'):
        ops=strict_attempt(solver)
        if ops is not None:
            print('PASS: strict no-removal solver:',solver or 'default',flush=True)
            return ops
    # If both solvers want removals, inspect the raw simulation and attempt
    # to preserve those exact installed versions. Never change the allowlist.
    all_removed=set()
    for solver in ('3.0','internal'):
        print('=== APT diagnostic simulation:',solver,'===',flush=True)
        _,output=lab_apt_probe(targets,solver,False)
        removed=diagnostic_removals(output);all_removed.update(removed)
        if not removed or len(removed)>20:continue
        if any(n not in baseline or n in targets for n in removed):continue
        keep={n:baseline[n] for n in sorted(removed)}
        print('Retrying while keeping exact installed versions:',keep,flush=True)
        ops=strict_attempt(solver,keep)
        if ops is not None:
            print('PASS: strict no-removal plan with explicit keep versions',flush=True)
            return ops
    report_apt_conflicts(all_removed,baseline,targets)
    raise RuntimeError('No approved removal-free APT plan; see APT_PROPOSED_REMOVAL and conflict diagnostics. No packages changed.')


def assemble(repo,bundle):
    """Run against the ACTUAL disposable Miix rootfs with CI-only APT repo configured."""
    check_device(True)
    baseline=installed();targets={};dconf=dconf_targets(baseline)
    for f in sorted(repo.glob('*.deb')):
        # Skip build-only packages before invoking strict metadata validator.
        name=run(['/usr/bin/dpkg-deb','-f',f,'Package'],True).strip()
        if not allowed(name) or (name not in baseline and name not in ('phosh','phoc') and name not in dconf and name not in RC12_REQUIRED):continue
        item=metadata(f)
        if name in targets:raise RuntimeError('Ambiguous locally built package: '+name)
        targets[name]=item['version']
    if targets.get('phosh')!=TARGET or targets.get('phoc')!=TARGET:raise RuntimeError('Missing source build targets')
    require_rc12_targets(targets)
    select_rc14_portal(baseline,targets)
    for n,v in dconf.items():
        if targets.get(n)!=v:raise RuntimeError('Missing exact DConf source rebuild: '+n)
    # Only in the disposable lab: exact official backport packages are resolved
    # with authenticated APT indexes and recorded in the existing offline bundle.
    # Do not change the live tablet's APT sources or global pinning.
    xkb=xkb_targets(baseline)
    for n,v in xkb.items():
        if n in targets and targets[n]!=v:raise RuntimeError('Conflicting local XKB build: '+n)
        targets[n]=v
    for n,v in wayland_targets(baseline).items():
        if n in targets and targets[n]!=v:raise RuntimeError('Conflicting local Wayland build: '+n)
        targets[n]=v
    ops=resolve_assembly_plan(baseline,targets)
    verify_rc14_portal(baseline,ops)
    verify_xkb_plan(baseline,xkb,ops)
    verify_wayland_plan(baseline,ops)
    verify_dconf_plan(baseline,ops)
    if any(ops.get(n,(None,None))[1]!=TARGET for n in ('phosh','phoc')):raise RuntimeError('No target upgrade in plan')
    bundle.mkdir();(bundle/'new').mkdir();(bundle/'old').mkdir();entries=[]
    for n,(old,new) in sorted(ops.items()):
        if baseline.get(n)!=old:raise RuntimeError('APT baseline differs: '+n)
        if old:run(['/usr/bin/dpkg','--compare-versions',new,'gt',old])
        entries.append({'name':n,'old':old,'new':download(n,new,bundle/'new'),'backup':download(n,old,bundle/'old') if old else None})
    data={'schema':1,'channel':'phosh-070-rc','target':TARGET,'packages':entries}
    write_json(bundle/'manifest.json',data);read_manifest(bundle,False)
    shutil.copyfile(Path(__file__).resolve(),bundle/'phosh-update.py')
    print('PASS: exact forward and offline rollback DEBs assembled')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['plan','apply','rollback','assemble']);p.add_argument('bundle',type=Path,nargs='?');p.add_argument('--repo',type=Path);p.add_argument('--lab',action='store_true',help=argparse.SUPPRESS);a=p.parse_args()
    if os.geteuid()!=0:raise RuntimeError('Run as root from text console')
    if a.lab and not Path('/var/tmp/tabletos-phosh-ci-only').is_file():raise RuntimeError('Lab mode only inside disposable CI image')
    if a.action=='assemble' and not a.lab:raise RuntimeError('assemble is a CI-only action')
    if a.action!='rollback' and not a.bundle:raise ValueError('Bundle directory required')
    if a.action=='assemble' and not a.repo:raise ValueError('Local source-built package repository required')
    lock=Path('/run/lock/tabletos-update.lock');lock.parent.mkdir(parents=True,exist_ok=True)
    with lock.open('a') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if a.action=='assemble':assemble(a.repo.resolve(),a.bundle.resolve())
        elif a.action=='rollback':rollback(a.lab)
        else:apply(a.bundle.resolve(),a.lab,a.action=='plan')

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,KeyError,TypeError) as e:
        print('ERROR:',e,file=sys.stderr);sys.exit(1)
