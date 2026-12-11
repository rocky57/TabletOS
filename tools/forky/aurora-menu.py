#!/usr/bin/env python3
"""Forky 0.7.6: one Aurora collection in the existing Applications dialog.
Kids remains an independent DEB, preserving the existing shell OTA allowlist.
"""
MARK = '# TABLETOS_FORKY_AURORA_MENU_076'
KIDS_TAG = 'ota-forky-v0.7.9'
KIDS_NAME = 'tabletos-kids_2.0.0_all.deb'


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Aurora menu anchor mismatch: ' + repr(old[:180]))
    return text.replace(old, new, 1)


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


MENU = '''# TABLETOS_FORKY_AURORA_MENU_076

def modern_kids_ready():
    return bool(shutil.which('tabletos-kids') and Path('/usr/share/tabletos-kids/index.html').is_file())


def modern_aurora_entries(kids_ready):
    kids = ('kids', 'Mali Odkrywcy', 'Gry, odkrycia i quizy offline', 'applications-education') if kids_ready else (
        'kids-install', 'Mali Odkrywcy', 'Pobierz i zainstaluj aplikacje edukacyjna 2.0', 'system-software-install')
    return (kids,
            ('tube', 'AuroraTube', 'Ogladaj filmy', 'video-x-generic'),
            ('performance', 'Centrum wydajnosci', 'Procesor, pamiec i sterowniki', 'utilities-system-monitor'),
            ('diagnostics', 'Health Check', 'Sprawdz stan urzadzenia', 'dialog-information'),
            ('support', 'Zbierz logi', 'Lokalny ZIP diagnostyczny', 'document-save'),
            ('update', 'Aktualizacje TabletOS', 'Experimental OTA i naprawy', 'system-software-update'))


def modern_aurora_launch(window, action):
    if action=='tube':modern_launch(window,'youtube');return
    if action in ('performance','diagnostics'):modern_launch(window,action);return
    if action=='kids' and not modern_kids_ready():action='kids-install'
    try:
        if action=='kids-install':
            if shutil.which('kgx'):
                subprocess.Popen(['kgx','-e','/usr/bin/tabletos-update-terminal kids-install'])
            elif shutil.which('x-terminal-emulator'):
                subprocess.Popen(['x-terminal-emulator','-e','/usr/bin/tabletos-update-terminal','kids-install'])
            else:modern_error(window,'W terminalu uruchom: sudo tabletos-update kids-install')
            return
        command={'kids':'/usr/bin/tabletos-kids','support':'/usr/local/bin/tabletos-support','update':'/usr/bin/tabletos-update-ui'}.get(action)
        if not command:return
        if not Path(command).is_file():raise RuntimeError('Aplikacja niedostepna. Sprawdz aktualizacje TabletOS.')
        subprocess.Popen([command])
    except (OSError,RuntimeError) as err:modern_error(window,str(err))


def modern_aurora_page(activate, kids_ready=None):
    # A compact, vertically scrollable collection with touch-sized controls.
    if kids_ready is None:kids_ready=modern_kids_ready()
    scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
    box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8,margin=10)
    caption=Gtk.Label(label='Aplikacje przygotowane dla TabletOS',xalign=0,wrap=True)
    caption.get_style_context().add_class('muted');box.pack_start(caption,False,False,4)
    buttons=[]
    for key,title,description,icon in modern_aurora_entries(kids_ready):
        b=Gtk.Button();b.set_size_request(-1,66);b.set_tooltip_text(description)
        b.get_accessible().set_name(title+' - '+description)
        row=Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL,spacing=12,margin=8)
        image=Gtk.Image.new_from_icon_name(icon,Gtk.IconSize.DIALOG)
        row.pack_start(image,False,False,0)
        labels=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=3)
        label=Gtk.Label(label=title,xalign=0);label.get_style_context().add_class('section')
        detail=Gtk.Label(label=description,xalign=0,wrap=True);detail.get_style_context().add_class('muted')
        labels.pack_start(label,False,False,0);labels.pack_start(detail,False,False,0)
        row.pack_start(labels,True,True,0);b.add(row)
        b.connect('clicked',lambda _b,k=key:activate(k));box.pack_start(b,False,False,0)
        buttons.append((key,b))
    scroll.add(box);scroll.aurora_buttons=buttons;return scroll


'''


