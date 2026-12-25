#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;
using System.Reflection;
using System.Runtime.CompilerServices;
using UnityEngine;

[assembly: InternalsVisibleTo("Takes.Tests")]
[assembly: InternalsVisibleTo("Takes.EditorTests")]

/// <summary>What a dial accepts. Values are JSON values: double, bool or string. A color is "#rrggbb" in lower case.</summary>
internal sealed class TakesSpec
{
    public string Name, Type;
    public object Original;
    public double Min = double.NegativeInfinity, Max = double.PositiveInfinity;
    public string[] Choices;

    // A range that leaves out the original is widened, because the original must always be reachable.
    public static TakesSpec Number(string name, float original, float min, float max)
    {
        var value = TakesJson.FromFloat(original);
        return new TakesSpec {
            Name = name, Type = "number", Original = value,
            Min = float.IsNaN(min) ? double.NegativeInfinity : Math.Min(TakesJson.FromFloat(min), value),
            Max = float.IsNaN(max) ? double.PositiveInfinity : Math.Max(TakesJson.FromFloat(max), value)
        };
    }
    public static TakesSpec Boolean(string name, bool original) { return new TakesSpec { Name = name, Type = "boolean", Original = original }; }
    public static TakesSpec Color(string name, Color original) { return new TakesSpec { Name = name, Type = "color", Original = Hex(original) }; }
    public static TakesSpec Choice(string name, string original, string[] choices)
    {
        var all = new List<string>();
        foreach (var c in choices ?? new string[0]) if (c != null && !all.Contains(c)) all.Add(c);
        if (original != null && !all.Contains(original)) all.Insert(0, original);
        return new TakesSpec { Name = name, Type = "choice", Original = original, Choices = all.ToArray() };
    }

    public bool Matches(TakesSpec o)
    {
        return Type == o.Type && Same(Original, o.Original) && Min == o.Min && Max == o.Max
            && (Choices == null || string.Join("\n", Choices) == string.Join("\n", o.Choices));
    }

    public string Problem()
    {
        if (!IsDialName(Name)) return "the name needs letters, digits, \"_\" or \".\", starting with a letter or \"_\", at most 64";
        if (Original == null) return "the original is null";
        if (Original is double && (double.IsNaN((double)Original) || double.IsInfinity((double)Original))) return "the original is not a finite number";
        return null;
    }

    /// <summary>Null when the value fits, otherwise what the game needs.</summary>
    public string Refuse(object value)
    {
        switch (Type)
        {
            case "number":
                if (!(value is double)) return "The game needs a number.";
                if (float.IsInfinity((float)(double)value)) return "The game needs a smaller number.";
                if ((double)value >= Min && (double)value <= Max) return null;
                var low = TakesJson.Write(Min);
                var high = TakesJson.Write(Max);
                return double.IsInfinity(Max) ? "The game allows " + low + " or more." : double.IsInfinity(Min) ? "The game allows " + high + " or less."
                    : "The game allows " + low + " to " + high + ".";
            case "boolean": return value is bool ? null : "The game needs true or false.";
            case "color": return IsColor(value as string) ? null : "The game needs a color such as \"#ff8800\".";
            default:
                return value is string && Array.IndexOf(Choices, (string)value) >= 0 ? null : "The game has " + string.Join(", ", Choices) + ".";
        }
    }

    public Dictionary<string, object> ToJson()
    {
        var o = new Dictionary<string, object> { { "type", Type }, { "original", Original } };
        if (!double.IsInfinity(Min)) o["min"] = Min;
        if (!double.IsInfinity(Max)) o["max"] = Max;
        if (Choices != null) o["choices"] = Choices;
        return o;
    }

