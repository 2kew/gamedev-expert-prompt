#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;
using System.Globalization;
using UnityEngine;

/// <summary>
/// The pill, the card and the panel: what they say, and what every key, press and pad button does. It never touches the
/// engine. TakesScreen paints it and TakesDevices feeds it. The words come from the design and are the same in every engine.
/// </summary>
internal sealed partial class TakesOverlay
{
    enum Page { Main, Reveal, Receipt }

    readonly TakesRuntime takes;
    readonly TakesOptions options;
    TakesKeys keys;
    Page page;
    string at = "", hover = "", note = "", messageAt, message, flashTitle, flashText, flashSub;
    int caret, switches, opened, replays, keeps, mixes; // A hint goes away once its key has been used.
    double flashUntil = -1, repeatAt;
    bool lesson, waitForKey, wasComposing, showFocus, touch, drag, dragged, hadMoment, couldBlind;
    float dragY, scroll;
    int clock = -1, version;
    KeyCode closedWith;
    bool closedWithPad, closedWithPointer;

    public bool Open { get; private set; }
    /// <summary>What has the keyboard: a part, a button or the note.</summary>
    public string At { get { return at; } }
    /// <summary>Something looks different now, so the picture has to be built again.</summary>
    public bool Dirty = true;
    /// <summary>What they typed and have not sent yet. The driver carries it through a script reload.</summary>
    public string Draft { get { return note; } set { note = value ?? ""; caret = note.Length; } }
    public Action<string> Copy = _ => { };
    public Func<string> Paste = () => "";
    /// <summary>The note has the keyboard, so an input method may be switched on.</summary>
    public bool Writing { get { return takes.Captured && at == "note"; } }

    public TakesOverlay(TakesRuntime takes, TakesOptions options)
    {
        this.takes = takes;
        this.options = options;
        takes.Changed += Heard;
    }

    // ---------- What happened, in words

    bool Flashing { get { return flashUntil > takes.Now; } }
    void Flash(string title, string text, string sub, double seconds)
    {
        flashTitle = title;
        flashText = text;
        flashSub = sub;
        flashUntil = takes.Now + seconds;
        Dirty = true;
    }
    static string Count(int n, string one, string many) { return n == 1 ? one : string.Format(CultureInfo.InvariantCulture, many, n); }
    string Why { get { return takes.Round == null || string.IsNullOrEmpty(takes.Round.Ask) ? "" : "For: " + takes.Round.Ask; } }

    const string Ready = "New versions are ready", Reload = "Stop and start the game to load them.", Mix = " You come back to your own mix.";
    string HowToReload { get { return takes.RestartKeepsMix ? Reload + Mix : Reload; } }
    double restartAt;

