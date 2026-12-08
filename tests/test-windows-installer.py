#!/usr/bin/env python3
import hashlib, importlib.util, json, pathlib, struct, tempfile, unittest, uuid
R=pathlib.Path(__file__).resolve().parents[1]
S=importlib.util.spec_from_file_location('manifest',R/'installers/windows/make_manifest.py'); M=importlib.util.module_from_spec(S); S.loader.exec_module(M)
class ManifestTests(unittest.TestCase):
    def test_manifest_binds_image_and_kit(self):
        # Sparse fixture: correct GPT offsets and EXT4 superblock (not a bootable image).
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d); uid=str(uuid.uuid4()); (p/'root-uuid.txt').write_text(uid+'\n')
            vmlinuz=b'kernel'; initrd=b'initrd'; loader=b'fake loader'; h=lambda x:hashlib.sha256(x).hexdigest(); slot=uid+'-test-'+h((h(vmlinuz)+'\n'+h(initrd)+'\n').encode())[:12]; kit=p/'internal-efi-kit/EFI/TabletOS'/slot;kit.mkdir(parents=True)
            (p/'internal-efi-kit/slot.txt').write_text(slot+'\n')
            for name,data in [('vmlinuz',vmlinuz),('initrd.img',initrd),('grubia32.efi',loader),('loader.sha256',(h(loader)+'\n').encode())]: (kit/name).write_bytes(data)
            start=129*2048; length=1024*1024*1024; n=(start*512)+length+1024*1024; raw=p/M.IMAGE
            with raw.open('wb') as f:
                f.truncate(n);g=bytearray(512);g[:8]=b'EFI PART';struct.pack_into('<Q',g,32,n//512-1);struct.pack_into('<QII',g,72,2,128,128);f.seek(512);f.write(g)
                e=bytearray(128);e[:16]=uuid.UUID('0fc63daf-8483-4772-8e79-3d69d8477de4').bytes_le;struct.pack_into('<QQ',e,32,start,start+length//512-1);f.seek(1024+128);f.write(e)
                sb=bytearray(1024);sb[56:58]=b'\x53\xef';sb[104:120]=uuid.UUID(uid).bytes;f.seek(start*512+1024);f.write(sb)
            M.build(p,'raw');(p/(M.IMAGE+'.zst')).write_bytes(b'compressed fixture'); M.build(p,'final');m=json.loads((p/'WINDOWS-INSTALLER.json').read_text());self.assertEqual(m['rootUuid'],uid);self.assertEqual(m['raw']['rootLength'],length);self.assertEqual(m['raw']['rootOffset'],start*512);self.assertEqual(m['files'][str((kit/'vmlinuz').relative_to(p))]['sha256'],h(vmlinuz));self.assertFalse((p/'.windows-raw.json').exists())
            with raw.open('r+b') as f:f.seek(start*512+1024+104);f.write(bytes(16))
            with self.assertRaisesRegex(ValueError,'UUID'): M.raw_info(raw,uid)
    def test_workflow_gates(self):
        w=(R/'.github/workflows/build-system.yml').read_text();self.assertLess(w.index('test-split-boot.sh'),w.index('make_manifest.py" . raw'));self.assertLess(w.index('make_manifest.py" . final'),w.index('name: ${{ steps.identity.outputs.miix_artifact }}'))
        w=(R/'.github/workflows/build-windows-installer.yml').read_text();self.assertIn('win-x64, win-x86',w);self.assertLess(w.index('--self-test'),w.index('actions/upload-artifact'))
    def test_destructive_boundaries(self):
        s=(R/'installers/windows/TabletOSInstaller/Storage.cs').read_text();self.assertIn('!Boot&&!System&&!ReadOnly&&!Offline&&!Protected',s);self.assertIn('Bus=="USB"||Bus=="SD"',s);self.assertLess(s.index('0x90018'),s.index('0x90020'));self.assertIn('Read-back failed',s)
        p=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text();write=p[p.index('void Write(){'):p.index('void InstallRefind(){')];self.assertNotIn('.Validate(',write);self.assertLess(write.index('Shell.Recheck(d)'),write.index('TypedConfirm(d)){Append'));self.assertLess(write.index('TypedConfirm(d)'),write.index('new LockedDisk(d,true'));self.assertNotIn('"flash",',p);self.assertNotIn('"unlock",',p)
        r=(R/'installers/windows/TabletOSInstaller/Refind.cs').read_text();self.assertLess(r.index('var (extent,windows,espGuid)=Inspect(letter,selected,log)'),r.index('card.CheckRootIdentity(p,log)'));self.assertLess(r.index('card.CheckRootIdentity(p,log)'),r.index('if(!confirm('));self.assertLess(r.index('if(!confirm('),r.index('WriteNew(saved,old)'))
    def test_native_disk_io_regression(self):
        storage=(R/'installers/windows/TabletOSInstaller/Storage.cs').read_text();program=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text();refind=(R/'installers/windows/TabletOSInstaller/Refind.cs').read_text()
        for x in ('VirtualAlloc(IntPtr.Zero','VirtualFree(buffer','ReadFile(SafeFileHandle h,IntPtr buffer','WriteFile(SafeFileHandle h,IntPtr buffer','Math.Min(size,last)','Marshal.Copy(IntPtr.Add(buffer,skip),dest,0,count)','ReadAt(start+pos,b,n)','read(512,g,g.Length)','read(1024,entries,entries.Length)','read(r.RootOffset+1024,sb,sb.Length)','e.NativeErrorCode==87','const int small=64*1024','Disk read failed at offset'):
            self.assertIn(x,storage)
        self.assertIn('handle.ProbeRead()',program)
        for case in ('GPT header aligned read window','partial physical tail bounded','native pointer page aligned','logical-sector fallback after Win32 87','persistent read failure remains fatal','aligned write buffer preserves exact data and length'):
            self.assertIn(case,program)
        self.assertLess(refind.index('var (extent,windows,espGuid)=Inspect(letter,selected,log)'),refind.index('card.CheckRootIdentity(p,log)'));self.assertLess(refind.index('card.CheckRootIdentity(p,log)'),refind.index('WriteNew(saved,old)'))
    def test_hidden_esp_native_identity(self):
        r=(R/'installers/windows/TabletOSInstaller/Refind.cs').read_text();s=(R/'installers/windows/TabletOSInstaller/Storage.cs').read_text();p=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text()
        self.assertNotIn('$p=Get-Partition -DriveLetter',r)
        for x in ('MountedEspExtent(letter)','Shell.EspPartitionQuery(extent)','Shell.RequireInternalEsp(extent,esp,selected.Number,windows)','after.Extent==extent&&after.Windows==windows'):
            self.assertIn(x,r)
        for x in ('ParseSingleEspExtent','DeviceIoControl(h,0x560000','BitConverter.ToInt64(buf,16)','BitConverter.ToInt64(buf,24)','Get-Partition -ErrorAction Stop | Where-Object { $_.DiskNumber -eq $n -and $_.Offset -eq $offset }','esp.Number!=selectedNumber','esp.Offset==extent.Offset','esp.Size==extent.Length','windows.DiskNumber==extent.DiskNumber','esp.WindowsDiskNumber==esp.Number','c12a7328-f81f-11d2-ba4b-00a0c93ec93b'):
            self.assertIn(x,s)
        self.assertLess(r.index('after.Extent==extent&&after.Windows==windows'),r.index('WriteNew(saved,old)'))
        for x in ('hidden ESP with no drive letter resolved by physical extent','truncated EFI extent rejected','spanned EFI volume rejected','selected SD cannot be used as EFI even if metadata matches'):
            self.assertIn(x,p)
    def test_installer_version_and_publication(self):
        workflow=(R/'.github/workflows/build-windows-installer.yml').read_text();program=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text();project=(R/'installers/windows/TabletOSInstaller/TabletOSInstaller.csproj').read_text()
        self.assertIn('<Version>0.5.14</Version>',project);self.assertIn('Installer 0.5.14',program)
        self.assertIn('installer-v0.5.14-',workflow);self.assertIn('TabletOS-Installer-v0.5.14-win-$arch.exe',workflow)
        self.assertIn('needs: windows',workflow)
    def test_internal_emmc_reported_as_sd(self):
        storage=(R/'installers/windows/TabletOSInstaller/Storage.cs').read_text();program=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text();refind=(R/'installers/windows/TabletOSInstaller/Refind.cs').read_text()
        guard=storage[storage.index('internal static void RequireInternalEsp'):storage.index('public static string Model')]
        for token in ('esp.WindowsDiskNumber==esp.Number','esp.Number!=selectedNumber','windows.DiskNumber==extent.DiskNumber','!esp.DiskReadOnly&&!esp.DiskOffline','string.Equals(esp.Bus,"SD",StringComparison.OrdinalIgnoreCase)','string.Equals(esp.Bus,"MMC",StringComparison.OrdinalIgnoreCase)','esp.Offset==extent.Offset&&esp.Size==extent.Length'):
            self.assertIn(token,guard)
        self.assertIn('Get-Partition -DriveLetter ($env:SystemDrive.TrimEnd',storage)
        self.assertNotIn('Require(esp.IsSystem',guard)
        self.assertIn('EFI overlaps Windows volume',guard)
        self.assertIn('knownGeometry=extent.Offset==1048576L&&extent.Length==260L*1048576',guard)
        self.assertIn('LockedDisk.WindowsVolumeExtent()',refind)
        self.assertIn('CheckBootFiles(Path.Combine(mount,"EFI"))',refind)
        self.assertIn('Refind.Probe(d,Append)',program)
        self.assertLess(refind.index('Shell.RequireInternalEsp(extent,esp,selected.Number,windows)'),refind.index('return (extent,windows,espGuid)'))
        self.assertLess(refind.index('var after=Inspect(letter,selected,log)'),refind.index('WriteNew(saved,old)'))
        self.assertIn('!Boot&&!System&&!ReadOnly&&!Offline&&!Protected',storage)
        for token in ('Miix internal eMMC reported as SD accepted on Windows disk','internal eMMC reported as SD is NEVER eligible for raw image write','other SD disk rejected even with forged system flags','WindowsDiskNumber=9','DiskBoot=false','DiskReadOnly=true','DiskOffline=true','missing Storage boot flags accepted only with independent native Windows extent','wrong/overlapping native Windows extent rejected even with advisory flags'):
            self.assertIn(token,program)
        self.assertLess(refind.index('card.CheckRootIdentity(p,log)'),refind.index('RecoverMounted(letter,selected,extent,windows,espGuid,old,log,confirm)'))
        self.assertLess(refind.index('card.CheckRootIdentity(p,log)'),refind.index('WriteNew(saved,old)'))
    def test_quick_root_identity_no_full_scan(self):
        storage=(R/'installers/windows/TabletOSInstaller/Storage.cs').read_text();refind=(R/'installers/windows/TabletOSInstaller/Refind.cs').read_text();program=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text()
        quick=storage[storage.index('internal static void CheckRootIdentity'):storage.index('public void Dispose(){foreach')]
        for token in ('read(512,g,g.Length)','read(1024,entries,entries.Length)','read(r.RootOffset+1024,sb,sb.Length)','Selected card root UUID mismatch','Root GPT entry mismatch','full EXT4 scan skipped'):
            self.assertIn(token,quick)
        for token in ('HashRange','RootSha256','IncrementalHash','while(','for('):self.assertNotIn(token,quick)
        self.assertNotIn('HashRange',refind);self.assertEqual(refind.count('card.CheckRootIdentity(p,log)'),2)
        self.assertLess(refind.index('card.CheckRootIdentity(p,log)'),refind.index('RecoverMounted(letter,selected,extent,windows,espGuid,old,log,confirm)'))
        self.assertLess(refind.rindex('card.CheckRootIdentity(p,log)'),refind.index('WriteNew(saved,old)'))
        self.assertIn('HashRange(0,spec.Size,log,"Read-back")==spec.Sha256',storage)
        for token in ('quick SD identity reads only 2048 metadata bytes','changed filesystem contents allowed by identity-only check','quick SD identity rejects wrong UUID','quick SD identity rejects invalid GPT','quick SD identity rejects wrong filesystem magic'):
            self.assertIn(token,program)
    def test_public_installer_update(self):
        u=(R/'installers/windows/TabletOSInstaller/InstallerUpdates.cs').read_text();p=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text()
        for token in ('https://api.github.com/repos/rocky57/TabletOS/releases','https://github.com/rocky57/TabletOS/releases/download/','key.Value.Version.CompareTo(current)<=0','r.GetProperty("draft").GetBoolean()','TabletOS-Installer-v{key.Value.Version}-win-{arch}.exe','SHA256SUMS','a.GetProperty("browser_download_url").GetString()!=Prefix','ExpectedHash','VerifyPe(file,update.Arch)','file.Position=0;Checks.Require(Checks.Hash(file)==expected','FileMode.CreateNew','File.Move(tmp,dest)','if(File.Exists(tmp))File.Delete(tmp)','no same-version or downgrade update','draft, incomplete, duplicate and foreign release assets refused','wrong PE machine rejected','mock HTTP download verified and saved new executable','existing EXE never overwritten','corrupted update rejected and temporary file removed'):
            self.assertIn(token,u)
        for token in ('Authorization','AuthenticationHeaderValue','Process.Start','File.Move(tmp,dest,true)','File.Delete(dest)'):
            self.assertNotIn(token,u)
        self.assertIn('Check installer update',p);self.assertIn('InstallerUpdates.SelfTest(Test)',p);self.assertIn('Environment.Is64BitOperatingSystem?"x64":"x86"',p);self.assertIn('await InstallerUpdates.Download(client,update,dest,Append)',p)
        self.assertIn('Check Miix EFI',p)
    def test_short_refind_compatibility_entry(self):
        r=(R/'installers/windows/TabletOSInstaller/Refind.cs').read_text();s=(R/'installers/windows/TabletOSInstaller/Storage.cs').read_text();p=(R/'installers/windows/TabletOSInstaller/Package.cs').read_text();t=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text()
        for token in ('CompatLoaderName','RenderCompatRefind','TABLETOS-COMPAT','volume '+ '"+guid.ToString','TOSBOOT','RenderRefind(old,slot)','Conflicting existing TabletOS compatibility entry'):
            self.assertIn(token,p)
        for token in ('PartitionGuid=[string]$p.Guid','string? PartitionGuid=null'):self.assertIn(token,s)
        for token in ('aliasExists&&plan.WasPresent&&old.SequenceEqual(next)','EfiCommit.VerifyAlias(alias,','CopyVerified(p,"grubia32.efi",stagedAlias)','File.Move(stagedAlias,alias)','after.EspGuid==espGuid','EfiCommit.VerifyKit(target,specs)','Select TabletOS Miix (repair ...)'):
            self.assertIn(token,r)
        self.assertLess(r.index('WriteNew(saved,old)'),r.index('File.Move(stagedAlias,alias)'));self.assertLess(r.index('File.Move(stagedAlias,alias)'),r.index('EfiCommit.WriteConfig(conf,File.ReadAllBytes(savedNext))'))
        self.assertNotIn('HashRange',r)
        for token in ('short 8.3-compatible loader filename','compatibility stanza uses explicit ESP and short path','legacy config preserved and compatibility stanza idempotent','partial compatibility stanza rejected'):self.assertIn(token,t)
    def test_csharp_name_conflicts(self):
        p=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text()
        self.assertIn('void ValidatePackage(){',p)
        self.assertIn('Btn("Verify package (optional)",ValidatePackage)',p)
        self.assertNotIn('void Validate(){',p)
        self.assertIn('public static int Run(string logPath)',p)
        self.assertEqual(p.count('File.WriteAllLines(logPath,lines)'),2)
        self.assertIn('using(var capturedImage=new MemoryStream())',p)
        self.assertIn('capturedImage.ToArray().SequenceEqual(image)',p)
        self.assertNotIn('public static int Run(string output)',p)
    def test_repair_057(self):
        r=(R/'installers/windows/TabletOSInstaller/Refind.cs').read_text();p=(R/'installers/windows/TabletOSInstaller/Package.cs').read_text();t=(R/'installers/windows/TabletOSInstaller/Program.cs').read_text()
        for token in ('RenderRepairRefind','RepairLoaderName','TABLETOS-REPAIR','VerifyIa32Loader','Modified legacy TabletOS entry','Modified compatibility entry'):
            self.assertIn(token,p)
        self.assertIn('Checks.RenderRepairRefind(Checks.ReadUtf8(old)',(R/'installers/windows/TabletOSInstaller/EfiCommit.cs').read_text())
        self.assertIn('if(exists)EfiCommit.VerifyKit(target,specs)',r)
        self.assertIn('Add / Repair TabletOS Boot',t)
        self.assertIn('repair migrates both old entries',t)
        self.assertIn('repair idempotent and preserves other entries',t)
        self.assertIn('non EFI subsystem rejected',t)
        self.assertLess(r.index('EfiCommit.VerifyAlias(stagedAlias'),r.index('File.Move(stagedAlias,alias)'))
        w=(R/'.github/workflows/build-system.yml').read_text();self.assertLess(w.index('test-refind-boot.sh'),w.index('make_manifest.py" . raw'))
    def test_stage_recovery_058(self):
        c=R/'installers/windows/TabletOSInstaller'; r=(c/'Refind.cs').read_text();p=(c/'Program.cs').read_text();s=(c/'StageRecovery.cs').read_text()
        for token in ('Recover EFI space','StageRecovery.SelfTest(Test)'):self.assertIn(token,p)
        for token in ('StageRecovery.CleanupOwnStage(parent,stageName,log)','StageRecovery.ArchiveAndRemove(root,stages,backup,refs,now,log,Revalidate)','RecoveryReferences(old)','Environment.SystemDirectory','new DriveInfo(mount).AvailableFreeSpace','EfiGate.Acquire()','StageRecovery.ReportDuplicates'):self.assertIn(token,r)
        for token in ('AddMinutes(-10)','FileAttributes.ReparsePoint','Allowed.Contains(n)','references.Contains(name','Same(s,Inspect','revalidate?.Invoke()','Directory.Delete(path,false)','Duplicate content:','report only','verified backup before staging cleanup','changed EFI configuration blocks deletion after backup','duplicates and active alias reported without deletion'):self.assertIn(token,s)
        self.assertLess(s.index('revalidate?.Invoke()'),s.index('File.Delete(source)'))
        self.assertLess(s.index('HashFile(destination)==hashes[destination]'),s.index('File.Delete(source)'))
        self.assertNotIn('Directory.Delete(path,true)',s)
    def test_cancel_ui_and_close(self):
        c=R/'installers/windows/TabletOSInstaller';p=(c/'Program.cs').read_text();o=(c/'OperationCancel.cs').read_text()
        for token in ('Cancel / Stop','root.Controls.Add(statusRow,0,2)','cancelOperation.Click','RequestCancel(true)','activeOperation.CancelAsync()','OperationCancel.Use(cancellation.Token)','catch(OperationCanceledException) when(cancellation.IsCancellationRequested)','BeginInvoke(new Action(Close))','OperationCancel.SelfTest(Test)'):self.assertIn(token,p)
        self.assertIn('tabs.Enabled=false;cancelOperation.Enabled=true',p)
        self.assertNotIn('Thread.Abort',p+o)
        self.assertNotIn('Environment.Exit(',p+o)
        self.assertLess(p.index('activeOperation=null;busy=false'),p.index('BeginInvoke(new Action(Close))'))
    def test_cancel_stream_and_http(self):
        c=R/'installers/windows/TabletOSInstaller';o=(c/'OperationCancel.cs').read_text();p=(c/'Package.cs').read_text();u=(c/'InstallerUpdates.cs').read_text()
        for token in ('AsyncLocal<CancellationToken>','Token.ThrowIfCancellationRequested()','CreateLinkedTokenSource(Token)','CancelAfter(TimeSpan.FromSeconds(60))','ReadAsync(buffer,idle.Token)','cancelled copy writes no new bytes','cancellation does not leak to next operation'):self.assertIn(token,o)
        for code in (p,u):
            self.assertIn('OperationCancel.ReadHttp(',code);self.assertIn('HttpCompletionOption.ResponseHeadersRead,OperationCancel.Token',code);self.assertIn('OperationCancel.Check();File.Move(tmp,dest)',code);self.assertIn('if(File.Exists(tmp))File.Delete(tmp)',code)
        self.assertIn('while(pos<spec.Size){OperationCancel.Check()',p)
        self.assertIn('cancelled update removes partial and publishes no executable',u)
    def test_cancel_storage_and_efi_safety(self):
        c=R/'installers/windows/TabletOSInstaller';s=(c/'Storage.cs').read_text();r=(c/'Refind.cs').read_text();a=(c/'StageRecovery.cs').read_text()
        for token in ('while(!p.WaitForExit(100))','OperationCancel.Delay(1000)','Flush after cancellation failed','Card is NOT verified','catch(OperationCanceledException)'):self.assertIn(token,s)
        self.assertLess(r.index('using var commit=OperationCancel.FinishSafely()'),r.index('Directory.Move(stage,target)'))
        self.assertIn('using(OperationCancel.FinishSafely())StageRecovery.CleanupOwnStage',r)
        self.assertEqual(r.count('using(OperationCancel.FinishSafely())Shell.Run(mountvol,new[]{letter+":","/d"})'),3)
        self.assertLess(r.index('using var commit=OperationCancel.FinishSafely()'),r.index('EfiCommit.WriteConfig(conf,File.ReadAllBytes(savedNext))'))
        self.assertLess(a.index('revalidate?.Invoke()'),a.index('using var commit=OperationCancel.FinishSafely()'));self.assertLess(a.index('using var commit=OperationCancel.FinishSafely()'),a.index('File.Delete(source)'))
    def test_efi_transaction_reuses_verified_stage(self):
        c=R/'installers/windows/TabletOSInstaller';r=(c/'Refind.cs').read_text();e=(c/'EfiCommit.cs').read_text()
        for token in ('FindStage(parent,specs,plan.Stamp,log)','FindAlias(alias,specs["grubia32.efi"],stageStamp,log)','exists||stage!=null?0','if(!exists&&stage==null)','if(!aliasExists&&stagedAlias==null)','EfiCommit.BackupFile(Path.Combine(stage??target,n)','EfiCommit.ProtectPendingStages'):
            self.assertIn(token,r)
        self.assertLess(r.index('EfiCommit.BackupFile(Path.Combine(stage??target,n)'),r.index('Directory.Move(stage,target)'))
        self.assertIn('Checks.Hash(f)==spec.Sha256',e);self.assertIn('Checks.VerifyLoaderFile',e)
        self.assertIn('corrupt pending kit never promoted',e);self.assertIn('ambiguous matching stages require explicit recovery pair',e)
    def test_efi_transaction_direct_config_and_recovery(self):
        c=R/'installers/windows/TabletOSInstaller';r=(c/'Refind.cs').read_text();e=(c/'EfiCommit.cs').read_text();p=(c/'Program.cs').read_text()
        self.assertNotIn('File.Move(tmp,conf,true)',r);self.assertIn('FileMode.Create,FileAccess.Write,FileShare.None',e);self.assertIn('f.Flush(true)',e)
        self.assertIn('next.SequenceEqual(rendered)',e);self.assertIn('ConfigUnchanged(conf,plan)',r);self.assertIn('EfiCommit.RestoreConfig(conf,plan,log)',r)
        self.assertIn('wrong ZIP cannot recover missing config',e);self.assertIn('partial config write rolls back to original',e);self.assertIn('unexpected config is never overwritten by rollback',e)
        self.assertIn('EfiCommit.SelfTest(Test)',p);self.assertIn('Missing refind.conf: use matching ZIP',r)
    def test_efi_transaction_requires_remount_readback(self):
        c=R/'installers/windows/TabletOSInstaller';r=(c/'Refind.cs').read_text();e=(c/'EfiCommit.cs').read_text();s=(c/'Storage.cs').read_text()
        remount=r[r.index('void ReopenAndVerify'):r.index('if(alreadyInstalled)')]
        for token in ('FlushMountedEsp(letter,extent,log)','reopened.Extent==extent&&reopened.Windows==windows&&reopened.EspGuid==espGuid','EfiCommit.VerifyFinal(target,alias,conf,specs,expected)','COMMITTED FILES VERIFIED'):
            self.assertIn(token,remount)
        self.assertLess(remount.index('"/d"'),remount.index('"/s"'));self.assertLess(remount.index('EfiCommit.VerifyFinal'),remount.index('COMMITTED FILES VERIFIED'))
        self.assertLess(r.rindex('ReopenAndVerify(next)'),r.index('TabletOS boot entry installed and verified after remount'))
        self.assertIn('missing final loader prevents success',e);self.assertIn('MountedEspExtent(letter)==expected',s);self.assertIn('EFI COMMIT NOT VERIFIED',r)
    def test_release_catalogue_ui_and_channels(self):
        c=R/'installers/windows/TabletOSInstaller';p=(c/'Program.cs').read_text();g=(c/'Package.cs').read_text();t=(c/'ReleaseCatalogueTests.cs').read_text()
        for token in ('Performance / Aurora (recommended)','Classic Edition','All published Miix releases','channel.SelectedIndex=0','Latest published Performance / Aurora','Latest published Classic','Latest published Forky (experimental)','Forky 0.7+ (experimental)','Shown+=(_,_)=>RefreshReleases()','No automatic channel fallback','Download selected','Selected ZIP:','ReleaseCatalogueTests.SelfTest(Test)'):
            self.assertIn(token,p)
        for token in ('miix(?:-performance|-forky)?-v','channel==2||(channel==3?r.Forky:!r.Forky&&r.Performance==(channel==0))','Forky never silently crosses channels','missing Forky build identity rejected','Forky public API and selected manifest read successfully','OrderByDescending(r=>r.Key)','r.GetProperty("draft").GetBoolean()','a.GetProperty("state").GetString()!="uploaded"','release catalogue rejects drafts','missing performance never silently falls back'):
            self.assertIn(token,g+t)
        self.assertIn('if(releases.SelectedItem is not MiixRelease release)',p)
        self.assertIn('Latest versions: unavailable',p)
    def test_release_catalogue_manifest_pin_and_verification(self):
        c=R/'installers/windows/TabletOSInstaller';p=(c/'Program.cs').read_text();g=(c/'Package.cs').read_text();t=(c/'ReleaseCatalogueTests.cs').read_text()
        for token in ('ValidateReleaseIdentity(release,index)','build.ImageVersion==release.Key.Version.ToString()','build.RunId==release.Key.Run','build.BuildAttempt==release.Key.Attempt','release.Assets.Count==index.Parts.Length+1','Release index size/digest mismatch','Release/image build identity mismatch','Release ZIP checksum mismatch'):
            self.assertIn(token,g)
        d=p[p.index('void Download(){'):p.index('void UpdateInstaller()')]
        self.assertLess(d.index('GitHub.ReadIndex(client,release)'),d.index('Confirm("Download '));self.assertLess(d.index('Confirm("Download '),d.index('GitHub.Download(client,release,index,path,Append)'))
        for token in ('wrong image version rejected','wrong run rejected','wrong attempt rejected','missing performance build identity rejected','wrong published part size rejected','wrong published part digest rejected','corrupt index rejected before ZIP download'):
            self.assertIn(token,t)
    def test_local_package_merge_integration(self):
        c=R/'installers/windows/TabletOSInstaller';p=(c/'Program.cs').read_text();g=(c/'Package.cs').read_text();t=(c/'ReleaseCatalogueTests.cs').read_text()
        self.assertIn('Open package / parts...',p);self.assertIn('GitHub.IndexForPart(input)',p);self.assertIn('GitHub.MergeLocal(index,dest,Append)',p)
        m=g[g.index('internal static string MergeLocal'):g.index('public static async Task Download')]
        self.assertIn('ValidateIndex(index)',g);self.assertIn('Part checksum mismatch',m);self.assertIn('Combined ZIP checksum mismatch',m);self.assertIn('Equals(package.M.Build,index.Build)',m)
        self.assertLess(m.index('Combined ZIP checksum mismatch'),m.index('File.Move(tmp,dest)'));self.assertNotIn('File.Move(tmp,dest,true)',m)
        self.assertIn('local parts merge exact canonical ZIP',t);self.assertIn('corrupt local part never commits ZIP',t)
    def test_manager_vm_integration(self):
        c=R/'installers/windows/TabletOSInstaller';p=(c/'Program.cs').read_text();proj=(c/'TabletOSInstaller.csproj').read_text()
        self.assertIn('LogicalName="TabletOS.VirtualLab.py"',proj)
        method=p[p.index('void RunVirtualLab(){'):p.index('void ValidatePackage(){')]
        for item in ('if(Shell.Admin)','GetManifestResourceStream("TabletOS.VirtualLab.py")','si.ArgumentList.Add(path)','child.Kill(true)','WaitForExitAsync(OperationCancel.Token)'):
            self.assertIn(item,method)
        self.assertNotIn('LockedDisk',method);self.assertNotIn('Refind.Install',method)
    def test_replace_old_boot_transaction_order(self):
        c=R/'installers/windows/TabletOSInstaller';r=(c/'Refind.cs').read_text();e=(c/'EfiReplacement.cs').read_text()
        for token in ('Replace existing TabletOS boot?', 'EfiReplacement.PrepareIncoming(p,archive,incoming)', 'EfiReplacement.Commit(efi,conf,replacement', 'free+replacement.Bytes>=required', 'LockedDisk.WindowsVolumeExtent()==windows', 'refreshed.Old.SequenceEqual(replacement.Old)'):
            self.assertIn(token,r)
        commit=e[e.index('internal static void Commit('):e.index('internal static Entry[] Incoming(')]
        self.assertLess(commit.index('WriteNew(Path.Combine(backup,"transaction.json")'),commit.index('revalidate();'))
        self.assertLess(commit.index('revalidate();'),commit.index('File.Delete(At(efi,e.Relative))'))
        self.assertLess(commit.index('VerifyEntries(oldRoot,plan.Old)'),commit.index('File.Delete(At(efi,e.Relative))'))
        self.assertLess(commit.index('File.Delete(At(efi,e.Relative))'),commit.index('Actual free space insufficient'))
        self.assertLess(commit.index('VerifyEntries(efi,incoming);EfiCommit.WriteConfig(conf,plan.Final)'),commit.index('committed.txt'))
        self.assertIn('plan.Old.All(e=>!Present(At(efi,e.Relative)))',commit)
        self.assertIn('rolled-back.txt',commit)
    def test_replace_ownership_and_references(self):
        c=R/'installers/windows/TabletOSInstaller';e=(c/'EfiReplacement.cs').read_text();p=(c/'Program.cs').read_text()
        for token in ('SlotPattern.IsMatch', 'Slot kernel/initrd fingerprint mismatch', 'Slot GRUB fingerprint mismatch', 'EfiCommit.VerifyKit(kit,specs)', 'EfiCommit.VerifyAlias(path', 'Modified managed boot entry', 'Custom or external boot reference', 'Unrecognized alias with matching GRUB bytes', 'FileAttributes.ReparsePoint', 'Short loader name collision', 'rEFInd include directive'):
            self.assertIn(token,e)
        self.assertIn('EfiReplacement.SelfTest(Test);',p)
        for name in ('failure after deletion restores original files and config','failed final remount removes new kit and restores old files and config','external reference protects old kit and alias','unrecognized extra file protects old slot','external include blocks replacement','successful replacement keeps only current verified kit and Windows backup'):
            self.assertIn(name,e)
        commit=e[e.index('internal static void Commit('):e.index('internal static Entry[] Incoming(')]
        self.assertNotIn('Directory.Delete(dir,true)',commit)
        self.assertIn('DeleteCreated(At(efi,e.Relative)',commit)
        self.assertIn('CheckRollbackConfig(conf,plan)',commit)
if __name__=='__main__':unittest.main(verbosity=2)
