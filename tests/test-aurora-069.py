#!/usr/bin/env python3
"""Portable tests for Aurora 0.6.9 helpers and OTA compatibility."""
import ast, importlib.machinery,importlib.util, pathlib, unittest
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
    # AURORA_0610_CLEAN_HOME_TEST
    def test_invisible_edge_gestures(self):
        a=UI.modern_edge_action
        self.assertEqual(a(400,760,10,-100,1280,800),'menu')
        self.assertEqual(a(1250,350,-120,10,1280,800),'back')
        self.assertIsNone(a(600,400,0,-140,1280,800))
        self.assertIsNone(a(1250,350,-40,0,1280,800))
    def test_no_extra_navigation_or_gemini_bars(self):
        self.assertFalse(hasattr(UI,'modern_nav_button'))
        self.assertFalse(hasattr(UI,'modern_open_gemini'))
        tree=ast.parse(pathlib.Path(UI.__file__).read_text())
        for name in ('create_modern_window','modern_app_list'):
            func=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==name)
            calls=[n.func.id for n in ast.walk(func) if isinstance(n,ast.Call) and isinstance(n.func,ast.Name)]
            self.assertIn('modern_install_edge_drag',calls)
            self.assertNotIn('modern_nav_button',calls)
        self.assertEqual(len(UI.MODERN_DOCK),10)
        self.assertEqual(len(UI.MODERN_APPS),27)
    def test_0610_channel(self):
        tag='ota-performance-v0.6.10'
        names=('TabletOS-Shell_0.6.10_all.deb','SHA256SUMS')
        release={'tag_name':tag,'draft':False,'assets':[{'name':n,'state':'uploaded','size':20,'browser_download_url':OTA.asset_url(tag,n)} for n in names]}
        self.assertEqual(OTA.choose_release([release],'0.6.9',True)['version'],'0.6.10')
        self.assertIsNone(OTA.choose_release([release],'0.6.9',False))
        self.assertIsNone(OTA.choose_release([release],'0.6.10',True))
    # AURORA_0611_NAVIGATION_TEST
    def test_auroratube_is_visible(self):
        self.assertEqual(UI.MODERN_BY_ID['youtube'][1:4],('AuroraTube','Multimedia','tube'))
        self.assertIn('youtube',UI.MODERN_DOCK)
        self.assertEqual(len(UI.MODERN_APPS),27)
    def test_gesture_priority(self):
        a=UI.modern_gesture_choice
        self.assertEqual(a('menu',True),'home')
        self.assertEqual(a('back',True,True),'hide-keyboard')
        self.assertEqual(a('back',False,True),'browser-back')
        self.assertEqual(a('back',False,False),'escape')
        self.assertIsNone(a('back',None,True));self.assertIsNone(a('unknown',False))
    def test_session_lock_guard(self):
        for ok,reply,expected in [(True,'b false',True),(True,'b true',False),(False,'',False),(True,'invalid',False)]:
            with patch.object(UI,'modern_short_command',return_value=(ok,reply)):
                self.assertEqual(UI.modern_session_unlocked(),expected)
    def test_osk_priority_and_unknown(self):
        for ok,reply,expected in [(True,'b true',True),(True,'b false',False),(False,'',None)]:
            with patch.object(UI,'modern_short_command',return_value=(ok,reply)):
                self.assertIs(UI.modern_osk_visible(),expected)
    def test_gesture_dependencies_only(self):
        requested,allowed=OTA.FEATURE_PACKAGES['gesture-deps']
        self.assertEqual(requested,{'gir1.2-gtklayershell-0.1','wlrctl','wtype','python3-gi-cairo'})
        self.assertEqual(len(OTA.feature_plan('Inst wlrctl (0.2.2 Debian [amd64])',allowed)),1)
        with self.assertRaises(RuntimeError):OTA.feature_plan('Inst linux-image-amd64 (9 Debian [amd64])',allowed)
    def test_0611_channel(self):
        tag='ota-performance-v0.6.11';names=('TabletOS-Shell_0.6.11_all.deb','SHA256SUMS')
        release={'tag_name':tag,'draft':False,'assets':[{'name':n,'state':'uploaded','size':20,'browser_download_url':OTA.asset_url(tag,n)} for n in names]}
        self.assertEqual(OTA.choose_release([release],'0.6.10',True)['version'],'0.6.11')
        self.assertIsNone(OTA.choose_release([release],'0.6.10',False))
        self.assertIsNone(OTA.choose_release([release],'0.6.11',True))
    # AURORA_0612_REGRESSION
    def test_microsoft_webapps(self):
        self.assertEqual(UI.MODERN_BY_ID['teams'][4],UI.MICROSOFT_URLS['teams'])
        self.assertEqual(UI.MODERN_BY_ID['onedrive'][3],'onedrive')
        self.assertEqual({a[0] for a in UI.MODERN_APPS if a[2]=='Microsoft'},{'teams','onedrive'})
        self.assertEqual(UI.MICROSOFT_URLS['work'],'https://onedrive.cloud.microsoft/')
        self.assertEqual(UI.MICROSOFT_URLS['personal'],'https://onedrive.live.com/')
        self.assertEqual(len(UI.MODERN_DOCK),10)
    def test_camera_invalid_node_no_capture(self):
        with patch.object(UI,'modern_camera_node_names',return_value=['video0']),patch.object(UI,'modern_camera_command') as command:
            self.assertEqual(UI.modern_camera_frame('../sda')[0],-1)
            command.assert_not_called()
    def test_camera_explicit_frame_no_saved_file(self):
        # The production helper must never persist images or capture continuously.
        with patch.object(UI,'modern_camera_node_names',return_value=['video0']),patch.object(UI,'shutil',create=True) as sh,patch.object(UI,'modern_camera_command',return_value=(0,'ok')) as command:
            sh.which.return_value='/usr/bin/v4l2-ctl'
            self.assertEqual(UI.modern_camera_frame('video0'),(0,'ok'))
            args,timeout=command.call_args.args
            self.assertIn('--stream-count=1',args);self.assertIn('--stream-to=/dev/null',args);self.assertEqual(timeout,10)
    def test_0612_channel(self):
        tag='ota-performance-v0.6.12';names=('TabletOS-Shell_0.6.12_all.deb','SHA256SUMS')
        release={'tag_name':tag,'draft':False,'assets':[{'name':n,'state':'uploaded','size':20,'browser_download_url':OTA.asset_url(tag,n)} for n in names]}
        self.assertEqual(OTA.choose_release([release],'0.6.11',True)['version'],'0.6.12')
        self.assertIsNone(OTA.choose_release([release],'0.6.11',False))
    # AURORA_0613_REGRESSION
    def test_0613_channel(self):
        tag='ota-performance-v0.6.13';names=('TabletOS-Shell_0.6.13_all.deb','SHA256SUMS')
        release={'tag_name':tag,'draft':False,'assets':[{'name':n,'state':'uploaded','size':20,'browser_download_url':OTA.asset_url(tag,n)} for n in names]}
        self.assertEqual(OTA.choose_release([release],'0.6.12',True)['version'],'0.6.13')
        self.assertIsNone(OTA.choose_release([release],'0.6.12',False))
        self.assertIsNone(OTA.choose_release([release],'0.6.13',True))
    # AURORA_0614_REGRESSION
    def test_wide_landscape_edge(self):
        self.assertEqual(UI.modern_bottom_zone(1280,800),(64,56,True))
        self.assertEqual(UI.modern_bottom_zone(800,1280),(290,22,False))
        self.assertIsNone(UI.modern_bottom_zone(0,800))
        self.assertTrue(UI.modern_system_swipe('menu',12,-45,True))
        self.assertFalse(UI.modern_system_swipe('menu',12,-45,False))
        self.assertTrue(UI.modern_system_swipe('menu',8,-60,False))
        for dx,dy in [(90,-45),(0,60),(5,-10),(50,-40)]:self.assertFalse(UI.modern_system_swipe('menu',dx,dy,True))
        self.assertTrue(UI.modern_system_swipe('back',-70,5,True))
        self.assertFalse(UI.modern_system_swipe('back',-45,5,True))
    def test_landscape_edge_0618(self):
        self.assertEqual(UI.modern_bottom_zone(1024,600),(51,56,True))
        self.assertEqual(UI.modern_bottom_zone(640,360),(32,36,True))
        self.assertEqual(UI.modern_bottom_zone(600,1024),(190,22,False))
        self.assertEqual(UI.modern_bottom_zone(800,800),(290,22,False))
        self.assertIsNone(UI.modern_bottom_zone(800,0))
        for dx,dy in ((0,-28),(12,-32),(25,-33),(-25,-33)):
            self.assertTrue(UI.modern_system_swipe('menu',dx,dy,True))
            self.assertFalse(UI.modern_system_swipe('menu',dx,dy,False))
        for dx,dy in ((0,-27),(28,-30),(70,-40),(0,60),(0,0)):
            self.assertFalse(UI.modern_system_swipe('menu',dx,dy,True))
        self.assertTrue(UI.modern_system_swipe('menu',0,-55,False))
        self.assertFalse(UI.modern_system_swipe('menu',0,-54,False))
        self.assertTrue(UI.modern_system_swipe('back',-55,0,True))
        self.assertFalse(UI.modern_system_swipe('back',-54,0,True))
        a=UI.modern_edge_action
        self.assertEqual(a(400,760,12,-48,1280,800),'menu')
        self.assertIsNone(a(400,760,12,-47,1280,800))
        self.assertIsNone(a(400,700,0,-100,1280,800))
        self.assertIsNone(a(400,1240,0,-48,800,1280))
        self.assertEqual(a(400,1240,0,-75,800,1280),'menu')
        self.assertIsNone(a(400,760,60,-48,1280,800))
    def test_brave_launcher(self):
        self.assertEqual(UI.MODERN_BY_ID['brave'][1:4],('Brave','Multimedia','brave'))
        self.assertIsNone(UI.modern_brave_command(lambda _:None,True))
        argv=UI.modern_brave_command(lambda n:'/usr/bin/brave-browser' if n=='brave-browser' else None,True)
        self.assertIn('--ozone-platform=wayland',argv);self.assertNotIn('--no-sandbox',argv)
        self.assertEqual(UI.modern_brave_command(lambda n:'/usr/bin/brave-browser-stable' if n=='brave-browser-stable' else None)[0],'/usr/bin/brave-browser-stable')
    def test_brave_plan(self):
        self.assertEqual(len(OTA.brave_plan('Inst brave-browser (1.2 stable [amd64])')),1)
        for plan in ('Remv chromium [1]','Inst linux-image-amd64 (2 Debian [amd64])','Inst libc6 [1] (2 Debian [amd64])'):
            with self.assertRaises(RuntimeError):OTA.brave_plan(plan)
    def test_brave_config_no_overwrite(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/'sources';self.assertFalse(OTA.brave_check_file(p,b'valid'))
            OTA.brave_new_file(p,b'valid');self.assertTrue(OTA.brave_check_file(p,b'valid'))
            with self.assertRaises(RuntimeError):OTA.brave_check_file(p,b'other')
            with self.assertRaises(FileExistsError):OTA.brave_new_file(p,b'other')
            self.assertEqual(p.read_bytes(),b'valid')
            q=p.with_name('link');q.symlink_to(p)
            with self.assertRaises(RuntimeError):OTA.brave_check_file(q,b'valid')
    def test_brave_config_without_hardlinks(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d, patch.object(OTA.os,'link',None,create=True):
            p=pathlib.Path(d)/'sources'
            OTA.brave_new_file(p,b'valid')
            self.assertEqual(p.read_bytes(),b'valid')
            self.assertEqual(p.stat().st_mode & 0o777,0o644)
            with self.assertRaises(FileExistsError):OTA.brave_new_file(p,b'other')
            self.assertEqual(p.read_bytes(),b'valid')
            q=p.with_name('link');q.symlink_to(p)
            with self.assertRaises(FileExistsError):OTA.brave_new_file(q,b'other')
            self.assertTrue(q.is_symlink());self.assertEqual(p.read_bytes(),b'valid')
            r=p.with_name('failed')
            with patch.object(OTA.os,'fsync',side_effect=OSError('simulated write failure')):
                with self.assertRaises(OSError):OTA.brave_new_file(r,b'partial')
            self.assertFalse(r.exists())
    def test_phosh_rotation_version(self):
        for version in ('0.46.0-3+deb13u1','0.55.0-1'):
            self.assertIs(UI.modern_phosh_rotation_support(version),False)
        for version in ('0.56.0-1','1:0.59.0-1+b1','1.0.0'):
            self.assertIs(UI.modern_phosh_rotation_support(version),True)
        for version in ('','unknown','0.56~rc1-1'):
            self.assertIsNone(UI.modern_phosh_rotation_support(version))
    def test_rotation_diagnostics_is_readonly(self):
        with patch.object(UI,'modern_short_command',return_value=(True,'0.46.0-3')) as cmd:
            self.assertIn('Starsza wersja Phosh',UI.modern_rotation_report())
            self.assertEqual(len(cmd.call_args_list),5)
            self.assertFalse(any('set' in c.args[0] or '--transform' in c.args[0] for c in cmd.call_args_list))
    def test_tube_video_formats_and_runtime(self):
        self.assertFalse(UI.modern_tube_version_ok('2025.04.30'))
        self.assertTrue(UI.modern_tube_version_ok('2026.11.23'))
        self.assertFalse(UI.modern_tube_version_ok('unknown'))
        for quality in (480,720):
            args=UI.modern_tube_player_args('/usr/bin/mpv','/usr/bin/yt-dlp','/usr/bin/qjs','abcDEF12_-3',quality)
            self.assertIn('bv[height<='+str(quality)+'][vcodec^=avc1]+ba',UI.modern_tube_format(quality))
            self.assertIn('--hwdec=auto-safe',args)
            self.assertTrue(any('js-runtimes=quickjs:/usr/bin/qjs' in x for x in args))
            self.assertTrue(any('remote-components=ejs:github' in x for x in args))
            self.assertNotIn('--no-sandbox',args)
            self.assertEqual(args[-1],'https://www.youtube.com/watch?v=abcDEF12_-3')
        with self.assertRaises(ValueError):UI.modern_tube_player_args('mpv','yt-dlp','qjs','--invalid')
        with self.assertRaises(ValueError):UI.modern_tube_format(2160)
    def test_tube_diagnostics_and_thumbnail_url(self):
        msg=UI.modern_tube_error('MPV error: https://example.com/v?secret=token')
        self.assertIn('MPV error:',msg);self.assertNotIn('secret',msg)
        self.assertLessEqual(len(UI.modern_tube_error('x'*10000)),2400)
        self.assertEqual(UI.modern_tube_thumb_url('abcDEF12_-3'),'https://i.ytimg.com/vi/abcDEF12_-3/default.jpg')
        with self.assertRaises(ValueError):UI.modern_tube_thumb_url('../private')
    def test_tube_backport_plan(self):
        self.assertEqual(len(OTA.tube_install_plan('Inst yt-dlp [2025.04.30-1] (2026.11.23-1~bpo13+1 Debian [all])')),1)
        self.assertEqual(len(OTA.tube_install_plan('Inst quickjs (2025.04.26-1 Debian [amd64])')),1)
        for plan in ('Inst yt-dlp (2025.04.30-1 Debian [all])','Remv chromium [1]','Inst libc6 [1] (2 Debian [amd64])','Inst linux-image-amd64 (2 Debian [amd64])'):
            with self.assertRaises(RuntimeError):OTA.tube_install_plan(plan)
    def test_0614_channel(self):
        tag='ota-performance-v0.6.14';names=('TabletOS-Shell_0.6.14_all.deb','SHA256SUMS')
        release={'tag_name':tag,'draft':False,'assets':[{'name':n,'state':'uploaded','size':20,'browser_download_url':OTA.asset_url(tag,n)} for n in names]}
        self.assertEqual(OTA.choose_release([release],'0.6.13',True)['version'],'0.6.14')
        self.assertIsNone(OTA.choose_release([release],'0.6.13',False))
        self.assertIsNone(OTA.choose_release([release],'0.6.14',True))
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
