#!/usr/bin/env python3
"""Forky-only hardware/UI overlay. Stable and kernel recipes are untouched."""
from pathlib import Path


def once(text,old,new):
    if text.count(old)!=1:raise ValueError('Reliability source anchor changed: '+repr(old[:180]))
    return text.replace(old,new,1)


def rootfs_overlay(text):
    text=once(text,'phosh-osk-stevia xdg-desktop-portal-phosh ',
              'phosh-osk-stevia xdg-desktop-portal-phosh gir1.2-gtklayershell-0.1 python3-gi-cairo wlrctl wtype ')
    anchor='# Assert the session entrypoints exist before publishing the rootfs.'
    return once(text,anchor,'bash "$repo/tools/forky/runtime/install.sh" "$root"\n'+anchor)


def launcher_overlay(text):
    text=once(text,"MODERN_UI_REVISION = 'aurora-3.9-landscape-edge'","MODERN_UI_REVISION = 'aurora-4.1-forky-gesture-height'")
    text=once(text,'    if width>height:return (max(12,width//20),min(56,max(36,height//10)),True)',
                   '    if width>height:return (min(8,width//20),min(88,max(64,height*14//100)),True)')
    text=once(text,'        if policy is None or policy==bottom_policy[0]:return\n        margin,height,_landscape=policy;surface,area=bottom[0]',
                   '        if policy is None:return\n        policy=(*policy,rect.width,rect.height)\n        if policy==bottom_policy[0]:return\n        margin,height,_landscape,screen_width,_screen_height=policy;surface,area=bottom[0]')
    text=once(text,'        area.set_size_request(1,height);surface.set_size_request(1,height);surface.resize(1,height)',
                   '        target=max(1,screen_width-2*margin)\n        area.set_size_request(target,height);surface.set_size_request(target,height)\n        surface.set_default_size(target,height);surface.resize(target,height)\n        print("TABLETOS_GESTURE requested %dx%d monitor %dx%d" % (target,height,screen_width,_screen_height),flush=True)')
    text=once(text,"        if direction=='menu':bottom[0]=(surface,area);update_bottom_geometry()",'''        if direction=='menu':
            bottom[0]=(surface,area);update_bottom_geometry()
            def geometry(_widget, allocation):
                try:
                    path=Path(os.environ['XDG_RUNTIME_DIR'])/'tabletos-gesture.json'
                    data={'actual_width':allocation.width,'actual_height':allocation.height,'requested':list(bottom_policy[0]) if bottom_policy[0] else None}
                    if not path.exists() or json.loads(path.read_text())!=data:
                        tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(data));tmp.replace(path)
                        print('TABLETOS_GESTURE actual %dx%d' % (allocation.width,allocation.height),flush=True)
                except (OSError,ValueError,KeyError):pass
            area.connect('size-allocate',geometry)''')
    text=once(text,"    classic_diag=Gtk.Button(label='Klasyczna diagnostyka');",'''    support=Gtk.Button(label='Zbierz logi');support.connect('clicked',lambda *_:(pop.popdown(),subprocess.Popen(['/usr/local/bin/tabletos-support'])));options.pack_start(support,False,False,0)
    if Path('/var/lib/tabletos/firstboot-pending').is_file():
        setup=Gtk.Button(label='Ustaw pierwsze haslo');setup.connect('clicked',lambda *_:(pop.popdown(),subprocess.Popen(['/usr/local/bin/tabletos-firstboot-ui'])));options.pack_start(setup,False,False,0)
    classic_diag=Gtk.Button(label='Klasyczna diagnostyka');''')
    marker='    window.modern_widgets = (grid, dock, chooser, cache, search, category, css_errors, rings)'
    text=once(text,marker,"    if home and '--smoke-test' not in sys.argv:\n        modern_forky_trace(window)\n"+marker)
    trace=(Path(__file__).parent/'runtime'/'trace.py').read_text()
    text=once(text,'def create_window():\n    if',trace+'\n\ndef create_window():\n    if')
    text=browser_input_module().launcher_overlay(text)
    text=portrait_layout_module().launcher_overlay(text)
    text=home_navigation_module().launcher_overlay(text)
    text=aurora_menu_module().launcher_overlay(text)
    compile(text,'forky-launcher','exec')
    return text


# TABLETOS_FORKY_INPUT_073
# The overlay is called only in the disposable Forky checkout.
def browser_input_module():
    import importlib.util
    p=Path(__file__).with_name('browser-input.py')
    spec=importlib.util.spec_from_file_location('forky_browser_input',p)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def web_overlay(text):
    return browser_input_module().web_overlay(text)


# TABLETOS_FORKY_PORTRAIT_074
# Applied after the input overlay in the disposable Forky checkout only.
def portrait_layout_module():
    import importlib.util
    p=Path(__file__).with_name('portrait-layout.py')
    spec=importlib.util.spec_from_file_location('forky_portrait_layout',p)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

# TABLETOS_FORKY_HOME_075
# Preserve visible search categories, not hidden Home category swipes.
def home_navigation_module():
    import importlib.util
    p=Path(__file__).with_name('home-navigation.py')
    spec=importlib.util.spec_from_file_location('forky_home_navigation',p)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module

# TABLETOS_FORKY_AURORA_MENU_076
def aurora_menu_module():
    import importlib.util
    p=Path(__file__).with_name('aurora-menu.py')
    spec=importlib.util.spec_from_file_location('forky_aurora_menu',p)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module
