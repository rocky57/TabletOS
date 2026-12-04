using System.Text;
using System.Text.RegularExpressions;

namespace TabletOS;
// Recovery and publication of ordinary files on the verified internal ESP.
// This helper never opens a physical disk, changes NVRAM or deletes a boot slot.
static class EfiCommit {
    internal static readonly string[] Names=["vmlinuz","initrd.img","grubia32.efi","loader.sha256"];
    static readonly Regex StampPattern=new(@"^[0-9]{8}T[0-9]{6}-[0-9a-f]{8}$",RegexOptions.CultureInvariant);
    internal sealed record Config(byte[] Original,byte[] Prepared,bool WasPresent,string? Stamp);
    internal static void VerifyFile(string path,FileSpec spec){
        var info=new FileInfo(path);
        Checks.Require(info.Exists&&(info.Attributes&FileAttributes.ReparsePoint)==0&&info.Length==spec.Size,"Missing, redirected or wrong-size EFI file: "+path);
        using var f=File.OpenRead(path);Checks.Require(Checks.Hash(f)==spec.Sha256,"EFI SHA256 mismatch: "+path);
    }
    internal static void VerifyKit(string path,IReadOnlyDictionary<string,FileSpec> specs){
        var dir=new DirectoryInfo(path);
        Checks.Require(dir.Exists&&(dir.Attributes&FileAttributes.ReparsePoint)==0,"Missing or redirected boot slot: "+path);
        Checks.Require(dir.EnumerateFileSystemInfos().Select(x=>x.Name).OrderBy(x=>x,StringComparer.Ordinal).SequenceEqual(Names.OrderBy(x=>x,StringComparer.Ordinal),StringComparer.OrdinalIgnoreCase),"Unexpected boot slot contents: "+path);
        foreach(var n in Names)VerifyFile(Path.Combine(path,n),specs[n]);
        Checks.VerifyLoaderFile(Path.Combine(path,"grubia32.efi"),specs["grubia32.efi"].Sha256);
    }
    internal static void VerifyAlias(string path,FileSpec spec){VerifyFile(path,spec);Checks.VerifyLoaderFile(path,spec.Sha256);}
    internal static string? FindStage(string parent,IReadOnlyDictionary<string,FileSpec> specs,string? preferred,Action<string> log){
        if(!Directory.Exists(parent))return null;var found=new List<string>();
        foreach(var stage in Directory.EnumerateDirectories(parent,".stage-*")){
            OperationCancel.Check();string name=Path.GetFileName(stage);if(!name.StartsWith(".stage-",StringComparison.Ordinal)||!StampPattern.IsMatch(name[7..]))continue;
            try{VerifyKit(stage,specs);found.Add(stage);}catch(Exception ex) when(ex is IOException or InvalidDataException or UnauthorizedAccessException){log("Not a complete matching stage: "+stage+"; "+ex.Message);}
        }
        if(found.Count>1&&preferred!=null){var exact=found.Where(x=>Path.GetFileName(x)==".stage-"+preferred).ToList();if(exact.Count==1)return exact[0];}
        Checks.Require(found.Count<=1,"Multiple matching stages; inspect before recovery. No stage overwritten.");return found.SingleOrDefault();
    }
    internal static string? FindAlias(string alias,FileSpec spec,string? preferred,Action<string> log){
        var dir=Path.GetDirectoryName(alias)!;if(!Directory.Exists(dir))return null;var found=new List<string>();var prefix=Path.GetFileName(alias)+".stage-";
        foreach(var path in Directory.EnumerateFiles(dir,prefix+"*")){
            var name=Path.GetFileName(path);if(!name.StartsWith(prefix,StringComparison.OrdinalIgnoreCase)||!StampPattern.IsMatch(name[prefix.Length..]))continue;
            try{VerifyAlias(path,spec);found.Add(path);}catch(Exception ex) when(ex is IOException or InvalidDataException or UnauthorizedAccessException){log("Not a matching staged loader: "+path+"; "+ex.Message);}
        }
        if(found.Count>1&&preferred!=null){var exact=found.Where(x=>Path.GetFileName(x).Equals(prefix+preferred,StringComparison.OrdinalIgnoreCase)).ToList();if(exact.Count==1)return exact[0];}
        Checks.Require(found.Count<=1,"Multiple matching staged loaders; inspect before recovery.");return found.SingleOrDefault();
    }
    internal static string ProtectPendingStages(string root,string conf,string refs,Action<string> log){
        if(!Directory.Exists(root))return refs;
        foreach(var stage in Directory.EnumerateDirectories(root,".stage-*")){
            OperationCancel.Check();string name=Path.GetFileName(stage);if(!name.StartsWith(".stage-",StringComparison.Ordinal)||!StampPattern.IsMatch(name[7..]))continue;
            string stamp=name[7..];
            // A complete-looking kit with a recovery pair may be resumable. Only
            // Install (with the matching verified ZIP) can prove it is complete.
            if(Names.All(n=>File.Exists(Path.Combine(stage,n)))&&File.Exists(conf+".tabletos-"+stamp+".bak")&&File.Exists(conf+".tabletos-new-"+stamp)){
                refs+="\n"+name;log("Pending EFI transaction retained; select its matching ZIP to resume: "+name);
            }
        }
        return refs;
    }
    internal static byte[] ReadConfig(string path){
        var f=new FileInfo(path);Checks.Require(f.Exists&&f.Length>0&&f.Length<1024*1024&&(f.Attributes&FileAttributes.ReparsePoint)==0,"Missing, empty or unsafe rEFInd config: "+path);
        byte[] raw=File.ReadAllBytes(path);Checks.ReadUtf8(raw);return raw;
    }
    internal static byte[] Render(byte[] old,string slot,Guid? guid)=>new UTF8Encoding(false).GetBytes(Checks.RenderRepairRefind(Checks.ReadUtf8(old),slot,guid));
    // Do not guess from the oldest/newest .bak. A missing active config is recoverable
    // only from an exact matching prepared/previous pair for the selected ZIP and ESP.
    internal static Config ResolveConfig(string conf,string slot,Guid? guid,Action<string> log){
        if(File.Exists(conf)){var old=ReadConfig(conf);return new(old,Render(old,slot,guid),true,null);}
        var matches=new List<Config>();string prefix=Path.GetFileName(conf)+".tabletos-new-";
        foreach(var prepared in Directory.EnumerateFiles(Path.GetDirectoryName(conf)!,prefix+"*")){
            string name=Path.GetFileName(prepared);if(!name.StartsWith(prefix,StringComparison.Ordinal))continue;string stamp=name[prefix.Length..];if(!StampPattern.IsMatch(stamp))continue;
            string backup=conf+".tabletos-"+stamp+".bak";if(!File.Exists(backup))continue;
            try{var old=ReadConfig(backup);var next=ReadConfig(prepared);var rendered=Render(old,slot,guid);
                if(next.SequenceEqual(rendered)&&Regex.IsMatch(Checks.ReadUtf8(next),@"(?m)^# BEGIN TABLETOS-REPAIR "+Regex.Escape(slot)+@"\r?$"))matches.Add(new(old,next,false,stamp));
            }catch(Exception ex) when(ex is IOException or InvalidDataException or UnauthorizedAccessException or DecoderFallbackException){log("Cannot validate recovery config pair: "+stamp+"; "+ex.Message);}
        }
        Checks.Require(matches.Count>0&&matches.All(x=>x.Original.SequenceEqual(matches[0].Original)&&x.Prepared.SequenceEqual(matches[0].Prepared)),"Active refind.conf missing; no unique matching prepared/backup contents for this ZIP. Restore your known working config first; no guessed recovery.");
        var match=matches.OrderByDescending(x=>x.Stamp,StringComparer.Ordinal).First();
        log("Missing refind.conf: exact matching backup/prepared pair "+match.Stamp+" found; restoration requires confirmation.");return match;
    }
    internal static bool ConfigUnchanged(string conf,Config plan)=>plan.WasPresent?File.Exists(conf)&&ReadConfig(conf).SequenceEqual(plan.Original):!File.Exists(conf)&&!Directory.Exists(conf);
    internal static void WriteConfig(string path,byte[] bytes){
        // Same direct write + Flush(true) + readback as the successful manual repair.
        // No FAT replacement rename, and the original/next bytes are backed up first.
        if(File.Exists(path))Checks.Require((File.GetAttributes(path)&FileAttributes.ReparsePoint)==0,"Redirected config");
        using(var f=new FileStream(path,FileMode.Create,FileAccess.Write,FileShare.None)){f.Write(bytes);f.Flush(true);}
        Checks.Require(ReadConfig(path).SequenceEqual(bytes),"rEFInd config read-back mismatch");
    }
    internal static void RestoreConfig(string conf,Config plan,Action<string> log){
        // A missing file, expected old/new data, or partial prefix from our direct write
        // is recoverable. Do not overwrite an unexpected third-party configuration.
        if(File.Exists(conf)){
            var f=new FileInfo(conf);Checks.Require(f.Length<1024*1024&&(f.Attributes&FileAttributes.ReparsePoint)==0,"Unsafe rollback destination");
            var actual=File.ReadAllBytes(conf);
            Checks.Require(actual.SequenceEqual(plan.Original)||actual.Length<=plan.Prepared.Length&&plan.Prepared.AsSpan(0,actual.Length).SequenceEqual(actual)||actual.Length<=plan.Original.Length&&plan.Original.AsSpan(0,actual.Length).SequenceEqual(actual),"Unexpected config during rollback; keep verified Windows backup.");
        }
        WriteConfig(conf,plan.Original);log("Original rEFInd config restored and read back");
    }
    internal static void BackupFile(string source,string destination,FileSpec spec){
        VerifyFile(source,spec);
        using(var input=File.OpenRead(source))using(var output=new FileStream(destination,FileMode.CreateNew,FileAccess.Write,FileShare.None)){OperationCancel.Copy(input,output);output.Flush(true);}
        VerifyFile(destination,spec);
    }
    internal static void VerifyFinal(string target,string alias,string conf,IReadOnlyDictionary<string,FileSpec> specs,byte[] next){
        VerifyKit(target,specs);VerifyAlias(alias,specs["grubia32.efi"]);Checks.Require(ReadConfig(conf).SequenceEqual(next),"Final refind.conf differs from prepared configuration");
    }
    internal static void SelfTest(Action<bool,string> test){
        string root=Path.Combine(Path.GetTempPath(),"tabletos-efi-commit-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(root);
        try{
            string stamp="20261204T144006-a0b0c4df",slot="d40cb3a7-22cd-4c30-ba5d-0bc0b67788b7-test-0123456789ab";var guid=Guid.Parse("d1e560a0-0d0e-4bb2-ab42-34dc86970732");
            string stage=Path.Combine(root,".stage-"+stamp),target=Path.Combine(root,slot),alias=Path.Combine(root,Checks.RepairLoaderName(slot)),conf=Path.Combine(root,"refind.conf");Directory.CreateDirectory(stage);
            var pe=new byte[4096];pe[0]=77;pe[1]=90;BitConverter.GetBytes(128).CopyTo(pe,60);pe[128]=80;pe[129]=69;pe[132]=76;pe[133]=1;BitConverter.GetBytes((ushort)224).CopyTo(pe,148);BitConverter.GetBytes((ushort)0x10b).CopyTo(pe,152);BitConverter.GetBytes((ushort)10).CopyTo(pe,220);
            var specs=new Dictionary<string,FileSpec>();foreach(var n in Names){byte[] b=n=="grubia32.efi"?pe:Encoding.ASCII.GetBytes(n);File.WriteAllBytes(Path.Combine(stage,n),b);specs[n]=new FileSpec(b.Length,Checks.Hash(b));}
            string stagedAlias=alias+".stage-"+stamp;File.WriteAllBytes(stagedAlias,pe);
            test(FindStage(root,specs,null,_=>{})==stage&&FindAlias(alias,specs["grubia32.efi"],stamp,_=>{})==stagedAlias,"complete matching pending kit and alias reused");
            File.WriteAllText(Path.Combine(stage,"initrd.img"),"bad");test(FindStage(root,specs,null,_=>{})==null,"corrupt pending kit never promoted");File.WriteAllText(Path.Combine(stage,"initrd.img"),"initrd.img");
            var old=Encoding.UTF8.GetBytes("timeout 0\nscanfor internal,external,manual\n");var next=Render(old,slot,guid);
            File.WriteAllBytes(conf+".tabletos-"+stamp+".bak",old);File.WriteAllBytes(conf+".tabletos-new-"+stamp,next);
            test(ProtectPendingStages(root,conf,"",_=>{}).Contains(Path.GetFileName(stage)),"complete-looking pending stage protected from cleanup");
            bool wrong=false;try{ResolveConfig(conf,slot+"x",guid,_=>{});}catch(InvalidDataException){wrong=true;}test(wrong,"wrong ZIP cannot recover missing config");
            var plan=ResolveConfig(conf,slot,guid,_=>{});test(!plan.WasPresent&&plan.Stamp==stamp&&ConfigUnchanged(conf,plan),"missing active config recovered only from matching pair");
            string copyStage=Path.Combine(root,".stage-20261204T150000-11111111");Directory.CreateDirectory(copyStage);foreach(var n in Names)File.Copy(Path.Combine(stage,n),Path.Combine(copyStage,n));
            bool ambiguous=false;try{FindStage(root,specs,null,_=>{});}catch(InvalidDataException){ambiguous=true;}test(ambiguous&&FindStage(root,specs,stamp,_=>{})==stage,"ambiguous matching stages require explicit recovery pair");Directory.Delete(copyStage,true);
            Directory.Move(stage,target);File.Move(stagedAlias,alias);WriteConfig(conf,next);VerifyFinal(target,alias,conf,specs,next);test(true,"verified final names and direct config write");
            File.WriteAllBytes(conf,next[..10]);RestoreConfig(conf,plan,_=>{});test(File.ReadAllBytes(conf).SequenceEqual(old),"partial config write rolls back to original");
            File.WriteAllText(conf,"unrelated config");bool refused=false;try{RestoreConfig(conf,plan,_=>{});}catch(InvalidDataException){refused=true;}test(refused&&File.ReadAllText(conf)=="unrelated config","unexpected config is never overwritten by rollback");
            WriteConfig(conf,next);File.Delete(alias);refused=false;try{VerifyFinal(target,alias,conf,specs,next);}catch(InvalidDataException){refused=true;}test(refused,"missing final loader prevents success");
        }finally{Directory.Delete(root,true);}
    }
}
