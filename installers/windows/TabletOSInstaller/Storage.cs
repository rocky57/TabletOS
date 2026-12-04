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
// Physical identity of a mounted volume; independent of Storage provider drive letters.
readonly record struct VolumeExtent(uint DiskNumber,long Offset,long Length);
record EspIdentity(int Number,bool IsSystem,string Type,string Bus,bool DiskSystem,long Size,long Offset,int WindowsDiskNumber,bool DiskBoot,bool DiskReadOnly,bool DiskOffline,string? PartitionGuid=null);
static class Shell {
    public static bool Admin=>new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator);
    public static string SystemExe(string path)=>System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),Environment.Is64BitOperatingSystem&&!Environment.Is64BitProcess?"Sysnative":"System32",path);
    public static string Run(string exe,IEnumerable<string> args,bool check=true,int timeout=60000){
        var si=new ProcessStartInfo(exe){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};foreach(string a in args)si.ArgumentList.Add(a);
        OperationCancel.Check();using var p=Process.Start(si)??throw new IOException("Cannot start process");var stdout=p.StandardOutput.ReadToEndAsync();var stderr=p.StandardError.ReadToEndAsync();var timer=Stopwatch.StartNew();
        try{
            while(!p.WaitForExit(100)){OperationCancel.Check();if(timer.ElapsedMilliseconds>=timeout)throw new TimeoutException("Command timed out: "+exe);}
            while(!Task.WaitAll(new Task[]{stdout,stderr},100)){OperationCancel.Check();if(timer.ElapsedMilliseconds>=timeout)throw new TimeoutException("Command output timed out: "+exe);}
            OperationCancel.Check();if(check&&p.ExitCode!=0)throw new IOException("Command failed: "+stderr.Result.Trim());return stdout.Result+(check?"":stderr.Result);
        }catch(Exception){try{if(!p.HasExited)p.Kill(true);}catch{}throw;}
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
    internal static string EspPartitionQuery(VolumeExtent extent){
        const string cmd="""
$n=[uint32]__DISK__; $offset=[long]__OFFSET__
# mountvol /s can create a DOS mount which is NOT exposed as MSFT_Partition.DriveLetter.
# Match the kernel-reported physical disk and byte offset instead.
$matches=@(Get-Partition -ErrorAction Stop | Where-Object { $_.DiskNumber -eq $n -and $_.Offset -eq $offset })
if($matches.Count -ne 1){throw ('Cannot uniquely identify mounted system ESP on physical disk '+$n+' at byte '+$offset+' (matches: '+$matches.Count+')')}
$p=$matches[0]; $d=Get-Disk -Number $n -ErrorAction Stop
# The Windows OS volume is independently resolved, not inferred from the SD bus or disk index.
$windows=@(Get-Partition -DriveLetter ($env:SystemDrive.TrimEnd(':')) -ErrorAction Stop)
if($windows.Count -ne 1 -or $null -eq $windows[0].DiskNumber){throw 'Cannot uniquely resolve the Windows OS disk'}
[pscustomobject]@{Number=[int]$d.Number;IsSystem=[bool]$p.IsSystem;Type=[string]$p.GptType;Bus=[string]$d.BusType;DiskSystem=[bool]$d.IsSystem;Size=[long]$p.Size;Offset=[long]$p.Offset;WindowsDiskNumber=[int]$windows[0].DiskNumber;DiskBoot=[bool]$d.IsBoot;DiskReadOnly=[bool]$d.IsReadOnly;DiskOffline=[bool]$d.IsOffline;PartitionGuid=[string]$p.Guid} | ConvertTo-Json -Compress
""";
        var culture=System.Globalization.CultureInfo.InvariantCulture;
        return cmd.Replace("__DISK__",extent.DiskNumber.ToString(culture)).Replace("__OFFSET__",extent.Offset.ToString(culture));
    }
    internal static EspIdentity ParseEspIdentity(string json)=>JsonSerializer.Deserialize<EspIdentity>(json,Checks.Json)??throw new IOException("No EFI identity returned");
    internal static string EspDetails(VolumeExtent extent,EspIdentity esp,VolumeExtent windows,int selectedNumber)=>
        $"disk={esp.Number}; nativeESP={extent.DiskNumber}; windowsDisk={esp.WindowsDiskNumber}; nativeWindows={windows.DiskNumber}; selectedSD={selectedNumber}; bus={esp.Bus}; partitionSystem={esp.IsSystem}; diskSystem={esp.DiskSystem}; diskBoot={esp.DiskBoot}; readOnly={esp.DiskReadOnly}; offline={esp.DiskOffline}; type={esp.Type}; offset={esp.Offset}/{extent.Offset}; size={esp.Size}/{extent.Length}; windowsOffset={windows.Offset}; windowsSize={windows.Length}; espGuid={esp.PartitionGuid}";
    internal static void RequireInternalEsp(VolumeExtent extent,EspIdentity esp,int selectedNumber,VolumeExtent windows){
        // The caller has mounted the active ESP using mountvol /s, checked the exact Miix model,
        // and independently resolved the physical Windows OS volume via Win32.
        // Storage-provider flags are advisory on older Miix eMMC drivers, not identity proof.
        string details=EspDetails(extent,esp,windows,selectedNumber);
        void Require(bool ok,string reason)=>Checks.Require(ok,"Unexpected internal ESP: "+reason+". No changes. "+details);
        Require(esp.Number>=0&&(uint)esp.Number==extent.DiskNumber&&esp.Number!=selectedNumber,"physical disk mismatch or selected SD");
        Require(esp.WindowsDiskNumber==esp.Number&&windows.DiskNumber==extent.DiskNumber,"EFI is not on the running Windows disk (native and Storage maps must agree)");
        Require(esp.Offset==extent.Offset&&esp.Size==extent.Length,"partition extent mismatch");
        Require(extent.Offset>0&&extent.Length>0&&extent.Offset<=long.MaxValue-extent.Length&&windows.Offset>0&&windows.Length>0&&windows.Offset<=long.MaxValue-windows.Length,"invalid physical extents");
        Require(extent.Offset+extent.Length<=windows.Offset||windows.Offset+windows.Length<=extent.Offset,"EFI overlaps Windows volume");
        Require(!esp.DiskReadOnly&&!esp.DiskOffline,"system disk not writable/online");
        Require(Guid.TryParse(esp.Type,out var kind)&&kind==Guid.Parse("c12a7328-f81f-11d2-ba4b-00a0c93ec93b"),"not a GPT EFI partition");
        Require(esp.Size>=200L*1024*1024&&esp.Size<=1024L*1024*1024,"unexpected ESP size");
        // Do not accept an unrelated external Windows installation. The known Miix layout
        // is the fallback only for ambiguous bus metadata (not explicit USB).
        bool expectedBus=string.Equals(esp.Bus,"MMC",StringComparison.OrdinalIgnoreCase)||string.Equals(esp.Bus,"SD",StringComparison.OrdinalIgnoreCase);
        bool knownGeometry=extent.Offset==1048576L&&extent.Length==260L*1048576;
        Require(expectedBus||(knownGeometry&&(string.IsNullOrWhiteSpace(esp.Bus)||string.Equals(esp.Bus,"Unknown",StringComparison.OrdinalIgnoreCase))),"unexpected Miix storage bus");
        // A false MSFT_* system/boot flag is not an error: mountvol /s, two native volume
        // extents, matching GPT partition, distinct selected SD and expected EFI files are stronger evidence.
    }
    public static string Model()=>PS("$a=Get-CimInstance Win32_ComputerSystem; $b=Get-CimInstance Win32_ComputerSystemProduct; Write-Output ($a.Manufacturer+' '+$a.Model+' '+$b.Name+' '+$b.Version)").Trim();
}
// Physical disk handles can require sector-aligned memory even without NO_BUFFERING.
// A single VirtualAlloc buffer is reused. Read windows may include extra bytes, but
// only the exact requested bytes reach the verifier; writes are never rounded up.
sealed class AlignedDiskIO : IDisposable {
    internal const int LogicalSector=512, ReadAlignment=4096, Chunk=1024*1024, Capacity=Chunk+2*ReadAlignment;
    IntPtr buffer;
    [DllImport("kernel32.dll",SetLastError=true)]
    static extern IntPtr VirtualAlloc(IntPtr address,UIntPtr size,uint allocation,uint protect);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool VirtualFree(IntPtr address,UIntPtr size,uint freeType);
    public AlignedDiskIO(){
        buffer=VirtualAlloc(IntPtr.Zero,(UIntPtr)(uint)Capacity,0x3000,0x04); // MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE
        if(buffer==IntPtr.Zero)throw new Win32Exception(Marshal.GetLastWin32Error(),"Cannot allocate aligned disk buffer");
        if(buffer.ToInt64()%ReadAlignment!=0){Dispose();throw new IOException("Native disk buffer is not page-aligned");}
    }
    internal static (long Start,int Count,int Skip) PlanRead(long size,long start,int count){
        Checks.Require(size>0&&size%LogicalSector==0&&start>=0&&count>0&&count<=Chunk&&start%LogicalSector==0&&count%LogicalSector==0&&start<=size-count,"Invalid sector read request");
        long first=start-start%ReadAlignment;
        long end=start+count;
        // Bound the final request to the actual physical disk, including a partial 4 KiB tail.
        long last=end+((ReadAlignment-end%ReadAlignment)%ReadAlignment);
        last=Math.Min(size,last);
        int span=checked((int)(last-first)),skip=checked((int)(start-first));
        Checks.Require(span<=Capacity&&span%LogicalSector==0&&skip+count<=span,"Invalid aligned read window");
        return (first,span,skip);
    }
    public void ReadInto(long size,long start,byte[] dest,int count,Action<long,IntPtr,int> read,Action<string> log){
        Checks.Require(buffer!=IntPtr.Zero&&count<=dest.Length,"Invalid disk read buffer");
        var w=PlanRead(size,start,count);int skip=w.Skip;
        try{read(w.Start,buffer,w.Count);}
        catch(Win32Exception e) when(e.NativeErrorCode==87&&(w.Start!=start||w.Count!=count)){
            // Some older SD drivers accept logical-sector I/O only. Retry with the
            // exact logical-sector range, using the same page-aligned native memory.
            log($"4 KiB read window rejected (87); retry exact logical sectors at {start}, {count} bytes");
            read(start,buffer,count);skip=0;
        }
        Marshal.Copy(IntPtr.Add(buffer,skip),dest,0,count);
    }
    public void WriteFrom(byte[] source,int count,Action<IntPtr,int> write){
        Checks.Require(buffer!=IntPtr.Zero&&count>0&&count<=Chunk&&count<=source.Length&&count%LogicalSector==0,"Invalid sector write request");
        Marshal.Copy(source,0,buffer,count);write(buffer,count);
    }
    public void Dispose(){if(buffer!=IntPtr.Zero){VirtualFree(buffer,UIntPtr.Zero,0x8000);buffer=IntPtr.Zero;}}
}
sealed class LockedDisk : IDisposable {
    const uint Read=0x80000000,Write=0x40000000,Share=3,OpenExisting=3,WriteThrough=0x80000000;
    readonly Dictionary<string,SafeFileHandle> locks=new(StringComparer.OrdinalIgnoreCase); readonly SafeFileHandle disk; readonly bool writable; readonly Action<string> diskLog; AlignedDiskIO? io; bool smallReads;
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
    static extern bool WriteFile(SafeFileHandle h,IntPtr buffer,int count,out int written,IntPtr ov);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool ReadFile(SafeFileHandle h,IntPtr buffer,int count,out int read,IntPtr ov);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool SetFilePointerEx(SafeFileHandle h,long distance,out long pos,uint move);
    [DllImport("kernel32.dll",SetLastError=true)] [return:MarshalAs(UnmanagedType.Bool)]
    static extern bool FlushFileBuffers(SafeFileHandle h);
    static void Ok(bool ok,string message){if(!ok){int e=Marshal.GetLastWin32Error();throw new Win32Exception(e,message+" (Win32 "+e+"): "+new Win32Exception(e).Message);}}
    internal static bool RetryableLockError(int error)=>error is 5 or 21 or 32 or 33 or 170;
    static void LockVolume(SafeFileHandle h,string path,Action<string> log){
        const int attempts=12;
        for(int i=1;i<=attempts;i++){OperationCancel.Check();
            if(DeviceIoControl(h,0x90018,IntPtr.Zero,0,null,0,out _,IntPtr.Zero)){log("Locked "+path);return;}
            int error=Marshal.GetLastWin32Error();
            log($"Volume lock {i}/{attempts}: {path} | Win32 {error}: {new Win32Exception(error).Message}");
            if(i==attempts||!RetryableLockError(error))throw new Win32Exception(error,$"Volume lock failed: {path} (Win32 {error}). No image write started. Close programs using this card, keep the ZIP on a different drive, or use a USB reader. Unsupported/RAW volumes may require a separate image writer; never bypass the lock.");
            OperationCancel.Delay(1000);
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
    internal static VolumeExtent ParseSingleEspExtent(byte[] buf,int received){
        var ids=ParseExtentDisks(buf,received);
        Checks.Require(ids.Length==1,"EFI volume must occupy one physical extent. No changes.");
        long offset=BitConverter.ToInt64(buf,16),length=BitConverter.ToInt64(buf,24);
        Checks.Require(offset>0&&length>0&&offset<=long.MaxValue-length,"Invalid EFI volume extent. No changes.");
        return new VolumeExtent(ids[0],offset,length);
    }
    internal static VolumeExtent MountedEspExtent(char letter){
        Checks.Require(letter is >= 'D' and <= 'Z',"Invalid temporary EFI drive letter");
        return MountedVolumeExtent(letter);
    }
    internal static void FlushMountedEsp(char letter,VolumeExtent expected,Action<string> log){
        Checks.Require(MountedEspExtent(letter)==expected,"EFI extent changed before flush");
        // Request a native volume flush as well as each file's Flush(true). Some system
        // volumes/drivers deny this handle; still require a successful mount/read-back.
        try{using var h=Open(@"\\.\"+letter+":",Write,0);Ok(FlushFileBuffers(h),"ESP volume flush failed");log("ESP native volume flush OK");}
        catch(Win32Exception ex){log("WARNING: native ESP flush unavailable; remount/read-back still required: "+ex.Message);}
    }
    internal static VolumeExtent WindowsVolumeExtent(){
        string? root=Path.GetPathRoot(Environment.GetFolderPath(Environment.SpecialFolder.Windows));
        Checks.Require(root!=null&&root.Length==3&&root[1]==':'&&root[2]=='\\',"Cannot resolve running Windows volume");
        return MountedVolumeExtent(char.ToUpperInvariant(root![0]));
    }
    static VolumeExtent MountedVolumeExtent(char letter){
        Checks.Require(letter is >= 'A' and <= 'Z',"Invalid local drive letter");
        // Metadata-only open, not a read/write or locked disk handle.
        using var h=Open(@"\\.\"+letter+":",0,0);
        var buf=new byte[1024];
        Ok(DeviceIoControl(h,0x560000,IntPtr.Zero,0,buf,buf.Length,out int received,IntPtr.Zero),"Cannot map volume "+letter+": to a physical disk");
        return ParseSingleEspExtent(buf,received);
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
                OperationCancel.Check();string path=name.ToString();Checks.Require(Regex.IsMatch(path,@"^\\\\\?\\Volume\{[a-fA-F0-9-]{36}\}\\$",RegexOptions.IgnoreCase),"Unexpected Mount Manager volume path");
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
        OperationCancel.Check();writable=write;diskLog=log;
        disk=Open(@"\\.\PhysicalDrive"+selected.Number,Read|(write?Write:0),write?WriteThrough:0);
        try{
            var dn=new byte[12];Io(disk,0x2d1080,dn,12,"Disk identity");Checks.Require(BitConverter.ToUInt32(dn,0)==7&&BitConverter.ToUInt32(dn,4)==(uint)selected.Number,"Physical disk identity mismatch");
            var len=new byte[8];Io(disk,0x7405c,len,8,"Disk length");Size=BitConverter.ToInt64(len);Checks.Require(Size==selected.Size&&Size%512==0,"Disk length changed");
            io=new AlignedDiskIO();log("Native aligned I/O buffer: logical sector 512 B, read window 4096 B");
            // The rEFInd verification path reads immutable GPT/ext4 bytes; no lock/dismount or write.
            if(!write){Shell.Recheck(selected);log("Read-only physical disk access: "+selected);return;}
            var paths=TargetVolumes(selected.Number,log);Shell.Recheck(selected);
            foreach(var path in paths){OperationCancel.Check();var h=Open(path.TrimEnd('\\'),Read|Write,0);locks.Add(path,h);var ids=ExtentDisks(h);Checks.Require(ids.Length==1&&ids[0]==(uint)selected.Number,"Volume spans another disk");
                LockVolume(h,path,log);OperationCancel.Check();Io(h,0x90020,null,0,"Volume dismount failed: "+path);}
            // Do not write unless every discovered volume is locked and the disk still matches.
            Shell.Recheck(selected);var finalPaths=TargetVolumes(selected.Number,log,locks);Checks.Require(new HashSet<string>(paths,StringComparer.OrdinalIgnoreCase).SetEquals(finalPaths),"Volume list changed during lock; no write");log("Disk identity and volume locks OK: "+selected);
        }catch{Dispose();throw;}
    }
    void Seek(long position){Ok(SetFilePointerEx(disk,position,out long actual,0),$"Seek failed at byte {position}");Checks.Require(actual==position,"Incorrect seek");}
    void WriteBlock(byte[] b,int n){
        OperationCancel.Check();
        Checks.Require(writable,"Read-only disk handle");
        io!.WriteFrom(b,n,(ptr,count)=>{Ok(WriteFile(disk,ptr,count,out int w,IntPtr.Zero),$"Disk write failed ({count} bytes)");Checks.Require(w==count,"Short disk write");});
    }
    void ReadNativeOnce(long start,IntPtr ptr,int count){
        OperationCancel.Check();
        Seek(start);string message=$"Disk read failed at offset {start} ({count} bytes)";
        Ok(ReadFile(disk,ptr,count,out int r,IntPtr.Zero),message);
        OperationCancel.Check();Checks.Require(r==count,$"Short disk read at offset {start}: {r}/{count}");
    }
    void ReadNative(long start,IntPtr ptr,int count){
        // Once a controller rejects a large transfer, keep smaller 64 KiB reads.
        // No fallback ever converts a failed read into a successful verification.
        const int small=64*1024;
        if(!smallReads||count<=small){
            try{ReadNativeOnce(start,ptr,count);return;}
            catch(Win32Exception e) when(e.NativeErrorCode==87&&count>small){
                smallReads=true;diskLog("Large physical read rejected (87); retrying in 64 KiB blocks");
            }
        }
        for(int p=0;p<count;p+=small)ReadNativeOnce(start+p,IntPtr.Add(ptr,p),Math.Min(small,count-p));
    }
    void ReadAt(long start,byte[] b,int n)=>io!.ReadInto(Size,start,b,n,ReadNative,diskLog);
    public void ProbeRead(){var b=new byte[4096];ReadAt(0,b,b.Length);diskLog("Physical read of first 4096 bytes OK (no writes)");}
    public string HashRange(long start,long count,Action<string> log,string name){Checks.Require(start>=0&&count>0&&start<=Size-count&&start%512==0&&count%512==0,"Invalid read range");using var h=IncrementalHash.CreateHash(HashAlgorithmName.SHA256);var b=new byte[AlignedDiskIO.Chunk];long pos=0;int last=-1;while(pos<count){int n=(int)Math.Min(b.Length,count-pos);ReadAt(start+pos,b,n);h.AppendData(b,0,n);pos+=n;int pct=(int)(pos*100/count);if(pct/5!=last){last=pct/5;log($"{name}: {pct}%");}}return Convert.ToHexString(h.GetHashAndReset()).ToLowerInvariant();}
    public void WriteImage(Package package,Action<string> log){
        Checks.Require(writable,"Read-only disk handle");var spec=package.M.Raw;Checks.Require(Size>=spec.Size,"Card is too small");
        // Clear any old trailing GPT backup outside the new image. Do not claim secure erasure.
        OperationCancel.Check();
        try{
            long tail=Math.Min(1024*1024,Size-spec.Size);if(tail>0){Seek(Size-tail);WriteBlock(new byte[(int)tail],(int)tail);}
            Seek(0);package.CopyRawTo(WriteBlock,log,"Writing + SHA256");Ok(FlushFileBuffers(disk),"Flush failed");
            Checks.Require(HashRange(0,spec.Size,log,"Read-back")==spec.Sha256,"Read-back failed. Do NOT boot this card.");log("Complete image read-back matches SHA256. Unused card capacity is not expanded.");
        }catch(OperationCanceledException){
            using(OperationCancel.FinishSafely()){try{Ok(FlushFileBuffers(disk),"Flush after cancellation failed");}catch(Exception e){log("WARNING: "+e.Message);}}
            log("SD write/read-back cancelled. Card is NOT verified; rewrite entire image before booting.");throw;
        }
    }
    public void CheckRootIdentity(Package package,Action<string> log)=>CheckRootIdentity(Size,package.M.Raw,package.M.RootUuid,ReadAt,log);
    internal static void CheckRootIdentity(long size,RawSpec r,string rootUuid,Action<long,byte[],int> read,Action<string> log){
        Checks.Require(size>=r.Size&&r.RootOffset>=1536&&r.RootLength>=2048&&r.RootOffset<=size-r.RootLength,"Card too small or invalid root range");
        // Metadata only: no partition-wide checksum on the rEFInd setup path.
        log("Checking GPT header and root partition entry");var g=new byte[512];read(512,g,g.Length);Checks.Require(Encoding.ASCII.GetString(g,0,8)=="EFI PART"&&BitConverter.ToUInt64(g,72)==2&&BitConverter.ToUInt32(g,84)==128,"Unexpected GPT layout");
        var entries=new byte[512];read(1024,entries,entries.Length);var type=new Guid(entries.AsSpan(128,16));var a=BitConverter.ToUInt64(entries,160);var z=BitConverter.ToUInt64(entries,168);Checks.Require(type==Guid.Parse("0fc63daf-8483-4772-8e79-3d69d8477de4")&&a==(ulong)(r.RootOffset/512)&&z>=a&&z-a+1==(ulong)(r.RootLength/512),"Root GPT entry mismatch");
        log("Checking root UUID (metadata only)");var sb=new byte[1024];read(r.RootOffset+1024,sb,sb.Length);Checks.Require(sb[56]==0x53&&sb[57]==0xef&&Convert.ToHexString(sb.AsSpan(104,16)).Equals(rootUuid.Replace("-",""),StringComparison.OrdinalIgnoreCase),"Selected card root UUID mismatch");
        log("SD root identity matches; full EXT4 scan skipped. Contents not reverified.");
    }
    public void Dispose(){foreach(var h in locks.Values)h.Dispose();locks.Clear();disk?.Dispose();io?.Dispose();io=null;}
}
