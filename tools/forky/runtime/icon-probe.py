#!/usr/bin/python3
"""Bounded real icon decode and namespace probe; no user images or secrets."""
import json, os, re, shutil, struct, subprocess, sys, tempfile, zlib
from pathlib import Path

ICON_PROBE_VERSION=1
ICON_SCRIPT=r'''
import gi,sys
from pathlib import Path
gi.require_version('GdkPixbuf','2.0')
from gi.repository import GdkPixbuf
for filename,expected in [(sys.argv[1],(255,0,0)),(sys.argv[2],(0,0,255)),('/usr/share/icons/Adwaita/scalable/status/image-missing.svg',None)]:
    p=GdkPixbuf.Pixbuf.new_from_file_at_scale(filename,16,16,True)
    assert p.get_width()>0 and p.get_height()>0
    if expected is not None:
        i=(p.get_height()//2)*p.get_rowstride()+(p.get_width()//2)*p.get_n_channels()
        assert tuple(p.get_pixels()[i:i+3])==expected, 'wrong decoded pixel'
print('TABLETOS_ICON_DECODE_OK',flush=True)
'''


def icon_png():
    def chunk(name,data):return struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',16,16,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\0\0\xff'*16)*16))+chunk(b'IEND',b'')


def icon_evidence(raw):
    low=raw.lower()
    terms={'sandbox-denied':('permission denied','operation not permitted','creating new namespace','no permissions to create'), 'sandbox-disabled':('running without sandbox','sandboxing disabled','without sandboxing','sandbox is disabled'), 'loader-exit':('loader process exited','prematureexit'), 'shared-library':('error while loading shared libraries','cannot open shared object file','symbol lookup error'), 'memory':('cannot allocate memory','out of memory','memory allocation'), 'seccomp':('sigsys','bad system call','seccomp'), 'timeout':('timed out','timeout'), 'missing-file':('no such file','not found'), 'pixbuf':('gdk-pixbuf','gdkpixbuf','could not load a pixbuf'), 'assertion':('assertion','bail out')}
    tags=[k for k,ts in terms.items() if any(t in low for t in ts)]
    # Only export matched, fixed categories and numeric statuses, not raw paths.
    codes=[int(x) for x in re.findall(r"(?:status|exit code)\s*['\"]?(\d{1,3})",low)[:10]]
    return {'tags':tags,'loader_exit_codes':codes}


def icon_run(args, timeout):
    try:
        p=subprocess.run(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',timeout=timeout,env={**os.environ,'LC_ALL':'C'})
        raw=p.stdout[-65536:]
        return {'rc':p.returncode,**icon_evidence(raw)},raw
    except subprocess.TimeoutExpired:return {'rc':None,'tags':['timeout'],'loader_exit_codes':[]},''
    except OSError:return {'rc':None,'tags':['tool-unavailable'],'loader_exit_codes':[]},''


def icon_probe(rounds=2):
    out={'schema':ICON_PROBE_VERSION,'uid_is_root':os.geteuid()==0,'namespace_settings':{},'packages':{},'decodes':[],'note':'Tests use only synthetic SVG/PNG and installed Adwaita icon. No user image or security setting changed.'}
    if os.geteuid()==0:
        out['status']='run-as-desktop-user';return out
    for name in ('kernel/unprivileged_userns_clone','user/max_user_namespaces','kernel/apparmor_restrict_unprivileged_userns'):
        try:out['namespace_settings'][name]=int(Path('/proc/sys',name).read_text().strip())
        except (OSError,ValueError):out['namespace_settings'][name]=None
    for name in ('bubblewrap','glycin-loaders','libglycin-2-0','libgdk-pixbuf-2.0-0','adwaita-icon-theme','shared-mime-info','librsvg2-common','gir1.2-gdkpixbuf-2.0','rtkit','wireless-regdb'):
        try:
            p=subprocess.run(['dpkg-query','-W','-f=${db:Status-Status} ${Version}',name],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=3,env={**os.environ,'LC_ALL':'C'})
            m=re.fullmatch(r'installed ([A-Za-z0-9.+:~_-]{1,100})',p.stdout.strip());out['packages'][name]=m[1] if p.returncode==0 and m else None
        except (OSError,subprocess.TimeoutExpired):out['packages'][name]=None
    # Test the namespace and usr-merged dynamic linker layout independently of GTK.
    cmd=['/usr/bin/bwrap','--unshare-all','--die-with-parent','--ro-bind','/usr','/usr','--symlink','/usr/lib','/lib','--symlink','/usr/lib64','/lib64','--dev','/dev','--chdir','/','/usr/bin/true']
    out['bubblewrap'],_=icon_run(cmd,8)
    with tempfile.TemporaryDirectory(prefix='tabletos-icon-') as td:
        p=Path(td);svg=p/'red.svg';png=p/'blue.png'
        svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"><rect width="16" height="16" fill="#ff0000"/></svg>');png.write_bytes(icon_png())
        for _ in range(rounds):
            row,raw=icon_run(['/usr/bin/python3','-c',ICON_SCRIPT,str(svg),str(png)],12)
            row['pixels_verified']=row['rc']==0 and 'TABLETOS_ICON_DECODE_OK' in raw
            out['decodes'].append(row)
    out['status']='pass' if out['bubblewrap']['rc']==0 and all(r['pixels_verified'] and 'sandbox-disabled' not in r['tags'] for r in out['decodes']) else 'fail'
    return out

# TABLETOS_ICON_PROBE_LIBRARY_END
if __name__=='__main__':
    result=icon_probe();print(json.dumps(result,indent=2));sys.exit(0 if result['status']=='pass' else 1)
