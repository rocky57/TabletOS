#!/usr/bin/env python3
"""Forky-only browser/OSK and edge gesture overlay; preserve Stable source."""
from pathlib import Path

MARK = '# TABLETOS_FORKY_INPUT_073'
FLAGS = ('--ozone-platform=wayland', '--enable-features=WaylandTextInputV3',
         '--enable-wayland-ime', '--wayland-text-input-version=3')
IDS = ('chromium','chromium-browser','Chromium','org.chromium.Chromium',
       'google-chrome','google-chrome-stable','Google-chrome','Google-chrome-stable',
       'com.google.Chrome','firefox','firefox-esr','org.mozilla.firefox',
       'brave-browser','brave-browser-stable','com.brave.Browser')
STATUSES = ('ready','disabled','start-failed','swipe','locked','busy','osk-hidden',
            'osk-hide-failed','osk-unknown','local-back','no-active','focus-changed',
            'browser-back','browser-back-failed','escape','escape-failed','osk-shown','osk-show-failed')

def once(text, old, new):
    if text.count(old)!=1: raise ValueError('Forky input anchor mismatch: '+repr(old[:180]))
    return text.replace(old,new,1)


def web_overlay(text):
    if MARK in text:return text
    text=once(text,'# AURORA_31_BROWSER_RECOVERY','# AURORA_31_BROWSER_RECOVERY\n'+MARK)
    text=once(text,"    chromium=shutil.which('chromium') or shutil.which('chromium-browser')",
                   "    chromium=shutil.which('chromium') or shutil.which('chromium-browser') or shutil.which('google-chrome') or shutil.which('google-chrome-stable')")
    text=once(text,"                if backend!='auto': argv+=['--ozone-platform='+backend]",
                   "                if backend=='wayland': argv+=list("+repr(FLAGS)+")\n                elif backend=='x11': argv+=['--ozone-platform=x11']")
    # Keep the existing X11 fallback and profile, no security/DRM flags.
    start=text.index("<<'WEBPY'\n")+len("<<'WEBPY'\n")
    end=text.index('\nWEBPY',start)
    compile(text[start:end],'tabletos-web','exec')
    return text


HELPERS='''# TABLETOS_FORKY_INPUT_073
MODERN_FORKY_WAYLAND_FLAGS = '''+repr(FLAGS)+'''
MODERN_FORKY_BROWSER_IDS = '''+repr(IDS)+'''
MODERN_FORKY_INPUT_STATUS = '''+repr(STATUSES)+'''

def modern_forky_browser_active():
    return modern_short_command(['/usr/bin/wlrctl','toplevel','find','state:active']+['app_id:'+i for i in MODERN_FORKY_BROWSER_IDS],1.8)[0]


def modern_forky_input_status(kind, status):
    # Fixed enums only: no key logging, app titles, URLs or browser history.
    if kind not in ('back','keyboard') or status not in MODERN_FORKY_INPUT_STATUS:return
    try:
        import tempfile
        runtime=Path(os.environ['XDG_RUNTIME_DIR'])
        if runtime.stat().st_uid!=os.getuid():return
        with tempfile.NamedTemporaryFile(mode='w',prefix='.input-',dir=runtime,delete=False) as f:
            tmp=Path(f.name);f.write(status+'\\n')
        try:tmp.replace(runtime/('tabletos-'+kind+'-status'))
        finally:tmp.unlink(missing_ok=True)
    except (OSError,KeyError):pass


def modern_forky_set_osk(visible):
    return modern_short_command(['/usr/bin/busctl','--user','--auto-start=no','--timeout=2s','call','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','SetVisible','b','true' if visible else 'false'],2.3)[0]


'''


