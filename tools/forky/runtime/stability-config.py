#!/usr/bin/python3
"""Fixed-path image/live configuration. No package removal, password or boot edits."""
import argparse,json,os,stat,sys,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
RECOVERY='etc/systemd/system/phosh.service.d/92-tabletos-stability.conf'
POWER='etc/systemd/logind.conf.d/92-tabletos-power.conf'
DRM='etc/systemd/system/phosh.service.d/93-tabletos-drm-compat.conf'
DRM_DATA=b'[Service]\nEnvironment=WLR_DRM_NO_ATOMIC=1\n'
TIMER='etc/systemd/user/tabletos-kde-refresh.timer'
TIMER_LINK='etc/systemd/user/graphical-session.target.wants/tabletos-kde-refresh.timer'
PACKAGES=('bubblewrap','glycin-loaders','libglycin-2-0','libgdk-pixbuf-2.0-0','libgdk-pixbuf2.0-bin','gir1.2-gdkpixbuf-2.0','adwaita-icon-theme','librsvg2-common','shared-mime-info','rtkit','wireless-regdb','at-spi2-core','thunar-volman')


def specs():
    return {
        RECOVERY:(b'[Unit]\nStartLimitIntervalSec=120\nStartLimitBurst=3\n[Service]\nRestart=always\nRestartSec=5s\n',0o644),
        POWER:(b'[Login]\n# Phosh handles short power presses when active; do not power off if it crashes.\nHandlePowerKey=ignore\n',0o644),
        'etc/brave/policies/managed/90-tabletos-memory.json':(b'{"BackgroundModeEnabled":false,"HighEfficiencyModeEnabled":true,"MemorySaverModeSavings":1}\n',0o644),
        'etc/systemd/journald.conf.d/92-tabletos-stability.conf':(b'[Journal]\nStorage=persistent\nSystemMaxUse=64M\nRuntimeMaxUse=16M\nMaxRetentionSec=7day\n',0o644),
        'etc/systemd/user/tabletos-kde-refresh.service':(b'[Unit]\nDescription=TabletOS KDE Connect rediscovery\nPartOf=graphical-session.target\n[Service]\nType=oneshot\nExecStartPre=/usr/bin/sleep 5\nExecStart=/usr/local/lib/tabletos/kde-refresh\nTimeoutStartSec=45\n',0o644),
        TIMER:(b'[Unit]\nDescription=Refresh KDE Connect once after graphical login\nPartOf=graphical-session.target\n[Timer]\nOnActiveSec=20s\nUnit=tabletos-kde-refresh.service\n[Install]\nWantedBy=graphical-session.target\n',0o644),
        'etc/NetworkManager/dispatcher.d/92-tabletos-kde-refresh':((HERE/'kde-dispatcher.sh').read_bytes(),0o755),
        'usr/local/lib/tabletos/kde-refresh':((HERE/'kde-refresh.sh').read_bytes(),0o755),
        'usr/local/lib/tabletos/icon-probe':((HERE/'icon-probe.py').read_bytes(),0o755),
        'usr/share/tabletos/stability-profile':(b'forky-stability-0.7.20\n',0o644),
    }


def safe_path(root,rel):
    root=Path(root);p=root
    for part in Path(rel).parts:
        p=p/part
        if p.is_symlink():raise RuntimeError('Refuse symlink: '+str(p))
        if p!=root/rel and p.exists() and not p.is_dir():raise RuntimeError('Not a directory: '+str(p))
    return p


def validate_target(root):
    if (root/'usr/share/tabletos/image-version').read_text().strip() not in ('0.7.0','0.7.1') or (root/'usr/share/tabletos/distribution-suite').read_text().strip()!='forky':raise RuntimeError('Requires TabletOS Forky Miix')
    if not (root/'etc/systemd/system/phosh.service.d/90-tabletos.conf').is_file():raise RuntimeError('Missing original TabletOS Phosh configuration')


def verify_existing(root, files):
    for rel,(data,mode) in files.items():
        p=safe_path(root,rel)
        if p.exists() and (not p.is_file() or p.read_bytes()!=data):raise RuntimeError('Conflicting file; review manually: '+str(p))
    parent=safe_path(root,str(Path(TIMER_LINK).parent));link=parent/Path(TIMER_LINK).name
    if link.is_symlink():
        if os.readlink(link)!='../tabletos-kde-refresh.timer':raise RuntimeError('Conflicting timer link')
    elif link.exists():raise RuntimeError('Conflicting timer link')
    return link


def write_file(p,data,mode):
    p.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.tabletos-stability-',dir=p.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.chmod(tmp,mode);os.replace(tmp,p)
    finally:Path(tmp).unlink(missing_ok=True)


def configure(root,check_only=False):
    validate_target(root);files=specs();link=verify_existing(root,files)
    if check_only:return
    for rel,(data,mode) in files.items():write_file(safe_path(root,rel),data,mode)
    link.parent.mkdir(parents=True,exist_ok=True)
    if not link.is_symlink():link.symlink_to('../tabletos-kde-refresh.timer')
    print('PASS: bounded session recovery, power fallback, browser policies, network refresh, icon probe')


def drm(root,enable):
    validate_target(root);p=safe_path(root,DRM)
    if p.exists() and (not p.is_file() or p.read_bytes()!=DRM_DATA):raise RuntimeError('Conflicting DRM drop-in')
    if enable:write_file(p,DRM_DATA,0o644)
    else:p.unlink(missing_ok=True)
    print('DRM mode:', 'legacy test' if enable else 'default atomic')


def main():
    ap=argparse.ArgumentParser();g=ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--root',type=Path);g.add_argument('--live',action='store_true');g.add_argument('--check-live',action='store_true');g.add_argument('--drm-compat',action='store_true');g.add_argument('--drm-default',action='store_true');g.add_argument('--packages',action='store_true');a=ap.parse_args()
    if a.packages:print(' '.join(PACKAGES));return
    if os.geteuid()!=0:raise SystemExit('Root required')
    if a.root:
        root=a.root.resolve()
        if root==Path('/') or not os.environ.get('GITHUB_RUN_ID','').isdigit():raise SystemExit('Fresh CI rootfs only')
        configure(root)
    elif a.drm_compat or a.drm_default:drm(Path('/'),a.drm_compat)
    else:configure(Path('/'),a.check_live)

if __name__=='__main__':main()
