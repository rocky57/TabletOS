#!/usr/bin/env python3
"""Forky-only final composition. Operates on a disposable source checkout."""
from pathlib import Path
import ast
import os
import sys

SHELL_VERSION='0.7.21'
KIDS_VERSION='2.0.1'
PERF=Path('devices/lenovo-miix-300-10iby/performance')
HERE=Path(__file__).resolve().parent


def once(s,old,new):
    if s.count(old)!=1:raise ValueError('Expected exactly one anchor: '+repr(old[:160]))
    return s.replace(old,new,1)


def edit(root,name,fn,python=False):
    p=root/name
    if not p.is_file():raise ValueError('Missing source: '+str(name))
    s=fn(p.read_text())
    if python:compile(s,str(name),'exec')
    p.write_text(s)


def func(s,name,new):
    nodes=[n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name==name]
    if len(nodes)!=1:raise ValueError('Unexpected function: '+name)
    n=nodes[0];lines=s.splitlines(keepends=True)
    return ''.join(lines[:n.lineno-1])+new.rstrip()+'\n'+''.join(lines[n.end_lineno:])


def kids(root):
    def build(s):
        s=once(s,'Version: 2.0.0','Version: '+KIDS_VERSION)
        s=once(s,'Depends: chromium','Depends: brave-browser')
        if s.count('tabletos-kids_2.0.0_all.deb')!=2:raise ValueError('Kids build filename changed')
        return s.replace('tabletos-kids_2.0.0_all.deb','tabletos-kids_'+KIDS_VERSION+'_all.deb')
    edit(root,'common/kids/build.sh',build)
    edit(root,'common/kids/tabletos-kids',lambda s:once(once(s,'/tabletos-kids/chromium','/tabletos-kids/brave'),'exec chromium --user-data-dir=','exec brave-browser --user-data-dir='))


def browser(s):
    a=s.index('def candidates(url):');b=s.index('def main(args):',a)
    if a>=b:raise ValueError('Unexpected browser router')
    s=s[:a]+'''def candidates(url):
    brave=shutil.which('brave-browser') or shutil.which('brave-browser-stable')
    if brave:
        engines=[('brave',brave)]
    elif not Path('/usr/share/tabletos/build-profile').is_file():
        # Legacy Forky OTA does not remove existing browsers or force Brave installation.
        engines=[('chromium',shutil.which('chromium') or shutil.which('google-chrome-stable')),('firefox',shutil.which('firefox-esr'))]
    else:
        engines=[]
    for engine,executable in engines:
        if not executable:continue
        wayland=bool(os.environ.get('WAYLAND_DISPLAY'));x11=bool(os.environ.get('DISPLAY'))
        for backend in (['wayland'] if wayland else [])+(['x11'] if x11 else [])+(['auto'] if not wayland and not x11 else []):
            env={}
            if engine=='firefox':
                argv=[executable,'--new-window',url]
                if backend!='auto':env={'MOZ_ENABLE_WAYLAND':'1' if backend=='wayland' else '0','GDK_BACKEND':backend}
            else:
                argv=[executable,'--disable-background-mode']
                if backend=='wayland':argv+=['--ozone-platform=wayland','--enable-features=WaylandTextInputV3','--enable-wayland-ime','--wayland-text-input-version=3']
                elif backend=='x11':argv+=['--ozone-platform=x11']
                argv += [url] if url==SITES['browser'] else ['--app='+url]
            yield {'engine':engine,'backend':backend,'argv':argv,'env':env}

'''+s[b:]
    if 'No installed Chromium or Firefox ESR' in s:s=s.replace('No installed Chromium or Firefox ESR','No compatible browser. Install Brave.')
    # The tracked web launcher is a shell script with an embedded Python body.
    start=s.index("<<'WEBPY'\n")+len("<<'WEBPY'\n");end=s.index('\nWEBPY',start)
    compile(s[start:end],'tabletos-web','exec')
    return s


LAUNCH_BROWSER='''def modern_browser_command(url, which):
    from urllib.parse import urlsplit
    from pathlib import Path
    import os
    if any(ord(c)<32 for c in url):return None
    u=urlsplit(url)
    if u.scheme!='https' or not u.hostname or u.username or u.password:return None
    browser=which('brave-browser') or which('brave-browser-stable')
    if not browser and not Path('/usr/share/tabletos/build-profile').is_file():
        browser=which('chromium') or which('chromium-browser') or which('google-chrome-stable')
        if not browser:
            firefox=which('firefox-esr') or which('firefox')
            return [firefox,'--new-window',url] if firefox else None
    if not browser:return None
    flags=list(MODERN_FORKY_WAYLAND_FLAGS) if os.environ.get('WAYLAND_DISPLAY') else []
    target=url if url=='https://www.google.com/' else '--app='+url
    return [browser,'--disable-background-mode',*flags,target]
'''


