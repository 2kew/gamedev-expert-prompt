#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;

internal sealed class TakesPart
{
    public string Id, Name, Term, Notice;
    public string[] Dials;
}

internal sealed class TakesTake
{
    public string Id, Name, Say;
    public Dictionary<string, object> Set;
}

/// <summary>One round that passed every check in PROTOCOL.md against the dials this game has.</summary>
internal sealed class TakesRound
{
    public string Id, Ask, Start;
    public readonly List<TakesPart> Parts = new List<TakesPart>();
    public readonly List<TakesTake> Takes = new List<TakesTake>();
    public Dictionary<string, object> Base;
    readonly Dictionary<string, TakesPart> owner = new Dictionary<string, TakesPart>(StringComparer.Ordinal);

    public TakesTake Take(string id) { return Takes.Find(t => t.Id == id); }
    public TakesPart Part(string id) { return Parts.Find(p => p.Id == id); }
    public TakesPart Owner(string dial) { TakesPart part; return owner.TryGetValue(dial, out part) ? part : null; }

    sealed class Refused : Exception
    {
        public readonly bool Missing;
        public Refused(string why, bool missing = false) : base(why) { Missing = missing; }
    }

    /// <summary>Null with a reason when any part of the round does not fit. A missing dial may still be registered later.</summary>
    public static TakesRound Read(Dictionary<string, object> json, TakesRegistry dials, out string reason, out bool missing)
    {
        reason = null;
        missing = false;
        try { return Read(json, dials); }
        catch (Refused e) { reason = e.Message; missing = e.Missing; return null; }
    }

    static TakesRound Read(Dictionary<string, object> json, TakesRegistry dials)
    {
        var version = Get(json, "version");
        if (!(version is double) || (double)version != 1)
            throw new Refused("This game speaks protocol version 1, not " + TakesJson.Write(version) + ". Copy the matching runtime into the project.");
        var round = new TakesRound { Id = ReadId(json, "The round", false), Ask = Text(json, "ask", 160, "The round", false) };
        Text(json, "from", 40, "The round", false);
        foreach (var o in Items(json, "parts", 6))
        {
            var part = new TakesPart { Id = ReadId(o, "A part", true) };
            var where = "Part " + part.Id;
            part.Name = Text(o, "name", 24, where, true);
            part.Term = Text(o, "term", 32, where, false);
            part.Notice = Text(o, "notice", 120, where, false);
            if (round.Part(part.Id) != null) throw new Refused("Two parts have the id " + part.Id + ".");
            if (round.Parts.Exists(p => SameName(p.Name, part.Name))) throw new Refused("Two parts are called " + part.Name + ".");
            var names = Get(o, "dials") as List<object>;
            if (names == null || names.Count == 0) throw new Refused(where + " names no dials.");
            part.Dials = new string[names.Count];
            for (var i = 0; i < names.Count; i++)
            {
                var name = names[i] as string;
                if (!TakesSpec.IsDialName(name)) throw new Refused(where + " has an invalid dial name.");
                if (round.owner.ContainsKey(name)) throw new Refused("The dial " + name + " is in more than one place. It belongs to exactly one part.");
                round.owner.Add(name, part);
                part.Dials[i] = name;
            }
            round.Parts.Add(part);
        }
        foreach (var o in Items(json, "takes", 4))
        {
            var take = new TakesTake { Id = ReadId(o, "A take", true) };
            take.Name = Text(o, "name", 24, "Take " + take.Id, true);
            take.Say = Text(o, "say", 120, "Take " + take.Id, false);
            if (round.Take(take.Id) != null) throw new Refused("Two takes have the id " + take.Id + ".");
            if (round.Takes.Exists(t => SameName(t.Name, take.Name))) throw new Refused("Two takes are called " + take.Name + ".");
            take.Set = Get(o, "set") as Dictionary<string, object>;
            if (take.Set == null || take.Set.Count == 0) throw new Refused(take.Name + " sets no dials.");
            foreach (var name in take.Set.Keys)
                if (!round.owner.ContainsKey(name)) throw new Refused(take.Name + " sets " + name + ", which belongs to no part.");
            round.Takes.Add(take);
        }
        if (Get(json, "base") != null)
        {
            round.Base = json["base"] as Dictionary<string, object>;
            if (round.Base == null) throw new Refused("\"base\" must map dial names to values.");
            if (round.Base.Count == 0) round.Base = null; // It names nothing, so "yours" would be the original twice.
        }
        round.Start = Text(json, "start", 40, "The round", false) ?? round.Takes[0].Id;
        if (round.Take(round.Start) == null) throw new Refused("\"start\" names " + round.Start + ", which is not a take in this round.");

        // The values come last, so a wrong value is reported before a dial that may only be late.
        foreach (var take in round.Takes) Fit(take.Name, take.Set, dials);
        if (round.Base != null) Fit("The base", round.Base, dials);
        foreach (var name in round.owner.Keys) Known(name, dials);
        if (round.Base != null) foreach (var name in round.Base.Keys) Known(name, dials);
        return round;
    }

    static void Fit(string who, Dictionary<string, object> values, TakesRegistry dials)
    {
        foreach (var pair in new List<KeyValuePair<string, object>>(values))
        {
            var dial = dials.Find(pair.Key);
            if (dial == null) continue;
            var need = dial.Spec.Refuse(pair.Value);
            if (need != null) throw new Refused(who + " sets " + pair.Key + " to " + TakesJson.Write(pair.Value) + ". " + need);
            // The game reads a float, so that float is the value from here on.
            if (pair.Value is double) values[pair.Key] = TakesJson.FromFloat((float)(double)pair.Value);
            if (dial.Spec.Type == "color") values[pair.Key] = ((string)pair.Value).ToLowerInvariant();
        }
    }
    static void Known(string name, TakesRegistry dials)
    {
        if (dials.Find(name) == null) throw new Refused("This game has no dial called " + name + ".", true);
    }

    public static object Get(Dictionary<string, object> o, string key) { object v; return o.TryGetValue(key, out v) ? v : null; }
    static bool SameName(string a, string b) { return string.Equals(a.Trim(), b.Trim(), StringComparison.OrdinalIgnoreCase); }

    static List<Dictionary<string, object>> Items(Dictionary<string, object> json, string key, int max)
    {
        var list = Get(json, key) as List<object>;
        if (list == null || list.Count == 0 || list.Count > max) throw new Refused("\"" + key + "\" must be a list of 1 to " + max + ".");
        return list.ConvertAll(o => o as Dictionary<string, object> ?? throw new Refused("Everything in \"" + key + "\" must be an object."));
    }
    static string Text(Dictionary<string, object> o, string key, int max, string where, bool required)
    {
        var value = Get(o, key);
        if (value == null && !required) return null;
        var text = value as string;
        if (text == null || required && text.Trim().Length == 0 || text.Length > max) throw new Refused(where + " needs \"" + key + "\" to be text of at most " + max + " characters.");
        return text;
    }
    static string ReadId(Dictionary<string, object> o, string where, bool reserve)
    {
        var id = Get(o, "id") as string;
        var good = !string.IsNullOrEmpty(id) && id.Length <= 40;
        for (var i = 0; good && i < id.Length; i++)
        {
            var c = id[i];
            good = c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || i > 0 && (c == '_' || c == '-');
        }
        if (!good) throw new Refused(where + " needs an \"id\" of lowercase letters, digits, \"_\" or \"-\".");
        if (reserve && (id == TakesRuntime.Original || id == TakesRuntime.Yours)) throw new Refused(where + " uses the reserved id " + id + ".");
        return id;
    }
}
#endif