    void Heard(TakesChange change, string part)
    {
        Dirty = true;
        switch (change)
        {
            case TakesChange.RoundLanded:
                page = Page.Main;
                message = null;
                // Never take the keyboard from a sentence they are typing.
                if (!Writing) at = "";
                if (takes.Captured) Focus(at);
                Flash(Count(takes.Round.Takes.Count, "1 version to try", "{0} versions to try"), Why, "Your game is the same until you switch.", 9);
                break;
            case TakesChange.RoundRefused:
                Flash("Those did not fit", "You are still on what you had. Your agent has been told why.", null, 7);
                break;
            case TakesChange.RestartNeeded:
                restartAt = takes.Now;
                Flash(Ready, HowToReload, null, 9);
                break;
            case TakesChange.Switched:
                switches++;
                page = Page.Main;
                message = null;
                lesson = keeps == 0;
                if (takes.IsBlind) { Flash(null, null, null, 1.8); break; }
                if (takes.KeptCount > 0 && !takes.Aside) mixes++;
                Flash(null, takes.Aside ? "The game exactly as it was. Your kept " + Count(takes.KeptCount, "part comes", "parts come") + " back when you switch."
                    : takes.KeptCount == takes.Round.Parts.Count ? "Every part is kept, so nothing changes. Release one first." : takes.Current.Say, null, opened > 0 ? 1.8 : 3.6);
                break;
            case TakesChange.Kept:
                keeps++;
                lesson = false;
                var term = takes.Round.Part(part).Term;
                Tell(part, "Kept from " + takes.Slot(takes.Source(part)).Name + "." + (string.IsNullOrEmpty(term) ? "" : " The word for this is " + term + ".")
                    + (mixes > 0 || takes.Current.Id == TakesRuntime.Original ? "" : touch ? " Now pick another letter to change the rest." : " Now press " + Label(options.Next) + " to change the rest."));
                break;
            case TakesChange.Released:
                keeps++;
                lesson = false;
                Tell(part, "Released. " + takes.Round.Part(part).Name + " changes with the version again.");
                break;
            case TakesChange.Amount:
                keeps++;
                lesson = false;
                var step = new[] { "Much less", "A bit less", "Back to how it came", "A bit more", "Much more" }[Array.IndexOf(TakesRuntime.Steps, takes.Amount(part))];
                Tell(part, step + ", kept from " + takes.Slot(takes.Source(part)).Name + ". "
                    + (touch ? takes.HasMoment ? "Tap Replay" : "Close this" : "Press " + Label(takes.HasMoment ? options.Replay : options.Panel)) + " to feel it.");
                break;
            case TakesChange.BlindStarted:
                page = Page.Main;
                at = "";
                Flash(null, "The names are hidden. One of these is the original.", LeftOut(), 7);
                Close();
                break;
            case TakesChange.BlindStopped:
                at = "";
                break;
            case TakesChange.Picked:
                page = Page.Reveal;
                at = "first";
                break;
            case TakesChange.Answered:
                flashUntil = -1;
                message = null;
                Draft = "";
                if (takes.Sent.Action == "more") { page = Page.Main; Close(); }
                else { page = Page.Receipt; at = "first"; }
                break;
        }
    }

    void Tell(string part, string words) { Focus("part:" + part); messageAt = at; message = words; }

    string LeftOut()
    {
        string full = null, twins = null;
        foreach (var o in takes.BlindLeftOut)
            if (o.Twin == null) full = full == null ? o.Name : full + " and " + o.Name;
            else twins = (twins == null ? "" : twins + ". ") + o.Name + ", the same as " + (o.Twin == "Your mix" ? "your mix" : o.Twin);
        return (full == null ? "" : "Left out: " + full + ". Four is the most.") + (full != null && twins != null ? " " : "") + (twins == null ? "" : "Left out: " + twins + ".");
    }

    /// <summary>The printed character of a key, or what a US keyboard has there. Both work, so neither label lies.</summary>
    string Label(KeyCode key)
    {
        var usual = key == KeyCode.RightBracket ? "]" : key == KeyCode.LeftBracket ? "[" : key == KeyCode.Backslash ? "\\" : key == KeyCode.Backspace ? "Bksp" : null;
        var printed = keys == null || key == KeyCode.Backspace ? null : keys.Printed(key);
        if (!string.IsNullOrEmpty(printed) && printed.Length == 1 && !"[]\\".Contains(printed)) return printed.ToUpperInvariant();
        return usual ?? key.ToString().Replace("Alpha", "").Replace("Keypad", "Num ");
    }