def launcher_overlay(text):
    if MARK in text:
        if 'modern_aurora_page(open_aurora)' not in text:raise ValueError('Partial Aurora menu overlay')
        compile(text,'aurora-menu-launcher','exec');return text
    text=once(text,'def modern_app_list(window):',MENU+'def modern_app_list(window):')
    text=once(text,"    d = Gtk.Dialog(title='Zainstalowane aplikacje', transient_for=window, flags=0)\n    d.set_default_size(620, 480); d.add_button('Zamknij', Gtk.ResponseType.CLOSE)",
        "    d = Gtk.Dialog(title='Aplikacje TabletOS', transient_for=window, flags=0)\n"
        "    width=window.get_allocated_width();height=window.get_allocated_height()\n"
        "    d.set_default_size(min(620,max(280,width-32)),min(540,max(280,height-48))); d.add_button('Zamknij', Gtk.ResponseType.CLOSE)")
    text=once(text,"    scroll.add(box); d.get_content_area().pack_start(scroll,True,True,6)\n    d.modern_edge = modern_install_edge_drag(d, lambda action:modern_dialog_navigation(d,action))",
        "    scroll.add(box)\n"
        "    def open_aurora(key):\n"
        "        d.response(Gtk.ResponseType.CLOSE)\n"
        "        GLib.idle_add(lambda: (modern_aurora_launch(window,key),False)[1])\n"
        "    notebook=Gtk.Notebook()\n"
        "    notebook.append_page(modern_aurora_page(open_aurora),Gtk.Label(label='Aurora'))\n"
        "    notebook.append_page(scroll,Gtk.Label(label='Wszystkie aplikacje'))\n"
        "    notebook.set_current_page(0)\n"
        "    d.get_content_area().pack_start(notebook,True,True,6)\n"
        "    d.modern_edge = modern_install_edge_drag(d, lambda action:modern_dialog_navigation(d,action))")
    text=once(text,"        assert isinstance(window.modern_edge,Gtk.GestureDrag)",
        "        assert isinstance(window.modern_edge,Gtk.GestureDrag)\n"
        "        for ready,expected in ((False,'kids-install'),(True,'kids')):\n"
        "            chosen=[];page=modern_aurora_page(chosen.append,ready)\n"
        "            assert len(page.aurora_buttons)==6\n"
        "            assert page.aurora_buttons[0][0]==expected\n"
        "            page.aurora_buttons[0][1].emit('clicked');assert chosen==[expected]\n"
        "            page.destroy()\n"
        "        print('PASS: existing Applications dialog, dedicated Aurora collection and Kids action')")
    compile(text,'aurora-menu-launcher','exec');return text


