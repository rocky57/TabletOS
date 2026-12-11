#!/usr/bin/env python3
import ast, json, os, pathlib, platform, struct, tempfile, unittest, zipfile
from unittest.mock import patch
ROOT=pathlib.Path(__file__).resolve().parents[1]
BEGIN='# BEGIN TABLETOS_MEDIA_DIAGNOSTICS_V1'
END='# END TABLETOS_MEDIA_DIAGNOSTICS_V1'
FIXTURE=pathlib.Path(__file__).with_name('media-block.py')

def block(p):
    text=p.read_text();return text[text.index(BEGIN):text.index(END)+len(END)]

if FIXTURE.is_file():
    SOURCE=block(FIXTURE)
else:
    SOURCE=block(ROOT/'common/tablet-shell/tabletos-update-ui')
NS={};exec(compile(SOURCE,'media-diagnostics','exec'),NS)

class Multimedia(unittest.TestCase):
    def test_wayland_distinct_from_x11(self):
        self.assertEqual(NS['media_egl']('GBM platform:\nEGL driver name: crocus\nX11 platform:\nEGL driver name: crocus\n')['status'],'unknown')
        x='Wayland platform:\nEGL driver name: swrast\nX11 platform:\nEGL driver name: crocus\n'
        self.assertEqual(NS['media_egl'](x),{'status':'software','driver':'swrast'})
        self.assertEqual(NS['media_egl']('Wayland platform:\nEGL driver name: crocus\n')['driver'],'crocus')
        self.assertEqual(NS['media_gl']('OpenGL renderer string: llvmpipe (LLVM 19, 256 bits)')['status'],'software')
        self.assertEqual(NS['media_gl']('OpenGL renderer string: Mesa Intel(R) HD Graphics (BYT)')['status'],'renderer_detected')
    def test_profiles_only_decode(self):
        text='VAProfileH264Main : VAEntrypointVLD\nVAProfileVP9Profile0 : VAEntrypointEncSlice\nVAProfileVP9Profile2 : VAEntrypointVLD\n'
        self.assertEqual(NS['media_profiles'](text),['VAProfileH264Main','VAProfileVP9Profile2'])
    def test_decode_evidence(self):
        ok='frame=8\nprogress=end\n'
        self.assertTrue(NS['media_decode_ok']({'rc':0},ok))
        for meta,raw in (({'rc':1},ok),({'rc':0},'frame=8\nprogress=continue\n'),({'rc':0},'frame=1\nprogress=end\n'),({'rc':None},ok)):
            self.assertFalse(NS['media_decode_ok'](meta,raw))
    def test_widevine_architecture_not_playback(self):
        with tempfile.TemporaryDirectory() as td, patch.object(platform,'machine',return_value='x86_64'):
            home=pathlib.Path(td)/'private-home';config=home/'.config';sysroot=pathlib.Path(td)/'sysroot'
            p=config/'google-chrome/WidevineCdm/1.2.3/_platform_specific/linux_x64/libwidevinecdm.so';p.parent.mkdir(parents=True)
            p.write_bytes(b'\x7fELF'+bytes([2,1])+bytes(12)+struct.pack('<H',62))
            q=config/'chromium/WidevineCdm/2/libwidevinecdm.so';q.parent.mkdir(parents=True);q.write_bytes(b'invalid')
            report=NS['media_widevine'](home,config,sysroot)
            self.assertEqual(report['browsers']['chrome']['status'],'matching_elf_found')
            self.assertEqual(report['browsers']['chromium']['status'],'file_found_unverified')
            self.assertEqual(report['browsers']['brave']['status'],'not_found_in_known_paths')
            self.assertEqual(report['protected_playback'],'not_tested')
            self.assertNotIn('private-home',json.dumps(report))
    def test_zip_and_eme_page(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(NS,{'media_collect':lambda:{'schema':1,'widevine':{'protected_playback':'not_tested'}}}):
            path,html=NS['media_write_bundle'](td)
            with zipfile.ZipFile(path) as z:
                self.assertEqual(set(z.namelist()),{'multimedia.json','Widevine-test.html'})
                self.assertEqual(json.loads(z.read('multimedia.json'))['schema'],1)
                self.assertEqual(z.read('Widevine-test.html'),html.read_bytes())
            self.assertIn('requestMediaKeySystemAccess',html.read_text())
            self.assertIn('createMediaKeys',html.read_text())
            self.assertNotIn('https://',html.read_text())
    @unittest.skipIf(FIXTURE.is_file(),'Repository integration runs in Termux/CI')
    def test_repository_integration(self):
        paths=['common/tablet-shell/tabletos-update-ui','tools/forky/runtime/support-ui.py','devices/lenovo-miix-300-10iby/performance/health_check.py']
        for path in paths:
            p=ROOT/path;self.assertEqual(block(p),SOURCE);ast.parse(p.read_text())
        self.assertIn("z.writestr('multimedia.json'",(ROOT/paths[1]).read_text())
        self.assertIn('media_write_bundle(', (ROOT/paths[0]).read_text())
        self.assertIn("details['widevine']=media_widevine()",(ROOT/paths[2]).read_text())
        for path in ('.github/workflows/build-ota.yml','.github/workflows/build-forky-ota.yml'):
            self.assertIn('python3 tests/test-media-diagnostics.py',(ROOT/path).read_text())
        self.assertIn("PERFORMANCE = '0.6.25'",(ROOT/'tools/build-aurora-ota.py').read_text())
        self.assertIn("VERSION='0.7.13'",(ROOT/'tools/forky-ota/build-ota.py').read_text())

if __name__=='__main__':unittest.main(verbosity=2)
