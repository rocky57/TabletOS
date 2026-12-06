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


def landscape_transform(text, flipped=False, reverse_current=False):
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
    if reverse_current:
        return output['name'], {'normal':'180','180':'normal','90':'270','270':'90'}[transform]
    w,h = map(int,mode.groups())
    # The former policy accepted an upside-down landscape (180/270).
    # Pick a deterministic dock transform with a persistent user reversal.
    target = ('180' if w>=h else '270') if flipped else ('normal' if w>=h else '90')
    if transform == target: return None
    return output['name'], target


# AURORA_0615_LOCK_GUARD

def rotation_unlocked():
    rc,out=command(['/usr/bin/busctl','--user','--auto-start=no','call','org.gnome.ScreenSaver','/org/gnome/ScreenSaver','org.gnome.ScreenSaver','GetActive'],timeout=1)
    return rc==0 and out=='b false'


def request_landscape(reverse_current=False):
    if not rotation_unlocked():return 'Display rotation deferred: locked or lock status unknown'
    rc, text = command(['wlr-randr'])
    if rc: return 'Display query unavailable'
    change = landscape_transform(text, landscape_flipped(), reverse_current)
    if not change: return 'No safe transform change required or identified'
    output, transform = change
    args = ['wlr-randr','--output',output,'--transform',transform]
    rc, err = command(args+['--dryrun'])
    if rc: return 'Landscape dry run rejected: '+err
    if not rotation_unlocked():return 'Display rotation deferred: lock status changed'
    rc, err = command(args)
    if rc: return 'Landscape request failed: '+err
    rc, current = command(['wlr-randr'])
    if rc: return 'Landscape requested; readback unavailable'
    if landscape_transform(current, landscape_flipped(), reverse_current) == change:
        return 'Landscape requested; waiting for compositor'
    return 'Landscape requested; readback checked'


def apply_mode(mode, vm=False):
    if mode not in ('laptop','tablet'): return {'note':'VM auto policy or input state unknown; settings unchanged'}
    ok, detail = set_bool(ROT, mode=='laptop')
    osk_ok, osk_detail = set_bool(OSK, mode=='tablet')
    result = {'rotation_setting':ok,'rotation_readback':detail,'osk_setting':osk_ok,'osk_readback':osk_detail}
    # TABLETOS_KEYBOARD_ROTATION_FREEZE: AURORA_0616_KEYBOARD_ROTATION
    # Lock the current orientation; never force an output transform on
    # keyboard attach, detach, mode changes, or automatic reconciliation.
    return result


def vm_detected():
    return command(['systemd-detect-virt','--vm','--quiet'])[0]==0


def runtime_path():
    p = Path(os.environ.get('XDG_RUNTIME_DIR','/nonexistent'))
    try:
        if p.stat().st_uid == os.getuid(): return p/'tabletos-mode.json'
    except OSError: pass
    return None


def rtl8723bs_state(root=Path('/sys/module/r8723bs/parameters')):
    values={}
    for key in ('rtw_ips_mode','rtw_power_mgnt'):
        try:values[key]=(root/key).read_text().strip()
        except OSError:values[key]=None
    return {'parameters':values,'active':all(v=='0' for v in values.values())}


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
            'external_keyboard':connected,'devices':devices,'vm':vm,'monotonic':time.monotonic(),
            'rtl8723bs':rtl8723bs_state()}


# AURORA_0613_SMART_WAKE: opt-in policy, no privilege escalation or unlock API.
WAKE_KEYS = ('raise', 'cover')
WAKE_SECONDS = 12
WAKE_COOLDOWN = 18


def wake_preferences(path=None):
    p = config_path().with_name('smart-wake.json') if path is None else Path(path)
    try:
        data = json.loads(p.read_text())
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict): data = {}
    return {k: data.get(k) is True for k in WAKE_KEYS}


def lid_switch_present(root='/sys/class/input'):
    # SW_LID is bit zero of the kernel's switch capability bitmap.
    # No evdev event reads, no input group, no inference from the keyboard dock.
    for node in Path(root).glob('input*/capabilities/sw'):
        try:
            if int(node.read_text().split()[-1], 16) & 1: return True
        except (OSError, ValueError, IndexError): pass
    return False


def accelerometer_path(root='/sys/bus/iio/devices'):
    nodes = [p for p in Path(root).glob('iio:device*')
             if all((p/('in_accel_'+axis+'_raw')).is_file() for axis in 'xyz')]
    return nodes[0] if len(nodes) == 1 else None


