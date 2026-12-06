#!/usr/bin/env python3
"""Portable Smart Wake checks. No actual display, sensors or D-Bus calls."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock

ROOT=Path(__file__).resolve().parents[1]
MODE=ROOT/'devices/lenovo-miix-300-10iby/performance/mode_manager.py'
spec=importlib.util.spec_from_file_location('smart_mode',MODE)
M=importlib.util.module_from_spec(spec);spec.loader.exec_module(M)


class SmartWake(unittest.TestCase):
    def test_default_and_corrupt_preferences_off(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'prefs.json'
            for data in (None,'not json','[]','{"raise":1,"cover":"true"}'):
                if data is not None:p.write_text(data)
                self.assertEqual(M.wake_preferences(p),{'raise':False,'cover':False})
            p.write_text('{"raise":true,"cover":false}')
            self.assertEqual(M.wake_preferences(p),{'raise':True,'cover':False})

    def test_lid_capability(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'input0/capabilities/sw';p.parent.mkdir(parents=True)
            for data,expected in [('0',False),('2',False),('100 0',False),('100 1',True),('3',True),('bad text',False)]:
                p.write_text(data);self.assertEqual(M.lid_switch_present(d),expected)

    def test_single_accelerometer_and_raw_read(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'iio:device0';p.mkdir()
            self.assertIsNone(M.accelerometer_path(root))
            for axis,v in zip('xyz',(0,0,1000)):(p/('in_accel_'+axis+'_raw')).write_text(str(v))
            self.assertEqual(M.accelerometer_path(root),p)
            self.assertEqual(M.acceleration_vector(p),(0,0,1))
            (p/'in_accel_z_raw').write_text('0');self.assertIsNone(M.acceleration_vector(p))
            (p/'in_accel_z_raw').write_text('nan');self.assertIsNone(M.acceleration_vector(p))
            q=root/'iio:device1';q.mkdir()
            for axis in 'xyz':(q/('in_accel_'+axis+'_raw')).write_text('1')
            self.assertIsNone(M.accelerometer_path(root))

    def test_motion_requires_two_samples(self):
        g=M.WakeMotion();flat=(0,0,1);tilt=(0,1,0)
        self.assertFalse(g.feed(flat));self.assertFalse(g.feed((0,.1,.995)))
        self.assertFalse(g.feed(tilt));self.assertFalse(g.feed(flat))
        self.assertFalse(g.feed(tilt));self.assertTrue(g.feed(tilt))
        self.assertFalse(g.feed(tilt));self.assertFalse(g.feed(None));self.assertFalse(g.feed(flat))

    def test_orientation_fallback_baseline(self):
        g=M.WakeMotion();self.assertFalse(g.feed('normal'));self.assertFalse(g.feed('left-up'));self.assertTrue(g.feed('left-up'))
        self.assertFalse(g.feed((0,0,1)));self.assertFalse(g.feed('normal'))

    def test_output_parser_refuses_external_or_ambiguous(self):
        self.assertEqual(M.internal_power_output('DSI-1 off\n'),('DSI-1','off'))
        self.assertEqual(M.internal_power_output('eDP-1 on'),('eDP-1','on'))
        for v in ('HDMI-A-1 off','DSI-1 off\nHDMI-A-1 on','DSI-1 unknown','', '* off'):
            self.assertIsNone(M.internal_power_output(v))

    def test_wake_guard_fails_closed(self):
        args=[True,True,True,True,False,('DSI-1','off')]
        self.assertTrue(M.wake_action_allowed(*args))
        for i,bad in ((0,None),(0,False),(1,None),(1,False),(2,False),(4,True),(4,None),(5,None),(5,('DSI-1','on'))):
            v=args.copy();v[i]=bad;self.assertFalse(M.wake_action_allowed(*v),v)
        self.assertTrue(M.wake_action_allowed(True,True,True,False,None,('DSI-1','off')))

    def test_preview_never_blanks_after_interaction_or_unlock(self):
        a=(True,True,True,('DSI-1','on'),'DSI-1',15000,12.5)
        self.assertTrue(M.should_reblank(*a))
        for i,bad in ((0,False),(1,False),(2,False),(3,('HDMI-A-1','on')),(5,200),(5,None),(6,2)):
            v=list(a);v[i]=bad;self.assertFalse(M.should_reblank(*v),v)

    def test_disabled_worker_no_dbus_or_power_commands(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'mode.json'; stop=Mock();stop.is_set.side_effect=[False,True]
            with patch.object(M,'runtime_path',return_value=p),patch.object(M,'wake_preferences',return_value={'raise':False,'cover':False}),patch.object(M,'lid_switch_present',return_value=False),patch.object(M,'accelerometer_path',return_value=None),patch.object(M,'SmartWakeBus') as bus,patch.object(M,'command') as cmd:
                M.smart_wake_worker(stop);bus.assert_not_called();cmd.assert_not_called()
            self.assertEqual(json.loads((p.parent/'tabletos-smart-wake.json').read_text())['state'],'disabled')

    def test_no_unlock_or_sleep_inhibition(self):
        src=MODE.read_text();smart=src[src.index('# AURORA_0613_SMART_WAKE'):src.index('def watch():')]
        for forbidden in ('screensaver(\'Unlock\')','screensaver(\'SetActive\')','systemd-inhibit','evdev.InputDevice','/dev/input/event','--unlock'):
            self.assertNotIn(forbidden,smart)
        self.assertIn("screensaver('Lock')",smart)


if __name__=='__main__':unittest.main(verbosity=2)
