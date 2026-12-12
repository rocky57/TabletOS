#!/usr/bin/env python3
import ast,json,pathlib,subprocess,tempfile,unittest,sys,importlib.util
from unittest.mock import patch
HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parent
LOCAL=(HERE/'reset-profile.py').is_file()

def section(text,begin,end):
    return text[text.index(begin):text.index(end)+len(end)]

if LOCAL:
    profile=(HERE/'reset-profile.py').read_text();recovery=(HERE/'reinstall-block.py').read_text()
    spec=importlib.util.spec_from_file_location('integrate',HERE/'integrate.py');I=importlib.util.module_from_spec(spec);spec.loader.exec_module(I)
    native=I.NATIVE
else:
    profile=section((ROOT/'common/tablet-shell/tabletos-update-ui').read_text(),'# BEGIN TABLETOS_CLEAN_PROFILE_V2','# END TABLETOS_CLEAN_PROFILE_V2')
    recovery=section((ROOT/'common/tablet-shell/tabletos-update').read_text(),'# BEGIN TABLETOS_OTA_RECOVERY_V2','# END TABLETOS_OTA_RECOVERY_V2')
    native=section((ROOT/'common/tablet-shell/tabletos-launcher').read_text(),'# TABLETOS_NATIVE_HOME_V2',"return not performance or (config/'tabletos'/'aurora-autostart').is_file()")
P={};exec(compile(profile,'profile','exec'),P)
N={};exec(compile(native,'native','exec'),N)

def mock_settings(schema='mobi.phosh.shell'):
    state={'schema':schema,'value':"['adaptive']"}
    def settings(action,schema=None,value=None):
        if action=='get':return dict(state)
        assert schema==state['schema'];state['value']=value
    return state,settings