def updater(s):
    s=once(s,"KIDS_TAG='ota-forky-v0.7.9'", "KIDS_TAG='ota-forky-v"+SHELL_VERSION+"'")
    s=once(s,"KIDS_VERSION='2.0.0'","KIDS_VERSION='"+KIDS_VERSION+"'")
    s=once(s,"KIDS_NAME='tabletos-kids_2.0.0_all.deb'","KIDS_NAME='tabletos-kids_"+KIDS_VERSION+"_all.deb'")
    s=once(s,"('Depends','chromium')","('Depends','brave-browser')")
    s=once(s,"current not in (None,'0.1.0',KIDS_VERSION)","current not in (None,'0.1.0','2.0.0',KIDS_VERSION)")
    return s


KDE_UI='''    # Slim: no LocalSend setup or installer in the visible UI.
    def kde_launch(command):
        try:subprocess.Popen(command)
        except OSError as err:status.set_text('KDE Connect: '+str(err))
    kde=Gtk.Button(label='KDE Connect: urzadzenia i parowanie')
    kde.set_size_request(-1,56);body.pack_start(kde,False,False,0)
    kde.connect('clicked',lambda *_:kde_launch(['/usr/bin/kdeconnect-app']))
    def kde_refresh(*_):
        def worker():
            try:
                p=subprocess.run(['/usr/bin/kdeconnect-cli','--refresh'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
                message='KDE Connect: odswiezono; otworz liste urzadzen.' if p.returncode==0 else 'KDE Connect: blad odswiezania; zbierz logi.'
            except (OSError,subprocess.TimeoutExpired):message='KDE Connect: usluga niedostepna; zbierz logi.'
            GLib.idle_add(lambda: (status.set_text(message),False)[1])
        threading.Thread(target=worker,daemon=True).start()
    refresh=Gtk.Button(label='KDE Connect: odswiez wykrywanie')
    refresh.set_size_request(-1,56);body.pack_start(refresh,False,False,0);refresh.connect('clicked',kde_refresh)
    logs=Gtk.Button(label='Zbierz pelny raport diagnostyczny ZIP')
    logs.set_size_request(-1,56);body.pack_start(logs,False,False,0)
    logs.connect('clicked',lambda *_:kde_launch(['/usr/local/bin/tabletos-support']))
'''


def ui(s):
    a=s.index("    share=Gtk.Button(label='Thunar: napraw menu LocalSend')")
    marker="    ls_test.connect('clicked',ls_clicked)\n"
    b=s.index(marker,a)+len(marker)
    if b<=a:raise ValueError('Unexpected LocalSend UI block')
    s=s[:a]+KDE_UI+"    app_catalog_button=Gtk.Button(label='Przywroc aplikacje Google i ikony Phosh')\n    app_catalog_button.set_size_request(-1,56);body.pack_start(app_catalog_button,False,False,0)\n    def app_catalog_clicked(*_):\n        app_catalog_button.set_sensitive(False)\n        status.set_text('Instalowanie skrotow i sprawdzanie ikon...')\n        def worker():\n            try:\n                result=catalog_apply_user()\n                path=catalog_report_file()\n                message='Katalog gotowy. Skroty: %d; konflikty: %d. Raport: %s' % (len(result['installed'])+len(result['unchanged']),len(result['conflicts']),path)\n                if result['filter'].get('status')!='pass':message+='; filtr Phosh nie zostal potwierdzony'\n            except Exception as err:message='Katalog: '+str(err)\n            def done():\n                status.set_text(message);app_catalog_button.set_sensitive(True);return False\n            GLib.idle_add(done)\n        threading.Thread(target=worker,daemon=True).start()\n    app_catalog_button.connect('clicked',app_catalog_clicked)\n"+s[b:]
    catalog=(HERE/'runtime/app-catalog.py').read_text().split('# TABLETOS_APP_CATALOG_LIBRARY_END',1)[0]
    s=once(s,'def window():',catalog+'\n\ndef window():')
    s=once(s,"if __name__=='__main__':\n","if __name__=='__main__':\n"+"    if sys.argv[1:]==['--repair-app-catalog']:\n        try:\n            print(json.dumps(catalog_apply_user(),indent=2));print('Report:',catalog_report_file())\n        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as err:\n            print('TabletOS catalog: '+str(err),file=sys.stderr);sys.exit(1)\n        sys.exit(0)\n    if sys.argv[1:]==['--app-catalog-report']:\n        try:catalog_device(False);print('Report:',catalog_report_file())\n        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as err:\n            print('TabletOS catalog: '+str(err),file=sys.stderr);sys.exit(1)\n        sys.exit(0)\n")
    return s


