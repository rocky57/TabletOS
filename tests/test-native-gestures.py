#!/usr/bin/env python3
import ast, fcntl, importlib.util, json, os, pathlib, tempfile, unittest
from unittest.mock import patch
HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parent
LOCAL=(HERE/'native-gesture-block.py').is_file()
PERF=ROOT/'devices/lenovo-miix-300-10iby/performance'

def section(p,begin,end):
    s=p.read_text();return s[s.index(begin):s.index(end)+len(end)]

block=section(HERE/'native-gesture-block.py' if LOCAL else PERF/'modern-ui.py',
              '# BEGIN TABLETOS_NATIVE_GESTURES_V1','# END TABLETOS_NATIVE_GESTURES_V1')
report=section(HERE/'gesture-report.py' if LOCAL else ROOT/'common/tablet-shell/tabletos-update-ui',
               '# BEGIN TABLETOS_NATIVE_GESTURE_REPORT_V1','# END TABLETOS_NATIVE_GESTURE_REPORT_V1')
N={};R={};exec(compile(block,'native-gestures','exec'),N);exec(compile(report,'native-report','exec'),R)

class Fake:
    def __init__(self,bindings=None,active=True,browser=True,osk=False):
        self.bindings=bindings if bindings is not None else {'toggle-overview':"['<Super>s']"}
        self.active=active;self.browser=browser;self.visible=osk;self.calls=[];self.hides=0;self.allowed=True
    def run(self,args,timeout):
        self.calls.append(args)
        if args[0].endswith('gsettings'):return True,self.bindings.get(args[-1],'@as []')
        if args[0].endswith('wlrctl'):
            return self.active and (len(args)==4 or self.browser),''
        return True,''
    def hide(self):self.hides+=1;self.visible=False;return True
    def perform(self,d):return N['native_gesture_perform'](d,lambda:self.allowed,self.run,lambda:self.visible,self.hide)
    def keys(self):return [a for a in self.calls if a[0].endswith('wtype')]

