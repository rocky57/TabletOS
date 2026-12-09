#!/usr/bin/env python3
"""Generate an OFFLINE research patch of two IFR standard defaults, never a flashable BIOS."""
import argparse,sys
from pathlib import Path
from bios_common import *
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('bios',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
    b=load(a.bios);d,m,pe=unpack_dxe(b);patched,changes=patch_module(m)
    new=d[:MODULE]+patched+d[MODULE+MODULE_SIZE:];verify_dxe(d,new)
    a.out.mkdir(parents=True,exist_ok=False)
    write_new(a.out/'SetupUtility.research.NOT-FLASHABLE.bin',patched)
    write_new(a.out/'DXE.decoded.research.NOT-FLASHABLE.bin',new)
    report={'status':'OFFLINE RESEARCH ONLY - DO NOT FLASH OR EXECUTE','source_bios_sha256':sha(b),'original_module_sha256':sha(m),'research_module_sha256':sha(patched),'original_dxe_sha256':sha(d),'research_dxe_sha256':sha(new),'changes':changes,'new_ifr_standard_defaults':{q[0]:default(patched,q) for q in QUESTIONS},'capsule_certificate_present':pe['certificate_present'],'flash_image_generated':False,'blockers':['Original capsule contains a certificate directory; no modified signed update or validated SPI image exists.','IFR default flags are not a proven replacement for firmware factory default stores or live NVRAM.','ISP IFR varstore length differs from live Setup length.','Hardware recovery and actual SD/camera boot not verified.']}
    json_new(a.out/'patch-report.json',report);print(json.dumps(report,indent=2))
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,lzma.LZMAError) as e:sys.exit('STOP: '+str(e))