def support(s):
    # Embed the module in the existing OTA payload; do not extend the allowlist.
    icon=(HERE/'runtime/icon-probe.py').read_text().split('# TABLETOS_ICON_PROBE_LIBRARY_END',1)[0]
    catalog=(HERE/'runtime/app-catalog.py').read_text().split('# TABLETOS_APP_CATALOG_LIBRARY_END',1)[0]
    code=icon+'\n'+catalog+'\n'+(HERE/'runtime/slim-diagnostics.py').read_text()
    s=once(s,'def snapshot():',code+'\n\ndef snapshot():')
    s=once(s,"        try:localsend_report=ls_collect(active=False)\n        except Exception as err:localsend_report={'schema':1,'status':'probe_failed','error':type(err).__name__}","        try:kde_report=slim_kde()\n        except Exception as err:kde_report={'status':'probe_failed','error':type(err).__name__}\n        try:stability=slim_stability()\n        except Exception as err:stability={'status':'probe_failed','error':type(err).__name__}")
    s=once(s,"            z.writestr('localsend.json',json.dumps(localsend_report,indent=2,ensure_ascii=False)+'\\n')","            z.writestr('kdeconnect.json',json.dumps(kde_report,indent=2,ensure_ascii=False)+'\\n')\n            z.writestr('stability.json',json.dumps(stability,indent=2,ensure_ascii=False)+'\\n')")
    s=once(s,"command(['/usr/bin/sudo','-n','/usr/local/sbin/tabletos-support-root'],timeout=80)","command(['/usr/bin/sudo','-n','/usr/local/sbin/tabletos-support-root'],timeout=150)")
    s=s.replace('USB lub LocalSend','USB lub KDE Connect')
    return s


EVENTS='''EVENTS.update({
    'stability':tuple((x,x.replace(' ','-')) for x in ('out of memory','oom-kill','segfault','gpu hang','gpu reset','watchdog','failed','timed out','main process exited','core dumped','i/o error','kernel panic','hung task','blocked for more than','atomic commit failed','could not load a pixbuf','glycin','loader process exited','image-missing.svg','bwrap','status=6/abrt','power key pressed','powering off','failed to schedule restart job')),
    'kde':tuple((x,x.replace(' ','-')) for x in ('tls','ssl','socket','address already in use','bind','discovery','timeout','failed','certificate','pair','udp','tcp','unreachable','refused','connection reset','mdns','invalid sftp packet','tabletos_kde_refresh')),
    'audio':tuple((x,x.replace(' ','-')) for x in ('pipewire','wireplumber','alsa','xrun','underrun','failed','timeout','profile','sink','suspend','resume','permission denied')),
})

'''


def support_root(s):
    s=once(s,'def classify(message,kind):',EVENTS+'def classify(message,kind):')
    s=once(s,"        collect('session',['-b',boot,'_SYSTEMD_USER_UNIT=mobi.phosh.Shell.service'],boot)","        collect('session',['-b',boot,'_SYSTEMD_USER_UNIT=mobi.phosh.Shell.service'],boot)\n        collect('stability',['-b',boot,'-p','warning'],boot)\n        collect('kde',['-b',boot,'_COMM=kdeconnectd','+','_COMM=kdeconnect-app'],boot)\n        collect('audio',['-b',boot,'_COMM=pipewire','+','_COMM=wireplumber','+','_COMM=pipewire-pulse'],boot)")
    return s


def shell(root,version=SHELL_VERSION):
    root=Path(root).resolve()
    if root==Path('/') or (root/'TABLETOS_VERSION').read_text().strip()!='0.7.1':raise ValueError('Only a prepared Forky source checkout is supported')
    edit(root,'common/tablet-shell/VERSION',lambda s:once(s,'0.7.1\n',version+'\n'))
    def launcher(s):
        s=once(s,"MODERN_VERSION = '0.7.1'",f"MODERN_VERSION = '{version}'")
        s=once(s,"    except OSError: return '0.7.1'",f"    except OSError: return '{version}'")
        return func(s,'modern_browser_command',LAUNCH_BROWSER)
    edit(root,'common/tablet-shell/tabletos-launcher',launcher,True)
    edit(root,'common/system/tabletos-web',browser)
    edit(root,'common/tablet-shell/tabletos-update',updater,True)
    edit(root,'common/tablet-shell/tabletos-update-ui',ui,True)
    edit(root,'common/tablet-shell/build.sh',lambda s:once(s,'DEB="TabletOS-Shell_${VERSION}_all.deb"','python3 "$ROOT/../../tools/forky-ota/overlay.py" package "$STAGE" "$ROOT/../../tools/forky/runtime"\nDEB="TabletOS-Shell_${VERSION}_all.deb"'))
    edit(root,'tools/forky/runtime/support-ui.py',support,True)
    edit(root,'tools/forky/runtime/support-root.py',support_root,True)


