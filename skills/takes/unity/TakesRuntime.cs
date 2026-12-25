#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text;
using UnityEngine;

internal enum TakesChange
{
    Dials, RoundLanded, RoundRefused, RestartNeeded, Switched, Kept, Released, Amount,
    BlindStarted, BlindStopped, Picked, Answered, Delivered, AgentRead, Replayed, Captured
}

/// <summary>One thing the player can switch to. Letter is A to D, O for the original, Y for yours, or 1 to 4 in the blind test.</summary>
internal struct TakesSlot { public string Id, Letter, Name, Say; }

/// <summary>
/// Everything Takes knows while the game runs, without anything visible. An overlay reads the properties, calls the
/// actions and listens to Changed. Actions take effect at the end of the frame, in Tick, so no frame sees half a switch.
/// </summary>
internal sealed class TakesRuntime
{
    public const string Original = "original", Yours = "yours";
    public static readonly double[] Steps = { 0.4, 0.7, 1, 1.4, 1.8 };
    const double IdleAfter = 20; // Seconds without input after which nobody is playing
    const double StartGrace = 3, SettleGrace = 1; // Seconds a round may wait for dials that are not there yet

    static bool busyPanel, busyKeys;
    /// <summary>True while the panel has the keyboard, the pad modifier is held or the key that closed the panel is still down.</summary>
    public static bool Busy { get { return busyPanel || busyKeys; } }
    public static void SetBusyKeys(bool on) { busyKeys = on; }

    sealed class Pin { public string From; public double Amount = 1; }

    /// <summary>Where the player is. Hold is what they had before a round landed, until they switch for the first time.</summary>
    sealed class Place
    {
        public string Take = Original;
        public readonly Dictionary<string, Pin> Kept = new Dictionary<string, Pin>();
        public Dictionary<string, object> Hold;
    }

    sealed class Hidden { public string Id, Name; public Dictionary<string, object> Values; }

    /// <summary>A version the blind test has no room for. Twin is the entry that plays exactly the same, or null.</summary>
    public struct LeftOut { public string Name, Twin; }

    public sealed class SentAnswer
    {
        public string Action, Note;
        public double At;      // In the time passed to Tick. Not meaningful after a restart.
        public int Seq;        // 0 until it is on disk
        public bool Read;      // The agent has read it
        public Dictionary<string, object> Values; // Null after a restart
        public string Json;    // For copying by hand
    }

    /// <summary>What the blind test revealed. Most is the slot they spent the most time on with names on, or null.</summary>
    public sealed class Reveal
    {
        public string Id, Name; // Id is null when they picked their own mix
        public int Number, Released;
        public string Most;
        public string[] Names;  // What each number was
    }

    readonly TakesRegistry dials;
    readonly TakesFiles files;
    readonly string game, session = Guid.NewGuid().ToString("N").Substring(0, 6);
    readonly Dictionary<string, double> seconds = new Dictionary<string, double>();
    readonly List<TakesSlot> slots = new List<TakesSlot>();
    Place place = new Place();
    List<Hidden> blind;
    int blindAt;
    readonly List<LeftOut> leftOut = new List<LeftOut>();
    string most; // The slot they had spent the most time on when the blind test began
    Dictionary<string, object> candidate, saved, lastReply, memory, answered; // Answered has the originals of the last answer.
    readonly HashSet<string> idle = new HashSet<string>(); // Dials whose base value only repeats the original
    bool begun, loading = true, recheck, commit, publish, replay, again, hadMoment, captured;
    double now, inputAt = double.NaN, begunAt, lastNewDial, nextTend;
    int seen = -1, known, cursor;

    /// <summary>Returns 0 to n - 1. Never UnityEngine.Random, because that would change what the game rolls next.</summary>
    public Func<int, int> Random = new System.Random().Next;
    /// <summary>What happened, and the part it happened to if there is one.</summary>
    public event Action<TakesChange, string> Changed;

    public TakesRuntime(string project, string game, TakesRegistry dials)
    {
        this.game = game;
        this.dials = dials;
        files = new TakesFiles(project);
        Slots();
    }

    // ---------- State an overlay reads