    public static bool Same(object a, object b)
    {
        return a is string && b is string ? string.Equals((string)a, (string)b, StringComparison.Ordinal) : Equals(a, b);
    }
    public static bool IsDialName(string name)
    {
        if (string.IsNullOrEmpty(name) || name.Length > 64) return false;
        for (var i = 0; i < name.Length; i++)
        {
            var c = name[i];
            var letter = c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z' || c == '_';
            if (!letter && (i == 0 || !(c >= '0' && c <= '9' || c == '.'))) return false;
        }
        return true;
    }
    public static bool IsColor(string text)
    {
        if (text == null || text.Length != 7 || text[0] != '#') return false;
        for (var i = 1; i < 7; i++) if (TakesJson.Hex(text[i]) < 0) return false;
        return true;
    }
    static string Hex(Color c)
    {
        const string digits = "0123456789abcdef";
        var text = new char[7];
        text[0] = '#';
        for (var i = 0; i < 3; i++)
        {
            var b = Mathf.RoundToInt(Mathf.Clamp01(c[i]) * 255);
            text[1 + i * 2] = digits[b >> 4];
            text[2 + i * 2] = digits[b & 15];
        }
        return new string(text);
    }

    // The second argument is the original. A color keeps its alpha, which "#rrggbb" cannot carry.
    public static readonly Func<object, float, float> ToFloat = (v, o) => (float)(double)v;
    public static readonly Func<object, bool, bool> ToBool = (v, o) => (bool)v;
    public static readonly Func<object, string, string> ToText = (v, o) => (string)v;
    public static readonly Func<object, Color, Color> ToColor = (v, o) =>
    {
        var s = (string)v;
        Func<int, float> channel = i => (TakesJson.Hex(s[i]) * 16 + TakesJson.Hex(s[i + 1])) / 255f;
        return new Color(channel(1), channel(3), channel(5), o.a);
    };
}

/// <summary>One place a dial's value goes: a Dial the game reads, or a field on an object that may be destroyed.</summary>
internal abstract class TakesTarget
{
    public TakesDial Dial;
    public bool Permanent;
    public object[] Captured;
    /// <summary>A take has moved the value. While Waiting, a pause hook has it, and while Lost the getter leads nowhere.</summary>
    public bool Written, Waiting, Lost;

    /// <summary>Writes only when something has to change. Null puts back what the game had.</summary>
    public abstract void Write(object value);
    /// <summary>Reads what the game is using. While no take changes the value, that is the original.</summary>
    public abstract void Look();
    /// <summary>The game set the value back to the original, by a respawn or a restart. Apply the take again. True if the game wrote anything.</summary>
    public abstract bool Tend();
    /// <summary>For two frames after binding, the spawner or Start may still set the value. That is the original then. True if it did, and the take has to be written.</summary>
    public abstract bool Settle();
    /// <summary>Another object has just got this value as its original. Remember it if this one sees it too.</summary>
    public abstract void Follow(object value);
    /// <summary>The other object has the take again. True if that changed the value here, so both share it and the original.</summary>
    public abstract bool Followed();
    /// <summary>The restart hook ran. What it changed is the new original. Again applies the take on top.</summary>
    public abstract void Restarted();
    /// <summary>Applies the take on top of whatever the restart hook, or a Start one frame later, has set.</summary>
    public abstract void Again();
    /// <summary>The object is gone, but it may have shared an asset with others. Undo the take, unless the game has changed the value since.</summary>
    public abstract void GiveBack();
    /// <summary>Another object gave back something shared. Apply the take again where that changed what Look found.</summary>
    public abstract void Regain();
    /// <summary>The pause hook ran. A value it changed, such as a time scale, says nothing until the game goes on.</summary>
    public abstract void Paused(bool on);
    /// <summary>The original as a spec, and what Look found as a value. Null for a Dial, which only Takes writes.</summary>
    public abstract TakesSpec Own { get; }
    public abstract object Seen { get; }
    /// <summary>This object has the value already without Takes. A Dial has only the original of its spec.</summary>
    public bool Has(object value, object original)
    {
        var own = Own;
        return TakesSpec.Same(own == null ? original : own.Original, value);
    }

    public bool Gone { get { return !Permanent && AllDestroyed(Captured); } }

    // A closure can capture objects that have nothing to do with the value, so it is gone only when all of them are.
    public static bool AllDestroyed(object[] captured)
    {
        var any = false;
        for (var i = 0; i < captured.Length; i++)
        {
            var o = captured[i] as UnityEngine.Object;
            if (ReferenceEquals(o, null)) continue;
            if (o != null) return false;
            any = true;
        }
        return any;
    }

