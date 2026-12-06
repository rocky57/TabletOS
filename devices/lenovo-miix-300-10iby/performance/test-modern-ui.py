#!/usr/bin/env python3
"""Portable tests for Modern UI: no GUI or device I/O; actual GTK tests in CI."""
import importlib.util
import pathlib
import re
import tempfile
import unittest
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
def load(name):
    s=importlib.util.spec_from_file_location(name,HERE/(name+'.py')); m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
UI=load('modern-ui'); PREP=load('prepare-ci')

class ModernUI(unittest.TestCase):
    def test_catalogue_complete_and_unique(self):
        # AURORA_0612_CATALOGUE_TEST
        # AURORA_0614_CATALOGUE
        self.assertEqual(len(UI.MODERN_APPS),27)
        self.assertEqual(len(UI.MODERN_BY_ID),27)
        self.assertEqual(len(UI.MODERN_DOCK),10)
        self.assertEqual(len(set(UI.MODERN_DOCK)),10)
        self.assertEqual(set(UI._MODERN_SHAPES),set(UI.MODERN_BY_ID)|{'apps'})
        for app in UI.MODERN_APPS:
            self.assertIn(app[2], UI.MODERN_CATEGORIES)
            self.assertRegex(app[0],r'^[a-z]+$')
    def test_svg_valid_and_self_contained(self):
        for key in UI._MODERN_SHAPES:
            data=UI.modern_svg(key)
            root=ET.fromstring(data)
            self.assertEqual(root.tag,'{http://www.w3.org/2000/svg}svg')
            self.assertEqual(root.attrib['viewBox'],'0 0 96 96')
            self.assertNotRegex(data,r'<(?:script|image|foreignObject)|href=')
            self.assertTrue(all(x.startswith('#') for x in re.findall(r'url\(([^)]+)\)',data)))
            self.assertIn('rx="23"',data)
            self.assertNotIn('currentColor',data)
    def test_theme_styles_are_lightweight(self):
        self.assertEqual(set(UI.MODERN_THEMES),{'aurora','midnight','light','lite'})
        for key in UI.MODERN_THEMES:
            css=UI.modern_theme_css(key)
            self.assertEqual(css.count('{'),css.count('}'))
            for prop in ('border-radius','modern-dock','modern-app','progressbar'):
                self.assertIn(prop,css)
            self.assertNotRegex(css,r'animation:|filter:|transition:|https?://')
            self.assertEqual('data:image/svg+xml;base64,' in css,key!='lite')
        self.assertNotIn('linear-gradient',UI.modern_theme_css('lite'))
    def test_wallpapers_and_ring_assets(self):
        import base64
        for key in UI.MODERN_THEMES:
            wallpaper=UI.modern_wallpaper_svg(key)
            svg=ET.fromstring(wallpaper)
            self.assertEqual(svg.attrib['viewBox'],'0 0 1280 800')
            self.assertNotRegex(wallpaper,r'<(?:script|image|foreignObject)|href=')
            if key!='lite':
                b64=re.search(r'data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)',UI.modern_theme_css(key)).group(1)
                self.assertEqual(base64.b64decode(b64).decode(),wallpaper)
            else: self.assertNotIn('url(',UI.modern_theme_css(key))
            for frac,label in ((0,'—'),(.31,'31%'),(1,'100%'),(2,'<test>')):
                ring=ET.fromstring(UI.modern_ring_svg(key,frac,'#39d98a',label))
                self.assertEqual(ring.attrib['viewBox'],'0 0 86 86')
                self.assertEqual(ring.find('{http://www.w3.org/2000/svg}text').text,label)
    def test_network_status_uses_local_link_state(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            self.assertEqual(UI.modern_network_status(root),'Brak aktywnego łącza')
            w=root/'wlan0';w.mkdir();(w/'operstate').write_text('up\n')
            self.assertEqual(UI.modern_network_status(root),'Wi-Fi aktywne')
            (w/'operstate').write_text('down\n')
            self.assertEqual(UI.modern_network_status(root),'Brak aktywnego łącza')
    def test_search_filter_matches_accents(self):
        self.assertTrue(UI.modern_match(UI.MODERN_BY_ID['files'],'pliki','System'))
        self.assertTrue(UI.modern_match(UI.MODERN_BY_ID['performance'],'wydajnosc','System'))
        self.assertFalse(UI.modern_match(UI.MODERN_BY_ID['performance'],'wydajnosc','Google'))
        self.assertEqual(sum(UI.modern_match(a,'netflix','Wszystkie') for a in UI.MODERN_APPS),1)
        self.assertTrue(all(UI.modern_match(a,'','Wszystkie') for a in UI.MODERN_APPS))
    def test_google_productivity_urls(self):
        ids={'docs','sheets','slides','drive','gmail','calendar','keep','maps'}
        self.assertEqual({a[0] for a in UI.MODERN_APPS if a[2]=='Google'},ids)
        for k in ids:
            app=UI.MODERN_BY_ID[k];self.assertEqual(app[3],'web');self.assertTrue(urlsplit(app[4]).hostname.endswith('.google.com'))
    # AURORA_31_TESTS
    def test_browser_helper_and_drm_fallback(self):
        def installed(name): return '/usr/bin/'+name if name in ('tabletos-web','chromium','firefox-esr') else None
        self.assertEqual(UI.modern_browser_command('https://www.netflix.com/',installed),['/usr/bin/tabletos-web','--url','https://www.netflix.com/'])
        def legacy(name): return '/usr/bin/'+name if name in ('chromium','firefox-esr') else None
        self.assertEqual(UI.modern_browser_command('https://www.netflix.com/',legacy),['/usr/bin/firefox-esr','--new-window','https://www.netflix.com/'])

    def test_browser_helper_plans_without_launching(self):
        import json, os, subprocess
        with tempfile.TemporaryDirectory() as d:
            for name in ('chromium','firefox-esr'):
                f=pathlib.Path(d)/name; f.write_text('#!/bin/sh\nexit 88\n'); f.chmod(0o755)
            env={**os.environ,'PATH':d+os.pathsep+os.environ['PATH'],'WAYLAND_DISPLAY':'wayland-test','DISPLAY':':99'}
            for name,engine in (('youtube','chromium'),('netflix','firefox'),('prime','firefox'),('max','firefox')):
                raw=subprocess.check_output(['bash',str(ROOT/'common/system/tabletos-web'),'--plan',name],env=env,text=True)
                plan=json.loads(raw); self.assertEqual(plan[0]['engine'],engine); self.assertEqual(plan[0]['backend'],'wayland')
                self.assertIn('x11',[x['backend'] for x in plan]); self.assertNotIn('--no-sandbox',str(plan))

    def test_edge_gestures(self):
        a=UI.modern_edge_action
        self.assertEqual(a(400,760,10,-100,1280,800),'menu')
        self.assertEqual(a(1250,350,-120,10,1280,800),'back')
        self.assertIsNone(a(600,400,0,-140,1280,800))
        self.assertIsNone(a(1250,350,-110,100,1280,800))
        self.assertIsNone(a(1250,350,-40,0,1280,800))

    def test_browser_shared_profile_no_security_bypass(self):
        def which(name):return '/usr/bin/chromium' if name=='chromium' else None
        for app in UI.MODERN_APPS:
            if app[3]=='web':
                cmd=UI.modern_browser_command(app[4],which)
                self.assertEqual(cmd,['/usr/bin/chromium','--disable-background-mode','--app='+app[4]])
                self.assertNotIn('--no-sandbox',' '.join(cmd));self.assertNotIn('--user-data-dir',' '.join(cmd))
        self.assertIsNone(UI.modern_browser_command('https://docs.google.com/',lambda _:None))
    def test_unsafe_url_rejected(self):
        for url in ('file:///tmp/x','http://example.org','https://','https://user:pass@example.org'):
            with self.assertRaises(ValueError): UI.modern_browser_command(url,lambda _:None)
    def test_cpu_uses_two_samples(self):
        a,usage=UI.modern_cpu(None,'cpu 10 0 5 85 0 0 0 0\n');self.assertIsNone(usage)
        b,usage=UI.modern_cpu(a,'cpu 30 0 15 155 0 0 0 0\n');self.assertEqual(usage,30)
        self.assertIsNone(UI.modern_cpu(b,'cpu 30 0 15 155 0 0 0 0\n')[1])
        self.assertEqual(UI.modern_cpu(b,'bad'),(None,None))
    def test_zram_physical_not_logical(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);self.assertEqual(UI.modern_zram(p),(0,0,0))
            q=p/'zram0';q.mkdir();(q/'mm_stat').write_text('1000 200 300 0 0 0 0');(q/'disksize').write_text('4096')
            self.assertEqual(UI.modern_zram(p),(1000,300,4096));(q/'mm_stat').write_text('bad')
            self.assertEqual(UI.modern_zram(p),(0,0,0))
    def test_layout_geometry_gate(self):
        self.assertFalse(UI.modern_layout_ready((632,705,1280,800,4,False)))
        self.assertTrue(UI.modern_layout_ready((1280,800,1280,800,6,True)))
        self.assertFalse(UI.modern_layout_ready((1280,800,1280,800,5,True)))
        self.assertFalse(UI.modern_layout_ready((1280,800,1280,800,6,False)))
        self.assertTrue(UI.modern_layout_ready((720,1440,720,1440,4,False)))
    def test_overlay_preserves_classic_and_compiles(self):
        f=ROOT/'common/tablet-shell/tabletos-launcher'
        if f.is_file(): source=f.read_text()
        else: source="def create_window():\n    pass\n\nif __name__ == '__main__':\n    window = create_window()\n    if '--smoke-test' in sys.argv:\n        GLib.timeout_add(200, lambda: (Gtk.main_quit(), False)[1])\n    Gtk.main()\n"
        out=PREP.modern_launcher(source);compile(out,'launcher','exec')
        self.assertIn('def create_classic_window():',out);self.assertIn('return create_modern_window()',out)
        self.assertIn('MODERN_VERSION = \'0.6.6\'',out)
        self.assertIn('sys.exit(_MODERN_SMOKE_STATUS)',out)
        if f.is_file():
            self.assertIn('def diagnostics(window):',out);self.assertIn('def about(window):',out)
    def test_overlay_rejects_unknown_source(self):
        with self.assertRaises(ValueError):PREP.modern_launcher('print("unknown")')
    def test_ci_requires_actual_ui_and_keeps_kernel_cache(self):
        wf=(ROOT/'.github/workflows/build-miix-performance.yml').read_text();probe=(HERE/'gui-probe.sh').read_text();install=(HERE/'install-graphics.sh').read_text()
        self.assertIn('test-modern-ui.py',wf);self.assertIn('--smoke-test --portrait-test',wf)
        self.assertLess(wf.index('Render Modern UI with native GTK'),wf.index('Compute exact kernel cache identity'))
        self.assertIn('actions/cache/restore@v4',wf);self.assertIn('--require-gui',wf)
        self.assertIn('tabletos-modern-ready',probe);self.assertIn('grep -qx "$modern_pid"',probe)
        self.assertIn('librsvg2-common',install);self.assertIn('== 0.6.6',install)
        self.assertIn('miix-performance-v0.6.6-',wf)
        self.assertIn('--snapshot=',wf);self.assertIn('miix-modern-ui-preview-',wf)
        self.assertIn('MODERN_UI_REVISION', (HERE/'modern-ui.py').read_text())

if __name__=='__main__':unittest.main(verbosity=2)
