#!/usr/bin/env python3
"""Pure policy, mocked orientation round trip, and actual source checks."""
import ast
import importlib.util
from pathlib import Path
import sys
import textwrap
import types
import unittest

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FIXTURE='--fixture' in sys.argv
if FIXTURE:sys.argv.remove('--fixture')

def load(name,p):
    spec=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m

P=load('forky_portrait_layout',HERE/'portrait-layout.py' if FIXTURE else ROOT/'tools/forky/portrait-layout.py')
ns={};exec(compile(P.POLICY,'<policy>','exec'),ns);policy=ns['modern_forky_portrait_policy']

def fn(source,name,env):
    node=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name==name)
    exec(compile(ast.Module(body=[node],type_ignores=[]),'<policy>','exec'),env)
    return env[name]

class Widget:
    def __init__(self):self.visible=True;self.calls={}
    def get_children(self):return self.children
    def get_child(self):return self.child
    def get_style_context(self):return self
    def get_hadjustment(self):return self
    def get_visible(self):return self.visible
    def __getattr__(self,k):
        if k.startswith(('set_','add_','remove_')):
            def apply(*args):
                self.calls[k]=args
                if k=='set_visible':self.visible=args[0]
            return apply
        raise AttributeError(k)

class Pixbuf:
    def __init__(self,size):self.size=size
    def scale_simple(self,w,h,_interp):
        assert w==h;return Pixbuf(w)
    def get_width(self):return self.size

class Image(Widget):
    def set_from_pixbuf(self,p):self.pixbuf=p
    def get_pixbuf(self):return self.pixbuf


def button(app):
    w=Widget();w.modern_id=app;w.modern_image=Image();w.modern_text=Widget();return w

class PortraitLayout(unittest.TestCase):
    def test_geometry_profiles(self):
        for w,h,columns,icon,di,items in ((800,1280,4,58,46,5),(760,960,4,58,46,5),(640,1024,4,58,46,5),(599,800,3,50,40,5),(400,640,3,50,40,5),(360,640,3,50,40,5),(320,480,2,48,36,5),(280,480,2,48,36,4)):
            with self.subTest(w=w,h=h):
                p=policy(w,h);self.assertEqual((p['columns'],p['icon'],p['dock_icon'],len(p['dock_ids'])),(columns,icon,di,items))
                self.assertLessEqual(p['dock_width'],w-24)
                self.assertLessEqual(p['grid_width'],w-24)
                self.assertGreaterEqual(p['dock_width'],len(p['dock_ids'])*p['dock_tile']+(len(p['dock_ids'])-1)*4+20)
        for w,h in ((1280,800),(800,800),(0,1280),(640,360)):
            self.assertIsNone(policy(w,h))
        self.assertEqual(policy(760,960),policy(800,1280))
        self.assertEqual(policy(390,640),policy(410,700))

    def test_rotation_round_trip(self):
        env=dict(ns)
        for k in ('window','side','meters','clocks','clock','date','status','top_status','grid','dock','dock_scroll'):
            env[k]=Widget()
        env.update(Gtk=types.SimpleNamespace(Orientation=types.SimpleNamespace(VERTICAL='v',HORIZONTAL='h'),Align=types.SimpleNamespace(CENTER='center',FILL='fill')),
                   Pango=types.SimpleNamespace(EllipsizeMode=types.SimpleNamespace(END='end',NONE='none')),
                   GdkPixbuf=types.SimpleNamespace(InterpType=types.SimpleNamespace(BILINEAR='bilinear')))
        ids=('apps','files','internet','youtube','netflix','spotify','docs','terminal','settings','performance')
        env['dock'].children=[button(i) for i in ids]
        env['grid'].children=[]
        for i in ids[1:]:
            c=Widget();c.child=button(i);env['grid'].children.append(c)
        env['cache']={(i,s):Pixbuf(s) for i in ids for s in (54,66)}
        code=compile(textwrap.dedent(P.ADAPT),'<adapt>','exec')
        for w,h,count,grid_icon,dock_icon in ((1280,800,10,66,54),(800,1280,5,58,46),(400,640,5,50,40),(280,480,4,48,36),(1280,800,10,66,54)):
            env.update(width=w,height=h,compact=h>w,policy={'stack':w<640})
            exec(code,env)
            visible=[b for b in env['dock'].children if b.visible]
            self.assertEqual(len(visible),count)
            self.assertEqual(env['meters'].visible,h<=w)
            self.assertTrue(all(b.modern_image.get_pixbuf().get_width()==dock_icon for b in visible))
            self.assertTrue(all(c.child.modern_image.get_pixbuf().get_width()==grid_icon for c in env['grid'].children))
            self.assertEqual(len(env['cache']),20)
            if w>h:
                self.assertEqual(tuple(b.modern_id for b in visible),ids)
                self.assertEqual(env['dock_scroll'].calls['set_size_request'],(-1,-1))
                self.assertEqual(env['grid'].calls['set_halign'],('fill',))
                self.assertTrue(all(b.calls['set_no_show_all']==(False,) for b in visible))
            else:
                self.assertEqual(env['dock_scroll'].calls['set_halign'],('center',))
                self.assertEqual(tuple(b.modern_id for b in visible),policy(w,h)['dock_ids'])

    def test_support_filter(self):
        src="def snapshot():\n    sections=[]\n    for file in ('image-version','shell-version','distribution-suite'):\n        pass\n    return sections\n"
        out=P.support_overlay(src);compile(out,'support','exec')
        self.assertEqual(out,P.support_overlay(out))
        self.assertIn('type(raw.get(k)) is int',out)
        self.assertIn('tabletos-layout.json',out)
        with self.assertRaises(ValueError):P.support_overlay('different source')

    @unittest.skipIf(FIXTURE,'actual repository integration runs in Termux/CI')
    def test_actual_launcher(self):
        path=ROOT/'devices/lenovo-miix-300-10iby/performance/modern-ui.py'
        source=path.read_text();r=load('forky_reliability',ROOT/'tools/forky/reliability.py')
        text=r.launcher_overlay(source);compile(text,'launcher','exec')
        self.assertIn(P.MARK,text);self.assertEqual(P.launcher_overlay(text),text)
        self.assertIn('# TABLETOS_FORKY_INPUT_073',text)
        original=fn(source,'modern_screen_policy',{});updated=fn(text,'modern_screen_policy',dict(ns))
        for w,h in ((1280,800),(1024,600),(960,600),(640,360),(800,800)):
            self.assertEqual(original(w,h),updated(w,h))
        self.assertEqual(updated(800,1280)['columns'],4)
        self.assertEqual(updated(400,640)['columns'],3)
        self.assertEqual(updated(320,480)['columns'],2)
        self.assertIn('window.modern_dock_scroll',text)
        self.assertIn('GLib.timeout_add(90,run)',text)
        self.assertIn('tabletos-layout.json',text)
        self.assertIn('tabletos-layout.json',(ROOT/'tools/forky/runtime/support-ui.py').read_text())
        self.assertIn('tuple(b.modern_id for b in shown)',text)
        self.assertIn('assert adj.get_upper()<=adj.get_page_size()+2',text)
        self.assertIn('assert metrics[0]>=1150 and metrics[4]==6 and metrics[5]',text)
        import re
        match=re.search(r"^VERSION='(0\.7\.\d+)'$",(ROOT/'tools/forky-ota/build-ota.py').read_text(),re.M)
        self.assertIsNotNone(match)
        self.assertGreaterEqual(tuple(map(int,match[1].split('.'))),(0,7,4))

if __name__=='__main__':unittest.main(verbosity=2)
