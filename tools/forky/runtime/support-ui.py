#!/usr/bin/python3
"""One-click local support bundle. No upload or saved network secrets."""
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import zipfile
ENV={**os.environ,'LC_ALL':'C','SYSTEMD_COLORS':'0'}


def command(args,timeout=6):
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=ENV,timeout=timeout,text=True,errors='replace')
        return p.returncode,p.stdout[:700000].strip()
    except (OSError,subprocess.SubprocessError):return -1,''


def snapshot():
    checks=[
        ('Kernel',['uname','-r']),
        ('Packages',['dpkg-query','-W','-f','${binary:Package} ${Version}\n','network-manager','wpasupplicant','phosh','phoc','phosh-osk-stevia','iio-sensor-proxy','firmware-realtek','gir1.2-gtklayershell-0.1','wlrctl','wtype']),
        ('Chassis',['hostnamectl','chassis']),
        ('VT',['cat','/sys/class/tty/tty0/active']),
        ('Services',['systemctl','show','-p','Id','-p','ActiveState','-p','SubState','-p','NRestarts','-p','Result','NetworkManager.service','wpa_supplicant.service','phosh.service','tabletos-admin-setup.service','getty@tty2.service','iio-sensor-proxy.service']),
        ('WiFi radio',['nmcli','radio','wifi']),
        ('WiFi devices',['nmcli','-t','-f','DEVICE,TYPE,STATE','device','status']),
        ('WiFi driver and state',['nmcli','-t','-f','GENERAL.DEVICE,GENERAL.DRIVER,GENERAL.STATE','device','show']),
        ('WiFi scan security only',['nmcli','-t','-f','IN-USE,CHAN,FREQ,SIGNAL,SECURITY','device','wifi','list','--rescan','no']),
        ('RFKill',['rfkill','--output','TYPE,SOFT,HARD']),
        ('RTL parameters',['cat','/sys/module/r8723bs/parameters/rtw_ips_mode','/sys/module/r8723bs/parameters/rtw_power_mgnt']),
        ('Orientation lock',['gsettings','get','org.gnome.settings-daemon.peripherals.touchscreen','orientation-lock']),
        ('Screen keyboard',['gsettings','get','org.gnome.desktop.a11y.applications','screen-keyboard-enabled']),
        ('OSK visible',['busctl','--user','--auto-start=no','--timeout=2s','get-property','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','Visible']),
        ('Browser packages',['dpkg-query','-W','-f','${binary:Package} ${Version}\n','chromium','google-chrome-stable','brave-browser','firefox-esr']),
        ('Lock status',['busctl','--user','--auto-start=no','call','org.gnome.ScreenSaver','/org/gnome/ScreenSaver','org.gnome.ScreenSaver','GetActive']),
        ('Accelerometer',['busctl','--system','--auto-start=no','get-property','net.hadess.SensorProxy','/net/hadess/SensorProxy','net.hadess.SensorProxy','AccelerometerOrientation'])]
    sections=[]
    for title,args in checks:
        rc,out=command(args);sections.append('=== '+title+' (rc='+str(rc)+') ===\n'+out)
    rc,raw=command(['wlr-randr']);selected=[]
    for line in raw.splitlines():
        stripped=line.strip()
        if stripped and not line.startswith(' ') and re.fullmatch(r'(?:eDP|DSI|LVDS|HDMI-A|DP|Virtual)-\d+',stripped.split(' ',1)[0]):
            selected.append(stripped.split(' ',1)[0])
        elif re.fullmatch(r'(?:Enabled|Transform|Scale|Position): [A-Za-z0-9., -]+',stripped) or re.fullmatch(r'\d+x\d+ px, [0-9.]+ Hz \([^)]*current[^)]*\)',stripped):
            selected.append(stripped)
    sections.append('=== Output geometry (rc='+str(rc)+') ===\n'+'\n'.join(selected))
    # Select only non-secret fields. UUID is used locally, not exported.
    rc,raw=command(['nmcli','-t','-f','UUID,TYPE','connection','show']);profiles=[]
    for line in raw.splitlines():
        uid,sep,kind=line.partition(':')
        if kind not in ('wifi','802-11-wireless') or not re.fullmatch(r'[0-9a-fA-F-]{36}',uid):continue
        fields=('802-11-wireless-security.key-mgmt','802-11-wireless-security.pmf','802-11-wireless-security.psk-flags','802-11-wireless.powersave')
        code,value=command(['nmcli','-g',','.join(fields),'connection','show',uid])
        safe=[]
        if code==0:
            for key,part in zip(fields,value.splitlines()):
                safe.append(key+'='+part if re.fullmatch(r'[A-Za-z0-9_ ()-]{1,60}',part) else key+'=unavailable')
        profiles.append('Profile '+str(len(profiles)+1)+': '+'; '.join(safe))
        if len(profiles)>=12:break
    sections.append('=== Anonymous WiFi profile policy ===\n'+'\n'.join(profiles))
    rc,raw=command(['tabletos-mode'])
    try:
        data=json.loads(raw);safe={k:data.get(k) for k in ('requested','effective','external_keyboard','vm','rtl8723bs')}
        safe['devices']=[{k:d.get(k) for k in ('types','bus','external_keyboard')} for d in data.get('devices',[])[:30]]
        sections.append('=== Mode manager ===\n'+json.dumps(safe,indent=2))
    except (ValueError,TypeError,AttributeError):sections.append('=== Mode manager unavailable ===')
    # TABLETOS_FORKY_INPUT_073: fixed metadata only, never raw browser logs.
    runtime=Path(os.environ.get('XDG_RUNTIME_DIR','/nonexistent'))
    pref=Path(os.environ.get('XDG_CONFIG_HOME',str(Path.home()/'.config')))/'tabletos'/'system-gestures'
    try:enabled=pref.read_text().strip()=='on'
    except OSError:enabled=False
    sections.append('=== Input and gestures ===\nSystem gestures: '+('on' if enabled else 'off'))
    for kind in ('back','keyboard'):
        try:
            value=(runtime/('tabletos-'+kind+'-status')).read_text().strip()
            if value not in ('ready', 'disabled', 'start-failed', 'swipe', 'locked', 'busy', 'osk-hidden', 'osk-hide-failed', 'osk-unknown', 'local-back', 'no-active', 'focus-changed', 'browser-back', 'browser-back-failed', 'escape', 'escape-failed', 'osk-shown', 'osk-show-failed'):value='unknown'
        except OSError:value='unavailable'
        sections.append(kind+' status: '+value)
    # TABLETOS_FORKY_PORTRAIT_074: only fixed numeric geometry metadata.
    try:
        path=Path(os.environ['XDG_RUNTIME_DIR'])/'tabletos-layout.json'
        if path.stat().st_size>4096:raise ValueError('oversize')
        raw=json.loads(path.read_text())
        keys=('window_width','window_height','monitor_width','monitor_height','columns','dock_width','dock_height','dock_icons','grid_icon','dock_icon')
        safe={k:raw[k] for k in keys if type(raw.get(k)) is int and 0<=raw[k]<=20000}
        sections.append('=== Aurora layout ===\n'+json.dumps(safe))
    except (OSError,ValueError,TypeError,AttributeError,KeyError):sections.append('=== Aurora layout unavailable ===')
    for file in ('image-version','shell-version','distribution-suite'):
        try:value=Path('/usr/share/tabletos',file).read_text().strip()
        except OSError:value='unavailable'
        sections.append(file+': '+value)
    try:
        info=json.loads(Path('/usr/share/tabletos/build-info.json').read_text());build={}
        for k in ('buildNumber','buildAttempt','runId'):
            if isinstance(info.get(k),int):build[k]=info[k]
        if isinstance(info.get('commit'),str) and re.fullmatch(r'[0-9a-f]{40}',info['commit']):build['commit']=info['commit']
        sections.append('=== Build identity ===\n'+json.dumps(build))
    except (OSError,ValueError,TypeError):pass
    return '\n\n'.join(sections)+'\n'


