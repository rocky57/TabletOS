using System.Net.Http;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace TabletOS;

record InstallerAsset(string Name,long Size,string? Digest);
record InstallerUpdate(string Tag,(Version Version,long Run,long Attempt) Key,string Arch,InstallerAsset Exe,InstallerAsset Sums);

// Read-only public release channel. Never replaces or launches an EXE automatically.
static class InstallerUpdates {
    const string Api="https://api.github.com/repos/rocky57/TabletOS/releases";
    const string Prefix="https://github.com/rocky57/TabletOS/releases/download/";
    const long MaxExe=512L*1024*1024;
    internal static Version CurrentVersion {
        get {var v=typeof(Program).Assembly.GetName().Version??throw new InvalidOperationException("Installer assembly has no version");return new Version(v.Major,v.Minor,Math.Max(0,v.Build));}
    }
    public static HttpClient CreateClient(){var client=new HttpClient{Timeout=TimeSpan.FromSeconds(60)};client.DefaultRequestHeaders.UserAgent.ParseAdd("TabletOS-Installer/"+CurrentVersion);client.DefaultRequestHeaders.Accept.ParseAdd("application/vnd.github+json");return client;}
    internal static (Version Version,long Run,long Attempt)? ReleaseKey(string? tag){
        if(tag==null)return null;
        var m=Regex.Match(tag,@"^installer-v([0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6})-([0-9]{1,19})-([0-9]{1,19})$");
        if(!m.Success||!Version.TryParse(m.Groups[1].Value,out var v)||v==null||!long.TryParse(m.Groups[2].Value,out var run)||run<=0||!long.TryParse(m.Groups[3].Value,out var attempt)||attempt<=0)return null;
        return (v,run,attempt);
    }
    static InstallerAsset? Asset(JsonElement assets,string name,string tag,long max){
        var matches=assets.EnumerateArray().Where(a=>a.GetProperty("name").GetString()==name).ToArray();if(matches.Length!=1)return null;
        var a=matches[0];if(a.GetProperty("state").GetString()!="uploaded"||a.GetProperty("browser_download_url").GetString()!=Prefix+tag+"/"+name||!a.GetProperty("size").TryGetInt64(out long size)||size<=0||size>max)return null;
        string? digest=null;
        if(a.TryGetProperty("digest",out var d)&&d.ValueKind!=JsonValueKind.Null){string? text=d.GetString();if(text!=null){if(!text.StartsWith("sha256:",StringComparison.Ordinal)||!Checks.IsHash(text[7..]))return null;digest=text[7..];}}
        return new InstallerAsset(name,size,digest);
    }
    internal static InstallerUpdate? Select(JsonElement list,Version current,string arch){
        Checks.Require(arch is "x86" or "x64","Unsupported installer update architecture");
        InstallerUpdate? best=null;
        foreach(var r in list.EnumerateArray()){
            string? tag=r.GetProperty("tag_name").GetString();var key=ReleaseKey(tag);
            if(!key.HasValue||key.Value.Version.CompareTo(current)<=0||r.GetProperty("draft").GetBoolean())continue;
            var assets=r.GetProperty("assets");string name=$"TabletOS-Installer-v{key.Value.Version}-win-{arch}.exe";
            var exe=Asset(assets,name,tag!,MaxExe);var sums=Asset(assets,"SHA256SUMS",tag!,65536);
            if(exe==null||sums==null)continue;
            if(best==null||key.Value.CompareTo(best.Key)>0)best=new InstallerUpdate(tag!,key.Value,arch,exe,sums);
        }
        return best;
    }
    public static async Task<InstallerUpdate?> Find(HttpClient client,Version current,string arch){
        InstallerUpdate? best=null;
        for(int page=1;page<=10;page++){
            using var response=await client.GetAsync(Api+$"?per_page=100&page={page}",OperationCancel.Token);
            if(!response.IsSuccessStatusCode)throw new IOException($"Public GitHub Releases HTTP {(int)response.StatusCode}; use the Releases page or try again later.");
            using var list=JsonDocument.Parse(await response.Content.ReadAsStringAsync(OperationCancel.Token));var candidate=Select(list.RootElement,current,arch);
            if(candidate!=null&&(best==null||candidate.Key.CompareTo(best.Key)>0))best=candidate;
            if(list.RootElement.GetArrayLength()<100)break;
        }
        return best;
    }
    internal static string ExpectedHash(string sums,string filename,string? digest){
        string? result=null;
        foreach(string line in sums.Split('\n')){
            if(string.IsNullOrWhiteSpace(line))continue;
            var m=Regex.Match(line.TrimEnd('\r'),@"^([a-fA-F0-9]{64})[ \t]+\*?([^\r\n]+)$");
            Checks.Require(m.Success,"Invalid installer SHA256SUMS format");
            if(m.Groups[2].Value==filename){Checks.Require(result==null,"Duplicate installer checksum");result=m.Groups[1].Value.ToLowerInvariant();}
        }
        Checks.Require(result!=null&&Checks.IsHash(result),"Installer checksum missing");
        Checks.Require(digest==null||result==digest,"Installer release digest differs from SHA256SUMS");return result!;
    }
    internal static void VerifyPe(Stream s,string arch){
        Checks.Require(arch is "x86" or "x64","Unknown EXE architecture");var b=new byte[64];s.ReadExactly(b);
        int offset=BitConverter.ToInt32(b,60);Checks.Require(b[0]==77&&b[1]==90&&offset>=64&&offset<=s.Length-26&&offset<1024*1024,"Invalid installer executable header");
        s.Position=offset;var pe=new byte[26];s.ReadExactly(pe);
        ushort machine=BitConverter.ToUInt16(pe,4),magic=BitConverter.ToUInt16(pe,24);
        Checks.Require(pe[0]==80&&pe[1]==69&&pe[2]==0&&pe[3]==0&&machine==(arch=="x86"?0x014c:0x8664)&&magic==(arch=="x86"?0x10b:0x20b),"Installer PE architecture mismatch");
    }
    static async Task<byte[]> ReadSums(HttpClient client,InstallerUpdate update){
        using var response=await client.GetAsync(Prefix+update.Tag+"/"+update.Sums.Name,HttpCompletionOption.ResponseHeadersRead,OperationCancel.Token);response.EnsureSuccessStatusCode();
        using var stream=await response.Content.ReadAsStreamAsync(OperationCancel.Token);using var mem=new MemoryStream();var b=new byte[4096];int n;
        while((n=await OperationCancel.ReadHttp(stream,b.AsMemory()))>0){Checks.Require(mem.Length+n<=update.Sums.Size,"Checksum asset exceeds expected size");mem.Write(b,0,n);}
        var bytes=mem.ToArray();Checks.Require(bytes.LongLength==update.Sums.Size,"Truncated checksum asset");Checks.Require(update.Sums.Digest==null||Checks.Hash(bytes)==update.Sums.Digest,"Checksum asset digest mismatch");return bytes;
    }
    public static async Task Download(HttpClient client,InstallerUpdate update,string dest,Action<string> log){
        Checks.Require(update.Key.Version.CompareTo(CurrentVersion)>0,"Refusing same or older installer version");
        Checks.Require(!File.Exists(dest)&&string.Equals(Path.GetExtension(dest),".exe",StringComparison.OrdinalIgnoreCase),"Choose a NEW .exe file; the old installer is never overwritten");
        string expected=ExpectedHash(Checks.ReadUtf8(await ReadSums(client,update)),update.Exe.Name,update.Exe.Digest);
        string tmp=dest+".partial-"+Guid.NewGuid().ToString("N");
        try{
            using(var response=await client.GetAsync(Prefix+update.Tag+"/"+update.Exe.Name,HttpCompletionOption.ResponseHeadersRead,OperationCancel.Token)){
                response.EnsureSuccessStatusCode();using var input=await response.Content.ReadAsStreamAsync(OperationCancel.Token);using var hash=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);using var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None);var buf=new byte[1024*1024];long total=0;int last=-1,n;
                while((n=await OperationCancel.ReadHttp(input,buf.AsMemory()))>0){total+=n;Checks.Require(total<=update.Exe.Size,"Installer download exceeds expected size");await output.WriteAsync(buf.AsMemory(0,n),OperationCancel.Token);hash.AppendData(buf,0,n);int pct=(int)(100*total/update.Exe.Size);if(pct/5!=last){last=pct/5;log($"Installer download {pct}%");}}
                Checks.Require(total==update.Exe.Size&&Convert.ToHexString(hash.GetHashAndReset()).ToLowerInvariant()==expected,"Installer download size/SHA256 mismatch");output.Flush(true);
            }
            using(var file=File.OpenRead(tmp)){VerifyPe(file,update.Arch);file.Position=0;Checks.Require(Checks.Hash(file)==expected,"Saved installer SHA256 mismatch");}
            OperationCancel.Check();File.Move(tmp,dest);log("Verified new installer: "+dest+" (SHA256 "+expected+"). Close this app and run the new file manually.");
        }finally{if(File.Exists(tmp))File.Delete(tmp);}
    }

    sealed class FixtureHttpHandler(Dictionary<string,byte[]> assets):HttpMessageHandler {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request,CancellationToken cancellationToken){
            if(request.RequestUri==null||!assets.TryGetValue(request.RequestUri.AbsoluteUri,out var bytes))return Task.FromResult(new HttpResponseMessage(System.Net.HttpStatusCode.NotFound));
            return Task.FromResult(new HttpResponseMessage(System.Net.HttpStatusCode.OK){Content=new ByteArrayContent(bytes)});
        }
    }

    internal static void SelfTest(Action<bool,string> test){
        const string tag="installer-v0.5.6-123-1";const string name="TabletOS-Installer-v0.5.6-win-x86.exe";var sha=new string('a',64);
        object MakeAsset(string n,long size,string? digest=null,string? url=null)=>new{name=n,size,state="uploaded",digest,browser_download_url=url??Prefix+tag+"/"+n};
        object MakeRelease(bool draft,params object[] assets)=>new{tag_name=tag,draft,prerelease=true,assets};
        InstallerUpdate? Pick(params object[] entries){using var json=JsonDocument.Parse(JsonSerializer.Serialize(entries));return Select(json.RootElement,new Version(0,5,5),"x86");}
        var exe=MakeAsset(name,100000000,"sha256:"+sha);var sums=MakeAsset("SHA256SUMS",200);
        var candidate=Pick(MakeRelease(false,exe,sums));test(candidate!=null&&candidate.Exe.Name==name&&candidate.Arch=="x86","public installer update selects matching arch and published prerelease");
        test(Pick(MakeRelease(true,exe,sums))==null&&Pick(MakeRelease(false,exe))==null&&Pick(MakeRelease(false,exe,exe,sums))==null&&Pick(MakeRelease(false,MakeAsset(name,100,null,"https://example.org/a.exe"),sums))==null,"draft, incomplete, duplicate and foreign release assets refused");
        test(Pick(MakeRelease(false,MakeAsset("TabletOS-Installer-v0.5.6-win-x64.exe",100),sums))==null,"wrong installer architecture refused");
        using(var json=JsonDocument.Parse(JsonSerializer.Serialize(new[]{MakeRelease(false,exe,sums)})))test(Select(json.RootElement,new Version(0,5,6),"x86")==null,"no same-version or downgrade update");
        var older=ReleaseKey("installer-v0.5.6-999-1");var newer=ReleaseKey("installer-v0.5.7-1-1");var retry=ReleaseKey("installer-v0.5.6-999-2");test(older.HasValue&&newer.HasValue&&retry.HasValue&&newer.Value.CompareTo(older.Value)>0&&retry.Value.CompareTo(older.Value)>0&&!ReleaseKey("miix-v0.5.6-1-1").HasValue,"version/run/attempt release ordering");
        test(ExpectedHash(sha+"  "+name+"\n",name,sha)==sha,"installer release checksum matched");
        bool Reject(Action action){try{action();return false;}catch(InvalidDataException){return true;}}
        test(Reject(()=>ExpectedHash(sha+"  "+name+"\n",name,new string('b',64)))&&Reject(()=>ExpectedHash(sha+"  other.exe\n",name,null))&&Reject(()=>ExpectedHash(sha+"  "+name+"\n"+sha+"  "+name+"\n",name,null)),"incorrect, missing and duplicate installer SHA256 rejected");
        var pe=new byte[128];pe[0]=77;pe[1]=90;BitConverter.GetBytes(64).CopyTo(pe,60);pe[64]=80;pe[65]=69;BitConverter.GetBytes((ushort)0x14c).CopyTo(pe,68);BitConverter.GetBytes((ushort)0x10b).CopyTo(pe,88);
        using(var good=new MemoryStream(pe))VerifyPe(good,"x86");using(var wrong=new MemoryStream(pe))test(Reject(()=>VerifyPe(wrong,"x64")),"wrong PE machine rejected");
        // Real downloader against in-memory HTTP fixtures, never the network or a physical disk.
        string nextName=$"TabletOS-Installer-v{CurrentVersion.Major}.{CurrentVersion.Minor}.{CurrentVersion.Build+1}-win-x86.exe";
        var nextVersion=new Version(CurrentVersion.Major,CurrentVersion.Minor,CurrentVersion.Build+1);string nextTag=$"installer-v{nextVersion}-1-1";string nextHash=Checks.Hash(pe);
        var sumBytes=Encoding.ASCII.GetBytes(nextHash+"  "+nextName+"\n");
        var fixture=new InstallerUpdate(nextTag,(nextVersion,1L,1L),"x86",new InstallerAsset(nextName,pe.Length,nextHash),new InstallerAsset("SHA256SUMS",sumBytes.Length,Checks.Hash(sumBytes)));
        string baseUrl=Prefix+nextTag+"/";var data=new Dictionary<string,byte[]>{{baseUrl+nextName,pe},{baseUrl+"SHA256SUMS",sumBytes}};
        string folder=Path.Combine(Path.GetTempPath(),"TabletOS-update-test-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(folder);
        try{
            string goodPath=Path.Combine(folder,"new.exe"),badPath=Path.Combine(folder,"bad.exe");using var mock=new HttpClient(new FixtureHttpHandler(data));
            Download(mock,fixture,goodPath,_=>{}).GetAwaiter().GetResult();
            test(File.ReadAllBytes(goodPath).SequenceEqual(pe),"mock HTTP download verified and saved new executable");
            test(Reject(()=>Download(mock,fixture,goodPath,_=>{}).GetAwaiter().GetResult())&&File.ReadAllBytes(goodPath).SequenceEqual(pe),"existing EXE never overwritten");
            string cancelledPath=Path.Combine(folder,"cancelled.exe");using(var cts=new CancellationTokenSource())using(OperationCancel.Use(cts.Token)){
                bool cancelled=false;try{Download(mock,fixture,cancelledPath,_=>cts.Cancel()).GetAwaiter().GetResult();}catch(OperationCanceledException){cancelled=true;}
                test(cancelled&&!File.Exists(cancelledPath)&&!Directory.GetFiles(folder,"*.partial-*").Any(),"cancelled update removes partial and publishes no executable");
            }
            var corrupt=(byte[])pe.Clone();corrupt[^1]^=1;data[baseUrl+nextName]=corrupt;
            test(Reject(()=>Download(mock,fixture,badPath,_=>{}).GetAwaiter().GetResult())&&!File.Exists(badPath)&&!Directory.GetFiles(folder,"*.partial-*").Any(),"corrupted update rejected and temporary file removed");
        }finally{Directory.Delete(folder,true);}
    }
}
