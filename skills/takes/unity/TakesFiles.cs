#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;

/// <summary>
/// The .takes folder. All reading, parsing, writing and waiting for locked files happens on one background thread,
/// so a slow disk or a virus scanner never costs the game a frame.
/// </summary>
internal sealed class TakesFiles
{
    public const int PollMs = 250, BeatMs = 1500; // A beat waits for the next poll, so this plus PollMs stays under 2 s

    /// <summary>What changed on disk since the last look. Null or false means no news.</summary>
    public sealed class News
    {
        public bool First;
        public Dictionary<string, object> Round, Live, LastReply;
        public int? Cursor;
        public int Delivered;
    }

    struct Stamp
    {
        public long Time, Length;
        public bool Same(Stamp other) { return Time == other.Time && Length == other.Length; }
    }

    readonly string box, writer = Guid.NewGuid().ToString("N").Substring(0, 8);
    readonly object gate = new object();
    readonly AutoResetEvent wake = new AutoResetEvent(false);
    readonly Queue<Dictionary<string, object>> outbox = new Queue<Dictionary<string, object>>();
    readonly Stopwatch clock = Stopwatch.StartNew();
    Thread thread;
    News inbox;
    volatile bool hasNews, stopping, beat;
    string head, tail; // live.json around the value of "at"
    bool dirty, complained;
    Stamp roundStamp, cursorStamp;
    long nextPoll, nextBeat;

    public TakesFiles(string project) { box = Path.Combine(project, ".takes"); }

    // ---------- Game thread

    public void Start()
    {
        thread = new Thread(Run) { IsBackground = true, Name = "Takes files" };
        thread.Start();
    }

    public News Take()
    {
        if (!hasNews) return null;
        lock (gate) { var news = inbox; inbox = null; hasNews = false; return news; }
    }

    /// <summary>The heartbeat stops with the game, so a paused or frozen game does not look alive.</summary>
    public void Beat() { if (!beat) beat = true; }

    public void Publish(string beforeAt, string afterAt)
    {
        lock (gate) { head = beforeAt; tail = afterAt; dirty = true; }
        wake.Set();
    }

    public void Send(Dictionary<string, object> reply)
    {
        lock (gate) outbox.Enqueue(reply);
        wake.Set();
    }

    /// <summary>Delivers what is waiting, writes "at": 0 and ends the thread.</summary>
    public void Stop()
    {
        if (thread == null) return;
        stopping = true;
        wake.Set();
        if (!thread.Join(2000)) UnityEngine.Debug.LogWarning("Takes could not finish writing to " + box + " because something has the files locked.");
        thread = null;
    }

    // ---------- File thread

    void Run()
    {
        while (!Guard(First) && !stopping) wake.WaitOne(PollMs);
        while (!stopping)
        {
            Guard(Deliver);
            Guard(Heartbeat);
            if (clock.ElapsedMilliseconds >= nextPoll)
            {
                nextPoll = clock.ElapsedMilliseconds + PollMs;
                Guard(Poll);
            }
            wake.WaitOne(Math.Max(1, (int)(nextPoll - clock.ElapsedMilliseconds)));
        }
        Guard(Deliver);
        Guard(() => { lock (gate) if (head == null) return; Replace("live.json", head + "0" + tail); });
        foreach (var lost in outbox) UnityEngine.Debug.LogError("Takes could not save this answer. Copy it to your agent: " + TakesJson.Write(lost));
    }

    // A locked file or a full disk is tried again on the next pass. Nothing is thrown away.
    bool Guard(Action act)
    {
        try { act(); return true; }
        catch (Exception e)
        {
            if (!complained) UnityEngine.Debug.LogWarning("Takes cannot use " + box + " and keeps trying: " + e.Message);
            complained = true;
            return false;
        }
    }

    void Tell(Action<News> add)
    {
        lock (gate) { add(inbox ?? (inbox = new News())); hasNews = true; }
    }

    void First()
    {
        var live = TakesJson.ParseObject(ReadText("live.json"));
        List<string> lines;
        var last = LastReply(ReadText("replies.jsonl"), out lines);
        Poll();
        Tell(n => { n.First = true; n.Live = live; n.LastReply = last; });
    }

    void Poll()
    {
        var round = Changed("round.json", ref roundStamp);
        if (round != null) Tell(n => n.Round = round);
        var cursor = Changed("cursor.json", ref cursorStamp);
        if (cursor != null) Tell(n => n.Cursor = Seq(cursor));
    }

