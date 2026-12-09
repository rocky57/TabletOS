#!/usr/bin/env python3
"""Independently verify exact offline differences; never authorize flashing."""
import argparse,sys
from pathlib import Path
from bios_common import *
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('bios',type=Path);p.add_argument('research',type=Path);a=p.parse_args()
    d,m,_=unpack_dxe(load(a.bios));mod=load(a.research/'SetupUtility.research.NOT-FLASHABLE.bin');new=load(a.research/'DXE.decoded.research.NOT-FLASHABLE.bin')
    verify_module(m,mod);diff=verify_dxe(d,new);require(new[MODULE:MODULE+MODULE_SIZE]==mod,'Research outputs differ')
    print('PASS: exact four IFR flag changes, unchanged module size, unchanged non-SetupUtility DXE bytes, valid FV/FFS header checks.')
    for i,(before,after) in sorted(diff.items()):print(f'  SetupUtility +0x{i:x}: {before:02x} -> {after:02x}')
    print('FLASH STATUS: BLOCKED. This is not a signed capsule, raw SPI image, or validated device update.')
if __name__=='__main__':
    try:main()
    except (OSError,ValueError,lzma.LZMAError) as e:sys.exit('STOP: '+str(e))
