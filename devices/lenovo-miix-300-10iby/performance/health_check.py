#!/usr/bin/python3
"""TabletOS Health Check. Read-only diagnostics by default; optional bounded tests.
PASS verifies a specific observation, not the entire hardware feature.
"""
import argparse
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import perf_core as perf
import mode_manager as mode

VERSION='0.6.6'
STATUSES=('PASS','WARN','FAIL','UNKNOWN','MANUAL','N/A')
SOFTWARE=('llvmpipe','softpipe','swrast','software rasterizer','software renderer','lavapipe','pixman')


def command(args, timeout=6, env=None):
    """All subprocesses are bounded, no shell, no elevation, no network requests."""
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',
                         timeout=timeout,env={**os.environ,'LC_ALL':'C',**(env or {})})
        return p.returncode,p.stdout[-60000:]
    except (OSError,subprocess.TimeoutExpired) as exc: return None,str(exc)


def fmt(v,unit=''):
    return 'brak danych' if v is None else str(v)+unit


def software_renderer(name):
    return bool(name) and any(x in name.casefold() for x in SOFTWARE)


def wayland_egl_driver(text):
    # Never infer Wayland's EGL from successful X11, GBM, or surfaceless sections.
    sections=re.split(r'(?im)^\s*([^\n:]+) platform:\s*$',text)
    for i in range(1,len(sections)-1,2):
        if sections[i].strip().lower()=='wayland':
            wl=sections[i+1]
            if re.search(r'eglInitialize failed',wl,re.I):return None
            name=re.search(r'(?im)^\s*EGL driver name:\s*(\S+)',wl)
            if name:return name[1]
    return None


def gl_result(text):
    for line in reversed(text.splitlines()):
        if line.startswith('TABLETOS_GL_RESULT '):
            try:
                value=json.loads(line.split(' ',1)[1]);return value if isinstance(value,dict) else None
            except (ValueError,TypeError):return None
    return None


def h264_decode(text):
    return bool(re.search(r'VAProfileH264\w*\s*:\s*VAEntrypointVLD\b',text))


def va_decode_verified(rc,text):
    # hwdownload fails for software frames, and progress must include all 24.
    return rc==0 and 'progress=end' in text and any(int(x)>=24 for x in re.findall(r'(?m)^frame=(\d+)\s*$',text))


def mglru_enabled(value):
    try:return bool(int(value,0)&1)
    except (ValueError,TypeError):return None


def driver_of(p):
    try:return (p/'driver').resolve(strict=True).name
    except OSError:return ''


def root_mount():
    for line in perf.read('/proc/self/mountinfo').splitlines():
        a=line.split()
        if len(a)>7 and a[4]=='/' and '-' in a:
            i=a.index('-');return {'major_minor':a[2],'options':a[5],'fs':a[i+1],'source':a[i+2]}
    return {}


def health_summary(rows):
    counts={s:sum(r['status']==s for r in rows) for s in STATUSES}
    result='FAIL' if counts['FAIL'] else 'REVIEW' if any(counts[x] for x in ('WARN','UNKNOWN','MANUAL')) else 'PASS'
    return {'status':result,'counts':counts}


def safe_active(mem,temp,battery,ac):
    # Never use the active probe as a stress test under heat/memory pressure.
    return (mem is not None and mem>=350*perf.MIB and temp is not None and temp<72
            and (ac is True or (battery is not None and battery>=25)))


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