    // A file that does not parse keeps its old stamp, so it is read again on the next poll.
    Dictionary<string, object> Changed(string name, ref Stamp seen)
    {
        var info = new FileInfo(Path.Combine(box, name));
        if (!info.Exists) return null;
        var now = new Stamp { Time = info.LastWriteTimeUtc.Ticks, Length = info.Length };
        if (now.Same(seen)) return null;
        var json = TakesJson.ParseObject(ReadText(name));
        if (json != null) seen = now;
        return json;
    }

    string ReadText(string name)
    {
        try
        {
            string text = null;
            Retry(() =>
            {
                using (var file = new FileStream(Path.Combine(box, name), FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
                using (var reader = new StreamReader(file, new UTF8Encoding(false))) text = reader.ReadToEnd();
            });
            return text;
        }
        catch (FileNotFoundException) { return null; }
        catch (DirectoryNotFoundException) { return null; }
    }

    void Heartbeat()
    {
        string text;
        lock (gate)
        {
            if (head == null || !dirty && !(beat && clock.ElapsedMilliseconds >= nextBeat)) return;
            text = head + DateTimeOffset.UtcNow.ToUnixTimeMilliseconds().ToString(CultureInfo.InvariantCulture) + tail;
            dirty = false;
        }
        try { Replace("live.json", text); }
        catch { lock (gate) dirty = true; throw; }
        beat = false;
        nextBeat = clock.ElapsedMilliseconds + BeatMs;
    }

    void Replace(string name, string text)
    {
        Directory.CreateDirectory(box);
        var target = Path.Combine(box, name);
        var draft = target + "." + writer + ".tmp";
        try
        {
            File.WriteAllText(draft, text, new UTF8Encoding(false));
            Retry(() => Move(draft, target));
        }
        catch { try { File.Delete(draft); } catch (Exception) { } throw; }
    }

#if UNITY_EDITOR_WIN || UNITY_STANDALONE_WIN && !UNITY_EDITOR
    [System.Runtime.InteropServices.DllImport("kernel32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode, SetLastError = true)]
    static extern bool MoveFileExW(string from, string to, int flags);
    static void Move(string from, string to)
    {
        if (!MoveFileExW(from, to, 1)) // MOVEFILE_REPLACE_EXISTING
            throw new IOException("Windows error " + System.Runtime.InteropServices.Marshal.GetLastWin32Error() + " while replacing " + to);
    }
#else
    static void Move(string from, string to)
    {
        if (File.Exists(to)) File.Replace(from, to, null);
        else File.Move(from, to);
    }
#endif

    // Windows refuses to touch a file another process has open for a moment.
    void Retry(Action act)
    {
        for (var n = 0; ; n++)
        {
            try { act(); return; }
            catch (Exception e)
            {
                var locked = e is UnauthorizedAccessException || e is IOException && !(e is FileNotFoundException) && !(e is DirectoryNotFoundException);
                if (!locked || n >= 20) throw;
                Thread.Sleep(25);
            }
        }
    }

    void Deliver()
    {
        for (;;)
        {
            Dictionary<string, object> reply;
            lock (gate)
            {
                if (outbox.Count == 0) return;
                reply = outbox.Peek();
            }
            Directory.CreateDirectory(box);
            Retry(() => Append(reply));
            lock (gate) outbox.Dequeue();
            var seq = Seq(reply);
            Tell(n => n.Delivered = seq);
        }
    }

    void Append(Dictionary<string, object> reply)
    {
        using (var file = new FileStream(Path.Combine(box, "replies.jsonl"), FileMode.OpenOrCreate, FileAccess.ReadWrite, FileShare.Read))
        {
            List<string> lines;
            var last = LastReply(new StreamReader(file, new UTF8Encoding(false)).ReadToEnd(), out lines);
            reply["seq"] = last == null ? 1 : Seq(last) + 1;
            // A torn last line must not swallow this answer.
            var torn = lines.Count > 0 && lines[lines.Count - 1].Length > 0;
            var bytes = new UTF8Encoding(false).GetBytes((torn ? "\n" : "") + TakesJson.Write(reply) + "\n");
            file.Seek(0, SeekOrigin.End);
            file.Write(bytes, 0, bytes.Length);
            file.Flush(true);
        }
    }

    static Dictionary<string, object> LastReply(string text, out List<string> lines)
    {
        lines = new List<string>((text ?? "").Split('\n'));
        for (var i = lines.Count - 1; i >= 0; i--)
        {
            var reply = TakesJson.ParseObject(lines[i]);
            if (reply != null && Seq(reply) > 0) return reply;
        }
        return null;
    }

    public static int Seq(Dictionary<string, object> o)
    {
        var value = TakesRound.Get(o, "seq");
        if (value is int) return (int)value;
        return value is double && (double)value >= 1 && (double)value <= int.MaxValue && Math.Floor((double)value) == (double)value ? (int)(double)value : 0;
    }
}
#endif
