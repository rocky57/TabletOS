#!/usr/bin/env python3
import json, os, pathlib, signal, tempfile, unittest, zipfile
from unittest.mock import patch, Mock
HERE=pathlib.Path(__file__).resolve().parent;ROOT=HERE.parent
BEGIN='# BEGIN TABLETOS_LOCALSEND_DIAGNOSTICS_V1';END='# END TABLETOS_LOCALSEND_DIAGNOSTICS_V1'
LOCAL=(HERE/'localsend-diagnostics.py').is_file()

def block(p):
    s=p.read_text();return s[s.index(BEGIN):s.index(END)+len(END)]

SOURCE=block(HERE/'localsend-diagnostics.py' if LOCAL else ROOT/'common/tablet-shell/tabletos-update-ui')
NS={};exec(compile(SOURCE,'ls-diagnostics','exec'),NS)

class LocalSendDiagnostics(unittest.TestCase):
    def test_error_tags_and_privacy(self):
        raw='Gtk-CRITICAL: failed\nlibsecret-1.so.0 => not found\nSocketException: Address already in use: 192.168.10.2\nlibfoo.so: undefined symbol: flutter_engine_init\nUnhandled exception\n/home/private/Documents/secret.txt\nprivate@example.com'
        d=NS['ls_error_evidence'](raw)
        for key in ('glib_gtk','missing_library','undefined_symbol','address_in_use','socket','dart_exception','secret_service'):self.assertIn(key,d['tags'])
        self.assertIn('libsecret-1.so.0',d['libraries']);self.assertIn('flutter_engine_init',d['undefined_symbols'])
        self.assertEqual(d['exception_types'],['SocketException'])
        for private in ('192.168.10.2','private','secret.txt','@'):self.assertNotIn(private,json.dumps(d))
        self.assertEqual(NS['ls_error_evidence']('normal output')['tags'],[])
    def test_default_port_not_peer_or_other_port(self):
        data='''udp UNCONN 0 0 0.0.0.0:53317 0.0.0.0:* users:(("localsend_app",pid=4,fd=5))
tcp LISTEN 0 5 [::]:53317 [::]:* users:(("other",pid=2,fd=3))
tcp LISTEN 0 5 0.0.0.0:533170 *:*
tcp ESTAB 0 0 1.2.3.4:6000 9.8.7.6:53317
'''
        self.assertEqual(NS['ls_port_summary'](data),{'tcp':1,'udp':1,'tcp_localsend':0,'udp_localsend':1})
    def test_network_counts_no_addresses(self):
        data=[{'ifname':'lo','flags':['LOOPBACK','UP'],'addr_info':[{'family':'inet','scope':'host','local':'127.0.0.1'}]}, {'ifname':'myprivate','flags':['UP','MULTICAST'],'addr_info':[{'family':'inet','scope':'global','local':'192.168.1.50'}]}]
        with patch.dict(NS,{'ls_run':lambda a,timeout=6:({'rc':0},json.dumps(data)) if a[0]=='ip' else ({'rc':3},'inactive\n')}):d=NS['ls_network']()
        self.assertEqual(d['active_ipv4_interfaces'],1);self.assertEqual(d['multicast_ipv4_interfaces'],1)
        self.assertNotIn('192.168',json.dumps(d));self.assertNotIn('myprivate',json.dumps(d))
    def test_dependency_missing_and_unreadable(self):
        with tempfile.TemporaryDirectory() as td:
            p=pathlib.Path(td)/'localsend_app';p.write_bytes(b'\x7fELF')
            with patch.dict(NS,{'ls_run':lambda a,timeout=6:({'rc':0},'libfoo.so.1 => not found\nlibc.so.6 => /usr/lib/libc.so.6')}):
                d=NS['ls_dependencies'](p)
            self.assertEqual(d[0]['status'],'missing');self.assertEqual(d[0]['missing'],['libfoo.so.1'])
            p.write_text('script');self.assertEqual(NS['ls_dependencies'](p)[0]['status'],'not_elf')
    def test_launch_exit_alive_and_environment(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{'WAYLAND_DISPLAY':'wayland-test','DISPLAY':':42'},clear=False),patch.dict(NS,{'ls_running':lambda p:0,'ls_ports':lambda:{'tcp':0,'udp':0}}):
            p=pathlib.Path(td)/'localsend_app'
            p.write_text('#!/bin/sh\necho "SocketException: address already in use" >&2\nexit 42\n');p.chmod(0o700)
            r=NS['ls_launch'](p,'normal',seconds=.5);self.assertEqual(r['status'],'exited_early');self.assertEqual(r['returncode_before_cleanup'],42);self.assertIn('address_in_use',r['diagnostics']['tags'])
            p.write_text('#!/bin/sh\n[ "$GDK_BACKEND" = x11 ] || exit 3\nexec sleep 30\n')
            r=NS['ls_launch'](p,'x11',seconds=.25);self.assertEqual(r['status'],'alive_at_observation_end');self.assertIsNone(r['returncode_before_cleanup'])
            p.write_text('#!/bin/sh\nkill -TERM $$\n');r=NS['ls_launch'](p,'normal',seconds=.5);self.assertEqual(r['signal'],'SIGTERM')
            p.write_text('#!/bin/sh\n[ "$LIBGL_ALWAYS_SOFTWARE" = 1 ] || exit 3\nexec sleep 30\n');r=NS['ls_launch'](p,'software_gl',seconds=.25);self.assertEqual(r['status'],'alive_at_observation_end')
    def test_never_launch_existing_or_no_graphical_session(self):
        p=pathlib.Path('/opt/localsend_app/localsend_app')
        with patch.dict(NS,{'ls_running':lambda p:1}):self.assertEqual(NS['ls_launch'](p,'normal')['status'],'skipped_existing_or_unknown_process')
        with patch.dict(NS,{'ls_running':lambda p:0}),patch.dict(os.environ,{},clear=True):
            self.assertEqual(NS['ls_launch'](p,'normal')['status'],'skipped_no_graphical_session')
            self.assertEqual(NS['ls_launch'](p,'x11')['status'],'skipped_no_x11_display')
    def test_passive_active_and_bundle(self):
        exe=pathlib.Path('/opt/localsend_app/localsend_app');launch=Mock(side_effect=[{'status':'exited_early','mode':'normal'},{'status':'alive_at_observation_end','mode':'x11'}])
        with patch.object(os,'geteuid',return_value=1000),patch.dict(NS,{'ls_binary':lambda:exe,'ls_running':lambda b:0,'ls_dependencies':lambda b:[], 'ls_network':lambda:{},'ls_ports':lambda:{},'ls_launch':launch,'ls_run':lambda a,timeout=6:({'rc':0},'install ok installed\t1.19.0\tamd64' if a[0]=='dpkg-query' else '')}):
            d=NS['ls_collect'](False);self.assertEqual(d['launches'],[]);launch.assert_not_called();self.assertEqual(d['package']['version'],'1.19.0')
            d=NS['ls_collect'](True);self.assertEqual([x['mode'] for x in d['launches']],['normal','x11']);self.assertEqual(launch.call_count,2)
            with tempfile.TemporaryDirectory() as td,patch.dict(NS,{'ls_collect':lambda active:{'schema':1,'active':active}}):
                path=NS['ls_write_bundle'](td,True)
                with zipfile.ZipFile(path) as z:self.assertEqual(set(z.namelist()),{'localsend.json','README.txt'});self.assertTrue(json.loads(z.read('localsend.json'))['active'])
        with patch.object(os,'geteuid',return_value=0):
            with self.assertRaises(RuntimeError):NS['ls_collect']()
    @unittest.skipIf(LOCAL,'Repository composition runs in Termux/CI')
    def test_exact_repository_integration(self):
        ui=ROOT/'common/tablet-shell/tabletos-update-ui';support=ROOT/'tools/forky/runtime/support-ui.py'
        self.assertEqual(block(ui),block(support));compile(ui.read_text(),str(ui),'exec');compile(support.read_text(),str(support),'exec')
        for t in ("ls_write_bundle(Path(folder)","--localsend-report","ls_test.connect('clicked',ls_clicked)"):
            self.assertIn(t,ui.read_text())
        self.assertIn('localsend_report=ls_collect(active=False)',support.read_text());self.assertIn("z.writestr('localsend.json'",support.read_text())
        for name in ('build-ota.yml','build-forky-ota.yml'):
            s=(ROOT/'.github/workflows'/name).read_text();self.assertIn('python3 tests/test-localsend-diagnostics.py',s)

if __name__=='__main__':unittest.main(verbosity=2)
