#!/usr/bin/env python3
"""Portable policy tests plus exact-source integration checks (no live key injection)."""
import ast
import importlib.util
import os
from pathlib import Path
import sys
import types
import unittest
from urllib.parse import urlsplit

HERE=Path(__file__).resolve().parent
FIXTURE='--fixture' in sys.argv
if FIXTURE:sys.argv.remove('--fixture')
ROOT=HERE.parents[1]

def load(name,path):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

B=load('forky_browser_input',HERE/'browser-input.py' if FIXTURE else ROOT/'tools/forky/browser-input.py')

def fn(text,name,ns):
    node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'<policy>','exec'),ns)
    return ns[name]

class BrowserInput(unittest.TestCase):
    def test_helpers(self):
        calls=[]
        def cmd(args,timeout):calls.append((args,timeout));return True,'b true'
        ns={'modern_short_command':cmd};exec(compile(B.HELPERS,'<helpers>','exec'),ns)
        self.assertTrue(ns['modern_forky_browser_active']())
        self.assertIn('app_id:google-chrome',calls[-1][0]);self.assertIn('state:active',calls[-1][0])
        self.assertTrue(ns['modern_forky_set_osk'](True));self.assertEqual(calls[-1][0][-3:],['SetVisible','b','true'])
        self.assertTrue(ns['modern_forky_set_osk'](False));self.assertEqual(calls[-1][0][-1],'false')
        self.assertIn('WaylandTextInputV3',B.FLAGS[1]);self.assertNotIn('--no-sandbox',B.FLAGS)

    def test_web_overlay(self):
        if FIXTURE:
            src='''#!/bin/sh
# AURORA_31_BROWSER_RECOVERY
exec python3 - "$@" <<'WEBPY'
import os,shutil
from urllib.parse import urlsplit
DRM={'www.netflix.com'}
SITES={'browser':'https://www.google.com/'}
def candidates(url):
    host=urlsplit(url).hostname.lower()
    firefox=shutil.which('firefox-esr') or shutil.which('firefox')
    chromium=shutil.which('chromium') or shutil.which('chromium-browser')
    wayland=bool(os.environ.get('WAYLAND_DISPLAY'))
    x11=bool(os.environ.get('DISPLAY'))
    engines=(('firefox',firefox),('chromium',chromium)) if host in DRM else (('chromium',chromium),('firefox',firefox))
    for engine, executable in engines:
        if not executable: continue
        for backend in (['wayland'] if wayland else [])+(['x11'] if x11 else [])+(['auto'] if not wayland and not x11 else []):
            env={}
            if engine=='firefox':
                argv=[executable,'--new-window',url]
            else:
                argv=[executable,'--disable-background-mode']
                if backend!='auto': argv+=['--ozone-platform='+backend]
                argv += [url] if url==SITES['browser'] else ['--app='+url]
            yield {'engine':engine,'backend':backend,'argv':argv,'env':env}
WEBPY
'''
        else:src=(ROOT/'common/system/tabletos-web').read_text()
        new=B.web_overlay(src);self.assertEqual(B.web_overlay(new),new)
        code=new.split("<<'WEBPY'\n",1)[1].rsplit('\nWEBPY',1)[0]
        ns={'os':types.SimpleNamespace(environ={'WAYLAND_DISPLAY':'wayland-0','DISPLAY':':0'}),
            'shutil':types.SimpleNamespace(which=lambda n:'/usr/bin/'+n if n in ('chromium','firefox-esr') else None),
            'urlsplit':urlsplit,'DRM':{'www.netflix.com'},'SITES':{'browser':'https://www.google.com/'}}
        candidates=fn(code,'candidates',ns)
        plan=list(candidates('https://www.google.com/'))
        self.assertEqual(plan[0]['engine'],'chromium');self.assertEqual(plan[0]['backend'],'wayland')
        self.assertTrue(set(B.FLAGS)<=set(plan[0]['argv']))
        self.assertEqual(plan[0]['argv'][-1],'https://www.google.com/')
        self.assertIn('--ozone-platform=x11',plan[1]['argv']);self.assertNotIn(B.FLAGS[1],plan[1]['argv'])
        self.assertEqual(list(candidates('https://www.netflix.com/'))[0]['engine'],'firefox')
        with self.assertRaises(ValueError):B.web_overlay(src.replace('AURORA_31_BROWSER_RECOVERY','changed'))

    @unittest.skipIf(FIXTURE,'actual repository integration runs in Termux/CI')
    def test_actual_launcher(self):
        r=load('forky_reliability',ROOT/'tools/forky/reliability.py')
        text=r.launcher_overlay((ROOT/'devices/lenovo-miix-300-10iby/performance/modern-ui.py').read_text())
        self.assertIn(B.MARK,text);compile(text,'launcher','exec')
        swipe=fn(text,'modern_system_swipe',{})
        self.assertTrue(swipe('back',-40,12,True));self.assertFalse(swipe('back',-39,0,True))
        self.assertFalse(swipe('back',40,0,True));self.assertFalse(swipe('back',-45,50,True))
        self.assertTrue(swipe('menu',0,-28,True));self.assertFalse(swipe('menu',0,-27,True))
        zone=fn(text,'modern_bottom_zone',{});self.assertEqual(zone(1280,800),(8,88,True))
        self.assertEqual(zone(640,360),(8,64,True))
        ns={'os':types.SimpleNamespace(environ={'WAYLAND_DISPLAY':'wayland-0'}),'MODERN_FORKY_WAYLAND_FLAGS':B.FLAGS}
        browser=fn(text,'modern_browser_command',ns)
        which=lambda n:'/usr/bin/'+n if n=='chromium' else None
        self.assertTrue(set(B.FLAGS)<=set(browser('https://www.google.com/',which)))
        self.assertEqual(browser('https://www.google.com/',which)[-1],'https://www.google.com/')
        replies=iter([(False,''),(True,'b false')]);ns={'modern_short_command':lambda *args:next(replies)}
        visible=fn(text,'modern_osk_visible',ns);self.assertIs(visible(),False)
        ns['modern_short_command']=lambda *args:(False,'');self.assertIsNone(visible())
        self.assertIn('area.set_size_request(44,1)',text);self.assertIn("action('keyboard')",text)
        self.assertIn("not dead[0] and modern_session_unlocked()",text)
        self.assertIn("modern_forky_input_status('back','osk-unknown')",text)
        self.assertIn('tabletos-back-geometry.json',text)
        self.assertIn('tabletos-back-geometry.json',(ROOT/'tools/forky/runtime/support-ui.py').read_text())
        self.assertIn("edit('common/system/tabletos-web',reliability.web_overlay)",(ROOT/'tools/forky/prepare-forky.py').read_text())

if __name__=='__main__':unittest.main(verbosity=2)
