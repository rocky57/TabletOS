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
    static void CheckBootFiles(string efi){var dir=Path.Combine(efi,"refind");Checks.Require(File.Exists(Path.Combine(dir,"refind_ia32.efi"))&&Directory.Exists(Path.Combine(efi,"ubuntu"))&&File.Exists(Path.Combine(efi,"Microsoft","Boot","bootmgfw.efi")),"Expected rEFInd IA32, Ubuntu and Windows boot files not found. No changes.");}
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
        if(!File.Exists(conf)){log("MISSING refind.conf. Select matching ZIP and Add / Repair TabletOS Boot to validate recovery pair.");foreach(var pending in Directory.EnumerateFiles(Path.GetDirectoryName(conf)!,"refind.conf.tabletos-*").Take(32))log("Config recovery candidate: "+pending);return;}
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
            // All preparation is read-only until the selected card and internal ESP are verified.
            var plan=EfiCommit.ResolveConfig(conf,p.M.Slot,espGuid,log);var old=plan.Original;var next=plan.Prepared;
            string target=Path.Combine(efi,"TabletOS",p.M.Slot),parent=Path.GetDirectoryName(target)!;
            var specs=EfiCommit.Names.ToDictionary(n=>n,n=>p.M.Files[p.Kit+n],StringComparer.Ordinal);
            string alias=Path.Combine(efi,"TOSBOOT",Checks.RepairLoaderName(p.M.Slot));
            bool exists=Directory.Exists(target),aliasExists=File.Exists(alias);
            // Never replace an existing conflicting committed slot or alias.
            if(exists)EfiCommit.VerifyKit(target,specs);
            if(aliasExists)EfiCommit.VerifyAlias(alias,specs["grubia32.efi"]);
            string? stage=exists?null:EfiCommit.FindStage(parent,specs,plan.Stamp,log);
            string? stageStamp=stage==null?plan.Stamp:Path.GetFileName(stage)[7..];
            string? stagedAlias=aliasExists?null:EfiCommit.FindAlias(alias,specs["grubia32.efi"],stageStamp,log);
            if(stage!=null)log("Verified matching staged boot kit; reuse without copying it again to EFI: "+stage);
            if(stagedAlias!=null)log("Verified matching staged short loader: "+stagedAlias);
            long bytes=exists||stage!=null?0:specs.Values.Sum(n=>n.Size);
            if(!aliasExists&&stagedAlias==null)bytes=checked(bytes+specs["grubia32.efi"].Size);
            bool alreadyInstalled=exists&&aliasExists&&plan.WasPresent&&old.SequenceEqual(next);
            long free=new DriveInfo(mount).AvailableFreeSpace;
            // A fully staged kit needs only small configuration/metadata writes; avoid requiring another kit-sized allocation.
            long required=checked(bytes+(bytes==0?1L:12L)*1024*1024);
            log($"ESP free {free/1048576.0:F2} MiB; new payload {bytes/1048576.0:F2} MiB; required with reserve {required/1048576.0:F2} MiB.");
            card.CheckRootIdentity(p,log);Shell.Recheck(selected);
            // Re-map the temporary drive after removing/recreating it, then repeat all final hashes.
            // mountvol /d removes a mount point, not necessarily every filesystem cache.
            void ReopenAndVerify(byte[] expected){
                LockedDisk.FlushMountedEsp(letter,extent,log);
                Shell.Run(mountvol,new[]{letter+":","/d"});mounted=false;
                Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;
                var reopened=Inspect(letter,selected,log);
                Checks.Require(reopened.Extent==extent&&reopened.Windows==windows&&reopened.EspGuid==espGuid,"EFI identity changed after remount; do not reboot into TabletOS.");
                EfiCommit.VerifyFinal(target,alias,conf,specs,expected);
                log("COMMITTED FILES VERIFIED after EFI remount (kernel, initrd, original GRUB, alias, config).");
            }
            // Replacement uses a Windows-volume transaction, not a second full EFI kit.
            // A resumable staged transaction takes precedence; finish it first, then
            // use Add / Repair again to archive older committed slots.
            if(plan.WasPresent&&stage==null&&stagedAlias==null&&Directory.Exists(parent)&&Directory.EnumerateDirectories(parent).Any(x=>!Path.GetFileName(x).StartsWith(".stage-",StringComparison.OrdinalIgnoreCase)&&!Path.GetFileName(x).Equals(p.M.Slot,StringComparison.OrdinalIgnoreCase))){
                string FirmwareReferences()=>EfiReplacement.OtherReferences(efi,conf,Shell.Run(Shell.SystemExe("bcdedit.exe"),new[]{"/enum","firmware"}));
                EfiReplacement.Plan? replacement=null;
                try{replacement=EfiReplacement.Discover(efi,p.M.Slot,espGuid,old,FirmwareReferences(),log);}
                catch(Exception ex) when(ex is IOException or InvalidDataException or UnauthorizedAccessException){log("Automatic replacement unavailable; no committed slot removed: "+ex.Message);}
                if(replacement!=null){
                    var incoming=EfiReplacement.Incoming(p.M.Slot,specs);
                    string windowsRoot=Path.GetPathRoot(Environment.SystemDirectory)!;
                    string archive=Path.Combine(windowsRoot,"TabletOS-Replacement-"+StageRecovery.Stamp());
                    long backupBytes=checked(replacement.Bytes+incoming.Sum(x=>x.Spec.Size)+4L*1048576);
                    Checks.Require(free+replacement.Bytes>=required,$"Not enough projected ESP space: free {free/1048576.0:F2} MiB + recognized old files {replacement.Bytes/1048576.0:F2} MiB; need {required/1048576.0:F2} MiB. No committed files removed.");
                    Checks.Require(new DriveInfo(windowsRoot).AvailableFreeSpace>=backupBytes,"Not enough Windows space for verified old and new boot-kit backup. No committed files removed.");
                    string list=string.Join("\n",replacement.Slots.Select(x=>x));
                    log($"Replace existing TabletOS boot: free {free/1048576.0:F2} MiB, reclaimable {replacement.Bytes/1048576.0:F2} MiB, required {required/1048576.0:F2} MiB. Backup: {archive}");
                    if(!confirm($"Replace existing TabletOS boot?\n\nNew slot: {p.M.Slot}\nArchive and remove {replacement.Slots.Length} verified obsolete slot(s):\n{list}\n\nEFI free: {free/1048576.0:F2} MiB; reclaimable file bytes: {replacement.Bytes/1048576.0:F2} MiB; need: {required/1048576.0:F2} MiB.\nVerified backup on Windows: {archive}\n\nWindows, Ubuntu and custom/unknown entries stay untouched. Old TabletOS SD cards will need their matching boot kit reinstalled. Keep a working old SD and ZIP. Do not disconnect power. Continue?")){log("Replacement declined. No EFI files changed.");return;}
                    void ValidateReplacement(){
                        Shell.Recheck(selected);card.CheckRootIdentity(p, log);
                        var identity=Inspect(letter,selected,log);Checks.Require(identity.Extent==extent&&identity.Windows==windows&&identity.EspGuid==espGuid,"EFI identity changed; no replacement");
                        Checks.Require(LockedDisk.WindowsVolumeExtent()==windows&&EfiCommit.ReadConfig(conf).SequenceEqual(old),"Windows volume or original config changed; no replacement");
                        if(exists)EfiCommit.VerifyKit(target,specs);else Checks.Require(!Directory.Exists(target)&&!File.Exists(target),"New slot appeared; no replacement");
                        if(aliasExists)EfiCommit.VerifyAlias(alias,specs["grubia32.efi"]);else Checks.Require(!File.Exists(alias)&&!Directory.Exists(alias),"New alias appeared; no replacement");
                        var refreshed=EfiReplacement.Discover(efi,p.M.Slot,espGuid,old,FirmwareReferences(),log);
                        Checks.Require(refreshed!=null&&refreshed.Slots.SequenceEqual(replacement.Slots)&&refreshed.Old.SequenceEqual(replacement.Old)&&refreshed.Final.SequenceEqual(replacement.Final),"Old boot slots or their references changed; no replacement");
                    }
                    void RemountReplacement(){
                        if(mounted){LockedDisk.FlushMountedEsp(letter,extent,log);Shell.Run(mountvol,new[]{letter+":","/d"});mounted=false;}
                        Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;
                        var reopened=Inspect(letter,selected,log);Checks.Require(reopened.Extent==extent&&reopened.Windows==windows&&reopened.EspGuid==espGuid,"EFI identity changed after remount; do not boot TabletOS");
                    }
                    ValidateReplacement();OperationCancel.Check();Checks.Require(!Directory.Exists(archive)&&!File.Exists(archive),"Windows archive already exists");Directory.CreateDirectory(archive);
                    EfiReplacement.PrepareIncoming(p,archive,incoming);
                    EfiReplacement.Commit(efi,conf,replacement,incoming,archive,required,()=>new DriveInfo(mount).AvailableFreeSpace,ValidateReplacement,RemountReplacement,log);
                    log($"ESP free after replacement: {new DriveInfo(mount).AvailableFreeSpace/1048576.0:F2} MiB. Previous boot kits archived at {archive}. Select the new TabletOS boot entry with the matching SD.");return;
                }
            }else if(stage!=null||stagedAlias!=null)log("Matching pending transaction retained. Finish recovery first; run Add / Repair again to archive older committed slots.");
            if(alreadyInstalled){OperationCancel.Check();using(OperationCancel.FinishSafely())ReopenAndVerify(next);log("Boot slot already installed and verified. Select TabletOS Miix (repair ...) in rEFInd. No file changes.");return;}
            if(free<required){
                log("Not enough free ESP space. Checking abandoned staging directories only.");
                Checks.Require(stage==null&&stagedAlias==null&&plan.WasPresent,"A verified pending transaction or missing config must be preserved; cannot clean it for space. Free space separately.");
                RecoverMounted(letter,selected,extent,windows,espGuid,old,log,confirm);
                free=new DriveInfo(mount).AvailableFreeSpace;
                Checks.Require(free>=required,$"Not enough free ESP space: {free/1048576.0:F2} MiB available, {required/1048576.0:F2} MiB required. No eligible committed slots or TOSBOOT aliases could be safely replaced. See recovery log.");
            }
            if(!confirm($"Miix internal EFI: {letter}:\nRoot UUID: {p.M.RootUuid}\nFree: {free/1048576} MiB; needed: {required/1048576} MiB with reserve.\nReuse staged kit: {stage!=null}; reuse staged loader: {stagedAlias!=null}; restore missing config: {!plan.WasPresent}.\nRoot UUID checked, full SD contents not reverified.\nClose all other TabletOS installers. Use only a successfully written matching card.\nRecover/add TabletOS only; preserve Windows and Ubuntu?")){log("Boot installation cancelled; no additional EFI changes. See log for any completed recovery.");return;}
            Shell.Recheck(selected);card.CheckRootIdentity(p,log);
            var after=Inspect(letter,selected,log);
            Checks.Require(after.Extent==extent&&after.Windows==windows&&after.EspGuid==espGuid,"EFI or Windows mount changed. No changes.");
            Checks.Require(EfiCommit.ConfigUnchanged(conf,plan),"rEFInd config changed. No changes.");
            Checks.Require(new DriveInfo(mount).AvailableFreeSpace>=required,"ESP space changed before installation. No files written.");
            OperationCancel.Check();var stamp=StageRecovery.Stamp();
            string backupFolder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"TabletOS","Recovery",stamp);
            string backupDrive=Path.GetPathRoot(backupFolder)!;
            Checks.Require(string.Equals(backupDrive,Path.GetPathRoot(Environment.SystemDirectory),StringComparison.OrdinalIgnoreCase),"Recovery backup must reside on the running Windows volume.");
            Checks.Require(new DriveInfo(backupDrive).AvailableFreeSpace>=specs.Values.Sum(n=>n.Size)+specs["grubia32.efi"].Size+4L*1048576,"Not enough Windows space for verified transaction backup. No changes.");
            Directory.CreateDirectory(backupFolder);var saved=Path.Combine(backupFolder,"refind.conf");WriteNew(saved,old);Checks.Require(File.ReadAllBytes(saved).SequenceEqual(old),"Backup verification failed");
            var savedNext=Path.Combine(backupFolder,"prepared.conf");WriteNew(savedNext,next);Checks.Require(File.ReadAllBytes(savedNext).SequenceEqual(next),"Prepared config backup verification failed");
            var backup=conf+".tabletos-"+stamp+".bak";WriteNew(backup,old);Checks.Require(File.ReadAllBytes(backup).SequenceEqual(old),"EFI backup verification failed");log("Configuration backup: "+saved);
            // Only incomplete files created by this operation may be cleaned. Complete matching
            // stages remain available after cancellation or commit failure, for safe resume.
            if(!exists&&stage==null){
                Directory.CreateDirectory(parent);string stageName=".stage-"+stamp;stage=Path.Combine(parent,stageName);
                Checks.Require(!Directory.Exists(stage)&&!File.Exists(stage),"Unexpected existing staging path");Directory.CreateDirectory(stage);
                try{foreach(var n in EfiCommit.Names)CopyVerified(p,n,Path.Combine(stage,n));EfiCommit.VerifyKit(stage,specs);}
                catch{using(OperationCancel.FinishSafely())StageRecovery.CleanupOwnStage(parent,stageName,log);throw;}
            }
            if(!aliasExists&&stagedAlias==null){
                Directory.CreateDirectory(Path.GetDirectoryName(alias)!);stagedAlias=alias+".stage-"+stamp;
                Checks.Require(!File.Exists(stagedAlias),"Unexpected existing staged alias");
                try{CopyVerified(p,"grubia32.efi",stagedAlias);EfiCommit.VerifyAlias(stagedAlias,specs["grubia32.efi"]);}
                catch{using(OperationCancel.FinishSafely()){if(File.Exists(stagedAlias))File.Delete(stagedAlias);}throw;}
            }
            // Archive all verified source bytes on Windows before changing their final names.
            foreach(var n in EfiCommit.Names)EfiCommit.BackupFile(Path.Combine(stage??target,n),Path.Combine(backupFolder,n),specs[n]);
            EfiCommit.BackupFile(stagedAlias??alias,Path.Combine(backupFolder,"alias.efi"),specs["grubia32.efi"]);
            log("Verified recovery backup: "+backupFolder);
            OperationCancel.Check();
            using var commit=OperationCancel.FinishSafely();
            Checks.Require(EfiCommit.ConfigUnchanged(conf,plan),"rEFInd config changed; kept verified staging files.");
            // Keep a prepared config for recovery. Publish the exact active name last.
            // Create a new pair for this attempt; never overwrite old recovery evidence.
            var tmp=conf+".tabletos-new-"+stamp;WriteNew(tmp,next);
            bool configTouched=false;
            try{
                if(!plan.WasPresent){configTouched=true;EfiCommit.WriteConfig(conf,File.ReadAllBytes(saved));}
                if(stage!=null){EfiCommit.VerifyKit(stage,specs);Checks.Require(!Directory.Exists(target)&&!File.Exists(target),"Final slot appeared; no overwrite");Directory.Move(stage,target);}
                if(stagedAlias!=null){EfiCommit.VerifyAlias(stagedAlias,specs["grubia32.efi"]);Checks.Require(!File.Exists(alias)&&!Directory.Exists(alias),"Final alias appeared; no overwrite");File.Move(stagedAlias,alias);}
                EfiCommit.VerifyKit(target,specs);EfiCommit.VerifyAlias(alias,specs["grubia32.efi"]);
                Checks.Require((stage==null||!Directory.Exists(stage))&&(stagedAlias==null||!File.Exists(stagedAlias)),"Staged names still present after promotion");
                Checks.Require(EfiCommit.ReadConfig(conf).SequenceEqual(old),"Unexpected rEFInd change before final write");
                configTouched=true;EfiCommit.WriteConfig(conf,File.ReadAllBytes(savedNext));
                EfiCommit.VerifyFinal(target,alias,conf,specs,next);
                ReopenAndVerify(next);
            }catch{
                if(configTouched){try{
                    if(!mounted){Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;}
                    var rollbackIdentity=Inspect(letter,selected,log);
                    Checks.Require(rollbackIdentity.Extent==extent&&rollbackIdentity.Windows==windows&&rollbackIdentity.EspGuid==espGuid,"EFI identity changed; cannot roll back automatically");
                    EfiCommit.RestoreConfig(conf,plan,log);LockedDisk.FlushMountedEsp(letter,extent,log);
                }catch(Exception rollback){log("Automatic rollback failed: "+rollback.Message);}}
                log("EFI COMMIT NOT VERIFIED. Do not select TabletOS at reboot. Keep the Windows backup: "+backupFolder);throw;
            }
            log("TabletOS boot entry installed and verified after remount. Original Windows, Ubuntu and rEFInd executable untouched. No NVRAM changes. Shut down with the matching SD inserted. Select TabletOS Miix (repair ...) in rEFInd.");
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
        var conf=Path.Combine(efi,"refind","refind.conf");if(!File.Exists(conf)){StageRecovery.ReportDuplicates(efi,"",log);log("Missing active config: cleanup disabled until matching recovery or manual restore.");return;}var raw=File.ReadAllBytes(conf);string refs=Checks.ReadUtf8(raw);
        StageRecovery.ReportDuplicates(efi,refs,log);
        try{var stages=StageRecovery.Find(Path.Combine(efi,"TabletOS"),EfiCommit.ProtectPendingStages(Path.Combine(efi,"TabletOS"),conf,RecoveryReferences(raw),log),DateTime.UtcNow,log);log($"Potential stage recovery: {stages.Count} directories, {stages.Sum(x=>x.Bytes)/1048576.0:F2} MiB logical file bytes. Actual free space will be remeasured.");}
        catch(InvalidDataException e){log("Automatic stage recovery unavailable: "+e.Message);}
    }
    static void RecoverMounted(char letter,Disk selected,VolumeExtent extent,VolumeExtent windows,Guid? espGuid,byte[] old,Action<string> log,Func<string,bool> confirm){
        string mount=letter+@":\",efi=Path.Combine(mount,"EFI"),root=Path.Combine(efi,"TabletOS"),conf=Path.Combine(efi,"refind","refind.conf");
        string refs=EfiCommit.ProtectPendingStages(root,conf,RecoveryReferences(old),log);var now=DateTime.UtcNow;
        var stages=StageRecovery.Find(root,refs,now,log);
        if(stages.Count==0){log("No eligible abandoned staging directories found. Nothing removed.");return;}
        string windowsRoot=Path.GetPathRoot(Environment.SystemDirectory)!;
        Checks.Require(!string.Equals(windowsRoot,mount,StringComparison.OrdinalIgnoreCase),"Recovery destination must not be the ESP");
        string backup=Path.Combine(windowsRoot,"TabletOS-Recovery-"+StageRecovery.Stamp());
        long needed=stages.Sum(x=>x.Bytes);Checks.Require(new DriveInfo(windowsRoot).AvailableFreeSpace>=needed+4L*1048576,"Not enough Windows space for verified recovery backup. Nothing removed.");
        string list=string.Join("\n",stages.Take(12).Select(x=>x.Name+" ("+(x.Bytes/1048576.0).ToString("F1")+" MiB)"));
        if(stages.Count>12)list+="\nSee log for remaining directories.";
        if(!confirm($"Archive and remove {stages.Count} abandoned TabletOS staging directories?\n{list}\nTotal file bytes: {needed/1048576.0:F2} MiB.\nBackup: {backup}\nClose all other TabletOS installers before proceeding. No committed boot slots, TOSBOOT, Windows, Ubuntu or rEFInd files will be removed.")){log("Recovery declined. Nothing removed.");return;}
        void Revalidate(){Shell.Recheck(selected);var identity=Inspect(letter,selected,log);Checks.Require(identity.Extent==extent&&identity.Windows==windows&&identity.EspGuid==espGuid,"EFI or Windows mount changed; recovery stopped.");Checks.Require(File.ReadAllBytes(conf).SequenceEqual(old),"rEFInd config changed; recovery stopped.");Checks.Require(EfiCommit.ProtectPendingStages(root,conf,RecoveryReferences(old),log)==refs,"Pending EFI transactions changed; recovery stopped.");}
        Revalidate();long before=new DriveInfo(mount).AvailableFreeSpace;
        StageRecovery.ArchiveAndRemove(root,stages,backup,refs,now,log,Revalidate);
        long after=new DriveInfo(mount).AvailableFreeSpace;
        log($"ESP recovered {(after-before)/1048576.0:F2} MiB; free now {after/1048576.0:F2} MiB. Backup: {backup}");
    }
    public static void Recover(Disk selected,Action<string> log,Func<string,bool> confirm){
        CheckMachine();using var gate=EfiGate.Acquire();Shell.Recheck(selected);char letter=FreeLetter();string mountvol=Shell.SystemExe("mountvol.exe");bool mounted=false;
        try{OperationCancel.Check();using(OperationCancel.FinishSafely()){Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;}OperationCancel.Check();var identity=Inspect(letter,selected,log);string efi=Path.Combine(letter+@":\","EFI");var conf=Path.Combine(efi,"refind","refind.conf");Checks.Require(File.Exists(conf),"Missing refind.conf: use matching ZIP and Add / Repair TabletOS Boot before cleanup.");var old=EfiCommit.ReadConfig(conf);
            ReportSpace(efi,log);RecoverMounted(letter,selected,identity.Extent,identity.Windows,identity.EspGuid,old,log,confirm);
        }finally{if(mounted){try{using(OperationCancel.FinishSafely())Shell.Run(mountvol,new[]{letter+":","/d"});}catch(Exception ex){log("Cannot unmount temporary ESP drive: "+ex.Message);}}}
    }
}
