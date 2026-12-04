namespace TabletOS;
// One ambient cancellation token per background operation. No process/thread aborts.
// A short critical section suppresses cancellation only while completing/rolling back
// a committed write or releasing resources. The original request remains pending.
static class OperationCancel {
    static readonly AsyncLocal<CancellationToken> current=new();
    internal static CancellationToken Token=>current.Value;
    internal static void Check()=>Token.ThrowIfCancellationRequested();
    sealed class Scope:IDisposable {
        readonly CancellationToken previous; bool disposed;
        internal Scope(CancellationToken token){previous=current.Value;current.Value=token;}
        public void Dispose(){if(!disposed){disposed=true;current.Value=previous;}}
    }
    internal static IDisposable Use(CancellationToken token)=>new Scope(token);
    internal static IDisposable FinishSafely()=>new Scope(CancellationToken.None);
    internal static void Copy(Stream input,Stream output){
        var b=new byte[1024*1024];
        while(true){Check();int n=input.Read(b,0,b.Length);Check();if(n==0)return;output.Write(b,0,n);}
    }
    // ResponseHeadersRead does not apply HttpClient.Timeout to body reads.
    internal static async Task<int> ReadHttp(Stream input,Memory<byte> buffer){
        using var idle=CancellationTokenSource.CreateLinkedTokenSource(Token);
        idle.CancelAfter(TimeSpan.FromSeconds(60));
        try{return await input.ReadAsync(buffer,idle.Token).ConfigureAwait(false);}
        catch(OperationCanceledException) when(!Token.IsCancellationRequested){throw new TimeoutException("No HTTP data for 60 seconds. Retry the download.");}
    }
    internal static void Delay(int milliseconds){if(Token.WaitHandle.WaitOne(milliseconds))Check();}
    internal static void SelfTest(Action<bool,string> test){
        using var requested=new CancellationTokenSource();
        using(Use(requested.Token)){
            test(Token==requested.Token,"operation token installed");
            requested.Cancel();bool cancelled=false;
            try{Check();}catch(OperationCanceledException){cancelled=true;}
            test(cancelled,"cancellation checkpoint stops operation");
            using(FinishSafely()){Check();test(!Token.CanBeCanceled,"critical commit/cleanup runs despite cancellation");}
            test(Token.IsCancellationRequested,"cancellation request restored after critical section");
            using var source=new MemoryStream(new byte[8]);using var destination=new MemoryStream();cancelled=false;
            try{Copy(source,destination);}catch(OperationCanceledException){cancelled=true;}
            test(cancelled&&destination.Length==0,"cancelled copy writes no new bytes");
            cancelled=false;try{ReadHttp(source,new byte[8]).GetAwaiter().GetResult();}catch(OperationCanceledException){cancelled=true;}
            test(cancelled,"HTTP read observes cancellation");
            cancelled=false;try{Checks.Hash(source);}catch(OperationCanceledException){cancelled=true;}
            test(cancelled,"stream hash observes cancellation");
        }
        test(!Token.CanBeCanceled,"cancellation does not leak to next operation");
        // Exercise the real child process wait without touching disks or EFI.
        using(var childCancel=new CancellationTokenSource(TimeSpan.FromMilliseconds(500)))using(Use(childCancel.Token)){
            var elapsed=System.Diagnostics.Stopwatch.StartNew();bool cancelled=false;
            try{Shell.PS("Start-Sleep -Seconds 30");}catch(OperationCanceledException){cancelled=true;}
            test(cancelled&&elapsed.Elapsed<TimeSpan.FromSeconds(15),"hung diagnostic child cancellation returns promptly");
        }
        using var running=new CancellationTokenSource();using(Use(running.Token)){
            using var source=new MemoryStream(new byte[]{1,2,3});using var destination=new MemoryStream();Copy(source,destination);
            test(destination.ToArray().SequenceEqual(new byte[]{1,2,3}),"uncancelled copy preserves bytes");
            test(Checks.Hash(destination.ToArray())==Checks.Hash(new MemoryStream(destination.ToArray())),"stream hash unchanged");
        }
    }
}
