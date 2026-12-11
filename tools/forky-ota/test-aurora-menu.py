#!/usr/bin/env python3
"""Portable menu and independent package validation; real GTK checks in CI."""
import ast
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FIXTURE='--fixture' in sys.argv
if FIXTURE:sys.argv.remove('--fixture')

def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
M=load('aurora_menu',HERE/'aurora-menu.py' if FIXTURE else ROOT/'tools/forky/aurora-menu.py')

# Exact source anchors from the real launcher; no claim that this is a full GTK fixture.
LAUNCHER='''MODERN_APPS = (('netflix','Netflix'),)
def modern_app_list(window):
    d = Gtk.Dialog(title='Zainstalowane aplikacje', transient_for=window, flags=0)
    d.set_default_size(620, 480); d.add_button('Zamknij', Gtk.ResponseType.CLOSE)
    scroll.add(box); d.get_content_area().pack_start(scroll,True,True,6)
    d.modern_edge = modern_install_edge_drag(d, lambda action:modern_dialog_navigation(d,action))

def modern_smoke(window):
    try:
        assert isinstance(window.modern_edge,Gtk.GestureDrag)
    finally:pass
'''
TERMINAL='''#!/bin/sh
case "${1:-}" in
  apply|debian|audio|tube-deps|wifi-repair|wifi-status|gesture-deps|brave-install|wifi-driver|sd-expand|cache-clean) sudo /usr/bin/tabletos-update "$1"; result=$?;;
  *) exit 2;;
esac
'''

def updater_fixture():
    text=(HERE/'fixture-updater.py').read_text()
    O=load('forky_ota_overlay',HERE/'overlay.py')
    text=O.updater_overlay(text)
    # Add the exact main() action anchors (the earlier fixture is abbreviated).
    text=text[:text.index('def main():\n')]+'''def main():
    parser.add_argument('action', choices=['check', 'apply', 'debian', 'boot-status', 'audio', 'tube-deps', 'wifi-repair', 'wifi-status', 'gesture-deps', 'brave-install', 'wifi-driver', 'sd-expand', 'sd-expand-auto', 'cache-clean'])
    if True:
        if args.action == 'wifi-driver': wifi_driver_apply()
'''
    return M.updater_overlay(text)


def functions(source,names,ns):
    tree=ast.parse(source)
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes}==set(names)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'<actual-functions>','exec'),ns)
    return ns


