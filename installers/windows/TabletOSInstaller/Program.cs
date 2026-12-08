using System.Diagnostics;
using System.Runtime.InteropServices;
using Win32Exception = System.ComponentModel.Win32Exception;
using System.IO.Compression;
using System.Text;
using ZstdSharp;

namespace TabletOS;
static class Program {
    [STAThread]
    static int Main(string[] args){
        if(args.Length==2&&args[0]=="--self-test")return SelfTest.Run(args[1]);
        ApplicationConfiguration.Initialize();Application.Run(new Installer());return 0;
    }
}
sealed class Installer : Form {
    readonly TextBox source=new(){ReadOnly=true,Dock=DockStyle.Fill};
    readonly ComboBox disks=new(){DropDownStyle=ComboBoxStyle.DropDownList,Dock=DockStyle.Fill};
    readonly ComboBox channel=new(){DropDownStyle=ComboBoxStyle.DropDownList,Dock=DockStyle.Fill};
    readonly ComboBox releases=new(){DropDownStyle=ComboBoxStyle.DropDownList,Dock=DockStyle.Fill};
    readonly Label latestImages=new(){AutoSize=true,MaximumSize=new Size(740,0),Text="Latest published images: not checked"};
    readonly Label selectedImage=new(){AutoSize=true,MaximumSize=new Size(740,0),Text="Selected ZIP: none"};
    readonly Label releaseInfo=new(){AutoSize=true,MaximumSize=new Size(740,0),Text="Choose a release or open a local ZIP."};
    List<MiixRelease> catalogue=new();
    readonly TextBox tools=new(){ReadOnly=true,Dock=DockStyle.Fill};
    readonly TextBox log=new(){Multiline=true,ReadOnly=true,ScrollBars=ScrollBars.Vertical,Dock=DockStyle.Fill,Font=new Font("Consolas",10),WordWrap=true};
    readonly TabControl tabs=new(){Dock=DockStyle.Fill};readonly Label state=new(){AutoSize=true,Text="Ready"};
    readonly Button cancelOperation=new(){Text="Cancel / Stop",AutoSize=true,Enabled=false,Anchor=AnchorStyles.Right};
    CancellationTokenSource? activeOperation;
    Task cancelDispatch=Task.CompletedTask;
    bool busy,closeRequested;
    public Installer(){
        Text="TabletOS Installer 0.5.14 - development preview";Width=900;Height=690;MinimumSize=new Size(700,570);StartPosition=FormStartPosition.CenterScreen;AutoScaleMode=AutoScaleMode.Dpi;Font=new Font("Segoe UI",10);
        var root=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(12),ColumnCount=1,RowCount=4};root.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));root.RowStyles.Add(new RowStyle(SizeType.AutoSize));root.RowStyles.Add(new RowStyle(SizeType.Percent,60));root.RowStyles.Add(new RowStyle(SizeType.AutoSize));root.RowStyles.Add(new RowStyle(SizeType.Percent,40));Controls.Add(root);
        var head=new Label{AutoSize=true,Text="TabletOS  /  Windows installer",Font=new Font("Segoe UI",18,FontStyle.Bold),Margin=new Padding(0,0,0,8)};root.Controls.Add(head,0,0);root.Controls.Add(tabs,0,1);var statusRow=new TableLayoutPanel{Dock=DockStyle.Fill,AutoSize=true,ColumnCount=2,RowCount=1};statusRow.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));statusRow.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));state.MaximumSize=new Size(650,0);statusRow.Controls.Add(state,0,0);statusRow.Controls.Add(cancelOperation,1,0);root.Controls.Add(statusRow,0,2);cancelOperation.Click+=(_,_)=>RequestCancel(false);root.Controls.Add(log,0,3);
        var miix=new TabPage("Miix 300-10IBY");tabs.TabPages.Add(miix);var m=PanelFor(miix);
        Add(m,new Label{AutoSize=true,Text="1. Open the same TabletOS ZIP, download JSON or ZIP part used by Virtual Lab, or download it from rocky57/TabletOS."});
        Row(m,source,Btn("Open package / parts...",PickZip));
        Add(m,selectedImage);
        channel.Items.AddRange(new object[]{"Performance / Aurora (recommended)","Classic Edition","All published Miix releases","Forky 0.7+ (experimental)"});channel.SelectedIndex=0;
        Row(m,channel,Btn("Refresh latest versions",RefreshReleases));Add(m,latestImages);
        Row(m,releases,Btn("Download selected",Download));Add(m,releaseInfo);
        channel.SelectedIndexChanged+=(_,_)=>PopulateReleases();releases.SelectedIndexChanged+=(_,_)=>ShowRelease();
        Add(m,new Label{AutoSize=true,MaximumSize=new Size(740,0),Text="Public GitHub Releases: no token. Preview images are experimental. A failed/unpublished build will not appear here."});
        Row(m,new Label{AutoSize=true,Text="Installer updates: download the next verified EXE"},Btn("Check installer update",UpdateInstaller));
        Row(m,new Label{AutoSize=true,Text="Run selected ZIP in a disposable VM (Python 3 + QEMU installed; no SD/EFI writes)."},Btn("Run in QEMU",RunVirtualLab));
        Add(m,new Label{AutoSize=true,Text="2. Connect a SPARE microSD through a USB reader. Only eligible USB/SD disks appear."});
        Row(m,disks,Btn("Refresh disks",RefreshDisks));
        var buttons=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Fill,WrapContents=true};buttons.Controls.Add(Btn("Verify package (optional)",ValidatePackage));buttons.Controls.Add(Btn("Check SD access",CheckAccess));buttons.Controls.Add(Btn("Check Miix EFI",CheckEfi));buttons.Controls.Add(Btn("Recover EFI space",RecoverEfi));buttons.Controls.Add(Btn("Export IMG for Rufus",ExportImage));buttons.Controls.Add(Btn("Write SD (verify during write)",Write));buttons.Controls.Add(Btn("Add / Repair TabletOS Boot",InstallRefind));Add(m,buttons);
        Add(m,new Label{AutoSize=true,MaximumSize=new Size(760,0),Text="Add / Repair replaces verified older TabletOS boot kits after confirmation and saves them on the Windows drive. Recover EFI space remains stage-only. To return to an earlier build, select its matching ZIP and SD and use Add / Repair again."});
        Add(m,new Label{AutoSize=true,MaximumSize=new Size(760,0),Text="WARNING: writing destroys data on the selected card. Never select your Ubuntu card. Prepare SD on any PC; add the rEFInd entry only in Windows on your Miix, with the freshly written SD inserted. Do not format Linux partitions when Windows prompts."});
        var m10=new TabPage("M10 TB-X505F (diagnostics)");tabs.TabPages.Add(m10);var a=PanelFor(m10);
        Add(a,new Label{AutoSize=true,Text="Read-only diagnostics via official Android platform-tools. No unlock, flash or reboot."});
        Row(a,tools,Btn("Platform-tools folder...",PickTools));
        var ab=new FlowLayoutPanel{AutoSize=true,Dock=DockStyle.Fill};ab.Controls.Add(Btn("Open official download page",()=>Process.Start(new ProcessStartInfo("https://developer.android.com/tools/releases/platform-tools"){UseShellExecute=true})));ab.Controls.Add(Btn("Detect Android / Fastboot",Diagnose));Add(a,ab);
        Add(a,new Label{AutoSize=true,Text="ARM64 userspace/reference kernels are NOT flashable. Enable USB debugging and accept the device prompt for ADB."});
        Shown+=(_,_)=>RefreshReleases();
        FormClosing+=(_,e)=>{if(busy){e.Cancel=true;RequestCancel(true);}};
        Append("Installer 0.5.14 | image format 0.4.0 (legacy + current builds) | "+(Environment.Is64BitProcess?"x64":"x86"));Append(Shell.Admin?"Administrator: yes":"Administrator: no. Restart with Run as administrator for disk/EFI operations.");Append("No physical device tests yet. Use a spare SD and back up your EFI first.");
    }
    static TableLayoutPanel PanelFor(TabPage tab){var panel=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(10),ColumnCount=1,AutoScroll=true,AutoSize=true};panel.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));tab.Controls.Add(panel);return panel;}
    static Button Btn(string label,Action action){var b=new Button{Text=label,AutoSize=true,Margin=new Padding(3),Padding=new Padding(5,2,5,2)};b.Click+=(_,_)=>{try{action();}catch(Exception e){MessageBox.Show(e.Message,"TabletOS",MessageBoxButtons.OK,MessageBoxIcon.Error);}};return b;}
    static void Add(TableLayoutPanel p,Control c){int r=p.RowCount++;p.RowStyles.Add(new RowStyle(SizeType.AutoSize));c.Margin=new Padding(2,4,2,4);p.Controls.Add(c,0,r);}
    static void Row(TableLayoutPanel p,Control first,Control second){var r=new TableLayoutPanel{ColumnCount=2,RowCount=1,Dock=DockStyle.Fill,AutoSize=true};r.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));r.ColumnStyles.Add(new ColumnStyle(SizeType.AutoSize));r.Controls.Add(first,0,0);r.Controls.Add(second,1,0);Add(p,r);}
    void Append(string text){if(InvokeRequired){Invoke(new Action<string>(Append),text);return;}log.AppendText($"{DateTime.Now:HH:mm:ss} {text}\r\n");}
    bool Confirm(string message){OperationCancel.Check();bool accepted=InvokeRequired?(bool)Invoke(new Func<bool>(()=>Confirm(message))):MessageBox.Show(this,message,"Confirm TabletOS",MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)==DialogResult.Yes;OperationCancel.Check();return accepted;}
    bool TypedConfirm(Disk d){OperationCancel.Check();if(InvokeRequired){bool accepted=(bool)Invoke(new Func<bool>(()=>TypedConfirm(d)));OperationCancel.Check();return accepted;}using var f=new Form{Text="Erase selected disk?",Width=570,Height=245,StartPosition=FormStartPosition.CenterParent,FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false,MinimizeBox=false};var p=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,WrapContents=false,Padding=new Padding(12)};f.Controls.Add(p);var expected="ERASE DISK "+d.Number;var label=new Label{Text=$"ALL DATA ON THIS CARD WILL BE LOST.\n{d}\nDisconnect other external drives. Do NOT unplug or swap the selected card.\nType {expected} to continue:",AutoSize=true,MaximumSize=new Size(520,0)};var input=new TextBox{Width=400};var ok=new Button{Text="Erase and write",DialogResult=DialogResult.OK,Enabled=false,AutoSize=true};var cancel=new Button{Text="Cancel",DialogResult=DialogResult.Cancel,AutoSize=true};input.TextChanged+=(_,_)=>ok.Enabled=input.Text==expected;p.Controls.Add(label);p.Controls.Add(input);p.Controls.Add(ok);p.Controls.Add(cancel);f.CancelButton=cancel;return f.ShowDialog(this)==DialogResult.OK&&input.Text==expected;}
    void RequestCancel(bool close){
        if(!busy||activeOperation==null)return;
        closeRequested|=close;
        if(activeOperation.IsCancellationRequested)return;
        cancelOperation.Enabled=false;state.Text="Stopping safely - waiting for current I/O and cleanup";
        Append("Cancellation requested. Do not disconnect the card or power off while cleanup is running.");
        cancelDispatch=activeOperation.CancelAsync();
    }
    async void Work(string title,Func<Task> action){
        if(busy)return;
        using var cancellation=new CancellationTokenSource();activeOperation=cancellation;cancelDispatch=Task.CompletedTask;closeRequested=false;
        busy=true;tabs.Enabled=false;cancelOperation.Enabled=true;state.Text=title;Append(title);
        try{
            await Task.Run(async()=>{using var scope=OperationCancel.Use(cancellation.Token);OperationCancel.Check();await action();});
            if(cancellation.IsCancellationRequested)Append("Operation finished before cancellation could be applied (a committed result may have been kept). Inspect the log.");
            state.Text="Ready";
        }catch(OperationCanceledException) when(cancellation.IsCancellationRequested){
            Append("Cancelled. Cleanup completed where possible; inspect warnings above. If an SD write was interrupted, rewrite and verify the card before booting.");state.Text="Cancelled - inspect log";
        }catch(Exception e){Append("ERROR: "+e.Message);state.Text="Failed - inspect log";if(!closeRequested)MessageBox.Show(this,e.Message,"TabletOS operation failed",MessageBoxButtons.OK,MessageBoxIcon.Error);}
        finally{try{await cancelDispatch;}catch(Exception e){Append("WARNING: cancellation notification: "+e.Message);}activeOperation=null;busy=false;tabs.Enabled=true;cancelOperation.Enabled=false;bool close=closeRequested;closeRequested=false;if(close)BeginInvoke(new Action(Close));}
    }
    void Work(string title,Action action)=>Work(title,()=>{action();return Task.CompletedTask;});
    void PickZip(){
        using var f=new OpenFileDialog{Filter="TabletOS package or parts (*.zip;*.json;*.part*)|*.zip;*.json;*.part*|All files (*.*)|*.*",CheckFileExists=true};
        if(f.ShowDialog(this)!=DialogResult.OK)return;
        string input=f.FileName;
        if(Path.GetExtension(input).Equals(".zip",StringComparison.OrdinalIgnoreCase)){
            using var p=new Package(input);source.Text=input;selectedImage.Text="Selected ZIP: "+p.Description+" (metadata only; verify before use)";Append(selectedImage.Text);return;
        }
        string index=Path.GetExtension(input).Equals(".json",StringComparison.OrdinalIgnoreCase)?input:GitHub.IndexForPart(input);
        using var save=new SaveFileDialog{Filter="TabletOS ZIP archive (*.zip)|*.zip",FileName="TabletOS-Miix.zip",InitialDirectory=Path.GetDirectoryName(index),OverwritePrompt=false};
        if(save.ShowDialog(this)!=DialogResult.OK)return;
        string dest=save.FileName;
        Work("Assembling and verifying canonical TabletOS ZIP (no SD or EFI writes)",()=>{
            string path=GitHub.MergeLocal(index,dest,Append);using var p=new Package(path);string description=p.Description;
            Invoke(new Action(()=>{source.Text=path;selectedImage.Text="Selected ZIP: "+description+" (local parts SHA256 verified)";}));
        });
    }
    void PopulateReleases(){
        string? prior=(releases.SelectedItem as MiixRelease)?.Tag;
        releases.Items.Clear();
        if(channel.SelectedIndex<0)return;
        foreach(var r in GitHub.ForChannel(catalogue,channel.SelectedIndex))releases.Items.Add(r);
        if(releases.Items.Count>0){int index=0;for(int i=0;i<releases.Items.Count;i++)if(releases.Items[i] is MiixRelease item&&item.Tag==prior){index=i;break;}releases.SelectedIndex=index;}
        ShowRelease();
    }
    void ShowRelease(){releaseInfo.Text=releases.SelectedItem is MiixRelease r?"Selected release: "+r.Summary+"\n"+r.Tag:"No matching published release. Refresh or open a local ZIP. No automatic channel fallback.";}
    void RefreshReleases(){
        if(busy)return;
        catalogue.Clear();latestImages.Text="Checking public GitHub Releases...";PopulateReleases();
        Work("Checking latest TabletOS image versions",async()=>{
            try{
                using var client=InstallerUpdates.CreateClient();var list=await GitHub.Find(client);OperationCancel.Check();
                var performance=GitHub.ForChannel(list,0).FirstOrDefault();var classic=GitHub.ForChannel(list,1).FirstOrDefault();var forky=GitHub.ForChannel(list,3).FirstOrDefault();
                string Format(MiixRelease? r)=>r==null?"none published":$"v{r.Key.Version} (run {r.Key.Run}.{r.Key.Attempt}, {r.Published:yyyy-MM-dd} UTC)";
                Invoke(new Action(()=>{catalogue=list;latestImages.Text="Latest published Performance / Aurora: "+Format(performance)+"\nLatest published Classic: "+Format(classic)+"\nLatest published Forky (experimental): "+Format(forky)+"\nListed assets; manifest and checksums verified on download.";PopulateReleases();}));
                Append("Latest Performance / Aurora: "+Format(performance)+" | Classic: "+Format(classic)+" | Forky: "+Format(forky));
            }catch(OperationCanceledException) when(OperationCancel.Token.IsCancellationRequested){Invoke(new Action(()=>latestImages.Text="Latest versions: check cancelled"));throw;}
            catch(Exception e){Invoke(new Action(()=>latestImages.Text="Latest versions: unavailable. Refresh to retry."));Append("Release check failed: "+e.Message);}
        });
    }
    void Download(){
        if(releases.SelectedItem is not MiixRelease release){MessageBox.Show(this,"Refresh latest versions and choose a published image first. No automatic channel fallback.","TabletOS",MessageBoxButtons.OK,MessageBoxIcon.Information);return;}
        Work("Checking selected image manifest",async()=>{
            using var client=InstallerUpdates.CreateClient();var index=await GitHub.ReadIndex(client,release);OperationCancel.Check();
            string build=index.Build is ImageBuild b?$"Image v{b.ImageVersion}, build #{b.BuildNumber}.{b.BuildAttempt}, shell {b.ShellVersion}":$"Published tag v{release.Key.Version} (legacy manifest without build metadata)";
            if(!Confirm("Download "+build+"?\n"+release.Summary+"\n"+release.Tag+"\nThis is a download only; no SD or EFI writes."+(release.Prerelease?"\nExperimental preview: use a spare SD.":"")))return;
            string? path=(string?)Invoke(new Func<string?>(()=>{using var f=new SaveFileDialog{Filter="ZIP archive|*.zip",FileName="TabletOS-"+release.Tag+".zip",OverwritePrompt=true};return f.ShowDialog(this)==DialogResult.OK?f.FileName:null;}));
            if(path==null){Append("Download cancelled.");return;}
            await GitHub.Download(client,release,index,path,Append);
            Invoke(new Action(()=>{source.Text=path;selectedImage.Text="Selected ZIP: "+build+" (download SHA256 verified)";}));
        });
    }
    void UpdateInstaller(){Work("Checking installer updates (public GitHub Releases)",async()=>{
        var current=InstallerUpdates.CurrentVersion;string arch=Environment.Is64BitOperatingSystem?"x64":"x86";
        using var client=InstallerUpdates.CreateClient();var update=await InstallerUpdates.Find(client,current,arch);
        if(update==null){Append("Installer "+current+" is up to date (no newer matching published release found).");return;}
        Append("Available: "+update.Tag+" / "+update.Exe.Name+" ("+(update.Exe.Size/1048576.0).ToString("F1")+" MiB)");
        if(!Confirm("Download installer "+update.Key.Version+" ("+arch+") from rocky57/TabletOS?\nThe development EXE is unsigned. SHA256 is checked against the public release; this is not an independent publisher signature.\nYour current EXE and system will not be overwritten."))return;
        string? dest=(string?)Invoke(new Func<string?>(()=>{using var f=new SaveFileDialog{Filter="Windows installer (*.exe)|*.exe",FileName=update.Exe.Name,InitialDirectory=Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),OverwritePrompt=true,AddExtension=true};return f.ShowDialog(this)==DialogResult.OK?f.FileName:null;}));
        if(dest==null){Append("Update download cancelled.");return;}
        await InstallerUpdates.Download(client,update,dest,Append);
        if(OperationCancel.Token.IsCancellationRequested)return;
        Invoke(new Action(()=>MessageBox.Show(this,"New installer verified and saved:\n"+dest+"\nClose this installer and run the new EXE as administrator. The previous version is unchanged.","TabletOS installer update",MessageBoxButtons.OK,MessageBoxIcon.Information)));
    });}
    void RecoverEfi(){Disk d=Selected();Work("Recover abandoned TabletOS staging files",()=>Refind.Recover(d,Append,Confirm));}
    void CheckEfi(){Disk d=Selected();Work("Read-only Miix EFI diagnostics",()=>Refind.Probe(d,Append));}
    void RefreshDisks(){Work("Detecting USB / SD disks",()=>{Checks.Require(Shell.Admin,"Restart as Administrator");var all=Shell.Disks();foreach(var d in all)Append((d.Eligible?"Eligible: ":"Excluded: ")+d);Invoke(new Action(()=>{disks.Items.Clear();foreach(var d in all.Where(x=>x.Eligible))disks.Items.Add(d);disks.SelectedIndex=-1;}));});}
    string ZipPath(){Checks.Require(File.Exists(source.Text),"Select a compatible Miix ZIP first");return source.Text;}
    Disk Selected(){Checks.Require(disks.SelectedItem is Disk,"Refresh and explicitly select the spare microSD");return (Disk)disks.SelectedItem!;}
    void RunVirtualLab(){
        if(Shell.Admin){MessageBox.Show(this,"For VM tests reopen TabletOS Manager normally (not as administrator). SD and EFI operations still require elevation.","Run QEMU",MessageBoxButtons.OK,MessageBoxIcon.Information);return;}
        if(!File.Exists(source.Text)){MessageBox.Show(this,"Open or download a compatible ZIP first.");return;}
        string path=ZipPath();
        string? qemuDir=null;
        if(MessageBox.Show(this,"Use a custom QEMU installation directory? Choose No for automatic detection.","QEMU directory",MessageBoxButtons.YesNo,MessageBoxIcon.Question)==DialogResult.Yes){
            using var folder=new FolderBrowserDialog{Description="Directory containing qemu-system-x86_64.exe and qemu-img.exe"};
            if(folder.ShowDialog(this)!=DialogResult.OK)return;
            qemuDir=folder.SelectedPath;
        }
        string? qemu=qemuDir;
        Work("Running the selected ZIP in Virtual Lab (no physical disk or EFI writes)",async()=>{
            string results=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"TabletOS","VM-results",DateTime.UtcNow.ToString("yyyyMMdd-HHmmss")+"-"+Guid.NewGuid().ToString("N")[..8]);
            Directory.CreateDirectory(results);
            string script=Path.Combine(Path.GetTempPath(),"TabletOS-VirtualLab-"+Guid.NewGuid().ToString("N")+".py");
            try{
                using(var embedded=typeof(Installer).Assembly.GetManifestResourceStream("TabletOS.VirtualLab.py")??throw new InvalidDataException("Missing embedded Virtual Lab"))
                using(var output=new FileStream(script,FileMode.CreateNew,FileAccess.Write,FileShare.None)){embedded.CopyTo(output);}
                ProcessStartInfo Setup(string exe,bool py){
                    var si=new ProcessStartInfo(exe){UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true};
                    if(py)si.ArgumentList.Add("-3");si.ArgumentList.Add("-u");si.ArgumentList.Add(script);si.ArgumentList.Add(path);
                    si.ArgumentList.Add("--seconds");si.ArgumentList.Add("0");si.ArgumentList.Add("--output");si.ArgumentList.Add(results);
                    if(qemu!=null){si.ArgumentList.Add("--qemu-dir");si.ArgumentList.Add(qemu);}return si;
                }
                Process? process;
                try{process=Process.Start(Setup("py.exe",true));}
                catch(Win32Exception){process=Process.Start(Setup("python.exe",false));}
                using var child=process??throw new IOException("Cannot start Python 3; install Python and QEMU first");
                Append("Virtual Lab results: "+results);
                async Task Pump(StreamReader reader){string? line;while((line=await reader.ReadLineAsync())!=null)Append(line);}
                var stdout=Pump(child.StandardOutput);var stderr=Pump(child.StandardError);
                try{await child.WaitForExitAsync(OperationCancel.Token);await Task.WhenAll(stdout,stderr);}
                catch(OperationCanceledException){try{if(!child.HasExited)child.Kill(true);}catch(Exception e){Append("WARNING: cannot stop VM process: "+e.Message);}await child.WaitForExitAsync();await Task.WhenAll(stdout,stderr);throw;}
                Append("VM exited: "+child.ExitCode+". Inspect report.json and screen.png in "+results);
                if(child.ExitCode!=0)Append("VM ended before all diagnostic gates passed (or the user closed it). No physical device modified.");
            }finally{try{File.Delete(script);}catch(IOException e){Append("Temporary script cleanup: "+e.Message);}}
        });
    }
    void ValidatePackage(){string path=ZipPath();Work("Validating package (no device writes)",()=>{using var p=new Package(path);p.Validate(Append);});}
    void ExportImage(){string path=ZipPath();using var dialog=new SaveFileDialog{Filter="Raw disk image (*.img)|*.img",FileName="TabletOS-Miix300-SD.img",OverwritePrompt=true};if(dialog.ShowDialog(this)!=DialogResult.OK)return;string dest=dialog.FileName;Checks.Require(!File.Exists(dest),"Choose a new file on a different drive than the target SD");Work("Exporting raw image with streaming verification (no physical disk write)",()=>{using var p=new Package(path);string tmp=dest+".partial-"+Guid.NewGuid().ToString("N");try{using(var output=new FileStream(tmp,FileMode.CreateNew,FileAccess.Write,FileShare.None)){p.CopyRawTo((b,n)=>output.Write(b,0,n),Append,"Export");output.Flush(true);}OperationCancel.Check();File.Move(tmp,dest);Append("Export ready: "+dest+". Use a separate image writer on the spare SD, then Add / Repair TabletOS Boot with the SAME original ZIP. Do not boot or format the card before rEFInd verification.");}finally{if(File.Exists(tmp))File.Delete(tmp);}});}
    void CheckAccess(){Disk d=Selected();Work("Read-only SD diagnostics",()=>{Shell.Recheck(d);Append("Disk: "+d);foreach(var path in LockedDisk.TargetVolumes(d.Number,Append))Append("Volume: "+path);using var handle=new LockedDisk(d,false,Append);handle.ProbeRead();Append("Physical read handle OK. Write lock is checked separately before any write.");});}
    void Write(){string path=ZipPath();Disk d=Selected();Checks.Require(Shell.Admin,"Restart as Administrator");Work("Preparing SD write (no full image prescan)",()=>{using var p=new Package(path);Shell.Recheck(d);Checks.Require(d.Size>=p.M.Raw.Size,"Card is too small");if(!TypedConfirm(d)){Append("Cancelled; no disk write");return;}using var disk=new LockedDisk(d,true,Append);try{disk.WriteImage(p,Append);}catch(OperationCanceledException){Append("SD write/verification interrupted; do NOT boot this card. Rewrite the entire image.");throw;}catch(Exception e){throw new IOException("SD write/verification failed. The spare card may be incomplete; do NOT boot it or add its rEFInd entry. "+e.Message,e);}Append("SD complete. Safely remove it. Next use Add / Repair TabletOS Boot on the Miix itself.");});}
    void InstallRefind(){string path=ZipPath();Disk d=Selected();Checks.Require(Shell.Admin,"Restart as Administrator");Work("Checking exact new SD and internal Miix EFI",()=>{using var p=new Package(path);Append(p.Description);p.ValidateBootKit(Append);Refind.Install(p,d,Append,Confirm);});}
    void PickTools(){using var f=new FolderBrowserDialog{Description="Select official Android platform-tools folder"};if(f.ShowDialog(this)==DialogResult.OK)tools.Text=f.SelectedPath;}
    void Diagnose(){string folder=tools.Text;Checks.Require(File.Exists(Path.Combine(folder,"adb.exe"))&&File.Exists(Path.Combine(folder,"fastboot.exe")),"Select the official platform-tools folder first");Work("Read-only Android diagnostics",()=>{
        string adb=Path.Combine(folder,"adb.exe"), fast=Path.Combine(folder,"fastboot.exe");string output=Shell.Run(adb,new[]{"devices","-l"},false);Append(output);string f=Shell.Run(fast,new[]{"devices"},false);Append(f);
        var ids=output.Split('\n').Select(l=>l.Trim().Split((char[]?)null,StringSplitOptions.RemoveEmptyEntries)).Where(x=>x.Length>=2&&x[1]=="device").Select(x=>x[0]).ToArray();if(ids.Length==1){foreach(var key in new[]{"ro.product.model","ro.product.device","ro.build.version.release","ro.boot.verifiedbootstate","ro.boot.flash.locked","ro.boot.slot_suffix"})Append(key+": "+Shell.Run(adb,new[]{"-s",ids[0],"shell","getprop",key},false).Trim());Append(Shell.Run(adb,new[]{"-s",ids[0],"shell","uname","-a"},false));}
        var fastIds=f.Split('\n').Select(l=>l.Trim().Split((char[]?)null,StringSplitOptions.RemoveEmptyEntries)).Where(x=>x.Length>=2&&x[1]=="fastboot").Select(x=>x[0]).ToArray();if(fastIds.Length==1){foreach(var key in new[]{"product","unlocked","current-slot"})Append(Shell.Run(fast,new[]{"-s",fastIds[0],"getvar",key},false));}Append("No flash/unlock/reboot commands issued. Logs may contain device serial numbers.");});}
}
static class SelfTest {
    public static int Run(string logPath){var lines=new List<string>();try{
        void Test(bool ok,string name){if(!ok)throw new Exception("FAIL: "+name);lines.Add("PASS: "+name);}
        var safe=new Disk(9,"USB SD","serial","unique","path","USB",32L<<30,512,false,false,false,false,false);
        Test(safe.Eligible,"USB eligible");Test((safe with{Bus="SD"}).Eligible,"SD eligible");
        foreach(var d in new[]{safe with{Boot=true},safe with{System=true},safe with{Protected=true},safe with{ReadOnly=true},safe with{Offline=true},safe with{Bus="MMC"},safe with{Bus="NVMe"},safe with{Sector=4096},safe with{Path=""},safe with{Size=1024}})Test(!d.Eligible,"protected/unsupported disk rejected: "+d);
        Test(LockedDisk.RetryableLockError(32)&&LockedDisk.RetryableLockError(5)&&!LockedDisk.RetryableLockError(1)&&!LockedDisk.RetryableLockError(50),"bounded lock retry classification");
        // Exercise the real PowerShell query with mocked Storage cmdlets; no device access.
        const string mockedStorage="""
function Get-Disk { param([int]$Number) [pscustomobject]@{PartitionStyle=$script:style} }
function Get-Partition { [CmdletBinding()]param() [pscustomobject]@{DiskNumber=0;IsBoot=$true;IsSystem=$true}; if($script:targetPartition){[pscustomobject]@{DiskNumber=9;IsBoot=$false;IsSystem=$false;AccessPaths=@($script:guid);DriveLetter='E'}} }
function Get-Volume { [CmdletBinding()]param($Partition) [pscustomobject]@{Path=$script:guid} }
$script:guid='\\?\Volume{12345678-1234-1234-1234-123456789abc}\'
""";
        foreach(string style in new[]{"RAW","GPT","MBR"}){
            var paths=Shell.ParseVolumePaths(Shell.PS(mockedStorage+"\n$script:style='"+style+"'; $script:targetPartition=$false\n"+Shell.VolumeQuery(9)));
            Test(paths.Length==0,"zero target partitions accepted: "+style);
        }
        var mockedPaths=Shell.ParseVolumePaths(Shell.PS(mockedStorage+"\n$script:style='GPT'; $script:targetPartition=$true\n"+Shell.VolumeQuery(9)));
        Test(mockedPaths.Length==1&&mockedPaths[0].StartsWith(@"\\?\Volume{"),"mounted target GUID returned once");
        bool storageRejected=false;try{Shell.PS(mockedStorage+"\n$script:style='RAW'; function Get-Partition { [CmdletBinding()]param() throw 'Provider failed' }\n"+Shell.VolumeQuery(9));}catch(IOException e){storageRejected=e.Message.Contains("Provider failed");}Test(storageRejected,"storage provider failures remain fatal");
        // Exercise the real alignment planner and native buffer without any device handles.
        Test(AlignedDiskIO.PlanRead(8192,512,512)==(0L,4096,512),"GPT header aligned read window");
        Test(AlignedDiskIO.PlanRead(8192,1024,512)==(0L,4096,1024),"GPT entries aligned read window");
        Test(AlignedDiskIO.PlanRead(8192,5120,1024)==(4096L,4096,1024),"EXT4 superblock aligned read window");
        Test(AlignedDiskIO.PlanRead(8704,8192,512)==(8192L,512,0),"partial physical tail bounded");
        Test(AlignedDiskIO.PlanRead(2L<<20,512,1<<20)==(0L,(1<<20)+4096,512),"unaligned large read fits buffer");
        bool invalidRange=false;try{AlignedDiskIO.PlanRead(8192,8192,512);}catch(InvalidDataException){invalidRange=true;}Test(invalidRange,"out-of-bounds raw read rejected");
        invalidRange=false;try{AlignedDiskIO.PlanRead(8192,1,512);}catch(InvalidDataException){invalidRange=true;}Test(invalidRange,"unaligned logical request rejected");
        using(var nativeIo=new AlignedDiskIO()){
            var fixture=Enumerable.Range(0,8704).Select(i=>(byte)((i*17+i/512)%251)).ToArray();
            void MockRead(long offset,IntPtr ptr,int count){Test(ptr.ToInt64()%4096==0,"native pointer page aligned");Marshal.Copy(fixture,(int)offset,ptr,count);}
            foreach(var request in new[]{(Offset:512L,Count:512),(Offset:1024L,Count:512),(Offset:5120L,Count:1024),(Offset:8192L,Count:512)}){
                var readback=new byte[request.Count];nativeIo.ReadInto(fixture.Length,request.Offset,readback,readback.Length,MockRead,_=>{});
                Test(readback.SequenceEqual(fixture.AsSpan((int)request.Offset,request.Count).ToArray()),"exact requested bytes from aligned read");
            }
            int calls=0;var exact=new byte[512];nativeIo.ReadInto(fixture.Length,512,exact,exact.Length,(offset,ptr,count)=>{calls++;if(count!=512)throw new Win32Exception(87);MockRead(offset,ptr,count);},_=>{});
            Test(calls==2&&exact.SequenceEqual(fixture.AsSpan(512,512).ToArray()),"logical-sector fallback after Win32 87");
            bool failedRead=false;try{nativeIo.ReadInto(fixture.Length,512,exact,exact.Length,(_,_,_)=>throw new Win32Exception(87),_=>{});}catch(Win32Exception e){failedRead=e.NativeErrorCode==87;}Test(failedRead,"persistent read failure remains fatal");
            var writeBytes=fixture.AsSpan(0,512).ToArray();nativeIo.WriteFrom(writeBytes,512,(ptr,count)=>{var received=new byte[count];Marshal.Copy(ptr,received,0,count);Test(ptr.ToInt64()%4096==0&&count==512&&received.SequenceEqual(writeBytes),"aligned write buffer preserves exact data and length");});
        }
        // A system EFI volume mounted by mountvol /s can have no MSFT drive letter.
        // Test actual physical extent decoding and the production Storage query with mock cmdlets.
        var espBytes=new byte[32];BitConverter.GetBytes(1U).CopyTo(espBytes,0);BitConverter.GetBytes(0U).CopyTo(espBytes,8);
        BitConverter.GetBytes(1048576L).CopyTo(espBytes,16);BitConverter.GetBytes(260L*1048576).CopyTo(espBytes,24);
        var espExtent=LockedDisk.ParseSingleEspExtent(espBytes,espBytes.Length);
        Test(espExtent==new VolumeExtent(0,1048576L,260L*1048576),"native EFI extent identifies disk offset and size");
        const string mockEsp="""
function Get-Partition { [CmdletBinding()]param([string]$DriveLetter) if($PSBoundParameters.ContainsKey('DriveLetter')){[pscustomobject]@{DiskNumber=0;IsBoot=$true};return}; [pscustomobject]@{DiskNumber=0;Offset=1048576L;Size=272629760L;IsSystem=$true;GptType='{c12a7328-f81f-11d2-ba4b-00a0c93ec93b}';Guid='{d1e560a0-0d0e-4bb2-ab42-34dc86970732}';DriveLetter=$null}; [pscustomobject]@{DiskNumber=0;Offset=273678336L;Size=16777216L;IsSystem=$false}; [pscustomobject]@{DiskNumber=9;Offset=1048576L;Size=272629760L;IsSystem=$false;DriveLetter='Z'} }
function Get-Disk { [CmdletBinding()]param([int]$Number) [pscustomobject]@{Number=$Number;IsSystem=($Number -eq 0);IsBoot=($Number -eq 0);IsReadOnly=$false;IsOffline=$false;BusType='SD'} }
""";
        var espIdentity=Shell.ParseEspIdentity(Shell.PS(mockEsp+"\n"+Shell.EspPartitionQuery(espExtent)));
        var windowsExtent=new VolumeExtent(0,300L*1048576,27L*1024*1048576);
        Shell.RequireInternalEsp(espExtent,espIdentity,safe.Number,windowsExtent);
        Test(espIdentity.Number==0&&espIdentity.Offset==espExtent.Offset,"hidden ESP with no drive letter resolved by physical extent");
        Test(Guid.Parse(espIdentity.PartitionGuid!)==Guid.Parse("d1e560a0-0d0e-4bb2-ab42-34dc86970732"),"physical ESP GPT unique partition GUID resolved");
        Test(espIdentity.Bus=="SD"&&espIdentity.WindowsDiskNumber==0&&espIdentity.DiskBoot,"Miix internal eMMC reported as SD accepted on Windows disk");
        Shell.RequireInternalEsp(espExtent,espIdentity with{Bus="MMC"},safe.Number,windowsExtent);
        Test(true,"MMC internal eMMC still accepted");
        foreach(var advisory in new[]{espIdentity with{IsSystem=false},espIdentity with{DiskSystem=false},espIdentity with{DiskBoot=false},espIdentity with{IsSystem=false,DiskSystem=false,DiskBoot=false}}){
            Shell.RequireInternalEsp(espExtent,advisory,safe.Number,windowsExtent);Test(true,"missing Storage boot flags accepted only with independent native Windows extent");
        }
        Shell.RequireInternalEsp(espExtent,espIdentity with{Bus="Unknown",IsSystem=false,DiskSystem=false,DiskBoot=false},safe.Number,windowsExtent);
        Test(true,"known Miix geometry allows unknown bus metadata");
        Test(!(safe with{Number=0,Bus="SD",Boot=true,System=true,Protected=true}).Eligible,"internal eMMC reported as SD is NEVER eligible for raw image write");
        bool espRejected=false;try{Shell.PS(mockEsp+"\n"+Shell.EspPartitionQuery(espExtent with{Offset=2097152}));}catch(IOException e){espRejected=e.Message.Contains("matches: 0");}Test(espRejected,"missing EFI partition remains fatal");
        espRejected=false;try{LockedDisk.ParseSingleEspExtent(espBytes,24);}catch(InvalidDataException){espRejected=true;}Test(espRejected,"truncated EFI extent rejected");
        var multiEsp=new byte[56];espBytes.CopyTo(multiEsp,0);BitConverter.GetBytes(2U).CopyTo(multiEsp,0);
        espRejected=false;try{LockedDisk.ParseSingleEspExtent(multiEsp,56);}catch(InvalidDataException){espRejected=true;}Test(espRejected,"spanned EFI volume rejected");
        foreach(var badEsp in new[]{espIdentity with{Number=9},espIdentity with{Offset=0},espIdentity with{Size=1},espIdentity with{Type="other"},espIdentity with{Bus="USB"},espIdentity with{WindowsDiskNumber=9},espIdentity with{DiskReadOnly=true},espIdentity with{DiskOffline=true}}){
            espRejected=false;try{Shell.RequireInternalEsp(espExtent,badEsp,safe.Number,windowsExtent);}catch(InvalidDataException){espRejected=true;}Test(espRejected,"invalid EFI metadata rejected: "+badEsp);
        }
        espRejected=false;try{Shell.RequireInternalEsp(espExtent,espIdentity,0,windowsExtent);}catch(InvalidDataException){espRejected=true;}Test(espRejected,"selected SD cannot be used as EFI even if metadata matches");
        espRejected=false;try{Shell.RequireInternalEsp(new VolumeExtent(9,espExtent.Offset,espExtent.Length),espIdentity with{Number=9,Bus="SD",WindowsDiskNumber=0},10,windowsExtent);}catch(InvalidDataException e){espRejected=e.Message.Contains("not on the running Windows disk");}Test(espRejected,"other SD disk rejected even with forged system flags");
        foreach(var badWindows in new[]{windowsExtent with{DiskNumber=9},windowsExtent with{Offset=espExtent.Offset},windowsExtent with{Length=0}}){
            espRejected=false;try{Shell.RequireInternalEsp(espExtent,espIdentity with{DiskBoot=false},safe.Number,badWindows);}catch(InvalidDataException){espRejected=true;}Test(espRejected,"wrong/overlapping native Windows extent rejected even with advisory flags");
        }
        espRejected=false;try{var different=espExtent with{Length=300L*1048576};Shell.RequireInternalEsp(different,espIdentity with{Bus="Unknown",Size=different.Length},safe.Number,windowsExtent with{Offset=400L*1048576});}catch(InvalidDataException){espRejected=true;}Test(espRejected,"unknown bus with non-Miix geometry rejected");
        InstallerUpdates.SelfTest(Test);
        ReleaseCatalogueTests.SelfTest(Test);
        StageRecovery.SelfTest(Test);
        OperationCancel.SelfTest(Test);
        EfiCommit.SelfTest(Test);
        EfiReplacement.SelfTest(Test);
        var emptyMap=new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        Test(LockedDisk.CheckNativeMap(Array.Empty<string>(),emptyMap).Length==0,"blank card no native volumes");
        var mapped=new HashSet<string>(mockedPaths,StringComparer.OrdinalIgnoreCase);
        Test(LockedDisk.CheckNativeMap(Array.Empty<string>(),mapped).Length==1,"native-only volume still requires lock");
        storageRejected=false;try{LockedDisk.CheckNativeMap(mockedPaths,emptyMap);}catch(InvalidDataException){storageRejected=true;}Test(storageRejected,"volume map disagreement blocks write");
        var extent=new byte[56];BitConverter.GetBytes(2U).CopyTo(extent,0);BitConverter.GetBytes(0U).CopyTo(extent,8);BitConverter.GetBytes(9U).CopyTo(extent,32);
        Test(LockedDisk.ParseExtentDisks(extent,56).SequenceEqual(new uint[]{0,9}),"native volume extent structure");
        Test(!LockedDisk.IsTargetVolume(new uint[]{0},9)&&LockedDisk.IsTargetVolume(new uint[]{9},9),"native volume physical identity");
        storageRejected=false;try{LockedDisk.IsTargetVolume(new uint[]{0,9},9);}catch(InvalidDataException){storageRejected=true;}Test(storageRejected,"spanned system and target volume rejected");
        storageRejected=false;try{LockedDisk.ParseExtentDisks(extent,32);}catch(InvalidDataException){storageRejected=true;}Test(storageRejected,"truncated extent response rejected");
        Test(!safe.Same(safe with{Serial="changed"}),"replug identity mismatch");Test(!safe.Same(safe with{Size=64L<<30}),"size change rejected");
        var slot="552de311-18a7-45f8-a4c8-340898ac8995-6.12.118+deb13-amd64-0123456789ab";var original="# Existing\r\nscanfor internal,external # preserve\r\nmenuentry \"Ubuntu\" {\r\n  loader /EFI/ubuntu/grubia32.efi\r\n}\r\n";var next=Checks.RenderRefind(original,slot);
        Test(next.Contains("scanfor internal,external,manual # preserve\r\n"),"scanfor manual preserved");Test(next.Contains("menuentry \"Ubuntu\""),"Ubuntu preserved");Test(next.Contains(@"\EFI\TabletOS\"+slot+@"\grubia32.efi"),"IA32 chainloader stanza");Test(Checks.RenderRefind(next,slot)==next,"rEFInd idempotence");
        var guid=Guid.Parse("d1e560a0-0d0e-4bb2-ab42-34dc86970732");var compat=Checks.RenderCompatRefind(next,slot,guid);var shortName=Checks.CompatLoaderName(slot);
        Test(System.Text.RegularExpressions.Regex.IsMatch(shortName,@"^[0-9A-F]{8}\.EFI$"),"short 8.3-compatible loader filename");
        Test(compat.Contains("volume "+guid.ToString("D")+"\r\n    loader "+@"\EFI\TOSBOOT\"+shortName),"compatibility stanza uses explicit ESP and short path");
        Test(compat.StartsWith(next)&&Checks.RenderCompatRefind(compat,slot,guid)==compat,"legacy config preserved and compatibility stanza idempotent");
        Test(Checks.RenderCompatRefind(original,slot,null).Contains(@"\EFI\TOSBOOT\"+shortName),"compatibility entry works without reported ESP GUID");
        Test(Checks.CompatLoaderName(slot)!=Checks.CompatLoaderName(slot+"x"),"different boot slots get different short loader names");
        bool rejectCompat=false;try{Checks.RenderCompatRefind(next+"# BEGIN TABLETOS-COMPAT "+slot+"\n",slot,guid);}catch(InvalidDataException){rejectCompat=true;}Test(rejectCompat,"partial compatibility stanza rejected");
        foreach(var nl in new[]{"\r\n","\n"}){
            var orig=original.Replace("\r\n",nl);var legacy=Checks.RenderRefind(orig,slot);var previous=Checks.RenderCompatRefind(legacy,slot,guid);
            var repaired=Checks.RenderRepairRefind(previous,slot,guid);var repairName=Checks.RepairLoaderName(slot);
            Test(System.Text.RegularExpressions.Regex.IsMatch(repairName,@"^R[0-9A-F]{7}\.EFI$"),"distinct short repair alias");
            Test(repaired.Contains("volume "+guid.ToString("D")+nl+"    loader "+@"\EFI\TOSBOOT\"+repairName)&&!repaired.Contains("# BEGIN TABLETOS-COMPAT "+slot)&&!repaired.Contains("# BEGIN TABLETOS "+slot),"repair migrates both old entries");
            Test(repaired==Checks.RenderRepairRefind(repaired,slot,guid)&&repaired.Contains("menuentry \"Ubuntu\"")&&repaired.Contains("scanfor internal,external,manual # preserve"+nl),"repair idempotent and preserves other entries");
            Test(Checks.RenderRepairRefind(Checks.RenderCompatRefind(orig,slot,null),slot,guid).Contains("volume "+guid.ToString("D")),"upgrade compatibility entry without GUID");
            Test(Checks.RenderRepairRefind(orig,slot,null).Contains(@"\EFI\TOSBOOT\"+repairName),"same ESP fallback without GUID");
            bool malformed=false;try{Checks.RenderRepairRefind(previous.Replace("ostype Linux","ostype Windows"),slot,guid);}catch(InvalidDataException){malformed=true;}Test(malformed,"reject modified old boot entry");
        }
        var testLoader=new byte[4096];testLoader[0]=77;testLoader[1]=90;BitConverter.GetBytes(128).CopyTo(testLoader,60);testLoader[128]=80;testLoader[129]=69;testLoader[132]=76;testLoader[133]=1;
        BitConverter.GetBytes((ushort)224).CopyTo(testLoader,148);BitConverter.GetBytes((ushort)0x10b).CopyTo(testLoader,152);BitConverter.GetBytes((ushort)10).CopyTo(testLoader,220);
        using(var validLoader=new MemoryStream(testLoader))Checks.VerifyIa32Loader(validLoader);Test(true,"valid EFI application header");
        bool badLoader=false;try{Checks.VerifyIa32Loader(new MemoryStream(testLoader[..100]));}catch(InvalidDataException){badLoader=true;}Test(badLoader,"truncated EFI rejected");
        testLoader[220]=3;badLoader=false;try{Checks.VerifyIa32Loader(new MemoryStream(testLoader));}catch(InvalidDataException){badLoader=true;}Test(badLoader,"non EFI subsystem rejected");
        bool reject=false;try{Checks.RenderRefind("# BEGIN TABLETOS "+slot+"\n",slot);}catch(InvalidDataException){reject=true;}Test(reject,"incomplete marker rejected");Test(Refind.IsMiix("LENOVO 80NR MIIX 300-10IBY"),"Miix model accepted");Test(!Refind.IsMiix("LENOVO MIIX 310"),"other device refused");
        string sha=new string('a',64);
        var oldReleaseKey=GitHub.MiixReleaseKey("miix-v0.4.0-999999-1");
        var newReleaseKey=GitHub.MiixReleaseKey("miix-v0.5.3-123-1");
        var retryReleaseKey=GitHub.MiixReleaseKey("miix-v0.5.3-123-2");
        Test(oldReleaseKey.HasValue&&newReleaseKey.HasValue&&retryReleaseKey.HasValue&&newReleaseKey.Value.CompareTo(oldReleaseKey.Value)>0&&retryReleaseKey.Value.CompareTo(newReleaseKey.Value)>0,"new image versions and retry builds sort after old ones");
        Test(!GitHub.MiixReleaseKey("ota-v0.5.3").HasValue&&!GitHub.MiixReleaseKey("miix-v0.4.0-0-1").HasValue,"unrelated or invalid release tags rejected");
        var release=new ReleaseIndex(1,"MIIX-300-10IBY","0.4.0",3,sha,new[]{new ReleasePart("TabletOS-Miix.zip.part001",1,sha),new ReleasePart("TabletOS-Miix.zip.part002",2,sha)});
        GitHub.ValidateIndex(release);Test(true,"public release chunk index accepted");
        reject=false;try{GitHub.ValidateIndex(release with{Size=4});}catch(InvalidDataException){reject=true;}Test(reject,"wrong total release size refused");
        reject=false;try{GitHub.ValidateIndex(release with{Parts=new[]{new ReleasePart("../other",3,sha)}});}catch(InvalidDataException){reject=true;}Test(reject,"unexpected release part name refused");
        // Tiny synthetic GPT/ext4-shaped fixture for the one-pass verifier; not a boot image.
        var image=new byte[8192];const int rootStart=2048, rootLen=4096;
        var rootId=Guid.Parse("552de311-18a7-45f8-a4c8-340898ac8995");
        Encoding.ASCII.GetBytes("EFI PART").CopyTo(image,512);BitConverter.GetBytes((ulong)(image.Length/512-1)).CopyTo(image,544);BitConverter.GetBytes(2UL).CopyTo(image,584);BitConverter.GetBytes(128U).CopyTo(image,596);
        Guid.Parse("0fc63daf-8483-4772-8e79-3d69d8477de4").ToByteArray().CopyTo(image,1152);BitConverter.GetBytes((ulong)(rootStart/512)).CopyTo(image,1184);BitConverter.GetBytes((ulong)((rootStart+rootLen)/512-1)).CopyTo(image,1192);
        image[rootStart+1024+56]=0x53;image[rootStart+1024+57]=0xef;Convert.FromHexString(rootId.ToString("N")).CopyTo(image,rootStart+1024+104);
        var spec=new RawSpec(image.Length,Checks.Hash(image),rootStart,rootLen,Checks.Hash(image.AsSpan(rootStart,rootLen).ToArray()));
        // Fast rEFInd identity check must never read the whole root partition.
        int quickBytes=0,quickCalls=0;void QuickRead(long off,byte[] buf,int count){quickBytes+=count;quickCalls++;Buffer.BlockCopy(image,checked((int)off),buf,0,count);}
        LockedDisk.CheckRootIdentity(image.Length,spec,rootId.ToString("D"),QuickRead,_=>{});
        Test(quickBytes==2048&&quickCalls==3,"quick SD identity reads only 2048 metadata bytes");
        image[rootStart+rootLen-1]^=1;
        LockedDisk.CheckRootIdentity(image.Length,spec,rootId.ToString("D"),QuickRead,_=>{});
        Test(true,"changed filesystem contents allowed by identity-only check");image[rootStart+rootLen-1]^=1;
        reject=false;try{LockedDisk.CheckRootIdentity(image.Length,spec,"00000000-0000-0000-0000-000000000000",QuickRead,_=>{});}catch(InvalidDataException){reject=true;}Test(reject,"quick SD identity rejects wrong UUID");
        image[512]^=1;reject=false;try{LockedDisk.CheckRootIdentity(image.Length,spec,rootId.ToString("D"),QuickRead,_=>{});}catch(InvalidDataException){reject=true;}image[512]^=1;Test(reject,"quick SD identity rejects invalid GPT");
        image[rootStart+1024+56]^=1;reject=false;try{LockedDisk.CheckRootIdentity(image.Length,spec,rootId.ToString("D"),QuickRead,_=>{});}catch(InvalidDataException){reject=true;}image[rootStart+1024+56]^=1;Test(reject,"quick SD identity rejects wrong filesystem magic");
        using(var input=new MemoryStream(image))using(var capturedImage=new MemoryStream()){Package.CopyVerifiedRaw(input,spec,rootId.ToString("D"),(b,n)=>capturedImage.Write(b,0,n),_=>{},"Test");Test(capturedImage.ToArray().SequenceEqual(image),"streamed bytes verified without prescan");}
        var damaged=(byte[])image.Clone();damaged[^1]^=1;reject=false;try{using var input=new MemoryStream(damaged);Package.CopyVerifiedRaw(input,spec,rootId.ToString("D"),null,_=>{},"Test");}catch(InvalidDataException){reject=true;}Test(reject,"streamed corrupt raw image rejected");
        reject=false;try{using var input=new MemoryStream(image);Package.CopyVerifiedRaw(input,spec,Guid.NewGuid().ToString("D"),null,_=>{},"Test");}catch(InvalidDataException){reject=true;}Test(reject,"wrong root UUID rejected during streaming");
        var bytes=Encoding.UTF8.GetBytes(new string('t',1000000));using var packed=new MemoryStream();using(var z=new CompressionStream(packed,3))z.Write(bytes);using var packedInput=new MemoryStream(packed.ToArray());using(var z=new DecompressionStream(packedInput))using(var decoded=new MemoryStream()){z.CopyTo(decoded);Test(Checks.Hash(decoded.ToArray())==Checks.Hash(bytes),"Zstd stream round trip");}
        var temp=Path.Combine(Path.GetTempPath(),Guid.NewGuid()+".zip");try{using(var f=File.Create(temp))using(var z=new ZipArchive(f,ZipArchiveMode.Create)){var e=z.CreateEntry("../../bad");using var s=e.Open();s.WriteByte(1);}reject=false;try{using var p=new Package(temp);}catch(InvalidDataException){reject=true;}Test(reject,"unsafe ZIP path refused");}finally{File.Delete(temp);}
        lines.Add("PASS: no physical disks or EFI touched by tests");File.WriteAllLines(logPath,lines);return 0;
    }catch(Exception e){lines.Add(e.ToString());File.WriteAllLines(logPath,lines);return 1;}}
}
