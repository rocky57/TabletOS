using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace TabletOS;
static class Refind {
    public static bool IsMiix(string model)=>Regex.IsMatch(model,@"\bMIIX[ -]+300[ -]+10IBY\b",RegexOptions.IgnoreCase)&&model.Contains("LENOVO",StringComparison.OrdinalIgnoreCase);
    static void WriteNew(string path,byte[] bytes){using var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None);f.Write(bytes);f.Flush(true);}
    static void CopyVerified(Package p,string name,string path){using(var input=p.Open(p.Kit+name))using(var output=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){input.CopyTo(output);output.Flush(true);}using var s=File.OpenRead(path);Checks.Require(Checks.Hash(s)==p.M.Files[p.Kit+name].Sha256,"ESP copy checksum mismatch: "+name);}
    public static void Install(Package p,Disk selected,Action<string> log,Func<string,bool> confirm){
        Checks.Require(Shell.Admin,"Run as Administrator");var model=Shell.Model();Checks.Require(IsMiix(model),"Automatic rEFInd setup is restricted to Lenovo Miix 300-10IBY. Use Linux Install-TabletOS-Miix.sh if detection fails.");
        Checks.Require(Shell.PS("Confirm-SecureBootUEFI").Trim().Equals("False",StringComparison.OrdinalIgnoreCase),"Secure Boot must already be disabled. No firmware settings changed.");
        using var card=new LockedDisk(selected,false,log);card.VerifyRoot(p,log);Shell.Recheck(selected);
        var existing=DriveInfo.GetDrives().Select(d=>d.Name[0]).ToHashSet();char letter=Enumerable.Range('D',23).Select(i=>(char)i).Reverse().FirstOrDefault(c=>!existing.Contains(c));Checks.Require(letter!='\0',"No free drive letter");
        string mount=letter+@":\", mountvol=Shell.SystemExe("mountvol.exe");bool mounted=false;try{
            Shell.Run(mountvol,new[]{letter+":","/s"});mounted=true;
            string ps=$"$p=Get-Partition -DriveLetter '{letter}'; $d=Get-Disk -Number $p.DiskNumber; [pscustomobject]@{{Number=[int]$d.Number;IsSystem=[bool]$p.IsSystem;Type=[string]$p.GptType;Bus=[string]$d.BusType;DiskSystem=[bool]$d.IsSystem;Size=[long]$p.Size}} | ConvertTo-Json -Compress";
            using var j=JsonDocument.Parse(Shell.PS(ps));var e=j.RootElement;
            Checks.Require(e.GetProperty("Number").GetInt32()!=selected.Number&&e.GetProperty("IsSystem").GetBoolean()&&e.GetProperty("DiskSystem").GetBoolean()&&e.GetProperty("Type").GetString()!.Trim('{','}').Equals("c12a7328-f81f-11d2-ba4b-00a0c93ec93b",StringComparison.OrdinalIgnoreCase)&&e.GetProperty("Bus").GetString() is not ("USB" or "SD")&&e.GetProperty("Size").GetInt64()>=200L*1024*1024&&e.GetProperty("Size").GetInt64()<=1024L*1024*1024,"Unexpected internal ESP. No changes.");
            var efi=Path.Combine(mount,"EFI");var dir=Path.Combine(efi,"refind");var conf=Path.Combine(dir,"refind.conf");Checks.Require(File.Exists(conf)&&File.Exists(Path.Combine(dir,"refind_ia32.efi"))&&Directory.Exists(Path.Combine(efi,"ubuntu"))&&Directory.Exists(Path.Combine(efi,"Microsoft")),"Expected rEFInd/Ubuntu/Windows not found");
            var old=File.ReadAllBytes(conf);Checks.Require(old.Length<1024*1024,"Unexpected config size");var next=new UTF8Encoding(false).GetBytes(Checks.RenderRefind(Checks.ReadUtf8(old),p.M.Slot));
            string target=Path.Combine(efi,"TabletOS",p.M.Slot);string[] names=["vmlinuz","initrd.img","grubia32.efi","loader.sha256"];
            bool exists=Directory.Exists(target);long bytes=exists?0:names.Sum(n=>p.M.Files[p.Kit+n].Size);if(exists){foreach(var n in names){using var f=File.OpenRead(Path.Combine(target,n));Checks.Require(Checks.Hash(f)==p.M.Files[p.Kit+n].Sha256,"Existing boot slot differs. No overwrite.");}}
            if(exists&&old.SequenceEqual(next)){log("Boot slot already installed. No changes.");return;}
            long free=new DriveInfo(mount).AvailableFreeSpace;Checks.Require(free>=bytes+12L*1024*1024,"Not enough free ESP space. No files deleted.");
            if(!confirm($"Miix internal EFI: {letter}:\nRoot UUID: {p.M.RootUuid}\nFree: {free/1048576} MiB; needed: {bytes/1048576+12} MiB with reserve.\nAdd TabletOS only; preserve Windows and Ubuntu?")){log("Cancelled; no EFI changes.");return;}
            Shell.Recheck(selected);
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