    /// <summary>Null until a round lands.</summary>
    public TakesRound Round { get; private set; }
    /// <summary>The takes, then the original, then yours when the round has a base.</summary>
    public IReadOnlyList<TakesSlot> AllSlots { get { return slots; } }
    /// <summary>The slot last switched to. Never tells which one is showing during a blind test.</summary>
    public TakesSlot Current { get { return IsBlind ? BlindSlot(blindAt) : Holding ? Held : Slot(place.Take); } }
    static readonly TakesSlot Held = new TakesSlot { Id = "", Letter = "", Name = "As you left it", Say = "What you were playing when these arrived." };
    /// <summary>A round has landed and the player has not switched yet. The first switch goes to Round.Start.</summary>
    public bool Fresh { get; private set; }
    /// <summary>The game still feels like it did before this round, which matches none of its slots.</summary>
    public bool Holding { get { return place.Hold != null; } }
    public bool HasMoment { get { return dials.HasMoment; } }
    public string RefusedRound { get; private set; }
    public string RefusedReason { get; private set; }
    /// <summary>The id of a round that waits for code this game has not loaded, or null. The current round goes on.</summary>
    public string NeedsRestart { get; private set; }
    /// <summary>That round has a base, so they come back to what they had.</summary>
    public bool RestartKeepsMix { get; private set; }
    public SentAnswer Sent { get; private set; }
    /// <summary>The answer has been waiting for the disk. It is kept and tried again.</summary>
    public bool Undelivered { get { return Sent != null && Sent.Seq == 0 && now - Sent.At > 3; } }
    public bool IsBlind { get { return blind != null; } }
    public int BlindIndex { get { return blindAt; } }
    public int BlindCount { get { return blind == null ? 0 : blind.Count; } }
    public IReadOnlyList<LeftOut> BlindLeftOut { get { return leftOut; } }
    /// <summary>There is something to compare: two versions played for two seconds each, or the only one.</summary>
    public bool CanBlind
    {
        get
        {
            if (!Playing) return false;
            var played = 0;
            for (var i = 0; i < Round.Takes.Count; i++) if (SecondsOn(Round.Takes[i].Id) >= 2) played++;
            return played >= Math.Min(2, Round.Takes.Count);
        }
    }
    /// <summary>The original is playing and kept parts are waiting.</summary>
    public bool Aside { get { return !IsBlind && !Holding && place.Take == Original && place.Kept.Count > 0; } }
    /// <summary>Set after a pick until the player changes something. An answer sent meanwhile counts as blind.</summary>
    public Reveal Revealed { get; private set; }
    /// <summary>The panel has the keyboard. Time does not count and the game is asked to pause.</summary>
    public bool Captured
    {
        get { return captured; }
        set
        {
            if (captured == value) return;
            captured = busyPanel = value;
            if (!value && Resuming != null) Resuming();
            dials.RunPause(value);
            Tell(TakesChange.Captured);
        }
    }
    /// <summary>Runs before the pause hook hears false. The hook may turn input actions on and off, so it has to find them as it left them.</summary>
    public Action Resuming;
    public double Now { get { return now; } }
    public double SecondsOn(string slot) { double s; return seconds.TryGetValue(slot, out s) ? s : 0; }
    public TakesSlot Slot(string id) { return slots.Find(s => s.Id == id); }

    public bool IsKept(string part) { return place.Kept.ContainsKey(part); }
    public int KeptCount { get { return place.Kept.Count; } }
    public double Amount(string part) { Pin pin; return place.Kept.TryGetValue(part, out pin) ? pin.Amount : 1; }
    /// <summary>The slot a part really comes from. A take that leaves a part alone does not own it.</summary>
    public string Source(string part)
    {
        Pin pin;
        if (place.Kept.TryGetValue(part, out pin)) return pin.From;
        return Owns(place.Take, Round.Part(part)) ? place.Take : Round.Base != null ? Yours : Original;
    }
    /// <summary>The slot whose values the part has right now. On the original that is always the original.</summary>
    public string PlayingFrom(string part) { return place.Take == Original ? Original : Source(part); }
    /// <summary>No take in this round touches the part, so there is nothing to keep.</summary>
    public bool Settled(string part) { var p = Round.Part(part); return !Round.Takes.Exists(t => Owns(t.Id, p)); }
    public bool CanKeep(string part) { return Playing && !Holding && Round.Part(part) != null && (IsKept(part) || !Settled(part)); }
    /// <summary>Whether less (-1) or more (1) would do anything.</summary>
    public bool CanAdjust(string part, int direction)
    {
        var p = Playing && !Holding && place.Take != Original ? Round.Part(part) : null;
        var step = Array.IndexOf(Steps, Amount(part)) + direction;
        if (p == null || step < 0 || step >= Steps.Length) return false;
        var from = Source(part);
        return Array.Exists(p.Dials, d => { var dial = dials.Find(d); return dial.Original is double && !TakesSpec.Same(Raw(from, dial) ?? dial.Original, dial.Original); });
    }