class AuroraMenu(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if FIXTURE:
            cls.original=LAUNCHER;cls.launcher=M.launcher_overlay(LAUNCHER);cls.updater=updater_fixture();cls.terminal=TERMINAL
        else:
            cls.original=(ROOT/'devices/lenovo-miix-300-10iby/performance/modern-ui.py').read_text()
            R=load('reliability',ROOT/'tools/forky/reliability.py');cls.launcher=R.launcher_overlay(cls.original)
            cls.terminal=(ROOT/'common/tablet-shell/tabletos-update-terminal').read_text()
            F=load('prepare_forky',ROOT/'tools/forky/prepare-forky.py')
            O=load('forky_ota_overlay',ROOT/'tools/forky-ota/overlay.py')
            base=F.updater_runtime_overlay((ROOT/'common/tablet-shell/tabletos-update').read_text())
            base=base.replace("PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.6.6'","PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.7.1'")
            base=base.replace('def latest(installed):\n',"def latest(installed):\n    # Forky has its own image channel. Stable shell OTA is intentionally disabled.\n    if Path('/usr/share/tabletos/distribution-suite').read_text().strip() == 'forky':\n        raise RuntimeError('Forky Edition: aktualizacje obrazu sa oddzielne od OTA Stable. Uzyj wydania miix-forky.')\n",1)
            cls.updater=M.updater_overlay(O.updater_overlay(base))
        cls.api={'__name__':'aurora_menu_test'};exec(compile(cls.updater,'test-updater','exec'),cls.api)

    def test_collection_and_no_new_home_tiles(self):
        ns=functions(self.launcher,{'modern_aurora_entries'},{});entries=ns['modern_aurora_entries']
        self.assertEqual(len(entries(False)),6);self.assertEqual(len(entries(True)),6)
        self.assertEqual(entries(False)[0][0],'kids-install');self.assertEqual(entries(True)[0][0],'kids')
        self.assertEqual(entries(False)[1:],entries(True)[1:])
        self.assertEqual({e[0] for e in entries(True)},{'kids','tube','performance','diagnostics','support','update'})
        def assignment(src,key):
            nodes=[n for n in ast.parse(src).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==key for t in n.targets)]
            return [ast.dump(n) for n in nodes]
        for k in ('MODERN_APPS','MODERN_DOCK'):
            self.assertEqual(assignment(self.original,k),assignment(self.launcher,k))
        self.assertIn("notebook.append_page(modern_aurora_page(open_aurora),Gtk.Label(label='Aurora'))",self.launcher)
        self.assertIn("Gtk.Label(label='Wszystkie aplikacje')",self.launcher)
        self.assertIn('notebook.set_current_page(0)',self.launcher)

    def test_dispatch_is_fixed_and_unprivileged(self):
        calls=[];errors=[];ready=[True];which=[True]
        ns={'modern_kids_ready':lambda:ready[0], 'shutil':types.SimpleNamespace(which=lambda n:which[0]),
            'Path':lambda p:types.SimpleNamespace(is_file=lambda:True),
            'subprocess':types.SimpleNamespace(Popen=lambda args:calls.append(args)),
            'modern_launch':lambda w,a:calls.append(['app',a]),'modern_error':lambda w,e:errors.append(e)}
        launch=functions(self.launcher,{'modern_aurora_launch'},ns)['modern_aurora_launch']
        launch(None,'kids');self.assertEqual(calls[-1],['/usr/bin/tabletos-kids'])
        ready[0]=False;launch(None,'kids');self.assertEqual(calls[-1],['kgx','-e','/usr/bin/tabletos-update-terminal kids-install'])
        launch(None,'tube');self.assertEqual(calls[-1],['app','youtube'])
        launch(None,'support');self.assertEqual(calls[-1],['/usr/local/bin/tabletos-support'])
        before=len(calls);launch(None,'arbitrary; command');self.assertEqual(len(calls),before)
        which[0]=False;launch(None,'kids-install');self.assertEqual(len(calls),before);self.assertTrue(errors)

    def test_overlay_strict_and_idempotent(self):
        self.assertEqual(M.launcher_overlay(self.launcher),self.launcher)
        self.assertEqual(M.updater_overlay(self.updater),self.updater)
        with self.assertRaises(ValueError):M.launcher_overlay('missing anchors')
        with self.assertRaises(ValueError):M.updater_overlay('def main():\n    pass\n')
        term=M.terminal_overlay(self.terminal)
        import re
        arms=re.findall(r'(?m)^\s*([a-z0-9|-]+)\)\s+sudo /usr/bin/tabletos-update',term)
        self.assertEqual(len(arms),1)
        self.assertEqual(arms[0].split('|').count('kids-install'),1)
        self.assertEqual(M.terminal_overlay(term),term)
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'terminal';p.write_text(term);subprocess.run(['sh','-n',str(p)],check=True)

    def test_package_contract(self):
        api=self.api
        self.assertEqual(api['KIDS_TAG'],'ota-forky-v0.7.9')
        self.assertEqual(api['KIDS_NAME'],'tabletos-kids_2.0.0_all.deb')
        self.assertEqual(len(api['KIDS_PATHS']),4)
        self.assertFalse(api['KIDS_PATHS'] & (api['ALLOWED']|api['FORKY_EXTRA']))
        self.assertIn("elif args.action == 'wifi-driver'",self.updater)
        self.assertIn("if args.action == 'kids-install': kids_install()",self.updater)

    def test_reject_incompatible_image(self):
        f=functions(self.updater,{'kids_install'},{'performance_image':lambda:False})['kids_install']
        with self.assertRaisesRegex(RuntimeError,'Forky'):f()

    def test_install_rejects_bad_checksum_before_validation_or_apt(self):
        with tempfile.TemporaryDirectory() as td:
            calls=[]
            def fetch(url,limit,dest=None):
                calls.append(url)
                if dest is None:return b'expected digest'
                dest.write_bytes(b'wrong bytes');return 11,'wrong'
            ns={'performance_image':lambda:True,'kids_installed_version':lambda:None,'dpkg_ready':lambda:None,
                'Path':Path,'tempfile':tempfile,'STAGING_DIR':td,'KIDS_NAME':self.api['KIDS_NAME'],
                'KIDS_TAG':self.api['KIDS_TAG'],'KIDS_VERSION':self.api['KIDS_VERSION'],'KIDS_MAX':self.api['KIDS_MAX'],
                'fetch':fetch,'asset_url':self.api['asset_url'],'checksum':lambda raw,n:'expected',
                'validate_kids_deb':lambda p:self.fail('Must not validate corrupt data'),'command':lambda a:self.fail('Must not install')}
            f=functions(self.updater,{'kids_install'},ns)['kids_install']
            with self.assertRaisesRegex(ValueError,'SHA256'):f()
            self.assertEqual(len(calls),2);self.assertTrue(all('ota-forky-v0.7.9/' in c for c in calls))
            self.assertEqual(list(Path(td).iterdir()),[])

    @unittest.skipUnless(Path('/usr/bin/dpkg-deb').is_file(),'Linux dpkg-deb test; runs in CI')
    def test_real_deb_allowlist(self):
        api=self.api
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);stage=root/'pkg';control=stage/'DEBIAN';control.mkdir(parents=True)
            for path in api['KIDS_PATHS']:
                p=stage/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('fixture\n');p.chmod(0o755 if path=='usr/bin/tabletos-kids' else 0o644)
            def build(package='tabletos-kids',version='2.0.0',depends='chromium',extra=False,script=False):
                (control/'control').write_text(f'Package: {package}\nVersion: {version}\nArchitecture: all\nDepends: {depends}\nMaintainer: Test <test@example.org>\nDescription: test\n')
                p=stage/'usr/bin/unexpected';s=control/'postinst'
                for f,flag in ((p,extra),(s,script)):
                    if flag:f.write_text('#!/bin/sh\nexit 0\n');f.chmod(0o755)
                    else:f.unlink(missing_ok=True)
                deb=root/'test.deb';deb.unlink(missing_ok=True)
                subprocess.run(['/usr/bin/dpkg-deb','--root-owner-group','--build',str(stage),str(deb)],check=True,stdout=subprocess.DEVNULL)
                return deb
            validate=api['validate_kids_deb'];validate(build())
            for opts in ({'package':'tabletos-shell'},{'version':'0.2.0'},{'depends':'chromium, curl'},{'extra':True},{'script':True}):
                with self.subTest(opts=opts),self.assertRaises(ValueError):validate(build(**opts))
            (stage/'usr/share/tabletos-kids/index.html').unlink()
            with self.assertRaises(ValueError):validate(build())

if __name__=='__main__':unittest.main(verbosity=2)
