#!/usr/bin/env python3
"""Portable LocalSend OTA tests; no root, network, chroot or real APT."""
import ast
import hashlib
import importlib.util
import subprocess
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

ROOT=Path(__file__).resolve().parents[1]
SHELL=ROOT/'common/tablet-shell'

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

G=load('localsend_ota_generator',ROOT/'tools/localsend-ota.py')
HELPER=(ROOT/'common/system/install-localsend.py').read_text()
L=types.ModuleType('localsend_live_test')
exec(compile(G.render_live(HELPER),'generated live installer','exec'),L.__dict__)
GOOD='Inst libayatana-appindicator3-1 (0.5.94-1 Debian [amd64])\nInst localsend (1.19.0 local-deb [amd64])\nConf localsend (1.19.0 local-deb [amd64])\n'

class LocalSendOTA(unittest.TestCase):
    def test_shared_vendor_assets(self):
        H=load('shared_helper',ROOT/'common/system/install-localsend.py')
        for arch in ('amd64','arm64'):
            self.assertEqual(L.asset(arch),H.asset(arch))
        self.assertEqual(L.VERSION,'1.19.0')

    def test_supported_images(self):
        for suite,image,marker in (('trixie','0.6.6',''),('trixie','0.6.6','trixie'),('forky','0.7.0','forky')):
            self.assertEqual(L.validate_live_identity('0.4.0','debian',suite,image,marker,'amd64'),(suite,'amd64'))
        for args in (('0.5.3','debian','trixie','0.6.6','','amd64'),('0.4.0','ubuntu','trixie','0.6.6','','amd64'),('0.4.0','debian','forky','0.7.0','','amd64'),('0.4.0','debian','trixie','0.7.0','forky','amd64'),('0.4.0','debian','forky','0.7.0','forky','i386')):
            with self.assertRaises(ValueError):L.validate_live_identity(*args)

    def test_live_plan_safety(self):
        self.assertEqual(len(L.live_plan(GOOD,'1.19.0')),2)
        for plan in (GOOD+'Remv phosh [0.59]\n',GOOD+'Purg phoc [0.59]\n',GOOD+'Inst libgtk-3-0t64 [3.24] (3.25 Debian [amd64])\n',GOOD+'Inst linux-image-new (7.0 Debian [amd64])\n',GOOD+'Conf linux-image-new (7.0 Debian [amd64])\n',GOOD+'Inst phosh (0.59 Debian [amd64])\n',GOOD+GOOD,GOOD.replace('1.19.0','1.19.1'),''):
            with self.assertRaises(ValueError):L.live_plan(plan,'1.19.0')

    def test_existing_install_preserved(self):
        with patch.object(L,'live_context',return_value=('forky','amd64')),patch.object(L,'live_installed',return_value='1.20.0'),patch.object(L,'run') as cmd,patch.object(L,'download') as get:
            L.live_install(Mock());cmd.assert_not_called();get.assert_not_called()

    def exercise(self,mode,suite):
        calls=[]; simulations=[]; approve=Mock()
        original_temp=tempfile.TemporaryDirectory
        with original_temp() as temp:
            def run(args,capture=False):
                args=list(map(str,args));calls.append(args)
                if args==['/usr/bin/dpkg','--audit']:return ''
                if args[0]=='/usr/bin/dpkg-deb':return {'Package':'localsend','Architecture':'amd64','Version':'1.19.0'}[args[-1]]
                if args[:2]==['/usr/bin/apt-get','-s']:
                    simulations.append(args)
                    self.assertIn('--no-remove',args)
                    if mode=='bad':return GOOD+'Remv phosh [0.59]\n'
                    if mode=='changed' and len(simulations)==2:return GOOD+'Inst libextra (1 Debian [amd64])\n'
                    return GOOD
                if args[:2]==['/usr/bin/apt-get','-y']:
                    self.assertIn('--no-remove',args);return None
                if args[:2]==['/usr/bin/dpkg-query','-L']:return '/opt/localsend_app/localsend_app\n/usr/share/applications/localsend.desktop\n'
                if args[0]=='/usr/bin/ldd':return 'libc.so.6 => /lib/libc.so.6\n'
                if args[0] in ('/usr/bin/apt-get','/usr/bin/test'):return None
                self.fail('unexpected command '+repr(args))
            def download(arch,dest):
                self.assertEqual(arch,'amd64');dest.write_bytes(b'fixture')
            if mode=='cancelled':approve.side_effect=ValueError('cancelled')
            with patch.object(L,'live_context',return_value=(suite,'amd64')),patch.object(L,'live_installed',side_effect=[None,'1.19.0']),patch.object(L,'run',side_effect=run),patch.object(L,'download',side_effect=download),patch.object(L.tempfile,'TemporaryDirectory',side_effect=lambda **kw:original_temp(prefix=kw['prefix'],dir=temp)),patch.object(Path,'is_file',return_value=True):
                if mode=='ok':L.live_install(approve)
                else:
                    with self.assertRaises(ValueError):L.live_install(approve)
            self.assertEqual(sum(c[:2]==['/usr/bin/apt-get','-y'] for c in calls),int(mode=='ok'))
            self.assertEqual(len(simulations),2 if mode in ('ok','changed') else 1)
            self.assertEqual(approve.call_count,0 if mode=='bad' else 1)
            self.assertEqual(list(Path(temp).iterdir()),[])
            self.assertFalse(any('trixie-backports' in ' '.join(c) for c in calls))

    def test_confirmed_install_both_suites(self):
        for suite in ('trixie','forky'):self.exercise('ok',suite)

    def test_plan_reject_and_recheck(self):
        for mode in ('bad','changed','cancelled'):self.exercise(mode,'forky')

    def test_actual_source_wiring(self):
        updater=G.render_updater((SHELL/'tabletos-update').read_text(),HELPER)
        ui=G.render_ui((SHELL/'tabletos-update-ui').read_text())
        terminal=G.render_terminal((SHELL/'tabletos-update-terminal').read_text())
        t=ast.parse(updater)
        self.assertEqual(sum(isinstance(n,ast.FunctionDef) and n.name=='localsend_install' for n in t.body),1)
        self.assertIn("elif args.action == 'localsend-install': localsend_install()",updater)
        self.assertIn("(localsend,'localsend-install')",ui)
        self.assertIn('brave,localsend):',ui)
        self.assertIn('|localsend-install)',terminal)
        subprocess.run(['sh','-n'],input=terminal,text=True,check=True)
        for arch in ('amd64','arm64'):self.assertIn(L.asset(arch)[2],updater)
        # Rendering twice must stop, rather than duplicate the privileged action.
        with self.assertRaises(ValueError):G.render_updater(updater,HELPER)

    def test_ota_version_and_release_gates(self):
        build=(ROOT/'tools/build-aurora-ota.py').read_text()
        flow=(ROOT/'.github/workflows/build-ota.yml').read_text()
        import ast,re
        versions=[n.value.value for n in ast.parse(build).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='PERFORMANCE' for t in n.targets) and isinstance(n.value,ast.Constant)]
        self.assertEqual(len(versions),1)
        v=versions[0];self.assertRegex(v,r'^0\.6\.[0-9]+$');self.assertGreaterEqual(tuple(map(int,v.split('.'))),(0,6,27))
        self.assertIn('localsend.prepare(stage)',build)
        self.assertIn('Install-LocalSend-TabletOS.py',build)
        self.assertIn(f'publish performance {v} ota-performance-v{v}',flow)
        self.assertIn("- 'common/system/install-localsend.py'",flow)
        self.assertLess(flow.index('tests/test-localsend-ota.py\n'),flow.index('gh release create'))
        self.assertIn('--draft --prerelease --latest=false',flow)
        self.assertIn('"$folder/Install-LocalSend-TabletOS.py"',flow)

if __name__=='__main__':unittest.main(verbosity=2)
