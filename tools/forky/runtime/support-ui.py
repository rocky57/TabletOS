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


# BEGIN TABLETOS_MEDIA_DIAGNOSTICS_V1
# Self-contained unprivileged probe, embedded in existing OTA payload files.
def media_run(args, timeout=8):
    import os, subprocess, shutil
    exe=shutil.which(args[0])
    if not exe:
        return {'status':'tool_missing','rc':None}, ''
    try:
        p=subprocess.run([exe,*args[1:]],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL,timeout=timeout,text=True,errors='replace',
                         env={**os.environ,'LC_ALL':'C'})
        return {'status':'ok' if p.returncode==0 else 'command_failed','rc':p.returncode}, p.stdout[:200000]
    except subprocess.TimeoutExpired:
        return {'status':'timeout','rc':None}, ''
    except OSError:
        return {'status':'unavailable','rc':None}, ''


def media_clean(value):
    import re
    # Report renderer/driver metadata only, never raw command output or paths.
    return re.sub(r'[^A-Za-z0-9 ._(),:+/\[\]-]','?',value.strip())[:160]


def media_software(value):
    return any(s in value.lower() for s in ('llvmpipe','softpipe','swrast','swiftshader','software rasterizer','lavapipe'))


def media_egl(text):
    import re
    # Do not mistake GBM, X11 or surfaceless EGL for native Wayland.
    match=re.search(r'(?im)^\s*Wayland platform:\s*\n(.*?)(?=^\s*\w[^\n]* platform:\s*$|\Z)',text,re.S|re.M)
    if not match:
        return {'status':'unknown','driver':None}
    found=re.search(r'(?im)^\s*EGL driver name:\s*(\S+)',match.group(1))
    if not found:
        return {'status':'unknown','driver':None}
    name=media_clean(found[1]);return {'status':'software' if media_software(name) else 'driver_detected','driver':name}


def media_gl(text):
    import re
    match=re.search(r'(?im)^\s*OpenGL renderer string:\s*(.+)$',text)
    if not match:return {'status':'unknown','renderer':None}
    name=media_clean(match[1]);return {'status':'software' if media_software(name) else 'renderer_detected','renderer':name}


def media_profiles(text):
    import re
    return sorted(set(re.findall(r'(?m)^\s*(VAProfile[A-Za-z0-9_]+)\s*:\s*VAEntrypointVLD\s*$',text)))[:60]


def media_widevine(home=None, config=None, system=None):
    import os, struct, platform, itertools
    from pathlib import Path
    home=Path(home) if home is not None else Path.home()
    config=Path(config) if config is not None else Path(os.environ.get('XDG_CONFIG_HOME',str(home/'.config')))
    system=Path(system) if system is not None else Path('/')
    libs='**/libwidevinecdm.so'
    # Explicit CDM locations: do not walk complete browser profiles or read history/cookies.
    roots={
      'chrome':[system/'opt/google/chrome/WidevineCdm',config/'google-chrome/WidevineCdm',config/'google-chrome-beta/WidevineCdm'],
      'chromium':[system/'usr/lib/chromium/WidevineCdm',system/'usr/lib/chromium-browser/WidevineCdm',config/'chromium/WidevineCdm'],
      'brave':[system/'opt/brave.com/brave/WidevineCdm',config/'BraveSoftware/Brave-Browser/WidevineCdm'],
      'firefox':[home/'.mozilla/firefox',config/'mozilla/firefox'],
      'shared':[system/'usr/lib/mozilla/plugins',system/'usr/lib/x86_64-linux-gnu/qt5/plugins/ppapi',system/'usr/lib/widevine',system/'usr/lib64/widevine']}
    # Debian packages may put the library directly next to Chromium/Chrome.
    direct={'chrome':[system/'opt/google/chrome/libwidevinecdm.so'], 'chromium':[system/'usr/lib/chromium/libwidevinecdm.so',system/'usr/lib/chromium-browser/libwidevinecdm.so'], 'brave':[system/'opt/brave.com/brave/libwidevinecdm.so']}
    target={'x86_64':(2,62),'amd64':(2,62),'aarch64':(2,183),'armv7l':(1,40),'i686':(1,3)}.get(platform.machine().lower())
    result={}
    for browser, dirs in roots.items():
        paths=list(direct.get(browser,[])); seen=set(); records=[]
        for directory in dirs:
            try:
                pattern='*/gmp-widevinecdm/*/libwidevinecdm.so' if browser=='firefox' else libs
                paths.extend(itertools.islice(directory.glob(pattern),64))
            except OSError:continue
        for path in paths[:150]:
            try:
                if not path.is_file():continue
                real=path.resolve(); st=real.stat(); key=(st.st_dev,st.st_ino)
                if key in seen:continue
                seen.add(key)
                with real.open('rb') as f:header=f.read(20)
                valid=len(header)==20 and header[:4]==b'\x7fELF' and header[4] in (1,2) and header[5] in (1,2)
                arch=(header[4],struct.unpack(('<' if header[5]==1 else '>')+'H',header[18:20])[0]) if valid else None
                records.append({'size_bytes':st.st_size,'elf_valid':bool(valid),'architecture_matches':arch==target if target and valid else None,'elf_machine':arch[1] if arch else None})
            except (OSError,ValueError,RuntimeError):continue
        result[browser]={'status':'matching_elf_found' if any(r['architecture_matches'] for r in records) else ('file_found_unverified' if records else 'not_found_in_known_paths'),'files':records}
    return {'browsers':result,'browser_eme':'manual_test_required','protected_playback':'not_tested','note':'File presence/ELF architecture does not prove CDM loading, license or playback.'}