def launcher_overlay(text):
    if MARK in text:return text
    text=once(text,'def modern_browser_command(url, which):',HELPERS+'def modern_browser_command(url, which):')
    text=once(text,"    browser = which('chromium') or which('chromium-browser')\n    return [browser, '--disable-background-mode', '--app=' + url] if browser else ([firefox, '--new-window', url] if firefox else None)",
        "    browser = which('chromium') or which('chromium-browser') or which('google-chrome') or which('google-chrome-stable')\n    flags=list(MODERN_FORKY_WAYLAND_FLAGS) if os.environ.get('WAYLAND_DISPLAY') else []\n    target=url if url=='https://www.google.com/' else '--app='+url\n    return [browser, '--disable-background-mode', *flags, target] if browser else ([firefox, '--new-window', url] if firefox else None)")
    text=once(text,"    return [browser]+(['--ozone-platform=wayland'] if wayland else [])+['--disable-background-mode','https://www.google.com/']",
                   "    return [browser]+(list(MODERN_FORKY_WAYLAND_FLAGS) if wayland else [])+['--disable-background-mode','https://www.google.com/']")
    # Stevia's documented API is a readable Visible property and SetVisible.
    start=text.index('def modern_osk_visible():\n');end=text.index('\ndef modern_session_unlocked():',start)
    if 'sm.puri.OSK0' not in text[start:end] or 'GetVisible' not in text[start:end]:raise ValueError('OSK API anchor changed')
    text=text[:start]+'''def modern_osk_visible():
    args=['/usr/bin/busctl','--user','--auto-start=no','--timeout=2s','get-property','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','Visible']
    for _ in range(2):
        ok,out=modern_short_command(args,2.3)
        if ok and out in ('b true','b false'):return out=='b true'
    return None


def modern_hide_osk():
    return modern_forky_set_osk(False)

'''+text[end:]
    text=once(text,"    return direction=='back' and dx<=-55 and abs(dx)>=1.5*abs(dy)",
                   "    return direction=='back' and dx<=(-40 if landscape else -45) and abs(dx)>=(1.25 if landscape else 1.4)*abs(dy)")
    text=once(text,"        if dead[0] or not unlocked[0] or busy[0]:return\n        busy[0]=True",
        "        kind='keyboard' if direction=='keyboard' else 'back'\n        if dead[0] or not unlocked[0]:\n            if direction!='menu':modern_forky_input_status(kind,'locked')\n            return\n        if busy[0]:\n            if direction!='menu':modern_forky_input_status(kind,'busy')\n            return\n        busy[0]=True")
    text=once(text,"                if dead[0] or not modern_session_unlocked():return\n                keyboard=modern_osk_visible()",
        "                if dead[0] or not modern_session_unlocked():\n                    if direction!='menu':modern_forky_input_status(kind,'locked')\n                    return\n                if direction=='keyboard':\n                    ok=modern_forky_set_osk(True)\n                    modern_forky_input_status('keyboard','osk-shown' if ok else 'osk-show-failed');return\n                keyboard=modern_osk_visible()")
    start=text.index('                if keyboard is True:\n                    if not dead[0] and modern_session_unlocked():modern_hide_osk()\n                    return\n',text.index('def modern_start_system_gestures'))
    end=text.index('            finally:\n',start)
    old=text[start:end]
    if old.count("'app_id:chromium',")!=2 or "wtype','-m','alt','-k','Left'" not in old:raise ValueError('Back dispatch anchor changed')
    text=text[:start]+'''                if keyboard is True:
                    if not dead[0] and modern_session_unlocked():
                        ok=modern_hide_osk();modern_forky_input_status('back','osk-hidden' if ok else 'osk-hide-failed')
                    else:modern_forky_input_status('back','locked')
                    return
                if keyboard is not False:
                    modern_forky_input_status('back','osk-unknown');return
                if modern_short_command(['/usr/bin/wlrctl','toplevel','find','state:active','title:TabletOS Aurora Home'])[0]:
                    result='local-back';modern_forky_input_status('back','local-back');return
                if not modern_short_command(['/usr/bin/wlrctl','toplevel','find','state:active'],1.8)[0]:
                    modern_forky_input_status('back','no-active');return
                browser=modern_forky_browser_active()
                choice=modern_gesture_choice(direction,keyboard,browser)
                if dead[0] or not modern_session_unlocked():
                    modern_forky_input_status('back','locked');return
                # Fail closed if keyboard/lock status changed. No injected text.
                if modern_osk_visible() is not False:
                    modern_forky_input_status('back','osk-unknown');return
                if choice=='browser-back':
                    if modern_forky_browser_active() and not dead[0] and modern_session_unlocked():
                        ok=modern_short_command(['/usr/bin/wtype','-m','alt','-k','Left','-M','alt'],1.8)[0]
                        modern_forky_input_status('back','browser-back' if ok else 'browser-back-failed')
                    else:modern_forky_input_status('back','focus-changed')
                elif choice=='escape':
                    if not modern_forky_browser_active() and modern_short_command(['/usr/bin/wlrctl','toplevel','find','state:active'],1.8)[0] and not dead[0] and modern_session_unlocked():
                        ok=modern_short_command(['/usr/bin/wtype','-k','Escape'],1.8)[0]
                        modern_forky_input_status('back','escape' if ok else 'escape-failed')
                    else:modern_forky_input_status('back','focus-changed')
'''+text[end:]
    # Keep Home dimensions, and separate the right strip from it.
    text=once(text,'            Layer.set_margin(surface,Layer.Edge.TOP,72);Layer.set_margin(surface,Layer.Edge.BOTTOM,70);surface.set_default_size(22,120)',
                   '            Layer.set_margin(surface,Layer.Edge.TOP,56);Layer.set_margin(surface,Layer.Edge.BOTTOM,96);surface.set_default_size(44,120)')
    text=once(text,"        area=Gtk.DrawingArea();area.set_size_request(1,22) if direction=='menu' else area.set_size_request(22,1)",
                   "        area=Gtk.DrawingArea();area.set_size_request(1,22) if direction=='menu' else area.set_size_request(44,1)")
    text=once(text,"        state={'start':0.,'source':0,'valid':False,'y':0.}",'''        if direction=='back':
            def back_geometry(_widget, allocation):
                try:
                    path=Path(os.environ['XDG_RUNTIME_DIR'])/'tabletos-back-geometry.json'
                    data={'actual_width':allocation.width,'actual_height':allocation.height}
                    if not path.exists() or json.loads(path.read_text())!=data:
                        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data));tmp.replace(path)
                except (OSError,ValueError,KeyError):pass
            area.connect('size-allocate',back_geometry)
        state={'start':0.,'source':0,'valid':False,'held':False,'y':0.}''')
    text=once(text,"        def begin(_g,x,y):state['valid']=False;state['y']=y;state['x']=x\n        def update(g,dx,dy):\n            good=modern_system_swipe",
                   "        def begin(_g,x,y):state['valid']=False;state['held']=False;state['y']=y;state['x']=x\n        def update(g,dx,dy):\n            if state['held']:return\n            good=modern_system_swipe")
    text=once(text,"            if state['valid'] and unlocked[0] and not dead[0]:flash();action(direction)",
                   "            if state['valid'] and not state['held'] and unlocked[0] and not dead[0]:\n                if direction=='back':modern_forky_input_status('back','swipe')\n                flash();action(direction)")
    # The transparent Home zone can overlap Phosh's native long press.
    # Implement the same explicit center-long-press action, not an always-visible OSK.
    text=once(text,"        drag.connect('drag-begin',begin);drag.connect('drag-update',update);drag.connect('drag-end',end)\n        def destroy(*_):",
        """        drag.connect('drag-begin',begin);drag.connect('drag-update',update);drag.connect('drag-end',end)
        if direction=='menu':
            hold=Gtk.GestureLongPress.new(area);hold.set_touch_only(True);hold.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            def long_press(g,x,y):
                width=area.get_allocated_width()
                if state['valid'] or not unlocked[0] or dead[0] or abs(x-width/2)>min(110,width/4):return
                state['held']=True;state['valid']=False;g.set_state(Gtk.EventSequenceState.CLAIMED)
                action('keyboard')
            hold.connect('pressed',long_press);surface.gesture_hold=hold
        def destroy(*_):""")
    text=once(text,"                stop_global();global_stop[0]=modern_start_system_gestures(window,edge_navigation)\n                pref.parent.mkdir(parents=True,exist_ok=True);pref.write_text('on\\n')\n            else:stop_global();pref.unlink(missing_ok=True)",
        "                stop_global();global_stop[0]=modern_start_system_gestures(window,edge_navigation)\n                modern_forky_input_status('back','ready')\n                pref.parent.mkdir(parents=True,exist_ok=True);pref.write_text('on\\n')\n            else:\n                stop_global();pref.unlink(missing_ok=True);modern_forky_input_status('back','disabled')")
    # A failed startup must be visible in the diagnostic bundle.
    text=once(text,"            modern_error(window,str(err)[:200])\n    system_gestures.connect('toggled',set_global);window.connect('destroy',stop_global)",
                   "            modern_forky_input_status('back','start-failed')\n            modern_error(window,str(err)[:200])\n    system_gestures.connect('toggled',set_global);window.connect('destroy',stop_global)")
    compile(text,'forky-input-launcher','exec')
    return text


