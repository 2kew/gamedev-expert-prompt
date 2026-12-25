using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text.RegularExpressions;
using System.Threading;
using NUnit.Framework;
using UnityEngine;
using Is = UnityEngine.TestTools.Constraints.Is;
using UnityEngine.TestTools.Constraints;
using Json = System.Collections.Generic.Dictionary<string, object>;

/// <summary>A keyboard, mouse, finger and pad that do what a test says.</summary>
internal sealed class TakesFakeKeys : TakesKeys
{
    public readonly HashSet<KeyCode> Went = new HashSet<KeyCode>(), Are = new HashSet<KeyCode>();
    public readonly Dictionary<KeyCode, string> Layout = new Dictionary<KeyCode, string>();
    public bool GameIsTyping;
    public override bool Down(KeyCode key) { return Went.Contains(key); }
    public override bool Held(KeyCode key) { return Are.Contains(key) || Went.Contains(key); }
    public override KeyCode Latest() { return Went.FirstOrDefault(k => k < KeyCode.RightShift || k > KeyCode.AltGr); }
    public override string Printed(KeyCode key) { string s; return Layout.TryGetValue(key, out s) ? s : null; }
    public override bool TypingInGame { get { return GameIsTyping; } }
}

/// <summary>The real runtime and the real overlay in a throwaway folder, playing round 1 of the design.</summary>
internal sealed class TakesStage : IDisposable
{
    public readonly TakesFakeKeys Keys = new TakesFakeKeys();
    public readonly TakesOptions Options = new TakesOptions();
    public readonly TakesRuntime Takes;
    public readonly TakesOverlay View;
    public readonly TakesRegistry Dials = new TakesRegistry();
    public int Width = 1280, Height = 720, Replays;
    public Func<string, int, bool, float> Measure = (text, size, bold) => text.Length * size * (bold ? 0.56f : 0.51f);
    readonly string folder = Path.Combine(Path.GetTempPath(), "takes-" + Guid.NewGuid().ToString("N"));
    int rounds, built;
    double time = 100;

    static readonly string[] table = {
        "hitstop_ms 0 250 0 130 22 55", "kick_px 0 24 0 13 0 3", "kick_ms 0 400 0 240 0 110", "punch_zoom 0 0.12 0 0.02 0 0.05", "knock_px 0 700 14 22 34 400",
        "lift_px 0 320 0 0 0 170", "flash_ms 0 160 0 50 75 0", "squash 0 0.8 0 0.62 0.2 0.36", "stun_ms 0 1200 120 620 300 900", "debris 0 40 0 14 3 18",
        "hit_gain 0 1.2 0.35 1 0.8 0.85", "windup_ms 20 400 120 210 40 130", "recover_ms 60 600 260 300 110 220", "lunge_px 0 90 0 12 52 20" };
    static string Set(int column, string sound)
    {
        return "{" + string.Join(",", table.Select(r => r.Split(' ')).Select(r => "\"" + r[0] + "\":" + r[column])) + ",\"hit_sound\":\"" + sound + "\"}";
    }
    public static readonly string Heavy = Take("heavy", "Heavy", "You hammer them into the ground. The hit lives in the pause.", Set(4, "thud"));
    public static readonly string Quick = Take("quick", "Quick", "The spade is already there. You never wait for it.", Set(5, "crack"));
    public static readonly string Launch = Take("launch", "Launch", "One hit clears the row. Watch where they land.", Set(6, "clang"));
    public static string Take(string id, string name, string say, string set) { return "{\"id\":\"" + id + "\",\"name\":\"" + name + "\",\"say\":\"" + say + "\",\"set\":" + set + "}"; }
    const string parts = "[{'id':'freeze','name':'Freeze on hit','term':'hitstop','notice':'The game holds still for a blink when the spade lands.','dials':['hitstop_ms']},"
        + "{'id':'camera','name':'Camera kick','term':'screen shake','notice':'The whole view jolts away from the hit.','dials':['kick_px','kick_ms','punch_zoom']},"
        + "{'id':'shove','name':'Where they go','term':'knockback','notice':'How far and how high a turnip travels after the hit.','dials':['knock_px','lift_px']},"
        + "{'id':'react','name':'How they take it','term':'hit reaction','notice':'The flash, the squash, the dirt, and how long they stay dazed.','dials':['flash_ms','squash','stun_ms','debris']},"
        + "{'id':'sound','name':'Hit sound','term':'impact sound','notice':'The noise the spade makes when it lands.','dials':['hit_sound','hit_gain']},"
        + "{'id':'swing','name':'Swing','term':'wind-up and recovery','notice':'How long the spade takes to come round and back. This one changes how soon you hit.','dials':['windup_ms','recover_ms','lunge_px']}]";

    public TakesStage(bool moment = true)
    {
        Directory.CreateDirectory(Path.Combine(folder, ".takes"));
        AddDials(Dials);
        if (moment) Dials.SetMoment(() => Replays++);
        Takes = new TakesRuntime(folder, "Root Cause", Dials);
        View = new TakesOverlay(Takes, Options);
        Takes.Start();
        Until(() => File.Exists(Path.Combine(folder, ".takes", "live.json")));
    }
    public static void AddDials(TakesRegistry to)
    {
        foreach (var r in table.Select(l => l.Split(' ')))
            to.AddDial(TakesSpec.Number(r[0], F(r[3]), F(r[1]), F(r[2])), F(r[3]), TakesSpec.ToFloat);
        to.AddDial(TakesSpec.Choice("hit_sound", "tick", new[] { "tick", "thud", "crack", "clang", "boom" }), "tick", TakesSpec.ToText);
    }
    static float F(string s) { return float.Parse(s, System.Globalization.CultureInfo.InvariantCulture); }

    public void Dispose() { Takes.Stop(); Directory.Delete(folder, true); }

    public TakesStage Until(Func<bool> done)
    {
        var end = DateTime.UtcNow.AddSeconds(8);
        while (!done()) { if (DateTime.UtcNow > end) throw new Exception("Nothing happened in 8 seconds."); Frame(0.001); Thread.Sleep(2); }
        return this;
    }
    public TakesStage Frame(double seconds = 0.05)
    {
        time += seconds;
        View.Frame(Keys);
        Takes.Tick(time, seconds);
        if (View.Dirty || built != Width * 10000 + Height) { built = Width * 10000 + Height; View.Build(Width, Height, Measure); }
        Keys.Went.Clear();
        Keys.Text = "";
        Keys.Fresh = Keys.Pressed = Keys.Released = Keys.PadUp = Keys.PadDown = Keys.PadLeft = Keys.PadRight = Keys.PadA = Keys.PadB = false;
        Keys.Scroll = 0;
        return this;
    }
    public TakesStage Wait(double seconds) { for (; seconds > 0; seconds -= 0.2) Frame(Math.Min(0.2, seconds)); return this; }