    // ---------- What the player does

    public bool Next() { return Step(1); }
    public bool Previous() { return Step(-1); }

    bool Step(int by)
    {
        if (Round == null) return false;
        if (IsBlind) return SwitchToNumber((blindAt + by + blind.Count) % blind.Count);
        if (Fresh) return SwitchTo(Round.Start);
        return SwitchTo(slots[(slots.FindIndex(s => s.Id == place.Take) + by + slots.Count) % slots.Count].Id);
    }

    public bool SwitchTo(string id)
    {
        if (!Playing || Slot(id).Id == null) return false;
        place.Take = id;
        place.Hold = null;
        Fresh = false;
        return Did(TakesChange.Switched);
    }

    /// <summary>Jumps to one of the hidden options, counted from 0.</summary>
    public bool SwitchToNumber(int index)
    {
        if (!IsBlind || index < 0 || index >= blind.Count) return false;
        blindAt = index;
        commit = true;
        Tell(TakesChange.Switched);
        return true;
    }

    public bool ToggleKeep(string part)
    {
        if (!CanKeep(part)) return false;
        if (place.Kept.Remove(part)) return Did(TakesChange.Released, part);
        place.Kept[part] = new Pin { From = Source(part) };
        return Did(TakesChange.Kept, part);
    }

    public bool Less(string part) { return Adjust(part, -1); }
    public bool More(string part) { return Adjust(part, 1); }

    bool Adjust(string part, int direction)
    {
        if (!CanAdjust(part, direction)) return false;
        Pin pin;
        if (!place.Kept.TryGetValue(part, out pin)) place.Kept[part] = pin = new Pin { From = Source(part) };
        pin.Amount = Steps[Array.IndexOf(Steps, pin.Amount) + direction];
        return Did(TakesChange.Amount, part);
    }

    public bool Replay()
    {
        if (!HasMoment) return false;
        replay = true;
        return true;
    }

    /// <summary>The original, the player's mix if they made one, then the takes, current and longest played first. Four at most.</summary>
    public bool StartBlind()
    {
        if (!Playing) return false;
        dials.Look();
        leftOut.Clear();
        var list = new List<Hidden> { new Hidden { Id = Original, Name = "Original", Values = Values(new Place()) } };
        var showing = Values(place);
        if (Holding || place.Take == Yours || place.Take != Original && place.Kept.Count > 0) AddHidden(list, null, place.Kept.Count > 0 ? "Your mix" : Current.Name, showing);
        var takes = new List<TakesTake>(Round.Takes);
        takes.Sort((a, b) =>
        {
            var here = (b.Id == place.Take).CompareTo(a.Id == place.Take);
            var played = here != 0 ? here : SecondsOn(b.Id).CompareTo(SecondsOn(a.Id));
            return played != 0 ? played : Round.Takes.IndexOf(a).CompareTo(Round.Takes.IndexOf(b));
        });
        foreach (var take in takes) AddHidden(list, take.Id, take.Name, Values(new Place { Take = take.Id }));
        if (list.Count < 2) return false;
        for (var i = list.Count - 1; i > 0; i--)
        {
            var j = Random(i + 1);
            var swap = list[i]; list[i] = list[j]; list[j] = swap;
        }
        most = null;
        foreach (var pair in seconds) if (pair.Value > 5 && (most == null || pair.Value > seconds[most])) most = pair.Key;
        blind = list;
        blindAt = 0;
        return Did(TakesChange.BlindStarted);
    }

