#!/usr/bin/env python3
"""Exercise actual composed OTA generators and VS Code install safety offline."""
import ast
import importlib.util
import pathlib
import re
import types
import unittest
from unittest.mock import patch

ROOT=pathlib.Path(__file__).resolve().parents[1]
SHELL=ROOT/'common/tablet-shell'
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
L=load('localsend',ROOT/'tools/localsend-ota.py')
M=load('menu',ROOT/'tools/forky/aurora-menu.py')
F=load('forky',ROOT/'tools/forky/prepare-forky.py')
O=load('overlay',ROOT/'tools/forky-ota/overlay.py')
BASE=(SHELL/'tabletos-update').read_text()
TERM=(SHELL/'tabletos-update-terminal').read_text()
UI=(SHELL/'tabletos-update-ui').read_text()
HELPER=(ROOT/'common/system/install-localsend.py').read_text()

def choices(source):
    calls=[n for n in ast.walk(ast.parse(source)) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='add_argument' and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='action']
    assert len(calls)==1
    return ast.literal_eval(next(k.value for k in calls[0].keywords if k.arg=='choices'))

def terminal_choices(source):
    return re.search(r'(?m)^\s*([a-z0-9|-]+)\)\s+sudo /usr/bin/tabletos-update "\$1";',source)[1].split('|')

class Actions(unittest.TestCase):
    def test_composed_forky_both_orders(self):
        base=F.updater_runtime_overlay(BASE)
        base=base.replace("PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.6.6'","PERFORMANCE_IMAGE_FILE.read_text().strip() == '0.7.1'")
        base=base.replace('def latest(installed):\n',"def latest(installed):\n    if Path('/usr/share/tabletos/distribution-suite').read_text().strip() == 'forky':\n        raise RuntimeError('Forky Edition: aktualizacje obrazu sa oddzielne od OTA Stable. Uzyj wydania miix-forky.')\n",1)
        base=O.updater_overlay(base)
        for src,term in ((L.render_updater(M.updater_overlay(base),HELPER),L.render_terminal(M.terminal_overlay(TERM))), (M.updater_overlay(L.render_updater(base,HELPER)),M.terminal_overlay(L.render_terminal(TERM)))):
            compile(src,'composed-forky','exec')
            actions=choices(src);terminal=terminal_choices(term)
            for a in ('kids-install','localsend-install','splash-install','vscode-install','cache-clean','thunar-touch-install','thunar-touch-rollback'):
                self.assertEqual(actions.count(a),1);self.assertEqual(terminal.count(a),1)
            self.assertEqual(M.terminal_overlay(term),term)
        ui=L.render_ui(O.ui_overlay(UI))
        for a in ('localsend-install','splash-install','vscode-install'):self.assertIn(a,ui)

    def test_stable_and_anchor_guards(self):
        s=L.render_updater(BASE,HELPER);t=L.render_terminal(TERM)
        self.assertEqual(choices(s).count('kids-install'),1)
        self.assertEqual(terminal_choices(t).count('kids-install'),1)
        self.assertIn("KIDS_TAG='ota-performance-v0.6.21'",s)
        for a in ('localsend-install','splash-install','vscode-install'):
            self.assertEqual(choices(s).count(a),1);self.assertEqual(terminal_choices(t).count(a),1)
        for mod in (L,M):
            with self.assertRaises(ValueError):mod.append_action(BASE,'cache-clean')
            with self.assertRaises(ValueError):mod.append_action('invalid','new-action')
            with self.assertRaises(ValueError):mod.append_terminal_action(TERM,'cache-clean')
            with self.assertRaises(ValueError):mod.append_terminal_action('invalid','new-action')

    def test_vscode_policy_and_apt_plan(self):
        ns={'__name__':'ota_actions_test'};exec(compile(BASE,'updater','exec'),ns)
        policy='code:\n  Installed: (none)\n  Candidate: 1.150.0-123\n  Version table:\n     1.150.0-123 700\n        700 https://packages.microsoft.com/repos/code stable/main amd64 Packages\n'
        self.assertEqual(ns['vscode_candidate'](policy),'1.150.0-123')
        for bad in (policy.replace('https://packages.microsoft.com/repos/code','https://evil.example/code'),policy+'        700 https://evil.example/code stable/main amd64 Packages\n',policy.replace('Candidate: 1.150.0-123','Candidate: (none)')):
            with self.assertRaises(RuntimeError):ns['vscode_candidate'](bad)
        good='Inst code (1.150.0-123 Microsoft [amd64])\nInst socat (1.8.1.3 Debian [amd64])\n'
        self.assertEqual(len(ns['vscode_plan'](good)),2)
        for extra in ('Remv phosh [0.59]\n','Inst linux-image-amd64 (6.12 Debian [amd64])\n','Inst libfoo [1] (2 Debian [amd64])\n','Inst tabletos-shell (0.7.8 TabletOS [all])\n'):
            with self.assertRaises(RuntimeError):ns['vscode_plan'](good+extra)
        self.assertIn(b'--disable-gpu --ozone-platform=x11',ns['VSCODE_DESKTOP_DATA'])
        self.assertNotIn(b'--no-sandbox',ns['VSCODE_DESKTOP_DATA'])
        self.assertNotIn(b'sudo',ns['VSCODE_DESKTOP_DATA'])

    def test_already_installed_preserved(self):
        ns={'__name__':'ota_actions_test'};exec(compile(BASE,'updater','exec'),ns)
        calls=[]
        ns.update(performance_image=lambda:True,dpkg_ready=lambda:None,command=lambda args,capture=False:'amd64\n',vscode_installed=lambda:'1.150.0-123',confirm=lambda msg:calls.append('confirm'),vscode_safe_launcher=lambda:calls.append('safe'),vscode_prepare_source=lambda arch:self.fail('Unexpected repo modification'))
        with patch.object(ns['os'],'access',return_value=True):ns['vscode_install']()
        self.assertEqual(calls,['confirm','safe'])

if __name__=='__main__':unittest.main(verbosity=2)
