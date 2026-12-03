using System.IO.Compression;
using System.Net.Http.Headers;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using ZstdSharp;

namespace TabletOS;
record FileSpec(long Size, string Sha256);
record RawSpec(long Size, string Sha256, long RootOffset, long RootLength, string RootSha256);
record Manifest(int Schema, string Device, string SystemVersion, string RootUuid, string Slot, RawSpec Raw, Dictionary<string,FileSpec> Files);
static class Checks {
    public static void Require(bool ok,string message) { if(!ok) throw new InvalidDataException(message); }
    public static string Hash(Stream stream) => Convert.ToHexString(SHA256.HashData(stream)).ToLowerInvariant();
    public static string Hash(byte[] bytes) => Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
    public static bool IsHash(string? s)=>s!=null && Regex.IsMatch(s,"^[a-f0-9]{64}$");
    public static readonly JsonSerializerOptions Json=new(){PropertyNameCaseInsensitive=true};
    public static string ReadUtf8(byte[] bytes)=>new UTF8Encoding(false,true).GetString(bytes);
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
    public void Validate(Action<string> log) {
        foreach(var (n,v) in M.Files){log("SHA256: "+n);using var s=Open(n);Checks.Require(Checks.Hash(s)==v.Sha256,"Checksum mismatch: "+n);}
        Checks.Require(Checks.ReadUtf8(ReadSmall("root-uuid.txt")).Trim()==M.RootUuid&&Checks.ReadUtf8(ReadSmall("internal-efi-kit/slot.txt")).Trim()==M.Slot,"UUID/slot mismatch");
        Checks.Require(Checks.ReadUtf8(ReadSmall(Kit+"loader.sha256")).Trim()==M.Files[Kit+"grubia32.efi"].Sha256,"Bootloader checksum mismatch");
        var slotHash=Checks.Hash(Encoding.ASCII.GetBytes(M.Files[Kit+"vmlinuz"].Sha256+"\n"+M.Files[Kit+"initrd.img"].Sha256+"\n"));Checks.Require(M.Slot.EndsWith("-"+slotHash[..12],StringComparison.Ordinal),"Slot checksum mismatch");
        using(var loader=Open(Kit+"grubia32.efi")){var b=new byte[64];loader.ReadExactly(b);int off=BitConverter.ToInt32(b,60);Checks.Require(b[0]==77&&b[1]==90&&off>=64&&off<1024*1024,"Invalid PE header"); Skip(loader,off-64);var pe=new byte[6];loader.ReadExactly(pe);Checks.Require(pe.SequenceEqual(new byte[]{80,69,0,0,76,1}),"Expected IA32 GRUB");}
        // Bounded streaming decompression before a destructive action. Confirm ext4 UUID from real image bytes.
        log("Checking decompressed image and EXT4 UUID...");using var raw=Raw();using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);using var rootHash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);var buf=new byte[1024*1024];long pos=0;var sb=new byte[1024];var gpt=new byte[1536];long sbStart=M.Raw.RootOffset+1024;
        while(pos<M.Raw.Size){int k=(int)Math.Min(buf.Length,M.Raw.Size-pos);raw.ReadExactly(buf.AsSpan(0,k));hash.AppendData(buf,0,k);if(pos==0)Buffer.BlockCopy(buf,0,gpt,0,gpt.Length);long ra=Math.Max(pos,M.Raw.RootOffset),rb=Math.Min(pos+k,M.Raw.RootOffset+M.Raw.RootLength);if(rb>ra)rootHash.AppendData(buf,(int)(ra-pos),(int)(rb-ra));long a=Math.Max(pos,sbStart),b=Math.Min(pos+k,sbStart+sb.Length);if(b>a)Buffer.BlockCopy(buf,(int)(a-pos),sb,(int)(a-sbStart),(int)(b-a));pos+=k;}
        Checks.Require(raw.ReadByte()==-1&&Convert.ToHexString(hash.GetHashAndReset()).ToLowerInvariant()==M.Raw.Sha256,"Invalid decompressed size/hash");Checks.Require(Convert.ToHexString(rootHash.GetHashAndReset()).ToLowerInvariant()==M.Raw.RootSha256,"Raw root checksum mismatch");
        Checks.Require(Encoding.ASCII.GetString(gpt,512,8)=="EFI PART"&&BitConverter.ToUInt64(gpt,544)==(ulong)(M.Raw.Size/512-1)&&BitConverter.ToUInt64(gpt,584)==2&&BitConverter.ToUInt32(gpt,596)==128,"Invalid GPT header");
        var rt=new Guid(gpt.AsSpan(1152,16));var begin=BitConverter.ToUInt64(gpt,1184);var end=BitConverter.ToUInt64(gpt,1192);Checks.Require(rt==Guid.Parse("0fc63daf-8483-4772-8e79-3d69d8477de4")&&begin==(ulong)(M.Raw.RootOffset/512)&&end>=begin&&end-begin+1==(ulong)(M.Raw.RootLength/512),"Invalid GPT root partition");
        var uuidHex=M.RootUuid.Replace("-","");Checks.Require(sb[56]==0x53&&sb[57]==0xef&&Convert.ToHexString(sb.AsSpan(104,16)).Equals(uuidHex,StringComparison.OrdinalIgnoreCase),"EXT4 UUID mismatch");log("Package verified: "+M.RootUuid);
    }
    static void Skip(Stream s,int count){var b=new byte[4096];while(count>0){int k=Math.Min(count,b.Length);s.ReadExactly(b.AsSpan(0,k));count-=k;}}
    public void Dispose(){zip.Dispose();file.Dispose();}
}
static class GitHub {
    const string Api="https://api.github.com/repos/rocky57/TabletOS/";
    public static async Task Download(string dest,string token,Action<string> log){
        using var handler=new HttpClientHandler{AllowAutoRedirect=false};using var client=new HttpClient(handler){Timeout=TimeSpan.FromHours(2)};client.DefaultRequestHeaders.UserAgent.ParseAdd("TabletOS-Installer/0.5");
        async Task<HttpResponseMessage> Send(string url){using var req=new HttpRequestMessage(HttpMethod.Get,url);req.Headers.Accept.ParseAdd("application/vnd.github+json");req.Headers.Add("X-GitHub-Api-Version","2022-11-28");if(token.Length>0)req.Headers.Authorization=new AuthenticationHeaderValue("Bearer",token);return await client.SendAsync(req,HttpCompletionOption.ResponseHeadersRead);}
        async Task<JsonDocument> Json(string suffix){using var r=await Send(Api+suffix);if(!r.IsSuccessStatusCode)throw new IOException($"GitHub HTTP {(int)r.StatusCode}; check Actions: read token or use local ZIP.");return JsonDocument.Parse(await r.Content.ReadAsStringAsync());}
        using var runs=await Json("actions/workflows/build-system.yml/runs?branch=main&status=success&per_page=20");long id=0;string? digest=null;long runId=0;
        foreach(var run in runs.RootElement.GetProperty("workflow_runs").EnumerateArray()){
            var rid=run.GetProperty("id").GetInt64();using var ar=await Json($"actions/runs/{rid}/artifacts?per_page=100");
            foreach(var a in ar.RootElement.GetProperty("artifacts").EnumerateArray())if(a.GetProperty("name").GetString()==Package.Artifact&&!a.GetProperty("expired").GetBoolean()){id=a.GetProperty("id").GetInt64();runId=rid;digest=a.TryGetProperty("digest",out var d)?d.GetString():null;break;}if(id!=0)break;
        }
        Checks.Require(id!=0,"No successful, non-expired Miix build. Run build-system.yml first.");log($"GitHub run {runId}, artifact {id}");
        using var response=await Send(Api+$"actions/artifacts/{id}/zip");var loc=response.Headers.Location;Checks.Require((int)response.StatusCode==302&&loc!=null&&loc.IsAbsoluteUri&&loc.Scheme=="https","Download requires Actions: read token or local ZIP");
        // Signed storage redirect: no GitHub credentials forwarded.
        using var storage=new HttpClient{Timeout=TimeSpan.FromHours(2)};using var payload=await storage.GetAsync(loc!,HttpCompletionOption.ResponseHeadersRead);payload.EnsureSuccessStatusCode();
        string tmp=dest+".partial-"+Guid.NewGuid().ToString("N");try{using(var input=await payload.Content.ReadAsStreamAsync())using(var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){await input.CopyToAsync(output);output.Flush(true);}
            if(!string.IsNullOrEmpty(digest)){Checks.Require(digest.StartsWith("sha256:",StringComparison.Ordinal)&&Checks.IsHash(digest[7..]),"Unknown artifact digest");using var f=File.OpenRead(tmp);Checks.Require(Checks.Hash(f)==digest[7..],"GitHub archive digest mismatch");}
            else log("GitHub API did not return archive digest; package checks still required.");File.Move(tmp,dest);log("Downloaded: "+dest);
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }
}
