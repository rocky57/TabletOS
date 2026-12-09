#!/usr/bin/env python3
"""Portable regression tests: actual callbacks with lightweight GTK doubles."""
import ast
import importlib.util
from pathlib import Path
import sys
import types
import unittest

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FIXTURE='--fixture' in sys.argv
if FIXTURE:sys.argv.remove('--fixture')
source_path=HERE/'home-navigation.py' if FIXTURE else ROOT/'tools/forky/home-navigation.py'
spec=importlib.util.spec_from_file_location('home_navigation',source_path)
H=importlib.util.module_from_spec(spec);spec.loader.exec_module(H)

# Exact source anchors from the upstream launcher; fixture mode does not imply
# a complete checkout or a real compositor/GTK test.
FIXTURE_SOURCE='''def create_modern_window():
    def toggle_search(b):
        tools.set_visible(b.get_active())
        if b.get_active(): search.grab_focus()
        else: search.set_text(''); category.set_active(0)
    search_button.connect('toggled', toggle_search)
    def matches(child, *_): return modern_match(MODERN_BY_ID[child.get_child().modern_id], search.get_text(), category.get_active_text() or 'Wszystkie')
    def category_gesture(gesture):
        ok,x,y=gesture.get_start_point()
        return ok and x < grid.get_allocated_width()-65
    def claim_drag(gesture,dx,dy):
        if category_gesture(gesture) and abs(dx)>=70 and abs(dx)>=abs(dy)*1.6:gesture.set_state(Gtk.EventSequenceState.CLAIMED)
    def finish_drag(gesture,dx,dy):
        index=category.get_active();next_index=modern_swipe_category(index,dx,dy,len(MODERN_CATEGORIES))
        if next_index!=index and category_gesture(gesture):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED);category.set_active(next_index)
    window.modern_widgets = (grid, dock, chooser, cache, search, category, css_errors, rings)

def modern_smoke(window):
    try:
        search.set_text('Netflix'); grid.invalidate_filter()
        assert sum(c.get_child_visible() for c in grid.get_children()) == 1
        search.set_text(''); grid.invalidate_filter()
        assert sum(c.get_child_visible() for c in grid.get_children()) == 27
    finally:pass
'''

class FilterState:
    def __init__(self):self.open=False;self.text='';self.index=0;self.invalidations=0;self.visible=False;self.focused=False
    def get_active(self):return self.open
    def get_text(self):return self.text
    def set_text(self,value):self.text=value
    def grab_focus(self):self.focused=True
    def set_visible(self,value):self.visible=value
    def invalidate_filter(self):self.invalidations+=1
    def get_allocated_width(self):return 800

class Category:
    def __init__(self,state):self.state=state
    def get_active(self):return self.state.index
    def set_active(self,n):self.state.index=n
    def get_active_text(self):return ('Wszystkie','Multimedia','Google','Microsoft','System')[self.state.index]

class Gesture:
    def __init__(self,x=100):self.x=x;self.claims=0
    def get_start_point(self):return True,self.x,100
    def set_state(self,_state):self.claims+=1

class HomeNavigation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=FIXTURE_SOURCE if FIXTURE else (ROOT/'devices/lenovo-miix-300-10iby/performance/modern-ui.py').read_text()
        cls.patched=H.launcher_overlay(cls.base)
        tree=ast.parse(cls.patched)
        window=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='create_modern_window')
        names={'toggle_search','matches','category_gesture','claim_drag','finish_drag'}
        cls.callbacks=[n for n in window.body if isinstance(n,ast.FunctionDef) and n.name in names]
        assert {n.name for n in cls.callbacks}==names

    def setUp(self):
        self.state=FilterState();self.cat=Category(self.state)
        self.apps={'netflix':('Netflix','Multimedia'),'maps':('Mapy','Google')}
        def match(app,query,category):return (category=='Wszystkie' or app[1]==category) and query.lower() in app[0].lower()
        self.ns={'search_button':self.state,'search':self.state,'tools':self.state,'grid':self.state,'category':self.cat,
                 'modern_match':match,'MODERN_BY_ID':self.apps,'MODERN_CATEGORIES':range(5),
                 'Gtk':types.SimpleNamespace(EventSequenceState=types.SimpleNamespace(CLAIMED=1)),
                 'modern_swipe_category':lambda i,dx,dy,n:(i+(1 if dx<0 else -1))%n if abs(dx)>=70 and abs(dx)>=abs(dy)*1.6 else i}
        exec(compile(ast.Module(body=self.callbacks,type_ignores=[]),'<actual-callbacks>','exec'),self.ns)
    def visible(self,app):return self.ns['matches'](types.SimpleNamespace(get_child=lambda:types.SimpleNamespace(modern_id=app)))
    def drag(self,dx,dy=0,x=100):
        g=Gesture(x);self.ns['claim_drag'](g,dx,dy);self.ns['finish_drag'](g,dx,dy);return g.claims
    def test_hidden_swipe_both_directions(self):
        for dx in (-150,150,-150,150):
            self.assertEqual(self.drag(dx),0);self.assertEqual(self.cat.get_active(),0)
            self.assertTrue(all(self.visible(app) for app in self.apps))
    def test_hidden_stale_filter(self):
        self.cat.set_active(2);self.state.set_text('Netflix')
        self.assertTrue(all(self.visible(app) for app in self.apps))
    def test_visible_search_and_category(self):
        self.state.open=True;self.ns['toggle_search'](self.state)
        self.assertTrue(self.state.visible and self.state.focused)
        self.assertGreater(self.drag(-100),0);self.assertEqual(self.cat.get_active(),1)
        self.assertTrue(self.visible('netflix'));self.assertFalse(self.visible('maps'))
        self.cat.set_active(0);self.state.set_text('Mapy')
        self.assertFalse(self.visible('netflix'));self.assertTrue(self.visible('maps'))
    def test_close_clears_filter(self):
        self.state.open=True;self.cat.set_active(2);self.state.set_text('Mapy')
        self.state.open=False;self.ns['toggle_search'](self.state)
        self.assertEqual(self.cat.get_active(),0);self.assertEqual(self.state.get_text(),'')
        self.assertFalse(self.state.visible);self.assertGreater(self.state.invalidations,0)
        self.assertTrue(all(self.visible(app) for app in self.apps))
    def test_vertical_and_right_edge_not_captured(self):
        self.state.open=True
        self.assertEqual(self.drag(-100,150),0)
        self.assertEqual(self.drag(-150,x=780),0)
        self.assertEqual(self.cat.get_active(),0)
    def test_strict_and_idempotent(self):
        self.assertEqual(H.launcher_overlay(self.patched),self.patched)
        with self.assertRaises(ValueError):H.launcher_overlay(self.base.replace('def category_gesture(gesture):','def renamed(gesture):'))

if __name__=='__main__':unittest.main(verbosity=2)
