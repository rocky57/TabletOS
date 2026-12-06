#!/usr/bin/env python3
"""Pure portable policy/diagnostic tests: no GUI, root, hardware or network required."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import health_check as H
import mode_manager as M

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('modern_ui',HERE/'modern-ui.py');UI=importlib.util.module_from_spec(spec);spec.loader.exec_module(UI)

class TabletExperience(unittest.TestCase):
    def keyboard(self,**changes):
        return dict({'ID_INPUT_KEYBOARD':'1','ID_BUS':'usb','DEVNAME':'/dev/input/event4'},**changes)
    # AURORA_0615_MODE_TEST
    def test_lock_guard_no_output_change(self):
        for response in [(0,'b true'),(1,'missing'),(0,'invalid')]:
            with patch.object(M,'command',return_value=response) as call:
                self.assertIn('deferred',M.request_landscape());self.assertEqual(call.call_count,1)
    def test_rtl8723bs_readback(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'rtw_ips_mode').write_text('0\n');(p/'rtw_power_mgnt').write_text('0\n')
            self.assertTrue(M.rtl8723bs_state(p)['active']);(p/'rtw_power_mgnt').write_text('1\n');self.assertFalse(M.rtl8723bs_state(p)['active'])
    def test_external_keyboard_full_usb(self):self.assertTrue(M.external_keyboard(self.keyboard()))
    def test_external_keyboard_bluetooth(self):self.assertTrue(M.external_keyboard(self.keyboard(ID_BUS='bluetooth')))
    def test_ignore_virtual_osk(self):self.assertFalse(M.external_keyboard(self.keyboard(ID_BUS='virtual')))
    def test_ignore_power_key_or_mouse(self):self.assertFalse(M.external_keyboard(self.keyboard(ID_INPUT_KEYBOARD='0')))
    def test_ignore_non_event_node(self):self.assertFalse(M.external_keyboard(self.keyboard(DEVNAME='/dev/input/mouse1')))
    def test_usb_ancestry(self):self.assertTrue(M.external_keyboard(self.keyboard(ID_BUS=''),True))
    def test_auto_attach_detach(self):
        self.assertEqual(M.effective_mode('auto',True),'laptop');self.assertEqual(M.effective_mode('auto',False),'tablet')
    def test_manual_override(self):
        self.assertEqual(M.effective_mode('tablet',True),'tablet');self.assertEqual(M.effective_mode('laptop',False),'laptop')
    def test_unknown_and_vm_auto(self):
        self.assertEqual(M.effective_mode('auto',None),'unknown');self.assertEqual(M.effective_mode('auto',True,True),'vm')
        with patch.object(M,'set_bool') as mocked:M.apply_mode('vm',True);mocked.assert_not_called()
    def test_landscape_single_internal(self):
        self.assertEqual(M.landscape_transform('DSI-1 panel\n  Enabled: yes\n  Modes:\n    800x1280 px, 60.000 Hz (current)\n  Transform: normal\n'),('DSI-1','90'))
    def test_landscape_native_and_external(self):
        self.assertIsNone(M.landscape_transform('eDP-1 panel\n  Enabled: yes\n  1280x800 px (current)\n  Transform: normal'))
        self.assertIsNone(M.landscape_transform('HDMI-A-1\n  Enabled: yes\n  800x1280 px (current)\n  Transform: normal'))
        self.assertIsNone(M.landscape_transform('DSI-1 panel\n  Enabled: yes\n  800x1280 px (current)\n  Transform: normal\nHDMI-A-1\n  Enabled: yes'))
    # AURORA_31_TESTS
    def test_landscape_correction_and_reverse(self):
        native='DSI-1 panel\n  Enabled: yes\n  1280x800 px (current)\n  Transform: '
        self.assertEqual(M.landscape_transform(native+'180'),('DSI-1','normal'))
        self.assertEqual(M.landscape_transform(native+'normal',True),('DSI-1','180'))
        self.assertIsNone(M.landscape_transform(native+'180',True))
        portrait=native.replace('1280x800','800x1280')
        self.assertEqual(M.landscape_transform(portrait+'270'),('DSI-1','90'))
        self.assertEqual(M.landscape_transform(portrait+'90',True),('DSI-1','270'))
        self.assertIsNone(M.landscape_transform(portrait+'270',True))
    def test_setting_readback_and_failure(self):
        with patch.object(M,'command',side_effect=[(0,'false'),(0,''),(0,'true')]) as c:
            self.assertEqual(M.set_bool(M.ROT,True),(True,'true'));self.assertEqual(c.call_count,3)
        with patch.object(M,'command',return_value=(1,'schema absent')):
            self.assertEqual(M.set_bool(M.ROT,True),(False,'schema absent'))
    def test_mode_policy_and_manual_vm(self):
        with patch.object(M,'set_bool',return_value=(True,'ok')) as setter,patch.object(M,'request_landscape') as landscape:
            M.apply_mode('tablet');setter.assert_any_call(M.ROT,False);setter.assert_any_call(M.OSK,True);landscape.assert_not_called()
            M.apply_mode('laptop',True);setter.assert_any_call(M.ROT,True);setter.assert_any_call(M.OSK,False);landscape.assert_not_called()
    # AURORA_0616_KEYBOARD_ROTATION_TESTS
    def test_keyboard_attach_never_forces_display_transform(self):
        for bus in ('bluetooth','usb'):
            with self.subTest(bus=bus), patch.object(M,'set_bool',return_value=(True,'ok')) as setter,patch.object(M,'request_landscape') as landscape:
                keyboard=M.external_keyboard(self.keyboard(ID_BUS=bus))
                self.assertTrue(keyboard)
                M.apply_mode(M.effective_mode('auto',keyboard),False)
                setter.assert_any_call(M.ROT,True)
                setter.assert_any_call(M.OSK,False)
                M.apply_mode(M.effective_mode('auto',False),False)
                setter.assert_any_call(M.ROT,False)
                setter.assert_any_call(M.OSK,True)
                landscape.assert_not_called()
    def test_reconciliation_never_changes_transform(self):
        import ast, inspect
        for fn in (M.watch,M.apply_mode):
            tree=ast.parse(inspect.getsource(fn))
            self.assertFalse(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='request_landscape' for n in ast.walk(tree)))
    def test_manual_rotation_is_relative_to_current_transform(self):
        for dimensions in ('1280x800','800x1280'):
            for initial,opposite in (('normal','180'),('180','normal'),('90','270'),('270','90')):
                text=f'DSI-1 panel\n  Enabled: yes\n  {dimensions} px (current)\n  Transform: {initial}'
                self.assertEqual(M.landscape_transform(text,reverse_current=True),('DSI-1',opposite))
        self.assertIsNone(M.landscape_transform('HDMI-A-1\n  Enabled: yes\n  800x1280 px (current)\n  Transform: 90',reverse_current=True))
    def test_explicit_manual_rotation_dryrun_and_readback(self):
        initial='DSI-1 panel\n  Enabled: yes\n  800x1280 px (current)\n  Transform: 270'
        final=initial.replace('270','90')
        with patch.object(M,'rotation_unlocked',return_value=True),patch.object(M,'command',side_effect=[(0,initial),(0,''),(0,''),(0,final)]) as cmd:
            self.assertIn('readback checked',M.request_landscape(reverse_current=True))
            args=['wlr-randr','--output','DSI-1','--transform','90']
            cmd.assert_any_call(args+['--dryrun']);cmd.assert_any_call(args)
        with patch.object(M,'rotation_unlocked',return_value=False),patch.object(M,'command') as cmd:
            self.assertIn('deferred',M.request_landscape(reverse_current=True));cmd.assert_not_called()
    def test_atomic_preferences(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'tabletos'/'device-mode'
            with patch.object(M,'config_path',return_value=p):
                self.assertEqual(M.preference(),'auto');M.atomic_text(p,'tablet\n');self.assertEqual(M.preference(),'tablet')
                M.atomic_text(p,'garbage\n');self.assertEqual(M.preference(),'auto');self.assertEqual(list(p.parent.iterdir()),[p])
    def test_swipes_horizontal_only(self):
        self.assertEqual(UI.modern_swipe_category(0,-120,10,4),1);self.assertEqual(UI.modern_swipe_category(0,120,0,4),3)
        self.assertEqual(UI.modern_swipe_category(0,40,0,4),0);self.assertEqual(UI.modern_swipe_category(0,120,150,4),0)
        self.assertEqual(UI.modern_swipe_category(3,-100,0,4),0)
    def test_egl_selects_only_wayland(self):
        self.assertEqual(H.wayland_egl_driver('Wayland platform:\nEGL driver name: crocus\nX11 platform:\nEGL driver name: swrast'), 'crocus')
        self.assertIsNone(H.wayland_egl_driver('Wayland platform:\neglInitialize failed\nGBM platform:\nEGL driver name: crocus'))
        self.assertIsNone(H.wayland_egl_driver('X11 platform:\nEGL driver name: crocus'))
    def test_software_detection(self):
        for renderer in ('llvmpipe (LLVM 19)','SWRast','softpipe','pixman','lavapipe'):self.assertTrue(H.software_renderer(renderer))
        self.assertFalse(H.software_renderer('Mesa Intel(R) HD Graphics (BYT)'))
    def test_va_capability_requires_decode(self):
        self.assertTrue(H.h264_decode('VAProfileH264Main : VAEntrypointVLD'))
        self.assertFalse(H.h264_decode('VAProfileH264Main : VAEntrypointEncSlice'))
    def test_va_real_decode_progress(self):
        self.assertTrue(H.va_decode_verified(0,'frame=24\nprogress=end\n'))
        for rc,text in [(1,'frame=24\nprogress=end'),(0,'frame=12\nprogress=end'),(0,'frame=24\nprogress=continue')]:self.assertFalse(H.va_decode_verified(rc,text))
    def test_gl_marker(self):
        self.assertEqual(H.gl_result('warning\nTABLETOS_GL_RESULT {"readback_ok":true,"renderer":"crocus"}\n')['renderer'],'crocus')
        self.assertIsNone(H.gl_result('TABLETOS_GL_RESULT garbage'));self.assertIsNone(H.gl_result('no marker'))
    def test_mglru_bit(self):
        self.assertTrue(H.mglru_enabled('0x0007'));self.assertFalse(H.mglru_enabled('0x0006'));self.assertIsNone(H.mglru_enabled(''))
    def test_summary_never_passes_unknown_or_manual(self):
        self.assertEqual(H.health_summary([{'status':'PASS'},{'status':'N/A'}])['status'],'PASS')
        for status in ('WARN','UNKNOWN','MANUAL'):self.assertEqual(H.health_summary([{'status':'PASS'},{'status':status}])['status'],'REVIEW')
        self.assertEqual(H.health_summary([{'status':'MANUAL'},{'status':'FAIL'}])['status'],'FAIL')
    def test_active_safety(self):
        m=400*1024*1024
        self.assertTrue(H.safe_active(m,60,55,False));self.assertTrue(H.safe_active(m,60,None,True))
        for args in [(m,None,80,True),(m,74,100,True),(m,50,12,False),(200*1024*1024,40,100,True),(None,40,100,True)]:self.assertFalse(H.safe_active(*args))
    def test_bundled_video_and_install(self):
        clip=(HERE/'health-h264.mp4').read_bytes();self.assertEqual(clip[4:8],b'ftyp');self.assertLess(len(clip),100000)
        text=(HERE/'install-tablet-experience.sh').read_text()
        for name in ('health-h264.mp4','mode_manager.py','health_gl.py','health_check.py','/etc/xdg/autostart/tabletos-mode.desktop','/usr/share/applications/tabletos-health.desktop'):self.assertIn(name,text)
        self.assertIn('install-tablet-experience.sh',(HERE/'install-graphics.sh').read_text())
    def test_no_default_active_load_or_global_input_capture(self):
        src=(HERE/'health_check.py').read_text();self.assertIn("--active',action='store_true'",src);self.assertIn('hwdownload,format=nv12',src)
        self.assertIn('subprocess.run(args,',src);self.assertNotIn('shell=True',src)
        mode=(HERE/'mode_manager.py').read_text();self.assertIn("monitor.filter_by(subsystem='input')",mode);self.assertNotIn('evdev.InputDevice',mode)
    def test_ci_preserves_boot_and_kernel_cache(self):
        wf=(ROOT/'.github/workflows/build-miix-performance.yml').read_text()
        self.assertIn('test-tablet-experience.py',wf);self.assertIn('health_check.py --smoke-test',wf);self.assertIn('--require-gui',wf)
        self.assertIn('actions/cache/restore@v4',wf);self.assertIn('miix-performance-v0.6.6-',wf)
        self.assertIn('== 0.6.6',(HERE/'gui-probe.sh').read_text())
    def test_mode_install_package_dependencies(self):
        prep=(HERE/'prepare-ci.py').read_text()
        for package in ('python3-pyudev','mesa-utils','vainfo','ffmpeg','iio-sensor-proxy'):self.assertIn(package,prep)
    def test_json_report_written_atomically(self):
        with tempfile.TemporaryDirectory() as t,patch.dict('os.environ',{'XDG_STATE_HOME':t}):
            target=H.save_report({'summary':{'status':'REVIEW'}});self.assertEqual(json.loads(target.read_text())['summary']['status'],'REVIEW')
            self.assertEqual(target.stat().st_mode & 0o777,0o600)

if __name__=='__main__':unittest.main(verbosity=2)