    /// <summary>The objects a lambda works on, found through its closure. They tell two targets apart and show when one is destroyed.</summary>
    public static object[] Capture(Delegate a, Delegate b = null)
    {
        var found = new List<object>();
        Visit(a == null ? null : a.Target, found, 0);
        Visit(b == null ? null : b.Target, found, 0);
        return found.ToArray();
    }
    static void Visit(object target, List<object> found, int depth)
    {
        if (target == null || depth > 4) return;
        var type = target.GetType();
        if (!type.Name.StartsWith("<>c", StringComparison.Ordinal))
        {
            foreach (var f in found) if (Alike(f, target)) return;
            found.Add(target);
            return;
        }
        foreach (var field in type.GetFields(BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic))
        {
            var value = field.GetValue(target);
            if (value is int || value != null && !(value is ValueType) && !(value is Delegate) && !(value is string)) Visit(value, found, depth + 1);
        }
    }
    static bool Alike(object a, object b) { return a is int ? a.Equals(b) : ReferenceEquals(a, b); }
    public static bool Alike(object[] a, object[] b)
    {
        if (a.Length != b.Length) return false;
        for (var i = 0; i < a.Length; i++) if (!Alike(a[i], b[i])) return false;
        return true;
    }
}

internal sealed class TakesTarget<T> : TakesTarget
{
    readonly Func<object, T, T> convert;
    Func<T, TakesSpec> describe;
    Func<T> get;
    Action<T> set;
    T own, last, landed, seen; // The original, what Takes wrote, what the setter made of it, what Look found
    int young = 2;
    bool owed; // Something was switched while a pause hook had the value.
    bool follows;

    public TakesTarget(Func<T, TakesSpec> describe, Func<T> get, Action<T> set, Func<object, T, T> convert, T original)
    {
        this.describe = describe; this.get = get; this.set = set; this.convert = convert; own = landed = seen = original;
    }

    static bool Same(T a, T b) { return EqualityComparer<T>.Default.Equals(a, b); }

    public override TakesSpec Own { get { return describe == null ? null : describe(own); } }
    public override object Seen { get { return describe == null ? null : describe(seen).Original; } }

    public bool Reads(Func<T> other) { return get.Method == other.Method; }

    /// <summary>The same object bound again. If it still holds the value Takes wrote, that is not its original.</summary>
    public T Rebind(Func<T, TakesSpec> describe, Func<T> get, Action<T> set, T now)
    {
        this.describe = describe; this.get = get; this.set = set;
        young = 2;
        if (Lost) Back();
        else if (!Waiting && (!Written || !Same(now, landed))) { own = landed = seen = now; Written = false; }
        return own;
    }

    /// <summary>
    /// A newcomer reads exactly what a take or a pause hook left at another target. If both share what is behind the dial,
    /// such as a settings asset, its original is the one of that target. Returns that target, or null.
    /// </summary>
    public static TakesTarget<T> Sharing(TakesDial dial, TakesTarget<T> self, Func<T> get, ref T now)
    {
        foreach (var t in dial.Targets)
        {
            var other = t as TakesTarget<T>;
            if (other == null || other == self || !other.Shares(get, now)) continue;
            now = other.own;
            return other;
        }
        return null;
    }
    bool Shares(Func<T> theirs, T now)
    {
        if (Lost || !Waiting && (!Written || !Same(now, landed))) return false;
        var probe = Waiting && Same(now, own) ? last : own;
        if (Same(probe, now)) return false;
        try
        {
            if (!Same(get(), now)) return false;
            set(probe);
            var found = theirs();
            if (Waiting) set(now); else Put(last);
            return !Same(found, now);
        }
        catch (Exception) { return false; } // Its object may be half gone. The next Tend finds out.
    }

    T Wanted { get { return Written ? last : own; } }
    void Put(T value) { set(value); landed = seen = get(); }

    // For a moment the getter led nowhere, as between two weapons. Now it may lead to another object, with its own original.
    void Back()
    {
        var now = get();
        Lost = false;
        if (!Same(now, landed))
        {
            own = now;
            var shares = Sharing(Dial, this, get, ref own);
            if (shares != null && shares.Waiting) { Waiting = owed = true; seen = Wanted; return; }
        }
        landed = seen = now;
        if (!Same(now, Wanted)) Put(Wanted);
    }