def rootfs(s):
    s=once(s,'# Use the packaged mobile session instead of inventing a compositor.','bash "$repo/tools/forky/runtime/install-brave.sh" "$root"\n# Use the packaged mobile session instead of inventing a compositor.')
    s=once(s,'fonts-liberation chromium firefox-esr mpv','fonts-liberation brave-browser kdeconnect qt6-wayland yt-dlp quickjs mpv procps pulseaudio-utils bubblewrap glycin-loaders libglycin-2-0 libgdk-pixbuf-2.0-0 libgdk-pixbuf2.0-bin gir1.2-gdkpixbuf-2.0 librsvg2-common shared-mime-info rtkit wireless-regdb at-spi2-core thunar-volman')
    s=once(s,'tabletos-kids_2.0.0_all.deb','tabletos-kids_'+KIDS_VERSION+'_all.deb')
    s=once(s,'/usr/bin/phosh-session /usr/bin/chromium','/usr/bin/phosh-session /usr/bin/brave-browser /usr/bin/kdeconnect-cli')
    # TABLETOS_SLIM_CHROOT_EXEC_CHECK
    # Absolute symlinks in the target (e.g. /etc/alternatives/brave-browser)
    # must resolve in that target, not in the host or Docker build container.
    s=once(s,'  [[ -x "$root$executable" ]] || { echo "Missing $executable"; exit 1; }',
           '  run test -x "$executable" || { echo "Missing $executable inside target rootfs"; run ls -ld "$executable" || true; exit 1; }')
    if s.count('=chromium.desktop')!=3:raise ValueError('Unexpected default web associations')
    s=s.replace('=chromium.desktop','=brave-browser.desktop')
    s=once(s,'python3 "$repo/common/system/install-localsend.py" "$root" "$arch"','bash "$repo/tools/forky/runtime/slim-install.sh" "$root"')
    return s


def icon_gate(s):
    marker="        printf '\nTABLETOS_GUI_OK\n'"
    # Source contains literal backslash-n in the printf format.
    marker=r"        printf '\nTABLETOS_GUI_OK\n'"
    gate='''        # Real target kernel + user namespace + GdkPixbuf/Glycin path.
        if ! timeout 75s runuser -u tablet -- env HOME=/home/tablet XDG_CONFIG_HOME=/home/tablet/.config "XDG_RUNTIME_DIR=$runtime" "DBUS_SESSION_BUS_ADDRESS=unix:path=$runtime/bus" /usr/local/lib/tabletos/icon-probe; then
          echo TABLETOS_ICON_GATE_FAILED
          echo TABLETOS_GUI_FAILED
          exit 1
        fi
        echo TABLETOS_ICON_GATE_OK
'''
    return once(s,marker,gate+marker)


def image(root):
    root=Path(root).resolve();shell(root);kids(root)
    edit(root,'common/system/build-rootfs.sh',rootfs)
    edit(root,PERF/'install-graphics.sh',lambda s:once(once(s,'$(cat "$root/usr/share/tabletos/shell-version") == 0.7.1','$(cat "$root/usr/share/tabletos/shell-version") == '+SHELL_VERSION),"MODERN_VERSION = '0.7.1'","MODERN_VERSION = '"+SHELL_VERSION+"'"))
    edit(root,PERF/'gui-probe.sh',lambda s:once(s,'$modern_ver == 0.7.1','$modern_ver == '+SHELL_VERSION))
    edit(root,PERF/'gui-probe.sh',icon_gate)
    # Existing 0.7.1 ABI, kernel, native gestures and boot layout are unchanged.
    print('PASS: prepared Forky Slim fresh image profile, shell '+SHELL_VERSION)

if __name__=='__main__':
    if len(sys.argv)!=2 or os.environ.get('GITHUB_ACTIONS')!='true':raise SystemExit('Run only in disposable GitHub Actions checkout')
    image(Path(sys.argv[1]))
