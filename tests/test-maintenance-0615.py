#!/usr/bin/env python3
"""Portable maintenance policy tests: no disks, root, network or real APT."""
import copy, importlib.machinery, importlib.util, pathlib, tempfile, unittest, subprocess
from unittest.mock import patch
R=pathlib.Path(__file__).resolve().parents[1]
loader=importlib.machinery.SourceFileLoader('maintenance_ota',str(R/'common/tablet-shell/tabletos-update'))
spec=importlib.util.spec_from_loader('maintenance_ota',loader);O=importlib.util.module_from_spec(spec);loader.exec_module(O)
D='/dev/mmcblk2';TOTAL=60600000;U='11111111-2222-3333-4444-555555555555'

def layout(size=9000000):
    return {'partitiontable':{'label':'gpt','device':D,'unit':'sectors','sectorsize':512,'id':U,'partitions':[
        {'node':D+'p1','start':2048,'size':262144,'type':O.SD_ESP,'uuid':U},
        {'node':D+'p2','start':264192,'size':size,'type':O.SD_LINUX,'uuid':'99999999-2222-3333-4444-555555555555'}]}}

def identity(size=9000000):
    return {'disk':D,'part':D+'p2','uuid':U,'majmin':'179:770','disk_sectors':TOTAL,'kernel_start':264192,'kernel_size':size}