def media_decode_ok(meta,text):
    import re
    frames=[int(v) for v in re.findall(r'(?m)^frame=\s*(\d+)\s*$',text)]
    return meta.get('rc')==0 and bool(frames) and frames[-1]>=8 and 'progress=end' in text.splitlines()


def media_codec_probe(node, codec, directory):
    from pathlib import Path
    sample=Path(directory)/('probe.mp4' if codec=='h264' else 'probe.webm')
    enc='libx264' if codec=='h264' else 'libvpx-vp9'
    args=['ffmpeg','-hide_banner','-v','error','-nostdin','-f','lavfi','-i','testsrc2=size=128x72:rate=8','-frames:v','8','-pix_fmt','yuv420p','-c:v',enc,'-threads','1']
    args+=['-preset','ultrafast'] if codec=='h264' else ['-deadline','realtime','-cpu-used','8']
    meta,_=media_run([*args,'-y',str(sample)],12)
    if meta['rc']!=0 or not sample.is_file():return {'status':'sample_unavailable','encoder':enc,'generation':meta}
    meta,text=media_run(['ffmpeg','-hide_banner','-v','error','-nostdin','-nostats','-progress','pipe:1','-hwaccel','vaapi','-hwaccel_device',str(node),'-hwaccel_output_format','vaapi','-threads','1','-i',str(sample),'-map','0:v:0','-an','-filter_threads','1','-vf','hwdownload,format=nv12','-frames:v','8','-f','null','-'],15)
    return {'status':'hardware_decode_verified' if media_decode_ok(meta,text) else 'hardware_decode_not_verified','execution':meta,'sample_frames':8,'sample_resolution':'128x72','encrypted':False}


def media_collect(active=True):
    import os, re, tempfile, platform
    from pathlib import Path
    report={'schema':1,'architecture':platform.machine(),'widevine':media_widevine(),'drm':[],'vaapi':[],'session':os.environ.get('XDG_SESSION_TYPE','unknown') if os.environ.get('XDG_SESSION_TYPE') in ('wayland','x11','tty') else 'unknown'}
    for node in sorted(Path('/dev/dri').glob('*'))[:16]:
        if not re.fullmatch(r'(?:card|renderD)\d+',node.name):continue
        try:driver=(Path('/sys/class/drm')/node.name/'device'/'driver').resolve(strict=True).name
        except OSError:driver=None
        report['drm'].append({'node':node.name,'driver':media_clean(driver) if driver else None,'read_write':os.access(node,os.R_OK|os.W_OK)})
    meta,text=media_run(['eglinfo','-B']);report['wayland_egl']={**media_egl(text),'execution':meta}
    meta,text=media_run(['glxinfo','-B']);report['glx']={**media_gl(text),'execution':meta,'scope':'GLX/Xwayland, not Phoc renderer'}
    nodes=[r for r in report['drm'] if r['node'].startswith('renderD') and r['read_write']][:2]
    with tempfile.TemporaryDirectory(prefix='tabletos-media-') as td:
        for n in nodes:
            node=Path('/dev/dri')/n['node'];meta,text=media_run(['vainfo','--display','drm','--device',str(node)])
            profiles=media_profiles(text) if meta['rc']==0 else []
            item={'node':n['node'],'driver':n['driver'],'query':meta,'decode_profiles':profiles,'codecs':{}}
            for codec,needle in (('h264','VAProfileH264'),('vp9','VAProfileVP9Profile0')):
                supported=any(p.startswith(needle) for p in profiles)
                if meta['rc']!=0:status='capabilities_unknown'
                elif not supported:status='profile_not_advertised'
                elif not active:status='profile_advertised_not_tested'
                else:
                    item['codecs'][codec]=media_codec_probe(node,codec,td);continue
                item['codecs'][codec]={'status':status}
            report['vaapi'].append(item)
    report['vaapi_status']='queried' if nodes else 'no_accessible_render_node'
    report['limits']='Short unencrypted decode, no streaming login, no license, no HDCP test, no browser GPU inference.'
    return report