    // One line, always in the same place above the parts. What just happened wins until they move on.
    string Help()
    {
        if (message != null && messageAt == at) return message;
        if (page == Page.Receipt) return "";
        var n = takes.KeptCount;
        switch (at)
        {
            case "replay": return "The same moment again, so each version gets a fair try.";
            case "blind": return "Hides the names and slips the original in. Find out what you like, not what sounds good.";
            case "note": return "Enter sends it. You go straight back to the game.";
            case "send": return takes.Aside ? "New versions, starting from the original plus the " + Count(n, "part", "{0} parts") + " you kept." : "New versions, starting from what you have now.";
            case "use": return "Your agent builds exactly this into the game.";
            case "none": return "Nothing gets built. Your agent is told the game was fine.";
        }
        if (takes.Aside) return "This is the untouched game. Your " + Count(n, "kept part is set aside and comes", "{0} kept parts are set aside and come") + " back when you switch.";
        var part = Part(at);
        if (takes.Fresh) { if (lesson || part == null) return (touch ? "Pick a letter to try one." : "Press " + Label(options.Next) + " to try the first.") + " Nothing has changed yet."; }
        else if (lesson || part == null) return "Keep what you like, then switch. Kept parts stay put.";
        return takes.Settled(part) && !takes.IsKept(part) ? "The same in every version this round." : takes.Round.Part(part).Notice ?? "";
    }

    static string Part(string focus) { return focus.StartsWith("part:", StringComparison.Ordinal) ? focus.Substring(5) : null; }

    // ---------- What can have the keyboard, in order

    List<string> Stops()
    {
        var stops = new List<string>();
        if (page == Page.Reveal && takes.Revealed != null) stops.AddRange(new[] { "first", "write", "play" });
        else if (page == Page.Receipt && takes.Sent != null)
        {
            stops.Add("first");
            if (takes.Sent.Action == "use") stops.Add("copy");
        }
        else if (takes.IsBlind)
        {
            stops.Add("pick");
            if (takes.HasMoment) stops.Add("replay");
            stops.Add("stop");
        }
        else if (takes.Round == null) stops.AddRange(new[] { "note", "send" });
        else
        {
            foreach (var part in takes.Round.Parts) stops.Add("part:" + part.Id);
            if (takes.HasMoment) stops.Add("replay");
            if (takes.CanBlind) stops.Add("blind");
            stops.AddRange(new[] { "note", "send", takes.Current.Id == TakesRuntime.Original ? "none" : "use" });
        }
        return stops;
    }

    void Focus(string stop)
    {
        var stops = Stops();
        var next = stops.Contains(stop) ? stop : stops[0];
        if (next != at)
        {
            // Moving on inside the panel ends the lesson, so a part can explain itself.
            if (at != "" && Open && takes.Captured) lesson = false;
            if (messageAt != next) message = null;
        }
        if (next == "note" && at != "note") { waitForKey = true; caret = note.Length; }
        at = next;
        showFocus = Dirty = true;
    }
    void Move(int by)
    {
        var stops = Stops();
        var i = stops.IndexOf(at);
        Focus(stops[i < 0 ? 0 : (i + by + stops.Count) % stops.Count]);
    }

    // ---------- Actions

    void Act(string act, string arg = null)
    {
        switch (act)
        {
            case "next": case "previous":
                if (takes.Round == null) Flash("Nothing to switch yet", (touch ? "Tap here" : "Press " + Label(options.Panel)) + " and say what feels wrong.", null, 3.5);
                else if (act == "next") takes.Next();
                else takes.Previous();
                break;
            case "go":
                int number;
                if (!takes.IsBlind) takes.SwitchTo(arg);
                else if (int.TryParse(arg, NumberStyles.None, CultureInfo.InvariantCulture, out number)) takes.SwitchToNumber(number - 1);
                break;
            case "panel": if (Open) Close(); else Show(); break;
            case "close": Close(); break;
            case "keep": takes.ToggleKeep(arg); break;
            case "less": takes.Less(arg); break;
            case "more": takes.More(arg); break;
            case "replay":
                if (!takes.Replay()) break;
                replays++;
                Close();
                break;
            case "blind": takes.StartBlind(); break;
            case "pick": takes.Pick(); break;
            case "stop": takes.StopBlind(); Focus(at); break;
            case "write": page = Page.Main; Focus("note"); break;
            case "send": takes.Answer("more", note); break;
            case "use": case "none": takes.Answer(act, note); break;
            case "play": page = Page.Main; Close(); break;
            case "copy":
                Copy(takes.Sent.Json ?? "");
                message = "Copied. Paste it to your agent.";
                messageAt = at;
                break;
        }
        Dirty = true;
    }
    /// <summary>What Enter, Space and A do on the thing that has the keyboard.</summary>
    void Press()
    {
        if (Part(at) != null) takes.ToggleKeep(Part(at));
        else if (at == "first") Act(page == Page.Receipt ? "play" : takes.Revealed != null && takes.Revealed.Id == TakesRuntime.Original ? "none" : "use");
        else if (at != "note") Act(at);
    }