INSTALLER = '''# TABLETOS_FORKY_AURORA_MENU_076
KIDS_TAG='ota-forky-v0.7.9'
KIDS_VERSION='2.0.0'
KIDS_NAME='tabletos-kids_2.0.0_all.deb'
KIDS_MAX=4*1024*1024
KIDS_PATHS={'usr/share/tabletos-kids/index.html','usr/bin/tabletos-kids',
            'usr/share/applications/tabletos-kids.desktop','usr/share/icons/hicolor/scalable/apps/tabletos-kids.svg'}


def validate_kids_deb(package):
    # Separate package identity and exact payload; no maintainer scripts, symlinks,
    # shell updater replacement, arbitrary files or broader shell OTA allowlist.
    for field,value in (('Package','tabletos-kids'),('Version',KIDS_VERSION),('Architecture','all'),('Depends','chromium')):
        if command([DPKG_DEB,'-f',str(package),field],True).strip()!=value:
            raise ValueError('Nieprawidlowe pole pakietu Kids: '+field)
    tar_members(package,'--ctrl-tarfile',{'control','md5sums'},{'control'})
    tar_members(package,'--fsys-tarfile',KIDS_PATHS,KIDS_PATHS)


def kids_installed_version():
    p=subprocess.run(['/usr/bin/dpkg-query','-W','-f=${db:Status-Status} ${Version}','tabletos-kids'],
                     env=SAFE_ENV,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    fields=p.stdout.split()
    return fields[1] if p.returncode==0 and len(fields)==2 and fields[0]=='installed' else None


def kids_install():
    if not performance_image():raise RuntimeError('Wymagany TabletOS Experimental / Forky.')
    current=kids_installed_version()
    if current==KIDS_VERSION and Path('/usr/bin/tabletos-kids').is_file() and Path('/usr/share/tabletos-kids/index.html').is_file():
        print('Mali Odkrywcy 2.0 sa juz zainstalowani. Otworz aplikacje.');return
    if current not in (None,'0.1.0',KIDS_VERSION):raise RuntimeError('Inna wersja Kids; nie nadpisujemy ani nie cofamy.')
    dpkg_ready()
    print('Pobieranie Mali Odkrywcy '+KIDS_VERSION+' z wydania '+KIDS_TAG,flush=True)
    with tempfile.TemporaryDirectory(prefix='tabletos-kids-',dir=STAGING_DIR) as tmp:
        package=Path(tmp)/KIDS_NAME
        raw=fetch(asset_url(KIDS_TAG,'SHA256SUMS'),65536)
        expected=checksum(raw,KIDS_NAME)
        size,digest=fetch(asset_url(KIDS_TAG,KIDS_NAME),KIDS_MAX,package)
        if not size or digest!=expected:raise ValueError('Niezgodny SHA256 pakietu Kids')
        validate_kids_deb(package)
        package.chmod(0o644);Path(tmp).chmod(0o755)
        args=['--no-install-recommends']+(['--reinstall'] if current==KIDS_VERSION else [])+['install',str(package)]
        allowed={'tabletos-kids':KIDS_VERSION,'tabletos-kids:all':KIDS_VERSION}
        plan=apt_simulate(args);verify_plan(plan,allowed,allow_new=True)
        print(plan,flush=True)
        confirm('Zainstalowac Mali Odkrywcy? SHA256 sprawdzony; pakiet projektu nie ma odrebnego podpisu. Inne pakiety nie beda zmieniane.')
        verify_plan(apt_simulate(args),allowed,allow_new=True)
        command(['/usr/bin/apt-get','--no-remove','-y',*args])
        if kids_installed_version()!=KIDS_VERSION or not Path('/usr/bin/tabletos-kids').is_file() or not Path('/usr/share/tabletos-kids/index.html').is_file():
            raise RuntimeError('Nie potwierdzono instalacji Kids; sprawdz dpkg.')
    print('OK. Zamknij i otworz ponownie Aplikacje > Aurora > Mali Odkrywcy. Bez restartu.')


'''


def updater_overlay(text):
    if MARK in text:
        if 'def validate_kids_deb(' not in text:raise ValueError('Partial Kids installer')
        compile(text,'forky-kids-updater','exec');return text
    if "PERFORMANCE_TAG = 'ota-forky-v'" not in text:raise ValueError('Not a Forky updater')
    # The common updater now has the exact same independent Kids installer.
    # Only re-target the release and identity guard; do not append another action.
    if '# TABLETOS_KIDS_V2_STABLE' in text:
        text=once(text,'# TABLETOS_KIDS_V2_STABLE',MARK)
        text=once(text,"KIDS_TAG='ota-performance-v0.6.21'","KIDS_TAG='ota-forky-v0.7.9'")
        text=once(text,'Wymagany TabletOS Miix Performance / Trixie.','Wymagany TabletOS Experimental / Forky.')
        compile(text,'forky-kids-updater','exec');return text
    text=once(text,'def main():\n',INSTALLER+'def main():\n')
    text=append_action(text,'kids-install')
    text=once(text,"        if args.action == 'wifi-driver': wifi_driver_apply()", "        if args.action == 'kids-install': kids_install()\n        elif args.action == 'wifi-driver': wifi_driver_apply()")
    compile(text,'forky-kids-updater','exec');return text


def terminal_overlay(text):
    if '|kids-install)' in text or '|kids-install|' in text:return text
    return append_terminal_action(text,'kids-install')
