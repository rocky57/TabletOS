#!/usr/bin/env python3
"""Package only the tested Miix image/boot kit, then split for GitHub Releases."""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'common/system'))
import build_info

CHUNK_SIZE = 1024**3
INDEX = 'TabletOS-Miix-download.json'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def package(src, out, chunk_size=CHUNK_SIZE):
    if not 0 < chunk_size <= CHUNK_SIZE:
        raise ValueError('Invalid release chunk size')
    src, out = Path(src), Path(out)
    manifest_path = src / 'WINDOWS-INSTALLER.json'
    manifest = json.loads(manifest_path.read_text())
    if (manifest['schema'], manifest['device'], manifest['systemVersion']) != (1, 'MIIX-300-10IBY', '0.4.0'):
        raise ValueError('Unexpected Miix manifest')
    info=manifest.get('build')
    if info is not None:
        build_info.validate(info)
        if build_info.load(src/'build-info.json')!=info: raise ValueError('Build identity changed')
    slot = manifest['slot']
    import re
    if not re.fullmatch(r'[0-9a-f-]{36}-[A-Za-z0-9.+~_-]{1,100}', slot):
        raise ValueError('Invalid slot')
    base = 'internal-efi-kit/EFI/TabletOS/' + slot + '/'
    names = ['TabletOS-Miix300-v0.4-SD.img.zst', 'root-uuid.txt', 'internal-efi-kit/slot.txt'] + [base+n for n in ('vmlinuz','initrd.img','grubia32.efi','loader.sha256')]
    if set(names) != set(manifest['files']):
        raise ValueError('Manifest file list mismatch')
    for name in names:
        p = src / name
        spec = manifest['files'][name]
        if p.stat().st_size != spec['size'] or digest(p) != spec['sha256']:
            raise ValueError('Manifest checksum mismatch: ' + name)
    out.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        archive = Path(tmp) / 'TabletOS-Miix.zip'
        with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_STORED, allowZip64=True) as z:
            for name in ['WINDOWS-INSTALLER.json', *names, 'Install-TabletOS-Miix.sh', 'SHA256SUMS']:
                p=src/name
                if p.is_file(): z.write(p, name)
        size=archive.stat().st_size
        if not 0 < size <= 64 * CHUNK_SIZE:
            raise ValueError('ZIP exceeds installer size bound')
        count=(size+chunk_size-1)//chunk_size
        if count>64:
            raise ValueError('Too many release parts')
        parts=[]
        full=hashlib.sha256()
        with archive.open('rb') as source:
            for i in range(1,count+1):
                name=f'TabletOS-Miix.zip.part{i:03}'
                length=min(chunk_size,size-(i-1)*chunk_size)
                h=hashlib.sha256()
                with (out/name).open('xb') as f:
                    left=length
                    while left:
                        buf=source.read(min(left,1024*1024))
                        if not buf: raise IOError('Short ZIP read')
                        f.write(buf); h.update(buf);full.update(buf);left-=len(buf)
                parts.append({'name':name,'size':length,'sha256':h.hexdigest()})
            if source.read(1): raise IOError('ZIP changed during packaging')
        index={'schema':1,'device':'MIIX-300-10IBY','systemVersion':'0.4.0','size':size,'sha256':full.hexdigest(),'parts':parts}
        if info is not None: index['build']=info
        (out/INDEX).write_text(json.dumps(index,indent=2)+'\n')
        print(f'Public release: {size} bytes, {count} parts, SHA256 {index["sha256"]}')
    return index

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();package(a.source,a.output)