    void Show()
    {
        opened++;
        Open = true;
        flashUntil = -1;
        message = null;
        lesson = keeps == 0;
        if (page == Page.Receipt || page == Page.Reveal && takes.Revealed == null) page = Page.Main;
        takes.Captured = true;
        var stop = at;
        at = "";
        Focus(stop);
    }
    void Close()
    {
        Open = false;
        takes.Captured = false;
        Dirty = true;
    }

    // ---------- One frame

    public void Frame(TakesKeys input)
    {
        keys = input;
        if (version != options.Version) { version = options.Version; Dirty = true; }
        if (options.Overlay)
        {
            // The press that closes the panel is often still down. The game must not take it as its own.
            var open = Open;
            Point();
            if (open && !Open) closedWithPointer = true;
            open = Open;
            Pad();
            if (open && !Open) closedWithPad = true;
            open = Open;
            Type();
            if (open && !Open) closedWith = input.Latest();
        }
        else if (Open) Close();
        if (closedWith != KeyCode.None && !input.Held(closedWith)) closedWith = KeyCode.None;
        if (!input.PadHeld) closedWithPad = false;
        if (!input.Holding) closedWithPointer = false;
        TakesRuntime.SetBusyKeys(options.Overlay && (input.PadModifier || closedWith != KeyCode.None || closedWithPad || closedWithPointer));

        if (flashUntil >= 0 && !Flashing) { flashUntil = -1; Dirty = true; }
        var second = takes.Sent == null ? -1 : (int)(takes.Now - takes.Sent.At);
        if (second != clock) { clock = second; Dirty = true; }
        if (hadMoment != takes.HasMoment || couldBlind != takes.CanBlind)
        {
            hadMoment = takes.HasMoment;
            couldBlind = takes.CanBlind;
            Dirty = true;
        }
    }

    // The printed character counts first, then the place on the keyboard. AltGr is part of typing a character.
    string Action()
    {
        if (keys.Fresh && !keys.Command && (!keys.Control || keys.Alt))
            for (var i = 0; i < keys.Text.Length; i++)
            {
                var c = keys.Text[i];
                var key = c == ']' ? KeyCode.RightBracket : c == '[' ? KeyCode.LeftBracket : c == '\\' ? KeyCode.Backslash : KeyCode.None;
                if (key == KeyCode.None) continue;
                if (key == options.Next) return "next";
                if (key == options.Previous) return "previous";
                if (key == options.Panel) return "panel";
                if (key == options.Replay) return "replay";
            }
        if (keys.Control || keys.Alt || keys.Command) return null;
        return keys.Down(options.Next) ? "next" : keys.Down(options.Previous) ? "previous" : keys.Down(options.Panel) ? "panel" : keys.Down(options.Replay) ? "replay" : null;
    }

