using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using ZstdSharp;

namespace TabletOS;
record FileSpec(long Size, string Sha256);
record RawSpec(long Size, string Sha256, long RootOffset, long RootLength, string RootSha256);
record ImageBuild(string ImageVersion,string BaseVersion,string ShellVersion,long BuildNumber,long BuildAttempt,long RunId,string Commit);
record Manifest(int Schema, string Device, string SystemVersion, string RootUuid, string Slot, RawSpec Raw, Dictionary<string,FileSpec> Files,ImageBuild? Build=null);
static class Checks {
    public static void Require(bool ok,string message) { if(!ok) throw new InvalidDataException(message); }
    public static string Hash(Stream stream) {
        using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);var b=new byte[1024*1024];
        while(true){OperationCancel.Check();int n=stream.Read(b,0,b.Length);OperationCancel.Check();if(n==0)break;hash.AppendData(b,0,n);}
        return Convert.ToHexString(hash.GetHashAndReset()).ToLowerInvariant();
    }
    public static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
    public static bool IsHash(string? s)=>s!=null && Regex.IsMatch(s,"^[a-f0-9]{64}$");
    public static readonly JsonSerializerOptions Json=new(){PropertyNameCaseInsensitive=true};
    public static string ReadUtf8(byte[] bytes)=>new UTF8Encoding(false,true).GetString(bytes);
    public static string CompatLoaderName(string slot) {
        Require(Regex.IsMatch(slot,@"^[0-9a-f-]{36}-[A-Za-z0-9.+~_-]{1,100}$"),"Invalid boot slot");
        return Hash(Encoding.ASCII.GetBytes(slot))[..8].ToUpperInvariant()+".EFI";
    }
    public static string RenderCompatRefind(string old,string slot,Guid? espGuid) {
        var name=CompatLoaderName(slot);
        var original=RenderRefind(old,slot); // retain the existing boot slot and its legacy stanza
        var nl=original.Contains("\r\n")?"\r\n":"\n";
        var begin="# BEGIN TABLETOS-COMPAT "+slot;var end="# END TABLETOS-COMPAT "+slot;
        var lines=new List<string>{begin,$"menuentry \"TabletOS Miix (compat {name[..8]})\" {{"};
        if(espGuid is Guid guid&&guid!=Guid.Empty)lines.Add("    volume "+guid.ToString("D"));
        lines.AddRange(new[]{@"    loader \EFI\TOSBOOT\"+name,"    ostype Linux","}",end});
        var entry=string.Join(nl,lines)+nl;
        if(original.Contains(begin)||original.Contains(end)){
            Require(original.Contains(entry)&&Regex.Matches(original,Regex.Escape(begin)).Count==1&&Regex.Matches(original,Regex.Escape(end)).Count==1,"Conflicting existing TabletOS compatibility entry");return original;
        }
        return original+(original.EndsWith(nl)?"":nl)+nl+entry;
    }
    public static string RepairLoaderName(string slot) => "R"+CompatLoaderName(slot)[..7]+".EFI";
    static string ManagedBlock(string text,string begin,string end) {
        var b=Regex.Matches(text,@"(?m)^"+Regex.Escape(begin)+@"\r?$");
        var e=Regex.Matches(text,@"(?m)^"+Regex.Escape(end)+@"\r?$");
        if(b.Count==0&&e.Count==0)return "";
        Require(b.Count==1&&e.Count==1&&b[0].Index<e[0].Index,"Conflicting TabletOS markers. No EFI changes.");
        int last=e[0].Index+e[0].Length;
        if(last<text.Length&&text[last]=='\n')last++;
        return text[b[0].Index..last];
    }
    public static string RenderRepairRefind(string old,string slot,Guid? espGuid) {
        var name=RepairLoaderName(slot);
        Require(!old.Contains('\0'),"Invalid rEFInd config encoding");
        var nl=old.Contains("\r\n")?"\r\n":"\n";
        var legacyBegin="# BEGIN TABLETOS "+slot;var legacyEnd="# END TABLETOS "+slot;
        var compatBegin="# BEGIN TABLETOS-COMPAT "+slot;var compatEnd="# END TABLETOS-COMPAT "+slot;
        var repairBegin="# BEGIN TABLETOS-REPAIR "+slot;var repairEnd="# END TABLETOS-REPAIR "+slot;
        var legacy=ManagedBlock(old,legacyBegin,legacyEnd);
        var compat=ManagedBlock(old,compatBegin,compatEnd);
        var repair=ManagedBlock(old,repairBegin,repairEnd);
        string legacyExpected=ManagedBlock(RenderRefind("",slot),legacyBegin,legacyEnd).Replace("\n",nl);
        string compatExpected(Guid? g)=>ManagedBlock(RenderCompatRefind("",slot,g),compatBegin,compatEnd).Replace("\n",nl);
        Require(legacy.Length==0||legacy==legacyExpected,"Modified legacy TabletOS entry; no EFI changes.");
        Require(compat.Length==0||compat==compatExpected(espGuid)||compat==compatExpected(null),"Modified compatibility entry; no EFI changes.");
        var lines=new List<string>{repairBegin,$"menuentry \"TabletOS Miix (repair {name[..8]})\" {{"};
        if(espGuid is Guid guid&&guid!=Guid.Empty)lines.Add("    volume "+guid.ToString("D"));
        lines.AddRange(new[]{@"    loader \EFI\TOSBOOT\"+name,"    ostype Linux","}",repairEnd});
        string entry=string.Join(nl,lines)+nl;
        Require(repair.Length==0||repair==entry,"Modified repair entry; no EFI changes.");
        // Replace only managed exact stanzas for this slot; never touch other entries.
        if(legacy.Length>0)old=old.Replace(legacy,"",StringComparison.Ordinal);
        if(compat.Length>0)old=old.Replace(compat,"",StringComparison.Ordinal);
        if(repair.Length>0)return old;
        // Reuse the established scanfor normalization without leaving a legacy stanza.
        string normalized=RenderRefind(old,slot);
        string generated=ManagedBlock(normalized,legacyBegin,legacyEnd);
        Require(generated==legacyExpected,"Unexpected generated legacy entry");
        return normalized.Replace(generated,entry,StringComparison.Ordinal);
    }
    public static void VerifyIa32Loader(Stream loader) {
        // A PE/COFF EFI application, not simply an MZ file or arbitrary IA32 executable.
        // Read a bounded prefix, as rEFInd does. Reject truncated optional headers.
        var b=new byte[4096];int read=0;
        while(read<b.Length){int n=loader.Read(b,read,b.Length-read);if(n==0)break;read+=n;}
        Require(read>=512&&b[0]==77&&b[1]==90,"Truncated or invalid EFI loader");
        int off=BitConverter.ToInt32(b,60);
        Require(off>=64&&off<=read-94,"PE header outside readable EFI prefix");
        Require(b.AsSpan(off,6).SequenceEqual(new byte[]{80,69,0,0,76,1}),"Expected IA32 GRUB");
        int optional=off+24;int length=BitConverter.ToUInt16(b,off+20);
        Require(length>=70&&length<=read-optional&&BitConverter.ToUInt16(b,optional)==0x10b&&BitConverter.ToUInt16(b,optional+68)==10,"Expected PE32 EFI application subsystem");
    }
    public static void VerifyLoaderFile(string path,string expected) {
        using var s=File.OpenRead(path);Require(Hash(s)==expected,"Compatibility loader checksum mismatch: "+path);s.Position=0;VerifyIa32Loader(s);
    }
    public static string RenderRefind(string old,string slot) {
        Require(Regex.IsMatch(slot,@"^[0-9a-f-]{36}-[A-Za-z0-9.+~_-]{1,100}$"),"Invalid boot slot");
        Require(!old.Contains('\0'),"Invalid rEFInd config encoding");
        var nl=old.Contains("\r\n")?"\r\n":"\n";
        var begin="# BEGIN TABLETOS "+slot; var end="# END TABLETOS "+slot;
        var entry=string.Join(nl,new[]{begin,$"menuentry \"TabletOS {slot.Substring(Math.Max(0,slot.Length-45))}\" {{",$@"    loader \EFI\TabletOS\{slot}\grubia32.efi","    ostype Linux","}",end})+nl;
        if(old.Contains(begin)||old.Contains(end)) {Require(old.Contains(entry)&&Regex.Matches(old,Regex.Escape(begin)).Count==1&&Regex.Matches(old,Regex.Escape(end)).Count==1,"Conflicting existing TabletOS entry");return old;}
        var changed=Regex.Replace(old,@"(?im)^([ \t]*scanfor[ \t]+)([^\r\n]*)",m=>{
            var x=Regex.Match(m.Groups[2].Value,@"^([A-Za-z_, \t]+?)([ \t]*(?:#.*)?)$");Require(x.Success,"Unsupported scanfor; use Linux installer");
            if(Regex.Split(x.Groups[1].Value.ToLowerInvariant(),@"[,\s]+").Contains("manual"))return m.Value;
            return m.Groups[1].Value+x.Groups[1].Value.TrimEnd()+",manual"+x.Groups[2].Value;
        });
        return changed+(changed.EndsWith(nl)?"":nl)+nl+entry;
    }
}
sealed class Package : IDisposable {
    public const string Image="TabletOS-Miix300-v0.4-SD.img.zst", Artifact="TabletOS-Miix300-v0.4-SD-QEMU-TESTED";
    readonly FileStream file; readonly ZipArchive zip; readonly Dictionary<string,ZipArchiveEntry> entries;
    public Manifest M {get;}
    public string Description=>M.Build is ImageBuild build ? $"image {build.ImageVersion}, build #{build.BuildNumber}.{build.BuildAttempt}, shell {build.ShellVersion}" : "legacy image "+M.SystemVersion;
    public string Kit=>"internal-efi-kit/EFI/TabletOS/"+M.Slot+"/";
    public Package(string path) {
        file=new FileStream(path,FileMode.Open,FileAccess.Read,FileShare.Read); try {
            zip=new ZipArchive(file,ZipArchiveMode.Read,false); entries=new(StringComparer.OrdinalIgnoreCase);
            foreach(var e in zip.Entries) {Checks.Require(!e.FullName.Contains('\\')&&!e.FullName.StartsWith('/')&&!e.FullName.Split('/').Contains("..")&&entries.TryAdd(e.FullName,e),"Invalid or duplicate ZIP path");}
            var e0=Entry("WINDOWS-INSTALLER.json"); Checks.Require(e0.Length<=32768,"Invalid manifest size");
            using var s=e0.Open(); M=JsonSerializer.Deserialize<Manifest>(s,Checks.Json)??throw new InvalidDataException("Missing manifest");
            Checks.Require(M.Schema==1&&M.Device=="MIIX-300-10IBY"&&M.SystemVersion=="0.4.0"&&Guid.TryParseExact(M.RootUuid,"D",out _)&&Regex.IsMatch(M.Slot,"^"+Regex.Escape(M.RootUuid)+@"-[A-Za-z0-9.+~_-]{1,100}$"),"Wrong device/version/boot slot");
            Checks.Require(M.Raw.Size>=(1L<<30)&&M.Raw.Size<=(64L<<30)&&M.Raw.Size%512==0&&M.Raw.RootOffset==129L*1024*1024&&M.Raw.RootLength>=(1L<<30)&&M.Raw.RootLength%512==0&&M.Raw.RootLength<=M.Raw.Size-M.Raw.RootOffset-512&&Checks.IsHash(M.Raw.Sha256)&&Checks.IsHash(M.Raw.RootSha256),"Invalid raw image specification");
            string[] names=[Image,"root-uuid.txt","internal-efi-kit/slot.txt",Kit+"vmlinuz",Kit+"initrd.img",Kit+"grubia32.efi",Kit+"loader.sha256"];
            Checks.Require(M.Files.Count==names.Length&&names.All(n=>M.Files.ContainsKey(n)),"Manifest file list mismatch");
            foreach(var n in names){var v=M.Files[n];Checks.Require(v.Size>0&&v.Size==Entry(n).Length&&Checks.IsHash(v.Sha256),"Invalid file: "+n);if(n!=Image)Checks.Require(v.Size<=256L*1024*1024,"Oversized boot file");}
        } catch {file.Dispose();throw;}
    }
    ZipArchiveEntry Entry(string name)=>entries.TryGetValue(name,out var e)?e:throw new InvalidDataException("Missing "+name+". Use the new v0.5-compatible system build.");
    public Stream Open(string name)=>Entry(name).Open();
    public Stream Raw()=>new DecompressionStream(Open(Image));
    public byte[] ReadSmall(string n,int max=4096) {Checks.Require(Entry(n).Length<=max,"Oversized metadata");using var s=Open(n);using var m=new MemoryStream();s.CopyTo(m);return m.ToArray();}
    public void ValidateBootKit(Action<string> log) {
        foreach(var (n,v) in M.Files){if(n==Image)continue;log("SHA256: "+n);using var s=Open(n);Checks.Require(Checks.Hash(s)==v.Sha256,"Checksum mismatch: "+n);}
        Checks.Require(Checks.ReadUtf8(ReadSmall("root-uuid.txt")).Trim()==M.RootUuid&&Checks.ReadUtf8(ReadSmall("internal-efi-kit/slot.txt")).Trim()==M.Slot,"UUID/slot mismatch");
        Checks.Require(Checks.ReadUtf8(ReadSmall(Kit+"loader.sha256")).Trim()==M.Files[Kit+"grubia32.efi"].Sha256,"Bootloader checksum mismatch");
        var slotHash=Checks.Hash(Encoding.ASCII.GetBytes(M.Files[Kit+"vmlinuz"].Sha256+"\n"+M.Files[Kit+"initrd.img"].Sha256+"\n"));Checks.Require(M.Slot.EndsWith("-"+slotHash[..12],StringComparison.Ordinal),"Slot checksum mismatch");
        using(var loader=Open(Kit+"grubia32.efi")){Checks.VerifyIa32Loader(loader);}
    }
    public void Validate(Action<string> log) {
        ValidateBootKit(log);
        log("SHA256: "+Image);using(var packed=Open(Image))Checks.Require(Checks.Hash(packed)==M.Files[Image].Sha256,"Compressed image checksum mismatch");
        CopyRawTo(null,log,"Optional full verification");
    }
    // One streaming pass: decode, hash, check the root partition and optionally write the same bytes.
    // A corrupted source may leave an incomplete SD; no success or EFI installation is implied.
    public void CopyRawTo(Action<byte[],int>? sink,Action<string> log,string name) {
        using var raw=Raw();CopyVerifiedRaw(raw,M.Raw,M.RootUuid,sink,log,name);
    }
    internal static void CopyVerifiedRaw(Stream raw,RawSpec spec,string rootUuid,Action<byte[],int>? sink,Action<string> log,string name){
        using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);using var rootHash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);var buf=new byte[1024*1024];long pos=0;int last=-1;var sb=new byte[1024];var gpt=new byte[1536];long sbStart=spec.RootOffset+1024;
        while(pos<spec.Size){OperationCancel.Check();int k=(int)Math.Min(buf.Length,spec.Size-pos);raw.ReadExactly(buf.AsSpan(0,k));hash.AppendData(buf,0,k);if(pos==0){Checks.Require(k>=gpt.Length,"Image too short for GPT");Buffer.BlockCopy(buf,0,gpt,0,gpt.Length);}long ra=Math.Max(pos,spec.RootOffset),rb=Math.Min(pos+k,spec.RootOffset+spec.RootLength);if(rb>ra)rootHash.AppendData(buf,(int)(ra-pos),(int)(rb-ra));long a=Math.Max(pos,sbStart),b=Math.Min(pos+k,sbStart+sb.Length);if(b>a)Buffer.BlockCopy(buf,(int)(a-pos),sb,(int)(a-sbStart),(int)(b-a));OperationCancel.Check();sink?.Invoke(buf,k);pos+=k;int pct=(int)(pos*100/spec.Size);if(pct/5!=last){last=pct/5;log($"{name}: {pct}%");}}
        OperationCancel.Check();Checks.Require(raw.ReadByte()==-1&&Convert.ToHexString(hash.GetHashAndReset()).ToLowerInvariant()==spec.Sha256,"Invalid decompressed size/hash");Checks.Require(Convert.ToHexString(rootHash.GetHashAndReset()).ToLowerInvariant()==spec.RootSha256,"Raw root checksum mismatch");
        Checks.Require(Encoding.ASCII.GetString(gpt,512,8)=="EFI PART"&&BitConverter.ToUInt64(gpt,544)==(ulong)(spec.Size/512-1)&&BitConverter.ToUInt64(gpt,584)==2&&BitConverter.ToUInt32(gpt,596)==128,"Invalid GPT header");
        var rt=new Guid(gpt.AsSpan(1152,16));var begin=BitConverter.ToUInt64(gpt,1184);var end=BitConverter.ToUInt64(gpt,1192);Checks.Require(rt==Guid.Parse("0fc63daf-8483-4772-8e79-3d69d8477de4")&&begin==(ulong)(spec.RootOffset/512)&&end>=begin&&end-begin+1==(ulong)(spec.RootLength/512),"Invalid GPT root partition");
        var uuidHex=rootUuid.Replace("-","");Checks.Require(sb[56]==0x53&&sb[57]==0xef&&Convert.ToHexString(sb.AsSpan(104,16)).Equals(uuidHex,StringComparison.OrdinalIgnoreCase),"EXT4 UUID mismatch");log("Image stream SHA256, GPT and EXT4 UUID verified: "+rootUuid);
    }
    static void Skip(Stream s,int count){var b=new byte[4096];while(count>0){OperationCancel.Check();int k=Math.Min(count,b.Length);s.ReadExactly(b.AsSpan(0,k));count-=k;}}
    public void Dispose(){zip.Dispose();file.Dispose();}
}
// Public releases are downloaded without authentication; the index binds all chunks.
record ReleasePart(string Name,long Size,string Sha256);
record ReleaseIndex(int Schema,string Device,string SystemVersion,long Size,string Sha256,ReleasePart[] Parts,ImageBuild? Build=null);
record MiixAsset(string Name,long Size,string? Digest);
record MiixRelease(string Tag,(Version Version,long Run,long Attempt) Key,bool Performance,DateTimeOffset Published,bool Prerelease,long Size,Dictionary<string,MiixAsset> Assets){
    public bool Forky=>Tag.StartsWith("miix-forky-v",StringComparison.Ordinal);
    public string Channel=>Forky?"Forky (experimental)":Performance?"Performance / Aurora":"Classic";
    public string Summary=>$"v{Key.Version} | {Channel} | {Published:yyyy-MM-dd} UTC | {Size/1073741824.0:F2} GiB"+(Prerelease?" | preview":"");
    public override string ToString()=>$"v{Key.Version} | {Channel} | run {Key.Run}.{Key.Attempt} | {Published:yyyy-MM-dd} | {Size/1073741824.0:F2} GiB"+(Prerelease?" | preview":"");
}
static class GitHub {
    const string Api="https://api.github.com/repos/rocky57/TabletOS/releases";
    const string Prefix="https://github.com/rocky57/TabletOS/releases/download/";
    const string IndexName="TabletOS-Miix-download.json";
    internal static void ValidateIndex(ReleaseIndex index){
        Checks.Require(index.Schema==1&&index.Device=="MIIX-300-10IBY"&&index.SystemVersion=="0.4.0"&&index.Size>0&&index.Size<=64L*1024*1024*1024&&Checks.IsHash(index.Sha256)&&index.Parts!=null&&index.Parts.Length is >=1 and <=64,"Invalid release index");
        long total=0;for(int i=0;i<index.Parts!.Length;i++){
            var p=index.Parts[i];Checks.Require(p.Name==$"TabletOS-Miix.zip.part{i+1:D3}"&&p.Size>0&&p.Size<=1024L*1024*1024&&Checks.IsHash(p.Sha256),"Invalid release part");total=checked(total+p.Size);
        }Checks.Require(total==index.Size,"Release size mismatch");
    }
    internal static (Version Version,long Run,long Attempt)? MiixReleaseKey(string? tag){
        if(tag==null)return null;
        var m=Regex.Match(tag,@"^miix(?:-performance|-forky)?-v([0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6})-([0-9]{1,19})-([0-9]{1,19})$");
        if(!m.Success||!Version.TryParse(m.Groups[1].Value,out var v)||v==null||v.CompareTo(new Version(0,4,0))<0||!long.TryParse(m.Groups[2].Value,out var run)||run<=0||!long.TryParse(m.Groups[3].Value,out var attempt)||attempt<=0)return null;
        return (v,run,attempt);
    }
    internal static List<MiixRelease> ParseReleases(JsonElement list){
        var result=new List<MiixRelease>();
        foreach(var r in list.EnumerateArray()){
            OperationCancel.Check();
            try{
                string? tag=r.GetProperty("tag_name").GetString();var key=MiixReleaseKey(tag);
                if(!key.HasValue||r.GetProperty("draft").GetBoolean()||!r.GetProperty("published_at").TryGetDateTimeOffset(out var published))continue;
                var assets=new Dictionary<string,MiixAsset>(StringComparer.Ordinal);
                bool invalid=false;
                foreach(var a in r.GetProperty("assets").EnumerateArray()){
                    string? name=a.GetProperty("name").GetString();
                    if(name==null||!(name==IndexName||name.StartsWith("TabletOS-Miix.zip.part",StringComparison.Ordinal)))continue;
                    if(a.GetProperty("state").GetString()!="uploaded"||a.GetProperty("browser_download_url").GetString()!=Prefix+tag+"/"+name||!a.GetProperty("size").TryGetInt64(out long size)||size<=0||size>(name==IndexName?32768:1024L*1024*1024)){invalid=true;break;}
                    string? digest=null;
                    if(a.TryGetProperty("digest",out var d)&&d.ValueKind!=JsonValueKind.Null){string? v=d.GetString();if(v==null||!v.StartsWith("sha256:",StringComparison.Ordinal)||!Checks.IsHash(v[7..])){invalid=true;break;}digest=v[7..];}
                    if(!assets.TryAdd(name,new MiixAsset(name,size,digest))){invalid=true;break;}
                }
                int count=assets.Count-1;
                if(invalid||!assets.ContainsKey(IndexName)||count<1||count>64||!Enumerable.Range(1,count).All(i=>assets.ContainsKey($"TabletOS-Miix.zip.part{i:D3}")))continue;
                long total=assets.Values.Where(a=>a.Name!=IndexName).Sum(a=>a.Size);
                result.Add(new MiixRelease(tag!,key.Value,tag!.StartsWith("miix-performance-v",StringComparison.Ordinal),published,r.GetProperty("prerelease").GetBoolean(),total,assets));
            }catch(Exception e) when(e is KeyNotFoundException or InvalidOperationException or FormatException or OverflowException){/* Ignore malformed release metadata, never download it. */}
        }
        return result;
    }
    internal static List<MiixRelease> ForChannel(IEnumerable<MiixRelease> releases,int channel){
        Checks.Require(channel is >=0 and <=3,"Unknown Miix channel");
        return releases.Where(r=>channel==2||(channel==3?r.Forky:!r.Forky&&r.Performance==(channel==0))).OrderByDescending(r=>r.Key).ThenByDescending(r=>r.Published).ThenByDescending(r=>r.Tag,StringComparer.Ordinal).ToList();
    }
    public static async Task<List<MiixRelease>> Find(HttpClient client){
        var all=new List<MiixRelease>();
        for(int page=1;page<=10;page++){
            using var response=await client.GetAsync(Api+$"?per_page=100&page={page}",OperationCancel.Token);
            if(!response.IsSuccessStatusCode)throw new IOException($"Public GitHub Releases HTTP {(int)response.StatusCode}; try later or select a local ZIP.");
            using var list=JsonDocument.Parse(await response.Content.ReadAsStringAsync(OperationCancel.Token));
            all.AddRange(ParseReleases(list.RootElement));
            if(list.RootElement.GetArrayLength()<100)return ForChannel(all.GroupBy(r=>r.Tag,StringComparer.Ordinal).Where(g=>g.Count()==1).Select(g=>g.First()),2);
        }
        throw new IOException("Release catalogue exceeds the scan limit; latest version could not be established. Use a local ZIP or the public Releases page.");
    }
    internal static void ValidateReleaseIdentity(MiixRelease release,ReleaseIndex index){
        ValidateIndex(index);
        Checks.Require(release.Assets.Count==index.Parts.Length+1&&release.Size==index.Size,"Release has missing, extra or incorrectly sized ZIP parts");
        foreach(var p in index.Parts){Checks.Require(release.Assets.TryGetValue(p.Name,out var a)&&a.Size==p.Size&&(a.Digest==null||a.Digest==p.Sha256),"Published part differs from index: "+p.Name);}
        if(index.Build is ImageBuild build){
            Checks.Require(build.ImageVersion==release.Key.Version.ToString()&&build.BaseVersion=="0.4.0"&&build.RunId==release.Key.Run&&build.BuildAttempt==release.Key.Attempt&&build.BuildNumber>0&&Regex.IsMatch(build.Commit??"",@"^[a-f0-9]{40}$")&&Version.TryParse(build.ShellVersion,out _),"Release tag/build identity mismatch");
        }else Checks.Require(!release.Performance&&!release.Forky,"Performance or Forky release is missing build identity");
    }
    public static async Task<ReleaseIndex> ReadIndex(HttpClient client,MiixRelease release){
        using var idx=await client.GetAsync(Prefix+release.Tag+"/"+IndexName,HttpCompletionOption.ResponseHeadersRead,OperationCancel.Token);idx.EnsureSuccessStatusCode();
        using var stream=await idx.Content.ReadAsStreamAsync(OperationCancel.Token);using var ms=new MemoryStream();var buf=new byte[4096];int n;
        var meta=release.Assets[IndexName];
        while((n=await OperationCancel.ReadHttp(stream,buf.AsMemory()))>0){Checks.Require(ms.Length+n<=32768&&ms.Length+n<=meta.Size,"Release index too large");ms.Write(buf,0,n);}
        var bytes=ms.ToArray();Checks.Require(bytes.LongLength==meta.Size&&(meta.Digest==null||Checks.Hash(bytes)==meta.Digest),"Release index size/digest mismatch");
        var index=JsonSerializer.Deserialize<ReleaseIndex>(bytes,Checks.Json)??throw new InvalidDataException("Invalid release index");ValidateReleaseIdentity(release,index);return index;
    }
    internal static ReleaseIndex ReadLocalIndex(string indexPath){
        var info=new FileInfo(indexPath);Checks.Require(info.Exists&&info.Length>0&&info.Length<=32768,"Invalid local download index size");
        var index=JsonSerializer.Deserialize<ReleaseIndex>(File.ReadAllBytes(indexPath),Checks.Json)??throw new InvalidDataException("Invalid local index");ValidateIndex(index);return index;
    }
    internal static string IndexForPart(string partPath){
        Checks.Require(Regex.IsMatch(Path.GetFileName(partPath),@"^TabletOS-Miix[.]zip[.]part[0-9]{3}$"),"Unknown ZIP part name");
        return Path.Combine(Path.GetDirectoryName(Path.GetFullPath(partPath))!,IndexName);
    }
    internal static string MergeLocal(string indexPath,string dest,Action<string> log){
        var index=ReadLocalIndex(indexPath);string directory=Path.GetDirectoryName(Path.GetFullPath(indexPath))!;
        dest=Path.GetFullPath(dest);
        void VerifyZip(string path){
            using(var f=File.OpenRead(path)){Checks.Require(f.Length==index.Size&&Checks.Hash(f)==index.Sha256,"Existing ZIP differs from download index");}
            using var package=new Package(path);Checks.Require(Equals(package.M.Build,index.Build),"Local index/image build identity mismatch");log("Verified package: "+package.Description);
        }
        if(File.Exists(dest)){VerifyZip(dest);return dest;}
        var buf=new byte[1024*1024];string tmp=dest+".partial-"+Guid.NewGuid().ToString("N");
        try{
            using(var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None))using(var full=IncrementalHash.CreateHash(HashAlgorithmName.SHA256)){
                long total=0;
                foreach(var part in index.Parts){
                    OperationCancel.Check();using var input=File.OpenRead(Path.Combine(directory,part.Name));
                    Checks.Require(input.Length==part.Size,"Wrong part size: "+part.Name);
                    using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);long size=0;int n;
                    while((n=input.Read(buf,0,buf.Length))>0){OperationCancel.Check();size+=n;Checks.Require(size<=part.Size,"Part exceeds declared size");output.Write(buf,0,n);hash.AppendData(buf,0,n);full.AppendData(buf,0,n);total+=n;}
                    Checks.Require(size==part.Size&&Convert.ToHexString(hash.GetHashAndReset()).ToLowerInvariant()==part.Sha256,"Part checksum mismatch: "+part.Name);log("Verified part: "+part.Name);
                }
                Checks.Require(total==index.Size&&Convert.ToHexString(full.GetHashAndReset()).ToLowerInvariant()==index.Sha256,"Combined ZIP checksum mismatch");output.Flush(true);
            }
            using(var package=new Package(tmp)){Checks.Require(Equals(package.M.Build,index.Build),"Local index/image build identity mismatch");log("Verified package: "+package.Description);}
            OperationCancel.Check();File.Move(tmp,dest);return dest;
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
    public static async Task Download(HttpClient client,MiixRelease release,ReleaseIndex index,string dest,Action<string> log){
        ValidateReleaseIdentity(release,index);
        Checks.Require(!File.Exists(dest),"Select a new filename; existing archives are never overwritten");
        string baseUrl=Prefix+release.Tag+"/";log("Public release: "+release.Tag);
        var buf=new byte[1024*1024];int n;
        string tmp=dest+".partial-"+Guid.NewGuid().ToString("N");
        try{
            using(var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None))using(var full=IncrementalHash.CreateHash(HashAlgorithmName.SHA256)){
                long total=0;foreach(var part in index.Parts){
                    using var response=await client.GetAsync(baseUrl+part.Name,HttpCompletionOption.ResponseHeadersRead,OperationCancel.Token);response.EnsureSuccessStatusCode();using var input=await response.Content.ReadAsStreamAsync(OperationCancel.Token);using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);long size=0;int last=-1;
                    while((n=await OperationCancel.ReadHttp(input,buf))>0){size+=n;Checks.Require(size<=part.Size,"Release part exceeds expected size");await output.WriteAsync(buf.AsMemory(0,n),OperationCancel.Token);hash.AppendData(buf,0,n);full.AppendData(buf,0,n);total+=n;int pct=(int)(100*total/index.Size);if(pct/5!=last){last=pct/5;log($"Download {pct}% ({part.Name})");}}
                    Checks.Require(size==part.Size&&Convert.ToHexString(hash.GetHashAndReset()).ToLowerInvariant()==part.Sha256,"Release part checksum mismatch: "+part.Name);
                }
                Checks.Require(total==index.Size&&Convert.ToHexString(full.GetHashAndReset()).ToLowerInvariant()==index.Sha256,"Release ZIP checksum mismatch");output.Flush(true);
            }
            // The release chunks and assembled ZIP were hashed during download. Only parse metadata here.
            // Full decompression is done once during writing/export (or manually via Verify package).
            using(var package=new Package(tmp)){
                Checks.Require(Equals(package.M.Build,index.Build),"Release/image build identity mismatch");
                log("Release manifest: "+package.Description+" / "+package.M.RootUuid);
            }
            OperationCancel.Check();File.Move(tmp,dest);log("Downloaded and verified: "+dest);
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
}