def acceleration_vector(path):
    # Read only; never change sensor range, buffer or sampling configuration.
    import math
    if path is None: return None
    try:
        values = tuple(float((path/('in_accel_'+axis+'_raw')).read_text()) for axis in 'xyz')
        length = math.hypot(*values)
        if not math.isfinite(length) or length <= 0: return None
        return tuple(v/length for v in values)
    except (OSError, ValueError, OverflowError): return None


def motion_changed(before, after):
    if before is None or after is None: return False
    if isinstance(before, str) or isinstance(after, str):
        valid = ('normal', 'bottom-up', 'left-up', 'right-up')
        return before in valid and after in valid and before != after
    # About 27 degrees of tilt. Two consecutive samples are required below.
    return sum(a*b for a,b in zip(before, after)) < 0.89


class WakeMotion:
    def __init__(self): self.reset()
    def reset(self): self.base = None; self.count = 0
    def feed(self, sample):
        if sample is None:
            self.reset(); return False
        if self.base is None or isinstance(self.base, str) != isinstance(sample, str):
            self.base = sample; self.count = 0; return False
        if not motion_changed(self.base, sample):
            self.count = 0; return False
        self.count += 1
        if self.count < 2: return False
        self.base = sample; self.count = 0; return True


def internal_power_output(text):
    # wlopm lists output name and power mode. Fail closed for any unknown
    # format or multiple outputs; never operate on '*' or an external monitor.
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) != 1: return None
    m = re.fullmatch(r'((?:DSI|eDP|LVDS)-[0-9]+):?\s+(on|off)', lines[0], re.I)
    return (m[1], m[2].lower()) if m else None


def wake_action_allowed(active, locked, phosh_active, lid_present, lid, output):
    return (active is True and locked is True and phosh_active is True
            and (not lid_present or lid is False)
            and output is not None and output[1] == 'off')


def should_reblank(active, locked, phosh_active, output, target, idle_ms, elapsed):
    return (active is True and locked is True and phosh_active is True
            and output == (target, 'on') and elapsed >= WAKE_SECONDS
            and type(idle_ms) is int and idle_ms >= elapsed*1000)


class SmartWakeBus:
    """Existing session/system D-Bus interfaces. Every call has a short timeout."""
    def __init__(self):
        from gi.repository import Gio, GLib
        self.Gio, self.GLib = Gio, GLib
        self.system = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self.sensor_claimed = False
        self.login_path = None

    def call(self, bus, dest, path, interface, method, signature=None, values=()):
        try:
            args = self.GLib.Variant(signature, values) if signature else None
            answer = bus.call_sync(dest, path, interface, method, args, None,
                                   self.Gio.DBusCallFlags.NO_AUTO_START, 900, None)
            return answer.unpack()
        except (self.GLib.Error, ValueError, TypeError): return None

    def property(self, bus, dest, path, interface, name):
        result = self.call(bus, dest, path, 'org.freedesktop.DBus.Properties', 'Get', '(ss)', (interface,name))
        return result[0] if result and len(result)==1 else None

    def session_state(self):
        name='org.freedesktop.login1'; mgr='/org/freedesktop/login1'
        if self.login_path is None:
            sid=os.environ.get('XDG_SESSION_ID','')
            if re.fullmatch(r'[A-Za-z0-9_-]{1,64}',sid):
                value=self.call(self.system,name,mgr,name+'.Manager','GetSession','(s)',(sid,))
            else:
                value=self.call(self.system,name,mgr,name+'.Manager','GetSessionByPID','(u)',(os.getpid(),))
            if not value: return None,None
            self.login_path=value[0]
        value=self.call(self.system,name,self.login_path,'org.freedesktop.DBus.Properties','GetAll','(s)',(name+'.Session',))
        if not value or not isinstance(value[0],dict):
            self.login_path=None;return None,None
        data=value[0]; user=data.get('User')
        if not user or user[0]!=os.getuid() or data.get('Remote') is not False: return None,None
        return data.get('Active'),data.get('LockedHint')

    def lid(self):
        return self.property(self.system,'org.freedesktop.login1','/org/freedesktop/login1','org.freedesktop.login1.Manager','LidClosed')

    def screensaver(self, method):
        name='org.gnome.ScreenSaver'
        return self.call(self.session,name,'/org/gnome/ScreenSaver',name,method)

    def locked(self):
        active, locked=self.session_state()
        return active,locked,self.screensaver('GetActive') == (True,)

    def idle_ms(self):
        value=self.call(self.session,'org.gnome.Mutter.IdleMonitor','/org/gnome/Mutter/IdleMonitor/Core','org.gnome.Mutter.IdleMonitor','GetIdletime')
        return value[0] if value and type(value[0]) is int and value[0]>=0 else None

    def sensor_call(self, method):
        name='net.hadess.SensorProxy'
        return self.call(self.system,name,'/net/hadess/SensorProxy',name,method)

    def orientation(self):
        name='net.hadess.SensorProxy'; path='/net/hadess/SensorProxy'
        if not self.sensor_claimed:
            if self.property(self.system,name,path,name,'HasAccelerometer') is not True: return None
            if self.sensor_call('ClaimAccelerometer') is None: return None
            self.sensor_claimed=True
        value=self.property(self.system,name,path,name,'AccelerometerOrientation')
        if value is None: self.release_sensor()
        return value if value in ('normal','bottom-up','left-up','right-up') else None

    def release_sensor(self):
        if self.sensor_claimed:
            self.sensor_call('ReleaseAccelerometer'); self.sensor_claimed=False