    void Type()
    {
        if (Writing) { Write(); return; }
        var action = Action();
        if (!takes.Captured)
        {
            if (action == null || action == "replay" && !takes.HasMoment || keys.TypingInGame) return;
            if (action == "panel" && Open) { takes.Captured = true; Focus(at); }
            else Act(action);
            return;
        }
        if (action == "panel" || keys.Down(KeyCode.Escape))
        {
            Close();
            return;
        }
        if (action != null) { Act(action); return; }
        if (keys.Control || keys.Alt || keys.Command) return;

        string part;
        var tab = Tab();
        if (tab != null) { Act("go", tab); return; }
        for (var n = 0; n < 6; n++)
        {
            if (!keys.Down(KeyCode.Alpha1 + n) && !keys.Down(KeyCode.Keypad1 + n)) continue;
            if (takes.IsBlind) takes.SwitchToNumber(n);
            else if (page == Page.Main && takes.Round != null && n < takes.Round.Parts.Count)
            {
                Focus("part:" + takes.Round.Parts[n].Id);
                takes.ToggleKeep(takes.Round.Parts[n].Id);
            }
            return;
        }
        if (keys.Down(KeyCode.DownArrow) || keys.Down(KeyCode.Tab) && !keys.Shift) Move(1);
        else if (keys.Down(KeyCode.UpArrow) || keys.Down(KeyCode.Tab)) Move(-1);
        else if (keys.Down(KeyCode.LeftArrow)) { if ((part = Part(at)) != null) takes.Less(part); else Move(-1); }
        else if (keys.Down(KeyCode.RightArrow)) { if ((part = Part(at)) != null) takes.More(part); else Move(1); }
        else if (keys.Enter && Part(at) != null) Focus("note");
        else if (keys.Enter || keys.Down(KeyCode.Space)) Press();
    }

    // A to D, O and Y. A layout without Latin letters falls back to where they sit.
    string Tab()
    {
        if (takes.IsBlind || takes.Round == null) return null;
        var letter = '\0';
        if (keys.Fresh)
            foreach (var c in keys.Text)
                if (c >= 'a' && c <= 'z' || c >= 'A' && c <= 'Z') letter = char.ToUpperInvariant(c);
        for (var i = 0; i < takes.AllSlots.Count; i++)
        {
            var own = takes.AllSlots[i].Letter[0];
            if (letter != '\0' ? letter == own : keys.Down(KeyCode.A + (own - 'A'))) return takes.AllSlots[i].Id;
        }
        return null;
    }

    // In the note every character is text.
    void Write()
    {
        var composing = keys.Composing.Length > 0;
        if (composing || wasComposing)
        {
            if (composing || keys.Text.Length > 0) Dirty = true;
            wasComposing = composing;
            if (!composing) Insert(keys.Text);
            return; // Enter and Escape belong to the input method here.
        }
        if (keys.Enter)
        {
            if (note.Trim().Length > 0 || takes.Round != null) Act("send");
            return;
        }
        if (keys.Down(KeyCode.Escape)) { Close(); return; }
        if (keys.Down(KeyCode.UpArrow) || keys.Down(KeyCode.Tab) && keys.Shift) { Move(-1); return; }
        if (keys.Down(KeyCode.DownArrow) || keys.Down(KeyCode.Tab)) { Move(1); return; }

        // The key that led here may still be repeating.
        if (waitForKey && !keys.Fresh) return;
        waitForKey = false;
        if ((keys.Control && !keys.Alt) || keys.Command)
        {
            if (keys.Down(KeyCode.V)) Insert(Paste());
            return;
        }
        if (Repeats(KeyCode.Backspace) && caret > 0) Erase(caret - (caret > 1 && char.IsLowSurrogate(note[caret - 1]) ? 2 : 1), caret);
        else if (Repeats(KeyCode.Delete) && caret < note.Length) Erase(caret, caret + (char.IsHighSurrogate(note[caret]) && caret + 1 < note.Length ? 2 : 1));
        else if (Repeats(KeyCode.LeftArrow)) MoveCaret(caret - (caret > 1 && char.IsLowSurrogate(note[caret - 1]) ? 2 : 1));
        else if (Repeats(KeyCode.RightArrow)) MoveCaret(caret + (caret < note.Length && char.IsHighSurrogate(note[caret]) ? 2 : 1));
        else if (keys.Down(KeyCode.Home)) MoveCaret(0);
        else if (keys.Down(KeyCode.End)) MoveCaret(note.Length);
        if (keys.Text.Length > 0) Insert(keys.Text);
    }
    void MoveCaret(int to) { caret = Math.Max(0, Math.Min(note.Length, to)); Dirty = true; }
    void Erase(int from, int to) { note = note.Remove(from, to - from); caret = from; Dirty = true; }
    void Insert(string text)
    {
        var clean = new System.Text.StringBuilder();
        foreach (var c in text ?? "") if (c >= ' ' && c != '\x7f') clean.Append(c); else if (c == '\n' || c == '\t') clean.Append(' ');
        var room = Math.Min(clean.Length, 500 - note.Length);
        if (room > 0 && char.IsHighSurrogate(clean[room - 1]) && room < clean.Length) room--;
        if (room <= 0) return;
        note = note.Insert(caret, clean.ToString(0, room));
        caret += room;
        Dirty = true;
    }
    bool Repeats(KeyCode key)
    {
        if (keys.Down(key)) { repeatAt = takes.Now + 0.4; return true; }
        if (!keys.Held(key) || takes.Now < repeatAt) return false;
        repeatAt = takes.Now + 0.04;
        return true;
    }

