#!/usr/bin/env python3
import ast,os,re,runpy,subprocess,tempfile,types,unittest,xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
SHELL=ROOT/'common/tablet-shell'

def functions(source,names,ns):
    nodes=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name in names]
    assert {n.name for n in nodes}==set(names)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),'<actual-source>','exec'),ns)
    return ns

class Touch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api=runpy.run_path(str(SHELL/'tabletos-update'))
        cls.ui=functions((SHELL/'tabletos-update-ui').read_text(),{'localsend_paths','localsend_binary','share_localsend','configure_thunar_share'},{'Path':Path,'subprocess':subprocess})

    def test_exact_package_transaction(self):
        api=self.api;v='4.20.2-1+deb13u1';target=api['thunar_touch_version'](v)
        self.assertEqual(target,v+'+tabletos1')
        for current in (v,v+'+b1',target):self.assertTrue(api['thunar_touch_compatible'](current,v,v))
        self.assertFalse(api['thunar_touch_compatible']('4.20.10-1',v,v))
        self.assertFalse(api['thunar_touch_compatible'](v,'4.20.10-1',v))
        good=f'Inst thunar [{v}] ({target} local [amd64])\n'
        self.assertEqual(len(api['thunar_touch_plan'](good,target)),1)
        for bad in ('',good+'Remv phosh [0.59]\n',good+'Inst libfoo (1 Debian [amd64])\n',f'Inst thunar ({target} local [amd64])\n'):
            with self.assertRaises(RuntimeError):api['thunar_touch_plan'](bad,target)
        for bad in ('../../x','4.20.2+tabletos1','x','4 20'):
            with self.assertRaises(ValueError):api['thunar_touch_version'](bad)

    def test_share_repair_existing_and_idempotence(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'XDG_CONFIG_HOME':td+'/config','XDG_DATA_HOME':td+'/data'}),patch.object(os,'geteuid',return_value=1000),patch.dict(self.ui,{'localsend_binary':lambda:Path('/opt/localsend_app/localsend_app')}):
            c=Path(td)/'config/Thunar/uca.xml';c.parent.mkdir(parents=True)
            c.write_text('<actions><!--keep--><action><name>Existing</name></action><action><unique-id>tabletos-localsend-share-v1</unique-id><command>old %F</command></action></actions>')
            self.ui['configure_thunar_share']();first=c.read_bytes();self.ui['configure_thunar_share']()
            self.assertEqual(c.read_bytes(),first);self.assertIn(b'<!--keep-->',first)
            actions=ET.parse(c).getroot().findall('action');self.assertEqual(len(actions),2)
            self.assertEqual(actions[0].findtext('name'),'Existing')
            self.assertEqual(actions[1].findtext('command'),'/usr/bin/tabletos-update-ui --share-localsend %F')
            self.assertEqual(len(list(c.parent.glob('uca.xml.tabletos-backup-*'))),1)
            send=Path(td)/'data/Thunar/sendto/tabletos-localsend.desktop'
            self.assertIn('Exec=/usr/bin/tabletos-update-ui --share-localsend %F',send.read_text())

    def test_native_paths_and_launch(self):
        with tempfile.TemporaryDirectory() as td:
            f=Path(td)/"photo 1' test.png";f.touch();d=Path(td)/'folder';d.mkdir()
            self.assertEqual(self.ui['localsend_paths']([str(f),f.as_uri(),str(d)]),[str(f),str(d)])
            for bad in ('file://remote/tmp/file','https://example.com/file','../file','/nonexistent/tabletos'):
                with self.assertRaises(ValueError):self.ui['localsend_paths']([bad])
            calls=[]
            def launch(argv,**kw):calls.append((argv,kw));return types.SimpleNamespace(wait=lambda timeout:0)
            exe=Path('/opt/localsend_app/localsend_app')
            with patch.dict(os.environ,{'XDG_STATE_HOME':td}),patch.object(os,'geteuid',return_value=1000),patch.dict(self.ui,{'localsend_binary':lambda:exe}),patch.object(subprocess,'Popen',side_effect=launch):
                self.ui['share_localsend']([f.as_uri(),str(d)])
            self.assertEqual(calls[0][0],[str(exe),str(f),str(d)]);self.assertEqual(calls[0][1]['cwd'],str(exe.parent));self.assertNotIn('shell',calls[0][1])

    def test_geometry_and_wiring(self):
        p=ROOT/'devices/lenovo-miix-300-10iby/performance/modern-ui.py'
        n=functions(p.read_text(),{'modern_bottom_zone','modern_system_swipe'}, {})
        self.assertEqual(n['modern_bottom_zone'](1280,800)[1:],(22,True))
        self.assertEqual(n['modern_bottom_zone'](800,1280),(290,22,False))
        self.assertTrue(n['modern_system_swipe']('menu',0,-28,True));self.assertFalse(n['modern_system_swipe']('menu',0,-27,True))
        terminal=(SHELL/'tabletos-update-terminal').read_text()
        arm=re.search(r'(?m)^\s*([a-z0-9|-]+)\)\s+sudo /usr/bin/tabletos-update',terminal)[1].split('|')
        for action in ('thunar-touch-install','thunar-touch-rollback','kids-install','time-settings'):
            self.assertEqual(arm.count(action),1)
            self.assertIn(repr(action),(SHELL/'tabletos-update').read_text())
        ui=(SHELL/'tabletos-update-ui').read_text()
        for action in ('thunar-touch-install','thunar-touch-rollback','--share-localsend'):self.assertIn(action,ui)

if __name__=='__main__':unittest.main(verbosity=2)
