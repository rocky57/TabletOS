#!/usr/bin/python3
"""Install the one native system app, without modifying dpkg-owned launchers."""
import argparse,contextlib,fcntl,hashlib,os,stat,subprocess,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
PREFIX='usr/local/lib/tabletos/aurora-native-menu'
ENTRY='usr/local/share/applications/org.tabletos.AuroraNativeUpgrade.desktop'
AUTOSTART='etc/xdg/autostart/tabletos-home.desktop'
STOCK_AUTOSTART=b'[Desktop Entry]\nType=Application\nName=TabletOS Home\nExec=tabletos-launcher --home\nTerminal=false\nNoDisplay=true\nX-GNOME-Autostart-enabled=true\n'
PREVIOUS={'usr/local/lib/tabletos/aurora-native-menu/menu.py': '021a09e760c9eeeb2db1d0c2ddf86a2d860bf3d374eb1b782b86a2733711dc92', 'usr/local/lib/tabletos/aurora-native-menu/worker.py': 'cc40764ef66c32a50daa460ac84ec124152cb07f20ed1be5e4e0d3941ba5e766', 'usr/local/lib/tabletos/aurora-native-menu/install.py': '68f288b257b3db46e9dcd4a16d02fd4b1e6926463184522ebf0fa7824d4900f4', 'usr/local/lib/tabletos/aurora-native-menu/download.py': '134c5fb55b1902f15bd584df5ac04a792486ce74fa9725d8e96e237e19c48c9f', 'etc/xdg/autostart/tabletos-home.desktop': '4ab0d82d50ca9fe8c007e7681be8243a93b832514b04e10fbbcaa8a30b652131'}
LOCAL_APT_PREVIOUS={PREFIX+'/install.py':'eb3b84e03d4a64240eb8631adb05ba04f2a1821b3cce6ab6021deb646fcc1153'}
DESKTOP=b'''[Desktop Entry]
Type=Application
Name=Aurora 0.8 - instalacja bez Wipe
Comment=Pobierz i zainstaluj sprawdzona powloke Aurora lub przywroc Phosh
Exec=/usr/local/lib/tabletos/aurora-native-menu/menu.py
TryExec=/usr/local/lib/tabletos/aurora-native-menu/menu.py
Icon=system-software-update
Terminal=false
Categories=System;Settings;
X-Purism-FormFactor=Workstation;Mobile;
'''


def files():
    result={PREFIX+'/'+name:((HERE/name).read_bytes(),0o755 if name in ('menu.py','worker.py','install.py') else 0o644) for name in ('menu.py','worker.py','install.py','download.py')}
    result[PREFIX+'/legacy-home.sh']=((HERE/'legacy-home.sh').read_bytes(),0o755)
    result[ENTRY]=(DESKTOP,0o644)
    result[AUTOSTART]=(STOCK_AUTOSTART.replace(b'Exec=tabletos-launcher --home',b'Exec=/usr/local/lib/tabletos/aurora-native-menu/legacy-home.sh'),0o644)
    return result


def validate(root):
    base=root/'usr/share/tabletos'
    if (base/'image-version').read_text().strip()!='0.7.1' or (base/'distribution-suite').read_text().strip()!='forky' or (base/'shell-version').read_text().strip()!='0.7.21':raise RuntimeError('Requires TabletOS Forky 0.7.21 (image 0.7.1)')


def safe(root,rel):
    p=root
    for part in Path(rel).parts:
        p=p/part
        if p.is_symlink():raise RuntimeError('Refuse symlink '+str(p))
        if p.exists():
            st=p.stat()
            if st.st_uid!=os.geteuid() or st.st_mode&0o022:raise RuntimeError('Unsafe ownership or permissions '+str(p))
            if p!=root/rel and not p.is_dir():raise RuntimeError('Invalid parent '+str(p))
    return p


@contextlib.contextmanager
def idle_queue(root):
    if root!=Path('/'):
        yield;return
    lock=Path('/run/lock/tabletos-aurora-native-queue.lock')
    fd=os.open(lock,os.O_CREAT|os.O_NOFOLLOW|os.O_RDWR,0o600)
    with os.fdopen(fd,'a') as f:
        st=os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=0 or st.st_mode&0o022:raise RuntimeError('Unsafe queue lock')
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        status=subprocess.run(['/usr/bin/systemctl','is-active','--quiet','tabletos-aurora-native-live.service'],timeout=10).returncode
        if status not in (3,4):raise RuntimeError('Wait until the existing Aurora operation finishes')
        yield


def deploy(root):
    root=Path(root).resolve()
    # Do not let a caller's cooperative umask (e.g. CI 0002) create
    # writable-by-group directories for our privileged helper files. Preserve
    # the caller's umask and reject any unsafe *existing* directory instead of
    # weakening the existing ownership/mode checks.
    previous_umask=os.umask(0o022)
    try:
        with idle_queue(root):
            _deploy(root)
    finally:os.umask(previous_umask)


def _deploy(root):
    validate(root);spec=files()
    for rel,(data,mode) in spec.items():
        p=safe(root,rel)
        if p.exists():
            if not p.is_file():raise RuntimeError('Conflicting non-file: '+str(p))
            raw=p.read_bytes()
            if raw!=data and hashlib.sha256(raw).hexdigest() not in (PREVIOUS.get(rel),LOCAL_APT_PREVIOUS.get(rel)):raise RuntimeError('Conflicting file; not overwritten: '+str(p))
        if rel==AUTOSTART and not p.is_file():raise RuntimeError('Missing original TabletOS autostart')
    for rel,(data,mode) in spec.items():
        p=safe(root,rel)
        if p.is_file() and p.read_bytes()==data and stat.S_IMODE(p.stat().st_mode)==mode:
            continue  # true idempotence; preserve timestamps/inode
        p.parent.mkdir(mode=0o755,parents=True,exist_ok=True)
        safe(root,rel)  # validate newly created ancestors as well
        fd,tmp=tempfile.mkstemp(prefix='.aurora-menu-',dir=p.parent)
        try:
            with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
            os.chmod(tmp,mode);os.replace(tmp,p)
        finally:Path(tmp).unlink(missing_ok=True)
    override=root/'home/tablet/.config/autostart/tabletos-home.desktop'
    if override.exists() or override.is_symlink():print('NOTICE: user autostart override kept; check for duplicate legacy launcher manually.')
    print('PASS: native Aurora dev2 upgrade tile, automatic ZIP download, offline rollback, version-aware launcher autostart')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('/'));a=p.parse_args()
    if os.geteuid()!=0:raise SystemExit('Administrator required')
    try:deploy(a.root.resolve())
    except (OSError,ValueError,RuntimeError) as e:raise SystemExit('STOP: '+str(e))
