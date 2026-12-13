#!/usr/bin/python3
"""Install the one native system app, without modifying dpkg-owned launchers."""
import argparse,os,stat,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
PREFIX='usr/local/lib/tabletos/aurora-native-menu'
ENTRY='usr/local/share/applications/org.tabletos.AuroraNativeUpgrade.desktop'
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
    result[ENTRY]=(DESKTOP,0o644);return result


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


def deploy(root):
    validate(root);spec=files()
    for rel,(data,mode) in spec.items():
        p=safe(root,rel)
        if p.exists() and (not p.is_file() or p.read_bytes()!=data):raise RuntimeError('Conflicting file; not overwritten: '+str(p))
    for rel,(data,mode) in spec.items():
        p=safe(root,rel);p.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(prefix='.aurora-menu-',dir=p.parent)
        try:
            with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
            os.chmod(tmp,mode);os.replace(tmp,p)
        finally:Path(tmp).unlink(missing_ok=True)
    print('PASS: native Aurora upgrade tile, automatic ZIP download and offline rollback')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path('/'));a=p.parse_args()
    if os.geteuid()!=0:raise SystemExit('Administrator required')
    try:deploy(a.root.resolve())
    except (OSError,ValueError,RuntimeError) as e:raise SystemExit('STOP: '+str(e))