    void AddHidden(List<Hidden> list, string id, string name, Dictionary<string, object> values)
    {
        var twin = list.Find(h => SameValues(h.Values, values));
        if (twin == null && list.Count < 4) list.Add(new Hidden { Id = id, Name = name, Values = values });
        else leftOut.Add(new LeftOut { Name = name, Twin = twin == null ? null : twin.Name });
    }

    /// <summary>Ends the test without a pick and puts back what they had.</summary>
    public bool StopBlind()
    {
        if (!IsBlind) return false;
        blind = null;
        return Did(TakesChange.BlindStopped);
    }

    /// <summary>Picks what is showing and reveals it. Nothing is sent.</summary>
    public bool Pick()
    {
        if (!IsBlind) return false;
        var picked = blind[blindAt];
        var names = blind.ConvertAll(h => h.Name).ToArray();
        var released = picked.Id == null ? 0 : place.Kept.Count;
        blind = null;
        if (picked.Id != null) place = new Place { Take = picked.Id };
        Fresh = false;
        Revealed = new Reveal { Id = picked.Id, Name = picked.Name, Number = blindAt + 1, Released = released, Most = most == picked.Id ? null : most, Names = names };
        commit = publish = true;
        Tell(TakesChange.Picked);
        return true;
    }

    /// <summary>
    /// "use", "more" or "none". Using the original is "none". False when there is nothing to answer: during a blind test, or without a round
    /// unless it is a "more" with a note.
    /// </summary>
    public bool Answer(string action, string note = "")
    {
        note = (note ?? "").Trim();
        if (note.Length > 500) note = note.Substring(0, char.IsHighSurrogate(note[499]) ? 499 : 500).TrimEnd();
        if (IsBlind || action != "use" && action != "more" && action != "none") return false;
        if (Round == null && (action != "more" || note.Length == 0)) return false;
        if (action == "use" && place.Take == Original && !Holding) action = "none"; // There is nothing to build.
        var wasBlind = Revealed != null;
        dials.Look();
        var none = action == "none";
        var inUse = !commit && !(none && (place.Take != Original || Holding)); // Nothing is about to change what the game uses.
        // The kept parts stay on screen, so a change of mind costs nothing. The answer does not mention them.
        if (none) { place.Take = Original; place.Hold = null; Fresh = false; Revealed = null; }

        var mix = new Dictionary<string, object>();
        var amounts = new Dictionary<string, object>();
        var values = new Dictionary<string, object>();
        var originals = new Dictionary<string, object>();
        var time = new Dictionary<string, object>();
        if (Round != null)
        {
            foreach (var part in Round.Parts)
            {
                mix[part.Id] = none ? Original : Source(part.Id);
                if (!none && Amount(part.Id) != 1) amounts[part.Id] = Amount(part.Id);
                foreach (var name in part.Dials) Felt(name, !none, inUse, values, originals);
            }
            if (Round.Base != null) foreach (var name in Round.Base.Keys) Felt(name, !none, inUse, values, originals);
            foreach (var slot in slots) time[slot.Id] = Math.Round(SecondsOn(slot.Id));
        }
        var reply = new Dictionary<string, object> {
            { "version", 1 }, { "seq", 0 }, { "session", session }, { "at", DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() },
            { "round", Round == null ? null : Round.Id }, { "action", action }, { "mix", mix }, { "kept", none ? new List<string>() : KeptIds() },
            { "amount", amounts }, { "values", values }, { "originals", originals }, { "note", note }, { "seconds", time }, { "blind", wasBlind }
        };
        Sent = new SentAnswer { Action = action, Note = note, At = now, Values = values, Json = TakesJson.Write(reply) };
        answered = originals;
        files.Send(reply);
        commit = publish = true;
        Tell(TakesChange.Answered);
        return true;
    }

    void Felt(string name, bool carry, bool inUse, Dictionary<string, object> values, Dictionary<string, object> originals)
    {
        var dial = dials.Find(name);
        var value = Value(place, dial, carry); // "more" sent from the original still carries the kept parts.
        values[name] = inUse && TakesSpec.Same(value, Value(place, dial)) ? dial.Using : value;
        originals[name] = dial.Original;
    }

    // ---------- How a value is worked out

    bool Playing { get { return Round != null && !IsBlind; } }

