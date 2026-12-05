using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace TabletOS;

// Replacement is separate from stage-only recovery. All deleted bytes must be
// recognized, backed up outside the ESP and verified again immediately before deletion.
static class EfiReplacement {
    static readonly Regex SlotPattern=new(@"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}-[A-Za-z0-9.+~_-]{1,87}-[0-9a-f]{12}$",RegexOptions.CultureInvariant);
    internal sealed record Entry(string Relative,FileSpec Spec);
    internal sealed record Plan(string[] Slots,Entry[] Old,byte[] Original,byte[] Interim,byte[] Final){internal long Bytes=>Old.Sum(x=>x.Spec.Size);}
    static void SafeDirectory(string path){var a=File.GetAttributes(path);Checks.Require((a&FileAttributes.Directory)!=0&&(a&FileAttributes.ReparsePoint)==0,"Unsafe directory: "+path);}
    static void SafeParents(string path){for(var d=new DirectoryInfo(path);d!=null;d=d.Parent)SafeDirectory(d.FullName);}
    static bool Present(string p){try{File.GetAttributes(p);return true;}catch(FileNotFoundException){return false;}catch(DirectoryNotFoundException){return false;}}
    static void EnsureDirectory(string path){
        if(Present(path)){SafeParents(path);return;}
        var parent=Path.GetDirectoryName(path);Checks.Require(parent!=null,"Cannot create root directory");EnsureDirectory(parent!);Directory.CreateDirectory(path);SafeParents(path);
    }
    static string At(string root,string relative){
        var parts=relative.Split('/');
        Checks.Require((parts.Length==3&&parts[0]=="TabletOS"&&SlotPattern.IsMatch(parts[1])&&EfiCommit.Names.Contains(parts[2],StringComparer.Ordinal))||(parts.Length==2&&parts[0]=="TOSBOOT"&&Regex.IsMatch(parts[1],@"^(?:[0-9A-F]{8}|R[0-9A-F]{7})\.EFI$",RegexOptions.CultureInvariant)),"Invalid managed EFI path: "+relative);
        return Path.Combine(new[]{root}.Concat(parts).ToArray());
    }
    static FileSpec Spec(string p){SafeParents(Path.GetDirectoryName(p)!);var f=new FileInfo(p);Checks.Require(f.Exists&&(f.Attributes&(FileAttributes.Directory|FileAttributes.ReparsePoint))==0&&f.Length>0&&f.Length<=256L*1048576,"Unsafe managed file: "+p);using var s=File.OpenRead(p);return new(f.Length,Checks.Hash(s));}
    static bool Refers(string text,string slot)=>text.Contains(slot,StringComparison.OrdinalIgnoreCase)||text.Contains(Checks.CompatLoaderName(slot),StringComparison.OrdinalIgnoreCase)||text.Contains(Checks.RepairLoaderName(slot),StringComparison.OrdinalIgnoreCase);
    // Remove only complete, unmodified installer-generated stanzas. Both historical
    // same-ESP and explicit-GUID forms are accepted, with either line ending.
    internal static string StripManaged(string text,string slot,Guid? guid){
        foreach(string kind in new[]{"TABLETOS","TABLETOS-COMPAT","TABLETOS-REPAIR"}){
            string begin="# BEGIN "+kind+" "+slot,end="# END "+kind+" "+slot;
            var starts=Regex.Matches(text,@"(?m)^"+Regex.Escape(begin)+@"\r?$");var ends=Regex.Matches(text,@"(?m)^"+Regex.Escape(end)+@"\r?$");
            if(starts.Count==0&&ends.Count==0)continue;
            Checks.Require(starts.Count==1&&ends.Count==1&&starts[0].Index<ends[0].Index,"Ambiguous managed boot entry: "+slot);
            int last=ends[0].Index+ends[0].Length;if(last<text.Length&&text[last]=='\n')last++;
            string block=text[starts[0].Index..last];string normalized=block.Replace("\r\n","\n");
            string Expected(Guid? g){
                string generated=kind=="TABLETOS"?Checks.RenderRefind("",slot):kind=="TABLETOS-COMPAT"?Checks.RenderCompatRefind("",slot,g):Checks.RenderRepairRefind("",slot,g);
                int start=generated.IndexOf(begin,StringComparison.Ordinal),stop=generated.IndexOf(end,StringComparison.Ordinal);
                return generated[start..(stop+end.Length)]+"\n";
            }
            Checks.Require(normalized==Expected(guid)||normalized==Expected(null),"Modified managed boot entry: "+slot);
            text=text.Remove(starts[0].Index,last-starts[0].Index);
        }
        return text;
    }
    // Read other boot configuration references, including firmware entries. No
    // recursive deletion; redirected folders or unreadable configs block replacement.
    internal static string OtherReferences(string efi,string conf,string firmware){
        SafeParents(efi);var result=new StringBuilder(firmware);int count=0;
        void Walk(string dir,int depth){
            Checks.Require(depth<=20,"Unexpected EFI directory nesting");SafeDirectory(dir);
            foreach(var path in Directory.EnumerateFileSystemEntries(dir)){
                OperationCancel.Check();var a=File.GetAttributes(path);Checks.Require((a&FileAttributes.ReparsePoint)==0,"Redirected EFI entry: "+path);
                if((a&FileAttributes.Directory)!=0){Walk(path,depth+1);continue;}
                if(string.Equals(path,conf,StringComparison.OrdinalIgnoreCase))continue;
                string ext=Path.GetExtension(path).ToLowerInvariant();if(ext is not (".cfg" or ".conf" or ".csv" or ".nsh"))continue;
                Checks.Require(++count<=512&&new FileInfo(path).Length<=1024*1024,"Unexpected EFI configuration volume");
                result.Append('\n').Append(File.ReadAllText(path));
                Checks.Require(result.Length<=16*1024*1024,"Too many EFI configuration references");
            }
        }
        Walk(efi,0);return result.ToString();
    }
    internal static Plan? Discover(string efi,string current,Guid? guid,byte[] original,string external,Action<string> log){
        string root=Path.Combine(efi,"TabletOS");if(!Directory.Exists(root))return null;
        SafeParents(root);string text=Checks.ReadUtf8(original);
        Checks.Require(!Regex.IsMatch(text,@"(?im)^\s*include(?:\s|$)"),"rEFInd include directive: automatic replacement is unsafe; preserve old boot slots.");
        var dirs=Directory.EnumerateDirectories(root).Select(x=>Path.GetFileName(x)).Where(x=>x!=null&&SlotPattern.IsMatch(x)).Select(x=>x!).OrderBy(x=>x,StringComparer.Ordinal).ToArray();
        var result=new List<Entry>();var slots=new List<string>();string pruned=text;
        var all=dirs.Append(current).Distinct(StringComparer.OrdinalIgnoreCase).ToArray();
        foreach(string slot in dirs.Where(x=>!x.Equals(current,StringComparison.OrdinalIgnoreCase))){
            OperationCancel.Check();try{
                string[] aliases=[Checks.CompatLoaderName(slot),Checks.RepairLoaderName(slot)];
                Checks.Require(!all.Any(other=>!other.Equals(slot,StringComparison.OrdinalIgnoreCase)&&aliases.Intersect(new[]{Checks.CompatLoaderName(other),Checks.RepairLoaderName(other)},StringComparer.OrdinalIgnoreCase).Any()),"Short loader name collision");
                string next=StripManaged(pruned,slot,guid);
                Checks.Require(!Refers(next,slot)&&!Refers(external,slot),"Custom or external boot reference; preserved");
                var kit=Path.Combine(root,slot);SafeParents(kit);
                var specs=EfiCommit.Names.ToDictionary(n=>n,n=>Spec(Path.Combine(kit,n)),StringComparer.Ordinal);
                EfiCommit.VerifyKit(kit,specs);
                string hash=Checks.Hash(Encoding.ASCII.GetBytes(specs["vmlinuz"].Sha256+"\n"+specs["initrd.img"].Sha256+"\n"));
                Checks.Require(slot.EndsWith("-"+hash[..12],StringComparison.Ordinal),"Slot kernel/initrd fingerprint mismatch");
                Checks.Require(specs["loader.sha256"].Size<=128&&File.ReadAllText(Path.Combine(kit,"loader.sha256")).Trim()==specs["grubia32.efi"].Sha256,"Slot GRUB fingerprint mismatch");
                var entries=EfiCommit.Names.Select(n=>new Entry("TabletOS/"+slot+"/"+n,specs[n])).ToList();
                foreach(var name in aliases){string rel="TOSBOOT/"+name,path=At(efi,rel);if(!Present(path))continue;SafeParents(Path.GetDirectoryName(path)!);EfiCommit.VerifyAlias(path,specs["grubia32.efi"]);entries.Add(new(rel,specs["grubia32.efi"]));}
                // Leave unknown aliases untouched; if one contains identical old GRUB
                // bytes it could still refer to the old slot, so keep that slot too.
                string aliasDir=Path.Combine(efi,"TOSBOOT");
                if(Directory.Exists(aliasDir)){SafeParents(aliasDir);foreach(var path in Directory.EnumerateFiles(aliasDir)){
                    if(aliases.Contains(Path.GetFileName(path),StringComparer.OrdinalIgnoreCase))continue;
                    if(Path.GetExtension(path).Equals(".efi",StringComparison.OrdinalIgnoreCase)&&new FileInfo(path).Length==specs["grubia32.efi"].Size)Checks.Require(Spec(path).Sha256!=specs["grubia32.efi"].Sha256,"Unrecognized alias with matching GRUB bytes");
                }}
                pruned=next;slots.Add(slot);result.AddRange(entries);log("Replace candidate: "+slot+"; "+(entries.Sum(x=>x.Spec.Size)/1048576.0).ToString("F2")+" MiB");
            }catch(Exception e) when(e is IOException or InvalidDataException or UnauthorizedAccessException or DecoderFallbackException){log("Preserved old slot "+slot+": "+e.Message);}
        }
        if(slots.Count==0)return null;
        if(string.IsNullOrWhiteSpace(pruned))pruned="# TabletOS replacement in progress\n";
        var interim=new UTF8Encoding(false).GetBytes(pruned);return new(slots.ToArray(),result.ToArray(),original,interim,EfiCommit.Render(interim,current,guid));
    }
    static void WriteNew(string path,byte[] data){using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){f.Write(data);f.Flush(true);}Checks.Require(File.ReadAllBytes(path).SequenceEqual(data),"Backup read-back mismatch: "+path);}
    static void CopyNew(string source,string destination,FileSpec spec,Action<string>? created=null){
        EfiCommit.VerifyFile(source,spec);EnsureDirectory(Path.GetDirectoryName(destination)!);
        using(var input=File.OpenRead(source))using(var output=new FileStream(destination,FileMode.CreateNew,FileAccess.Write,FileShare.None)){created?.Invoke(destination);OperationCancel.Copy(input,output);output.Flush(true);}EfiCommit.VerifyFile(destination,spec);
    }
    static void VerifyEntries(string root,IEnumerable<Entry> entries){foreach(var e in entries){string p=At(root,e.Relative);SafeParents(Path.GetDirectoryName(p)!);EfiCommit.VerifyFile(p,e.Spec);}}
    static bool Prefix(byte[] actual,byte[] expected)=>actual.Length<=expected.Length&&expected.AsSpan(0,actual.Length).SequenceEqual(actual);
    static void CheckRollbackConfig(string conf,Plan plan){
        if(!Present(conf))return;var f=new FileInfo(conf);Checks.Require(f.Exists&&f.Length<1024*1024&&(f.Attributes&FileAttributes.ReparsePoint)==0,"Unsafe config during rollback");var raw=File.ReadAllBytes(conf);
        Checks.Require(Prefix(raw,plan.Original)||Prefix(raw,plan.Interim)||Prefix(raw,plan.Final),"Unexpected config during rollback; do not overwrite external changes");
    }
    static void DeleteCreated(string path,string source,FileSpec spec){
        if(!Present(path))return;SafeParents(Path.GetDirectoryName(path)!);var f=new FileInfo(path);Checks.Require(f.Exists&&(f.Attributes&FileAttributes.ReparsePoint)==0&&f.Length<=spec.Size,"Unexpected new file during rollback");
        // A failed copy can leave a prefix; prove it belongs to this transaction.
        EfiCommit.VerifyFile(source,spec);using(var a=File.OpenRead(path))using(var b=File.OpenRead(source)){var x=new byte[65536];var y=new byte[65536];while(true){int n=a.Read(x,0,x.Length);if(n==0)break;b.ReadExactly(y.AsSpan(0,n));Checks.Require(x.AsSpan(0,n).SequenceEqual(y.AsSpan(0,n)),"Unexpected new bytes during rollback");}}
        File.Delete(path);
    }
    // All paths here are either exact validated managed paths, or Windows backups.
    // The caller supplies real ESP identity/remount checks. Tests inject harmless ones.
    internal static void Commit(string efi,string conf,Plan plan,Entry[] incoming,string backup,long required,Func<long> free,Action revalidate,Action remount,Action<string> log,Action? fault=null){
        SafeParents(efi);SafeParents(backup);
        string oldRoot=Path.Combine(backup,"old"),newRoot=Path.Combine(backup,"new");
        Checks.Require(!Path.GetFullPath(backup).StartsWith(Path.TrimEndingDirectorySeparator(Path.GetFullPath(efi))+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase),"Backup cannot be on EFI");
        VerifyEntries(efi,plan.Old);VerifyEntries(newRoot,incoming);
        foreach(var e in plan.Old)CopyNew(At(efi,e.Relative),At(oldRoot,e.Relative),e.Spec);
        WriteNew(Path.Combine(backup,"refind.conf"),plan.Original);WriteNew(Path.Combine(backup,"interim.conf"),plan.Interim);WriteNew(Path.Combine(backup,"prepared.conf"),plan.Final);
        // Journal kept even if Windows loses power. No reboot until verification succeeds.
        WriteNew(Path.Combine(backup,"transaction.json"),JsonSerializer.SerializeToUtf8Bytes(new{schema=1,old=plan.Old,incoming,slots=plan.Slots,originalConfigSha256=Checks.Hash(plan.Original),interimConfigSha256=Checks.Hash(plan.Interim),finalConfigSha256=Checks.Hash(plan.Final)}));
        VerifyEntries(oldRoot,plan.Old);VerifyEntries(efi,plan.Old);VerifyEntries(newRoot,incoming);revalidate();
        Checks.Require(EfiCommit.ReadConfig(conf).SequenceEqual(plan.Original),"rEFInd config changed; nothing removed");
        Checks.Require(free()+plan.Bytes>=required,"Not enough projected EFI space; nothing removed");
        OperationCancel.Check();using var critical=OperationCancel.FinishSafely();
        var created=new List<Entry>();var madeDirs=new HashSet<string>(StringComparer.OrdinalIgnoreCase);bool touched=false;
        try{
            log("Verified Windows backup: "+backup);touched=true;
            EfiCommit.WriteConfig(conf,plan.Interim);
            foreach(var e in plan.Old.OrderBy(x=>x.Relative.StartsWith("TOSBOOT/",StringComparison.Ordinal)?0:1)){
                VerifyEntries(oldRoot,new[]{e});VerifyEntries(efi,new[]{e});File.Delete(At(efi,e.Relative));
            }
            foreach(var slot in plan.Slots)Directory.Delete(Path.Combine(efi,"TabletOS",slot),false);
            fault?.Invoke();
            Checks.Require(free()>=required,"Actual free space insufficient after cleanup; rolling back");
            foreach(var e in incoming){
                string dest=At(efi,e.Relative);if(Present(dest)){VerifyEntries(efi,new[]{e});continue;}
                string parent=Path.GetDirectoryName(dest)!;if(!Directory.Exists(parent)){madeDirs.Add(parent);}
                CopyNew(At(newRoot,e.Relative),dest,e.Spec,_=>created.Add(e));
            }
            VerifyEntries(efi,incoming);EfiCommit.WriteConfig(conf,plan.Final);remount();
            VerifyEntries(efi,incoming);Checks.Require(EfiCommit.ReadConfig(conf).SequenceEqual(plan.Final),"Final config mismatch");
            Checks.Require(plan.Old.All(e=>!Present(At(efi,e.Relative))),"Obsolete EFI file still present after remount");
            WriteNew(Path.Combine(backup,"committed.txt"),Encoding.UTF8.GetBytes("COMMITTED FILES VERIFIED\n"));
        }catch{
            if(touched)try{
                // Caller revalidates the mounted ESP before touching it in recovery.
                remount();CheckRollbackConfig(conf,plan);
                foreach(var e in created.AsEnumerable().Reverse())DeleteCreated(At(efi,e.Relative),At(newRoot,e.Relative),e.Spec);
                foreach(var dir in madeDirs)if(Directory.Exists(dir)&&!Directory.EnumerateFileSystemEntries(dir).Any())Directory.Delete(dir,false);
                foreach(var e in plan.Old.OrderBy(x=>x.Relative.StartsWith("TOSBOOT/",StringComparison.Ordinal)?1:0)){
                    string dest=At(efi,e.Relative);if(Present(dest))VerifyEntries(efi,new[]{e});else CopyNew(At(oldRoot,e.Relative),dest,e.Spec);
                }
                VerifyEntries(efi,plan.Old);EfiCommit.WriteConfig(conf,plan.Original);remount();VerifyEntries(efi,plan.Old);Checks.Require(EfiCommit.ReadConfig(conf).SequenceEqual(plan.Original),"Rollback config mismatch");
                WriteNew(Path.Combine(backup,"rolled-back.txt"),Encoding.UTF8.GetBytes("Original boot files and config restored and verified\n"));log("EFI replacement rolled back; previous boot kit restored. Matching OLD SD is required.");
            }catch(Exception ex){log("Automatic replacement rollback FAILED: "+ex.Message+". Keep Windows backup: "+backup+". Do not select TabletOS at reboot.");}
            throw;
        }
        log("COMMITTED FILES VERIFIED after EFI remount; archived "+plan.Slots.Length+" old slot(s). Backup: "+backup);
    }
    internal static Entry[] Incoming(string current,IReadOnlyDictionary<string,FileSpec> specs)=>EfiCommit.Names.Select(n=>new Entry("TabletOS/"+current+"/"+n,specs[n])).Append(new Entry("TOSBOOT/"+Checks.RepairLoaderName(current),specs["grubia32.efi"])).ToArray();
    internal static void PrepareIncoming(Package p,string backup,Entry[] entries){
        string root=Path.Combine(backup,"new");
        foreach(var e in entries){string dest=At(root,e.Relative);EnsureDirectory(Path.GetDirectoryName(dest)!);string n=e.Relative.StartsWith("TOSBOOT/",StringComparison.Ordinal)?"grubia32.efi":Path.GetFileName(dest);
            using(var input=p.Open(p.Kit+n))using(var output=new FileStream(dest,FileMode.CreateNew,FileAccess.Write,FileShare.None)){OperationCancel.Copy(input,output);output.Flush(true);}EfiCommit.VerifyFile(dest,e.Spec);
        }
        VerifyEntries(root,entries);
    }
    internal static void SelfTest(Action<bool,string> test){
        string tmp=Path.Combine(Path.GetTempPath(),"tabletos-replacement-test-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(tmp);
        try{
            string efi=Path.Combine(tmp,"EFI");Directory.CreateDirectory(Path.Combine(efi,"refind"));Directory.CreateDirectory(Path.Combine(efi,"TabletOS"));Directory.CreateDirectory(Path.Combine(efi,"TOSBOOT"));
            byte[] pe=new byte[512];pe[0]=77;pe[1]=90;BitConverter.GetBytes(64).CopyTo(pe,60);new byte[]{80,69,0,0,76,1}.CopyTo(pe,64);BitConverter.GetBytes((ushort)224).CopyTo(pe,84);BitConverter.GetBytes((ushort)0x10b).CopyTo(pe,88);BitConverter.GetBytes((ushort)10).CopyTo(pe,156);
            string Make(string root,string version){var kernel=Encoding.ASCII.GetBytes("kernel "+version);var initrd=Encoding.ASCII.GetBytes("initrd "+version);var loader=(byte[])pe.Clone();loader[^1]=(byte)version[0];var sha=Checks.Hash(Encoding.ASCII.GetBytes(Checks.Hash(kernel)+"\n"+Checks.Hash(initrd)+"\n"));string slot="552de311-18a7-45f8-a4c8-340898ac8995-"+version+"-"+sha[..12];string path=Path.Combine(root,"TabletOS",slot);Directory.CreateDirectory(path);Directory.CreateDirectory(Path.Combine(root,"TOSBOOT"));File.WriteAllBytes(Path.Combine(path,"vmlinuz"),kernel);File.WriteAllBytes(Path.Combine(path,"initrd.img"),initrd);File.WriteAllBytes(Path.Combine(path,"grubia32.efi"),loader);File.WriteAllText(Path.Combine(path,"loader.sha256"),Checks.Hash(loader)+"\n");File.WriteAllBytes(Path.Combine(root,"TOSBOOT",Checks.RepairLoaderName(slot)),loader);return slot;}
            string old=Make(efi,"old"),backup=Path.Combine(tmp,"backup");Directory.CreateDirectory(backup);string newRoot=Path.Combine(backup,"new");string current=Make(newRoot,"new");
            string conf=Path.Combine(efi,"refind","refind.conf");string original=Checks.RenderRepairRefind("scanfor internal,external\nmenuentry \"Ubuntu\" {\n  loader /EFI/ubuntu/grubia32.efi\n}\n",old,null);File.WriteAllText(conf,original);
            var raw=File.ReadAllBytes(conf);var p=Discover(efi,current,null,raw,"",_=>{})!;
            test(p!=null&&p.Slots.SequenceEqual(new[]{old})&&p.Old.Length==5,"verified old slot and its exact alias selected");
            test(Checks.ReadUtf8(p.Final).Contains("menuentry \"Ubuntu\"")&&!Refers(Checks.ReadUtf8(p.Final),old)&&Refers(Checks.ReadUtf8(p.Final),current),"replace removes only old managed entry and keeps Ubuntu");
            test(Discover(efi,current,null,raw,"loader "+Checks.RepairLoaderName(old),_=>{})==null,"external reference protects old kit and alias");
            test(Discover(efi,current,null,Encoding.UTF8.GetBytes(original.Replace("ostype Linux","ostype Windows")),"",_=>{})==null,"modified stanza preserved");
            string custom=Path.Combine(efi,"TOSBOOT","CUSTOM.EFI");File.Copy(At(efi,"TOSBOOT/"+Checks.RepairLoaderName(old)),custom);test(Discover(efi,current,null,raw,"",_=>{})==null,"unknown equivalent alias protects old kit");File.Delete(custom);
            var specs=EfiCommit.Names.ToDictionary(n=>n,n=>Spec(At(newRoot,"TabletOS/"+current+"/"+n)),StringComparer.Ordinal);var incoming=Incoming(current,specs);
            bool fail=false;try{Commit(efi,conf,p,incoming,backup,0,()=>1000,()=>{},()=>{},_=>{},()=>throw new IOException("injected failure after old files removed"));}catch(IOException){fail=true;}
            test(fail&&File.Exists(Path.Combine(backup,"rolled-back.txt"))&&EfiCommit.ReadConfig(conf).SequenceEqual(raw)&&Directory.Exists(Path.Combine(efi,"TabletOS",old))&&!Directory.Exists(Path.Combine(efi,"TabletOS",current)),"failure after deletion restores original files and config");
            string b3=Path.Combine(tmp,"backup3");Directory.CreateDirectory(b3);foreach(var e in incoming)CopyNew(At(newRoot,e.Relative),At(Path.Combine(b3,"new"),e.Relative),e.Spec);
            int remounts=0;fail=false;try{Commit(efi,conf,p,incoming,b3,0,()=>1000,()=>{},()=>{if(++remounts==1)throw new IOException("injected remount failure after new kit");},_=>{});}catch(IOException){fail=true;}
            test(fail&&File.Exists(Path.Combine(b3,"rolled-back.txt"))&&EfiCommit.ReadConfig(conf).SequenceEqual(raw)&&Directory.Exists(Path.Combine(efi,"TabletOS",old))&&!Directory.Exists(Path.Combine(efi,"TabletOS",current))&&!File.Exists(At(efi,"TOSBOOT/"+Checks.RepairLoaderName(current))),"failed final remount removes new kit and restores old files and config");
            string extra=Path.Combine(efi,"TabletOS",old,"custom.cfg");File.WriteAllText(extra,"custom");test(Discover(efi,current,null,raw,"",_=>{})==null&&File.Exists(extra),"unrecognized extra file protects old slot");File.Delete(extra);
            bool include=false;try{Discover(efi,current,null,Encoding.UTF8.GetBytes(original+"include custom.conf\n"),"",_=>{});}catch(InvalidDataException){include=true;}test(include,"external include blocks replacement");
            string b2=Path.Combine(tmp,"backup2");Directory.CreateDirectory(b2);foreach(var e in incoming)CopyNew(At(newRoot,e.Relative),At(Path.Combine(b2,"new"),e.Relative),e.Spec);
            Commit(efi,conf,p,incoming,b2,0,()=>1000,()=>{},()=>{},_=>{});
            test(File.Exists(Path.Combine(b2,"committed.txt"))&&!Directory.Exists(Path.Combine(efi,"TabletOS",old))&&Directory.Exists(Path.Combine(efi,"TabletOS",current))&&File.Exists(At(Path.Combine(b2,"old"),"TabletOS/"+old+"/vmlinuz")),"successful replacement keeps only current verified kit and Windows backup");
        }finally{Directory.Delete(tmp,true);}
    }
}