def collect(active=False, passive=False):
    rows=[]; details={}
    def add(group,name,status,evidence,hint=''):
        assert status in STATUSES
        rows.append(dict(group=group,name=name,status=status,evidence=str(evidence),hint=hint))
    def observed(group,name,ok,evidence,hint='',negative='WARN'):
        add(group,name,'UNKNOWN' if ok is None else 'PASS' if ok else negative,evidence,hint)
    vm_rc,virt=command(['systemd-detect-virt','--vm'],3)
    vm=vm_rc==0
    model=perf.read('/sys/class/dmi/id/product_name') or 'nieznany'
    is_miix=not vm and bool(re.search(r'miix|300-10iby|80nr',model,re.I))
    actual=os.uname().release
    expected=perf.read('/usr/share/tabletos/miix-performance-kernel')
    observed('System','Kernel i ABI',actual==expected if expected else None,f'{actual} / wymagany: {expected or "brak"}', 'Obraz i zestaw EFI muszą pochodzić z tego samego wydania.','FAIL')
    observed('System','Moduły bieżącego kernela',Path('/lib/modules',actual).is_dir(),f'/lib/modules/{actual}','Niezgodny zestaw modułów może uniemożliwić ładowanie sterowników.','FAIL')
    add('System','Środowisko','N/A' if vm else 'PASS' if is_miix else 'UNKNOWN',f'{model}; VM={vm}', 'W VM nie potwierdzamy sprzętu fizycznego.')
    state=perf.state_read()
    observed('System','Performance Engine',bool(state and state.get('kernel')==actual and state.get('version')==VERSION),
             f"Profil: {state.get('requested')} → {state.get('effective')}; {state.get('reason')}; błędy: {state.get('errors')}" if state else 'Brak świeżych danych', 'Sprawdź usługę tabletos-performance.service.','FAIL')
    if state and state.get('errors'):add('System','Zapisy parametrów','WARN',state['errors'],'Niektóre ustawienia mogą być nieobsługiwane przez sprzęt.')
    mem=perf.memory(); available=mem.get('MemAvailable'); total=mem.get('MemTotal'); swap=perf.swap_info()
    observed('RAM','Dostępna pamięć',available>=300*perf.MIB if available is not None else None,
             f'{fmt(round(available/perf.MIB) if available is not None else None," MiB")} dostępne / {fmt(round(total/perf.MIB) if total else None," MiB")} całkowite', 'Próg orientacyjny 300 MiB, nie limit kernela.')
    observed('RAM','Aktywny ZRAM bez swapu na SD',swap['zram_only'] and swap['devices']>0,
             f"Pojemność {swap['capacity']//perf.MIB} MiB; dane {swap['logical']//perf.MIB} MiB; RAM {swap['physical']//perf.MIB} MiB",'ZRAM zmniejsza koszt operacji swap na karcie.')
    algorithms=[]
    for p in Path('/sys/block').glob('zram*'):
        v=perf.read(p/'comp_algorithm');algorithms.append(f'{p.name}: {v}')
    observed('RAM','Kompresja LZ4',any('[lz4]' in a for a in algorithms) if algorithms else None,'; '.join(algorithms) or 'Brak odczytu algorytmu','Inny algorytm może działać, ale ma inny koszt CPU.')
    lru=perf.read('/sys/kernel/mm/lru_gen/enabled'); observed('RAM','Multi-Gen LRU',mglru_enabled(lru),lru or 'Brak interfejsu MGLRU')
    sw=perf.number('/proc/sys/vm/swappiness'); pc=perf.number('/proc/sys/vm/page-cluster')
    stock=bool(state and state.get('effective')=='stock')
    if stock:add('RAM','Swappiness / page-cluster','N/A',f'{sw} / {pc} (Stock)')
    else:observed('RAM','Swappiness / page-cluster',110<=sw<=145 and pc==0 if sw is not None and pc is not None and swap['zram_only'] else None,f'{sw} / {pc}','W Balanced/Turbo/Eco z ZRAM: 110–145 i page-cluster=0.')
    for resource,limit in [('memory',3.),('io',5.),('cpu',10.)]:
        pressure=perf.psi('/proc/pressure/'+resource); some=pressure.get('some');full=pressure.get('full')
        observed('Płynność','PSI '+resource,some<limit if some is not None else None,f'avg10 some={fmt(some,"%")} full={fmt(full,"%")}','Próg orientacyjny. Wysoki odczyt pod obciążeniem może być normalny; powtórz w spoczynku.')
    old=perf.cpu_ticks();time.sleep(.35); busy=perf.cpu_busy(old,perf.cpu_ticks())
    observed('CPU','Obciążenie chwilowe',busy<70 if busy is not None else None,fmt(busy,'%'),'Wysokie obciążenie w spoczynku może powodować lagi.')
    cpus=[]
    for p in perf.policies():
        cpus.append({'policy':p.name,'driver':perf.read(p/'scaling_driver'),'governor':perf.read(p/'scaling_governor'),
                     'available':perf.read(p/'scaling_available_governors').split(),'current_khz':perf.number(p/'scaling_cur_freq'),
                     'min_khz':perf.number(p/'scaling_min_freq'),'max_khz':perf.number(p/'scaling_max_freq')})
    observed('CPU','Sterownik CPUFreq i governor',all(x['driver'] and x['governor'] for x in cpus) if cpus else None if vm else False,
             json.dumps(cpus,ensure_ascii=False),'Brak CPUFreq w VM jest normalny.')
    temp=perf.cpu_temperature(); battery,ac=perf.power()
    observed('CPU','Temperatura / ochrona Turbo',temp<78 if temp is not None else None,f'{fmt(temp," °C")}; zasilacz={ac}; bateria={fmt(battery,"%")}','Brak czujnika uniemożliwia bezpieczny automatyczny boost.')
    throttles={p.parent.parent.name+'/'+p.name:perf.number(p) for p in Path('/sys/devices/system/cpu').glob('cpu*/thermal_throttle/*throttle_count')}
    add('CPU','Liczniki throttlingu','WARN' if any((n or 0)>0 for n in throttles.values()) else 'PASS' if throttles else 'UNKNOWN',throttles or 'Brak liczników','Liczniki narastające od uruchomienia; nie dowodzą bieżącego throttlingu.')
    mount=root_mount();sd=perf.root_sd();usage=shutil.disk_usage('/')
    observed('Dysk','Wolne miejsce',usage.free>=512*perf.MIB,f'{usage.free//perf.MIB} MiB wolne','Orientacyjnie utrzymuj >512 MiB wolnego miejsca.')
    observed('Dysk','Montowanie root / noatime', 'noatime' in mount.get('options','').split(',') if mount else None,mount,'noatime ogranicza niepotrzebne zapisy.')
    if sd:
        scheduler=perf.selected_scheduler(perf.read(sd/'queue/scheduler')); ra=perf.number(sd/'queue/read_ahead_kb')
        observed('Dysk','Kolejka microSD',scheduler in ('bfq','mq-deadline') and ra==128 if scheduler and ra is not None else None,f'{sd.name}; {scheduler}; read-ahead={fmt(ra," KiB")}','W profilu Stock mogą obowiązywać inne ustawienia.')
        add('Dysk','Karta SD','PASS',f'{sd.name}; type={perf.read(sd/"device/type")}; {mount.get("fs")}')
    else:add('Dysk','Kolejka microSD','N/A' if vm else 'UNKNOWN',mount or 'Root nie jest rozpoznaną kartą SD','Nie zmieniamy kolejek eMMC ani innych dysków.')
    # DRM nodes and actual PCI/sysfs bindings. A node alone is not acceleration.
    dri=[]
    for p in sorted(Path('/sys/class/drm').glob('card[0-9]*')):
        if not re.fullmatch(r'card\d+',p.name):continue
        dri.append({'node':'/dev/dri/'+p.name,'driver':driver_of(p/'device'),'vendor':perf.read(p/'device/vendor'),'device':perf.read(p/'device/device')})
    render=[]
    for p in sorted(Path('/dev/dri').glob('renderD*')):
        render.append({'node':str(p),'driver':driver_of(Path('/sys/class/drm')/p.name/'device'),'rw':os.access(p,os.R_OK|os.W_OK)})
    observed('Grafika','DRM / KMS',any(d['driver'] and Path(d['node']).exists() for d in dri),dri,'Brak działającego DRM uniemożliwia sprzętowy Wayland.','FAIL')
    intel=any(d['driver']=='i915' and d['vendor']=='0x8086' for d in dri)
    if vm:add('Grafika','Intel i915','N/A','Wirtualna karta graficzna')
    else:observed('Grafika','Intel i915 związany z GPU',intel,dri,'Sterownik musi być przypisany do urządzenia PCI, nie tylko obecny w /lib/modules.','FAIL' if is_miix else 'WARN')
    observed('Grafika','DRI render node / prawa użytkownika',any(d['rw'] for d in render),render,'Obecność renderD128 nie potwierdza jeszcze akceleracji.','WARN' if vm else 'FAIL')
    con=[{'name':p.parent.name,'status':perf.read(p),'enabled':perf.read(p.parent/'enabled'),'modes':perf.read(p.parent/'modes').splitlines()[:8]} for p in Path('/sys/class/drm').glob('card*-*/status')]
    observed('Grafika','Wyjście DRM aktywne',any(x['status']=='connected' and x['enabled']=='enabled' for x in con) if con else None,con,'Nie stosujemy wlopm jako rozstrzygającego testu.')
    if passive:
        add('Grafika','Wayland EGL','UNKNOWN','Test aktywny pominięty w pasywnym trybie')
    else:
        rc,egl=command(['eglinfo','-B'],8);details['eglinfo']=egl; name=wayland_egl_driver(egl) if rc is not None else None
        if name:
            if software_renderer(name):add('Grafika','Wayland EGL','N/A' if vm else 'FAIL',f'{name} (programowy)','Na fizycznym Miix oczekujemy Mesa Crocus.')
            else:observed('Grafika','Wayland EGL',name=='crocus' if is_miix else True,name,'To sterownik kontekstu klienta Wayland; nie dowodzi jeszcze renderera samego Phoc.')
        else:add('Grafika','Wayland EGL','UNKNOWN',f'Nie uzyskano sterownika platformy Wayland (kod {rc})','Uruchom w sesji graficznej jako tablet.')
    va_nodes=[]
    for node in render[:2] if not passive else []:
        rc,va=command(['vainfo','--display','drm','--device',node['node']],8); details['vainfo '+node['node']]=va
        if rc==0 and h264_decode(va):va_nodes.append(node['node'])
    va_ok=bool(va_nodes)
    if vm:add('Wideo','VA-API H.264','N/A','VM nie potwierdza dekodera Bay Trail')
    elif passive:add('Wideo','VA-API H.264','UNKNOWN','Pominięto zapytanie do dekodera')
    else:observed('Wideo','VA-API H.264 (VLD)',va_ok, 'Dostępny profil dekodera H.264' if va_ok else 'Brak potwierdzonego profilu H.264','vainfo sprawdza możliwości sterownika, nie rzeczywiste odtwarzanie filmu.')
    rc,way=command(['wlr-randr'],5);details['wlr-randr']=way
    observed('Grafika','Wayland: konfiguracja wyjścia',rc==0 and 'Enabled: yes' in way and 'current' in way if rc is not None else None,way[:2500],'Nie potwierdza poprawności rotacji dotyku.')
    rc,ping=command(['busctl','--user','--auto-start=no','call','org.gnome.Shell.Screenshot','/org/gnome/Shell/Screenshot','org.freedesktop.DBus.Peer','Ping'],4)
    observed('Grafika','Phosh odpowiada przez D-Bus',rc==0,ping or 'Ping', 'Uruchom w sesji użytkownika tablet.','FAIL')
    rc,phoc=command(['pgrep','-u',str(os.getuid()),'-x','phoc']);pids=[p for p in phoc.splitlines() if p.isdigit()] if rc==0 else []
    # Renderer evidence from the running compositor, when permitted. Mapped libraries
    # are diagnostic only; cannot establish which loaded driver is used to draw.
    for pid in pids[:2]:
        maps=perf.read('/proc/'+pid+'/maps'); paths=sorted({x.split()[-1] for x in maps.splitlines() if re.search(r'(?:_dri\.so|libgallium|libEGL|libGLX|libLLVM|libpixman)',x) and x.split()})
        details['phoc_mapped_libraries']=paths
        if paths:add('Grafika','Biblioteki Phoc','UNKNOWN','; '.join(paths)[:800],'Obecność biblioteki nie dowodzi, że jest aktywnym rendererem.')
    if not pids:add('Grafika','Proces Phoc','WARN','Brak procesu użytkownika')
    rc,compositor_log=command(['journalctl','-b','_COMM=phoc','-n','350','--no-pager','-o','cat'],5)
    renderer_lines=re.findall(r'(?im)^.*?\b(?:GL|GLES2?|OpenGL(?: ES)?) renderer:\s*([^\n]+)',compositor_log) if rc==0 else []
    if renderer_lines:
        actual_renderer=renderer_lines[-1].strip()
        if software_renderer(actual_renderer):add('Grafika','Renderer Phoc z logu','N/A' if vm else 'FAIL',actual_renderer,'Sprawdź, czy kompozytor nie przeszedł na renderer programowy.')
        else:add('Grafika','Renderer Phoc z logu','PASS',actual_renderer,'Ostatni zarejestrowany renderer; porównaj z kontekstem klienta i testem klatek.')
    else:add('Grafika','Renderer Phoc z logu','UNKNOWN','Brak jednoznacznego wpisu GL renderer','Nie zastępujemy tego testu samą obecnością biblioteki Mesa.')
    rc,log=command(['journalctl','-b','-k','-n','800','--no-pager','-o','cat'],5)
    if rc!=0 or not log.strip() or 'No entries' in log or 'No journal files' in log or 'not seeing messages' in log:
        add('Stabilność','Log kernela','UNKNOWN','Brak odczytu dziennika kernela','Sprawdź journalctl -b -k jako administrator w razie potrzeby.')
    else:
        errors=[x for x in log.splitlines() if re.search(r'GPU HANG|i915.*(?:reset|hang|wedged)|llvmpipe.*segfault|soft lockup|hard LOCKUP|Out of memory:|I/O error|mmc\d.*(?:timeout|error)|firmware.*failed',x,re.I)]
        details['kernel_error_matches']=errors[-50:]
        observed('Stabilność','GPU / OOM / I/O w ostatnich logach',not errors,errors[-8:] or 'Brak dopasowań w ostatnich maks. 800 wpisach','To wycinek bieżącego bootu, nie pełny dowód stabilności.')
    try: mode_state=mode.inspect_mode(vm=vm);inputs=mode_state['devices']
    except Exception as exc:mode_state={'error':str(exc)};inputs=[]
    details['mode']=mode_state
    path=mode.runtime_path(); live=None
    if path:
        try:
            live=json.loads(path.read_text());age=time.monotonic()-live['monotonic'];live=live if 0<=age<=90 else None
        except (OSError,ValueError,KeyError,TypeError):live=None
    observed('Dotyk','Mode Manager',bool(live),live or mode_state,'Auto korzysta ze zdarzeń udev, nie z liczby wszystkich urządzeń wejściowych.')
    if vm:
        add('Dotyk','Dotyk / akcelerometr / dock','N/A','Wymagany fizyczny tablet')
    else:
        observed('Dotyk','Urządzenie dotykowe',any('TOUCHSCREEN' in x['types'] for x in inputs),inputs,'Potwierdź dokładność dotyku w czterech narożnikach.')
        rc,sensor=command(['busctl','--system','get-property','net.hadess.SensorProxy','/net/hadess/SensorProxy','net.hadess.SensorProxy','HasAccelerometer'],5)
        observed('Dotyk','IIO / akcelerometr',sensor=='b true' if rc==0 else None,sensor or 'Brak odczytu','Sprawdź rzeczywisty obrót w pion i poziom.')
        rc,orientation=command(['busctl','--system','get-property','net.hadess.SensorProxy','/net/hadess/SensorProxy','net.hadess.SensorProxy','AccelerometerOrientation'],5)
        add('Dotyk','Orientacja czujnika','MANUAL' if rc==0 else 'UNKNOWN',orientation,'Odczyt pojedynczej orientacji nie potwierdza zmiany ani mapowania ekranu.')
        for name,hint in [('Autorotacja i dotyk','Obróć ekran i dotknij wszystkich narożników.'),('Klawiatura / touchpad','Podepnij i odłącz dock, sprawdź tryb, klawisze i touchpad.'),('Gesty','Przesuń po siatce aplikacji, przytrzymaj ikonę; sprawdź gesty Phosh.')]:add('Dotyk',name,'MANUAL','Do potwierdzenia na urządzeniu',hint)
    rc,osk=command(['busctl','--user','--auto-start=no','call','sm.puri.OSK0','/sm/puri/OSK0','org.freedesktop.DBus.Peer','Ping'],4)
    observed('Dotyk','Squeekboard / D-Bus',rc==0,osk or 'Ping','Test serwisu, nie wyświetlenia klawiatury.')
    add('Dotyk','Klawiatura ekranowa','MANUAL','Dotknij pola tekstowego','W trybie tabletowym ma się pojawić, w laptopowym domyślnie nie.')
    wireless=[]
    for p in Path('/sys/class/net').glob('*'):
        if (p/'wireless').exists() or (p/'phy80211').exists():wireless.append({'name':p.name,'driver':driver_of(p/'device'),'operstate':perf.read(p/'operstate')})
    if vm:add('Urządzenia','Wi-Fi / Bluetooth / bateria / audio / kamera','N/A','Wymagany sprzęt fizyczny')
    else:
        observed('Urządzenia','Wi-Fi / sterownik',bool(wireless),wireless,'Połącz się z siecią i sprawdź rozłączanie/ponowne połączenie.')
        # AURORA_0615_WIFI_HEALTH
        rtl=mode.rtl8723bs_state()
        observed('Urządzenia','RTL8723BS: oszczędzanie energii wyłączone',rtl['active'] if all(v is not None for v in rtl['parameters'].values()) else None,rtl['parameters'],'Oba parametry powinny wynosić 0 po restarcie; brak odczytu nie potwierdza stanu.')
        bt=list(Path('/sys/class/bluetooth').glob('hci*'));observed('Urządzenia','Bluetooth HCI',bool(bt),[p.name for p in bt],'Parowanie wymaga testu ręcznego.')
        audio=perf.read('/proc/asound/cards');observed('Urządzenia','ALSA: karty audio',bool(audio and 'no soundcards' not in audio.lower()),audio or 'Brak kart','Sprawdź głośniki, mikrofon i słuchawki ręcznie.')
        observed('Urządzenia','Zasilanie / bateria',battery is not None,f'Bateria {fmt(battery,"%")} / AC {ac}')
        backlight=[p.name+': '+perf.read(p/'actual_brightness') for p in Path('/sys/class/backlight').glob('*')];observed('Urządzenia','Podświetlenie',bool(backlight),backlight,'Sprawdź zmianę jasności ręcznie.')
        cameras=[p.name for p in Path('/dev').glob('video*')];add('Urządzenia','Kamery','MANUAL' if cameras else 'WARN',cameras or 'Brak /dev/video*','Obecność węzła V4L2 nie dowodzi działania sensora.')
        add('Urządzenia','Suspend / resume','MANUAL',perf.read('/sys/power/mem_sleep') or 'Brak odczytu','Uśpij i wybudź tablet; sprawdź obraz, dotyk i Wi-Fi.')
        add('Wideo','Rzeczywiste dekodowanie i płynność filmu','MANUAL','Odtwórz lokalny H.264 720p w MPV','Sprawdź hwdec i gubione klatki w statystykach MPV. Streaming i DRM to osobne testy.')
    if active:
        available=perf.memory().get('MemAvailable');temp=perf.cpu_temperature();battery,ac=perf.power()
        if not safe_active(available,temp,battery,ac):
            add('Benchmark','GL + CPU/RAM/I/O','WARN','Pominięto: brak bezpiecznego odczytu temperatury/zasilania lub mało RAM','Podłącz zasilacz, zamknij aplikacje i spróbuj ponownie.')
        else:
            rc,text=command([sys.executable,str(Path(__file__).with_name('health_gl.py'))],12, {'GDK_BACKEND':'wayland'} if os.environ.get('WAYLAND_DISPLAY') else None);details['gl_test']=text
            result=gl_result(text)
            if rc==0 and result and result.get('readback_ok') and result.get('renderer'):
                renderer=result['renderer'];backend=result.get('backend',''); p95=result.get('p95_ms')
                is_wayland='Wayland' in backend
                if software_renderer(renderer):add('Benchmark','Rzeczywisty GL draw/readback','N/A' if vm else 'FAIL',result,'Renderowanie programowe, nawet jeśli test narysował klatkę.')
                elif not is_wayland:add('Benchmark','Rzeczywisty GL draw/readback','UNKNOWN',result,'Test nie użył natywnego backendu Wayland.')
                else:add('Benchmark','Rzeczywisty GL draw/readback','PASS',result,'Działający sprzętowy kontekst klienta; Phoc i odtwarzacz testujemy oddzielnie.')
                observed('Benchmark','Odstępy klatek testu GTK/GL',p95<=33.4 if isinstance(p95,(int,float)) else None,f'p95 {fmt(p95," ms")}; mediana {fmt(result.get("median_ms")," ms")}; klatki {result.get("frames")}', '33,4 ms to orientacyjny cel 30 Hz; to nie pomiar FPS całego pulpitu.')
            else:add('Benchmark','Rzeczywisty GL draw/readback','FAIL',f'Kod {rc}: {text[-500:]}','Kontekst GL nie zweryfikowany; możliwy błąd lub timeout renderera.')
            if not vm and va_nodes and safe_active(perf.memory().get('MemAvailable'),perf.cpu_temperature(),*perf.power()):
                sample=Path(__file__).with_name('health-h264.mp4')
                rc,video=command(['ffmpeg','-hide_banner','-v','error','-nostdin','-nostats','-progress','pipe:1','-hwaccel','vaapi','-hwaccel_device',va_nodes[0],'-hwaccel_output_format','vaapi','-threads','1','-i',str(sample),'-map','0:v:0','-an','-filter_threads','1','-vf','hwdownload,format=nv12','-frames:v','24','-f','null','-'],15)
                details['h264_decode_test']=video
                observed('Benchmark','Sprzętowe dekodowanie 24 klatek H.264',va_decode_verified(rc,video),f'Kod {rc}; '+video[-350:],'Próba wymaga powierzchni VA-API i hwdownload; nie testuje DRM, YouTube ani pełnej rozdzielczości.', 'FAIL')
            elif not vm:add('Benchmark','Sprzętowe dekodowanie H.264','UNKNOWN','Brak zweryfikowanego urządzenia VA-API')
            # Reuse the existing small verified benchmark, in a separate process
            # so I/O errors or slow SD cannot block the diagnostic window forever.
            if safe_active(perf.memory().get('MemAvailable'),perf.cpu_temperature(),*perf.power()):
                rc,text=command([sys.executable,str(Path(__file__).resolve()),'--bench-worker'],20)
            else:rc,text=None,'Pominięto: zmieniły się bezpieczne warunki testu'
            details['small_benchmark']=text
            try:r=json.loads(text) if rc==0 else None
            except ValueError:r=None
            if isinstance(r,dict):
                add('Benchmark','CPU / RAM / plik 8 MiB','PASS',r,'Test integralności i wyniki pomiaru, nie gwarancja określonej wydajności SD; odczyt z cache.')
            else:add('Benchmark','CPU / RAM / plik 8 MiB','WARN',text[-500:],'Test nieukończony lub wolny nośnik.')
    else:add('Benchmark','Test klatek i CPU/RAM/I/O','MANUAL','Uruchom test rozszerzony','Bez automatycznego obciążania GPU lub zapisu danych na SD.')
    details['widevine']=media_widevine()
    return {'version':VERSION,'time':datetime.datetime.now(datetime.timezone.utc).isoformat(),'kernel':actual,'vm':vm,'model':model,'checks':rows,'summary':health_summary(rows),'details':details}