MEDIA_EME_HTML=r'''<!doctype html><html lang="pl"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>TabletOS Widevine / EME</title><style>body{font:18px system-ui;max-width:760px;margin:32px auto;padding:0 16px}button{font:inherit;padding:12px;margin:4px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1>TabletOS: Widevine / EME</h1><p>Otworz w Chrome, Chromium, Brave lub Firefox. Test negocjuje dostep do Widevine i tworzy MediaKeys. Nie pobiera licencji, nie odtwarza filmu i nie potwierdza Netflix. Nie wysyla raportu. Jesli przegladarka odmawia dostepu z lokalnego pliku, wynik jest nierozstrzygajacy.</p><button id="go">Testuj Widevine</button><button id="save" disabled>Zapisz JSON</button><pre id="out">Gotowy.</pre><script>
let result=null;const out=document.getElementById('out'),go=document.getElementById('go'),save=document.getElementById('save');
const bounded=(p)=>Promise.race([p,new Promise((_,reject)=>setTimeout(()=>reject(new Error('timeout')),12000))]);
go.onclick=async()=>{go.disabled=true;save.disabled=true;out.textContent='Test...';result={schema:1,secure_context:window.isSecureContext,eme_api:typeof navigator.requestMediaKeySystemAccess==='function',codecs:{},protected_playback:'not_tested'};
for(const [name,type,init] of [['h264','video/mp4; codecs="avc1.42001E"','cenc'],['vp9','video/webm; codecs="vp09.00.10.08"','webm']]){try{if(!result.eme_api)throw new Error('api_unavailable');let a=await bounded(navigator.requestMediaKeySystemAccess('com.widevine.alpha',[{initDataTypes:[init],videoCapabilities:[{contentType:type}],distinctiveIdentifier:'not-allowed',persistentState:'not-allowed',sessionTypes:['temporary']}]));await bounded(a.createMediaKeys());result.codecs[name]='media_keys_created';}catch(e){result.codecs[name]={status:'not_verified',error:e.name||'Error'};}}
out.textContent=JSON.stringify(result,null,2);save.disabled=false;go.disabled=false;};
save.onclick=()=>{if(!result)return;let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));a.download='TabletOS-Widevine-EME.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);};</script></html>'''


def media_write_bundle(folder):
    import datetime, json, os, tempfile, zipfile
    from pathlib import Path
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    stamp=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    path=folder/('TabletOS-media-'+stamp+'.zip');html=folder/('TabletOS-Widevine-'+stamp+'.html')
    fd,tmp=tempfile.mkstemp(prefix='.tabletos-media-',dir=folder);os.close(fd)
    try:
        report=media_collect()
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('multimedia.json',json.dumps(report,indent=2,ensure_ascii=False)+'\n')
            z.writestr('Widevine-test.html',MEDIA_EME_HTML)
        os.replace(tmp,path)
        with html.open('x',encoding='utf-8') as f:f.write(MEDIA_EME_HTML)
        return path,html
    finally:Path(tmp).unlink(missing_ok=True)
# END TABLETOS_MEDIA_DIAGNOSTICS_V1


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
        try:multimedia=media_collect()
        except (OSError,ValueError,RuntimeError):multimedia={"schema":1,"status":"probe_failed"}
        rc,events=command(['/usr/bin/sudo','-n','/usr/local/sbin/tabletos-support-root'],timeout=80)
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('README.txt','Local TabletOS support archive. Review before sharing.\nJournal events are classified, not raw messages. No WiFi names/keys, screenshots, passwords or user documents requested. Missing sections are marked. Root collector status: '+str(rc)+'\n')
            z.writestr('system.txt',report)
            z.writestr('multimedia.json',json.dumps(multimedia,indent=2,ensure_ascii=False)+'\n')
            z.writestr('Widevine-test.html',MEDIA_EME_HTML)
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
        status=Gtk.Label(label='Zbieranie diagnostyki systemu, Wi-Fi, GPU, dekodowania wideo i Widevine...',wrap=True,selectable=True)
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
