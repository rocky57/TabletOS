#!/usr/bin/env python3
"""Build-time integration of the shared, pinned LocalSend installer into OTA.
The existing tabletos-shell file allowlist is unchanged. No maintainer scripts.
"""
import argparse
import textwrap
from pathlib import Path


MARK = '# AURORA_0617_LOCALSEND'
LIVE = r'''
# AURORA_0617_LOCALSEND_LIVE: fixed vendor package; no arbitrary URL or path.
def validate_live_identity(base, os_id, suite, image, marker, arch):
    if base != '0.4.0' or os_id != 'debian' or arch not in ASSETS:
        raise ValueError('Wymagany TabletOS na Debianie (amd64/arm64).')
    if (suite, image, marker) not in (('trixie','0.6.6',''),
                                    ('trixie','0.6.6','trixie'),
                                    ('forky','0.7.0','forky')):
        raise ValueError('Nieobslugiwany obraz. Wymagany Miix Performance 0.6.6 lub Forky 0.7.0.')
    return suite, arch


def live_context():
    if os.geteuid() != 0:
        raise ValueError('Uruchom instalator przez sudo na tablecie, nie w Termuxie.')
    info = dict(line.split('=',1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    marker = Path('/usr/share/tabletos/distribution-suite')
    return validate_live_identity(Path('/usr/share/tabletos/version').read_text().strip(),
        info.get('ID','').strip('"'), info.get('VERSION_CODENAME','').strip('"'),
        Path('/usr/share/tabletos/image-version').read_text().strip(),
        marker.read_text().strip() if marker.exists() else '',
        run(['/usr/bin/dpkg','--print-architecture'],True).strip())


def live_installed():
    try:
        status = run(['/usr/bin/dpkg-query','-W','-f=${db:Status-Status} ${Version}','localsend'],True).strip()
    except subprocess.CalledProcessError as e:
        if e.returncode == 1: return None
        raise
    return status.split(' ',1)[1] if status.startswith('installed ') else None


def live_plan(plan, version):
    validate_plan(plan,version)
    protected = ('linux-','initramfs-','grub','shim','systemd','udev','libsystemd','libudev',
                 'firmware-','flash-kernel','u-boot','refind','intel-microcode','amd64-microcode',
                 'dracut','efibootmgr','cryptsetup','dkms','kmod','busybox','phosh','phoc','tabletos-')
    changes = {}
    for line in plan.splitlines():
        if line.startswith('Inst '):
            name = line.split()[1]
            base = name.split(':',1)[0]
            if base.startswith(protected) or name in changes:
                raise ValueError('Niedozwolona dodatkowa instalacja: '+name)
            changes[name] = line
    for line in plan.splitlines():
        if line.startswith('Conf ') and line.split()[1] not in changes:
            raise ValueError('APT proponuje konfiguracje innego pakietu: '+line)
    return tuple(sorted(changes.values()))


def live_install(approve):
    suite, arch = live_context()
    existing = live_installed()
    if existing is not None:
        print('LocalSend jest juz zainstalowany ('+existing+'). Nie zmieniamy jego wersji.',flush=True)
        return
    if run(['/usr/bin/dpkg','--audit'],True).strip():
        raise ValueError('dpkg wymaga naprawy. Instalacja przerwana.')
    run(['/usr/bin/apt-get','-o','APT::Update::Error-Mode=any','update'])
    run(['/usr/bin/apt-get','check'])
    name, _, digest = asset(arch)
    with tempfile.TemporaryDirectory(prefix='tabletos-localsend-',dir='/var/tmp') as tmp:
        stage=Path(tmp); deb=stage/name
        download(arch,deb)
        values=[run(['/usr/bin/dpkg-deb','-f',deb,k],True).strip() for k in ('Package','Architecture','Version')]
        validate_metadata(*values,arch)
        version=values[2]; stage.chmod(0o755)
        args=['--no-remove','--no-install-recommends','install',str(deb)]
        plan=run(['/usr/bin/apt-get','-s',*args],True)
        print(plan,flush=True); expected=live_plan(plan,version)
        approve('Zainstalowac LocalSend '+version+' na '+suite+'? Oficjalny DEB, przypiety SHA256. Bez zmian zrodel APT, kernela i EFI.')
        # Never replace already installed packages. Recheck the exact plan after confirmation.
        if live_plan(run(['/usr/bin/apt-get','-s',*args],True),version)!=expected:
            raise ValueError('Plan APT zmienil sie. Przerwano.')
        run(['/usr/bin/apt-get','-y',*args])
        if live_installed()!=version:
            raise RuntimeError('LocalSend: nie potwierdzono wersji po instalacji.')
        files=run(['/usr/bin/dpkg-query','-L','localsend'],True).splitlines()
        desktop=[p for p in files if p.startswith('/usr/share/applications/') and p.endswith('.desktop')]
        exe='/opt/localsend_app/localsend_app'
        if len(desktop)!=1 or not Path(desktop[0]).is_file() or exe not in files:
            raise RuntimeError('LocalSend: brak oczekiwanych plikow aplikacji.')
        run(['/usr/bin/test','-x',exe])
        linked=run(['/usr/bin/ldd',exe],True)
        print(linked,flush=True)
        if 'not found' in linked: raise RuntimeError('LocalSend: brakuje bibliotek.')
        run(['/usr/bin/apt-get','check'])
    print('PASS: LocalSend '+version+' na '+suite+'/'+arch+'; SHA256 '+digest,flush=True)
    print('Otworz LocalSend w menu aplikacji. Bez restartu tabletu.',flush=True)
'''
STANDALONE = r'''

def main():
    import fcntl
    import sys
    if len(sys.argv)!=1:
        raise ValueError('Instalator nie przyjmuje argumentow, URL ani sciezek pakietow.')
    live_context()
    def approve(message):
        print(message,flush=True)
        if input('Wpisz TAK, aby kontynuowac: ').strip()!='TAK':
            raise ValueError('Anulowano.')
    with open('/run/lock/tabletos-update.lock','a',encoding='utf-8') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        live_install(approve)


if __name__=='__main__':
    import sys
    try: main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,EOFError) as e:
        print('BLAD: '+str(e),file=sys.stderr);sys.exit(1)
    except KeyboardInterrupt:
        print('Przerwano. Sprawdz stan dpkg.',file=sys.stderr);sys.exit(130)
'''


