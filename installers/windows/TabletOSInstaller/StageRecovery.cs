using System.Text.RegularExpressions;

namespace TabletOS;

// Only installer-created, abandoned staging directories. Never delete a committed boot slot.
static class StageRecovery {
    static readonly Regex StageName = new(@"^\.stage-[0-9]{8}T[0-9]{6}-[0-9a-f]{8}$", RegexOptions.CultureInvariant);
    static readonly HashSet<string> Allowed = new(StringComparer.OrdinalIgnoreCase){"vmlinuz","initrd.img","grubia32.efi","loader.sha256"};
    internal sealed record Entry(string Name,long Size,DateTime Modified);
    internal sealed record Stage(string Name,DateTime Modified,Entry[] Files){public long Bytes=>Files.Sum(x=>x.Size);}
    internal static string Stamp()=>DateTime.UtcNow.ToString("yyyyMMddTHHmmss",System.Globalization.CultureInfo.InvariantCulture)+"-"+Guid.NewGuid().ToString("N")[..8];
    static void SafeDirectory(string path){
        var a=File.GetAttributes(path);
        Checks.Require((a&FileAttributes.Directory)!=0&&(a&FileAttributes.ReparsePoint)==0,"Unsafe directory: "+path);
    }
    static void SafeFile(string path){
        var a=File.GetAttributes(path);
        Checks.Require((a&(FileAttributes.Directory|FileAttributes.ReparsePoint))==0,"Unexpected staging entry: "+path);
    }
    // Refuse redirections, including ancestor junctions, for both source and backup.
    static void SafeAncestors(string path){for(var d=new DirectoryInfo(path);d!=null;d=d.Parent)SafeDirectory(d.FullName);}
    static Stage Inspect(string root,string name,string references,DateTime now,bool abandoned){
        Checks.Require(StageName.IsMatch(name),"Not a TabletOS staging directory: "+name);
        Checks.Require(!references.Contains(name,StringComparison.OrdinalIgnoreCase),"Staging path is referenced by rEFInd configuration: "+name);
        SafeAncestors(root);string path=Path.Combine(root,name);SafeDirectory(path);
        DateTime modified=Directory.GetLastWriteTimeUtc(path);var files=new List<Entry>();
        foreach(string file in Directory.EnumerateFileSystemEntries(path)){
            OperationCancel.Check();
            string n=Path.GetFileName(file);Checks.Require(Allowed.Contains(n),"Unknown staging file: "+n);SafeFile(file);
            var f=new FileInfo(file);files.Add(new Entry(n,f.Length,f.LastWriteTimeUtc));
        }
        Checks.Require(files.Select(x=>x.Name).Distinct(StringComparer.OrdinalIgnoreCase).Count()==files.Count,"Duplicate staging names");
        if(abandoned){var limit=now.AddMinutes(-10);Checks.Require(modified<=limit&&files.All(x=>x.Modified<=limit),"Recent staging directory; leave untouched: "+name);}
        return new Stage(name,modified,files.OrderBy(x=>x.Name,StringComparer.Ordinal).ToArray());
    }
    internal static List<Stage> Find(string root,string references,DateTime now,Action<string> log){
        var result=new List<Stage>();if(!Directory.Exists(root))return result;SafeAncestors(root);
        foreach(var path in Directory.EnumerateDirectories(root)){
            OperationCancel.Check();
            string name=Path.GetFileName(path);if(!name.StartsWith(".stage-",StringComparison.OrdinalIgnoreCase))continue;
            try{var s=Inspect(root,name,references,now,true);result.Add(s);log($"Abandoned staging directory: {name}; {s.Bytes/1048576.0:F1} MiB in files");}
            catch(Exception e) when(e is IOException or InvalidDataException or UnauthorizedAccessException){log("Skipping staging directory: "+name+"; "+e.Message);}
        }
        return result;
    }
    static bool Same(Stage a,Stage b)=>a.Name==b.Name&&a.Modified==b.Modified&&a.Files.SequenceEqual(b.Files);
    static string HashFile(string path){SafeFile(path);using var f=File.OpenRead(path);return Checks.Hash(f);}
    static void CopyFile(string source,string destination){
        SafeFile(source);
        using(var input=new FileStream(source,FileMode.Open,FileAccess.Read,FileShare.Read))using(var output=new FileStream(destination,FileMode.CreateNew,FileAccess.Write,FileShare.None)){OperationCancel.Copy(input,output);output.Flush(true);}
        Checks.Require(HashFile(source)==HashFile(destination),"Staging backup SHA256 mismatch: "+source);
    }
    internal static void ArchiveAndRemove(string root,IReadOnlyList<Stage> stages,string backup,string references,DateTime now,Action<string> log,Action? revalidate=null){
        if(stages.Count==0)return;
        // The installer caller selects the independently verified Windows volume. Tests use isolated temp directories.
        string sourceFull=Path.TrimEndingDirectorySeparator(Path.GetFullPath(root))+Path.DirectorySeparatorChar;
        Checks.Require(!Path.GetFullPath(backup).StartsWith(sourceFull,StringComparison.OrdinalIgnoreCase),"Backup cannot be inside staging root");
        Checks.Require(!Directory.Exists(backup)&&!File.Exists(backup),"Recovery backup already exists");
        SafeAncestors(Path.GetDirectoryName(backup)!);
        foreach(var s in stages)Checks.Require(Same(s,Inspect(root,s.Name,references,now,true)),"Staging directory changed: "+s.Name);
        Directory.CreateDirectory(backup);SafeAncestors(backup);
        var hashes=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
        foreach(var s in stages){
            string saved=Path.Combine(backup,s.Name);Directory.CreateDirectory(saved);SafeDirectory(saved);
            foreach(var file in s.Files){string source=Path.Combine(root,s.Name,file.Name),destination=Path.Combine(saved,file.Name);CopyFile(source,destination);hashes.Add(destination,HashFile(destination));}
        }
        // Verify every backup and all sources before deleting anything. Never recursive-delete unknown entries.
        foreach(var s in stages){
            Checks.Require(Same(s,Inspect(root,s.Name,references,now,true)),"Staging directory changed during backup: "+s.Name);
            foreach(var file in s.Files){string source=Path.Combine(root,s.Name,file.Name),destination=Path.Combine(backup,s.Name,file.Name);Checks.Require(HashFile(source)==hashes[destination]&&HashFile(destination)==hashes[destination],"Recovery backup/source changed: "+source);}
        }
        revalidate?.Invoke();
        OperationCancel.Check();
        // Every source already has a verified backup. Finish this deletion transaction safely.
        using var commit=OperationCancel.FinishSafely();
        SafeAncestors(root);SafeAncestors(backup);
        log("Verified recovery backup: "+backup);
        foreach(var s in stages){
            string path=Path.Combine(root,s.Name);SafeDirectory(path);
            foreach(var file in s.Files){string source=Path.Combine(path,file.Name),destination=Path.Combine(backup,s.Name,file.Name);Checks.Require(HashFile(source)==hashes[destination]&&HashFile(destination)==hashes[destination],"Recovery source/backup changed: "+source);File.Delete(source);}
            Directory.Delete(path,false);log("Removed abandoned staging directory: "+s.Name);
        }
    }
    // For a directory created by this invocation only. The original verified ZIP still exists.
    internal static void CleanupOwnStage(string root,string name,Action<string> log){
        string path=Path.Combine(root,name);if(!Directory.Exists(path))return;
        try{var s=Inspect(root,name,"",DateTime.UtcNow,false);foreach(var file in s.Files){string f=Path.Combine(path,file.Name);SafeFile(f);File.Delete(f);}Directory.Delete(path,false);log("Removed incomplete staging directory from current installation: "+name);}
        catch(Exception e){log("Could not clean current staging directory; leave for recovery: "+e.Message);}
    }
    // Report exact byte duplicates only; matching hashes never authorize deletion.
    internal static void ReportDuplicates(string efi,string references,Action<string> log){
        var files=new List<(string Path,long Bytes,string Hash)>();
        void Add(string path){
            SafeFile(path);var f=new FileInfo(path);files.Add((path,f.Length,HashFile(path)));
        }
        string root=Path.Combine(efi,"TabletOS");
        if(Directory.Exists(root)){
            SafeAncestors(root);
            foreach(var dir in Directory.EnumerateDirectories(root)){
                string name=Path.GetFileName(dir);
                if(!StageName.IsMatch(name)&&!Regex.IsMatch(name,@"^[0-9a-f-]{36}-[A-Za-z0-9.+~_-]{1,100}$"))continue;
                SafeDirectory(dir);
                foreach(var file in Directory.EnumerateFiles(dir))if(Allowed.Contains(Path.GetFileName(file)))Add(file);
            }
        }
        string aliases=Path.Combine(efi,"TOSBOOT");
        if(Directory.Exists(aliases)){
            SafeAncestors(aliases);
            foreach(var file in Directory.EnumerateFiles(aliases))if(Regex.IsMatch(Path.GetFileName(file),@"^(?:[0-9A-F]{8}|R[0-9A-F]{7})\.EFI$",RegexOptions.IgnoreCase)){
                Add(file);log("TOSBOOT alias (preserved): "+Path.GetFileName(file)+"; literal config reference="+references.Contains(Path.GetFileName(file),StringComparison.OrdinalIgnoreCase));
            }
        }
        foreach(var group in files.GroupBy(x=>(x.Bytes,x.Hash)).Where(g=>g.Count()>1)){
            log($"Duplicate content: {group.Count()} copies, {group.Key.Bytes/1048576.0:F2} MiB each; SHA256={group.Key.Hash} (report only)");
            foreach(var file in group)log("  "+file.Path);
        }
        log($"Known TabletOS files: {files.Count}; total logical bytes {files.Sum(x=>x.Bytes)}. Committed slots and TOSBOOT aliases are not stage-recovery candidates; Add / Repair can replace verified obsolete kits after confirmation.");
    }
    internal static void SelfTest(Action<bool,string> test){
        string tmp=Path.Combine(Path.GetTempPath(),"tabletos-recovery-test-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(tmp);
        try{
            string root=Path.Combine(tmp,"TabletOS");Directory.CreateDirectory(root);var now=DateTime.UtcNow;var past=now.AddHours(-2);
            string Make(string name,string file,DateTime modified){string path=Path.Combine(root,name);Directory.CreateDirectory(path);File.WriteAllText(Path.Combine(path,file),"fixture "+name);File.SetLastWriteTimeUtc(Path.Combine(path,file),modified);Directory.SetLastWriteTimeUtc(path,modified);return path;}
            string abandoned=Make(".stage-20261204T040252-aa1f93c5","initrd.img",past);
            string recent=Make(".stage-20261204T050252-aa1f93c6","vmlinuz",now);
            string unknown=Make(".stage-20261204T030252-aa1f93c7","custom.efi",past);
            string referenced=Make(".stage-20261204T020252-aa1f93c8","vmlinuz",past);
            string slot=Make("a-committed-slot","vmlinuz",past);
            string references="loader "+Path.GetFileName(referenced);var found=Find(root,references,now,_=>{});
            test(found.Count==1&&found[0].Name==Path.GetFileName(abandoned),"ESP recovery selects only old, recognized, unreferenced stages");
            var conflict=Path.Combine(tmp,"conflict");Directory.CreateDirectory(conflict);bool rejected=false;try{ArchiveAndRemove(root,found,conflict,references,now,_=>{});}catch(InvalidDataException){rejected=true;}
            test(rejected&&Directory.Exists(abandoned),"existing recovery backup refused without source deletion");
            var saved=Path.Combine(tmp,"backup");var expected=File.ReadAllBytes(Path.Combine(abandoned,"initrd.img"));
            ArchiveAndRemove(root,found,saved,references,now,_=>{});
            test(!Directory.Exists(abandoned)&&File.ReadAllBytes(Path.Combine(saved,found[0].Name,"initrd.img")).SequenceEqual(expected),"verified backup before staging cleanup");
            test(Directory.Exists(recent)&&Directory.Exists(unknown)&&Directory.Exists(referenced)&&Directory.Exists(slot),"recent, unknown, referenced and committed boot files preserved");
            string changed=Make(".stage-20261204T010252-aa1f93c9","vmlinuz",past);var plan=Find(root,references,now,_=>{});File.AppendAllText(Path.Combine(changed,"vmlinuz"),"changed");rejected=false;
            try{ArchiveAndRemove(root,plan,Path.Combine(tmp,"changed-backup"),references,now,_=>{});}catch(InvalidDataException){rejected=true;}
            test(rejected&&File.Exists(Path.Combine(changed,"vmlinuz")),"changed staging plan rejected before deletion");
            string dupSlot=Path.Combine(root,"d40cb3a7-22cd-4c30-ba5d-0bc0b67788b7-test");Directory.CreateDirectory(dupSlot);File.WriteAllText(Path.Combine(dupSlot,"grubia32.efi"),"same loader");
            string aliases=Path.Combine(tmp,"TOSBOOT");Directory.CreateDirectory(aliases);string alias=Path.Combine(aliases,"R1234567.EFI");File.WriteAllText(alias,"same loader");
            var messages=new List<string>();ReportDuplicates(tmp,"loader R1234567.EFI",messages.Add);
            test(messages.Any(x=>x.Contains("Duplicate content: 2 copies"))&&messages.Any(x=>x.Contains("literal config reference=True"))&&File.Exists(alias),"duplicates and active alias reported without deletion");
            bool guardRan=false;rejected=false;
            string guarded=Make(".stage-20261204T000252-aa1f93ca","vmlinuz",past);var guardedPlan=Find(root,references,now,_=>{});
            try{ArchiveAndRemove(root,guardedPlan,Path.Combine(tmp,"guard-backup"),references,now,_=>{},()=>{guardRan=true;throw new InvalidDataException("config changed");});}catch(InvalidDataException){rejected=true;}
            test(guardRan&&rejected&&Directory.Exists(guarded)&&File.Exists(alias),"changed EFI configuration blocks deletion after backup");
            CleanupOwnStage(root,Path.GetFileName(recent),_=>{});test(!Directory.Exists(recent)&&Directory.Exists(slot),"failed current stage cleanup leaves committed slots untouched");
        }finally{Directory.Delete(tmp,true);}
    }
}
