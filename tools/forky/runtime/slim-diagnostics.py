# BEGIN TABLETOS_SLIM_DIAGNOSTICS_V1
import json
import os
import re
import shutil
import subprocess
from pathlib import Path


def slim_run(args, timeout=5):
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,errors='replace',timeout=timeout,env={**os.environ,'LC_ALL':'C','SYSTEMD_COLORS':'0'})
        return p.returncode,p.stdout[-262144:]
    except (OSError,subprocess.TimeoutExpired):return -1,''


def slim_ports(raw):
    result={'tcp':0,'udp':0,'kde_owned':0}
    for line in raw.splitlines():
        parts=line.split()
        if len(parts)<5 or parts[0] not in ('tcp','udp'):continue
        m=re.search(r':(\d+)$',parts[4])
        if m and 1714<=int(m[1])<=1764:
            result[parts[0]]+=1
            if 'kdeconnectd' in line:result['kde_owned']+=1
    return result


def slim_network(raw):
    items=json.loads(raw);result={'up_ipv4_interfaces':0,'vpn_like_interfaces':0,'up_nonloopback_interfaces':0}
    for row in items:
        if 'LOOPBACK' in row.get('flags',[]) or 'UP' not in row.get('flags',[]):continue
        result['up_nonloopback_interfaces']+=1
        if any(a.get('family')=='inet' and a.get('scope')=='global' for a in row.get('addr_info',[])):result['up_ipv4_interfaces']+=1
        if row.get('ifname','').startswith(('tun','tap','wg','tailscale','ppp')):result['vpn_like_interfaces']+=1
    return result


def slim_kde():
    rc,p=slim_run(['ss','-H','-lntu','-p']);out={'ports':slim_ports(p) if rc==0 else None,'port_range':'1714-1764 TCP/UDP','socket_rc':rc}
    rc,p=slim_run(['ip','-j','address','show']);out['network']=slim_network(p) if rc==0 else None
    rc,p=slim_run(['busctl','--user','--no-pager','call','org.freedesktop.DBus','/org/freedesktop/DBus','org.freedesktop.DBus','NameHasOwner','s','org.kde.kdeconnect']);out['daemon_dbus_owner']=p.strip()=='b true' if rc==0 else None
    for name,args in [('known',['--list-devices','--id-only']),('reachable_paired',['--list-available','--id-only'])]:
        if out['daemon_dbus_owner']:
            rc,p=slim_run(['kdeconnect-cli',*args]);out[name+'_count']=sum(bool(re.fullmatch(r'[A-Za-z0-9_-]{8,128}',x.strip())) for x in p.splitlines()) if rc==0 else None;out[name+'_rc']=rc
        else:out[name+'_count']=None
    out['firewall_service_states']={}
    for name in ('nftables','ufw','firewalld'):
        rc,p=slim_run(['systemctl','is-active',name]);out['firewall_service_states'][name]=p.strip() if p.strip() in ('active','inactive','failed','activating','deactivating','unknown') else 'unavailable'
    out['note']='Passive snapshot, no device names, IDs, IPs, pairing keys or firewall changes. No proof of LAN reachability or clipboard support.'
    return out


def slim_processes(raw):
    known={'brave','brave-browser','kdeconnectd','kdeconnect-app','phosh','phoc','pipewire','pipewire-pulse','wireplumber','tabletos-launch','tabletos-mode','mpv','yt-dlp','chromium','firefox-esr','localsend','LocalSend','Xwayland','systemd','NetworkManager'}
    out={}
    for line in raw.splitlines():
        p=line.split()
        if len(p)<4:continue
        try:rss=int(p[-3]);cpu=float(p[-2])
        except ValueError:continue
        name=' '.join(p[:-3]);key=name if name in known else 'other'
        d=out.setdefault(key,{'count':0,'rss_kib_sum':0,'lifetime_cpu_percent_sum':0.0,'blocked_D':0});d['count']+=1;d['rss_kib_sum']+=rss;d['lifetime_cpu_percent_sum']=round(d['lifetime_cpu_percent_sum']+cpu,2);d['blocked_D']+=int(p[-1].startswith('D'))
    return out


def slim_meminfo(raw):
    return {k:int(v) for k,v in re.findall(r'^(MemTotal|MemAvailable|MemFree|SwapTotal|SwapFree|Dirty|Writeback|Cached|SReclaimable):\s+(\d+)\s+kB$',raw,re.M)}


def slim_pressure(raw):
    result={}
    for line in raw.splitlines():
        p=line.split()
        if p and p[0] in ('some','full'):
            result[p[0]]={k:float(v) if k!='total' else int(v) for k,v in re.findall(r'(avg10|avg60|avg300|total)=(\d+(?:\.\d+)?)',line)}
    return result


