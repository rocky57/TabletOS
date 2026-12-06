#!/usr/bin/env python3
"""Portable tests for Aurora 0.6.9 helpers and OTA compatibility."""
import importlib.machinery,importlib.util, pathlib, unittest
from unittest.mock import patch
R=pathlib.Path(__file__).resolve().parents[1]

def load(name,p):
    loader=importlib.machinery.SourceFileLoader(name,str(p)); spec=importlib.util.spec_from_loader(name,loader)
    m=importlib.util.module_from_spec(spec);loader.exec_module(m);return m
UI=load('modern',R/'devices/lenovo-miix-300-10iby/performance/modern-ui.py')
OTA=load('ota',R/'common/tablet-shell/tabletos-update')

class Experience(unittest.TestCase):
    def test_portrait_uses_monitor(self):
        p=UI.modern_screen_policy(800,1280);self.assertTrue(p['portrait']);self.assertEqual(p['columns'],4);self.assertGreaterEqual(p['bottom'],40)
        p=UI.modern_screen_policy(1280,800);self.assertFalse(p['compact']);self.assertEqual(p['columns'],6);self.assertGreaterEqual(p['bottom'],30)
        self.assertTrue(UI.modern_screen_policy(600,960)['stack']);self.assertIsNone(UI.modern_screen_policy(0,800))
    def test_dedicated_gesture(self):
        self.assertTrue(UI.modern_nav_direction(5,-70,'menu'));self.assertTrue(UI.modern_nav_direction(-70,4,'back'))
        for args in [(30,-30,'menu'),(0,70,'menu'),(-15,0,'back'),(-70,70,'back')]:self.assertFalse(UI.modern_nav_direction(*args))
    def test_tube(self):
        self.assertEqual(UI.modern_tube_entries({'entries':[None,{'id':'abcDEF12_-3','title':'Example'},{'id':'--bad','title':'Bad'}]}),[('abcDEF12_-3','Example')])
    def test_wifi_profile_selection(self):
        a='12345678-1234-1234-1234-123456789abc'; line=a+':802-11-wireless:wlan0'
        self.assertEqual(OTA.wifi_active(line),(a,'wlan0'));self.assertIsNone(OTA.wifi_active(line+'\n'+line));self.assertIsNone(OTA.wifi_active(a+':wifi:--bad'))
    def test_wifi_changed_profile_not_modified(self):
        uuid='12345678-1234-1234-1234-123456789abc'
        with patch.object(OTA,'performance_image',return_value=True),patch.object(OTA,'active_wifi',side_effect=[(uuid,'wlan0'),None]),patch.object(OTA,'confirm'),patch.object(OTA,'command',return_value='') as c:
            with self.assertRaises(RuntimeError):OTA.wifi_repair()
            self.assertFalse(any('modify' in x.args[0] for x in c.call_args_list))
    def test_feature_rejects_kernel_and_removals(self):
        allowed=OTA.FEATURE_PACKAGES['audio'][1]
        self.assertEqual(len(OTA.feature_plan('Inst alsa-ucm-conf (1.2.14 Debian [all])',allowed)),1)
        for plan in ('Inst linux-image-amd64 [1] (2 Debian [amd64])','Remv foo [1]','Inst bad (1 Debian [all])'):
            with self.assertRaises(RuntimeError):OTA.feature_plan(plan,allowed)
    def test_payload_unchanged(self):
        self.assertEqual(len(OTA.ALLOWED),12);self.assertEqual(OTA.PERFORMANCE_PATH,'usr/lib/tabletos/performance/mode_manager.py')
        self.assertFalse(any(x.startswith(('boot/','etc/')) for x in OTA.ALLOWED))
    def test_old_ota_channel_can_read_new_release(self):
        tag='ota-performance-v0.6.9'; names=('TabletOS-Shell_0.6.9_all.deb','SHA256SUMS')
        r={'tag_name':tag,'draft':False,'assets':[{'name':n,'state':'uploaded','size':20,'browser_download_url':OTA.asset_url(tag,n)} for n in names]}
        self.assertEqual(OTA.choose_release([r],'0.6.8',True)['version'],'0.6.9');self.assertIsNone(OTA.choose_release([r],'0.6.8',False));self.assertIsNone(OTA.choose_release([r],'0.6.6',True))
    def test_wifi_no_forced_radio_restart(self):
        uuid='12345678-1234-1234-1234-123456789abc'
        with patch.object(OTA,'performance_image',return_value=True),patch.object(OTA,'active_wifi',return_value=(uuid,'wlan0')),patch.object(OTA,'confirm'),patch.object(OTA,'command',return_value='') as c:
            OTA.wifi_repair(); calls=[x.args[0] for x in c.call_args_list]
            self.assertTrue(any('connection.autoconnect-retries' in x and '0' in x for x in calls));self.assertFalse(any('radio' in x or 'disconnect' in x or 'restart' in x for x in calls))

if __name__=='__main__':unittest.main(verbosity=2)
