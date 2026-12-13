#!/usr/bin/env python3
import configparser,hashlib,io,json,os,runpy,shlex,shutil,struct,subprocess,sys,tempfile,unittest,zlib
from pathlib import Path
from unittest.mock import patch
HERE=Path(__file__).resolve().parent
C=runpy.run_path(str(HERE/'runtime/app-catalog.py'))
REPO='--repository' in sys.argv
if REPO:sys.argv.remove('--repository')

class Catalog(unittest.TestCase):
    def test_inventory(self):
        rows=C['CATALOG_ROWS'];ids=[row[0] for row in rows]
        self.assertEqual(len(ids),len(set(ids)));self.assertEqual(len(ids),21)
        self.assertEqual(set(ids),set(C['CATALOG_ICONS']))
        self.assertEqual(len([x for x in ids if x.startswith('google-')]),11)
        for x in ('google-docs','google-sheets','google-slides','google-drive','google-gmail','google-calendar','google-keep','google-maps','netflix','spotify','youtube','max','prime','teams','onedrive','kids','update','support'):self.assertIn(x,ids)
    def test_valid_png_pixels(self):
        digests=set()
        for key in C['CATALOG_ICONS']:
            png=C['catalog_png'](key);digests.add(hashlib.sha256(png).hexdigest());p=8;data=b'';seen=[]
            while p<len(png):
                n=struct.unpack('>I',png[p:p+4])[0];kind=png[p+4:p+8];body=png[p+8:p+8+n];crc=struct.unpack('>I',png[p+8+n:p+12+n])[0]
                self.assertEqual(crc,zlib.crc32(kind+body)&0xffffffff);seen.append(kind)
                if kind==b'IHDR':self.assertEqual(struct.unpack('>IIBBBBB',body),(128,128,8,6,0,0,0))
                if kind==b'IDAT':data+=body
                p+=12+n
            self.assertEqual(p,len(png));self.assertEqual(seen[-1],b'IEND');self.assertEqual(len(zlib.decompress(data)),128*(1+128*4))
        self.assertEqual(len(digests),len(C['CATALOG_ROWS']))
    def test_desktop_entries(self):
        with tempfile.TemporaryDirectory() as td:
            for row in C['CATALOG_ROWS']:
                cfg=configparser.ConfigParser(interpolation=None);cfg.optionxform=str
                cfg.read_string(C['catalog_entry'](row,'/usr/local/share/tabletos/app-icons/test.png').decode());e=cfg['Desktop Entry'];args=shlex.split(e['Exec'])
                self.assertEqual(e['Type'],'Application');self.assertEqual(e['X-Purism-FormFactor'],'Workstation;Mobile;');self.assertEqual(e['Terminal'],'false');self.assertEqual(e['X-TabletOS-AppCatalog'],'1')
                if row[2]:self.assertEqual(args,['/usr/bin/tabletos-web','--url',row[2]])
                else:self.assertEqual(args[0],C['CATALOG_NATIVE'][row[0]][1])
                self.assertEqual(e['TryExec'],args[0]);self.assertTrue(e['Icon'].endswith('.png'))
                if shutil.which('desktop-file-validate'):
                    p=Path(td)/('tabletos-'+row[0]+'.desktop');p.write_bytes(C['catalog_entry'](row,'/usr/local/share/tabletos/app-icons/test.png'));subprocess.run(['desktop-file-validate',str(p)],check=True)
        for bad in ('http://example.org','https://user@example.org','https://example.org/a%20b','https://example.org/a\n'):
            with self.assertRaises(ValueError):C['catalog_entry'](('bad','Bad',bad,'Network;'),'/tmp/a.png')
    def test_idempotent_and_preserve_unmanaged(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td)/'share';app,icons=C['catalog_paths'](data);app.mkdir(parents=True)
            foreign=app/'tabletos-google-gmail.desktop';foreign.write_text('[Desktop Entry]\nName=My Gmail\n')
            original=foreign.read_bytes();a=C['catalog_install'](data);self.assertEqual(a['conflicts'],[foreign.name]);self.assertEqual(len(a['installed']),20);self.assertEqual(foreign.read_bytes(),original)
            b=C['catalog_install'](data);self.assertEqual(b['installed'],[]);self.assertEqual(len(b['unchanged']),20)
            for desktop in app.glob('*.desktop'):
                if desktop==foreign:continue
                cfg=configparser.ConfigParser(interpolation=None);cfg.read(desktop);p=Path(cfg['Desktop Entry']['Icon']);self.assertTrue(p.is_file());self.assertEqual(p.parent,icons)
    def test_symlink_and_root_guard(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td)/'share';app,icons=C['catalog_paths'](data);app.mkdir(parents=True)
            target=Path(td)/'unrelated';target.write_text('leave me alone');(app/'tabletos-google-gmail.desktop').symlink_to(target)
            self.assertIn('tabletos-google-gmail.desktop',C['catalog_install'](data)['conflicts']);self.assertEqual(target.read_text(),'leave me alone')
        with self.assertRaises((RuntimeError,OSError)):C['catalog_install_root']('/')
    def test_filter_verified_and_old_schema(self):
        f=C['catalog_filter'];g=f.__globals__
        def fake(args,timeout=5):
            if args[2]=='mobi.phosh.shell':return 1,''
            if args[1]=='list-keys':return 0,'app-filter-mode\n'
            if args[1]=='get':return 0,"@as []" if state[0] else "['adaptive']"
            if args[1]=='set':state[0]=True;return 0,''
        state=[False]
        with patch.dict(g,{'catalog_command':fake}):
            self.assertEqual(f(True),{'schema':'sm.puri.phosh','before':"['adaptive']",'after':'@as []','changed':True,'status':'pass'})
    def test_partial_report_does_not_claim_success(self):
        f=C['catalog_report'];g=f.__globals__;raw='{"visible_desktop_entries":21,"decode_limit":60}\n{"id":"tabletos-google-docs.desktop","status":"pass"}\n{"id":"/private/path","status":"pass"}\n{'
        with patch.dict(g,{'catalog_command':lambda *a,**kw:(-2,raw),'catalog_filter':lambda:{'schema':'mobi.phosh.shell'}}):
            r=f();self.assertFalse(r['scan_complete']);self.assertEqual(r['rows'],[{'id':'tabletos-google-docs.desktop','status':'pass'}]);self.assertNotIn('tabletos-google-docs.desktop',r['catalog_not_seen_in_scan']);self.assertIn('tabletos-google-gmail.desktop',r['catalog_not_seen_in_scan'])
    def test_system_catalog_icon_paths(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'root';local=root/'usr/local/share';local.mkdir(parents=True)
            result=C['catalog_install'](local,'/usr/local/share/tabletos/app-icons');self.assertEqual(len(result['installed']),21)
            for desktop in (local/'applications').glob('*.desktop'):
                cfg=configparser.ConfigParser(interpolation=None);cfg.read(desktop);p=cfg['Desktop Entry']['Icon'];self.assertTrue(p.startswith('/usr/local/share/'));self.assertTrue((root/p.lstrip('/')).is_file());self.assertNotIn(td,p)
    def test_repo_composition(self):
        if not REPO:self.skipTest('Full repository not available in payload-only mode')
        root=HERE.parents[1];S=runpy.run_path(str(HERE/'slim-profile.py'))
        self.assertEqual(S['SHELL_VERSION'],runpy.run_path(str(root/'tools/forky-ota/build-ota.py'))['VERSION'])
        self.assertGreaterEqual(tuple(map(int,S['SHELL_VERSION'].split('.'))),(0,7,21))
        ui=S['ui']((root/'common/tablet-shell/tabletos-update-ui').read_text());compile(ui,'catalog-ui','exec');self.assertIn('TABLETOS_NATIVE_APP_CATALOG_V1',ui);self.assertIn('Przywroc aplikacje Google i ikony Phosh',ui);self.assertIn("sys.argv[1:]==['--repair-app-catalog']",ui)
        support=S['support']((HERE/'runtime/support-ui.py').read_text());compile(support,'catalog-support','exec');self.assertIn("out['app_catalog']=catalog_report()",support)
        self.assertIn('app-catalog.py" --root "$root"',(HERE/'runtime/slim-install.sh').read_text())
        for p in (root/'.github/workflows/build-miix-forky.yml',root/'.github/workflows/build-forky-ota.yml'):self.assertIn('test-app-catalog.py --repository',p.read_text())

if __name__=='__main__':unittest.main(verbosity=2)