    public static string RoundJson(string id, string ask, params string[] takes)
    {
        return "{\"version\":1,\"id\":\"" + id + "\",\"ask\":\"" + ask + "\",\"parts\":" + parts.Replace('\'', '"') + ",\"takes\":[" + string.Join(",", takes.Length == 0 ? new[] { Heavy, Quick, Launch } : takes) + "]}";
    }
    public TakesStage Round(string ask = "hits feel weak", params string[] takes)
    {
        var id = "r" + ++rounds;
        File.WriteAllText(Path.Combine(folder, ".takes", "round.json"), RoundJson(id, ask, takes));
        return Until(() => Takes.Round != null && Takes.Round.Id == id || Takes.RefusedRound == id).Frame();
    }

    /// <summary>A round that needs a dial from code this game has not loaded.</summary>
    public TakesStage Restart(string start = "\"base\":{\"hitstop_ms\":130},")
    {
        Wait(4); // Just after the start a dial may only be late.
        var id = "r" + ++rounds;
        File.WriteAllText(Path.Combine(folder, ".takes", "round.json"), RoundJson(id, "a dodge").Replace("\"version\":1", "\"version\":1," + start + "\"restart\":true").Replace("\"hitstop_ms\"]", "\"hitstop_ms\",\"dodge_ms\"]"));
        return Until(() => Takes.NeedsRestart == id).Frame();
    }

    /// <summary>Presses and lets go, with the character a US keyboard prints unless another is given.</summary>
    public TakesStage Press(KeyCode key, string text = null)
    {
        Keys.Went.Add(key);
        Keys.Fresh = true;
        Keys.Text = text ?? (key == KeyCode.RightBracket ? "]" : key == KeyCode.LeftBracket ? "[" : key == KeyCode.Backslash ? "\\" : key == KeyCode.Space ? " "
            : key >= KeyCode.A && key <= KeyCode.Z ? key.ToString().ToLowerInvariant() : key >= KeyCode.Alpha1 && key <= KeyCode.Alpha6 ? ((char)key).ToString() : "");
        return Frame().Frame();
    }
    public TakesStage Type(string words) { foreach (var c in words) Press(KeyCode.F5, c.ToString()); return this; }

    public TakesStage Do(Action<TakesRuntime> act) { act(Takes); return Frame(); }
    public TakesHit Find(string act, string arg = null)
    {
        foreach (var h in View.Picture.Hits) if (h.Act == act && (arg == null || h.Arg == arg || h.Focus == arg)) return h;
        throw new Exception("Nothing to press for " + act + " " + arg + " in: " + Words);
    }
    public bool Offers(string act, string arg = null) { return View.Picture.Hits.Any(h => h.Act == act && (arg == null || h.Arg == arg || h.Focus == arg)); }
    public TakesStage Click(string act, string arg = null, bool touch = false) { var h = Find(act, arg); return ClickAt((h.X + h.W / 2) * View.Scale, (h.Y + h.H / 2) * View.Scale, touch); }
    public TakesStage ClickAt(float x, float y, bool touch = false)
    {
        Keys.X = x;
        Keys.Y = y;
        Keys.Touch = touch;
        Keys.Pressed = Keys.Holding = true;
        Frame();
        Keys.Released = true;
        Keys.Holding = false;
        return Frame();
    }
    /// <summary>Everything on screen, in reading order.</summary>
    public string Words { get { return string.Join(" ", View.Picture.Items.Where(i => i.Shape == TakesShape.Text).Select(i => i.Words)); } }
}

public class OverlayTests
{
    TakesStage stage;
    [TearDown] public void TearDown() { if (stage != null) stage.Dispose(); stage = null; }

    TakesStage Open(bool moment = true) { return stage = new TakesStage(moment); }
    TakesStage Heavy() { return Open().Round().Press(KeyCode.RightBracket); }
    // A line may break anywhere, so only the words count.
    void Says(params string[] all) { foreach (var words in all) StringAssert.Contains(words, stage.Words); }
    void Silent(params string[] all) { foreach (var words in all) StringAssert.DoesNotContain(words, stage.Words); }
    const KeyCode Next = KeyCode.RightBracket, Panel = KeyCode.Backslash;

    // ---------- The states of the design, word for word

    [Test] public void No_round_yet()
    {
        Open().Frame();
        Says("O Original \\ ask for changes");
        Assert.IsFalse(stage.Offers("next"));
        stage.Press(Next);
        Says("Nothing to switch yet Press \\ and say what feels wrong.");
        stage.Press(Panel);
        Says("Takes", "Close \\", "What feels wrong? Say it in your own words. Your agent sends back versions you can play right here.", "Send Enter");
        stage.Press(KeyCode.Return, "\r");
        Assert.IsNull(stage.Takes.Sent, "an empty note is not an answer");
        stage.Type("hits feel weak").Press(KeyCode.Return, "\r");
        Assert.AreEqual("hits feel weak", stage.Takes.Sent.Note);
        Assert.IsFalse(stage.View.Open);
        Says("Sent 0:00");
        stage.Press(Panel);
        Says("Sent. 0:00 Keep playing. New versions land right here.");
    }

    [Test] public void A_round_lands_and_changes_nothing()
    {
        Open().Round();
        Says("< ", "3 versions to try", "For: hits feel weak Your game is the same until you switch. ] try the first", ">");
        Assert.AreEqual("original", stage.Takes.Current.Id);
        stage.Wait(9.1);
        Says("O Original ] try the first");
        stage.Press(Panel);
        Says("For: hits feel weak", "Press ] to try the first. Nothing has changed yet.", "Leave it as it was");
        stage.Press(Next);
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        Says("Heavy You hammer them into the ground. The hit lives in the pause.", "Keep what you like, then switch. Kept parts stay put.", "Get new versions Use this");
    }

    [Test] public void One_version_reads_as_one() { Open().Round("hits feel weak", TakesStage.Heavy); Says("1 version to try"); }

    [Test] public void Cards_after_a_switch()
    {
        Heavy();
        Says("A Heavy You hammer them into the ground. The hit lives in the pause. ] next \\ keep or answer");
        stage.Wait(3);
        Says("] next");
        stage.Wait(0.8);
        Silent("] next", "keep or answer");
        stage.Press(Next).Wait(4);
        Says("B Quick \\ keep or answer");
        stage.Press(Panel).Press(Panel).Press(Next).Frame();
        Says("C Launch One hit clears the row. Watch where they land. Bksp same moment again");
        Silent("] next");
        stage.Wait(1.9);
        Silent("One hit");
    }

