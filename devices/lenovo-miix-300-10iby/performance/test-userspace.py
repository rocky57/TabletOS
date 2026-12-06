#!/usr/bin/env python3
import json
import pathlib
import socket
import subprocess
import tempfile
import unittest
import sys
import os
import time
import unittest.mock as mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import perf_core as c
import perf_engine as e


class Userspace(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.root = pathlib.Path(self.tmp.name)

    def file(self, path, text):
        f = self.root/path; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text); return f

    # TABLETOS_VT7_HUP_FIX: guard the service fix and shared RC boot policy.
    def test_phosh_vt7_startup_policy(self):
        unit=(HERE/'phosh-vt-start.conf').read_text()
        lines=unit.splitlines()
        self.assertIn('[Service]',lines)
        self.assertEqual([x for x in lines if x.startswith('ExecStartPost=')],['ExecStartPost='])
        self.assertIn('RestartForceExitStatus=SIGHUP',lines)
        fresh=(HERE/'install-graphics.sh').read_text()
        self.assertIn('ExecStartPre=+/usr/bin/chvt 7',fresh)
        self.assertIn('Restart=on-failure',fresh)
        self.assertIn('PAMName=login',fresh)
        self.assertIn('91-tabletos-vt-start.conf',fresh)
        lab=HERE.parents[2]/'tools/phosh-update/lab-image.sh'
        self.assertIn('91-tabletos-vt-start.conf',lab.read_text())
        probe=(HERE/'gui-probe.sh').read_text()
        self.assertIn('User runtime directory or session bus unavailable',probe)
        self.assertIn('TABLETOS_GUI_FAILED',probe)
        self.assertIn('TABLETOS_GUI_OK',probe)
        for path in (HERE/'install-graphics.sh',HERE/'gui-probe.sh',lab):
            subprocess.run(['bash','-n',str(path)],check=True)

    def test_cpu_uses_deltas_not_absolute_ticks(self):
        self.assertEqual(c.cpu_busy((100, 50), (200, 80)), 70)
        self.assertIsNone(c.cpu_busy(None, (200, 80)))
        self.assertIsNone(c.cpu_busy((200, 80), (200, 80)))

    def test_memory_available_and_pressure(self):
        f = self.file('mem','MemTotal: 2048000 kB\nMemAvailable: 100000 kB\nSwapFree: 1024 kB\n')
        self.assertEqual(c.memory(f)['MemAvailable'], 102400000)
        p = self.file('psi','some avg10=12.40 avg60=2.00 avg300=0.01 total=2\nfull avg10=0.20 avg60=0.00 avg300=0.00 total=2\n')
        self.assertEqual(c.psi(p),{'some':12.4,'full':.2})

    def test_zram_no_disk_swap(self):
        f=self.file('swaps','Filename Type Size Used Priority\n/dev/zram0 partition 100 20 100\n')
        self.file('sys/block/zram0/mm_stat','100 40 60 0 0 0 0 0 0')
        self.file('sys/block/zram0/disksize','1024')
        s=c.swap_info(f,self.root/'sys');self.assertTrue(s['zram_only']);self.assertEqual((s['logical'],s['physical'],s['capacity']),(100,60,1024))
        f.write_text(f.read_text()+'/swapfile file 100 0 -2\n')
        self.assertFalse(c.swap_info(f,self.root/'sys')['zram_only'])
        f.write_text('Filename Type Size Used Priority\n'); self.assertFalse(c.swap_info(f,self.root/'sys')['zram_only'])

    def test_detect_only_root_sd(self):
        m=self.file('mountinfo','20 1 179:1 / / rw - ext4 /dev/mmcblk0p1 rw\n')
        self.file('sys/devices/mmcblk0/mmcblk0p1/partition','1'); self.file('sys/devices/mmcblk0/device/type','SD');self.file('sys/devices/mmcblk0/queue/scheduler','[none] bfq')
        d=self.root/'sys/dev/block';d.mkdir(parents=True);(d/'179:1').symlink_to(self.root/'sys/devices/mmcblk0/mmcblk0p1')
        self.assertEqual(c.root_sd(m,self.root/'sys').name,'mmcblk0')
        self.file('sys/devices/mmcblk0/device/type','MMC');self.assertIsNone(c.root_sd(m,self.root/'sys'))
        m.write_text('20 1 254:1 / / rw - ext4 /dev/vda rw\n');self.assertIsNone(c.root_sd(m,self.root/'sys'))

    def test_missing_thermal_sensor_never_boosts(self):
        for profile in ('balanced','turbo'):
            self.assertEqual(c.Policy().decide(profile,100,None,100,True,500,0,True)['effective'],'balanced')

    def test_thermal_hysteresis(self):
        p=c.Policy(); f=lambda t:p.decide('turbo',100,t,90,True,500,0,True)['effective']
        self.assertEqual([f(t) for t in (50,78,72,68,67)],['turbo','eco','eco','eco','turbo'])

    def test_battery_hysteresis(self):
        p=c.Policy();f=lambda b:p.decide('turbo',100,50,b,False,500,0,True)['effective']
        self.assertEqual([f(b) for b in (80,12,18,21,30)],['turbo','eco','eco','balanced','turbo'])

    def test_adaptive_boost_hysteresis_on_ac(self):
        p=c.Policy();f=lambda cpu:p.decide('balanced',cpu,50,80,True,500,0,True)['effective']
        self.assertEqual([f(v) for v in (10,80,60,44)],['balanced','turbo','turbo','balanced'])
        self.assertEqual(p.decide('balanced',100,50,80,False,500,0,True)['effective'],'balanced')

    def test_memory_hysteresis_and_non_zram_fallback(self):
        p=c.Policy();f=lambda ram,psi:p.decide('balanced',40,50,80,True,ram,psi,True)['swappiness']
        self.assertEqual([f(*x) for x in ((600,0),(500,12),(230,1),(400,1))],[110,145,145,110])
        self.assertIsNone(p.decide('balanced',40,50,80,True,80,50,False)['swappiness'])
        self.assertEqual(p.decide('stock',100,80,1,True,50,99,True)['effective'],'stock')

    def test_governor_selection_only_supported(self):
        self.assertEqual(c.governor(['powersave','performance'],'balanced'),'powersave')
        self.assertEqual(c.governor(['ondemand'],'turbo'),'ondemand')
        self.assertIsNone(c.governor(['userspace'],'turbo'))
        self.assertEqual(c.selected_scheduler('none [mq-deadline] bfq'),'mq-deadline')

    def test_missing_sensors(self):
        self.assertIsNone(c.cpu_temperature(self.root)); self.assertEqual(c.power(self.root),(None,None))
        self.file('class/thermal/thermal_zone0/type','acpitz');self.file('class/thermal/thermal_zone0/temp','99000')
        self.file('class/thermal/thermal_zone1/type','soc_dts0');self.file('class/thermal/thermal_zone1/temp','53000')
        self.assertEqual(c.cpu_temperature(self.root),53)
        self.file('class/power_supply/BAT0/type','Battery');self.file('class/power_supply/BAT0/capacity','80')
        self.file('class/power_supply/AC/type','Mains');self.file('class/power_supply/AC/online','1')
        self.assertEqual(c.power(self.root),(80,True))

    def test_tunables_restore_original_on_stock(self):
        f=self.file('knob','100\n');t=e.Tunables();t.apply(f,110);t.apply(f,145);self.assertEqual(c.number(f),145)
        t.restore();self.assertEqual(c.number(f),100);self.assertFalse(t.original)
        t.apply(self.root/'missing',1);self.assertFalse((self.root/'missing').exists())

    def test_peer_credentials(self):
        if not hasattr(socket,'SO_PEERCRED'): self.skipTest('Linux only')
        a,b=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        with a,b:
            self.assertTrue(e.peer_allowed(a,os.getuid()))
            if os.getuid()!=0: self.assertFalse(e.peer_allowed(a,os.getuid()+1))

    def test_client_refuses_invalid_profile_before_ipc(self):
        with self.assertRaises(ValueError):c.set_profile('turbo; rm -rf /')

    def test_state_age(self):
        f=self.file('state','{}')
        with mock.patch.object(c,'STATE',f):
            self.assertIsNone(c.state_read());f.write_text(json.dumps({'monotonic':time.monotonic(),'version':'0.6.6'}));self.assertEqual(c.state_read()['version'],'0.6.6')
            f.write_text(json.dumps({'monotonic':time.monotonic()-60}));self.assertIsNone(c.state_read())

    def test_benchmark_small_and_cleanup(self):
        result=c.benchmark(self.root,size=1024*1024,repeats=3)
        self.assertEqual(len(result),4);self.assertTrue(all(v>0 for v in result.values()));self.assertFalse(list(self.root.iterdir()))

    def test_integrated_release_gate_and_no_eMMC_or_EFI_writes(self):
        s=(HERE/'install-userspace.sh').read_text();k=(HERE/'install-rootfs.sh').read_text();w=(HERE.parents[2]/'.github/workflows/build-miix-performance.yml').read_text()
        for n in ('perf_core.py','perf_engine.py','perf_ui.py','perf_cli.py','tabletos-performance.service','tabletos-performance.desktop'):
            self.assertIn(n,s)
        self.assertIn('install-userspace.sh',k);self.assertIn('ExecStartPre=',s);self.assertIn('state_read()',s)
        self.assertIn('test-userspace.py',w);self.assertIn('--smoke-test',w);self.assertIn('0.6.6',w)
        engine=(HERE/'perf_engine.py').read_text();self.assertNotIn('scaling_max_freq',engine);self.assertNotIn('drop_caches',engine);self.assertNotIn('efibootmgr',engine)
        for f in HERE.glob('perf_*.py'): compile(f.read_text(),str(f),'exec')
        subprocess.run(['bash','-n',str(HERE/'install-userspace.sh')],check=True)

if __name__=='__main__':unittest.main(verbosity=2)
