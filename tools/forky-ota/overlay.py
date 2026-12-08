#!/usr/bin/env python3
"""Strict Forky-only transformations; do not edit the Stable updater."""
import re
from pathlib import Path

MARK = '# TABLETOS_FORKY_OTA_V1'
EXTRA = {
    'usr/local/sbin/tabletos-support-root',
    'usr/local/bin/tabletos-support',
    'usr/share/applications/tabletos-support.desktop',
    'etc/sudoers.d/95-tabletos-support',
    'etc/NetworkManager/conf.d/95-tabletos-forky-wifi.conf',
    'etc/sysctl.d/95-tabletos-console.conf',
}
CONFFILES = sorted('/'+p for p in EXTRA if p.startswith('etc/'))
CONFIG = {
    'etc/sudoers.d/95-tabletos-support': ('tablet ALL=(root) NOPASSWD: /usr/local/sbin/tabletos-support-root ""\n', 0o440),
    'etc/NetworkManager/conf.d/95-tabletos-forky-wifi.conf': ('# Only this old Realtek driver; no changes to WPA, PMF or passwords.\n[device-tabletos-rtl8723bs]\nmatch-device=driver:r8723bs,driver:rtl8723bs\nwifi.backend=wpa_supplicant\nwifi.scan-rand-mac-address=no\n', 0o644),
    'etc/sysctl.d/95-tabletos-console.conf': ('kernel.printk = 4 4 1 4\n', 0o644),
    'usr/share/applications/tabletos-support.desktop': ('[Desktop Entry]\nType=Application\nName=Zbierz logi\nComment=Przygotuj lokalny ZIP diagnostyczny TabletOS\nExec=/usr/local/bin/tabletos-support\nIcon=utilities-system-monitor\nTerminal=false\nCategories=System;\n', 0o644),
}

def once(text,old,new):
    if text.count(old)!=1:raise ValueError('OTA source anchor mismatch: '+repr(old[:160]))
    return text.replace(old,new,1)

def updater_overlay(text):
    if MARK in text:
        for token in ("PERFORMANCE_TAG = 'ota-forky-v'", "X-TabletOS-Channel", "FORKY_EXTRA", "FORKY_CONFFILES"):
            if token not in text:raise ValueError('Partial OTA overlay')
        compile(text,'tabletos-update','exec');return text
    if "!= 'forky'" not in text or 'Forky Edition: aktualizacje obrazu' not in text:
        raise ValueError('Expected native Forky updater, not Stable')
    text=once(text,"PERFORMANCE_TAG = 'ota-performance-v'",MARK+"\nPERFORMANCE_TAG = 'ota-forky-v'")
    text=once(text,'BRIDGE_VERSION = (0, 6, 7)','BRIDGE_VERSION = (0, 7, 0)')
    text=once(text,'PERFORMANCE_VERSION = (0, 6, 8)','PERFORMANCE_VERSION = (0, 7, 2)')
    old=[v for v in ('0.7.0','0.7.1') if f"PERFORMANCE_IMAGE_FILE.read_text().strip() == '{v}'" in text]
    if len(old)!=1:raise ValueError('Unsupported image guard')
    text=once(text,f"PERFORMANCE_IMAGE_FILE.read_text().strip() == '{old[0]}'","PERFORMANCE_IMAGE_FILE.read_text().strip() in ('0.7.0','0.7.1')")
    # No generic releases, no Stable releases, no next incompatible series.
    text=once(text,'        is_perf = tag.startswith(PERFORMANCE_TAG)',"        if not tag.startswith(PERFORMANCE_TAG):continue\n        is_perf = True")
    text=once(text,'        v = tag[len(prefix):]',"        v = tag[len(prefix):]\n        if version(v)[:2] != (0, 7) or version(installed)[:2] != (0, 7):continue")
    text=once(text,'def choose_release(releases, installed, performance=False):\n    candidates = []','def choose_release(releases, installed, performance=False):\n    if not performance:return None\n    candidates = []')
    start=text.index('def latest(installed):\n'); end=text.index('    all_releases = []',start)
    if 'Forky Edition: aktualizacje obrazu' not in text[start:end]:raise ValueError('Missing disabled OTA guard')
    text=text[:start]+"def latest(installed):\n    if not performance_image():raise RuntimeError('OTA Forky wymaga obrazu Miix 0.7.0/0.7.1.')\n"+text[end:]
    text=once(text,'def validate_deb(package, expected, performance=False):',
        'FORKY_EXTRA = '+repr(EXTRA)+'\nFORKY_CONFFILES = '+repr(CONFFILES)+'\n\ndef validate_deb(package, expected, performance=False):\n    if not performance or version(expected)[:2] != (0, 7):raise ValueError(\'Nieprawidlowy kanal Forky\')\n    if command([DPKG_DEB, \'-f\', str(package), \'X-TabletOS-Channel\'], True).strip() != \'forky\':raise ValueError(\'Pakiet nie nalezy do kanalu Forky\')')
    # Make the generated text deterministic (set repr order can differ between processes).
    text=re.sub(r'^FORKY_EXTRA = .+$','FORKY_EXTRA = set('+repr(sorted(EXTRA))+')',text,flags=re.M)
    text=once(text,"    tar_members(package, '--ctrl-tarfile', {'control', 'md5sums'}, {'control'})\n    paths = ALLOWED | {PERFORMANCE_PATH} if performance else ALLOWED",
        "    tar_members(package, '--ctrl-tarfile', {'control', 'md5sums', 'conffiles'}, {'control','conffiles'})\n    listed=command([DPKG_DEB,'-I',str(package),'conffiles'],True).splitlines()\n    if sorted(listed)!=FORKY_CONFFILES:raise ValueError('Nieprawidlowa lista conffiles')\n    paths = ALLOWED | {PERFORMANCE_PATH} | FORKY_EXTRA")
    text=once(text,"Pakiet Performance wymaga obrazu Miix 0.6.6 i OTA 0.6.7.","Pakiet Forky wymaga obrazu Miix 0.7.0/0.7.1 i kanalu Forky.")
    text=once(text,"raise RuntimeError('Wymagane sudo. Ustaw haslo administratora TabletOS na konsoli tty2 (Ctrl+Alt+F2).')","raise RuntimeError('Wymagane sudo. Uzyj hasla administratora TabletOS.')")
    compile(text,'tabletos-update','exec');return text