def support_overlay(text):
    if MARK in text:return text
    text=once(text,"        ('Screen keyboard',['gsettings','get','org.gnome.desktop.a11y.applications','screen-keyboard-enabled']),",
        "        ('Screen keyboard',['gsettings','get','org.gnome.desktop.a11y.applications','screen-keyboard-enabled']),\n        ('OSK visible',['busctl','--user','--auto-start=no','--timeout=2s','get-property','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','Visible']),\n        ('Browser packages',['dpkg-query','-W','-f','${binary:Package} ${Version}\\n','chromium','google-chrome-stable','brave-browser','firefox-esr']),")
    text=once(text,"    for file in ('image-version','shell-version','distribution-suite'):",
        """    # TABLETOS_FORKY_INPUT_073: fixed metadata only, never raw browser logs.
    runtime=Path(os.environ.get('XDG_RUNTIME_DIR','/nonexistent'))
    pref=Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'tabletos'/'system-gestures'
    try:enabled=pref.read_text().strip()=='on'
    except OSError:enabled=False
    sections.append('=== Input and gestures ===\\nSystem gestures: '+('on' if enabled else 'off'))
    for kind in ('back','keyboard'):
        try:
            value=(runtime/('tabletos-'+kind+'-status')).read_text().strip()
            if value not in """+repr(STATUSES)+""":value='unknown'
        except OSError:value='unavailable'
        sections.append(kind+' status: '+value)
    for file in ('image-version','shell-version','distribution-suite'):""")
    text=once(text,"    for name in ('tabletos-display-history.jsonl','tabletos-gesture.json'):",
        "    for name in ('tabletos-display-history.jsonl','tabletos-gesture.json','tabletos-back-geometry.json'):")
    compile(text,'forky-support-ui','exec');return text