    [Test] public void Keeping_releasing_and_turning()
    {
        Heavy().Press(Panel).Press(KeyCode.Space);
        Says("Kept from Heavy. The word for this is hitstop. Now press ] to change the rest.", "Kept");
        stage.Press(KeyCode.DownArrow);
        Says("The whole view jolts away from the hit.");
        stage.Press(KeyCode.UpArrow).Press(KeyCode.Space);
        Says("Released. Freeze on hit changes with the version again.");
        stage.Press(KeyCode.C, "c").Press(KeyCode.LeftArrow);
        Says("A bit less, kept from Launch. Press Bksp to feel it.");
        stage.Press(KeyCode.LeftArrow);
        Says("Much less, kept from Launch.");
        stage.Press(KeyCode.RightArrow).Press(KeyCode.RightArrow);
        Says("Back to how it came, kept from Launch.");
        stage.Press(KeyCode.RightArrow);
        Says("A bit more, kept from Launch.");
        stage.Press(KeyCode.RightArrow);
        Says("Much more, kept from Launch.");
        stage.Press(Panel).Wait(4);
        Says("C Launch 1 kept");
    }

    [Test] public void Without_a_moment_the_panel_key_is_named()
    {
        Open(false).Round().Press(Next).Press(Panel).Press(KeyCode.LeftArrow);
        Says("Press \\ to feel it.");
        Assert.IsFalse(stage.Offers("press", "replay"));
    }