    bool Owns(string id, TakesPart part)
    {
        var take = Round.Take(id);
        return take == null || Array.Exists(part.Dials, take.Set.ContainsKey);
    }

    // Null means that nothing is named, so every object bound to the dial has its own original.
    object Raw(string from, TakesDial dial)
    {
        object value;
        if (from == Original) return null;
        var take = Round.Take(from);
        return take != null && take.Set.TryGetValue(dial.Name, out value) || Round.Base != null && !idle.Contains(dial.Name) && Round.Base.TryGetValue(dial.Name, out value) ? Fitting(value, dial) : null;
    }
    // The limits may have changed since the round landed.
    static object Fitting(object value, TakesDial dial) { return dial.Spec.Refuse(value) == null ? value : null; }

    // With carry, kept parts count even while the original is showing. That is what an answer means.
    object Value(Place at, TakesDial dial, bool carry = false) { return Chosen(at, dial, carry) ?? dial.Original; }
    object Chosen(Place at, TakesDial dial, bool carry = false)
    {
        object held;
        if (at.Hold != null) return at.Hold.TryGetValue(dial.Name, out held) ? Fitting(held, dial) : null;
        if (Round == null || at.Take == Original && !carry) return null;
        var part = Round.Owner(dial.Name);
        Pin pin = null;
        if (part != null) at.Kept.TryGetValue(part.Id, out pin);
        var value = Raw(pin == null ? at.Take : pin.From, dial);
        if (pin == null || pin.Amount == 1 || !(value is double)) return value;
        var original = (double)dial.Original;
        var scaled = Math.Min(dial.Spec.Max, Math.Max(dial.Spec.Min, original + ((double)value - original) * pin.Amount));
        return TakesJson.FromFloat((float)scaled);
    }

    /// <summary>Every value that changes something. The rest stays the game's own, whatever it does with it.</summary>
    Dictionary<string, object> Values(Place at)
    {
        var all = new Dictionary<string, object>();
        for (var i = 0; i < dials.Count; i++)
        {
            var value = Chosen(at, dials[i]);
            if (value != null && dials[i].Changes(value)) all[dials[i].Name] = value;
        }
        return all;
    }
    // Held values of dials that have not registered yet are kept until they do.
    Dictionary<string, object> Having()
    {
        var all = Values(place);
        if (Holding) foreach (var pair in place.Hold) if (dials.Find(pair.Key) == null) all[pair.Key] = pair.Value;
        return all;
    }
    static bool SameValues(Dictionary<string, object> a, Dictionary<string, object> b)
    {
        if (a.Count != b.Count) return false;
        foreach (var pair in a)
        {
            object other;
            if (!b.TryGetValue(pair.Key, out other) || !TakesSpec.Same(pair.Value, other)) return false;
        }
        return true;
    }

    List<string> KeptIds()
    {
        var ids = new List<string>();
        if (Round != null) foreach (var part in Round.Parts) if (IsKept(part.Id)) ids.Add(part.Id);
        return ids;
    }

    // ---------- The frame

    public void Start() { files.Start(); }

    /// <summary>
    /// Call once at the end of every frame. The time must ignore timeScale. Playing is false while the player is
    /// looking at another window. Input is true in a frame in which they touch or hold anything. Nothing is allocated when nothing happens.
    /// </summary>
    public void Tick(double time, double delta, bool playing = true, bool input = true)
    {
        now = time;
        if (input && playing || double.IsNaN(inputAt)) inputAt = now;
        files.Beat();

        var news = files.Take();
        if (news != null) Read(news);
        if (!begun) return; // live.json may still hold the player's place from the last run.

        if (seen != dials.Version)
        {
            seen = dials.Version;
            if (known != dials.Count) lastNewDial = now;
            known = dials.Count;
            commit = publish = recheck = true;
            Tell(TakesChange.Dials);
        }
        if (candidate != null && (recheck || RefusedReason == null && NeedsRestart == null && !Early)) Consider();
        if (hadMoment != HasMoment) { hadMoment = HasMoment; publish = true; }
        if (Round != null && playing && !captured && now - inputAt <= IdleAfter)
        {
            // What they had before this round is none of its slots, so that time belongs to nobody.
            var on = IsBlind && blind[blindAt].Id != null ? blind[blindAt].Id : Holding ? null : place.Take;
            if (on != null) seconds[on] = SecondsOn(on) + Math.Min(delta, 0.25);
        }

        if (dials.Settle() || commit) Commit();
        if (again) { again = false; dials.Again(); }
        if (replay)
        {
            replay = false;
            again = true;
            dials.RunMoment();
            Commit(); // The hook may have changed the originals that amounts build on.
            Tell(TakesChange.Replayed);
        }
        else if (now >= nextTend) { nextTend = now + 0.25; dials.Tend(); }
        if (publish) Publish();
    }