def history():
    result={};runtime=Path(os.environ.get('XDG_RUNTIME_DIR','/nonexistent'))
    for name in ('tabletos-display-history.jsonl','tabletos-gesture.json','tabletos-back-geometry.json'):
        p=runtime/name
        try:
            if p.stat().st_size>100000:raise ValueError('oversize')
            rows=[json.loads(line) for line in p.read_text().splitlines() if line.strip()];out=[]
            for row in rows[-200:]:
                if not isinstance(row,dict):continue
                if name.endswith('.jsonl'):
                    mons=[]
                    for mon in row.get('monitors',[])[:8]:
                        if all(isinstance(mon.get(k),int) and 0<=mon[k]<=20000 for k in ('width','height','scale')):
                            mons.append({k:mon[k] for k in ('width','height','scale')})
                    event=row.get('event')
                    if event not in ('lock','geometry','monitors','startup'):continue
                    out.append({'event':event,'locked':row.get('locked') if isinstance(row.get('locked'),bool) else None,'monitors':mons,'at_monotonic':row.get('at_monotonic') if isinstance(row.get('at_monotonic'),(int,float)) else None})
                else:
                    item={k:row[k] for k in ('actual_width','actual_height') if isinstance(row.get(k),int)}
                    req=row.get('requested')
                    if isinstance(req,list) and len(req)==5 and all(isinstance(v,(bool,int)) for v in req):item['requested']=req
                    out.append(item)
            result[name]='\n'.join(json.dumps(row) for row in out)+'\n'
        except (OSError,ValueError,TypeError,AttributeError):result[name]='Not available in this session.\n'
    return result


