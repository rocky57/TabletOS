#!/usr/bin/env python3
"""Read exact Lenovo self-extracting RAR using libarchive; never execute it."""
import argparse, ctypes as C, ctypes.util, sys
from pathlib import Path
from bios_common import *

def extract(exe):
    pinned(exe,EXE_SHA,'dan25ww.exe')
    sig=b'Rar!\x1a\x07\0';p=exe.find(sig);require(p==211456,'Unexpected SFX archive location')
    libname=ctypes.util.find_library('archive');require(libname,'Install libarchive (Debian: libarchive13t64; Termux: libarchive)')
    lib=C.CDLL(libname)
    for n,r,a in [('archive_read_new',C.c_void_p,[]),('archive_read_support_filter_all',C.c_int,[C.c_void_p]),('archive_read_support_format_all',C.c_int,[C.c_void_p]),('archive_read_open_memory',C.c_int,[C.c_void_p,C.c_void_p,C.c_size_t]),('archive_read_next_header',C.c_int,[C.c_void_p,C.POINTER(C.c_void_p)]),('archive_entry_pathname',C.c_char_p,[C.c_void_p]),('archive_entry_size',C.c_int64,[C.c_void_p]),('archive_read_data',C.c_ssize_t,[C.c_void_p,C.c_void_p,C.c_size_t]),('archive_read_free',C.c_int,[C.c_void_p])]:
        f=getattr(lib,n);f.restype=r;f.argtypes=a
    raw=exe[p:];buf=C.create_string_buffer(raw);a=lib.archive_read_new();require(a,'Cannot allocate archive reader');found={}
    try:
        require(lib.archive_read_support_filter_all(a)>=0 and lib.archive_read_support_format_all(a)>=0,'Archive format unavailable')
        require(lib.archive_read_open_memory(a,buf,len(raw))==0,'Cannot open archive')
        e=C.c_void_p()
        while True:
            r=lib.archive_read_next_header(a,C.byref(e))
            if r==1:break
            require(r==0,'Archive header read error')
            name=lib.archive_entry_pathname(e).decode().replace('\\','/')
            if name not in ('DAN25WW/bios.bin','DAN25WW/platform.ini'):continue
            size=lib.archive_entry_size(e);require(0<size<16*1024*1024 and name not in found,'Unexpected archive entry size/duplicate')
            chunks=[];left=size
            while left:
                chunk=C.create_string_buffer(min(left,65536));n=lib.archive_read_data(a,chunk,len(chunk));require(0<n<=left,'Truncated archive entry');chunks.append(chunk.raw[:n]);left-=n
            found[name]=b''.join(chunks)
    finally:lib.archive_read_free(a)
    require(set(found)=={'DAN25WW/bios.bin','DAN25WW/platform.ini'},'Missing archive inputs')
    return found['DAN25WW/bios.bin'],found['DAN25WW/platform.ini']

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('exe',type=Path);p.add_argument('out',type=Path);p.add_argument('--setup',type=Path);a=p.parse_args()
    b,ini=extract(load(a.exe));d,m,pe=unpack_dxe(b)
    text=ini.decode('latin1');require('[SecureUpdate]' in text and 'viaESP=1' in text,'Unexpected updater configuration')
    report={'source_exe_sha256':EXE_SHA,'bios_sha256':sha(b),'bios_size':len(b),'capsule_pe':pe,'updater_via_esp':True,'decoded_dxe_sha256':sha(d),'setup_module_sha256':sha(m),'layout':verify_fv(d),'original_ifr_defaults':{q[0]:default(m,q) for q in QUESTIONS},'status':'EXTRACTED ONLY - NOT A RAW SPI BACKUP'}
    if a.setup:report['setup_snapshot']=setup_report(a.setup)
    a.out.mkdir(parents=True,exist_ok=False)
    for name,value in [('bios.original.bin',b),('platform.original.ini',ini),('DXE.original.decoded.bin',d),('SetupUtility.original.bin',m)]:write_new(a.out/name,value)
    json_new(a.out/'extract-report.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,lzma.LZMAError) as e:sys.exit('STOP: '+str(e))