class CleanBaseline(unittest.TestCase):
    def test_native_default_and_optional_aurora(self):
        with tempfile.TemporaryDirectory() as d:
            config=pathlib.Path(d);gate=N['native_home_allowed']
            self.assertFalse(gate(config,True));self.assertTrue(gate(config,False))
            (config/'tabletos').mkdir();(config/'tabletos/aurora-autostart').touch()
            self.assertTrue(gate(config,True));(config/'tabletos/no-autostart').touch()
            self.assertFalse(gate(config,True));self.assertFalse(gate(config,False))
    def test_backup_restore_preserves_unrelated_files(self):
        for schema in P['RESET_SCHEMAS']:
            with tempfile.TemporaryDirectory() as d:
                config=pathlib.Path(d);state,settings=mock_settings(schema)
                original={x:'old '+x for x in P['RESET_FILES']}
                protected={'tabletos/device-mode':'laptop','tabletos/smart-wake.json':'{}','Thunar/uca.xml':'saved','google-chrome/Preferences':'browser','dconf/user':'secret'}
                for name,value in {**original,**protected}.items():
                    p=config/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(value)
                self.assertEqual(set(P['reset_candidates'](config)),set(original))
                b,n,changed=P['reset_profile'](config,settings);self.assertEqual(n,len(original));self.assertTrue(changed)
                self.assertEqual(state['value'],'[]');self.assertEqual(b.stat().st_mode & 0o777,0o700)
                for name,value in original.items():self.assertFalse((config/name).exists());self.assertEqual((b/name).read_text(),value)
                for name,value in protected.items():self.assertEqual((config/name).read_text(),value)
                self.assertEqual(P['reset_restore'](config,b,settings),len(original));self.assertEqual(state['value'],"['adaptive']")
                for name,value in original.items():self.assertEqual((config/name).read_text(),value)
                with self.assertRaises(ValueError):P['reset_restore'](config,b,settings)
    def test_conflict_symlink_and_incomplete_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            c=pathlib.Path(d);(c/'tabletos').mkdir();p=c/'tabletos/modern-theme';p.write_text('old')
            state,settings=mock_settings();b,_,_=P['reset_profile'](c,settings)
            p.write_text('new')
            with self.assertRaises(ValueError):P['reset_restore'](c,b,settings)
            self.assertEqual(p.read_text(),'new');self.assertEqual((b/'tabletos/modern-theme').read_text(),'old')
            p.unlink();(b/'manifest.json').write_text(json.dumps({'schema':1,'files':['../escape'],'filter':None}))
            with self.assertRaises(ValueError):P['reset_restore'](c,b,settings)
            p.symlink_to(b/'tabletos/modern-theme')
            with self.assertRaises(ValueError):P['reset_profile'](c,settings)
    def test_filter_failure_rolls_back(self):
        with tempfile.TemporaryDirectory() as d:
            c=pathlib.Path(d);(c/'tabletos').mkdir();p=c/'tabletos/modern-theme';p.write_text('old')
            state,settings=mock_settings()
            def fail(action,schema=None,value=None):
                if action=='set' and value=='[]':raise RuntimeError('test failure')
                return settings(action,schema,value)
            with self.assertRaises(RuntimeError):P['reset_profile'](c,fail)
            self.assertEqual(p.read_text(),'old');self.assertEqual(state['value'],"['adaptive']")
    def test_recovery_exact_channel_and_plan(self):
        import re
        for tag,installed in [('ota-performance-v','0.6.27'),('ota-forky-v','0.7.15')]:
            def verify_plan(plan,allowed):
                if 'Remv' in plan:raise RuntimeError('remove')
                matches=re.findall(r'Inst (\S+) \[([^]]+)\] \(([^ )]+)',plan)
                if any(allowed.get(n)!=v for n,o,v in matches):raise RuntimeError('unexpected package')
                return matches
            def choose_release(data,previous,performance=False):
                r=data[0];return {'version':r['tag_name'][len(tag):],'tag':r['tag_name'],'performance':performance}
            ns={'json':json,'version':lambda v:tuple(map(int,v.split('.'))),'performance_image':lambda:True,'PERFORMANCE_TAG':tag,'API':'https://example.invalid','PKG':'tabletos-shell','verify_plan':verify_plan,'choose_release':choose_release,'fetch':lambda url,limit:json.dumps({'tag_name':tag+installed})}
            exec(compile(recovery,'recovery','exec'),ns)
            self.assertEqual(ns['recovery_release'](installed)['version'],installed)
            ns['fetch']=lambda url,limit:json.dumps({'tag_name':'wrong'})
            with self.assertRaises(ValueError):ns['recovery_release'](installed)
            for ver in ('0.5.0','0.6.1','0.7.1'):
                with self.assertRaises(RuntimeError):ns['recovery_release'](ver)
            good=f'Inst tabletos-shell [{installed}] ({installed} local-deb [all])'
            self.assertEqual(len(ns['recovery_plan'](good,installed)),1)
            for bad in ('',good+'\nRemv phosh [0.59]',good+'\nInst phosh [1] (2 Debian)',good.replace('['+installed+']','[0.6.1]'),good+'\n'+good):
                with self.assertRaises(RuntimeError):ns['recovery_plan'](bad,installed)
    @unittest.skipIf(LOCAL,'Repository composition runs in Termux/CI')
    def test_exact_repository_composition(self):
        def load(name,path):
            spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
        perf=ROOT/'devices/lenovo-miix-300-10iby/performance';shell=ROOT/'common/tablet-shell'
        prep=load('prep_clean',perf/'prepare-ci.py');src=prep.modern_launcher((shell/'tabletos-launcher').read_text())
        overlay=load('reliability_clean',ROOT/'tools/forky/reliability.py');forky=overlay.launcher_overlay(src)
        for text in (src,forky):
            compile(text,'launcher','exec');self.assertIn('# TABLETOS_NATIVE_HOME_V2',text);self.assertIn('modern_tube_dialog(None)',text)
        update=(shell/'tabletos-update').read_text();compile(update,'updater','exec');self.assertIn('recovery_plan(apt_simulate(args),installed)',update)
        self.assertIn('Dpkg::Options::=--force-confmiss',update)
        # Test the real selectors, not just the portable mock. Forky uses the
        # existing native overlay and the exact installed release tag.
        sys.path.insert(0,str(ROOT/'tools/forky-ota'))
        fo=load('forky_overlay_clean',ROOT/'tools/forky-ota/overlay.py')
        ft=load('forky_ota_test_clean',ROOT/'tools/forky-ota/test-ota.py')
        for source,v in ((update,'0.6.27'),(fo.updater_overlay(ft.base_source()[0]),'0.7.15')):
            ns={'__name__':'clean_test'};exec(compile(source,'real-updater','exec'),ns)
            ns['performance_image']=lambda:True
            tag=ns['PERFORMANCE_TAG']+v
            assets=[{'name':name,'state':'uploaded','size':128,'browser_download_url':ns['asset_url'](tag,name)} for name in (f'TabletOS-Shell_{v}_all.deb','SHA256SUMS')]
            item={'tag_name':tag,'draft':False,'assets':assets}
            ns['fetch']=lambda url,limit:json.dumps(item)
            self.assertEqual(ns['recovery_release'](v)['tag'],tag)
            item['draft']=True
            with self.assertRaises(RuntimeError):ns['recovery_release'](v)
            item['draft']=False;assets[0]['browser_download_url']='https://example.invalid/bad.deb'
            with self.assertRaises(RuntimeError):ns['recovery_release'](v)
            good=f'Inst tabletos-shell [{v}] ({v} local-deb [all])'
            self.assertEqual(len(ns['recovery_plan'](good,v)),1)
            with self.assertRaises(RuntimeError):ns['recovery_plan'](good+'\nRemv phosh [0.59]',v)
        ui=(shell/'tabletos-update-ui').read_text();compile(ui,'ui','exec')
        self.assertIn('reset_profile(reset_config())',ui);self.assertIn("terminal('reinstall-shell')",ui)
        self.assertIn('reinstall-shell) sudo',(shell/'tabletos-update-terminal').read_text())
        self.assertIn('Exec=tabletos-launcher --aurora-tube',(ROOT/'common/system/apps/tabletos-youtube.desktop').read_text())
        for file in ('build-ota.yml','build-forky-ota.yml'):
            self.assertIn('python3 tests/test-clean-baseline.py',(ROOT/'.github/workflows'/file).read_text())
        probe=(perf/'gui-probe.sh').read_text();self.assertIn('Native Phosh home verified:',probe);self.assertIn('tabletos-modern-ready',probe)
        subprocess.run(['bash','-n',str(perf/'gui-probe.sh')],check=True)
if __name__=='__main__':unittest.main(verbosity=2)