    [Test] public void The_original_sets_kept_parts_aside()
    {
        Heavy().Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.Alpha2).Press(KeyCode.O, "o");
        Says("Original The game exactly as it was. This is the untouched game. Your 2 kept parts are set aside and come back when you switch.", "Leave it as it was");
        Assert.IsFalse(stage.Offers("less"));
        stage.Press(KeyCode.Return, "\r").Press(KeyCode.DownArrow);
        Says("New versions, starting from the original plus the 2 parts you kept.");
        stage.Press(KeyCode.DownArrow);
        Says("Nothing gets built. Your agent is told the game was fine.");
        stage.Press(Panel).Press(Next).Press(KeyCode.LeftBracket);
        Says("The game exactly as it was. Your kept parts come back when you switch.", "2 set aside");
        stage.Press(Panel).Press(KeyCode.Alpha1);
        Says("Released. Freeze on hit changes with the version again.");
        stage.Press(KeyCode.DownArrow);
        Says("Your kept part is set aside and comes back when you switch.");
        stage.Press(Panel).Press(Next).Press(KeyCode.LeftBracket);
        Says("Your kept part comes back when you switch.", "1 set aside");
    }

    [Test] public void Every_part_kept()
    {
        Heavy().Press(Panel);
        for (var k = KeyCode.Alpha1; k <= KeyCode.Alpha6; k++) stage.Press(k);
        stage.Press(Panel).Press(Next);
        Says("Every part is kept, so nothing changes. Release one first.");
    }

    [Test] public void A_part_nobody_touches()
    {
        Open().Round("hits feel weak", TakesStage.Take("soft", "Soft", "Softer.", "{\"hitstop_ms\":40}")).Press(Next).Press(Panel).Press(KeyCode.DownArrow);
        Says("Same", "The same in every version this round.");
        Assert.IsFalse(stage.Offers("keep", "camera"));
    }

    [Test] public void Held_values_have_no_letter_and_no_keep()
    {
        Heavy().Press(Panel).Press(KeyCode.Alpha1).Press(Next).Press(Panel).Round("heavier, less shake");
        stage.Wait(9.1);
        Says("< > As you left it");
        stage.Press(Panel);
        Says("As you left it");
        Assert.IsFalse(stage.Offers("keep"));
        Assert.IsFalse(stage.Offers("less"));
    }

    [Test] public void The_blind_test_from_start_to_pick()
    {
        Heavy().Wait(6).Press(Next).Wait(2.5).Press(Panel);
        Says("Test me blind");
        stage.Takes.Random = n => n - 1; // Keeps the order: Original, Quick, Heavy, Launch.
        stage.Click("press", "blind");
        Assert.IsFalse(stage.View.Open);
        Says("? Mystery 1 of 4 The names are hidden. One of these is the original. ] next \\ pick this one");
        stage.Press(Next).Press(Panel);
        Says("Mystery 2 of 4 One of these is the original. Play each one, then pick the one you want to keep playing.", "Pick mystery 2", "Replay Bksp", "Show the names");
        Silent("Quick", "Heavy", "Freeze on hit");
        stage.Press(KeyCode.A, "a").Press(KeyCode.Alpha4);
        Says("Mystery 4 of 4");
        stage.Press(KeyCode.Alpha2).Press(KeyCode.Return, "\r");
        Says("You picked Quick. With names on, you spent the most time on Heavy. You chose this without knowing what it was.", "Your pick", "Use this", "Get new versions", "Keep playing");
        stage.Press(KeyCode.DownArrow).Press(KeyCode.Return, "\r").Type("faster").Press(KeyCode.Return, "\r");
        Assert.AreEqual("faster", stage.Takes.Sent.Note);
        StringAssert.Contains("\"blind\":true", stage.Takes.Sent.Json);
    }

    [Test] public void Picking_the_original_blind_and_what_is_left_out()
    {
        Heavy().Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.B, "b").Press(Panel).Wait(3).Press(Next).Wait(3).Press(Panel);
        stage.Takes.Random = n => n - 1;
        stage.Click("press", "blind");
        Says("Left out: ", ". Four is the most.");
        stage.Press(Panel).Press(KeyCode.Return, "\r");
        Says("You picked Original. The game as it was beat every version. Good to know before anybody builds one. Leave it alone, or say what is still missing. The parts you had kept are released.",
            "Leave it as it was", "Say what is missing", "Keep playing");
        stage.Press(KeyCode.Return, "\r");
        Says("Left as it was. Your agent will not change this.");
    }

    [Test] public void A_twin_of_the_mix_is_named()
    {
        // Yours equals the mix they are playing, so the take with the same values is left out.
        Open().Round("x", TakesStage.Heavy, TakesStage.Take("same", "Low end", "Same.", "{\"hitstop_ms\":130}"));
        stage.Press(Next).Press(Next).Press(Panel).Press(KeyCode.Alpha1).Press(Panel);
        stage.Takes.StartBlind();
        stage.Frame().Frame();
        Says("Left out: Low end, the same as your mix.");
    }

    [Test] public void Sending_reading_and_waiting()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r").Type("heavier").Press(KeyCode.Return, "\r").Wait(0.1);
        Says("Sent 0:00");
        stage.Until(() => stage.Takes.Sent.Seq > 0).Wait(21).Press(Panel);
        Says("Nobody has read this yet. It is saved. Tell your agent: read my answer in Takes.", "Sent. 0:21 Keep playing. New versions land right here.");
        stage.Takes.Sent.Read = true;
        stage.Wait(1.1);
        Says("Your agent is on it. 0:22");
        Silent("Nobody has read");
        stage.Press(KeyCode.Escape);
        Says("Working 0:22");
    }

    [Test] public void Use_this_shows_a_receipt()
    {
        Heavy().Press(Panel);
        string copied = null;
        stage.View.Copy = t => copied = t;
        stage.Click("press", "use");
        Says("Sent. Your agent is building this in. You can keep playing.", "130 ms A hitstop", "13 px, 240 ms, 0.02 A screen shake", "thud, 1 A impact sound", "22 px A knockback");
        stage.Click("press", "copy");
        Says("Copied. Paste it to your agent.");
        StringAssert.Contains("\"hitstop_ms\":130", copied);
        stage.Press(Panel);
        Says("Heavy Sent");
    }

    [Test] public void Leaving_it_remembers_the_kept_parts()
    {
        Heavy().Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.O, "o").Click("press", "none");
        Says("Left as it was. Your agent will not change this. Changed your mind? Switch, and the parts you kept are still here.");
        stage.Press(Next);
        Assert.AreEqual(1, stage.Takes.KeptCount);
        Says("Kept");
    }

    [Test] public void A_refused_round()
    {
        Heavy().Wait(4).Round("more", TakesStage.Take("heavy", "Heavy", "No.", "{\"hitstop_ms\":400}"));
        Says("Those did not fit You are still on what you had. Your agent has been told why.");
        stage.Wait(7.1);
        Says("Did not fit");
        stage.Press(Panel);
        Says("The last versions did not fit this game. Heavy sets hitstop_ms to 400. The game allows 0 to 250. You are still on what you had.");
    }

    [Test] public void A_round_that_needs_new_code()
    {
        Heavy().Wait(4).Restart();
        Says("New versions are ready Stop and start the game to load them. You come back to your own mix.");
        stage.Wait(9.1);
        Says("Heavy", "Restart to load");
        stage.Press(Panel);
        Says("New versions are ready. Stop and start the game to load them. You come back to your own mix.");
        Silent("did not fit");
        stage.Press(KeyCode.Alpha1).Press(KeyCode.B);
        Assert.IsTrue(stage.Takes.IsKept("freeze"), "the current round goes on");
        Assert.AreEqual("quick", stage.Takes.Current.Id);
        stage.Do(t => t.Answer("more", "and a dodge"));
        Says("Sent 0:00");
    }

    [TestCase("")] [TestCase("\"base\":null,")] [TestCase("\"base\":{},")]
    public void Without_a_base_nobody_promises_their_mix(string start)
    {
        Heavy().Wait(4).Restart(start);
        Says("New versions are ready Stop and start the game to load them.");
        Silent("your own mix");
        stage.Press(Panel);
        Silent("your own mix");
    }

    [Test] public void Time_counts_when_they_play_on_beside_the_panel()
    {
        Heavy().Wait(1);
        var before = stage.Takes.SecondsOn("heavy");
        stage.Press(Panel).Wait(3);
        Assert.IsTrue(stage.Takes.Captured);
        stage.ClickAt(100, 100).Wait(3);
        Assert.IsTrue(stage.View.Open && !stage.Takes.Captured, "open, but the game has the keyboard");
        Assert.AreEqual(before + 3, stage.Takes.SecondsOn("heavy"), 0.15);
        stage.Click("close").Wait(1);
        Assert.AreEqual(before + 4, stage.Takes.SecondsOn("heavy"), 0.3);
    }

    [Test] public void News_leaves_a_sentence_and_the_keyboard_alone()
    {
        Heavy().Wait(4).Press(Panel).Press(KeyCode.Return, "\r").Type("less sh").Restart().Type("ake").Round("again").Type(", more pop");
        Assert.IsTrue(stage.View.Writing);
        stage.Press(KeyCode.Return, "\r");
        Assert.AreEqual("less shake, more pop", stage.Takes.Sent.Note);
    }

    // ---------- The press that closes the panel

    [TestCase(KeyCode.Backslash)] [TestCase(KeyCode.Escape)] [TestCase(KeyCode.Backspace)] [TestCase(KeyCode.Return)]
    public void The_key_that_closes_the_panel_is_busy_until_it_is_up(KeyCode key)
    {
        Heavy().Press(Panel);
        if (key == KeyCode.Return) stage.Press(key, "\r").Type("more"); // Enter on a part goes to the note.
        stage.Keys.Are.Add(key);
        stage.Press(key).Frame().Frame();
        Assert.IsFalse(stage.View.Open);
        Assert.IsTrue(TakesRuntime.Busy);
        stage.Keys.Are.Clear();
        stage.Frame();
        Assert.IsFalse(TakesRuntime.Busy);
    }

    [Test] public void The_pad_button_that_closes_the_panel_is_busy_until_it_is_up()
    {
        Heavy().Press(Panel).Do(t => t.Answer("use"));
        Says("Keep playing"); // The receipt, where A goes back to the game.
        stage.Keys.PadA = stage.Keys.PadHeld = true;
        stage.Frame().Frame();
        Assert.IsFalse(stage.View.Open);
        Assert.IsTrue(TakesRuntime.Busy);
        stage.Keys.PadHeld = false;
        Assert.IsFalse(Then().View.Open || TakesRuntime.Busy);
        stage.Press(Panel);
        // The modifier comes up first, the d-pad is still down.
        stage.Keys.PadModifier = stage.Keys.PadDown = stage.Keys.PadHeld = true;
        stage.Frame();
        stage.Keys.PadModifier = false;
        stage.Frame();
        Assert.IsFalse(stage.View.Open);
        Assert.IsTrue(TakesRuntime.Busy);
        stage.Keys.PadHeld = false;
        Assert.IsFalse(Then().View.Open || TakesRuntime.Busy);
    }
    TakesStage Then() { return stage.Frame(); }

    [Test] public void Holding_enter_on_a_part_sends_nothing()
    {
        Heavy().Press(Panel);
        stage.Keys.Are.Add(KeyCode.Return);
        stage.Press(KeyCode.Return, "\r");
        for (var i = 0; i < 40; i++) { stage.Keys.Text = "\r"; stage.Frame(); } // The key repeats as text only.
        Assert.IsTrue(stage.View.Writing);
        Assert.IsNull(stage.Takes.Sent);
        stage.Keys.Are.Clear();
        stage.Frame().Press(KeyCode.Return, "\r");
        Assert.AreEqual("more", stage.Takes.Sent.Action, "a second press does");
    }

    [Test] public void Take_ids_may_look_like_words_takes_uses()
    {
        Open().Round("ids", TakesStage.Heavy.Replace("\"heavy\"", "\"mix\""), TakesStage.Quick.Replace("\"quick\"", "\"2\""), TakesStage.Launch.Replace("\"launch\"", "\"held\""),
            TakesStage.Heavy.Replace("\"heavy\"", "\"blind\"").Replace("\"Heavy\"", "\"Other\"").Replace("130", "131"));
        foreach (var id in new[] { "mix", "2", "held", "blind" })
        {
            stage.Click("panel").Click("go", id).Click("close").Wait(2.2);
            Assert.AreEqual(id, stage.Takes.Current.Id);
        }
        Assert.IsTrue(stage.Takes.StartBlind());
        stage.Frame().Press(Panel).Press(KeyCode.Alpha2);
        Assert.AreEqual(1, stage.Takes.BlindIndex);
        var showing = stage.Dials.Find("hitstop_ms").Value;
        Assert.IsTrue(stage.Takes.Pick());
        stage.Frame();
        Assert.AreEqual(showing, stage.Dials.Find("hitstop_ms").Value, "the pick is what was showing");
        Assert.AreEqual(stage.Takes.Revealed.Id, stage.Takes.Current.Id);
    }

    [Test] public void Small_and_large_numbers_read_as_they_are()
    {
        Assert.AreEqual("0.004", TakesOverlay.Show("x", 0.004));
        Assert.AreEqual("0.35", TakesOverlay.Show("x", 0.35));
        Assert.AreEqual("100000.25", TakesOverlay.Show("x", 100000.25));
        Assert.AreEqual("12", TakesOverlay.Show("x", 12.0));
        Assert.AreEqual("0", TakesOverlay.Show("x", 0.0));
    }

    [Test] public void Help_for_every_control()
    {
        Heavy().Wait(3).Press(Next).Wait(3).Press(Panel).Press(KeyCode.UpArrow);
        Says("Your agent builds exactly this into the game.");
        stage.Press(KeyCode.UpArrow);
        Says("New versions, starting from what you have now.");
        stage.Press(KeyCode.UpArrow);
        Says("Enter sends it. You go straight back to the game.");
        stage.Press(KeyCode.UpArrow);
        Says("Hides the names and slips the original in. Find out what you like, not what sounds good.");
        stage.Press(KeyCode.UpArrow);
        Says("The same moment again, so each version gets a fair try.");
    }

    // ---------- Keys

    [Test] public void The_printed_character_wins_over_the_place()
    {
        Open().Round();
        // German: AltGr and 9 prints ]. Windows reports that as Ctrl and Alt.
        stage.Keys.Are.UnionWith(new[] { KeyCode.LeftControl, KeyCode.RightAlt });
        stage.Press(KeyCode.F5, "]");
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        stage.Keys.Are.Clear();
        // The key where ] sits prints a plus there.
        stage.Press(Next, "+");
        Assert.AreEqual("quick", stage.Takes.Current.Id);
        // Somebody else's layout prints [ on the key where ] sits.
        stage.Press(Next, "[");
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
    }

    [Test] public void Labels_show_what_the_layout_prints()
    {
        Open().Keys.Layout[Next] = "+";
        stage.Keys.Layout[Panel] = "Backslash";
        stage.Round();
        Says("+ try the first");
        stage.Press(Next, "+");
        Says("\\ keep or answer");
    }

    [TestCase(KeyCode.LeftControl)]
    [TestCase(KeyCode.LeftAlt)]
    [TestCase(KeyCode.LeftCommand)]
    public void Shortcuts_of_the_game_are_left_alone(KeyCode modifier)
    {
        Open().Round().Keys.Are.Add(modifier);
        stage.Press(Next, "").Press(Panel, "");
        Assert.AreEqual("original", stage.Takes.Current.Id);
        Assert.IsFalse(stage.View.Open);
        stage.Keys.Are.Clear();
        stage.Press(Panel).Keys.Are.Add(modifier);
        stage.Press(KeyCode.B, "").Press(KeyCode.Alpha1, "").Press(KeyCode.Space, "");
        Assert.AreEqual("original", stage.Takes.Current.Id);
        Assert.AreEqual(0, stage.Takes.KeptCount);
    }

    [Test] public void A_repeating_key_counts_once()
    {
        Open().Round().Press(Next);
        for (var i = 0; i < 5; i++) { stage.Keys.Are.Add(Next); stage.Keys.Text = "]"; stage.Frame(); }
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
    }

    [Test] public void Nothing_happens_while_the_game_has_a_text_field()
    {
        Open().Round().Keys.GameIsTyping = true;
        stage.Press(Next).Press(Panel).Press(KeyCode.Backspace, "\b");
        Assert.AreEqual("original", stage.Takes.Current.Id);
        Assert.IsFalse(stage.View.Open);
        Assert.AreEqual(0, stage.Replays);
    }

    [Test] public void Other_keys_belong_to_the_game_until_the_panel_has_the_keyboard()
    {
        Heavy().Press(KeyCode.B).Press(KeyCode.Alpha1).Press(KeyCode.Space).Press(KeyCode.Return, "\r").Press(KeyCode.Escape).Press(KeyCode.Tab, "\t");
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        Assert.AreEqual(0, stage.Takes.KeptCount);
        Assert.IsFalse(TakesRuntime.Busy);
    }

    [Test] public void Letters_pick_tabs_by_print_and_then_by_place()
    {
        Open().Round().Press(Panel).Press(KeyCode.B);
        Assert.AreEqual("quick", stage.Takes.Current.Id);
        stage.Press(KeyCode.Q, "a"); // French
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        stage.Press(KeyCode.A, "q");
        Assert.AreEqual("heavy", stage.Takes.Current.Id, "the letter q is no tab, wherever it sits");
        stage.Press(KeyCode.C, "\u0441"); // Russian
        Assert.AreEqual("launch", stage.Takes.Current.Id);
        stage.Press(KeyCode.Y);
        Assert.AreEqual("launch", stage.Takes.Current.Id, "there is no Y without a base");
        stage.Press(KeyCode.O);
        Assert.AreEqual("original", stage.Takes.Current.Id);
    }

    [Test] public void Focus_wraps_through_parts_and_buttons()
    {
        Heavy().Wait(3).Press(Next).Wait(3).Press(Panel);
        var order = new List<string>();
        for (var i = 0; i < 12; i++) { order.Add(Regex.IsMatch(stage.Words, "The game holds still|Keep what you like") ? "first" : ""); stage.Press(i % 2 == 0 ? KeyCode.DownArrow : KeyCode.Tab, ""); }
        Assert.AreEqual("first", order[0]);
        Assert.AreEqual("first", order[11], string.Join(",", order)); // 6 parts, replay, blind, note, send, use
        Assert.AreEqual(1, order.Take(11).Count(o => o != ""));
    }

    [Test] public void In_the_note_every_character_is_text()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r").Press(Next).Press(KeyCode.LeftBracket).Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.B).Press(KeyCode.Space);
        Says("][\\1b ");
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        Assert.AreEqual(0, stage.Takes.KeptCount);
        Assert.IsTrue(stage.View.Open);
        stage.Press(KeyCode.LeftArrow, "").Press(KeyCode.Backspace, "\b").Type("x").Press(KeyCode.Home, "").Press(KeyCode.Delete, "\x7f").Type("\u00e9").Press(KeyCode.End, "").Type("!");
        stage.Press(KeyCode.Return, "\r");
        Assert.AreEqual("\u00e9[\\1x !", stage.Takes.Sent.Note);
    }

    [Test] public void Holding_backspace_in_the_note_repeats()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r").Type("abcdefgh");
        stage.Keys.Went.Add(KeyCode.Backspace);
        stage.Frame();
        stage.Keys.Are.Add(KeyCode.Backspace);
        stage.Frame(0.1).Frame(0.1);
        Says("abcdefg");
        stage.Frame(0.3).Frame(0.05).Frame(0.05).Frame(0.05);
        Says("abcd");
        Silent("abcde");
        Assert.AreEqual(0, stage.Replays);
    }

    [Test] public void The_key_that_opened_the_panel_does_not_type()
    {
        Open().Frame();
        stage.Keys.Went.Add(Panel);
        stage.Keys.Fresh = true;
        stage.Keys.Text = "\\";
        stage.Frame();
        for (var i = 0; i < 4; i++) { stage.Keys.Are.Add(Panel); stage.Keys.Text = "\\"; stage.Frame(); }
        stage.Keys.Are.Clear();
        stage.Frame().Type("a").Press(KeyCode.Return, "\r");
        Assert.AreEqual("a", stage.Takes.Sent.Note);
    }

    [Test] public void Pasting_long_text_keeps_500_characters()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r");
        stage.View.Paste = () => "one\ntwo" + new string('x', 600);
        stage.Keys.Are.Add(KeyCode.LeftControl);
        stage.Press(KeyCode.V, "\x16").Keys.Are.Clear();
        stage.Press(KeyCode.Return, "\r");
        Assert.AreEqual(500, stage.Takes.Sent.Note.Length);
        StringAssert.StartsWith("one two", stage.Takes.Sent.Note);
    }

    [Test] public void An_input_method_keeps_its_enter()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r");
        stage.Keys.Composing = "\u304a\u3082";
        stage.Frame();
        Says("\u304a\u3082");
        stage.Press(KeyCode.Return, "");
        Assert.IsNull(stage.Takes.Sent);
        stage.Keys.Composing = "";
        stage.Press(KeyCode.Return, "\u91cd\u3044");
        Assert.IsNull(stage.Takes.Sent, "the Enter that ends a composition does not send");
        stage.Press(KeyCode.Return, "\r");
        Assert.AreEqual("\u91cd\u3044", stage.Takes.Sent.Note);
    }

    [Test] public void A_round_that_lands_does_not_eat_the_note()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r").Type("too slo").Round("again").Type("w").Press(KeyCode.Return, "\r");
        Assert.AreEqual("too slow", stage.Takes.Sent.Note);
    }

    [Test] public void A_note_that_was_not_sent_is_still_there_when_a_round_lands()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r").Type("too slo");
        while (stage.View.Open) stage.Press(KeyCode.Escape);
        stage.Round("again").Press(Panel);
        Assert.AreEqual("too slo", stage.View.Draft);
        stage.Press(KeyCode.Return, "\r").Type("w").Press(KeyCode.Return, "\r");
        Assert.AreEqual("too slow", stage.Takes.Sent.Note);
    }

    [Test] public void A_note_goes_out_once()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r").Type("love it").Click("press", "use");
        Assert.AreEqual("love it", stage.Takes.Sent.Note);
        stage.Round("again"); // While the receipt is open
        if (!stage.View.Open) stage.Press(Panel);
        stage.Do(t => t.SwitchTo("quick")).Click("press", "use");
        Assert.AreEqual("r2", TakesJson.ParseObject(stage.Takes.Sent.Json)["round"]);
        Assert.AreEqual("", stage.Takes.Sent.Note);
    }

    [Test] public void A_draft_comes_back_after_a_script_reload()
    {
        Heavy().Press(Panel).Press(KeyCode.Return, "\r").Type("less shak");
        var after = new TakesOverlay(stage.Takes, stage.Options) { Draft = stage.View.Draft };
        Assert.AreEqual("less shak", after.Draft);
        after.Draft = null; // Nothing was carried.
        Assert.AreEqual("", after.Draft);
    }

    [Test] public void Escape_and_the_panel_key_close_and_stay_busy_until_they_come_up()
    {
        foreach (var key in new[] { KeyCode.Escape, Panel })
        {
            if (stage == null) Heavy();
            stage.Press(Panel);
            Assert.IsTrue(TakesRuntime.Busy);
            stage.Keys.Went.Add(key);
            stage.Keys.Are.Add(key);
            stage.Frame().Frame();
            Assert.IsFalse(stage.View.Open);
            Assert.IsTrue(TakesRuntime.Busy, key + " is still down");
            stage.Keys.Are.Clear();
            stage.Frame();
            Assert.IsFalse(TakesRuntime.Busy);
        }
    }

    [Test] public void Replay_closes_the_panel()
    {
        Heavy().Press(KeyCode.Backspace, "\b").Press(Panel).Press(KeyCode.Backspace, "\b");
        Assert.AreEqual(2, stage.Replays);
        Assert.IsFalse(stage.View.Open);
    }

    [Test] public void Keys_corner_and_overlay_can_be_changed()
    {
        Open().Round().Options.Set(TakesCorner.BottomLeft, KeyCode.F5, KeyCode.LeftBracket, KeyCode.P, KeyCode.Backspace, KeyCode.JoystickButton6, true);
        stage.Frame();
        Says("F5 try the first");
        Assert.Less(stage.Find("panel").X, 100);
        Assert.Greater(stage.Find("panel").Y, 500);
        stage.Press(Next);
        Assert.AreEqual("original", stage.Takes.Current.Id, "] is free again");
        stage.Press(KeyCode.F5, "").Press(KeyCode.P);
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        Assert.IsTrue(stage.View.Open);
        stage.Options.Set(TakesCorner.BottomLeft, KeyCode.F5, KeyCode.LeftBracket, KeyCode.P, KeyCode.Backspace, KeyCode.JoystickButton6, false);
        stage.Frame().Press(KeyCode.F5, "");
        Assert.AreEqual(0, stage.View.Picture.Items.Count);
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        Assert.IsFalse(TakesRuntime.Busy);
    }

    // ---------- Pad, mouse and touch

    TakesStage Pad(Action<TakesFakeKeys> press, bool modifier = false)
    {
        stage.Keys.PadModifier = modifier;
        press(stage.Keys);
        stage.Frame();
        stage.Keys.PadModifier = false;
        return stage.Frame();
    }

    [Test] public void A_pad_does_everything_but_type()
    {
        Open().Round();
        Pad(k => k.PadRight = true);
        Assert.AreEqual("original", stage.Takes.Current.Id, "the d-pad alone belongs to the game");
        Pad(k => k.PadRight = true, true).Keys.PadModifier = true;
        stage.Frame();
        Assert.IsTrue(TakesRuntime.Busy);
        stage.Keys.PadModifier = false;
        stage.Frame();
        Assert.IsFalse(TakesRuntime.Busy);
        Pad(k => k.PadRight = true, true);
        Pad(k => k.PadLeft = true, true);
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        Pad(k => k.PadUp = true, true);
        Assert.AreEqual(1, stage.Replays);
        Pad(k => k.PadDown = true, true);
        Assert.IsTrue(stage.View.Open);
        Pad(k => k.PadA = true);
        Assert.IsTrue(stage.Takes.IsKept("freeze"));
        Pad(k => k.PadLeft = true);
        Assert.AreEqual(0.7, stage.Takes.Amount("freeze"));
        Pad(k => k.PadDown = true);
        Pad(k => k.PadA = true);
        Assert.IsTrue(stage.Takes.IsKept("camera"));
        stage.Keys.PadB = stage.Keys.PadHeld = true;
        stage.Frame().Frame();
        Assert.IsFalse(stage.View.Open);
        Assert.IsTrue(TakesRuntime.Busy, "B is still down");
        stage.Keys.PadHeld = false;
        stage.Frame();
        Assert.IsFalse(TakesRuntime.Busy);
    }

    [Test] public void The_mouse_switches_opens_keeps_and_returns_to_the_game()
    {
        Open().Round().Click("next");
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        Assert.IsFalse(TakesRuntime.Busy, "the pill never takes the keyboard");
        stage.Click("panel").Click("keep", "camera");
        Assert.IsTrue(stage.Takes.IsKept("camera"));
        stage.Click("more", "camera");
        Assert.AreEqual(1.4, stage.Takes.Amount("camera"));
        Says("A bit more, kept from Heavy.");
        stage.ClickAt(100, 100);
        Assert.IsTrue(stage.View.Open);
        Assert.IsFalse(TakesRuntime.Busy);
        stage.Press(KeyCode.B);
        Assert.AreEqual("heavy", stage.Takes.Current.Id);
        stage.Click("focus", "part:sound");
        Assert.IsTrue(TakesRuntime.Busy);
        stage.ClickAt(100, 100).Press(Panel);
        Assert.IsTrue(TakesRuntime.Busy, "the panel key takes the keyboard back");
        stage.Click("close");
        Assert.IsFalse(stage.View.Open);
    }

    [Test] public void Minus_and_plus_show_on_a_hovered_part()
    {
        Heavy().Press(Panel);
        Assert.IsTrue(stage.Offers("less", "freeze"), "focused");
        Assert.IsFalse(stage.Offers("less", "shove"));
        var row = stage.Find("focus", "part:shove");
        stage.Keys.X = row.X + 5;
        stage.Keys.Y = row.Y + 5;
        stage.Frame().Frame();
        Assert.IsTrue(stage.Offers("less", "shove"), "hovered");
        stage.Keys.X = 5;
        stage.Frame().Frame();
        Assert.IsFalse(stage.Offers("less", "shove"));
    }

    [Test] public void Touch_says_tap_and_scrolls_without_pressing()
    {
        Open().Width = 390;
        stage.Height = 600;
        stage.Round().Click("next", null, true).Click("next", null, true).Wait(4);
        Says("Tap to answer");
        stage.Click("panel", null, true);
        Assert.IsTrue(stage.View.Open);
        var row = stage.Find("focus", "part:camera");
        stage.Keys.X = row.X + 20;
        stage.Keys.Y = row.Y + 20;
        stage.Keys.Pressed = stage.Keys.Holding = true;
        stage.Frame();
        for (var i = 0; i < 6; i++) { stage.Keys.Y -= 8; stage.Frame(); }
        stage.Keys.Holding = false;
        stage.Keys.Released = true;
        stage.Frame();
        Assert.Less(stage.Find("focus", "part:shove").Y, row.Y + 40);
        Says("Keep what you like, then switch. Kept parts stay put.");
        stage.ClickAt(100, 20, true);
        Assert.IsFalse(stage.View.Open, "tapping the game closes the sheet");
    }

    // ---------- Layout

    static IEnumerable<string> Sizes { get { return new[] { "1280x720", "1920x1080", "2560x1440", "3840x2160", "960x540", "800x480", "640x360", "560x300", "520x900", "390x844", "390x600", "320x568", "300x240" }; } }

    [TestCaseSource("Sizes")]
    public void Everything_stays_inside(string size)
    {
        foreach (var touch in new[] { false, true })
            foreach (var corner in new[] { TakesCorner.TopRight, TakesCorner.BottomLeft })
            {
                using (stage = new TakesStage())
                {
                    stage.Width = int.Parse(size.Split('x')[0]);
                    stage.Height = int.Parse(size.Split('x')[1]);
                    stage.Options.Corner = corner;
                    stage.Keys.X = -5;
                    if (touch) stage.ClickAt(-5, -5, true); else stage.Frame();
                    var name = size + " " + corner + (touch ? " touch " : " ");
                    Fits(name + "empty", touch);
                    stage.Press(Panel);
                    Fits(name + "empty panel", touch);
                    stage.Press(Panel).Round("The dodge feels unfair when two of them attack at the same time and I cannot tell which one is going to hit me first");
                    Fits(name + "card", touch);
                    stage.Press(Next);
                    Fits(name + "switched", touch);
                    stage.Wait(4).Press(Next).Wait(4);
                    Fits(name + "pill", touch);
                    stage.Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.Alpha4);
                    Fits(name + "panel", touch);
                    for (var i = 0; i < 11; i++)
                    {
                        stage.Press(KeyCode.DownArrow);
                        // Whatever has the keyboard can be seen and pressed.
                        Assert.IsTrue(stage.View.Picture.Hits.Any(p => p.Focus == stage.View.At && p.H > 20), name + " shows " + stage.View.At);
                        Fits(name + "focus " + i, touch);
                    }
                    stage.Press(Panel).Takes.StartBlind();
                    stage.Frame().Press(Panel);
                    Fits(name + "blind", touch);
                    stage.Takes.Pick();
                    stage.Frame();
                    Fits(name + "reveal", touch);
                    stage.Takes.Answer("use");
                    stage.Frame();
                    Fits(name + "receipt", touch);
                }
                stage = null;
            }
    }

    void Fits(string what, bool touch)
    {
        float w = stage.Width / stage.View.Scale, h = stage.Height / stage.View.Scale;
        var clips = new Stack<float[]>();
        clips.Push(new[] { 0f, 0f, w, h });
        foreach (var i in stage.View.Picture.Items)
        {
            if (i.Shape == TakesShape.Unclip) { clips.Pop(); continue; }
            var c = clips.Peek();
            if (i.Shape == TakesShape.Clip) { clips.Push(new[] { Math.Max(c[0], i.X), Math.Max(c[1], i.Y), Math.Min(c[2], i.X + i.W), Math.Min(c[3], i.Y + i.H) }); continue; }
            // Up and down the middle may scroll. Sideways nothing may leave.
            Assert.IsTrue(i.X >= c[0] - 1.1f && i.X + i.W <= c[2] + 1.6f, what + ": " + i.Words + " from " + i.X + " to " + (i.X + i.W) + " in " + c[0] + " to " + c[2]);
            if (clips.Count == 1) Assert.IsTrue(i.Y >= -1.1f && i.Y + i.H <= h + 1.1f, what + ": " + i.Words + " " + i.Y + " " + i.H);
            if (i.Shape == TakesShape.Text && i.Words.Length > 1 && clips.Count < 4)
                Assert.LessOrEqual(stage.Measure(i.Words, i.Size, i.Bold), i.W + 1.5f, what + ": no room for " + i.Words);
        }
        Assert.AreEqual(1, clips.Count);
        foreach (var hit in stage.View.Picture.Hits)
        {
            Assert.IsTrue(hit.X >= -13 && hit.X + hit.W <= w + 13 && hit.H > 0, what + ": " + hit.Act);
            if (touch && (hit.Act == "press" || hit.Act == "go" || hit.Act == "next") && stage.Height > 320) Assert.GreaterOrEqual(hit.H, Math.Min(43.9f, hit.H < 43 && hit.Focus != null ? 0 : 44), what + ": " + hit.Act);
        }
    }

    [Test] public void Standing_still_allocates_nothing()
    {
        Heavy().Press(Panel).Frame().Frame();
        stage.Frame().Frame();
        Assert.That(() => { stage.View.Frame(stage.Keys); stage.View.Frame(stage.Keys); }, Is.Not.AllocatingGCMemory());
        Assert.IsFalse(stage.View.Dirty);
        stage.Press(Panel).Wait(5);
        Assert.That(() => { stage.View.Frame(stage.Keys); stage.View.Frame(stage.Keys); }, Is.Not.AllocatingGCMemory());
    }

    // ---------- Giving the game back

    [Test] public void The_cursor_comes_back_as_it_was()
    {
        var capture = new TakesCapture();
        try
        {
            Cursor.lockState = CursorLockMode.Locked;
            Cursor.visible = false;
            capture.Hold(false, false);
            Assert.AreEqual(CursorLockMode.Locked, Cursor.lockState);
            capture.Hold(true, true);
            Assert.AreEqual(CursorLockMode.None, Cursor.lockState);
            Assert.IsTrue(Cursor.visible);
            Cursor.lockState = CursorLockMode.Locked; // The game insists.
            capture.Hold(true, true);
            Assert.AreEqual(CursorLockMode.None, Cursor.lockState);
            capture.Hold(false, true);
            Assert.AreEqual(CursorLockMode.Locked, Cursor.lockState);
            Assert.IsFalse(Cursor.visible);
        }
        finally { capture.Stop(); Cursor.lockState = CursorLockMode.None; Cursor.visible = true; }
        capture.Hold(true, true);
        capture.Stop();
        Assert.AreEqual(CursorLockMode.None, Cursor.lockState);
        Assert.IsTrue(Cursor.visible);
    }