    public override void Write(object value)
    {
        if (value == null)
        {
            if (!Written && !Lost) return; // Lost may still owe the original.
            Written = false;
        }
        else
        {
            var next = convert(value, own);
            if (Written && Same(next, last)) return;
            Written = true;
            last = next;
        }
        if (Waiting) { seen = Wanted; owed = true; }
        else if (Lost) Back();
        else Put(Wanted);
    }

    public override void Look()
    {
        if (Waiting) return;
        if (Lost) Back();
        seen = get();
        if (!Written) own = landed = seen;
    }

    public override bool Tend()
    {
        if (Waiting || !Written && Same(landed, own)) return false;
        if (Lost) Back();
        if (!Written || young > 0) return false;
        var now = get();
        if (Same(now, landed)) return false;
        if (Same(now, own)) Put(last);
        return true;
    }

    public override bool Settle()
    {
        if (young == 0) return false;
        young--;
        if (Waiting || Lost || !Written && !Dial.Taken) return false;
        var now = get();
        if (Same(now, landed)) return false;
        foreach (var t in Dial.Targets) if (t != this) t.Follow(now);
        own = seen = now;
        if (!Written) landed = now;
        return true;
    }
    // Everyone who sees the new value before the take is written, and not after it, shares it. An equal power-up stays.
    public override void Follow(object value)
    {
        follows = false;
        if (!(value is T) || Waiting || Lost) return;
        try { follows = !Same((T)value, landed) && Same(get(), (T)value); }
        catch (Exception) { } // The next Tend finds out.
        if (follows) seen = (T)value;
    }
    public override bool Followed()
    {
        if (!follows) return false;
        follows = false;
        try
        {
            var now = get();
            if (Same(now, seen)) return false;
            own = seen;
            seen = now;
            return true;
        }
        catch (Exception) { return false; }
    }

    public override void Restarted()
    {
        var before = seen;
        Look();
        if (Written && !Waiting && !Same(seen, before)) own = seen;
    }
    public override void Again() { if (Written && !Waiting && !Same(get(), landed)) Put(last); }

    public override void GiveBack() { if (Written && Same(get(), landed)) set(own); }
    public override void Regain() { if (Written && !Waiting && !Same(get(), seen)) Put(last); }

    public override void Paused(bool on)
    {
        if (on) { Waiting = !Same(get(), seen); return; }
        if (!Waiting) return;
        Waiting = false;
        // The hook may have put back what it saved, from before a switch in the panel.
        if (Written || owed) { owed = false; Put(Wanted); }
    }
}

internal sealed class TakesDial
{
    public TakesSpec Spec;
    public object Value;
    public bool Taken; // A take, a base or a held feel names a value. It may be the same as the original.
    public object Static; // The Dial<T> handed to the game, if there is one.
    bool warned, moved;
    public readonly List<TakesTarget> Targets = new List<TakesTarget>();

    public string Name { get { return Spec.Name; } }
    public object Original { get { return Spec.Original; } }

    public enum Step { Write, Look, Tend, Settle, Restarted, Again, Regain, Paused, Resumed }

    /// <summary>Null is the original, and every object has its own.</summary>
    public void Write(object value)
    {
        Taken = value != null;
        Value = value ?? Original;
        All(Step.Write);
    }
    /// <summary>The value makes a difference to at least one object.</summary>
    public bool Changes(object value)
    {
        if (!TakesSpec.Same(value, Original)) return true;
        foreach (var target in Targets) if (!target.Has(value, Original)) return true;
        return false;
    }
    // The first object speaks for the dial, so its new original also changes what an amount builds on.
    void Adopted(TakesTarget target)
    {
        if (Targets.Count > 0 && target == Targets[0]) moved = true;
        Try(target, Step.Again);
        Try(target, Step.Write);
    }
    /// <summary>True when Settle found a new original for the dial.</summary>
    public bool All(Step step)
    {
        Bury();
        moved = false;
        Each(step);
        if (step != Step.Tend || !moved || warned) return moved;
        warned = true;
        Debug.LogWarning("Takes: the game writes \"" + Name + "\" itself while a version is on it, so what you feel may not be the version. Make it a dial the game reads instead, with Takes.Dial(\"" + Name + "\", ...).");
        return moved;
    }
    void Each(Step step, TakesTarget except = null) { for (var i = Targets.Count - 1; i >= 0; i--) if (Targets[i] != except) Try(Targets[i], step); }

