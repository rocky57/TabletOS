#!/usr/bin/env python3
import ast, pathlib, subprocess, tempfile, unittest, struct, zlib
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
SRC=(ROOT/'common/tablet-shell/tabletos-update').read_text()
BOOT=(ROOT/'devices/lenovo-miix-300-10iby/boot/Install-TabletOS-Miix.sh').read_text()
NAMES={'splash_boot_helper','splash_png','splash_logo_pixel','splash_write_theme'}
ns={};nodes=[n for n in ast.parse(SRC).body if isinstance(n,ast.FunctionDef) and n.name in NAMES];assert len(nodes)==len(NAMES)
exec(compile(ast.Module(body=nodes,type_ignores=[]),'splash-test','exec'),ns)
class Splash(unittest.TestCase):
    def test_isolated_boot_slot_and_fallback(self):
        s=ns['splash_boot_helper'](BOOT)
        self.assertEqual(s.count('quiet splash'),1)
        self.assertIn('pcie_aspm=off console=ttyS0,115200n8 console=tty0 quiet splash',s)
        self.assertIn("menuentry 'TabletOS (standard kernel settings)'",s)
        self.assertIn("'tabletos-aurora-splash-v2'",s)
        self.assertIn('menuentry "TabletOS Aurora ',s)
        for required in ('check_initrd','validate_kit','PREVIEW OK','Wpisz INSTALL','refind.original','Za malo miejsca na EFI','Secure Boot'):
            self.assertIn(required,s)
        subprocess.run(['bash','-n'],input=s,text=True,check=True)
        with self.assertRaises(RuntimeError):ns['splash_boot_helper'](s)
        with self.assertRaises(RuntimeError):ns['splash_boot_helper']('unexpected boot script')
    def test_theme_pngs_and_layout(self):
        with tempfile.TemporaryDirectory() as td:
            root=pathlib.Path(td)/'theme';ns['splash_write_theme'](root)
            self.assertIn('ModuleName=script',(root/'tabletos-aurora.plymouth').read_text())
            script=(root/'tabletos-aurora.script').read_text()
            for token in ('Window.GetWidth()','Window.GetHeight()','Plymouth.SetBootProgressFunction','logo.png','track.png','fill.png'):
                self.assertIn(token,script)
            for name,expected in [('logo.png',(216,192)),('track.png',(220,6)),('fill.png',(220,6))]:
                b=(root/name).read_bytes();self.assertEqual(b[:8],b'\x89PNG\r\n\x1a\n');self.assertEqual(struct.unpack('>II',b[16:24]),expected)
                i=8;types=[]
                while i<len(b):
                    n=struct.unpack('>I',b[i:i+4])[0];kind=b[i+4:i+8];data=b[i+8:i+8+n];crc=struct.unpack('>I',b[i+8+n:i+12+n])[0];self.assertEqual(zlib.crc32(kind+data)&0xffffffff,crc);types.append(kind);i+=n+12
                self.assertEqual(types,[b'IHDR',b'IDAT',b'IEND'])
            (root/'logo.png').unlink();(root/'logo.png').symlink_to('/tmp/unexpected')
            with self.assertRaises(RuntimeError):ns['splash_write_theme'](root)
    def test_runtime_uses_explicit_running_kernel_and_preview(self):
        self.assertIn("['/usr/sbin/update-initramfs','-u','-k',running]",SRC)
        self.assertLess(SRC.index("str(patch),'--running'])"),SRC.index("str(patch),'--running','--apply'])"))
        self.assertIn('if not all(name in listing',SRC)
        self.assertIn('if platform!=\'32\'',SRC)
if __name__=='__main__':unittest.main(verbosity=2)
