#!/usr/bin/python3 -I
"""Read-only fixed journal queries. Emit typed events, never raw message strings."""
import json
import os
import re
import subprocess
import sys
ENV={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C','SYSTEMD_COLORS':'0'}
STATES=('unmanaged','unavailable','disconnected','prepare','config','need-auth','ip-config','ip-check','secondaries','activated','deactivating','failed','inactive','scanning','authenticating','associating','associated','4way_handshake','group_handshake','completed')
REASONS=('no-secrets','supplicant-disconnect','supplicant-timeout','supplicant-failed','ssid-not-found','config-failed','ip-config-unavailable','user-requested','connection-removed','none','carrier-changed')
EVENTS={
 'wifi':(('CTRL-EVENT-ASSOC-REJECT','assoc-reject'),('CTRL-EVENT-AUTH-REJECT','auth-reject'),('CTRL-EVENT-DISCONNECTED','disconnected'),('CTRL-EVENT-CONNECTED','connected'),('CTRL-EVENT-SSID-TEMP-DISABLED','temporarily-disabled'),('4-Way Handshake','handshake'),('pre-shared key may be incorrect','key-rejected'),('secrets were required','secrets-required'),('no secrets','secrets-required'),('need-auth','need-auth'),('state change','state-change'),('supplicant interface state','supplicant-state'),('association','association'),('authentication','authentication'),('firmware','firmware'),('rfkill','rfkill'),('timeout','timeout'),('failed','failed')),
 'kernel':tuple((x,x) for x in ('r8723bs','rtl8723','mmc','i915','drm','iio','accelerometer','hid','input:','suspend','resume')),
 'session':(('TABLETOS_GESTURE','gesture'),('TabletOS mode:','mode'),('SIGHUP','sighup'),('segfault','segfault'),('failed','failed'),('restart','restart'),('session','session'),('tty','tty'),('VT','vt'),('rotation','rotation'),('orientation','orientation'),('lockscreen','lockscreen'),('sensor','sensor'),('phoc','phoc'),('phosh','phosh'))}


def classify(message,kind):
    if not isinstance(message,str):return None
    low=message.lower();tags=[label for token,label in EVENTS[kind] if token.lower() in low]
    if not tags:return None
    out={'events':tags}
    if kind=='wifi':
        for field,items in (('states',STATES),('reasons',REASONS)):
            matches=[s for s in items if re.search(r'(?<![\w-])'+re.escape(s)+r'(?![\w-])',low)]
            if matches:out[field]=matches
        for key in ('reason','status_code','auth_type','locally_generated'):
            m=re.search(r'\b'+key+r'=(-?\d{1,5})\b',low)
            if m:out[key]=int(m.group(1))
    if kind=='kernel':
        out['conditions']=[k for k in ('error','failed','timeout','reset','disconnect','firmware','suspend','resume','loaded') if k in low]
        m=re.search(r'\b(?:error|failed with error|errno)\s*[=:]?\s*(-\d{1,4})\b',low)
        if m:out['error_code']=int(m.group(1))
    if kind=='session':
        vt=re.search(r'\btty([1-9][0-9]?)\b',low)
        if vt:out['vt']=int(vt.group(1))
        if 'gesture' in tags:out['geometry']=[[int(a),int(b)] for a,b in re.findall(r'\b(\d{1,5})x(\d{1,5})\b',message)[:2]]
    return out


def local_user():
    if os.environ.get('SUDO_USER')!='tablet':return False
    try:
        seat=subprocess.check_output(['/usr/bin/loginctl','show-seat','seat0','-p','ActiveSession','--value'],env=ENV,timeout=4,text=True).strip()
        if not re.fullmatch(r'[A-Za-z0-9_-]+',seat):return False
        rows=subprocess.check_output(['/usr/bin/loginctl','show-session',seat,'-p','Name','-p','Remote','-p','Active','-p','Seat'],env=ENV,timeout=4,text=True)
        props=dict(l.split('=',1) for l in rows.splitlines() if '=' in l)
        return all(props.get(k)==v for k,v in {'Name':'tablet','Remote':'no','Active':'yes','Seat':'seat0'}.items())
    except (OSError,subprocess.SubprocessError):return False


def collect(kind,args,boot):
    cmd=['/usr/bin/journalctl','--no-pager','--quiet','-o','json','-n','350',*args]
    try:p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,env=ENV,timeout=8)
    except (OSError,subprocess.SubprocessError):
        print(json.dumps({'section':kind,'boot':boot,'available':False}));return
    count=0
    for line in p.stdout.splitlines():
        try:
            row=json.loads(line);event=classify(row.get('MESSAGE'),kind)
            if event:
                stamp=str(row.get('__MONOTONIC_TIMESTAMP',''))
                if stamp.isdigit():event['monotonic_usec']=int(stamp)
                event.update(section=kind,boot=boot);print(json.dumps(event));count+=1
        except (ValueError,TypeError):continue
    print(json.dumps({'section':kind,'boot':boot,'returncode':p.returncode,'event_count':count}))


def main():
    if os.geteuid()!=0 or len(sys.argv)!=1 or not local_user():return 1
    for boot in ('0','-1'):
        collect('wifi',['-b',boot,'-u','NetworkManager.service','-u','wpa_supplicant.service'],boot)
        collect('kernel',['-b',boot,'-k'],boot)
        collect('session',['-b',boot,'-u','phosh.service','-u','systemd-logind.service','-u','tabletos-admin-setup.service'],boot)
        collect('session',['-b',boot,'_SYSTEMD_USER_UNIT=mobi.phosh.Shell.service'],boot)
    return 0
if __name__=='__main__':sys.exit(main())