class Maintenance(unittest.TestCase):
    def test_only_real_sd_partition2(self):
        self.assertEqual(O.sd_names('mmcblk2p2','2','SD'),(D,D+'p2'))
        for args in [('mmcblk1p2','2','MMC'),('mmcblk2p1','1','SD'),('vda2','2','SD'),('sda2','2','SD'),('mmcblk2','2','SD')]:
            with self.assertRaises(O.UnsafeSD):O.sd_names(*args)
    def test_gpt_layout(self):
        result=O.sd_layout(layout(),D,TOTAL);self.assertEqual(result['start'],264192);self.assertGreater(result['gap'],40000000)
    def test_unsafe_layouts(self):
        for mutate in [lambda t:t.update(label='dos'),lambda t:t.update(device='/dev/mmcblk1'),lambda t:t.update(sectorsize=4096),lambda t:t['partitions'].append(t['partitions'][0]),lambda t:t['partitions'][1].update(start=300000),lambda t:t['partitions'][0].update(type=O.SD_LINUX),lambda t:t['partitions'][1].update(size=TOTAL)]:
            item=layout();mutate(item['partitiontable'])
            with self.assertRaises(O.UnsafeSD):O.sd_layout(item,D,TOTAL)
    def test_valid_growth_and_kernel_readback(self):
        old=O.sd_layout(layout(),D,TOTAL);size=TOTAL-264192-33;new=O.sd_layout(layout(size),D,TOTAL)
        O.sd_verify_growth(identity(),old,identity(size),new)
        with self.assertRaises(RuntimeError):O.sd_verify_growth(identity(),old,identity(),new)
    def test_esp_and_uuid_unchanged(self):
        old=O.sd_layout(layout(),D,TOTAL);size=TOTAL-264192-33;data=layout(size);data['partitiontable']['partitions'][0]['uuid']='aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee';new=O.sd_layout(data,D,TOTAL)
        with self.assertRaises(O.UnsafeSD):O.sd_verify_growth(identity(),old,identity(size),new)
        data=layout(size);new=O.sd_layout(data,D,TOTAL);after=identity(size);after['uuid']='different'
        with self.assertRaises(O.UnsafeSD):O.sd_verify_growth(identity(),old,after,new)
    def test_filesystem_extent(self):
        self.assertEqual(O.sd_fs_extent('Block count: 100\nBlock size: 4096\n'),(409600,4096))
        for s in ('','Block count: 0\nBlock size: 4096','Block count: 100\nBlock size: 17'):
            with self.assertRaises(RuntimeError):O.sd_fs_extent(s)
    def test_nochange_and_error(self):
        with patch.object(O.subprocess,'run',return_value=subprocess.CompletedProcess([],1,'NOCHANGE: no space')) as r:
            self.assertFalse(O.sd_growpart(D,True));self.assertEqual(r.call_args.args[0],['/usr/bin/growpart','-N',D,'2'])
        with patch.object(O.subprocess,'run',return_value=subprocess.CompletedProcess([],2,'FAILED')):
            with self.assertRaises(RuntimeError):O.sd_growpart(D)
    def test_auto_unsafe_never_writes(self):
        with patch.object(O,'sd_identity',side_effect=O.UnsafeSD('eMMC')),patch.object(O,'sd_prepare') as p,patch.object(O,'sd_growpart') as g,patch.object(O,'command') as c:
            O.sd_expand(True);p.assert_not_called();g.assert_not_called();c.assert_not_called()
    def test_auto_unknown_power_never_writes(self):
        with patch.object(O,'sd_identity',return_value=identity()),patch.object(O,'sd_power_ok',return_value=False),patch.object(O,'sd_prepare') as p,patch.object(O,'sd_growpart') as g:
            O.sd_expand(True);p.assert_not_called();g.assert_not_called()
    def test_resume_resize_without_gpt_write(self):
        size=TOTAL-264192-33;state=identity(size);snap=(state,O.sd_layout(layout(size),D,TOTAL));part_bytes=size*512;blocks=part_bytes//4096
        with tempfile.TemporaryDirectory() as d,patch.object(O,'SD_MARKER',pathlib.Path(d)/'done'),patch.object(O,'sd_identity',return_value=state),patch.object(O,'sd_power_ok',return_value=True),patch.object(O,'sd_prepare'),patch.object(O,'sd_snapshot',return_value=snap),patch.object(O,'sd_growpart') as grow,patch.object(O,'command',side_effect=[f'Block count: {blocks//2}\nBlock size: 4096\n',None,f'Block count: {blocks}\nBlock size: 4096\n',None]) as c:
            O.sd_expand(True);grow.assert_not_called();self.assertIn(['/usr/sbin/resize2fs',D+'p2'],[x.args[0] for x in c.call_args_list]);self.assertEqual(O.SD_MARKER.read_text().strip(),U)
    def test_full_growth_sequence(self):
        initial=identity();old=(initial,O.sd_layout(layout(),D,TOTAL));size=TOTAL-264192-33;after=identity(size);new=(after,O.sd_layout(layout(size),D,TOTAL));blocks=size*512//4096
        with tempfile.TemporaryDirectory() as d,patch.object(O,'SD_MARKER',pathlib.Path(d)/'done'),patch.object(O,'sd_identity',return_value=initial),patch.object(O,'sd_power_ok',return_value=True),patch.object(O,'sd_prepare'),patch.object(O,'sd_snapshot',side_effect=[old,old,old,new,new]),patch.object(O,'sd_growpart',return_value=True) as g,patch.object(O,'command',side_effect=['Block count: 100000\nBlock size: 4096\n',None,f'Block count: {blocks}\nBlock size: 4096\n',None]) as c:
            O.sd_expand(True);self.assertEqual([x.args for x in g.call_args_list],[(D,True),(D,)])
            self.assertIn(['/usr/sbin/resize2fs',D+'p2'],[x.args[0] for x in c.call_args_list]);self.assertEqual(O.SD_MARKER.read_text().strip(),U)
    def test_post_grow_stale_kernel_no_resize(self):
        initial=identity();old=(initial,O.sd_layout(layout(),D,TOTAL));size=TOTAL-264192-33;stale=(initial,O.sd_layout(layout(size),D,TOTAL))
        with patch.object(O,'sd_identity',return_value=initial),patch.object(O,'sd_power_ok',return_value=True),patch.object(O,'sd_prepare'),patch.object(O,'sd_snapshot',side_effect=[old,old,old,stale]),patch.object(O,'sd_growpart',return_value=True),patch.object(O,'command') as c:
            with self.assertRaises(RuntimeError):O.sd_expand(True)
            c.assert_not_called()
    def test_battery_guard(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d);bat=p/'BAT0';bat.mkdir();(bat/'type').write_text('Battery\n');(bat/'capacity').write_text('29\n');self.assertFalse(O.sd_power_ok(p))
            (bat/'capacity').write_text('30\n');self.assertTrue(O.sd_power_ok(p));(bat/'capacity').write_text('0\n');ac=p/'AC';ac.mkdir();(ac/'type').write_text('Mains\n');(ac/'online').write_text('1\n');self.assertTrue(O.sd_power_ok(p))
    def test_failed_grow_never_resizes(self):
        state=identity();snap=(state,O.sd_layout(layout(),D,TOTAL))
        with patch.object(O,'sd_identity',return_value=state),patch.object(O,'sd_power_ok',return_value=True),patch.object(O,'sd_prepare'),patch.object(O,'sd_snapshot',return_value=snap),patch.object(O,'sd_growpart',side_effect=[True,RuntimeError('failed')]),patch.object(O,'command') as c:
            with self.assertRaises(RuntimeError):O.sd_expand(True)
            c.assert_not_called()
    def test_wifi_options_and_conflict(self):
        seen=O.wifi_effective_options('options r8723bs rtw_ips_mode=0 rtw_power_mgnt="0"\noptions r8723bs rtw_ips_mode=1\noptions unrelated rtw_power_mgnt=1')
        self.assertEqual(seen,{'rtw_ips_mode':{'0','1'},'rtw_power_mgnt':{'0'}})
        with patch.object(O,'performance_image',return_value=True),patch.object(O,'command',side_effect=['rtw_ips_mode:int\nrtw_power_mgnt:int','options r8723bs rtw_ips_mode=1']),patch.object(O,'brave_new_file') as write,patch.object(O,'confirm') as confirm:
            with self.assertRaises(RuntimeError):O.wifi_driver_apply()
            write.assert_not_called();confirm.assert_not_called()
    def test_wifi_existing_manual_config_preserved(self):
        with patch.object(O,'performance_image',return_value=True),patch.object(O,'command',side_effect=['rtw_ips_mode:int\nrtw_power_mgnt:int','options r8723bs rtw_ips_mode=0 rtw_power_mgnt=0']),patch.object(O,'brave_new_file') as write,patch.object(O,'wifi_driver_report'),patch.object(O,'confirm') as confirm:
            O.wifi_driver_apply();write.assert_not_called();confirm.assert_not_called()
    def test_wifi_confirmed_create_only(self):
        with tempfile.TemporaryDirectory() as d,patch.object(O,'WIFI_CONFIG',pathlib.Path(d)/'wifi.conf'),patch.object(O,'performance_image',return_value=True),patch.object(O,'command',side_effect=['rtw_ips_mode:int\nrtw_power_mgnt:int','','','options r8723bs rtw_ips_mode=0 rtw_power_mgnt=0']) as cmd,patch.object(O,'wifi_driver_report'),patch.object(O,'confirm'):
            O.wifi_driver_apply();self.assertEqual(O.WIFI_CONFIG.read_bytes(),O.WIFI_CONFIG_DATA)
            self.assertTrue(all(x.args[0][0] in ('/usr/sbin/modinfo','/usr/sbin/modprobe') for x in cmd.call_args_list))
    def test_wifi_runtime(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d);(root/'rtw_ips_mode').write_text('0\n');self.assertEqual(O.wifi_driver_values(root),{'rtw_ips_mode':'0','rtw_power_mgnt':None})
    def test_clean_cache_only_and_failure_nonfatal(self):
        with patch.object(O,'command',side_effect=subprocess.CalledProcessError(1,['apt-get'])) as c:
            O.clean_apt_cache();c.assert_called_once_with(['/usr/bin/apt-get','clean'])
    def test_channel(self):
        tag='ota-performance-v0.6.15';names=('TabletOS-Shell_0.6.15_all.deb','SHA256SUMS')
        release={'tag_name':tag,'draft':False,'assets':[{'name':n,'state':'uploaded','size':20,'browser_download_url':O.asset_url(tag,n)} for n in names]}
        self.assertEqual(O.choose_release([release],'0.6.14',True)['version'],'0.6.15');self.assertIsNone(O.choose_release([release],'0.6.14',False))

if __name__=='__main__':unittest.main(verbosity=2)