    /// <summary>Whoever comes back from a moment of null has to find out what it shares before a newcomer asks.</summary>
    public void Return() { for (var i = Targets.Count - 1; i >= 0; i--) if (Targets[i].Lost) Try(Targets[i], Step.Look); }

    /// <summary>Drops targets whose object is gone. What they shared with others goes back first, then the others get the take again.</summary>
    public void Bury()
    {
        var shared = false;
        for (var i = Targets.Count - 1; i >= 0; i--)
        {
            var target = Targets[i];
            if (target.Waiting || !target.Gone) continue; // A pause hook would put the take back afterwards.
            if (target.Written && !shared)
            {
                // While it is still here, so that one coming back from a moment of null finds out what they share.
                shared = true;
                Each(Step.Look, target);
                i = Targets.IndexOf(target);
            }
            Targets.RemoveAt(i);
            if (!target.Written) continue;
            try { target.GiveBack(); }
            catch (Exception) { } // The value went away with its object, as most do.
        }
        if (shared) Each(Step.Regain);
    }

    /// <summary>Asks the game for the original again. The first living object speaks for the dial.</summary>
    public void Look(Step step = Step.Look)
    {
        All(step);
        var spec = Targets.Count == 0 ? null : Targets[0].Own;
        if (spec == null || spec.Problem() != null || spec.Matches(Spec)) return;
        Spec = spec;
        if (!Taken) Value = Original;
    }

    /// <summary>What the game is really using, which may be a power-up on top of a take. Call Look first.</summary>
    public object Using
    {
        get
        {
            var seen = Targets.Count == 0 ? null : Targets[0].Seen;
            return seen == null || seen is double && (double.IsNaN((double)seen) || double.IsInfinity((double)seen)) ? Value : seen;
        }
    }

    void Try(TakesTarget target, Step step)
    {
        try
        {
            switch (step)
            {
                case Step.Write: target.Write(!Taken || target.Has(Value, Original) ? null : Value); break;
                case Step.Look: target.Look(); break;
                case Step.Tend: moved |= target.Tend(); break;
                case Step.Settle:
                    if (!target.Settle()) break;
                    Adopted(target);
                    for (var i = Targets.Count - 1; i >= 0; i--) if (Targets[i] != target && Targets[i].Followed()) Adopted(Targets[i]);
                    break;
                case Step.Restarted: target.Restarted(); break;
                case Step.Again: target.Again(); break;
                case Step.Regain: target.Regain(); break;
                default: target.Paused(step == Step.Paused); break;
            }
        }
        catch (Exception e)
        {
            // Nothing is there right now, as between two weapons. It is tried again a moment later.
            if (e is NullReferenceException || e is MissingReferenceException || e is UnassignedReferenceException) { target.Lost = true; return; }
            Targets.Remove(target);
            Debug.LogWarning("Takes let go of " + Name + " because setting it failed: " + e.Message);
        }
    }
}

/// <summary>
/// Every dial the game has offered. A dial stays listed after its object is destroyed, so a respawn or a scene load
/// neither refuses a round nor loses the current take. The value is applied again as soon as something binds.
/// </summary>
internal sealed class TakesRegistry
{
    public static readonly TakesRegistry Shared = new TakesRegistry();

    // Dials are often made in field initializers, which Unity may run on a loading thread.
    readonly object gate = new object();
    readonly Dictionary<string, TakesDial> byName = new Dictionary<string, TakesDial>(StringComparer.Ordinal);
    readonly List<TakesDial> dials = new List<TakesDial>();
    volatile int version;
    int settling; // Frames in which an object that was just bound may still get its value
    Action moment;
    Action<bool> pause, pausing; // Pausing is the hook that heard true.
    object[] momentCaptured, pauseCaptured, pausingCaptured;

    /// <summary>Changes when the list of dials or what one accepts changes.</summary>
    public int Version { get { return version; } }
    public int Count { get { return dials.Count; } }
    public TakesDial this[int i] { get { lock (gate) return dials[i]; } }
    public TakesDial Find(string name)
    {
        lock (gate) { TakesDial dial; return byName.TryGetValue(name, out dial) ? dial : null; }
    }

    static void Complain(string name, string why) { Debug.LogError("Takes ignores the dial \"" + name + "\": " + why + "."); }

