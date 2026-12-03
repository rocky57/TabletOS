using System.ComponentModel;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Principal;
using System.Text;
using System.Text.Json;
using System.Text.RegularExpressions;
using Microsoft.Win32.SafeHandles;

namespace TabletOS;
record Disk(int Number,string Name,string Serial,string Unique,string Path,string Bus,long Size,int Sector,bool Boot,bool System,bool ReadOnly,bool Offline,bool Protected) {
    public bool Eligible=>Number>=0&&!Boot&&!System&&!ReadOnly&&!Offline&&!Protected&&Sector==512&&Size>=4L*1024*1024*1024&&Size<=2L*1024*1024*1024*1024&&(Bus=="USB"||Bus=="SD")&&!string.IsNullOrWhiteSpace(Path);
    public bool Same(Disk d)=>Number==d.Number&&Size==d.Size&&Sector==d.Sector&&Bus==d.Bus&&Path==d.Path&&Unique==d.Unique&&Serial==d.Serial&&Name==d.Name;
    public override string ToString()=>$"Disk {Number} | {Name} | {Size/1073741824.0:F1} GiB | {Bus} | {Serial}";
}
static class Shell {
    public static bool Admin=>new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);
    public static string SystemExe(string path)=>System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),Environment.Is64BitOperatingSystem&&!Environment.Is64BitProcess?"Sysnative":"System32",path);
    public static string Run(string exe,IEnumerable<string> args,bool check=true,int timeout=60000){
        var si=new ProcessStartInfo(exe){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};foreach(string a in args)si.ArgumentList.Add(a);
        using var p=Process.Start(si)??throw new IOException("Cannot start process");var stdout=p.StandardOutput.ReadToEndAsync();var stderr=p.StandardError.ReadToEndAsync();if(!p.WaitForExit(timeout)){try{p.Kill(true);}catch{}throw new TimeoutException("Command timed out");}Task.WaitAll(stdout,stderr);if(check&&p.ExitCode!=0)throw new IOException("Command failed: "+stderr.Result.Trim());return stdout.Result+(check?"":stderr.Result);
    }
    public static string PS(string body)=>Run(SystemExe(@"WindowsPowerShell\v1.0\powershell.exe"),new[]{"-NoLogo","-NoProfile","-NonInteractive","-EncodedCommand",Convert.ToBase64String(Encoding.Unicode.GetBytes("$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; try {\n"+body+"\n} catch { [Console]::Error.WriteLine($_.Exception.Message + ' [' + $_.FullyQualifiedErrorId + ']'); exit 1 }"))});
    public static Disk[] Disks(){
        const string cmd="""
$system=(Get-Partition -DriveLetter ($env:SystemDrive.TrimEnd(':'))).DiskNumber
$protected=@($system)
foreach($p in @(Get-CimInstance Win32_PageFileUsage)){if($p.Name -match '^([A-Z]):'){ $protected+= (Get-Partition -DriveLetter $Matches[1]).DiskNumber }}
$rows=@(Get-Disk | ForEach-Object { [pscustomobject]@{Number=[int]$_.Number;Name=[string]$_.FriendlyName;Serial=[string]$_.SerialNumber;Unique=[string]$_.UniqueId;Path=[string]$_.Path;Bus=[string]$_.BusType;Size=[long]$_.Size;Sector=[int]$_.LogicalSectorSize;Boot=[bool]$_.IsBoot;System=[bool]$_.IsSystem;ReadOnly=[bool]$_.IsReadOnly;Offline=[bool]$_.IsOffline;Protected=($protected -contains $_.Number)} })
ConvertTo-Json -InputObject $rows -Compress
""";
        return JsonSerializer.Deserialize<Disk[]>(PS(cmd),Checks.Json)??throw new IOException("No disk enumeration");
    }
    public static Disk Recheck(Disk d){var current=Disks().SingleOrDefault(x=>x.Number==d.Number);Checks.Require(current!=null&&current.Eligible&&d.Same(current),"Disk changed or is protected. Refresh the disk list.");return current!;}
    internal static string VolumeQuery(int number){
        string cmd="""
$n=__DISK__; $paths=@(); $disk=Get-Disk -Number $n
# Enumerating all partitions succeeds even when the target disk has none.
# A provider failure still terminates; never blanket-ignore storage errors.
$partitions=@(Get-Partition -ErrorAction Stop | Where-Object { $_.DiskNumber -eq $n })
if($disk.PartitionStyle -ne 'RAW' -or $partitions.Count){
  foreach($p in $partitions){
    if($p.IsBoot -or $p.IsSystem){throw 'Protected partition'}
    $v=@($p.AccessPaths | Where-Object { $_ -match '^\\\\\?\\Volume\{' })
    $vol=Get-Volume -Partition $p -ErrorAction SilentlyContinue
    if($vol -and $vol.Path -match '^\\\\\?\\Volume\{'){ $v+= $vol.Path }
    if($p.DriveLetter -and !$v.Count){throw 'Mounted partition has no volume GUID'}
    if(@($p.AccessPaths | Where-Object { $_ -and $_ -notmatch '^\\\\\?\\Volume\{' }).Count -and !$v.Count){throw 'Unknown mount path'}
    if($vol -and !$v.Count){throw 'Cannot identify volume'}
    $paths+= $v
  }
}
ConvertTo-Json -InputObject @($paths | Sort-Object -Unique) -Compress
""";
        return cmd.Replace("__DISK__",number.ToString(System.Globalization.CultureInfo.InvariantCulture));
    }
    public static string[] Volumes(int number)=>ParseVolumePaths(PS(VolumeQuery(number)));
    internal static string[] ParseVolumePaths(string json){
        var result=JsonSerializer.Deserialize<string[]>(json,Checks.Json)??throw new IOException("Cannot enumerate volumes");
        foreach(var p in result)Checks.Require(Regex.IsMatch(p,@"^\\\\\?\\Volume\{[a-fA-F0-9-]{36}\}\\$",RegexOptions.IgnoreCase),"Unexpected volume name");return result;
    }
    public static string Model()=>PS("$a=Get-CimInstance Win32_ComputerSystem; $b=Get-CimInstance Win32_ComputerSystemProduct; Write-Output ($a.Manufacturer+' '+$a.Model+' '+$b.Name+' '+$b.Version)").Trim();
}
sealed class LockedDisk : IDisposable {
    const uint Read=0x80000000,Write=0x40000000,Share=3,OpenExisting=3,WriteThrough=0x80000000;
    readonly Dictionary<string,SafeFileHandle> locks=new(StringComparer.OrdinalIgnoreCase); readonly SafeFileHandle disk; readonly bool writable;
    public long Size {get;}
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true,EntryPoint="CreateFileW")]
    static extern SafeFileHandle CreateFile(string path,uint access,uint share,IntPtr security,uint creation,uint flags,IntPtr template);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true,EntryPoint="FindFirstVolumeW")]
    static extern IntPtr FindFirstVolume(StringBuilder name,uint length);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,SetLastError=true,EntryPoint="FindNextVolumeW")]
    [return:MarshalAs(UnmanagedType.Bool)] static extern bool FindNextVolume(IntPtr search,StringBuilder name,uint length);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool FindVolumeClose(IntPtr search);
    [DllImport("kernel32.dll",CharSet=CharSet.Unicode,EntryPoint="GetDriveTypeW")]
    static extern uint GetDriveType(string root);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool DeviceIoControl(SafeFileHandle h,uint control,IntPtr input,int inSize,[Out] byte[]? output,int outSize,out int returned,IntPtr ov);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool WriteFile(SafeFileHandle h,byte[] buffer,int count,out int written,IntPtr ov);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool ReadFile(SafeFileHandle h,[Out] byte[] buffer,int count,out int read,IntPtr ov);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool SetFilePointerEx(SafeFileHandle h,long distance,out long pos,uint move);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool FlushFileBuffers(SafeFileHandle h);
    static void Ok(bool ok,string message){if(!ok){int e=Marshal.GetLastWin32Error();throw new Win32Exception(e,message+" (Win32 "+e+"): "+new Win32Exception(e).Message);}}
    internal static bool RetryableLockError(int error)=>error is 5 or 21 or 32 or 33 or 170;
    static void LockVolume(SafeFileHandle h,string path,Action<string> log){
        const int attempts=12;
        for(int i=1;i<=attempts;i++){
            if(DeviceIoControl(h,0x90018,IntPtr.Zero,0,null,0,out _,IntPtr.Zero)){log("Locked "+path);return;}
            int error=Marshal.GetLastWin32Error();
            log($"Volume lock {i}/{attempts}: {path} | Win32 {error}: {new Win32Exception(error).Message}");
            if(i==attempts||!RetryableLockError(error))throw new Win32Exception(error,$"Volume lock failed: {path} (Win32 {error}). No image write started. Close programs using this card, keep the ZIP on a different drive, or use a USB reader. Unsupported/RAW volumes may require a separate image writer; never bypass the lock.");
            Thread.Sleep(1000);
        }
        throw new IOException("Volume lock failed; no write");
    }
    static SafeFileHandle Open(string path,uint access,uint flags){var h=CreateFile(path,access,Share,IntPtr.Zero,OpenExisting,flags,IntPtr.Zero);if(h.IsInvalid){var e=Marshal.GetLastWin32Error();h.Dispose();throw new Win32Exception(e,"Cannot open "+path+" (Win32 "+e+")");}return h;}
    static void Io(SafeFileHandle h,uint code,byte[]? buf,int min,string message){Ok(DeviceIoControl(h,code,IntPtr.Zero,0,buf,buf?.Length??0,out int n,IntPtr.Zero),message);Checks.Require(n>=min,"Short device reply");}
    internal static uint[] ParseExtentDisks(byte[] buf,int received){
        Checks.Require(received>=8&&received<=buf.Length,"Invalid volume extent response length");
        uint count=BitConverter.ToUInt32(buf,0);Checks.Require(count>=1&&count<=4096&&received>=8L+24L*count,"Invalid volume extent response");
        var result=new uint[(int)count];for(int j=0;j<result.Length;j++)result[j]=BitConverter.ToUInt32(buf,8+24*j);return result;
    }
    internal static bool IsTargetVolume(uint[] ids,int number){
        if(!ids.Contains((uint)number))return false;
        Checks.Require(ids.Length==1,"Volume spans multiple extents; no SD write");return true;
    }
    internal static string[] CheckNativeMap(string[] storagePaths,HashSet<string> found){
        Checks.Require(storagePaths.All(found.Contains),"Storage and native volume maps disagree; no SD write");
        return found.OrderBy(x=>x,StringComparer.OrdinalIgnoreCase).ToArray();
    }
    static uint[] ExtentDisks(SafeFileHandle h){
        var buf=new byte[1024];
        for(int i=0;i<2;i++){
            if(DeviceIoControl(h,0x560000,IntPtr.Zero,0,buf,buf.Length,out int received,IntPtr.Zero)){
                return ParseExtentDisks(buf,received);
            }
            int error=Marshal.GetLastWin32Error();if(error!=234||i!=0)throw new Win32Exception(error,"Cannot identify physical volume extent (Win32 "+error+")");
            uint n=BitConverter.ToUInt32(buf,0);Checks.Require(n>0&&n<=4096,"Invalid volume extent count");buf=new byte[8+24*(int)n];
        }throw new IOException("Volume extent query failed");
    }
    // Independent Mount Manager enumeration: no-partition cards can still have volume GUIDs.
    // If a volume cannot be mapped, fail closed. Use existing handles for already locked volumes.
    internal static string[] TargetVolumes(int number,Action<string> log,IReadOnlyDictionary<string,SafeFileHandle>? held=null){
        var storagePaths=Shell.Volumes(number);
        var found=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        var name=new StringBuilder(1024);IntPtr search=FindFirstVolume(name,(uint)name.Capacity);
        if(search==new IntPtr(-1))throw new Win32Exception(Marshal.GetLastWin32Error(),"Cannot enumerate Windows volumes");
        try{
            while(true){
                string path=name.ToString();Checks.Require(Regex.IsMatch(path,@"^\\\\\?\\Volume\{[a-fA-F0-9-]{36}\}\\$",RegexOptions.IgnoreCase),"Unexpected Mount Manager volume path");
                if(held!=null&&held.TryGetValue(path,out var handle)){
                    if(IsTargetVolume(ExtentDisks(handle),number))found.Add(path);
                }else{
                    uint type=GetDriveType(path);
                    if(type is not (4 or 5 or 6)){
                        using var h=Open(path.TrimEnd('\\'),0,0);
                        if(IsTargetVolume(ExtentDisks(h),number))found.Add(path);
                    }
                }
                name.Clear();if(FindNextVolume(search,name,(uint)name.Capacity))continue;
                int error=Marshal.GetLastWin32Error();if(error!=18)throw new Win32Exception(error,"Volume enumeration failed");break;
            }
        }finally{FindVolumeClose(search);}
        var result=CheckNativeMap(storagePaths,found);
        if(found.Count==0)log("No Windows volumes mapped to the selected disk (blank/unmounted card).");
        else log($"Windows volume map: {found.Count} volume(s) on disk {number}.");
        return result;
    }
    public LockedDisk(Disk selected,bool write,Action<string> log){
        Checks.Require(Shell.Admin,"Run TabletOS Installer as Administrator");Checks.Require(selected.Eligible,"Protected or unsupported disk");Shell.Recheck(selected);
        writable=write;
        disk=Open(@"\\.\PhysicalDrive"+selected.Number,Read|(write?Write:0),write?WriteThrough:0);
        try{
            var dn=new byte[12];Io(disk,0x2d1080,dn,12,"Disk identity");Checks.Require(BitConverter.ToUInt32(dn,0)==7&&BitConverter.ToUInt32(dn,4)==(uint)selected.Number,"Physical disk identity mismatch");
            var len=new byte[8];Io(disk,0x7405c,len,8,"Disk length");Size=BitConverter.ToInt64(len);Checks.Require(Size==selected.Size&&Size%512==0,"Disk length changed");
            // The rEFInd verification path reads immutable GPT/ext4 bytes; no lock/dismount or write.
            if(!write){Shell.Recheck(selected);log("Read-only physical disk access: "+selected);return;}
            var paths=TargetVolumes(selected.Number,log);Shell.Recheck(selected);
            foreach(var path in paths){var h=Open(path.TrimEnd('\\'),Read|Write,0);locks.Add(path,h);var ids=ExtentDisks(h);Checks.Require(ids.Length==1&&ids[0]==(uint)selected.Number,"Volume spans another disk");
                LockVolume(h,path,log);Io(h,0x90020,null,0,"Volume dismount failed: "+path);}
            // Do not write unless every discovered volume is locked and the disk still matches.
            Shell.Recheck(selected);var finalPaths=TargetVolumes(selected.Number,log,locks);Checks.Require(new HashSet<string>(paths,StringComparer.OrdinalIgnoreCase).SetEquals(finalPaths),"Volume list changed during lock; no write");log("Disk identity and volume locks OK: "+selected);
        }catch{Dispose();throw;}
    }
    void Seek(long position){Ok(SetFilePointerEx(disk,position,out long actual,0),"Seek failed");Checks.Require(actual==position,"Incorrect seek");}
    void WriteBlock(byte[] b,int n){Checks.Require(writable,"Read-only disk handle");Ok(WriteFile(disk,b,n,out int w,IntPtr.Zero),"Disk write failed");Checks.Require(w==n,"Short disk write");}
    void ReadBlock(byte[] b,int n){Ok(ReadFile(disk,b,n,out int r,IntPtr.Zero),"Disk read failed");Checks.Require(r==n,"Short disk read");}
    public string HashRange(long start,long count,Action<string> log,string name){Checks.Require(start>=0&&count>0&&start<=Size-count&&start%512==0&&count%512==0,"Invalid read range");Seek(start);using var h=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);var b=new byte[1024*1024];long pos=0;int last=-1;while(pos<count){int n=(int)Math.Min(b.Length,count-pos);ReadBlock(b,n);h.AppendData(b,0,n);pos+=n;int pct=(int)(pos*100/count);if(pct/5!=last){last=pct/5;log($"{name}: {pct}%");}}return Convert.ToHexString(h.GetHashAndReset()).ToLowerInvariant();}
    public void WriteImage(Package package,Action<string> log){
        Checks.Require(writable,"Read-only disk handle");var spec=package.M.Raw;Checks.Require(Size>=spec.Size,"Card is too small");
        // Clear any old trailing GPT backup outside the new image. Do not claim secure erasure.
        long tail=Math.Min(1024*1024,Size-spec.Size);if(tail>0){Seek(Size-tail);WriteBlock(new byte[(int)tail],(int)tail);}
        Seek(0);package.CopyRawTo(WriteBlock,log,"Writing + SHA256");Ok(FlushFileBuffers(disk),"Flush failed");
        Checks.Require(HashRange(0,spec.Size,log,"Read-back")==spec.Sha256,"Read-back failed. Do NOT boot this card.");log("Complete image read-back matches SHA256. Unused card capacity is not expanded.");
    }
    public void VerifyRoot(Package package,Action<string> log){
        var r=package.M.Raw;Checks.Require(Size>=r.Size,"Card too small");
        // Read actual GPT entry and verify the root partition location, length, filesystem type and UUID.
        Seek(512);var g=new byte[512];ReadBlock(g,g.Length);Checks.Require(Encoding.ASCII.GetString(g,0,8)=="EFI PART"&&BitConverter.ToUInt64(g,72)==2&&BitConverter.ToUInt32(g,84)==128,"Unexpected GPT layout");
        Seek(1024);var entries=new byte[512];ReadBlock(entries,entries.Length);var type=new Guid(entries.AsSpan(128,16));var a=BitConverter.ToUInt64(entries,160);var z=BitConverter.ToUInt64(entries,168);Checks.Require(type==Guid.Parse("0fc63daf-8483-4772-8e79-3d69d8477de4")&&a==(ulong)(r.RootOffset/512)&&z>=a&&z-a+1==(ulong)(r.RootLength/512),"Root GPT entry mismatch");
        Seek(r.RootOffset+1024);var sb=new byte[1024];ReadBlock(sb,sb.Length);Checks.Require(sb[56]==0x53&&sb[57]==0xef&&Convert.ToHexString(sb.AsSpan(104,16)).Equals(package.M.RootUuid.Replace("-",""),StringComparison.OrdinalIgnoreCase),"Selected card root UUID mismatch");
        Checks.Require(HashRange(r.RootOffset,r.RootLength,log,"EXT4 verification")==r.RootSha256,"Card root is not the original verified build. For an already booted/updated card, use the Linux installer.");log("SD root verified");
    }
    public void Dispose(){foreach(var h in locks.Values)h.Dispose();disk?.Dispose();}
}