    void Commit()
    {
        commit = false;
        dials.Look();
        for (var i = 0; i < dials.Count; i++)
        {
            var dial = dials[i];
            object value;
            // Held values that agree with the game are the game's own again.
            if (Holding && place.Hold.TryGetValue(dial.Name, out value) && !dial.Changes(value)) place.Hold.Remove(dial.Name);
            if (!IsBlind) value = Chosen(place, dial);
            else value = blind[blindAt].Values.TryGetValue(dial.Name, out value) ? Fitting(value, dial) : null;
            dial.Write(value);
        }
    }

    /// <summary>Leaves every original in place, delivers waiting answers and marks the game as closed.</summary>
    public void Stop()
    {
        if (publish && begun) Publish();
        Captured = false;
        busyKeys = false;
        dials.Restore();
        files.Stop();
    }

    bool Did(TakesChange change, string part = null)
    {
        Revealed = null;
        commit = publish = true;
        Tell(change, part);
        return true;
    }

    void Tell(TakesChange change, string part = null)
    {
        if (Changed == null) return;
        try { Changed(change, part); }
        catch (Exception e) { Debug.LogException(e); }
    }

    // ---------- Rounds

    void Read(TakesFiles.News news)
    {
        if (news.First)
        {
            begun = publish = true;
            begunAt = now;
            saved = news.Live;
            var resume = saved == null || saved.ContainsKey("round") && saved["round"] != null ? null : TakesRound.Get(saved, "resume") as Dictionary<string, object>;
            if (resume != null) saved = resume;
            lastReply = news.LastReply;
            if (lastReply != null) answered = TakesRound.Get(lastReply, "originals") as Dictionary<string, object>;
        }
        if (news.Round != null && Round != null && TakesRound.Get(news.Round, "id") as string == Round.Id)
        {
            // Only the file was touched, or the agent took back a round that could not be loaded.
            if (candidate != null) publish = true;
            candidate = null;
            RefusedRound = RefusedReason = NeedsRestart = null;
        }
        else if (news.Round != null)
        {
            if (begun && !news.First) loading = false;
            candidate = news.Round;
            if (NeedsRestart != null || RefusedReason != null) publish = true;
            RefusedRound = RefusedReason = NeedsRestart = null;
            recheck = true;
        }
        if (news.Cursor != null) cursor = news.Cursor.Value;
        if (news.Delivered > 0 && Sent != null)
        {
            Sent.Seq = news.Delivered;
            Tell(TakesChange.Delivered);
        }
        if (Sent != null && !Sent.Read && Sent.Seq > 0 && cursor >= Sent.Seq)
        {
            Sent.Read = true;
            Tell(TakesChange.AgentRead);
        }
        if (news.First && candidate == null) loading = false;
    }

    bool Early { get { return now - begunAt < StartGrace || now - lastNewDial < SettleGrace; } }

    void Consider()
    {
        recheck = false;
        string reason;
        bool missing;
        var round = TakesRound.Read(candidate, dials, out reason, out missing);
        if (round != null) { Land(round); return; }
        // A scene that is still loading may register its dials a moment later. The round stays a candidate either way.
        if (missing && Early || reason == RefusedReason) return;
        // Only for a round that came while the game ran. One that was there at the start has the new code already.
        if (missing && !loading && Equals(TakesRound.Get(candidate, "restart"), true))
        {
            if (NeedsRestart != null) return;
            NeedsRestart = TakesRound.Get(candidate, "id") as string;
            var had = TakesRound.Get(candidate, "base") as Dictionary<string, object>;
            RestartKeepsMix = had != null && had.Count > 0;
            publish = true;
            Tell(TakesChange.RestartNeeded);
            return;
        }
        NeedsRestart = null;
        RefusedRound = TakesRound.Get(candidate, "id") as string;
        RefusedReason = reason;
        publish = true;
        Debug.LogWarning("Takes refused round " + RefusedRound + ": " + reason);
        Tell(TakesChange.RoundRefused);
    }