    public Dial<T> AddDial<T>(TakesSpec spec, T original, Func<object, T, T> convert)
    {
        var why = spec.Problem();
        lock (gate)
        {
            var dial = why == null ? Find(spec.Name) : null;
            if (dial != null && dial.Static is Dial<T> && dial.Spec.Type == spec.Type)
            {
                if (TakesSpec.Same(dial.Original, spec.Original))
                {
                    if (!spec.Matches(dial.Spec)) { dial.Spec = spec; version++; } // The latest limits count.
                    return (Dial<T>)dial.Static;
                }
                why = "another dial has this name and a different original";
            }
            else if (dial != null && (dial.Static != null || dial.Spec.Type != spec.Type)) why = "another dial has this name and a different type";
            var handle = new Dial<T>(original);
            if (why != null) { Complain(spec.Name, why); return handle; }
            if (dial == null) dial = Add(spec);
            dial.Static = handle;
            dial.Targets.Add(new TakesTarget<T>(null, () => handle.current, v => handle.current = v, convert, original) { Dial = dial, Permanent = true, Captured = new object[0] });
            dial.Write(dial.Taken ? dial.Value : null);
            version++;
            return handle;
        }
    }

    public void Bind<T>(Func<T, TakesSpec> describe, string name, Func<T> get, Action<T> set, Func<object, T, T> convert)
    {
        if (get == null || set == null) { Complain(name, "Bind needs a getter and a setter"); return; }
        var captured = TakesTarget.Capture(get, set);
        lock (gate)
        {
            var dial = name == null ? null : Find(name);
            if (dial != null) { dial.Return(); dial.Bury(); } // First, because an asset may still hold what a dead object was given.
            T now;
            try { now = get(); }
            catch (Exception e) { Complain(name, "reading it failed with " + e.GetType().Name + ", " + e.Message); return; }
            TakesTarget<T> target = null, shares = null;
            if (dial != null)
            {
                foreach (var t in dial.Targets)
                {
                    var known = t.Permanent || !TakesTarget.Alike(t.Captured, captured) ? null : t as TakesTarget<T>;
                    if (known == null) continue;
                    if (known.Reads(get)) { target = known; break; }
                    if (captured.Length > 0) { Complain(name, "this object uses the name for another value already. Give each value its own name"); return; }
                }
                if (target == null) shares = TakesTarget<T>.Sharing(dial, null, get, ref now);
            }
            var original = target != null ? target.Rebind(describe, get, set, now) : now;
            var spec = describe(original);
            var why = spec.Problem() ?? (dial != null && dial.Spec.Type != spec.Type ? "another dial has this name and a different type" : null);
            if (why != null) { Complain(name, why); return; }
            if (dial == null) { dial = Add(spec); version++; }
            // The first living object speaks for the dial. The others keep their own originals.
            if (dial.Targets.Count == 0 || dial.Targets.Count == 1 && dial.Targets[0] == target)
            {
                // Enemies that spawn all the time bind all the time. Only a real difference is news for the agent.
                if (!spec.Matches(dial.Spec)) version++;
                dial.Spec = spec;
            }
            if (target == null) dial.Targets.Add(new TakesTarget<T>(describe, get, set, convert, now) { Dial = dial, Captured = captured, Waiting = shares != null && shares.Waiting });
            settling = 2;
            dial.Write(dial.Taken ? dial.Value : null);
        }
    }

    TakesDial Add(TakesSpec spec)
    {
        var dial = new TakesDial { Spec = spec, Value = spec.Original };
        byName.Add(spec.Name, dial);
        dials.Add(dial);
        return dial;
    }

    /// <summary>Drops targets that are gone and applies the take to values the game has reset. Does not allocate.</summary>
    public void Tend()
    {
        lock (gate) for (var i = 0; i < dials.Count; i++) dials[i].All(TakesDial.Step.Tend);
    }
    /// <summary>Call once per frame. True when a dial has a new original, because its first object got its own value just after it was bound.</summary>
    public bool Settle()
    {
        if (settling == 0) return false;
        settling--;
        var found = false;
        lock (gate) for (var i = 0; i < dials.Count; i++) found |= dials[i].All(TakesDial.Step.Settle);
        return found;
    }
    /// <summary>Reads every original again where no take is in the way.</summary>
    public void Look() { lock (gate) for (var i = 0; i < dials.Count; i++) dials[i].Look(); }
    /// <summary>Applies the take again, one frame after the restart hook ran.</summary>
    public void Again() { lock (gate) for (var i = 0; i < dials.Count; i++) dials[i].All(TakesDial.Step.Again); }

