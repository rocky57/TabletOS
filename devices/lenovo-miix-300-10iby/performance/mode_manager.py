#!/usr/bin/python3
"""TabletOS 2-in-1 policy. No privileged input access, no global key logging."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time

MODES = ('auto', 'laptop', 'tablet')
ROT = ('org.gnome.settings-daemon.peripherals.touchscreen', 'orientation-lock')
OSK = ('org.gnome.desktop.a11y.applications', 'screen-keyboard-enabled')


def command(args, timeout=4):
    try:
        p = subprocess.run(args, text=True, errors='replace', stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=timeout, env={**os.environ, 'LC_ALL':'C'})
        return p.returncode, p.stdout.strip() if p.returncode == 0 else (p.stderr.strip() or p.stdout.strip())[:400]
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)


def config_path():
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config')))/'tabletos'/'device-mode'


def atomic_text(path, text):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, name = tempfile.mkstemp(prefix='.mode-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream: stream.write(text)
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


def preference():
    try: mode = config_path().read_text().strip()
    except OSError: mode = 'auto'
    return mode if mode in MODES else 'auto'


def external_keyboard(properties, usb_parent=False):
    """Only full-keyboard USB/Bluetooth events, not power buttons or virtual OSKs.

    Other docks can be selected manually. A missing udev property is not proof
    of a disconnected proprietary keyboard.
    """
    if properties.get('ID_INPUT_KEYBOARD') != '1': return False
    if not re.fullmatch(r'/dev/input/event\d+', properties.get('DEVNAME','')): return False
    bus = properties.get('ID_BUS','').lower()
    return bus in ('usb', 'bluetooth') or usb_parent


def input_inventory(context=None):
    import pyudev
    context = context or pyudev.Context()
    result = []
    for device in context.list_devices(subsystem='input'):
        props = device.properties
        if not re.fullmatch(r'/dev/input/event\d+', props.get('DEVNAME','')): continue
        keys = [k for k in ('KEYBOARD','TOUCHSCREEN','TOUCHPAD','MOUSE','SWITCH') if props.get('ID_INPUT_'+k)=='1']
        if not keys: continue
        usb = device.find_parent('usb', 'usb_device') is not None
        result.append({'node':props['DEVNAME'], 'types':keys, 'bus':props.get('ID_BUS','usb' if usb else 'unknown'),
                       'external_keyboard':external_keyboard(props, usb)})
    return sorted(result, key=lambda x:x['node'])


def effective_mode(request, keyboard, vm=False):
    if request not in MODES: raise ValueError('Unknown mode')
    if request != 'auto': return request
    if vm: return 'vm'
    if keyboard is None: return 'unknown'
    return 'laptop' if keyboard else 'tablet'


def set_bool(pair, val):
    rc, old = command(['gsettings','get',*pair])
    wanted = 'true' if val else 'false'
    if rc or old not in ('true','false'): return False, old or 'Setting unavailable'
    if old != wanted:
        rc, err = command(['gsettings','set',*pair,wanted])
        if rc: return False, err
    rc, current = command(['gsettings','get',*pair])
    return (rc==0 and current==wanted), current


# AURORA_31_DOCK_ORIENTATION

def landscape_pref_path():
    return config_path().with_name('landscape-direction')


def landscape_flipped():
    try: return landscape_pref_path().read_text().strip() == 'flipped'
    except OSError: return False


def landscape_transform(text, flipped=False):
    """Only one enabled internal output, current mode known. Never switch HDMI.
    Return a transform request or None. Leave ambiguous panel orientation alone.
    """
    outputs = []
    for line in text.splitlines():
        if line and not line[0].isspace():
            outputs.append({'name':line.split()[0], 'lines':[]})
        elif outputs: outputs[-1]['lines'].append(line.strip())
    enabled = [x for x in outputs if 'Enabled: yes' in x['lines']]
    if len(enabled)!=1: return None
    output = enabled[0]
    if not re.fullmatch(r'(?:eDP|DSI|LVDS)-\d+', output['name']): return None
    mode = next((re.match(r'(\d+)x(\d+) px.*\bcurrent\b',x) for x in output['lines'] if re.match(r'(\d+)x(\d+) px.*\bcurrent\b',x)), None)
    transform = next((x.split(':',1)[1].strip() for x in output['lines'] if x.startswith('Transform:')),None)
    if mode is None or transform not in ('normal','90','180','270'): return None
    w,h = map(int,mode.groups())
    # The former policy accepted an upside-down landscape (180/270).
    # Pick a deterministic dock transform with a persistent user reversal.
    target = ('180' if w>=h else '270') if flipped else ('normal' if w>=h else '90')
    if transform == target: return None
    return output['name'], target


def request_landscape():
    rc, text = command(['wlr-randr'])
    if rc: return 'Display query unavailable'
    change = landscape_transform(text, landscape_flipped())
    if not change: return 'No safe transform change required or identified'
    output, transform = change
    args = ['wlr-randr','--output',output,'--transform',transform]
    rc, err = command(args+['--dryrun'])
    if rc: return 'Landscape dry run rejected: '+err
    rc, err = command(args)
    if rc: return 'Landscape request failed: '+err
    rc, current = command(['wlr-randr'])
    if rc: return 'Landscape requested; readback unavailable'
    if landscape_transform(current, landscape_flipped()) == change:
        return 'Landscape requested; waiting for compositor'
    return 'Landscape requested; readback checked'


def apply_mode(mode, vm=False):
    if mode not in ('laptop','tablet'): return {'note':'VM auto policy or input state unknown; settings unchanged'}
    ok, detail = set_bool(ROT, mode=='laptop')
    osk_ok, osk_detail = set_bool(OSK, mode=='tablet')
    result = {'rotation_setting':ok,'rotation_readback':detail,'osk_setting':osk_ok,'osk_readback':osk_detail}
    if mode=='laptop' and ok and not vm: result['landscape']=request_landscape()
    return result


def vm_detected():
    return command(['systemd-detect-virt','--vm','--quiet'])[0]==0


def runtime_path():
    p = Path(os.environ.get('XDG_RUNTIME_DIR','/nonexistent'))
    try:
        if p.stat().st_uid == os.getuid(): return p/'tabletos-mode.json'
    except OSError: pass
    return None


def inspect_mode(context=None, vm=None):
    try:
        devices = input_inventory(context)
        keyboards = [d for d in devices if d['external_keyboard']]
        connected = bool(keyboards)
    except (ImportError, OSError, RuntimeError) as exc:
        devices=[]; connected=None; keyboards=[]
    vm = vm_detected() if vm is None else vm
    request = preference()
    return {'requested':request,'effective':effective_mode(request,connected,vm),
            'external_keyboard':connected,'devices':devices,'vm':vm,'monotonic':time.monotonic()}


def watch():
    import pyudev
    from gi.repository import Gio, GLib
    if os.getuid()==0: raise RuntimeError('Run the mode manager as the desktop user')
    import fcntl
    state_path=runtime_path()
    if not state_path: raise RuntimeError('No user runtime directory')
    lock=(state_path.parent/'tabletos-mode.lock').open('a')
    try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:return
    vm = vm_detected()
    context=pyudev.Context(); monitor=pyudev.Monitor.from_netlink(context)
    monitor.filter_by(subsystem='input'); monitor.start()
    previous=[None]; settings=[{}]; pending=[0]
    def update():
        pending[0]=0
        try:
            state=inspect_mode(context,vm)
            key=(state['requested'],state['effective'])
            if key!=previous[0]:
                settings[0]=apply_mode(state['effective'],vm)
                if state['effective'] not in ('laptop','tablet') or (settings[0].get('rotation_setting') and settings[0].get('osk_setting')):previous[0]=key
                print('TabletOS mode:',key,settings[0],flush=True)
            elif state['effective']=='laptop' and not vm:
                # Reconcile a late output/sensor event even when keyboard mode
                # did not change. Do not touch tablet-mode auto rotation.
                settings[0]['landscape']=request_landscape()
            state['settings']=settings[0]
            path=runtime_path()
            if path: atomic_text(path,json.dumps(state,ensure_ascii=False)+'\n')
        except Exception as exc: print('TabletOS mode update:',exc,flush=True)
        return False
    def schedule(*_):
        if pending[0]: GLib.source_remove(pending[0])
        pending[0]=GLib.timeout_add(450,update)
    def device_event(*_):
        for _n in range(64):
            if monitor.poll(timeout=0) is None: break
        schedule(); return True
    GLib.io_add_watch(monitor.fileno(),GLib.PRIORITY_DEFAULT,GLib.IOCondition.IN,device_event)
    config_path().parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    config_monitor=Gio.File.new_for_path(str(config_path().parent)).monitor_directory(Gio.FileMonitorFlags.NONE,None)
    watched={config_path().name,landscape_pref_path().name}
    config_monitor.connect('changed',lambda _m,f,o,e:schedule() if f.get_basename() in watched or (o and o.get_basename() in watched) else None)
    def fallback(): schedule(); return True
    GLib.timeout_add_seconds(30,fallback)
    # Phoc can announce its panel and the accelerometer after autostart.
    # Retry a few times quickly, then use the existing slow reconciliation.
    if not vm:
        for seconds in (2,5,10,20):
            GLib.timeout_add_seconds(seconds,lambda: (schedule(),False)[1])
    update(); GLib.MainLoop().run()


def main():
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group()
    g.add_argument('--watch',action='store_true'); g.add_argument('--set',choices=MODES)
    g.add_argument('--toggle-rotation',action='store_true'); g.add_argument('--keyboard',choices=('show','hide'))
    g.add_argument('--flip-landscape',action='store_true',help='Remember a 180-degree reversal for physical laptop mode')
    a=p.parse_args()
    if a.watch: watch(); return 0
    if a.set:
        if os.getuid()==0: raise RuntimeError('Use the desktop user')
        atomic_text(config_path(),a.set+'\n'); state=inspect_mode(); state['settings']=apply_mode(state['effective'],state['vm']); print(json.dumps(state))
        return 0 if state['effective'] not in ('laptop','tablet') or (state['settings'].get('rotation_setting') and state['settings'].get('osk_setting')) else 1
    if a.flip_landscape:
        state=inspect_mode()
        if os.getuid()==0 or state['vm'] or state['effective']!='laptop':
            print('Select physical Laptop mode first'); return 1
        atomic_text(landscape_pref_path(),'normal\n' if landscape_flipped() else 'flipped\n')
        print(request_landscape()); return 0
    if a.toggle_rotation:
        rc, val=command(['gsettings','get',*ROT]); ok, detail=set_bool(ROT,val=='false') if rc==0 and val in ('true','false') else (False,val)
        print(detail); return 0 if ok else 1
    if a.keyboard:
        rc,detail=command(['busctl','--user','--auto-start=no','call','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','SetVisible','b','true' if a.keyboard=='show' else 'false']); print(detail);return rc
    print(json.dumps(inspect_mode(),indent=2)); return 0

if __name__=='__main__': raise SystemExit(main())