#if TAKES_INPUT_SYSTEM && ENABLE_INPUT_SYSTEM && TAKES_OFFLINE
    [Test] public void Only_the_actions_that_were_on_come_back_and_only_after_the_key()
    {
        UnityEngine.InputSystem.InputAction on = new UnityEngine.InputSystem.InputAction(true), off = new UnityEngine.InputSystem.InputAction(false), late = new UnityEngine.InputSystem.InputAction(false);
        var capture = new TakesCapture();
        capture.Hold(true, true);
        Assert.IsFalse(on.enabled);
        late.Enable();
        capture.Hold(true, true);
        Assert.IsFalse(late.enabled);
        capture.Hold(false, true);
        Assert.IsFalse(on.enabled, "the closing key is still down");
        capture.Hold(false, false);
        Assert.IsTrue(on.enabled && late.enabled);
        Assert.IsFalse(off.enabled);
        off.Enable();
        capture.Hold(false, false);
        Assert.IsTrue(off.enabled);
        capture.Hold(false, true); // The pad modifier, without a panel
        Assert.IsTrue(on.enabled);
    }

    [Test] public void A_pause_hook_may_swap_the_action_maps()
    {
        UnityEngine.InputSystem.InputAction play = new UnityEngine.InputSystem.InputAction(true), menu = new UnityEngine.InputSystem.InputAction(false);
        Heavy();
        var capture = new TakesCapture();
        stage.Takes.Resuming = capture.Listen;
        stage.Dials.SetPause(paused =>
        {
            if (paused) { play.Disable(); menu.Enable(); }
            else { menu.Disable(); play.Enable(); }
        });
        stage.Takes.Captured = true;
        capture.Hold(true, true);
        Assert.IsFalse(play.enabled || menu.enabled);
        stage.Takes.Captured = false;
        capture.Hold(false, true);
        Assert.IsFalse(play.enabled || menu.enabled, "the closing key is still down");
        capture.Hold(false, false);
        Assert.IsTrue(play.enabled);
        Assert.IsFalse(menu.enabled);
    }
#endif
}