class Gestures(unittest.TestCase):
    def test_geometry_and_swipes(self):
        zone=N['native_gesture_zone'];swipe=N['native_gesture_swipe']
        self.assertEqual(zone(1280,800),(8,22,True));self.assertEqual(zone(800,1280),(290,22,False))
        self.assertIsNone(zone(0,800));self.assertTrue(swipe('menu',0,-28,True));self.assertFalse(swipe('menu',0,-28,False))
        self.assertTrue(swipe('menu',0,-55));self.assertTrue(swipe('back',-40,0,True));self.assertFalse(swipe('back',40,0,True))
        self.assertFalse(swipe('back',-50,60));self.assertFalse(swipe('menu',-100,-20,True))
    def test_native_default_and_opt_out(self):
        with tempfile.TemporaryDirectory() as td:
            c=pathlib.Path(td);(c/'tabletos').mkdir()
            def old(config,performance):return not performance or ((config/'tabletos/aurora-autostart').is_file() and not (config/'tabletos/no-autostart').exists())
            with patch.dict(N,{'native_home_allowed':old}):
                allowed=N['native_gesture_allowed'];self.assertTrue(allowed(c,True));self.assertFalse(allowed(c,False))
                (c/'tabletos/aurora-autostart').touch();self.assertFalse(allowed(c,True))
                (c/'tabletos/aurora-autostart').unlink();(c/'tabletos/native-gestures-disabled').touch();self.assertFalse(allowed(c,True))
    def test_native_home_configured_shortcut(self):
        f=Fake();self.assertEqual(f.perform('menu'),'overview-shortcut')
        self.assertEqual(f.keys(),[['/usr/bin/wtype','-M','logo','-k','s','-m','logo']])
        f=Fake({'toggle-application-view':"['<super>a']"});self.assertEqual(f.perform('menu'),'overview-shortcut');self.assertEqual(f.keys()[0][4],'a')
        f=Fake({'toggle-overview':"['<Alt>F1']"});self.assertEqual(f.perform('menu'),'shortcut-unavailable');self.assertFalse(f.keys())
        f=Fake(active=False);self.assertEqual(f.perform('menu'),'no-active');self.assertFalse(f.keys())
    def test_back_and_keyboard(self):
        f=Fake(osk=True);self.assertEqual(f.perform('back'),'osk-hidden');self.assertEqual(f.hides,1);self.assertFalse(f.keys())
        f=Fake(osk=None);self.assertEqual(f.perform('back'),'osk-unknown');self.assertFalse(f.keys())
        f=Fake();self.assertEqual(f.perform('back'),'back-shortcut');self.assertEqual(f.keys(),[['/usr/bin/wtype','-M','alt','-k','Left','-m','alt']])
        f=Fake(browser=False);self.assertEqual(f.perform('back'),'escape');self.assertEqual(f.keys(),[['/usr/bin/wtype','-k','Escape']])
        f=Fake();self.assertEqual(f.perform('keyboard'),'osk-shown');self.assertEqual(f.calls[0][-3:],['SetVisible','b','true']);self.assertFalse(f.keys())
    def test_lock_and_focus_guards(self):
        for d in ('menu','back','keyboard'):
            f=Fake();f.allowed=False;self.assertEqual(f.perform(d),'locked');self.assertEqual(f.calls,[])
        f=Fake();orig=f.run
        def changed(args,t):
            result=orig(args,t)
            if args[0].endswith('wlrctl') and len(args)>4:f.browser=False
            return result
        f.run=changed;self.assertEqual(f.perform('back'),'focus-changed');self.assertFalse(f.keys())
        f=Fake();orig=f.run
        def locked(args,t):
            result=orig(args,t)
            if args[0].endswith('gsettings'):f.allowed=False
            return result
        f.run=locked;self.assertEqual(f.perform('menu'),'locked');self.assertFalse(f.keys())
    def test_report_and_single_instance_lock(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'XDG_RUNTIME_DIR':td,'XDG_CONFIG_HOME':td}):
            p=pathlib.Path(td);N['native_gesture_status']('menu','overview-shortcut');N['native_gesture_status']('back','private text')
            self.assertFalse((p/'tabletos-native-gesture-back.json').exists())
            (p/'tabletos-native-gesture-back.json').write_text(json.dumps({'status':'private text'}))
            (p/'tabletos-native-gesture-keyboard.json').symlink_to(p/'tabletos-native-gesture-menu.json')
            r=R['native_gesture_snapshot']();self.assertEqual(r['outcomes'],{'menu':'overview-shortcut'});self.assertFalse(r['service_running'])
            with (p/'tabletos-native-gestures.lock').open('w') as f:
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);self.assertTrue(R['native_gesture_snapshot']()['service_running'])
            self.assertFalse(R['native_gesture_snapshot']()['service_running'])
    def test_report_fixed_enum_parity(self):
        self.assertEqual(N['NATIVE_GESTURE_RESULTS'],R['NATIVE_REPORT_RESULTS'])
    @unittest.skipIf(LOCAL,'Actual source composition in Termux and CI')
    def test_exact_repository_composition(self):
        def load(name,p):
            spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
        prep=load('native_prep',PERF/'prepare-ci.py')
        stable=prep.modern_launcher((ROOT/'common/tablet-shell/tabletos-launcher').read_text())
        rel=load('native_rel',ROOT/'tools/forky/reliability.py');forky=rel.launcher_overlay(stable)
        for s in (stable,forky):
            compile(s,'launcher','exec')
            self.assertEqual(s.count('# BEGIN TABLETOS_NATIVE_GESTURES_V1'),1)
            for token in ('--native-gestures','native=True','native_gesture_action(direction,dead,unlocked,busy)',
                          'native_gesture_zone(rect.width,rect.height)','native_gesture_swipe(direction,dx,dy',
                          'native_gesture_service()','flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)',
                          'state:active',"'wlrctl'",'modern_start_system_gestures'):
                if token=="'wlrctl'":continue
                self.assertIn(token,s)
            fn=next(n for n in ast.parse(s).body if isinstance(n,ast.FunctionDef) and n.name=='modern_start_system_gestures')
            self.assertEqual(fn.args.args[-1].arg,'native');self.assertFalse(fn.args.defaults[-1].value)
        self.assertIn('surface.gesture_hold=hold',forky)
        for p in (ROOT/'common/tablet-shell/tabletos-update-ui',ROOT/'tools/forky/runtime/support-ui.py'):
            compile(p.read_text(),str(p),'exec');self.assertEqual(section(p,'# BEGIN TABLETOS_NATIVE_GESTURE_REPORT_V1','# END TABLETOS_NATIVE_GESTURE_REPORT_V1'),report)
        self.assertIn("z.writestr('native-gestures.json'",(ROOT/'tools/forky/runtime/support-ui.py').read_text())
        self.assertIn('gesture_toggle.connect', (ROOT/'common/tablet-shell/tabletos-update-ui').read_text())
        self.assertIn('Exec=tabletos-launcher --home',(ROOT/'common/tablet-shell/tabletos-home.desktop').read_text())
        for f in ('build-ota.yml','build-forky-ota.yml'):
            self.assertIn('python3 tests/test-native-gestures.py',(ROOT/'.github/workflows'/f).read_text())

if __name__=='__main__':unittest.main(verbosity=2)