def ui_overlay(text):
    if MARK in text:return text
    text=once(text,'# AURORA_OTA_UI_V1',MARK+'\n    # AURORA_OTA_UI_V1')
    text=once(text,'Aktualizacje OTA: launcher, aplikacje, diagnostyka i Mode Manager na zgodnym Miix Performance. Bez ponownego nagrywania karty SD.','Kanal: Experimental / Debian Forky. OTA aktualizuje powloke, diagnostyke i wybrane konfiguracje bez nagrywania karty SD. Kernel i EFI bez zmian.')
    text=once(text,"                text='Nie udało się sprawdzić aktualizacji: '+str(e);can_install=False","                detail=(e.stderr or '').strip()[:1200] if isinstance(e,subprocess.CalledProcessError) else str(e)\n                text='Nie udało się sprawdzić aktualizacji: '+(detail or str(e));can_install=False")
    text=once(text,'Sprawdzanie publicznych Releases…','Sprawdzanie wydan Experimental OTA…')
    text=once(text,'Brak nowszego wydania OTA','Brak nowszego wydania Experimental OTA')
    # Use existing terminal with sudo and explicit confirmation for installation.
    compile(text,'tabletos-update-ui','exec');return text

def build_channel(text):
    if 'X-TabletOS-Channel: forky' in text:return text
    return once(text,'Architecture: all\nMaintainer:', 'Architecture: all\nX-TabletOS-Channel: forky\nMaintainer:')

def populate_package(stage,runtime):
    stage=Path(stage);runtime=Path(runtime)
    for src,dst in [('support-root.py','usr/local/sbin/tabletos-support-root'),('support-ui.py','usr/local/bin/tabletos-support')]:
        path=stage/dst;path.parent.mkdir(parents=True,exist_ok=True)
        content=(runtime/src).read_text();compile(content,src,'exec');path.write_text(content);path.chmod(0o755)
    for dst,(content,mode) in CONFIG.items():
        path=stage/dst;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(content);path.chmod(mode)
    control=stage/'DEBIAN/conffiles';control.write_text('\n'.join(CONFFILES)+'\n');control.chmod(0o644)

if __name__=='__main__':
    import sys
    if len(sys.argv)!=4 or sys.argv[1]!='package':raise SystemExit('package STAGE RUNTIME')
    populate_package(sys.argv[2],sys.argv[3])