def slim_browser_identity(proc=Path('/proc')):
    # Determine actual browser from executable path, not Wayland app-id or scope.
    result={}
    for p in proc.iterdir():
        if not p.name.isdigit():continue
        try:
            exe=os.readlink(p/'exe');low=exe.lower();name=Path(low).name
            if 'brave' in low and name.startswith(('brave','chrome')):key='brave'
            elif 'google/chrome' in low and name.startswith('chrome'):key='chrome'
            elif 'chromium' in low and name.startswith(('chromium','chrome')):key='chromium'
            elif name.startswith('firefox'):key='firefox'
            else:continue
            status=(p/'status').read_text();row=result.setdefault(key,{'count':0,'rss_kib_sum':0,'swap_kib_sum':0})
            row['count']+=1
            for src,dst in [('VmRSS','rss_kib_sum'),('VmSwap','swap_kib_sum')]:
                m=re.search(r'^'+src+r':\s+(\d+)\s+kB',status,re.M)
                if m:row[dst]+=int(m[1])
        except (OSError,ValueError):continue
    return result


def slim_stability():
    out={'schema':1,'profile':'forky-slim-v1','kernel':os.uname().release,'process_metrics_note':'RSS sums can double-count shared pages; CPU is lifetime average, not instantaneous.'}
    try:out['meminfo_kib']=slim_meminfo(Path('/proc/meminfo').read_text())
    except OSError:out['meminfo_kib']=None
    out['psi']={}
    for k in ('cpu','memory','io'):
        try:out['psi'][k]=slim_pressure(Path('/proc/pressure',k).read_text())
        except OSError:out['psi'][k]=None
    rc,p=slim_run(['ps','-eo','comm=,rss=,pcpu=,stat=']);out['processes']=slim_processes(p) if rc==0 else None
    d=shutil.disk_usage('/');out['root_disk_bytes']={'total':d.total,'free':d.free}
    out['units']={}
    for user,name in [(False,'phosh.service'),(False,'NetworkManager.service'),(False,'tabletos-performance.service'),(True,'pipewire.service'),(True,'pipewire-pulse.service'),(True,'wireplumber.service')]:
        rc,p=slim_run(['systemctl',*(['--user'] if user else []),'show',name,'-p','ActiveState','-p','SubState','-p','Result','-p','NRestarts','-p','ExecMainStatus']);out['units'][name]={'rc':rc,**{k:v for k,v in (x.split('=',1) for x in p.splitlines() if '=' in x) if k in ('ActiveState','SubState','Result','NRestarts','ExecMainStatus') and re.fullmatch(r'[A-Za-z0-9_-]{0,40}',v)}}
    rc,p=slim_run(['wpctl','get-volume','@DEFAULT_AUDIO_SINK@']);m=re.fullmatch(r'Volume:\s*([0-9.]+)(\s+\[MUTED\])?',p.strip());out['default_audio_sink']={'rc':rc,'volume':float(m[1]) if m else None,'muted':bool(m[2]) if m else None}
    out['icons']=icon_probe(rounds=1)
    out['app_catalog']=catalog_report()
    out['browser_identity']=slim_browser_identity()
    out['packages']={}
    for name in ('brave-browser','kdeconnect','qt6-wayland','bubblewrap','glycin-loaders','libgdk-pixbuf-2.0-0','rtkit','wireless-regdb','tabletos-shell','tabletos-kids','phosh','phoc','phosh-osk-stevia','pipewire','wireplumber','libgl1-mesa-dri','i965-va-driver','mpv','yt-dlp','quickjs','chromium','firefox-esr','localsend'):
        rc,p=slim_run(['dpkg-query','-W','-f=${db:Status-Status} ${Version}',name]);m=re.fullmatch(r'installed ([A-Za-z0-9.+:~_-]{1,100})',p.strip());out['packages'][name]=m[1] if rc==0 and m else None
    # Report classified recent browser startup errors, never raw URLs or logs.
    logdir=Path(os.environ.get('XDG_STATE_HOME',str(Path.home()/'.local/state')))/'tabletos'/'web'
    tags={'gpu-process':'gpu process','sandbox':'sandbox','crash':'crash','segfault':'segmentation fault','wayland':'wayland','oom':'out of memory','egl':'egl','vaapi':'vaapi','failure':'failed'};counts={k:0 for k in tags}
    try:
        files=sorted((f for f in logdir.glob('startup-*.log') if f.is_file() and not f.is_symlink()),key=lambda f:f.stat().st_mtime,reverse=True)[:8]
        for f in files:
            with f.open('rb') as h:
                h.seek(max(0,f.stat().st_size-65536));raw=h.read(65536).decode('utf-8','replace').lower()
            for k,v in tags.items():counts[k]+=raw.count(v)
        out['browser_startup']={'files':len(files),'event_counts':counts}
    except OSError:out['browser_startup']=None
    return out
# END TABLETOS_SLIM_DIAGNOSTICS_V1