    public void Restore()
    {
        lock (gate) for (var i = 0; i < dials.Count; i++) dials[i].Write(null);
    }

    /// <summary>With domain reload turned off, static Dials outlive play mode. Bindings and hooks belong to one run.</summary>
    public void Forget()
    {
        lock (gate)
        {
            Restore();
            for (var i = dials.Count - 1; i >= 0; i--)
            {
                dials[i].Targets.RemoveAll(t => !t.Permanent);
                if (dials[i].Static != null) continue;
                byName.Remove(dials[i].Name);
                dials.RemoveAt(i);
            }
            moment = null;
            pause = pausing = null;
            version++;
        }
    }

    // ---------- Hooks

    public void SetMoment(Action hook) { moment = hook; momentCaptured = TakesTarget.Capture(hook); }
    public void SetPause(Action<bool> hook) { pause = hook; pauseCaptured = TakesTarget.Capture(hook); }
    public bool HasMoment { get { return moment != null && !TakesTarget.AllDestroyed(momentCaptured); } }

    public void RunMoment()
    {
        if (!HasMoment) return;
        Look();
        try { moment(); }
        catch (Exception e) { Debug.LogException(e); }
        // Every original first, because objects may share one asset.
        lock (gate) for (var i = 0; i < dials.Count; i++) dials[i].Look(TakesDial.Step.Restarted);
        Again();
    }
    public void RunPause(bool on)
    {
        if (on)
        {
            pausing = pause == null || TakesTarget.AllDestroyed(pauseCaptured) ? null : pause;
            pausingCaptured = pauseCaptured;
        }
        if (pausing == null) return;
        if (on) Look();
        // The hook that paused the game has to end that, even if its object is gone by now.
        try { pausing(on); }
        catch (Exception e) { if (on || !TakesTarget.AllDestroyed(pausingCaptured)) Debug.LogException(e); }
        if (!on) pausing = null;
        lock (gate) for (var i = 0; i < dials.Count; i++) dials[i].All(on ? TakesDial.Step.Paused : TakesDial.Step.Resumed);
    }

    static bool MayUse(Assembly assembly, string name)
    {
#if ENABLE_IL2CPP && !UNITY_EDITOR
        // References are not kept there, so skip only what is certainly not the game.
        var own = assembly.GetName().Name;
        return own != "mscorlib" && !Array.Exists(new[] { "System", "Unity", "Mono." }, s => own.StartsWith(s, StringComparison.Ordinal));
#else
        return Array.Exists(assembly.GetReferencedAssemblies(), r => r.Name == name);
#endif
    }

    /// <summary>
    /// A static Dial does not exist until the game first touches its class, which may be the first hit of the first
    /// fight. The agent has to see it before that, so run the static initializers of every class that holds one.
    /// </summary>
    public static void WakeStaticDials()
    {
        var self = typeof(TakesRegistry).Assembly;
        var name = self.GetName().Name;
        foreach (var assembly in AppDomain.CurrentDomain.GetAssemblies())
        {
            if (assembly == self || assembly.IsDynamic || !MayUse(assembly, name)) continue;
            Type[] types;
            try { types = assembly.GetTypes(); }
            catch (ReflectionTypeLoadException e) { types = Array.FindAll(e.Types, t => t != null); }
            foreach (var type in types)
            {
                if (type.ContainsGenericParameters) continue;
                try
                {
                    foreach (var field in type.GetFields(BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.DeclaredOnly))
                    {
                        if (!field.FieldType.IsGenericType || field.FieldType.GetGenericTypeDefinition() != typeof(Dial<>)) continue;
                        RuntimeHelpers.RunClassConstructor(type.TypeHandle);
                        break;
                    }
                }
                catch (Exception e) { Debug.LogWarning("Takes could not read the dials in " + type.Name + ": " + (e.InnerException ?? e).Message); }
            }
        }
    }
}
#endif
