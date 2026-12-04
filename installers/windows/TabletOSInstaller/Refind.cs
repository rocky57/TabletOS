using System.Text;
using System.Text.RegularExpressions;

namespace TabletOS;
static class Refind {
    public static bool IsMiix(string model)=>Regex.IsMatch(model,@"\bMIIX[ -]+300[ -]+10IBY\b",RegexOptions.IgnoreCase)&&model.Contains("LENOVO",StringComparison.OrdinalIgnoreCase);
    static void WriteNew(string path,byte[] bytes){using var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None);f.Write(bytes);f.Flush(true);}
    static void CopyVerified(Package p,string name,string path){using(var input=p.Open(p.Kit+name))using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){input.CopyTo(output);output.Flush(true);}using var s=File.OpenRead(path);Checks.Require(Checks.Hash(s)==p.M.Files[p.Kit+name].Sha256,"ESP copy checksum mismatch: "+name);}
    static void CheckMachine(){
        Checks.Require(Shell.Admin,"Run as Administrator");var model=Shell.Model();Checks.Require(IsMiix(model),"Automatic rEFInd setup is restricted to Lenovo Miix 300-10IBY. Use Linux Install-TabletOS-Miix.sh if detection fails.");
        Checks.Require(Shell.PS("Confirm-SecureBootUEFI").Trim().Equals("False",StringComparison.OrdinalIgnoreCase),"Secure Boot must already be disabled. No firmware settings changed.");
    }
    static char FreeLetter(){var existing=DriveInfo.GetDrives().Select(d=>d.Name[0]).ToHashSet();char letter=Enumerable.Range('D',23).Select(i=>(char)i).Reverse().FirstOrDefault(c=>!existing.Contains(c));Checks.Require(letter!='\0',"No free drive letter");return letter;}
    static void CheckBootFiles(string efi){var dir=Path.Combine(efi,"refind");Checks.Require(File.Exists(Path.Combine(dir,"refind.conf"))&&File.Exists(Path.Combine(dir,"refind_ia32.efi"))&&Directory.Exists(Path.Combine(efi,"ubuntu"))&&File.Exists(Path.Combine(efi,"Microsoft","Boot","bootmgfw.efi")),"Expected rEFInd IA32, Ubuntu and Windows boot files not found. No changes.");}
    static (VolumeExtent Extent,VolumeExtent Windows) Inspect(char letter,Disk selected,Action<string> log){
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
        return (extent,windows);
    }
    public static void Probe(Disk selected,Action<string> log){
        CheckMachine();Shell.Recheck(selected);char letter=FreeLetter();string mountvol=Shell.SystemExe("mountvol.exe");bool mounted=false;
        try{Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;Inspect(letter,selected,log);log("EFI diagnostics passed. No ESP files or SD data changed.");}
        finally{if(mounted){try{Shell.Run(mountvol,new[]{letter+":","/d"});}catch(Exception ex){log("Cannot unmount temporary ESP drive: "+ex.Message);}}}
    }
    public static void Install(Package p,Disk selected,Action<string> log,Func<string,bool> confirm){
        CheckMachine();using var card=new LockedDisk(selected,false,log);Shell.Recheck(selected);
        char letter=FreeLetter();
        string mount=letter+@":\", mountvol=Shell.SystemExe("mountvol.exe");bool mounted=false;try{
            Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;
            // Validate native disk identities and the expected existing EFI files before SD reads.
            var (extent,windows)=Inspect(letter,selected,log);
            var efi=Path.Combine(mount,"EFI");var dir=Path.Combine(efi,"refind");var conf=Path.Combine(dir,"refind.conf");
            // Check EFI identity/space before inspecting card metadata. No ESP files have been written.
            var old=File.ReadAllBytes(conf);Checks.Require(old.Length<1024*1024,"Unexpected config size");var next=new UTF8Encoding(false).GetBytes(Checks.RenderRefind(Checks.ReadUtf8(old),p.M.Slot));
            string target=Path.Combine(efi,"TabletOS",p.M.Slot);string[] names=["vmlinuz","initrd.img","grubia32.efi","loader.sha256"];
            bool exists=Directory.Exists(target);long bytes=exists?0:names.Sum(n=>p.M.Files[p.Kit+n].Size);if(exists){foreach(var n in names){using var f=File.OpenRead(Path.Combine(target,n));Checks.Require(Checks.Hash(f)==p.M.Files[p.Kit+n].Sha256,"Existing boot slot differs. No overwrite.");}}
            bool alreadyInstalled=exists&&old.SequenceEqual(next);
            long free=new DriveInfo(mount).AvailableFreeSpace;
            if(!alreadyInstalled)Checks.Require(free>=bytes+12L*1024*1024,"Not enough free ESP space. No files deleted.");
            // Match the card to the boot kit using GPT and UUID only.
            card.CheckRootIdentity(p,log);Shell.Recheck(selected);
            if(alreadyInstalled){log("Boot slot already installed. No changes.");return;}
            if(!confirm($"Miix internal EFI: {letter}:\nRoot UUID: {p.M.RootUuid}\nFree: {free/1048576} MiB; needed: {bytes/1048576+12} MiB with reserve.\nRoot UUID checked, full SD contents not reverified.\nUse only a successfully written matching card.\nAdd TabletOS only; preserve Windows and Ubuntu?")){log("Cancelled; no EFI changes.");return;}
            Shell.Recheck(selected);
            // Revalidate the card identity and mount after confirmation, before the first write.
            card.CheckRootIdentity(p,log);
            var after=Inspect(letter,selected,log);
            Checks.Require(after.Extent==extent&&after.Windows==windows,"EFI or Windows mount changed. No changes.");
            Checks.Require(File.ReadAllBytes(conf).SequenceEqual(old),"rEFInd config changed. No changes.");
            var stamp=DateTime.UtcNow.ToString("yyyyMMddTHHmmss")+"-"+Guid.NewGuid().ToString("N")[..8];var backupFolder=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"TabletOS","Recovery",stamp);Directory.CreateDirectory(backupFolder);var saved=Path.Combine(backupFolder,"refind.conf");WriteNew(saved,old);Checks.Require(File.ReadAllBytes(saved).SequenceEqual(old),"Backup verification failed");
            var backup=conf+".tabletos-"+stamp+".bak";WriteNew(backup,old);Checks.Require(File.ReadAllBytes(backup).SequenceEqual(old),"EFI backup verification failed");log("Configuration backup: "+saved);
            if(!exists){var parent=Path.GetDirectoryName(target)!;Directory.CreateDirectory(parent);var stage=Path.Combine(parent,".stage-"+stamp);Directory.CreateDirectory(stage);foreach(var n in names)CopyVerified(p,n,Path.Combine(stage,n));Directory.Move(stage,target);}
            Checks.Require(File.ReadAllBytes(conf).SequenceEqual(old),"rEFInd config changed; kept boot slot, did not replace config");var tmp=conf+".tabletos-new-"+stamp;WriteNew(tmp,next);
            try{File.Move(tmp,conf,true);Checks.Require(File.ReadAllBytes(conf).SequenceEqual(next),"Config verification failed");}
            catch{
                // Restore only if our replacement is visible, or the config is absent.
                // Never overwrite an unexpected concurrent change.
                try{if(!File.Exists(conf)||File.ReadAllBytes(conf).SequenceEqual(next)){var restore=conf+".restore-"+stamp;WriteNew(restore,old);File.Move(restore,conf,true);Checks.Require(File.ReadAllBytes(conf).SequenceEqual(old),"Rollback verification failed");log("Original rEFInd config restored");}}catch(Exception rollback){log("Automatic rollback failed: "+rollback.Message);}
                log("EFI configuration write failed. Keep the backup: "+saved);throw;}
            log("TabletOS boot entry installed. Original Windows, Ubuntu and rEFInd executable untouched. No NVRAM changes. Shut down and boot rEFInd with the new SD.");
        }finally{if(mounted){try{Shell.Run(mountvol,new[]{letter+":","/d"});}catch(Exception ex){log("Cannot unmount temporary ESP drive: "+ex.Message);}}}
    }
}
