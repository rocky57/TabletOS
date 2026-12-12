#!/usr/bin/env python3
"""Portable policy tests plus exact stable/Forky launcher composition in checkout."""
import importlib.util
import pathlib
import tempfile
import unittest
import sys
import types

HERE=pathlib.Path(__file__).resolve().parent
ROOT=HERE.parent
PERF=ROOT/'devices/lenovo-miix-300-10iby/performance'
LOCAL='--payload' in sys.argv
if LOCAL:sys.argv.remove('--payload')

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

if LOCAL:
    U=types.SimpleNamespace()
    U.MODERN_APPS=(('files','Pliki','System','files',None,'#fff','#fff'),('internet','Internet','Multimedia','web','https://google.com/','#fff','#fff'))
    U.MODERN_BY_ID={a[0]:a for a in U.MODERN_APPS};U.MODERN_DOCK=('apps','files','internet')
    exec(compile((HERE/'catalog-block.py').read_text(),'catalog-block.py','exec'),U.__dict__)
else:U=load('modern_ui',PERF/'modern-ui.py')

class Icon:
    def to_string(self):return 'application-x-executable'

class App:
    def __init__(self,id,label='Native app',categories='Network;',show=True):self.id=id;self.label=label;self.categories=categories;self.show=show
    def get_id(self):return self.id
    def get_display_name(self):return self.label
    def should_show(self):return self.show
    def get_categories(self):return self.categories
    def get_description(self):return 'Synchronizacja schowka'
    def get_keywords(self):return ['clipboard','phone']
    def get_icon(self):return Icon()

KEY='desktop:org.kde.kdeconnect.app.desktop'
APP=App(KEY[8:],'KDE Connect')

def rows(*apps):return U.modern_catalog_snapshot(apps)[0]

class Catalog(unittest.TestCase):
    def test_visible_unique_ids_and_categories(self):
        data,info,terms,icons=U.modern_catalog_snapshot([APP,APP,App('org.example.LocalSend.desktop','LocalSend'),App('hidden.desktop',show=False),App('../bad.desktop'),App('thunar.desktop'),App('tabletos-kids.desktop')],True)
        self.assertEqual(set(data),{KEY,'desktop:org.example.LocalSend.desktop'})
        self.assertEqual(data[KEY][1:5],('KDE Connect','Internet','desktop',KEY[8:]))
        self.assertIn('clipboard',terms[KEY]);self.assertEqual(icons[KEY],'application-x-executable');self.assertIs(info[KEY],APP)
        for tags,cat in [('AudioVideo;','Multimedia'),('Game;','Gry'),('Education;','Edukacja'),('Office;','Biuro'),('Graphics;','Grafika'),('Settings;','System'),('Development;','Narzedzia'),('', 'Inne')]:self.assertEqual(U.modern_native_category(tags),cat)

    def test_initial_baseline_and_new_install(self):
        a=U.modern_catalog_reconcile(None,rows(APP));self.assertEqual(a['recent'],[]);self.assertIn(KEY,a['order'])
        second=App('org.localsend.desktop','LocalSend');b=U.modern_catalog_reconcile(a,rows(APP,second));self.assertEqual(b['recent'],['desktop:'+second.id]);self.assertIn(KEY,b['order'])
        c=U.modern_catalog_reconcile(b,rows(APP));self.assertEqual(c['recent'],[]);self.assertNotIn('desktop:'+second.id,c['order'])

    def test_pin_hide_restore_move_and_uninstall(self):
        a=U.modern_catalog_reconcile(None,rows(APP));self.assertEqual(U.modern_catalog_dock(a),list(U.MODERN_DOCK))
        self.assertTrue(U.modern_catalog_change(a,'pin',KEY));self.assertEqual(U.modern_catalog_dock(a)[:2],['apps',KEY])
        i=a['order'].index(KEY);self.assertTrue(U.modern_catalog_change(a,'earlier',KEY));self.assertEqual(a['order'].index(KEY),i-1)
        self.assertTrue(U.modern_catalog_change(a,'hide',KEY));self.assertIn(KEY,a['hidden']);self.assertNotIn(KEY,U.modern_catalog_dock(a))
        self.assertTrue(U.modern_catalog_change(a,'restore'));self.assertNotIn(KEY,a['hidden'])
        self.assertTrue(U.modern_catalog_change(a,'pin',KEY));a=U.modern_catalog_reconcile(a,{});self.assertNotIn(KEY,a['order']);self.assertNotIn(KEY,U.modern_catalog_dock(a))
        self.assertFalse(U.modern_catalog_change(a,'hide','apps'))
        self.assertTrue(U.modern_catalog_change(a,'reset'));a=U.modern_catalog_reconcile(a,{});self.assertEqual(U.modern_catalog_dock(a),list(U.MODERN_DOCK))

    def test_persistence_invalid_and_atomic(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/'sub'/'launcher-catalog.json';self.assertFalse(U.modern_catalog_load(p)['initialized'])
            a=U.modern_catalog_reconcile(None,rows(APP));U.modern_catalog_change(a,'pin',KEY);U.modern_catalog_save(p,a)
            self.assertEqual(U.modern_catalog_load(p),a)
            p.write_text('{bad json');self.assertFalse(U.modern_catalog_load(p)['initialized'])
            p.write_text('{"dock":["apps","apps",null,"desktop:../bad.desktop","desktop:org.kde.kdeconnect.app.desktop"]}')
            self.assertEqual(U.modern_catalog_load(p)['dock'],['apps',KEY]);self.assertEqual(list(p.parent.glob('.launcher-catalog-*')),[])

    @unittest.skipIf(LOCAL,'exact repository composition in Termux and CI')
    def test_actual_composition_and_wiring(self):
        base=(ROOT/'common/tablet-shell/tabletos-launcher').read_text()
        p=load('stable_prepare',PERF/'prepare-ci.py')
        stable=p.modern_launcher(base);compile(stable,'stable','exec')
        f=load('forky_reliability',ROOT/'tools/forky/reliability.py')
        forky=f.launcher_overlay(stable);compile(forky,'forky','exec')
        for src in (stable,forky):
            for token in ('Gio.AppInfoMonitor.get()', 'Gio.DesktopAppInfo.new(value)', 'launcher-catalog.json','window.modern_catalog_smoke()', 'catalog_fingerprint', 'last_layout[0]=None;adapt();schedule_layout()'):
                self.assertIn(token,src)
            self.assertEqual(src.count('# BEGIN TABLETOS_LIVE_CATALOG_V1'),1)
        self.assertIn("getattr(window,'modern_catalog_custom_dock',False)",forky)
        self.assertIn('modern_aurora_page(open_aurora)',forky)
        self.assertIn("if not search_button.get_active():return True",forky)
        for path in ('.github/workflows/build-ota.yml','.github/workflows/build-forky-ota.yml'):
            workflow=(ROOT/path).read_text();self.assertIn('python3 tests/test-live-catalog.py',workflow);self.assertIn('--smoke-test --portrait-test',workflow)

if __name__=='__main__':unittest.main(verbosity=2)
