#!/usr/bin/env python3
"""Bind the tested raw image, compressed payload and the exact IA32 boot kit."""
import argparse, hashlib, json, pathlib, re, struct, uuid, sys
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[2]/'common/system'))
import build_info
IMAGE = 'TabletOS-Miix300-v0.4-SD.img'
ARTIFACT = 'TabletOS-Miix300-v0.4-SD-QEMU-TESTED'
def digest(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def raw_info(p, root_uuid):
    n=p.stat().st_size
    if n%512 or not 1<<30 <= n <= 64<<30: raise ValueError('Unexpected image size')
    with p.open('rb') as f:
        f.seek(512); g=f.read(512)
        if g[:8]!=b'EFI PART' or struct.unpack_from('<Q',g,32)[0]!=n//512-1: raise ValueError('GPT size mismatch')
        start=struct.unpack_from('<Q',g,72)[0]; count,esz=struct.unpack_from('<II',g,80)
        if not (2<=count<=128 and esz==128 and start==2): raise ValueError('Unexpected GPT')
        f.seek(start*512+esz); e=f.read(esz)
        if uuid.UUID(bytes_le=e[:16])!=uuid.UUID('0fc63daf-8483-4772-8e79-3d69d8477de4'): raise ValueError('Not Linux root')
        a,b=struct.unpack_from('<QQ',e,32)
        if a!=129*2048 or b<a or b>=n//512: raise ValueError('Unexpected root layout')
        f.seek(a*512+1024); sb=f.read(1024)
        if sb[56:58]!=b'\x53\xef' or str(uuid.UUID(bytes=sb[104:120]))!=root_uuid: raise ValueError('EXT4 UUID mismatch')
    length=(b-a+1)*512
    h=hashlib.sha256()
    with p.open('rb') as f:
        f.seek(a*512); left=length
        while left:
            chunk=f.read(min(left,1024*1024))
            if not chunk: raise ValueError('Short root partition')
            h.update(chunk); left-=len(chunk)
    return {'size':n,'sha256':digest(p),'rootOffset':a*512,'rootLength':length,'rootSha256':h.hexdigest()}
def build(out, phase):
    uuid_s=(out/'root-uuid.txt').read_text().strip(); uuid.UUID(uuid_s)
    slot=(out/'internal-efi-kit/slot.txt').read_text().strip()
    if not re.fullmatch(re.escape(uuid_s)+r'-[A-Za-z0-9.+~_-]{1,100}',slot): raise ValueError('Bad boot slot')
    base=f'internal-efi-kit/EFI/TabletOS/{slot}/'
    info=build_info.load(out/'build-info.json') if (out/'build-info.json').exists() else None
    if phase=='raw':
        m={'schema':1,'device':'MIIX-300-10IBY','systemVersion':'0.4.0','rootUuid':uuid_s,'slot':slot,'raw':raw_info(out/IMAGE,uuid_s)}
        if info is not None: m['build']=info
        (out/'.windows-raw.json').write_text(json.dumps(m)); return
    m=json.loads((out/'.windows-raw.json').read_text())
    if m['rootUuid']!=uuid_s or m['slot']!=slot: raise ValueError('Boot kit changed')
    if m.get('build')!=info: raise ValueError('Build identity changed')
    files=[IMAGE+'.zst','root-uuid.txt','internal-efi-kit/slot.txt',base+'vmlinuz',base+'initrd.img',base+'grubia32.efi',base+'loader.sha256']
    m['files']={s:{'size':(out/s).stat().st_size,'sha256':digest(out/s)} for s in files}
    if (out/(base+'loader.sha256')).read_text().strip()!=m['files'][base+'grubia32.efi']['sha256']: raise ValueError('Loader hash mismatch')
    h=hashlib.sha256((''.join(m['files'][base+x]['sha256']+'\n' for x in ('vmlinuz','initrd.img'))).encode()).hexdigest()[:12]
    if not slot.endswith('-'+h): raise ValueError('Boot slot digest mismatch')
    (out/'WINDOWS-INSTALLER.json').write_text(json.dumps(m,indent=2)+'\n')
    (out/'.windows-raw.json').unlink()
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('out',type=pathlib.Path); ap.add_argument('phase',choices=['raw','final']); a=ap.parse_args(); build(a.out,a.phase)