def once(source,old,new):
    if source.count(old)!=1:
        raise ValueError('Unexpected source anchor: '+repr(old[:150]))
    return source.replace(old,new,1)


def append_action(source, action):
    """Append one literal argparse action without depending on other overlays."""
    import ast
    import re
    matches=list(re.finditer(r"(?m)^([ \t]*parser\.add_argument\('action', choices=)(\[[^\n]*\])(\))$",source))
    if len(matches)!=1:raise ValueError('Unexpected argparse action declaration')
    match=matches[0]; choices=ast.literal_eval(match.group(2))
    if not isinstance(choices,list) or not all(isinstance(x,str) for x in choices) or len(choices)!=len(set(choices)) or 'cache-clean' not in choices:
        raise ValueError('Unexpected action choices')
    if action in choices:raise ValueError('Duplicate action: '+action)
    pos=match.end(2)-1
    return source[:pos]+', '+repr(action)+source[pos:]


def append_terminal_action(source, action):
    """Extend the existing privileged action branch, never another case arm."""
    import re
    matches=list(re.finditer(r'(?m)^([ \t]*)([a-z0-9|-]+)\)([ \t]+sudo /usr/bin/tabletos-update "\$1"; result=\$\?;;)$',source))
    if len(matches)!=1:raise ValueError('Unexpected terminal sudo action branch')
    match=matches[0];choices=match.group(2).split('|')
    if 'cache-clean' not in choices or len(choices)!=len(set(choices)) or action in choices:
        raise ValueError('Unexpected terminal action list')
    pos=match.end(2)
    return source[:pos]+'|'+action+source[pos:]


def shared_code(helper):
    anchor='\ndef install(root, arch):\n'
    if helper.count(anchor)!=1:
        raise ValueError('Unexpected shared LocalSend helper structure')
    prefix=helper.split(anchor,1)[0].rstrip()
    old='''"""Install the pinned upstream LocalSend DEB into a fresh TabletOS build root.
Dependencies come from the target's existing Debian APT indexes only.
This helper is not a live-system updater and never changes APT sources.
"""'''
    prefix=once(prefix,old,'"""Install the pinned upstream LocalSend DEB on a supported TabletOS image."""')
    return prefix+'\n'+LIVE


def render_live(helper):
    s=shared_code(helper)+STANDALONE
    s=once(s,'#!/usr/bin/env python3','#!/usr/bin/python3 -I')
    compile(s,'Install-LocalSend-TabletOS.py','exec')
    return s


def render_updater(source,helper):
    # Nested scope protects the existing OTA VERSION, ENV and network helpers.
    block=MARK+'\ndef localsend_install():\n'+textwrap.indent(shared_code(helper),'    ')+'\n    live_install(confirm)\n\n\n'
    s=once(source,'def main():\n',block+'def main():\n')
    s=append_action(s,'localsend-install')
    s=once(s,"        elif args.action == 'cache-clean':", "        elif args.action == 'localsend-install': localsend_install()\n        elif args.action == 'cache-clean':")
    compile(s,'tabletos-update','exec')
    return s


def render_ui(source):
    s=once(source,"    brave=Gtk.Button(label='Zainstaluj Brave (opcjonalnie)')\n", "    brave=Gtk.Button(label='Zainstaluj Brave (opcjonalnie)')\n    # AURORA_0617_LOCALSEND_UI\n    localsend=Gtk.Button(label='Zainstaluj LocalSend (transfer plikow)')\n")
    s=once(s,'cache,tube,gestures,brave):','cache,tube,gestures,brave,localsend):')
    s=once(s,"(cache,'cache-clean')):","(cache,'cache-clean'),(localsend,'localsend-install')):")
    compile(s,'tabletos-update-ui','exec')
    return s


def render_terminal(source):
    return append_terminal_action(source,'localsend-install')


def prepare(stage):
    shell=stage/'common/tablet-shell'
    helper=(stage/'common/system/install-localsend.py').read_text()
    for name,render in [('tabletos-update',lambda s:render_updater(s,helper)),('tabletos-update-ui',render_ui),('tabletos-update-terminal',render_terminal)]:
        path=shell/name; path.write_text(render(path.read_text()))
    return render_live(helper)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('helper',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();a.output.write_text(render_live(a.helper.read_text()))
