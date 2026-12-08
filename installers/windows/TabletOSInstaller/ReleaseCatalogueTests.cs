using System.Text.Json;
using System.IO.Compression;
using System.Net;
using System.Net.Http;

namespace TabletOS;

// Executed by the packaged Windows EXE self-test. No network/disk/EFI access.
static class ReleaseCatalogueTests {
    sealed class FixtureHttpHandler(Dictionary<string,byte[]> assets):HttpMessageHandler {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request,CancellationToken cancellationToken){
            cancellationToken.ThrowIfCancellationRequested();
            if(request.RequestUri==null||!assets.TryGetValue(request.RequestUri.AbsoluteUri,out var bytes))return Task.FromResult(new HttpResponseMessage(HttpStatusCode.NotFound));
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK){Content=new ByteArrayContent(bytes)});
        }
    }
    internal static void SelfTest(Action<bool,string> test){
        const string prefix="https://github.com/rocky57/TabletOS/releases/download/";
        const string api="https://api.github.com/repos/rocky57/TabletOS/releases?per_page=100&page=1";
        const string indexName="TabletOS-Miix-download.json";
        const string partName="TabletOS-Miix.zip.part001";
        const string latest="miix-performance-v0.6.4-200-2";
        string sha=new('a',64);
        var build=new ImageBuild("0.6.4","0.4.0","0.6.4",7,2,200,new string('b',40));
        var index=new ReleaseIndex(1,"MIIX-300-10IBY","0.4.0",3,sha,new[]{new ReleasePart(partName,3,sha)},build);
        byte[] indexBytes=JsonSerializer.SerializeToUtf8Bytes(index);
        const string forkyTag="miix-forky-v0.7.0-400-2";
        var forkyBuild=new ImageBuild("0.7.0","0.4.0","0.7.0",4,2,400,new string('d',40));
        var forkyIndex=index with{Build=forkyBuild};
        byte[] forkyBytes=JsonSerializer.SerializeToUtf8Bytes(forkyIndex);
        object Asset(string tag,string name,long size,string state="uploaded",string? url=null,string? digest=null)=>new{name,size,state,browser_download_url=url??prefix+tag+"/"+name,digest};
        object[] Assets(string tag)=>new[]{Asset(tag,indexName,indexBytes.Length,digest:"sha256:"+Checks.Hash(indexBytes)),Asset(tag,partName,3,digest:"sha256:"+sha)};
        object Release(string tag,bool draft=false,object[]? assets=null)=>new{tag_name=tag,draft,prerelease=true,published_at="2026-12-05T07:00:00Z",assets=assets??Assets(tag)};
        var rows=new[]{
            Release("miix-v0.5.3-999-1"),Release("miix-performance-v0.6.3-300-1"),Release(latest),
            Release("miix-performance-v0.6.4-200-1"),Release("miix-performance-v0.7.0-400-1",true),
            Release(forkyTag,assets:new[]{Asset(forkyTag,indexName,forkyBytes.Length,digest:"sha256:"+Checks.Hash(forkyBytes)),Asset(forkyTag,partName,3,digest:"sha256:"+sha)}),
            Release("miix-forky-v0.7.1-401-1",true),Release("miix-forky-v0.7.2-402-1",assets:new[]{Asset("miix-forky-v0.7.2-402-1",indexName,100)}),
            Release("installer-v0.5.11-999-1"),Release("ota-v0.7.0-1-1"),
            Release("miix-performance-v0.8.0-500-1",assets:new[]{Asset("miix-performance-v0.8.0-500-1",indexName,100)}),
            Release("miix-performance-v0.8.0-501-1",assets:new[]{Asset("miix-performance-v0.8.0-501-1",indexName,100),Asset("miix-performance-v0.8.0-501-1","TabletOS-Miix.zip.part002",3)}),
            Release("miix-performance-v0.8.0-502-1",assets:new[]{Asset("miix-performance-v0.8.0-502-1",indexName,100),Asset("miix-performance-v0.8.0-502-1",partName,3,url:"https://example.invalid/a")}),
            Release("miix-performance-v0.8.0-503-1",assets:new[]{Asset("miix-performance-v0.8.0-503-1",indexName,100),Asset("miix-performance-v0.8.0-503-1",partName,3,state:"new")})
        };
        byte[] json=JsonSerializer.SerializeToUtf8Bytes(rows);
        using var list=JsonDocument.Parse(json);var parsed=GitHub.ParseReleases(list.RootElement);
        test(parsed.Count==5,"release catalogue rejects drafts, unrelated and incomplete assets");
        var perf=GitHub.ForChannel(parsed,0);var classic=GitHub.ForChannel(parsed,1);
        test(perf.Count==3&&perf[0].Tag==latest&&perf[1].Tag=="miix-performance-v0.6.4-200-1","latest performance selected by version then run and attempt, not date/API order");
        test(classic.Count==1&&classic[0].Tag=="miix-v0.5.3-999-1","classic selected independently");
        test(GitHub.ForChannel(classic,0).Count==0,"missing performance never silently falls back to classic");
        var forky=GitHub.ForChannel(parsed,3);
        test(forky.Count==1&&forky[0].Tag==forkyTag&&forky[0].Forky&&!forky[0].Performance&&forky[0].Channel.Contains("experimental"),"Forky selected independently");
        test(GitHub.ForChannel(perf,3).Count==0&&GitHub.ForChannel(forky,0).Count==0&&GitHub.ForChannel(forky,1).Count==0,"Forky never silently crosses channels");
        test(GitHub.ForChannel(parsed,2).Count==5&&GitHub.ForChannel(parsed,2)[0].Tag==forkyTag,"manual catalogue retains older compatible releases");
        GitHub.ValidateReleaseIdentity(forky[0],forkyIndex);test(true,"Forky manifest matches exact build");
        bool badForky=false;try{GitHub.ValidateReleaseIdentity(forky[0],forkyIndex with{Build=null});}catch(InvalidDataException){badForky=true;}
        test(badForky,"missing Forky build identity rejected");
        badForky=false;try{GitHub.ValidateReleaseIdentity(forky[0],forkyIndex with{Build=forkyBuild with{RunId=401}});}catch(InvalidDataException){badForky=true;}
        test(badForky,"wrong Forky run rejected");
        test(perf[0].Prerelease&&perf[0].Summary.Contains("preview")&&perf[0].Size==3,"preview and size metadata retained");
        GitHub.ValidateReleaseIdentity(perf[0],index);test(true,"release tag and part metadata match exact manifest build");
        bool Reject(ReleaseIndex candidate){try{GitHub.ValidateReleaseIdentity(perf[0],candidate);return false;}catch(InvalidDataException){return true;}}
        test(Reject(index with{Build=build with{ImageVersion="0.6.3"}}),"wrong image version rejected");
        test(Reject(index with{Build=build with{RunId=199}}),"wrong run rejected");
        test(Reject(index with{Build=build with{BuildAttempt=1}}),"wrong attempt rejected");
        test(Reject(index with{Build=null}),"missing performance build identity rejected");
        test(Reject(index with{Size=4,Parts=new[]{new ReleasePart(partName,4,sha)}}),"wrong published part size rejected");
        test(Reject(index with{Parts=new[]{new ReleasePart(partName,3,new string('c',64))}}),"wrong published part digest rejected");
        using var http=new HttpClient(new FixtureHttpHandler(new(){{api,json},{prefix+latest+"/"+indexName,indexBytes},{prefix+forkyTag+"/"+indexName,forkyBytes}}));
        var remote=GitHub.Find(http).GetAwaiter().GetResult();var selected=GitHub.ForChannel(remote,0)[0];
        test(selected.Tag==latest&&Equals(GitHub.ReadIndex(http,selected).GetAwaiter().GetResult().Build,build),"mock public API and selected manifest read successfully");
        var selectedForky=GitHub.ForChannel(remote,3)[0];
        test(selectedForky.Tag==forkyTag&&Equals(GitHub.ReadIndex(http,selectedForky).GetAwaiter().GetResult().Build,forkyBuild),"Forky public API and selected manifest read successfully");
        var tampered=(byte[])indexBytes.Clone();tampered[0]^=1;
        using var wrong=new HttpClient(new FixtureHttpHandler(new(){{prefix+latest+"/"+indexName,tampered}}));
        bool refused=false;try{GitHub.ReadIndex(wrong,selected).GetAwaiter().GetResult();}catch(InvalidDataException){refused=true;}
        test(refused,"corrupt index rejected before ZIP download");
        string dir=Path.Combine(Path.GetTempPath(),"tabletos-package-test-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(dir);
        try{
            string root=Guid.NewGuid().ToString("D"),slot=root+"-fixture-0123456789ab",kit="internal-efi-kit/EFI/TabletOS/"+slot+"/";
            string[] names=[Package.Image,"root-uuid.txt","internal-efi-kit/slot.txt",kit+"vmlinuz",kit+"initrd.img",kit+"grubia32.efi",kit+"loader.sha256"];
            byte[] fixture=[1,2,3];var files=names.ToDictionary(n=>n,n=>new FileSpec(fixture.Length,Checks.Hash(fixture)));
            var manifest=new Manifest(1,"MIIX-300-10IBY","0.4.0",root,slot,new RawSpec(2L<<30,sha,129L<<20,1L<<30,sha),files,build);
            string original=Path.Combine(dir,"original.zip");
            using(var z=new ZipArchive(File.Create(original),ZipArchiveMode.Create)){
                using(var f=z.CreateEntry("WINDOWS-INSTALLER.json").Open())JsonSerializer.Serialize(f,manifest);
                foreach(string n in names){using var f=z.CreateEntry(n).Open();f.Write(fixture);}
            }
            byte[] all=File.ReadAllBytes(original);var pieces=new[]{all[..(all.Length/2)],all[(all.Length/2)..]};
            var parts=pieces.Select((b,n)=>new ReleasePart($"TabletOS-Miix.zip.part{n+1:D3}",b.LongLength,Checks.Hash(b))).ToArray();
            for(int n=0;n<parts.Length;n++)File.WriteAllBytes(Path.Combine(dir,parts[n].Name),pieces[n]);
            string idx=Path.Combine(dir,indexName),dest=Path.Combine(dir,"TabletOS-Miix.zip");
            var local=new ReleaseIndex(1,"MIIX-300-10IBY","0.4.0",all.LongLength,Checks.Hash(all),parts,build);
            File.WriteAllBytes(idx,JsonSerializer.SerializeToUtf8Bytes(local));
            test(GitHub.IndexForPart(Path.Combine(dir,parts[0].Name))==idx,"local part resolves sibling index");
            test(GitHub.MergeLocal(idx,dest,_=>{})==dest&&File.ReadAllBytes(dest).SequenceEqual(all),"local parts merge exact canonical ZIP");
            File.Delete(Path.Combine(dir,parts[1].Name));test(GitHub.MergeLocal(idx,dest,_=>{})==dest,"verified existing ZIP reused without parts");
            File.WriteAllBytes(Path.Combine(dir,parts[1].Name),new byte[pieces[1].Length]);File.Delete(dest);
            bool corrupt=false;try{GitHub.MergeLocal(idx,dest,_=>{});}catch(InvalidDataException){corrupt=true;}
            test(corrupt&&!File.Exists(dest),"corrupt local part never commits ZIP");
            File.WriteAllBytes(dest,fixture);bool conflict=false;try{GitHub.MergeLocal(idx,dest,_=>{});}catch(InvalidDataException){conflict=true;}
            test(conflict&&File.ReadAllBytes(dest).SequenceEqual(fixture),"existing different ZIP never overwritten");
        }finally{Directory.Delete(dir,true);}
    }
}