    void Land(TakesRound round)
    {
        dials.Look();
        var had = loading ? null : IsBlind ? blind[blindAt].Values : Having();
        candidate = null;
        RefusedRound = RefusedReason = NeedsRestart = null;
        Round = round;
        idle.Clear();
        if (round.Base != null) foreach (var pair in round.Base) if (Repeats(pair.Key, pair.Value)) idle.Add(pair.Key);
        blind = null;
        Sent = null;
        Slots();
        seconds.Clear();
        foreach (var slot in slots) seconds[slot.Id] = 0;
        // A slot that equals what they have now, or exactly what they have now. After a restart it is yours.
        place = new Place { Take = round.Base != null ? Yours : Original };
        if (had != null && !SameValues(had, Values(place)))
        {
            if (SameValues(had, Values(new Place()))) place.Take = Original;
            else place.Hold = had;
        }
        Fresh = true;
        if (loading) Resume();
        loading = false;
        saved = lastReply = memory = null;
        Did(TakesChange.RoundLanded);
    }

    // The base names every dial of the last answer. One that was at its original then moves nothing, so it follows the game.
    // It still counts if a take had moved some object to that value.
    bool Repeats(string name, object value)
    {
        var dial = dials.Find(name);
        object then;
        if (!TakesSpec.Same(value, dial.Original) && !(answered != null && answered.TryGetValue(name, out then) && TakesSpec.Same(value, then))) return false;
        return !(dial.Taken && TakesSpec.Same(dial.Value, value) && dial.Changes(value));
    }

    /// <summary>After a restart or a script reload the player is back where live.json says they were.</summary>
    void Resume()
    {
        var reloaded = memory != null && TakesRound.Get(memory, "round") as string == Round.Id;
        if (reloaded) saved = memory;
        if (saved == null || TakesRound.Get(saved, "round") as string != Round.Id) return;
        var take = TakesRound.Get(saved, "take") as string;
        if (Slot(take).Id != null) place.Take = take;
        var mix = TakesRound.Get(saved, "mix") as Dictionary<string, object>;
        var amounts = TakesRound.Get(saved, "amount") as Dictionary<string, object>;
        var kept = TakesRound.Get(saved, "kept") as List<object>;
        if (kept != null && mix != null)
            foreach (var id in kept)
            {
                var part = id as string;
                object from, amount = null;
                if (part == null || Round.Part(part) == null || !mix.TryGetValue(part, out from) || Slot(from as string).Id == null) continue;
                if (amounts != null) amounts.TryGetValue(part, out amount);
                place.Kept[part] = new Pin { From = (string)from, Amount = amount is double && Array.IndexOf(Steps, (double)amount) >= 0 ? (double)amount : 1 };
            }
        // Values of dials that register later wait here too.
        var held = TakesRound.Get(saved, "held") as Dictionary<string, object>;
        if (held != null && held.Count > 0)
        {
            place.Hold = new Dictionary<string, object>(held);
            for (var i = 0; i < dials.Count; i++)
            {
                // What it leaves out is as in the version they landed on.
                var value = held.ContainsKey(dials[i].Name) ? null : Raw(place.Take, dials[i]);
                if (value != null) place.Hold[dials[i].Name] = value;
            }
        }
        Fresh = Round.Take(place.Take) == null && place.Kept.Count == 0; // Nobody has tried this round yet.
        if (reloaded)
        {
            Fresh = Equals(memory["fresh"], true);
            foreach (var pair in (Dictionary<string, object>)memory["seconds"]) if (seconds.ContainsKey(pair.Key)) seconds[pair.Key] = (double)pair.Value;
        }
        if (lastReply == null || TakesRound.Get(lastReply, "round") as string != Round.Id) return;
        var seq = TakesFiles.Seq(lastReply);
        Sent = new SentAnswer {
            Action = TakesRound.Get(lastReply, "action") as string, Note = TakesRound.Get(lastReply, "note") as string ?? "", At = now - Age(lastReply), Seq = seq, Read = cursor >= seq
        };
    }

