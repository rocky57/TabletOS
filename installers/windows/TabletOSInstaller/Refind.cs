using System.Text;
using System.Text.RegularExpressions;

namespace TabletOS;
static class Refind {
    public static bool IsMiix(string model)=>Regex.IsMatch(model,@"\bMIIX[ -]+300[ -]+10IBY\b",RegexOptions.IgnoreCase)&&model.Contains("LENOVO",StringComparison.OrdinalIgnoreCase);
    static void WriteNew(string path,byte[] bytes){using var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None);f.Write(bytes);f.Flush(true);}
    static void CopyVerified(Package p,string name,string path){using(var input=p.Open(p.Kit+name))using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){OperationCancel.Copy(input,output);output.Flush(true);}using var s=File.OpenRead(path);Checks.Require(Checks.Hash(s)==p.M.Files[p.Kit+name].Sha256,"ESP copy checksum mismatch: "+name);}
    static void CheckMachine(){
        Checks.Require(Shell.Admin,"Run as Administrator");var model=Shell.Model();Checks.Require(IsMiix(model),"Automatic rEFInd setup is restricted to Lenovo Miix 300-10IBY. Use Linux Install-TabletOS-Miix.sh if detection fails.");
        Checks.Require(Shell.PS("Confirm-SecureBootUEFI").Trim().Equals("False",StringComparison.OrdinalIgnoreCase),"Secure Boot must already be disabled. No firmware settings changed.");
    }
    static char FreeLetter(){var existing=DriveInfo.GetDrives().Select(d=>d.Name[0]).ToHashSet();char letter=Enumerable.Range('D',23).Select(i=>(char)i).Reverse().FirstOrDefault(c=>!existing.Contains(c));Checks.Require(letter!='\0',"No free drive letter");return letter;}
    static void CheckBootFiles(string efi){var dir=Path.Combine(efi,"refind");Checks.Require(File.Exists(Path.Combine(dir,"refind.conf"))&&File.Exists(Path.Combine(dir,"refind_ia32.efi"))&&Directory.Exists(Path.Combine(efi,"ubuntu"))&&File.Exists(Path.Combine(efi,"Microsoft","Boot","bootmgfw.efi")),"Expected rEFInd IA32, Ubuntu and Windows boot files not found. No changes.");}
    static (VolumeExtent Extent,VolumeExtent Windows,Guid? EspGuid) Inspect(char letter,Disk selected,Action<string> log){
        var extent=LockedDisk.MountedEspExtent(letter);
        log($"EFI mount {letter}: physical disk {extent.DiskNumber}, offset {extent.Offset}, length {extent.Length}");
        var windows=LockedDisk.WindowsVolumeExtent();
        log($"Native Windows volume: disk {windows.DiskNumber}, offset {windows.Offset}, length {windows.Length}");
        var esp=Shell.ParseEspIdentity(Shell.PS(Shell.EspPartitionQuery(extent)));
        log("EFI identity: "+Shell.EspDetails(extent,esp,windows,selected.Number));
        Shell.RequireInternalEsp(extent,esp,selected.Number,windows);
        if(!esp.IsSystem||!esp.DiskSystem||!esp.DiskBoot)log("Storage provider system/boot flags incomplete; verified by native Windows/EFI extents and GPT identity instead.");
        string mount=letter+@":\";CheckBootFiles(Path.Combine(mount,"EFI"));
        log($"Internal system EFI verified: disk {esp.Number}, {esp.Bus}, {esp.Size/1048576} MiB; free {new DriveInfo(mount).AvailableFreeSpace/1048576} MiB");
        Guid? espGuid=Guid.TryParse(esp.PartitionGuid,out var parsedGuid)&&parsedGuid!=Guid.Empty?parsedGuid:null;
        log(espGuid.HasValue?"rEFInd explicit ESP partition GUID: "+espGuid.Value.ToString("D"):"ESP GUID unavailable; compatibility entry uses rEFInd's own ESP.");
        return (extent,windows,espGuid);
    }
    static void ReportBootPaths(string efi,Action<string> log){
        var root=Path.Combine(efi,"TabletOS");
        if(Directory.Exists(root))foreach(var slotDir in Directory.EnumerateDirectories(root).Take(32)){
            var loader=Path.Combine(slotDir,"grubia32.efi");
            if(!File.Exists(loader))log("Boot slot without GRUB: "+slotDir);
            else {using var f=File.OpenRead(loader);log("Original GRUB: "+loader+"; bytes="+f.Length+"; SHA256="+Checks.Hash(f));}
            var slot=Path.GetFileName(slotDir);
            if(!Regex.IsMatch(slot,@"^[0-9a-f-]{36}-[A-Za-z0-9.+~_-]{1,100}$"))continue;
            var alias=Path.Combine(efi,"TOSBOOT",Checks.CompatLoaderName(slot));
            if(File.Exists(alias)){using var copy=File.OpenRead(alias);log("Short GRUB: "+alias+"; bytes="+copy.Length+"; SHA256="+Checks.Hash(copy));}
            else log("Short GRUB not installed: "+alias);
            var repair=Path.Combine(efi,"TOSBOOT",Checks.RepairLoaderName(slot));
            if(File.Exists(repair)){using var copy=File.OpenRead(repair);log("Repair GRUB: "+repair+"; bytes="+copy.Length+"; SHA256="+Checks.Hash(copy));try{copy.Position=0;Checks.VerifyIa32Loader(copy);log("Repair GRUB PE32/IA32 EFI header OK");}catch(InvalidDataException ex){log("Repair GRUB header invalid: "+ex.Message);}}
            else log("Repair GRUB not installed: "+repair);
        }
        var conf=Path.Combine(efi,"refind","refind.conf");
        foreach(var line in File.ReadLines(conf).Where(x=>x.Contains("TABLETOS-REPAIR")||x.Contains("TABLETOS-COMPAT")||x.Contains("TabletOS Miix (compat")||x.Contains(@"\EFI\TOSBOOT\")||x.Contains(@"\EFI\TabletOS\")).Take(128))log("rEFInd config: "+line);
    }
    public static void Probe(Disk selected,Action<string> log){
        CheckMachine();Shell.Recheck(selected);char letter=FreeLetter();string mountvol=Shell.SystemExe("mountvol.exe");bool mounted=false;
        try{OperationCancel.Check();using(OperationCancel.FinishSafely()){Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;}OperationCancel.Check();Inspect(letter,selected,log);ReportBootPaths(Path.Combine(letter+@":\","EFI"),log);ReportSpace(Path.Combine(letter+@":\","EFI"),log);log("EFI diagnostics passed. No ESP files or SD data changed.");}
        finally{if(mounted){try{using(OperationCancel.FinishSafely())Shell.Run(mountvol,new[]{letter+":","/d"});}catch(Exception ex){log("Cannot unmount temporary ESP drive: "+ex.Message);}}}
    }
    public static void Install(Package p,Disk selected,Action<string> log,Func<string,bool> confirm){
        CheckMachine();using var gate=EfiGate.Acquire();using var card=new LockedDisk(selected,false,log);Shell.Recheck(selected);
        char letter=FreeLetter();
        string mount=letter+@":\", mountvol=Shell.SystemExe("mountvol.exe");bool mounted=false;try{
            OperationCancel.Check();using(OperationCancel.FinishSafely()){Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;}OperationCancel.Check();
            // Validate native disk identities and the expected existing EFI files before SD reads.
            var (extent,windows,espGuid)=Inspect(letter,selected,log);
            var efi=Path.Combine(mount,"EFI");var dir=Path.Combine(efi,"refind");var conf=Path.Combine(dir,"refind.conf");
            // Check EFI identity/space before inspecting card metadata. No ESP files have been written.
            var old=File.ReadAllBytes(conf);Checks.Require(old.Length<1024*1024,"Unexpected config size");var next=new UTF8Encoding(false).GetBytes(Checks.RenderRepairRefind(Checks.ReadUtf8(old),p.M.Slot,espGuid));
            string target=Path.Combine(efi,"TabletOS",p.M.Slot);string[] names=["vmlinuz","initrd.img","grubia32.efi","loader.sha256"];
            bool exists=Directory.Exists(target);long bytes=exists?0:names.Sum(n=>p.M.Files[p.Kit+n].Size);if(exists){foreach(var n in names){
                string path=Path.Combine(target,n);
                if(n=="grubia32.efi"){
                    // The original GRUB is not the new entry point. Keep damaged bytes for diagnosis.
                    try{Checks.VerifyLoaderFile(path,p.M.Files[p.Kit+n].Sha256);}catch(Exception ex) when(ex is IOException or InvalidDataException){log("Legacy GRUB unavailable or invalid; fresh repair alias will be used: "+ex.Message);}continue;
                }
                using var f=File.OpenRead(path);Checks.Require(Checks.Hash(f)==p.M.Files[p.Kit+n].Sha256,"Existing boot slot differs. No overwrite: "+n);
            }}
            // Keep the kernel/initramfs at their original paths referenced by embedded GRUB config.
            // Copy only the same verified IA32 GRUB binary to a short 8.3-compatible path.
            string alias=Path.Combine(efi,"TOSBOOT",Checks.RepairLoaderName(p.M.Slot));
            bool aliasExists=File.Exists(alias);
            if(aliasExists){Checks.VerifyLoaderFile(alias,p.M.Files[p.Kit+"grubia32.efi"].Sha256);}
            else bytes=checked(bytes+p.M.Files[p.Kit+"grubia32.efi"].Size);
            log("Compatibility loader: "+alias+"; existing="+aliasExists+"; full EXT4 scan not needed.");
            bool alreadyInstalled=exists&&aliasExists&&old.SequenceEqual(next);
            long free=new DriveInfo(mount).AvailableFreeSpace;
            long required=checked(bytes+12L*1024*1024);
            log($"ESP free {free/1048576.0:F2} MiB; new payload {bytes/1048576.0:F2} MiB; required with reserve {required/1048576.0:F2} MiB.");
            // Match the card to the boot kit before offering any ESP writes, including recovery.
            card.CheckRootIdentity(p,log);Shell.Recheck(selected);
            if(!alreadyInstalled&&free<required){
                log("Not enough free ESP space. Checking abandoned staging directories only.");
                RecoverMounted(letter,selected,extent,windows,espGuid,old,log,confirm);
                free=new DriveInfo(mount).AvailableFreeSpace;
                Checks.Require(free>=required,$"Not enough free ESP space: {free/1048576.0:F2} MiB available, {required/1048576.0:F2} MiB required. No committed slots or TOSBOOT aliases deleted. See recovery log.");
            }
            if(alreadyInstalled){log("Boot slot and compatibility entry already installed. Select TabletOS Miix (repair ...) in rEFInd. No changes.");return;}
            if(!confirm($"Miix internal EFI: {letter}:\nRoot UUID: {p.M.RootUuid}\nFree: {free/1048576} MiB; needed: {bytes/1048576+12} MiB with reserve.\nRoot UUID checked, full SD contents not reverified.\nUse only a successfully written matching card.\nAdd TabletOS only; preserve Windows and Ubuntu?")){log("Boot installation cancelled; no additional EFI changes. See log for any completed recovery.");return;}
            Shell.Recheck(selected);
            // Revalidate the card identity and mount after confirmation, before the first write.
            card.CheckRootIdentity(p,log);
            var after=Inspect(letter,selected,log);
            Checks.Require(after.Extent==extent&&after.Windows==windows&&after.EspGuid==espGuid,"EFI or Windows mount changed. No changes.");
            Checks.Require(File.ReadAllBytes(conf).SequenceEqual(old),"rEFInd config changed. No changes.");
            Checks.Require(new DriveInfo(mount).AvailableFreeSpace>=required,"ESP space changed before installation. No files written.");
            OperationCancel.Check();var stamp=StageRecovery.Stamp();var backupFolder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"TabletOS","Recovery",stamp);Directory.CreateDirectory(backupFolder);var saved=Path.Combine(backupFolder,"refind.conf");WriteNew(saved,old);Checks.Require(File.ReadAllBytes(saved).SequenceEqual(old),"Backup verification failed");
            var backup=conf+".tabletos-"+stamp+".bak";WriteNew(backup,old);Checks.Require(File.ReadAllBytes(backup).SequenceEqual(old),"EFI backup verification failed");log("Configuration backup: "+saved);
            // Stage only the new slot; remove incomplete staging even if a copy fails.
            if(!exists){
                var parent=Path.GetDirectoryName(target)!;Directory.CreateDirectory(parent);string stageName=".stage-"+stamp;var stage=Path.Combine(parent,stageName);
                Checks.Require(!Directory.Exists(stage)&&!File.Exists(stage),"Unexpected existing staging path");Directory.CreateDirectory(stage);
                try{foreach(var n in names)CopyVerified(p,n,Path.Combine(stage,n));OperationCancel.Check();Directory.Move(stage,target);}
                finally{using(OperationCancel.FinishSafely())StageRecovery.CleanupOwnStage(parent,stageName,log);}
            }
            if(!aliasExists){
                Directory.CreateDirectory(Path.GetDirectoryName(alias)!);
                var stagedAlias=alias+".stage-"+stamp;
                try{CopyVerified(p,"grubia32.efi",stagedAlias);Checks.VerifyLoaderFile(stagedAlias,p.M.Files[p.Kit+"grubia32.efi"].Sha256);OperationCancel.Check();File.Move(stagedAlias,alias);}finally{if(File.Exists(stagedAlias))File.Delete(stagedAlias);}
            }
            Checks.VerifyLoaderFile(alias,p.M.Files[p.Kit+"grubia32.efi"].Sha256);
            log("Verified short EFI loader: "+alias);
            OperationCancel.Check();
            // Commit/rollback is indivisible from the user's perspective. Do not cancel between replacing the config and verifying/restoring it.
            using var commit=OperationCancel.FinishSafely();
            Checks.Require(File.ReadAllBytes(conf).SequenceEqual(old),"rEFInd config changed; kept boot slot, did not replace config");var tmp=conf+".tabletos-new-"+stamp;WriteNew(tmp,next);
            try{File.Move(tmp,conf,true);Checks.Require(File.ReadAllBytes(conf).SequenceEqual(next),"Config verification failed");}
            catch{
                // Restore only if our replacement is visible, or the config is absent.
                // Never overwrite an unexpected concurrent change.
                try{if(!File.Exists(conf)||File.ReadAllBytes(conf).SequenceEqual(next)){var restore=conf+".restore-"+stamp;WriteNew(restore,old);File.Move(restore,conf,true);Checks.Require(File.ReadAllBytes(conf).SequenceEqual(old),"Rollback verification failed");log("Original rEFInd config restored");}}catch(Exception rollback){log("Automatic rollback failed: "+rollback.Message);}
                log("EFI configuration write failed. Keep the backup: "+saved);throw;}
            log("TabletOS boot entry installed. Original Windows, Ubuntu and rEFInd executable untouched. No NVRAM changes. Shut down with the matching SD inserted. Select TabletOS Miix (repair ...) in rEFInd.");
        }finally{if(mounted){try{using(OperationCancel.FinishSafely())Shell.Run(mountvol,new[]{letter+":","/d"});}catch(Exception ex){log("Cannot unmount temporary ESP drive: "+ex.Message);}}}
    }
    // Serialize new installer instances; older versions must be closed before recovery.
    sealed class EfiGate:IDisposable{
        readonly System.Threading.Mutex mutex=new(false,@"Global\TabletOS-Miix-EFI-Write");bool held;
        public static EfiGate Acquire(){var gate=new EfiGate();try{try{gate.held=gate.mutex.WaitOne(0);}catch(System.Threading.AbandonedMutexException){gate.held=true;}Checks.Require(gate.held,"Another TabletOS EFI operation is running. Close it first.");return gate;}catch{gate.Dispose();throw;}}
        public void Dispose(){if(held){mutex.ReleaseMutex();held=false;}mutex.Dispose();}
    }
    static string RecoveryReferences(byte[] config){
        Checks.Require(config.Length<1024*1024,"Unexpected rEFInd config size");string text=Checks.ReadUtf8(config).TrimStart('\uFEFF');
        // Cannot prove an arbitrary external include does not refer to a stage; fail closed.
        Checks.Require(!Regex.IsMatch(text,@"^\s*include(?:\s|$)",RegexOptions.IgnoreCase|RegexOptions.Multiline),"Active rEFInd include directive: automatic stage recovery refused. Inspect configuration manually.");
        return text;
    }
    static void ReportSpace(string efi,Action<string> log){
        var conf=Path.Combine(efi,"refind","refind.conf");var raw=File.ReadAllBytes(conf);string refs=Checks.ReadUtf8(raw);
        StageRecovery.ReportDuplicates(efi,refs,log);
        try{var stages=StageRecovery.Find(Path.Combine(efi,"TabletOS"),RecoveryReferences(raw),DateTime.UtcNow,log);log($"Potential stage recovery: {stages.Count} directories, {stages.Sum(x=>x.Bytes)/1048576.0:F2} MiB logical file bytes. Actual free space will be remeasured.");}
        catch(InvalidDataException e){log("Automatic stage recovery unavailable: "+e.Message);}
    }
    static void RecoverMounted(char letter,Disk selected,VolumeExtent extent,VolumeExtent windows,Guid? espGuid,byte[] old,Action<string> log,Func<string,bool> confirm){
        string mount=letter+@":\",efi=Path.Combine(mount,"EFI"),root=Path.Combine(efi,"TabletOS"),conf=Path.Combine(efi,"refind","refind.conf");
        string refs=RecoveryReferences(old);var now=DateTime.UtcNow;
        var stages=StageRecovery.Find(root,refs,now,log);
        if(stages.Count==0){log("No eligible abandoned staging directories found. Nothing removed.");return;}
        string windowsRoot=Path.GetPathRoot(Environment.SystemDirectory)!;
        Checks.Require(!string.Equals(windowsRoot,mount,StringComparison.OrdinalIgnoreCase),"Recovery destination must not be the ESP");
        string backup=Path.Combine(windowsRoot,"TabletOS-Recovery-"+StageRecovery.Stamp());
        long needed=stages.Sum(x=>x.Bytes);Checks.Require(new DriveInfo(windowsRoot).AvailableFreeSpace>=needed+4L*1048576,"Not enough Windows space for verified recovery backup. Nothing removed.");
        string list=string.Join("\n",stages.Take(12).Select(x=>x.Name+" ("+(x.Bytes/1048576.0).ToString("F1")+" MiB)"));
        if(stages.Count>12)list+="\nSee log for remaining directories.";
        if(!confirm($"Archive and remove {stages.Count} abandoned TabletOS staging directories?\n{list}\nTotal file bytes: {needed/1048576.0:F2} MiB.\nBackup: {backup}\nClose all other TabletOS installers before proceeding. No committed boot slots, TOSBOOT, Windows, Ubuntu or rEFInd files will be removed.")){log("Recovery declined. Nothing removed.");return;}
        void Revalidate(){Shell.Recheck(selected);var identity=Inspect(letter,selected,log);Checks.Require(identity.Extent==extent&&identity.Windows==windows&&identity.EspGuid==espGuid,"EFI or Windows mount changed; recovery stopped.");Checks.Require(File.ReadAllBytes(conf).SequenceEqual(old),"rEFInd config changed; recovery stopped.");}
        Revalidate();long before=new DriveInfo(mount).AvailableFreeSpace;
        StageRecovery.ArchiveAndRemove(root,stages,backup,refs,now,log,Revalidate);
        long after=new DriveInfo(mount).AvailableFreeSpace;
        log($"ESP recovered {(after-before)/1048576.0:F2} MiB; free now {after/1048576.0:F2} MiB. Backup: {backup}");
    }
    public static void Recover(Disk selected,Action<string> log,Func<string,bool> confirm){
        CheckMachine();using var gate=EfiGate.Acquire();Shell.Recheck(selected);char letter=FreeLetter();string mountvol=Shell.SystemExe("mountvol.exe");bool mounted=false;
        try{OperationCancel.Check();using(OperationCancel.FinishSafely()){Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;}OperationCancel.Check();var identity=Inspect(letter,selected,log);string efi=Path.Combine(letter+@":\","EFI");var old=File.ReadAllBytes(Path.Combine(efi,"refind","refind.conf"));
            ReportSpace(efi,log);RecoverMounted(letter,selected,identity.Extent,identity.Windows,identity.EspGuid,old,log,confirm);
        }finally{if(mounted){try{using(OperationCancel.FinishSafely())Shell.Run(mountvol,new[]{letter+":","/d"});}catch(Exception ex){log("Cannot unmount temporary ESP drive: "+ex.Message);}}}
    }
}