    // Hold View, then the d-pad: right next, left previous, down panel, up replay. In the panel the d-pad works alone.
    void Pad()
    {
        if (keys.PadModifier)
        {
            if (keys.PadRight) Act("next");
            else if (keys.PadLeft) Act("previous");
            else if (keys.PadDown) Act("panel");
            else if (keys.PadUp && takes.HasMoment) Act("replay");
            return;
        }
        if (!takes.Captured) return;
        string part;
        if (keys.PadDown) Move(1);
        else if (keys.PadUp) Move(-1);
        else if (keys.PadLeft) { if ((part = Part(at)) != null) takes.Less(part); else Move(-1); }
        else if (keys.PadRight) { if ((part = Part(at)) != null) takes.More(part); else Move(1); }
        else if (keys.PadA) Press();
        else if (keys.PadB) Close();
    }

    // A mouse acts when it goes down. A finger acts when it lifts, because it may be scrolling.
    void Point()
    {
        float x = keys.X / scale, y = keys.Y / scale;
        if (keys.Pressed && touch != keys.Touch) { touch = keys.Touch; Dirty = true; }
        var hit = Under(x, y);
        var over = keys.Touch ? "" : hit.Act == null ? "" : hit.Focus ?? hit.Act;
        if (over != hover) { hover = over; Dirty = true; }
        var inside = box.Contains(x, y);
        if (Open && inside && keys.Scroll != 0) { scroll -= keys.Scroll * 42; showFocus = false; Dirty = true; }
        if (keys.Pressed)
        {
            drag = keys.Touch && inside;
            dragged = false;
            dragY = y;
            if (!inside)
            {
                if (Open && narrow) Close(); else if (takes.Captured) { takes.Captured = false; Dirty = true; }
            }
            else if (!drag) Tap(hit);
        }
        if (!drag) return;
        if (!dragged && Math.Abs(y - dragY) > 10) dragged = true;
        if (dragged && y != dragY) { scroll -= y - dragY; dragY = y; showFocus = false; Dirty = true; }
        if (keys.Released) { if (!dragged) Tap(hit); drag = false; }
        else if (!keys.Holding) drag = false;
    }
    /// <summary>The pill or the panel is at this place, in pixels from the top left.</summary>
    public bool Covers(float x, float y) { return box.Contains(x / scale, y / scale); }
    TakesHit Under(float x, float y)
    {
        if (picture != null) for (var i = picture.Hits.Count - 1; i >= 0; i--) if (picture.Hits[i].Contains(x, y)) return picture.Hits[i];
        return new TakesHit();
    }
    // The pill never takes the keyboard. Anything in the panel does.
    void Tap(TakesHit hit)
    {
        if (Open) { takes.Captured = true; Dirty = true; }
        if (hit.Focus != null && Open) Focus(hit.Focus);
        if (hit.Act == "focus" || hit.Act == null) return;
        if (hit.Act == "press") Press(); else Act(hit.Act, hit.Arg);
    }
}
#endif