def wake_output():
    rc, text=command(['/usr/bin/wlopm'],timeout=2)
    return internal_power_output(text) if rc==0 else None


def smart_wake_worker(stop):
    # One low-frequency worker in the already autostarted mode manager. It
    # never holds a sleep inhibitor or reads raw keyboard/touch events.
    runtime=runtime_path()
    if runtime is None: return
    report=runtime.with_name('tabletos-smart-wake.json')
    motion=WakeMotion(); backend=None; prev_lid=None; previous_prefs=None
    last_action='none'; last_wake=-1e9; preview=None; last_report=-1e9
    sensor=None; lid_present=False; next_scan=0; raw_path=None; lid=None
    state='disabled'; output=None
    def publish(now):
        nonlocal last_report
        if now-last_report<3:return
        last_report=now
        try:
            atomic_text(report,json.dumps({'monotonic':now,'preferences':prefs,
                'sensor':sensor,'lid_switch':lid_present,'lid_closed':lid,
                'state':state,'last_action':last_action,'output':output},ensure_ascii=False)+'\n')
        except OSError: pass
    try:
        while not stop.is_set():
            now=time.monotonic(); prefs=wake_preferences()
            if now>=next_scan:
                raw_path=accelerometer_path(); lid_present=lid_switch_present(); next_scan=now+15
                if sensor is None and raw_path is not None:sensor='IIO detected'
            if prefs!=previous_prefs:
                motion.reset(); prev_lid=None; previous_prefs=prefs
                if backend:backend.release_sensor()
            if not any(prefs.values()) and preview is None:
                state='disabled';lid=None;publish(now);stop.wait(3);continue
            try:
                if backend is None:backend=SmartWakeBus()
                active,locked,phosh=backend.locked()
                lid=backend.lid() if lid_present else None
                if active is not True:
                    motion.reset();prev_lid=None;preview=None;backend.release_sensor()
                    state='session not verified';publish(now);stop.wait(2);continue
                if lid_present and type(lid) is not bool:
                    prev_lid=None;motion.reset();state='lid state unknown';publish(now);stop.wait(2);continue
                closing=prefs['cover'] and prev_lid is False and lid is True
                opening=prefs['cover'] and prev_lid is True and lid is False
                prev_lid=lid
                if closing:
                    # Lock only. Existing logind lid/suspend policy remains in charge.
                    result=backend.screensaver('Lock');last_action='cover lock requested' if result is not None else 'cover lock unavailable'
                    motion.reset()
                    active,locked,phosh=backend.locked()
                    if active is True and locked is True and phosh is True and backend.lid() is True:
                        output=wake_output()
                        if output and output[1]=='on':
                            command(['/usr/bin/wlopm','--off',output[0]],timeout=2)
                    preview=None
                if preview is not None:
                    target,started=preview;elapsed=now-started
                    if locked is not True or phosh is not True:preview=None
                    elif elapsed>=WAKE_SECONDS:
                        output=wake_output(); idle=backend.idle_ms()
                        if should_reblank(active,locked,phosh,output,target,idle,elapsed):
                            # Re-read lock state immediately before touching display.
                            if backend.locked()==(True,True,True):
                                command(['/usr/bin/wlopm','--off',target],timeout=2)
                                last_action='preview timeout'
                        preview=None
                if locked is not True or phosh is not True or lid is True:
                    motion.reset();backend.release_sensor()
                    state='cover closed' if lid is True else 'waiting for locked session'
                    publish(now);stop.wait(1.5);continue
                changed=False
                if prefs['raise'] and preview is None:
                    vector=acceleration_vector(raw_path)
                    if vector is not None:
                        backend.release_sensor();sensor='IIO accelerometer';sample=vector
                    else:
                        sample=backend.orientation();sensor='SensorProxy orientation' if sample is not None else 'unavailable or busy'
                    changed=motion.feed(sample)
                else:
                    motion.reset();backend.release_sensor()
                state='preview' if preview else 'armed (locked)'
                if (opening or changed) and now-last_wake>=WAKE_COOLDOWN and preview is None:
                    last_wake=now
                    output=wake_output();idle=backend.idle_ms()
                    active,locked,phosh=backend.locked()
                    fresh_lid=backend.lid() if lid_present else None
                    # Require an idle monitor for a bounded, noninteractive preview.
                    if idle is not None and wake_action_allowed(active,locked,phosh,lid_present,fresh_lid,output):
                        rc,_=command(['/usr/bin/wlopm','--on',output[0]],timeout=2)
                        if rc==0 and wake_output()==(output[0],'on'):
                            preview=(output[0],time.monotonic());last_action='cover wake' if opening else 'motion wake';state='preview'
                        else:last_action='display wake rejected'
                    else:last_action='wake skipped (screen on, lock, cover or idle state unknown)'
                publish(now)
            except Exception as exc:
                motion.reset();prev_lid=None
                if backend:
                    try:backend.release_sensor()
                    except Exception:pass
                backend=None;state='unavailable: '+type(exc).__name__;publish(now);stop.wait(3);continue
            stop.wait(0.7 if prefs['raise'] and locked is True else 1.5)
    finally:
        if backend:
            try:backend.release_sensor()
            except Exception:pass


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
    # Reconcile the dock mode promptly after unlocking, not during PIN entry.
    rotation_bus=None;rotation_signal=None
    if not vm:
        try:
            rotation_bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
            def lock_changed(_bus,_sender,_path,_interface,_signal,params):
                if params.unpack()==(False,):schedule()
            rotation_signal=rotation_bus.signal_subscribe('org.gnome.ScreenSaver','org.gnome.ScreenSaver','ActiveChanged','/org/gnome/ScreenSaver',None,Gio.DBusSignalFlags.NONE,lock_changed)
        except GLib.Error:pass
    def fallback(): schedule(); return True
    GLib.timeout_add_seconds(30,fallback)
    # Phoc can announce its panel and the accelerometer after autostart.
    # Retry a few times quickly, then use the existing slow reconciliation.
    if not vm:
        for seconds in (2,5,10,20):
            GLib.timeout_add_seconds(seconds,lambda: (schedule(),False)[1])
    update()
    wake_stop=None;wake_thread=None
    if not vm and os.environ.get('WAYLAND_DISPLAY'):
        import threading
        wake_stop=threading.Event()
        wake_thread=threading.Thread(target=smart_wake_worker,args=(wake_stop,),daemon=True,name='SmartWake')
        wake_thread.start()
    try: GLib.MainLoop().run()
    finally:
        if rotation_bus is not None and rotation_signal is not None:rotation_bus.signal_unsubscribe(rotation_signal)
        if wake_stop is not None:
            wake_stop.set();wake_thread.join(timeout=3)


def main():
    p=argparse.ArgumentParser(description=__doc__); g=p.add_mutually_exclusive_group()
    g.add_argument('--watch',action='store_true'); g.add_argument('--set',choices=MODES)
    g.add_argument('--toggle-rotation',action='store_true'); g.add_argument('--keyboard',choices=('show','hide'))
    g.add_argument('--flip-landscape',action='store_true',help='Explicitly rotate the current internal display by 180 degrees in laptop mode')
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
        print(request_landscape(reverse_current=True)); return 0
    if a.toggle_rotation:
        rc, val=command(['gsettings','get',*ROT]); ok, detail=set_bool(ROT,val=='false') if rc==0 and val in ('true','false') else (False,val)
        print(detail); return 0 if ok else 1
    if a.keyboard:
        rc,detail=command(['busctl','--user','--auto-start=no','call','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','SetVisible','b','true' if a.keyboard=='show' else 'false']); print(detail);return rc
    print(json.dumps(inspect_mode(),indent=2)); return 0

if __name__=='__main__': raise SystemExit(main())