def save_report(report):
    base=Path(os.environ.get('XDG_STATE_HOME',str(Path.home()/'.local/state')))/'tabletos-health'
    base.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd,name=tempfile.mkstemp(prefix='.health-',dir=base)
    try:
        with os.fdopen(fd,'w') as stream:json.dump(report,stream,ensure_ascii=False,indent=2)
        target=base/'last-report.json';os.replace(name,target);return target
    finally:Path(name).unlink(missing_ok=True)


def text_report(report):
    lines=[f"TabletOS Health Check {report['version']} · {report['model']}",f"Wynik: {report['summary']['status']} — {report['summary']['counts']}",'']
    for r in report['checks']:
        lines.append(f"[{r['status']}] {r['group']} / {r['name']}\n  {r['evidence']}")
        if r['hint']:lines.append('  '+r['hint'])
    return '\n'.join(lines)


def gui(smoke=False):
    import gi
    gi.require_version('Gtk','3.0')
    from gi.repository import Gtk,GLib
    window=Gtk.Window(title='TabletOS Health Check');window.set_default_size(710,600)
    window.connect('destroy',Gtk.main_quit)
    header=Gtk.HeaderBar(title='Health Check',subtitle='Sterowniki • grafika • płynność',show_close_button=True);window.set_titlebar(header)
    body=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=8,margin=12);window.add(body)
    label=Gtk.Label(label='Sprawdź konfigurację i działanie podzespołów. Test rozszerzony uruchamia krótki GL i zapis 8 MiB.',xalign=0,wrap=True);body.pack_start(label,False,False,0)
    buttons=Gtk.Box(spacing=8);body.pack_start(buttons,False,False,0)
    quick=Gtk.Button(label='Skanuj system');deep=Gtk.Button(label='Test rozszerzony');copy=Gtk.Button(label='Kopiuj raport')
    for b in (quick,deep,copy):b.set_size_request(-1,46);buttons.pack_start(b,True,True,0)
    scroll=Gtk.ScrolledWindow();body.pack_start(scroll,True,True,0)
    view=Gtk.TextView(editable=False,cursor_visible=False,wrap_mode=Gtk.WrapMode.WORD_CHAR);view.set_monospace(True);scroll.add(view);buf=view.get_buffer()
    for state,color in (('PASS','#2a9966'),('WARN','#cc952a'),('FAIL','#cf4d50'),('UNKNOWN','#8995a8'),('MANUAL','#6999df'),('N/A','#8995a8')):
        buf.create_tag(state,foreground=color,weight=700)
    status=Gtk.Label(xalign=0,wrap=True);body.pack_start(status,False,False,0);current=[None];closed=[False]
    window.connect('destroy',lambda *_:closed.__setitem__(0,True))
    def show(report,path,error=None):
        if closed[0]:return False
        current[0]=report
        buf.set_text(text_report(report) if report else str(error))
        if report:
            for i,line in enumerate(text_report(report).splitlines()):
                match=re.match(r'^\[([^\]]+)\]',line)
                if match and match[1] in STATUSES:
                    start=buf.get_iter_at_line(i);end=start.copy();end.forward_chars(len(match[0]));buf.apply_tag_by_name(match[1],start,end)
        status.set_text('Raport: '+str(path) if path else 'Nie zapisano raportu')
        for b in (quick,deep):b.set_sensitive(True)
        copy.set_sensitive(report is not None);return False
    def run(_button,active):
        for b in (quick,deep,copy):b.set_sensitive(False)
        status.set_text('Sprawdzanie…');buf.set_text('Test w toku. Nie trzeba zamykać innych aplikacji poza testem rozszerzonym.')
        def work():
            try:
                report=collect(active);path=save_report(report);GLib.idle_add(show,report,path)
            except Exception as exc:GLib.idle_add(show,None,None,str(exc))
        threading.Thread(target=work,daemon=True).start()
    quick.connect('clicked',run,False);deep.connect('clicked',run,True)
    def clipboard(*_):
        from gi.repository import Gdk
        if current[0]:Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(json.dumps(current[0],ensure_ascii=False,indent=2),-1)
    copy.connect('clicked',clipboard);copy.set_sensitive(False)
    window.show_all()
    if smoke:GLib.timeout_add(200,lambda:(Gtk.main_quit(),False)[1])
    Gtk.main()


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--json',action='store_true');p.add_argument('--passive',action='store_true');p.add_argument('--active',action='store_true');p.add_argument('--smoke-test',action='store_true');p.add_argument('--bench-worker',action='store_true');p.add_argument('--no-save',action='store_true');a=p.parse_args()
    if a.bench_worker:print(json.dumps(perf.benchmark(Path.home())));return
    if a.json or a.passive or a.active:
        if a.active and a.passive:p.error('--active and --passive are mutually exclusive')
        report=collect(a.active,a.passive)
        if not a.no_save:save_report(report)
        print(json.dumps(report,ensure_ascii=False,indent=2));return
    gui(a.smoke_test)

if __name__=='__main__':main()