    static double Age(Dictionary<string, object> reply)
    {
        var at = TakesRound.Get(reply, "at");
        return at is double ? Math.Max(0, (DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() - (double)at) / 1000) : 0;
    }

    void Slots()
    {
        slots.Clear();
        if (Round != null)
            for (var i = 0; i < Round.Takes.Count; i++)
                slots.Add(new TakesSlot { Id = Round.Takes[i].Id, Letter = "ABCD".Substring(i, 1), Name = Round.Takes[i].Name, Say = Round.Takes[i].Say ?? "" });
        slots.Add(new TakesSlot { Id = Original, Letter = "O", Name = "Original", Say = "The game exactly as it was." });
        if (Round != null && Round.Base != null) slots.Add(new TakesSlot { Id = Yours, Letter = "Y", Name = "Yours", Say = "What you had when you last answered." });
    }

    static TakesSlot BlindSlot(int i)
    {
        var number = (i + 1).ToString(System.Globalization.CultureInfo.InvariantCulture);
        return new TakesSlot { Id = number, Letter = number, Name = "Number " + number, Say = "" };
    }

    // ---------- live.json

    // During a blind test this says where the player was before it, so a restart returns there.
    Dictionary<string, object> Where()
    {
        var mix = new Dictionary<string, object>();
        var amounts = new Dictionary<string, object>();
        if (Round != null)
            foreach (var part in Round.Parts)
            {
                mix[part.Id] = Source(part.Id);
                if (Amount(part.Id) != 1) amounts[part.Id] = Amount(part.Id);
            }
        var where = new Dictionary<string, object> { { "round", Round == null ? null : Round.Id }, { "take", place.Take }, { "mix", mix }, { "kept", KeptIds() }, { "amount", amounts } };
        // Everything that differs from the original or from the slot they landed on, so nobody has to guess the rest.
        if (Holding)
        {
            var held = Having();
            for (var i = 0; i < dials.Count; i++)
            {
                var value = Value(place, dials[i]);
                if (!TakesSpec.Same(value, Raw(place.Take, dials[i]) ?? dials[i].Original)) held[dials[i].Name] = value;
            }
            if (held.Count > 0) where["held"] = held;
        }
        return where;
    }

    /// <summary>
    /// Survives a script reload during play. On top of what live.json has: play time, and whether they have switched. While a round still waits for a late dial this stays what it was. Setting it only counts before Start.
    /// </summary>
    public string Memory
    {
        get
        {
            if (Round == null) return memory == null ? null : TakesJson.Write(memory);
            var all = Where();
            all["fresh"] = Fresh;
            all["seconds"] = seconds.ToDictionary(p => p.Key, p => (object)p.Value);
            return TakesJson.Write(all);
        }
        set { memory = string.IsNullOrEmpty(value) ? null : TakesJson.ParseObject(value); }
    }
    /// <summary>Goes up whenever live.json has news, which is when Memory is worth reading again.</summary>
    public int Published { get; private set; }

    void Publish()
    {
        publish = false;
        Published++;
        dials.Look();
        var specs = new Dictionary<string, object>();
        for (var i = 0; i < dials.Count; i++) specs[dials[i].Name] = dials[i].Spec.ToJson();
        var live = Where();
        // A game stopped at its main menu must not lose their place.
        var waiting = Round != null ? null : memory ?? saved;
        if (waiting != null && TakesRound.Get(waiting, "round") is string)
        {
            var resume = new Dictionary<string, object>();
            object part;
            foreach (var key in new[] { "round", "take", "mix", "kept", "amount", "held" }) if (waiting.TryGetValue(key, out part)) resume[key] = part;
            live["resume"] = resume;
        }
        live["moment"] = HasMoment;
        live["dials"] = specs;
        live["needs_restart"] = NeedsRestart;
        live["error"] = RefusedReason == null ? null : new Dictionary<string, object> { { "round", RefusedRound }, { "reason", RefusedReason } };
        files.Publish("{\"version\":1,\"engine\":\"unity\",\"game\":" + TakesJson.Write(game) + ",\"at\":", "," + TakesJson.Write(live).Substring(1) + "\n");
    }
}
#endif