def make_bundle(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    path=folder/('TabletOS-support-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.zip')
    fd,tmp=tempfile.mkstemp(prefix='.tabletos-support-',suffix='.zip',dir=folder);os.close(fd)
    try:
        report=snapshot()
        rc,events=command(['/usr/bin/sudo','-n','/usr/local/sbin/tabletos-support-root'],timeout=80)
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('README.txt','Local TabletOS support archive. Review before sharing.\nJournal events are classified, not raw messages. No WiFi names/keys, screenshots, passwords or user documents requested. Missing sections are marked. Root collector status: '+str(rc)+'\n')
            z.writestr('system.txt',report)
            z.writestr('journal-events.jsonl',events if rc==0 else 'System journal unavailable (collector rc='+str(rc)+').\n')
            for name,data in history().items():z.writestr(name,data)
        os.replace(tmp,path);return path
    finally:Path(tmp).unlink(missing_ok=True)


def main():
    if os.geteuid()==0:return 1
    if sys.argv[1:]==['--collect']:
        print(make_bundle(Path.home()/'Downloads'));return 0
    import gi
    gi.require_version('Gtk','3.0')
    from gi.repository import Gtk,GLib,Gio
    app=Gtk.Application(application_id='org.tabletos.Support')
    def activate(app):
        if app.get_active_window():app.get_active_window().present();return
        w=Gtk.ApplicationWindow(application=app,title='TabletOS - Zbierz logi');w.set_default_size(440,320);w.set_border_width(18)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=14)
        status=Gtk.Label(label='Zbieranie diagnostyki systemu, Wi-Fi i wyswietlacza...',wrap=True,selectable=True)
        spinner=Gtk.Spinner();spinner.start();box.pack_start(spinner,False,False,0);box.pack_start(status,True,True,0)
        show=Gtk.Button(label='Otworz folder');show.set_sensitive(False);box.pack_start(show,False,False,0)
        close=Gtk.Button(label='Zamknij');close.connect('clicked',lambda *_:w.destroy());box.pack_start(close,False,False,0)
        w.add(box);w.show_all();w.present()
        directory=GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD);folder=Path(directory) if directory else Path.home()/'Downloads'
        alive=[True];w.connect('destroy',lambda *_:alive.__setitem__(0,False))
        def done(path):
            if not alive[0]:return False
            spinner.stop()
            if path:
                status.set_text('Gotowe. Plik lokalny:\n'+str(path)+'\nSprawdz zawartosc. Przeslij ZIP przez USB lub LocalSend.');show.set_sensitive(True)
            else:status.set_text('Nie udalo sie zapisac raportu. Sprawdz wolne miejsce i sprobuj ponownie.')
            return False
        show.connect('clicked',lambda *_:Gio.AppInfo.launch_default_for_uri(folder.as_uri(),None))
        def worker():
            try:path=make_bundle(folder)
            except (OSError,ValueError,zipfile.BadZipFile):path=None
            GLib.idle_add(done,path)
        threading.Thread(target=worker,daemon=True).start()
    app.connect('activate',activate);return app.run([])
if __name__=='__main__':sys.exit(main())
