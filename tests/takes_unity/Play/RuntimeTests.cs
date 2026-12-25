using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;
using UnityEngine.TestTools.Constraints;
using Is = UnityEngine.TestTools.Constraints.Is;
using Json = System.Collections.Generic.Dictionary<string, object>;

// The rules of PROTOCOL.md against a runtime with its own folder and its own dials. No scene is needed.
public class RuntimeTests
{
    static readonly Json Cases = TakesJson.ParseObject(File.ReadAllText(Path.Combine(Application.dataPath, "..", "cases.json")));
    static IEnumerable<string> Names(string key) { return ((List<object>)Cases[key]).Select(c => (string)((Json)c)["name"]); }
    static IEnumerable<string> CaseNames { get { return Names("cases"); } }
    static IEnumerable<string> RefusedNames { get { return Names("refused"); } }
    static Json Case(string key, string name) { return (Json)((List<object>)Cases[key]).First(c => (string)((Json)c)["name"] == name); }
    static Json CaseRound(string name) { return (Json)((Json)Cases["rounds"])[name]; }

    string folder;
    TakesRegistry dials;
    TakesRuntime takes;
    double time;
    readonly Dictionary<string, Func<object>> read = new Dictionary<string, Func<object>>();
    readonly List<UnityEngine.Object> made = new List<UnityEngine.Object>();
    readonly List<TakesChange> changes = new List<TakesChange>();

    [SetUp]
    public void SetUp()
    {
        folder = Path.Combine(Path.GetTempPath(), "takes-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(Box);
        dials = new TakesRegistry();
        read.Clear();
        changes.Clear();
        time = 100;
    }
    [TearDown]
    public void TearDown()
    {
        if (takes != null) takes.Stop();
        takes = null;
        foreach (var o in made) if (o != null) UnityEngine.Object.DestroyImmediate(o);
        made.Clear();
        Directory.Delete(folder, true);
        CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;
        CultureInfo.DefaultThreadCurrentCulture = null;
    }

    string Box { get { return Path.Combine(folder, ".takes"); } }
    string At(string name) { return Path.Combine(Box, name); }
    void Put(string name, string text) { File.WriteAllText(At(name), text); }
    void Put(string name, Json json) { Put(name, TakesJson.Write(json)); }
    static Json With(Json round, string key, object value) { return new Json(round) { [key] = value }; }

    Json Live()
    {
        for (var i = 0; ; i++)
            try { return TakesJson.ParseObject(File.ReadAllText(At("live.json"))); }
            catch (FileNotFoundException) { return null; }
            catch (IOException) { if (i > 40) throw; Thread.Sleep(5); }
    }
    List<Json> Replies() { return File.ReadAllLines(At("replies.jsonl")).Select(TakesJson.ParseObject).Where(r => r != null).ToList(); }

    void CaseDials()
    {
        foreach (var pair in (Json)Cases["dials"])
        {
            var d = (Json)pair.Value;
            var name = pair.Key;
            switch ((string)d["type"])
            {
                case "number":
                    var n = dials.AddDial(TakesSpec.Number(name, (float)(double)d["original"], d.ContainsKey("min") ? (float)(double)d["min"] : float.NegativeInfinity,
                        d.ContainsKey("max") ? (float)(double)d["max"] : float.PositiveInfinity), (float)(double)d["original"], TakesSpec.ToFloat);
                    read[name] = () => (double)n.Value;
                    break;
                case "boolean":
                    var b = dials.AddDial(TakesSpec.Boolean(name, (bool)d["original"]), (bool)d["original"], TakesSpec.ToBool);
                    read[name] = () => b.Value;
                    break;
                case "choice":
                    var c = dials.AddDial(TakesSpec.Choice(name, (string)d["original"], ((List<object>)d["choices"]).Cast<string>().ToArray()), (string)d["original"], TakesSpec.ToText);
                    read[name] = () => c.Value;
                    break;
                default:
                    var white = dials.AddDial(TakesSpec.Color(name, Color.white), Color.white, TakesSpec.ToColor);
                    read[name] = () => "#" + ColorUtility.ToHtmlStringRGB(white.Value).ToLowerInvariant();
                    break;
            }
        }
    }

    TakesRuntime Boot()
    {
        takes = new TakesRuntime(folder, "Tests", dials);
        takes.Changed += (change, part) => changes.Add(change);
        takes.Start();
        return takes;
    }
    void Tick(double delta = 0.016) { time += delta; takes.Tick(time, delta); }
    void Until(Func<bool> done, string what)
    {
        for (var end = DateTime.UtcNow.AddSeconds(6); !done(); Thread.Sleep(5))
        {
            if (DateTime.UtcNow > end) Assert.Fail("Timed out waiting until " + what);
            Tick();
        }
    }
    void BootWith(Json round)
    {
        Put("round.json", round);
        Boot();
        Until(() => takes.Round != null, "the round lands");
    }
    void Push(Json round)
    {
        Put("round.json", round);
        Until(() => takes.Round != null && takes.Round.Id == (string)round["id"], "the round lands");
    }
    object Now(string dial) { return read[dial](); }
    void AssertValues(object expected, Func<string, object> actual, string where)
    {
        foreach (var pair in (Json)expected)
            if (pair.Value is double) Assert.AreEqual((double)pair.Value, (double)actual(pair.Key), 0.0001, where + " " + pair.Key);
            else Assert.AreEqual(pair.Value, actual(pair.Key), where + " " + pair.Key);
    }

    // ---------- cases.json. The place is set through live.json, so every case is also a restart.

    [TestCaseSource(nameof(CaseNames))]
    public void Case_values(string name)
    {
        var c = Case("cases", name);
        var round = CaseRound((string)c["round"]);
        var mix = (Json)c["mix"];
        Put("live.json", new Json { { "version", 1 }, { "round", round["id"] }, { "take", c["take"] }, { "mix", mix }, { "kept", mix.Keys.ToList() }, { "amount", c["amount"] }, { "dials", new Json() } });
        CaseDials();
        BootWith(round);
        AssertValues(c["values"], Now, "game");

        takes.Answer("more", "x");
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        var reply = Replies().Single();
        var named = (Json)reply["values"];
        var expected = ((Json)(c.ContainsKey("answer") ? c["answer"] : c["values"])).Where(p => named.ContainsKey(p.Key)).ToDictionary(p => p.Key, p => p.Value);
        AssertValues(new Json(expected), d => named[d], "answer");
        Assert.AreEqual(named.Count, expected.Count);
        CollectionAssert.AreEquivalent(mix.Keys, (List<object>)reply["kept"]);
    }

    [TestCaseSource(nameof(RefusedNames))]
    public void Case_refused(string name)
    {
        CaseDials();
        BootWith(With(CaseRound("plain"), "id", "r9"));
        takes.SwitchTo("heavy");
        time += 5; // past the grace for late dials
        Tick();
        LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("Takes refused round"));
        Put("round.json", (Json)Case("refused", name)["round"]);
        Until(() => takes.RefusedReason != null, "the round is refused");
        Assert.AreEqual("r9", takes.Round.Id);
        Assert.AreEqual(130, (double)Now("hitstop_ms"));
        Until(() => Live()["error"] != null, "the refusal is reported");
        Assert.AreEqual("r9", Live()["round"]);
        Assert.AreEqual("r1", ((Json)Live()["error"])["round"]);
        Assert.AreEqual(takes.RefusedReason, ((Json)Live()["error"])["reason"]);
    }

    // ---------- Landing and switching

    [Test]
    public void A_round_does_not_change_the_feel_until_the_first_switch()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        Assert.IsTrue(takes.Fresh);
        Assert.AreEqual("original", takes.Current.Id);
        takes.Next();
        Assert.AreEqual(0, (double)Now("hitstop_ms"), "nothing moves inside a frame");
        Tick();
        Assert.AreEqual(130, (double)Now("hitstop_ms"));
        takes.ToggleKeep("freeze");

        // The base differs from what they have now, so what they have now stays.
        Push(With(CaseRound("based"), "start", "quick"));
        Assert.IsTrue(takes.Holding);
        Assert.AreEqual(0, takes.KeptCount);
        AssertValues(new Json { { "hitstop_ms", 130.0 }, { "windup_ms", 210.0 }, { "trail", false }, { "sound", "thud" }, { "speed", 5.0 } }, Now, "held");
        Assert.IsFalse(takes.ToggleKeep("freeze"), "there is no take to keep from yet");
        takes.Answer("more", "still the old feel");
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        Assert.AreEqual(130, ((Json)Replies().Single()["values"])["hitstop_ms"]);

        takes.Next();
        Tick();
        Assert.AreEqual("quick", takes.Current.Id);
        Assert.AreEqual(90, (double)Now("hitstop_ms"));
        Assert.IsFalse(takes.Holding);
        CollectionAssert.AreEqual(new[] { "original", "yours", "heavy", "quick" }, Enumerable.Range(0, 4).Select(_ => { takes.Next(); return takes.Current.Id; }));
        takes.Previous();
        Assert.AreEqual("heavy", takes.Current.Id);
        CollectionAssert.AreEqual(new[] { "A", "B", "O", "Y" }, takes.AllSlots.Select(s => s.Letter));
    }

    [Test]
    public void Original_is_untouched_and_keeps_come_back()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        takes.SwitchTo("heavy");
        Assert.IsTrue(takes.ToggleKeep("freeze"));
        Assert.IsTrue(takes.Less("freeze"));
        takes.SwitchTo("original");
        Tick();
        Assert.AreEqual(0, (double)Now("hitstop_ms"));
        Assert.IsTrue(takes.IsKept("freeze"));
        Assert.IsFalse(takes.CanAdjust("freeze", 1));
        takes.SwitchTo("quick");
        Tick();
        Assert.AreEqual(91, (double)Now("hitstop_ms"));
        Assert.AreEqual(40, (double)Now("windup_ms"));
        Assert.AreEqual("heavy", takes.Source("freeze"));
        Assert.IsTrue(takes.ToggleKeep("freeze"));
        Tick();
        Assert.AreEqual(0, (double)Now("hitstop_ms"));
        Assert.AreEqual("original", takes.Source("freeze"), "quick leaves the freeze alone");

        takes.SwitchTo("heavy");
        takes.ToggleKeep("freeze");
        takes.SwitchTo("original");
        takes.Answer("use");
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        var use = Replies().Single();
        Assert.AreEqual("none", use["action"], "using the original means nothing gets built");
        Assert.IsTrue(takes.Aside, "the kept parts are still there for a change of mind");
        Assert.AreEqual(0, ((Json)use["values"])["hitstop_ms"]);
        Assert.AreEqual("original", ((Json)use["mix"])["freeze"]);
        CollectionAssert.IsEmpty((List<object>)use["kept"]);
    }

    [Test]
    public void None_puts_the_original_back_at_once()
    {
        CaseDials();
        BootWith(CaseRound("based"));
        takes.SwitchTo("heavy");
        takes.ToggleKeep("freeze");
        Tick(3);
        takes.Answer("none", "  no  ");
        Tick();
        Assert.AreEqual(0, (double)Now("hitstop_ms"));
        Assert.AreEqual(5, (double)Now("speed"));
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        var r = Replies().Single();
        Assert.AreEqual("no", r["note"]);
        Assert.IsTrue(((Json)r["mix"]).Values.All(v => (string)v == "original"));
        CollectionAssert.AreEquivalent(new[] { "hitstop_ms", "windup_ms", "trail", "sound", "tint", "speed" }, ((Json)r["values"]).Keys);
        CollectionAssert.AreEquivalent(new[] { "original", "yours", "heavy", "quick" }, ((Json)r["seconds"]).Keys);
        Assert.IsFalse((bool)r["blind"]);
    }

    [Test]
    public void A_dial_registered_late_lets_the_waiting_round_in()
    {
        Put("round.json", CaseRound("plain"));
        LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("no dial called hitstop_ms"));
        Boot();
        for (var i = 0; i < 40; i++) { Tick(0.06); Thread.Sleep(5); }
        Assert.IsNull(takes.RefusedReason, "a dial may still be on its way");
        dials.AddDial(TakesSpec.Boolean("unrelated", false), false, TakesSpec.ToBool);
        Tick(0.7);
        Tick(0.7);
        Assert.IsNull(takes.RefusedReason, "dials are still arriving");
        Tick(0.7);
        Assert.IsNotNull(takes.RefusedReason);
        CaseDials();
        Until(() => takes.Round != null, "the round lands");
        Assert.IsNull(takes.RefusedReason);
    }

    [Test]
    public void Any_other_fault_is_refused_at_once()
    {
        CaseDials();
        LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("start.*ghost"));
        Put("round.json", With(CaseRound("plain"), "start", "ghost"));
        Boot();
        Until(() => takes.RefusedReason != null, "the round is refused");
        Assert.Less(time - 100, 2.5);
        Push(CaseRound("plain"));
        Assert.IsNull(takes.RefusedReason);
    }

    [Test]
    public void A_round_lands_on_yours_after_a_restart_and_on_the_original_if_that_is_playing()
    {
        CaseDials();
        BootWith(CaseRound("based"));
        Assert.AreEqual("yours", takes.Current.Id);
        Assert.AreEqual(90, (double)Now("hitstop_ms"));
        takes.Answer("none");
        Push(With(CaseRound("based"), "id", "r3"));
        Assert.AreEqual("original", takes.Current.Id);
        Assert.IsFalse(takes.Holding);
        Assert.IsTrue(takes.Fresh);
        Tick();
        Assert.AreEqual(0, (double)Now("hitstop_ms"));
    }

    [Test]
    public void Without_a_round_they_can_still_say_what_is_wrong()
    {
        CaseDials();
        Boot();
        Until(() => Live() != null, "live.json exists");
        Assert.IsNull(Live()["round"]);
        Assert.IsFalse(takes.Next());
        Assert.IsFalse(takes.Answer("more", " "));
        Assert.IsFalse(takes.Answer("use", "x"));
        Assert.IsTrue(takes.Answer("more", "hits feel \"weak\"\n\u00fc \U0001F528" + new string('x', 600)));
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        var r = Replies().Single();
        Assert.IsNull(r["round"]);
        CollectionAssert.IsEmpty((Json)r["mix"]);
        Assert.AreEqual(500, ((string)r["note"]).Length);
        StringAssert.StartsWith("hits feel \"weak\"\n\u00fc \U0001F528", (string)r["note"]);
    }

    // ---------- Blind

    [Test]
    public void Blind_hides_shuffles_and_reveals()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        takes.Random = n => 0;
        takes.SwitchTo("heavy");
        for (var i = 0; i < 40; i++) Tick(0.2);
        takes.ToggleKeep("freeze");
        takes.SwitchTo("quick");
        Assert.IsTrue(takes.StartBlind());
        Assert.AreEqual(4, takes.BlindCount); // original, mix, quick, heavy
        Assert.IsFalse(takes.ToggleKeep("freeze"));
        Assert.IsFalse(takes.Answer("use"));
        var seen = new HashSet<string>();
        for (var i = 0; i < takes.BlindCount; i++)
        {
            Assert.AreEqual((takes.BlindIndex + 1).ToString(), takes.Current.Letter);
            Assert.AreEqual("Number " + (takes.BlindIndex + 1), takes.Current.Name);
            Tick();
            seen.Add(Now("hitstop_ms") + "/" + Now("windup_ms"));
            takes.Next();
        }
        CollectionAssert.AreEquivalent(new[] { "0/120", "130/40", "0/40", "130/210" }, seen);
        Until(() => (string)Live()["take"] == "quick", "live.json holds the place before the test");

        Assert.IsTrue(takes.StopBlind());
        Assert.IsTrue(takes.IsKept("freeze"));
        Assert.AreEqual("quick", takes.Current.Id);

        takes.StartBlind();
        for (Tick(); (double)Now("windup_ms") != 210; Tick()) takes.Next();
        takes.Pick();
        Assert.AreEqual("Heavy", takes.Revealed.Name);
        Assert.IsNull(takes.Revealed.Most, "nothing to add when they picked what they played most");
        Assert.AreEqual(1, takes.Revealed.Released);
        Assert.IsFalse(takes.IsKept("freeze"));
        takes.Answer("use");
        takes.SwitchTo("quick");
        Assert.IsNull(takes.Revealed);
        takes.Answer("more");
        Until(() => takes.Sent.Seq == 2, "both answers are saved");
        CollectionAssert.AreEqual(new[] { true, false }, Replies().Select(r => (bool)r["blind"]));
        Assert.IsTrue(Replies().All(r => ((Json)r["seconds"]).Count == 3), "only slots have time");
    }

    [Test]
    public void Takes_never_uses_the_random_numbers_of_the_game()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        UnityEngine.Random.InitState(7);
        var expected = UnityEngine.Random.value;
        UnityEngine.Random.InitState(7);
        takes.StartBlind();
        takes.Pick();
        Tick();
        Assert.AreEqual(expected, UnityEngine.Random.value);
    }

    // ---------- Files

    [Test]
    public void A_torn_line_never_swallows_an_answer()
    {
        CaseDials();
        Put("replies.jsonl", "{\"version\":1,\"seq\":4,\"round\":\"r0\"}\n{\"version\":1,\"seq\":5,\"no");
        BootWith(CaseRound("plain"));
        takes.Answer("more", "one");
        takes.Answer("more", "two");
        Until(() => takes.Sent.Seq == 6, "both answers are saved");
        CollectionAssert.AreEqual(new[] { 4.0, 5.0, 6.0 }, Replies().Select(r => (double)r["seq"]));
        Assert.AreEqual(4, File.ReadAllLines(At("replies.jsonl")).Length);
        Assert.IsTrue(File.ReadAllText(At("replies.jsonl")).EndsWith("}\n"));
    }

    [Test]
    public void A_half_written_round_is_read_again()
    {
        CaseDials();
        var text = TakesJson.Write(CaseRound("plain"));
        Put("round.json", text.Substring(0, text.Length / 2));
        Boot();
        Until(() => Live() != null, "live.json exists");
        for (var i = 0; i < 80; i++) { Tick(); Thread.Sleep(5); }
        Assert.IsNull(takes.Round);
        Assert.IsNull(takes.RefusedReason);
        Put("round.json", "\uFEFF" + text);
        Until(() => takes.Round != null, "the round lands");
    }

    [Test]
    public void A_locked_file_delays_an_answer_but_does_not_lose_it()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        LogAssert.ignoreFailingMessages = true;
        using (new FileStream(At("replies.jsonl"), FileMode.Create, FileAccess.ReadWrite, FileShare.None))
        {
            takes.Answer("more", "locked");
            var clock = System.Diagnostics.Stopwatch.StartNew();
            var worst = 0.0;
            while (clock.ElapsedMilliseconds < 900)
            {
                var before = clock.Elapsed.TotalMilliseconds;
                Tick();
                worst = Math.Max(worst, clock.Elapsed.TotalMilliseconds - before);
                Thread.Sleep(5);
            }
            Assert.AreEqual(0, takes.Sent.Seq);
            Assert.Less(worst, 20, "the game thread never waits for a file");
        }
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        Assert.AreEqual("locked", Replies().Single()["note"]);
    }

    [Test]
    public void The_player_sees_when_the_agent_has_read_the_answer()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        takes.Answer("more", "x");
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        Assert.IsFalse(takes.Sent.Read);
        Put("cursor.json", "{\"version\":1,\"seq\":1}");
        Until(() => takes.Sent.Read, "it is read");
        CollectionAssert.Contains(changes, TakesChange.AgentRead);
    }

    [Test]
    public void It_beats_while_running_and_closes_with_zero()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        Until(() => Live() != null && (string)Live()["round"] == "r1", "live.json has the round");
        var stamps = new List<double>();
        for (var end = DateTime.UtcNow.AddSeconds(6); DateTime.UtcNow < end; Thread.Sleep(10))
        {
            Tick();
            var at = (double)Live()["at"];
            if (stamps.Count == 0 || stamps[stamps.Count - 1] != at) stamps.Add(at);
        }
        Assert.GreaterOrEqual(stamps.Count, 3);
        for (var i = 1; i < stamps.Count; i++) Assert.Less(stamps[i] - stamps[i - 1], 2000);
        takes.SwitchTo("heavy");
        Tick();
        takes.Answer("more", "on the way out");
        takes.Stop();
        Assert.AreEqual(0, Live()["at"]);
        Assert.AreEqual("heavy", Live()["take"]);
        Assert.AreEqual("on the way out", Replies().Single()["note"]);
        Assert.AreEqual(0, (double)Now("hitstop_ms"), "stopping leaves the originals");
        CollectionAssert.IsEmpty(Directory.GetFiles(Box, "*tmp*"));
        takes = null;
    }

    [Test]
    public void German_numbers_stay_out_of_the_files()
    {
        CultureInfo.CurrentCulture = CultureInfo.DefaultThreadCurrentCulture = new CultureInfo("de-DE");
        Assert.AreEqual("0,5", 0.5.ToString());
        var ratio = dials.AddDial(TakesSpec.Number("ratio", 0.35f, 0.1f, 1.5f), 0.35f, TakesSpec.ToFloat);
        BootWith(TakesJson.ParseObject("{\"version\":1,\"id\":\"r1\",\"parts\":[{\"id\":\"p\",\"name\":\"P\",\"dials\":[\"ratio\"]}],\"takes\":[{\"id\":\"a\",\"name\":\"A\",\"set\":{\"ratio\":0.85}}]}"));
        takes.SwitchTo("a");
        takes.Less("p");
        Tick();
        Assert.AreEqual(0.7f, ratio.Value, 1e-6f);
        takes.Answer("more");
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        StringAssert.Contains("\"ratio\":0.7}", File.ReadAllText(At("replies.jsonl")));
        StringAssert.Contains("\"original\":0.35,\"min\":0.1,\"max\":1.5", File.ReadAllText(At("live.json")));
        StringAssert.Contains("\"amount\":{\"p\":0.7}", File.ReadAllText(At("replies.jsonl")));
    }

    [TestCase("{\"a\":1,}")] [TestCase("{'a':1}")] [TestCase("[1 2]")] [TestCase("01")] [TestCase("+1")] [TestCase("1.")] [TestCase(".5")]
    [TestCase("NaN")] [TestCase("1e999")] [TestCase("\"a\nb\"")] [TestCase("\"\\x\"")] [TestCase("\"\\u12\"")] [TestCase("{} {}")] [TestCase("")] [TestCase("tru")] [TestCase("{\"a\"")]
    public void Json_refuses(string text) { object v; Assert.IsFalse(TakesJson.TryParse(text, out v)); }

    [Test]
    public void Json_round_trips()
    {
        const string text = "{\"a\":[1,-0.5,1E-05,true,false,null,{}],\"b\":\"\\\"\\\\\\n\\u0001\\ud83d\\ude00\u00fc\"}";
        Assert.AreEqual(text, TakesJson.Write(TakesJson.ParseObject(text)));
        Assert.AreEqual("0.1", TakesJson.Write(TakesJson.FromFloat(0.1f)));
        Assert.AreEqual("16777216", TakesJson.Write(TakesJson.FromFloat(16777216f)));
        Assert.IsNull(TakesJson.ParseObject(new string('[', 100000)));
    }

    // ---------- Bindings

    sealed class Mover : MonoBehaviour { public float speed = 5; }

    Mover NewMover(float speed = 5)
    {
        var mover = new GameObject("mover").AddComponent<Mover>();
        mover.speed = speed;
        made.Add(mover.gameObject);
        return mover;
    }
    void BindSpeed(Mover mover)
    {
        dials.Bind(v => TakesSpec.Number("speed", v, 0, 20), "speed", () => mover.speed, v => mover.speed = v, TakesSpec.ToFloat);
    }
    static Json SpeedRound(double speed, string id = "r1")
    {
        return TakesJson.ParseObject("{\"version\":1,\"id\":\"" + id + "\",\"parts\":[{\"id\":\"p\",\"name\":\"P\",\"dials\":[\"speed\"]}],\"takes\":[{\"id\":\"a\",\"name\":\"A\",\"set\":{\"speed\":" + speed + "}}]}");
    }

    [Test]
    public void A_bound_object_may_die_and_come_back()
    {
        var first = NewMover();
        BindSpeed(first);
        BootWith(SpeedRound(9));
        takes.SwitchTo("a");
        Tick();
        Assert.AreEqual(9, first.speed);
        UnityEngine.Object.DestroyImmediate(first.gameObject);
        Tick(1);
        Assert.AreEqual(0, dials.Find("speed").Targets.Count);
        takes.SwitchTo("original");
        Tick(1);
        takes.SwitchTo("a");
        Tick(1);

        var second = NewMover(4);
        BindSpeed(second);
        Assert.AreEqual(9, second.speed, "the take applies as soon as the new object binds");
        Tick(1);
        Assert.AreEqual("a", takes.Current.Id);
        takes.SwitchTo("original");
        Tick();
        Assert.AreEqual(4, second.speed);
        Assert.AreEqual(4, dials.Find("speed").Original);
        LogAssert.NoUnexpectedReceived();
    }

    [Test]
    public void Binding_the_same_object_again_does_not_mistake_the_take_for_its_original()
    {
        var mover = NewMover();
        BindSpeed(mover);
        BootWith(SpeedRound(9));
        takes.SwitchTo("a");
        Tick();
        var version = dials.Version;
        BindSpeed(mover);
        Assert.AreEqual(version, dials.Version, "nothing new for live.json");
        Assert.AreEqual(1, dials.Find("speed").Targets.Count);
        takes.Stop();
        takes = null;
        Assert.AreEqual(5, mover.speed);
    }

    [Test]
    public void Several_objects_share_a_dial_and_keep_their_own_originals()
    {
        var slow = NewMover(3);
        var quick = NewMover(6);
        BindSpeed(slow);
        BindSpeed(quick);
        BootWith(SpeedRound(9));
        Assert.AreEqual(3, slow.speed);
        Assert.AreEqual(6, quick.speed);
        takes.SwitchTo("a");
        Tick();
        Assert.AreEqual(9, slow.speed);
        Assert.AreEqual(9, quick.speed);
        takes.SwitchTo("original");
        Tick();
        Assert.AreEqual(3, slow.speed);
        Assert.AreEqual(6, quick.speed);
    }

    [Test]
    public void Every_object_gets_the_value_and_its_own_original_back()
    {
        Mover slow = NewMover(3), quick = NewMover(6), late = NewMover(8);
        BindSpeed(slow);
        BindSpeed(quick);
        Action<string, float, float, float> all = (when, a, b, c) => { Tick(1); Assert.AreEqual(a, slow.speed, when); Assert.AreEqual(b, quick.speed, when); Assert.AreEqual(c, late.speed, when); };
        BootWith(SpeedRound(3)); // The take agrees with the first object and not with the others.
        all("landed", 3, 6, 8);
        takes.SwitchTo("a");
        all("a take", 3, 3, 8);
        BindSpeed(late);
        Assert.AreEqual(3, late.speed, "spawned during the take");
        // The same feel on the original of the first is not the same feel for all.
        Push(SpeedRound(12, "r2"));
        all("held", 3, 3, 3);
        Assert.IsTrue(takes.Holding);
        takes.SwitchTo("original");
        all("original", 3, 6, 8);
        quick.speed = 7; // A power-up for one of them
        takes.SwitchTo("a");
        all("another take", 12, 12, 12);
        dials.SetMoment(() => { slow.speed = 3; quick.speed = 6; late.speed = 8; });
        takes.Replay();
        all("after the hook", 12, 12, 12);
        UnityEngine.Object.DestroyImmediate(slow.gameObject);
        Tick(1);
        Assert.AreEqual(12, quick.speed);
        takes.Stop();
        takes = null;
        Assert.AreEqual(6, quick.speed);
        Assert.AreEqual(8, late.speed);
        LogAssert.NoUnexpectedReceived();
    }

    [Test]
    public void A_powerup_on_one_object_is_only_its_own()
    {
        Mover slow = NewMover(3), quick = NewMover(6);
        BindSpeed(slow);
        BindSpeed(quick);
        BootWith(SpeedRound(9));
        quick.speed = 7;
        takes.SwitchTo("a");
        Tick();
        Assert.AreEqual(9, slow.speed);
        Assert.AreEqual(9, quick.speed);
        Assert.AreEqual(3.0, Speed(Told(), "originals"), "the first object speaks for the dial");
        takes.SwitchTo("original");
        Tick();
        Assert.AreEqual(3, slow.speed);
        Assert.AreEqual(7, quick.speed);
    }

    [Test]
    public void A_reset_by_the_game_gets_the_take_again_but_a_powerup_is_left_alone()
    {
        var mover = NewMover();
        BindSpeed(mover);
        BootWith(SpeedRound(9));
        Tick(1);
        mover.speed = 50;
        Tick(1);
        Assert.AreEqual(50, mover.speed, "nothing is touched on the original");
        mover.speed = 5;
        takes.SwitchTo("a");
        Tick(1);
        mover.speed = 18;
        Tick(1);
        Assert.AreEqual(18, mover.speed);
        dials.SetMoment(() => mover.speed = 5);
        Assert.IsTrue(takes.Replay());
        Tick();
        Assert.AreEqual(9, mover.speed);
    }

    Json Told(string action = "use")
    {
        Assert.IsTrue(takes.Answer(action));
        return TakesJson.ParseObject(takes.Sent.Json);
    }
    static object Speed(Json reply, string map = "values") { return ((Json)reply[map])["speed"]; }

    [Test]
    public void Whatever_the_game_does_on_the_original_is_the_original()
    {
        var mover = NewMover();
        BindSpeed(mover);
        BootWith(SpeedRound(9));
        Tick(1);
        mover.speed = 7; // A power-up
        takes.SwitchTo("a");
        Tick();
        Assert.AreEqual(9, mover.speed);
        var reply = Told();
        Assert.AreEqual(9.0, Speed(reply));
        Assert.AreEqual(7.0, Speed(reply, "originals"));
        takes.More("p");
        Tick();
        Assert.AreEqual(9.8f, mover.speed, "amounts build on it too");
        takes.SwitchTo("original");
        Tick(1);
        Assert.AreEqual(7, mover.speed, "going back does not undo the power-up");
        mover.speed = 5;
        Tick(1);
        Assert.AreEqual(5, mover.speed);
        Assert.AreEqual(5.0, Speed(Told("none")));
        mover.speed = 6;
        takes.Stop();
        takes = null;
        Assert.AreEqual(6, mover.speed);
    }

    [Test]
    public void An_answer_holds_what_the_game_was_really_using()
    {
        var mover = NewMover();
        BindSpeed(mover);
        BootWith(SpeedRound(9));
        takes.SwitchTo("a");
        Tick();
        mover.speed = 18; // A power-up on top of the take
        Assert.AreEqual(18.0, Speed(Told()));
        takes.SwitchTo("original");
        Assert.AreEqual(5.0, Speed(Told("none")), "a switch that has not reached the game yet counts as done");
        // A take that agrees with the original leaves the property to the game.
        Push(SpeedRound(5, "r2"));
        takes.SwitchTo("a");
        Tick();
        mover.speed = 10;
        Assert.AreEqual(10.0, Speed(Told()));
    }

    [Test]
    public void The_restart_hook_may_reset_or_recreate_objects()
    {
        var mover = NewMover();
        BindSpeed(mover);
        BootWith(SpeedRound(9));
        takes.SwitchTo("a");
        Tick();
        dials.SetMoment(() => mover.speed = 6);
        takes.Replay();
        Tick();
        Assert.AreEqual(9, mover.speed);
        Assert.AreEqual(6.0, Speed(Told(), "originals"));
        dials.SetMoment(() =>
        {
            UnityEngine.Object.DestroyImmediate(mover.gameObject);
            mover = NewMover(4);
            BindSpeed(mover);
        });
        takes.Replay();
        Tick();
        Assert.AreEqual(9, mover.speed);
        mover.speed = 4; // Its Start ran after the hook.
        Tick();
        Assert.AreEqual(9, mover.speed);
        takes.SwitchTo("original");
        Tick();
        Assert.AreEqual(4, mover.speed);
        takes.Replay();
        Tick();
        Tick();
        Assert.AreEqual(4, mover.speed);
    }

    [Test]
    public void A_pause_that_changes_a_bound_value_is_not_its_original()
    {
        var mover = NewMover();
        BindSpeed(mover);
        dials.SetPause(on => mover.speed = on ? 0 : 5);
        BootWith(SpeedRound(9));
        takes.Captured = true;
        Tick(1);
        Assert.AreEqual(5.0, Speed(Told("none"), "originals"));
        Assert.AreEqual(5.0, dials.Find("speed").Original);
        takes.Captured = false;
        Tick();
        takes.SwitchTo("a");
        Tick();
        takes.SwitchTo("original");
        Tick();
        Assert.AreEqual(5, mover.speed);
    }

    // ---------- Things a game does to its own values

    sealed class Settings { public float speed = 5; }
    sealed class Enemy : MonoBehaviour { public Settings settings; public float run = 7; }
    Enemy NewEnemy(Settings settings)
    {
        var enemy = new GameObject("enemy").AddComponent<Enemy>();
        enemy.settings = settings;
        made.Add(enemy.gameObject);
        dials.Bind(v => TakesSpec.Number("speed", v, 0, 20), "speed", () => enemy.settings.speed, v => enemy.settings.speed = v, TakesSpec.ToFloat);
        return enemy;
    }
    static Json TwoSpeeds() { return TakesJson.ParseObject(TakesJson.Write(SpeedRound(9)).Replace("}]}", "}},{\"id\":\"b\",\"name\":\"B\",\"set\":{\"speed\":12}}]}").Replace("9}}}", "9}}")); }
    void Play(string id) { Assert.IsTrue(takes.SwitchTo(id)); Tick(); }

    [Test]
    public void Objects_that_share_an_asset_share_its_original()
    {
        var asset = new Settings();
        NewEnemy(asset);
        NewEnemy(asset);
        BootWith(SpeedRound(9));
        Play("a");
        Assert.AreEqual(9, asset.speed);
        Assert.AreEqual(5.0, Speed(Told(), "originals"));
        NewEnemy(asset); // Spawned while the take is on.
        Assert.AreEqual(9, asset.speed);
        Tick(1);
        Play("original");
        Assert.AreEqual(5, asset.speed);
        Play("a");
        dials.SetMoment(() => asset.speed = 6);
        takes.Replay();
        Tick();
        Tick();
        Assert.AreEqual(9, asset.speed);
        takes.Stop();
        takes = null;
        Assert.AreEqual(6, asset.speed, "the hook gave it a new original");
    }

    [Test]
    public void A_shared_asset_goes_back_when_its_last_object_goes()
    {
        var asset = new Settings();
        Enemy first = NewEnemy(asset), second = NewEnemy(asset);
        BootWith(SpeedRound(9));
        Play("a");
        UnityEngine.Object.DestroyImmediate(first.gameObject);
        Tick(1);
        Assert.AreEqual(9, asset.speed, "one is still there");
        var third = NewEnemy(asset);
        Tick();
        Tick();
        asset.speed = 18; // A power-up, which the death of an enemy must not undo
        Tick();
        Tick();
        asset.speed = 19;
        UnityEngine.Object.DestroyImmediate(third.gameObject);
        Tick(1);
        Assert.AreEqual(19, asset.speed);
        asset.speed = 9;
        UnityEngine.Object.DestroyImmediate(second.gameObject);
        Tick(1);
        Assert.AreEqual(5, asset.speed, "nobody is left");
        Assert.AreEqual(5.0, dials.Find("speed").Original);
    }

    [TestCase(true)] [TestCase(false)]
    public void A_shared_asset_survives_a_scene_reload_and_a_stop(bool again)
    {
        var asset = new Settings();
        var enemy = NewEnemy(asset);
        BootWith(SpeedRound(9));
        Play("a");
        UnityEngine.Object.DestroyImmediate(enemy.gameObject);
        if (again)
        {
            NewEnemy(asset);
            Assert.AreEqual(5.0, dials.Find("speed").Original);
            Assert.AreEqual(9, asset.speed);
            Tick(1);
            Play("original");
            Assert.AreEqual(5, asset.speed);
            Play("a");
        }
        takes.Stop();
        takes = null;
        Assert.AreEqual(5, asset.speed);
    }

    [TestCase("original", 5)] [TestCase("b", 12)] [TestCase("a", 9)]
    public void A_pause_hook_may_save_and_restore_what_a_dial_moves(string to, float value)
    {
        var mover = NewMover();
        BindSpeed(mover);
        float saved = 0;
        dials.SetPause(on => { if (on) { saved = mover.speed; mover.speed = 0; } else mover.speed = saved; });
        BootWith(TwoSpeeds());
        Play("a");
        takes.Captured = true;
        Tick();
        Play(to);
        Tick(1);
        Assert.AreEqual(0, mover.speed, "still paused");
        Assert.AreEqual((double)value, Speed(Told()));
        takes.Captured = false;
        Assert.AreEqual(value, mover.speed);
        Tick(1);
        Assert.AreEqual(value, mover.speed);
        Assert.AreEqual(5.0, Speed(Told(), "originals"));
        takes.Stop();
        takes = null;
        Assert.AreEqual(5, mover.speed);
    }

    [TestCase(false)] [TestCase(true)]
    public void A_value_that_comes_just_after_binding_is_the_original(bool nextFrame)
    {
        BindSpeed(NewMover());
        BootWith(SpeedRound(9));
        Play("a");
        var spawned = NewMover();
        BindSpeed(spawned); // OnEnable, inside Instantiate
        if (nextFrame) Tick();
        spawned.speed = 3; // The spawner, or its own Start
        Tick();
        Assert.AreEqual(9, spawned.speed);
        Tick();
        Tick();
        spawned.speed = 15;
        Tick(1);
        Assert.AreEqual(15, spawned.speed, "later it is a power-up");
        Play("original");
        Assert.AreEqual(3, spawned.speed);
    }

    [Test]
    public void An_answer_may_lie_outside_the_limits()
    {
        var mover = NewMover();
        BindSpeed(mover);
        BootWith(SpeedRound(9));
        Play("a");
        mover.speed = 25;
        Assert.AreEqual(25.0, Speed(Told()));
        mover.speed = float.NaN;
        Assert.AreEqual(9.0, Speed(Told()), "that is not a number");
    }

    [TestCase("b", false, 12)] [TestCase("original", false, 5)] [TestCase("b", true, 12)] [TestCase("original", true, 7)]
    public void A_moment_of_null_does_not_disconnect_a_dial(string to, bool swapped, float value)
    {
        var asset = new Settings();
        var enemy = NewEnemy(asset);
        BootWith(TwoSpeeds());
        Play("a");
        enemy.settings = null;
        Tick(1);
        Play(to);
        Tick(1);
        enemy.settings = swapped ? new Settings { speed = 7 } : asset;
        Tick(1);
        Assert.AreEqual(value, enemy.settings.speed);
        Assert.AreEqual((double)value, Speed(Told()));
        Play("a");
        Assert.AreEqual(9, enemy.settings.speed);
        takes.Stop();
        takes = null;
        Assert.AreEqual(swapped ? 7 : 5, enemy.settings.speed);
        LogAssert.NoUnexpectedReceived();
    }

    [Test]
    public void A_game_that_writes_a_bound_value_is_told_once()
    {
        var mover = NewMover();
        BindSpeed(mover);
        dials.SetMoment(() => mover.speed = 5);
        dials.SetPause(on => mover.speed = on ? 0 : 5);
        BootWith(TwoSpeeds());
        var warnings = new List<string>();
        Application.LogCallback heard = (text, stack, type) => { if (type == LogType.Warning) warnings.Add(text); };
        Application.logMessageReceived += heard;
        try
        {
            mover.speed = 6;
            Tick(1);
            mover.speed = 5;
            Play("a");
            takes.Replay();
            Tick(1);
            Tick(1);
            takes.Captured = true;
            Tick(1);
            takes.Captured = false;
            Tick(1);
            Assert.IsEmpty(warnings, "the original, the restart point and the pause are all fine");
            Assert.AreEqual(9, mover.speed);
            mover.speed = 5;
            Tick(1);
            Assert.AreEqual(9, mover.speed, "back at the original gets the take again");
            Assert.AreEqual(1, warnings.Count);
            StringAssert.Contains("Takes.Dial(\"speed\"", warnings[0]);
            for (var i = 0; i < 3; i++) { mover.speed = 14 + i; Tick(1); }
            Assert.AreEqual(16, mover.speed, "any other value is left alone");
            Assert.AreEqual(16.0, Speed(Told()));
            Assert.AreEqual(5.0, Speed(Told(), "originals"));
            Play("original");
            Assert.AreEqual(5, mover.speed);
            Assert.AreEqual(1, warnings.Count, "once for each dial");
        }
        finally { Application.logMessageReceived -= heard; }
    }

    [TestCase("")] [TestCase("bind")] [TestCase("destroy")]
    public void A_moment_of_null_does_not_hide_that_an_asset_is_shared(string then)
    {
        var asset = new Settings();
        Enemy first = NewEnemy(asset), second = NewEnemy(asset);
        BootWith(SpeedRound(9));
        Tick(1);
        first.settings = null;
        Play("a");
        Assert.AreEqual(9, asset.speed);
        first.settings = asset;
        if (then == "bind") NewEnemy(asset);
        if (then == "destroy") UnityEngine.Object.DestroyImmediate(second.gameObject);
        Tick(1);
        Assert.AreEqual(9, asset.speed);
        Assert.AreEqual(5.0, Speed(Told(), "originals"));
        Play("original");
        Assert.AreEqual(5, asset.speed);
        Play("a");
        takes.Stop();
        takes = null;
        Assert.AreEqual(5, asset.speed);
    }

    [TestCase(false, false)] [TestCase(true, false)] [TestCase(false, true)]
    public void A_setup_script_speaks_for_everyone_who_shares_the_asset(bool nextFrame, bool oneWasThere)
    {
        var asset = new Settings();
        BindSpeed(NewMover());
        BootWith(SpeedRound(9));
        if (oneWasThere) NewEnemy(asset);
        Play("a");
        Tick();
        Tick();
        NewEnemy(asset);
        NewEnemy(asset);
        if (nextFrame) Tick();
        asset.speed = 3;
        Tick();
        Assert.AreEqual(9, asset.speed);
        Play("original");
        Assert.AreEqual(3, asset.speed);
        Play("a");
        takes.Stop();
        takes = null;
        Assert.AreEqual(3, asset.speed);
    }

    [TestCase(18)] [TestCase(3)] // Also when it happens to be the same value
    public void A_powerup_elsewhere_is_not_a_setup_script(float powerup)
    {
        var asset = new Settings();
        var other = NewMover();
        BindSpeed(other);
        BootWith(SpeedRound(9));
        Play("a");
        Tick(1);
        other.speed = powerup;
        NewEnemy(asset);
        NewEnemy(asset);
        asset.speed = 3;
        Tick();
        Assert.AreEqual(powerup, other.speed);
        Play("original");
        Assert.AreEqual(5, other.speed);
        Assert.AreEqual(3, asset.speed);
    }

    [Test]
    public void A_spawn_leaves_the_powerups_of_others_alone()
    {
        var quick = NewMover();
        BindSpeed(quick);
        BootWith(SpeedRound(5)); // The same as the original, so the take has nothing to write.
        Play("a");
        Tick(1);
        quick.speed = 10;
        Tick(1);
        var spawned = NewMover();
        BindSpeed(spawned);
        spawned.speed = 3;
        Tick();
        Tick(1);
        Assert.AreEqual(5, spawned.speed);
        Assert.AreEqual(10, quick.speed);
    }

    [TestCase(false)] [TestCase(true)]
    public void A_take_that_equals_the_prefab_still_reaches_a_new_object(bool nextFrame)
    {
        BindSpeed(NewMover(7));
        BootWith(SpeedRound(5));
        Play("a");
        var spawned = NewMover();
        BindSpeed(spawned);
        if (nextFrame) Tick();
        spawned.speed = 3;
        Tick();
        Assert.AreEqual(5, spawned.speed);
        Play("original");
        Assert.AreEqual(3, spawned.speed);
    }

    [TestCase("a", 9)] [TestCase("original", 5)]
    public void Binding_while_the_panel_is_open_does_not_unpause_the_game(string id, float value)
    {
        var asset = new Settings();
        float saved = 0;
        dials.SetPause(on => { if (on) { saved = asset.speed; asset.speed = 0; } else asset.speed = saved; });
        var first = NewEnemy(asset);
        BootWith(SpeedRound(9));
        Tick();
        Play(id);
        takes.Captured = true;
        Tick();
        NewEnemy(asset);
        Tick(1);
        Assert.AreEqual(0, asset.speed, "still paused");
        takes.Captured = false;
        Tick(1);
        Assert.AreEqual(value, asset.speed);
        UnityEngine.Object.DestroyImmediate(first.gameObject);
        Tick(1);
        Assert.AreEqual(value, asset.speed);
        Play("original");
        Assert.AreEqual(5, asset.speed);
        Assert.AreEqual(5.0, dials.Find("speed").Original);
    }

    [Test]
    public void Stopping_just_after_a_moment_of_null_gives_the_original_back()
    {
        var asset = new Settings();
        var enemy = NewEnemy(asset);
        BootWith(SpeedRound(9));
        Play("a");
        enemy.settings = null;
        Play("original");
        enemy.settings = asset;
        takes.Stop();
        takes = null;
        Assert.AreEqual(5, asset.speed);
    }

    // Random sequences against a simple model: an asset has one original, and a take is on it while something has it bound.
    // Left out: moments of null, and power-ups during a take. A failure prints its seed and what happened.
    [TestCase(1)] [TestCase(2)] [TestCase(3)] [TestCase(4)] [TestCase(5)] [TestCase(6)] [TestCase(7)] [TestCase(8)]
    public void Whatever_happens_the_original_comes_back(int block)
    {
        var round = SpeedRound(9);
        round["takes"] = TakesJson.ParseObject("{\"t\":[{\"id\":\"a\",\"name\":\"A\",\"set\":{\"speed\":9}},{\"id\":\"b\",\"name\":\"B\",\"set\":{\"speed\":12}},{\"id\":\"same\",\"name\":\"Same\",\"set\":{\"speed\":5}}]}")["t"];
        Settings paused = null;
        float saved = 0;
        dials.SetPause(on => { if (on) { saved = paused.speed; paused.speed = 0; } else paused.speed = saved; });
        BindSpeed(NewMover()); // So that the round has its dial from the start.
        BootWith(round);
        UnityEngine.Object.DestroyImmediate(made[0]);
        Tick(1);
        for (var n = 0; n < 250; n++)
        {
            var seed = block * 1000 + n;
            var random = new System.Random(seed);
            var assets = new List<Settings> { new Settings(), new Settings() }; // These two are shared. The pause hook has the first.
            var originals = new List<float> { 5, 5 };
            var living = new List<KeyValuePair<Enemy, int>>();
            var story = new StringBuilder("seed " + seed + ":");
            var take = "original";
            var known = false; // The first asset was bound when the panel opened.
            paused = assets[0];
            Action<string> check = when =>
            {
                for (var i = 0; i < assets.Count; i++)
                {
                    var on = take != "original" && when != "stopped" && living.Exists(l => l.Value == i);
                    var expected = i == 0 && takes.Captured ? 0 : !on ? originals[i] : take == "a" ? 9 : take == "b" ? 12 : 5;
                    if (assets[i].speed != expected) Assert.Fail(story + " " + when + ", asset " + i + " has " + assets[i].speed + " and not " + expected);
                }
                if (living.Count == 0 || takes.Captured) return;
                dials.Look(); // As every answer does
                if ((double)dials.Find("speed").Original != originals[living[0].Value])
                    Assert.Fail(story + " " + when + ", the dial says " + dials.Find("speed").Original + " and not " + originals[living[0].Value]);
            };
            Action settle = () => { Tick(0.3); Tick(0.3); check("then"); };
            for (var step = 0; step < 12; step++)
            {
                var what = random.Next(10);
                if (what < 4)
                {
                    var asset = random.Next(3);
                    if (asset == 0 && takes.Captured && !known) continue; // Nobody can know what it was.
                    if (asset == 2) { asset = assets.Count; assets.Add(new Settings()); originals.Add(5); }
                    var late = random.Next(2) == 0 && !(asset == 0 && takes.Captured);
                    for (var i = random.Next(3); i >= 0; i--) living.Add(new KeyValuePair<Enemy, int>(NewEnemy(assets[asset]), asset));
                    story.Append(" bind " + asset);
                    if (random.Next(3) == 0) { Tick(); story.Append(" tick"); }
                    if (late)
                    {
                        assets[asset].speed = originals[asset] = new[] { 2, 3, 4, 7 }[random.Next(4)];
                        story.Append(" late " + originals[asset]);
                    }
                    else if (random.Next(2) == 0) continue;
                }
                else if (what < 7)
                {
                    take = new[] { "original", "a", "b", "same" }[random.Next(4)];
                    takes.SwitchTo(take);
                    story.Append(" " + take);
                    if (random.Next(2) == 0) continue;
                }
                else if (what < 8)
                {
                    known = living.Exists(l => l.Value == 0);
                    takes.Captured = !takes.Captured;
                    story.Append(takes.Captured ? " open" : " close");
                    if (random.Next(2) == 0) continue;
                }
                else if (living.Count > 0)
                {
                    for (var i = random.Next(2); i >= 0 && living.Count > 0; i--)
                    {
                        var at = random.Next(living.Count);
                        story.Append(" destroy one of " + living[at].Value);
                        UnityEngine.Object.DestroyImmediate(living[at].Key.gameObject);
                        living.RemoveAt(at);
                    }
                }
                settle();
            }
            takes.Captured = false; // What Stop does, without starting a new runtime every time
            dials.Restore();
            check("stopped");
            foreach (var l in living) UnityEngine.Object.DestroyImmediate(l.Key.gameObject);
            made.Clear();
            takes.SwitchTo("original");
            Tick(0.3);
            Tick(0.3);
        }
    }

    static float scale;
    [Test]
    public void A_pause_ends_even_when_its_object_is_gone()
    {
        scale = 5;
        var owner = NewMover();
        dials.Bind(v => TakesSpec.Number("speed", v, 0, 20), "speed", () => scale, v => scale = v, TakesSpec.ToFloat);
        dials.SetPause(on => scale = on ? 0 : owner.speed);
        BootWith(SpeedRound(9));
        takes.Captured = true;
        Assert.AreEqual(0, scale);
        UnityEngine.Object.DestroyImmediate(owner.gameObject);
        takes.Captured = false;
        Assert.AreEqual(5, scale);
        scale = 6;
        Tick(1);
        Play("a");
        Assert.AreEqual(9, scale);
        Play("original");
        Assert.AreEqual(6, scale, "it listens to the game again");
    }

    [Test]
    public void One_object_cannot_use_a_name_for_two_values()
    {
        var enemy = NewEnemy(new Settings());
        LogAssert.Expect(LogType.Error, new System.Text.RegularExpressions.Regex("speed.*own name"));
        dials.Bind(v => TakesSpec.Number("speed", v, 0, 20), "speed", () => enemy.run, v => enemy.run = v, TakesSpec.ToFloat);
        BootWith(SpeedRound(9));
        Play("a");
        Assert.AreEqual(9, enemy.settings.speed);
        Assert.AreEqual(7, enemy.run);
        takes.Stop();
        takes = null;
        Assert.AreEqual(5, enemy.settings.speed);
    }

    // Speed is in the base only. The take moves something else.
    static Json BasedRound(double speed)
    {
        return TakesJson.ParseObject("{\"version\":1,\"id\":\"r1\",\"base\":{\"speed\":" + speed + "},\"parts\":[{\"id\":\"p\",\"name\":\"P\",\"dials\":[\"other\"]}],\"takes\":[{\"id\":\"a\",\"name\":\"A\",\"set\":{\"other\":3}}]}");
    }

    [TestCase(false)] [TestCase(true)]
    public void A_base_that_repeats_the_original_follows_the_game(bool before)
    {
        dials.AddDial(TakesSpec.Number("other", 0, 0, 5), 0f, TakesSpec.ToFloat);
        var mover = NewMover();
        BindSpeed(mover);
        if (before) // A power-up between the answer and a restart
        {
            Put("replies.jsonl", "{\"version\":1,\"seq\":1,\"session\":\"x\",\"at\":1,\"round\":\"r0\",\"action\":\"more\",\"values\":{\"speed\":5},\"originals\":{\"speed\":5}}\n");
            mover.speed = 7;
        }
        BootWith(BasedRound(5));
        Tick(1);
        mover.speed = 7;
        Play("a");
        Assert.AreEqual(7, mover.speed);
        Play("yours");
        Tick(1);
        Assert.AreEqual(7, mover.speed);
        var reply = Told();
        Assert.AreEqual(7.0, Speed(reply));
        Assert.AreEqual(7.0, Speed(reply, "originals"));
    }

    [Test]
    public void A_base_still_moves_what_a_take_had_moved()
    {
        Mover slow = NewMover(3), quick = NewMover(6);
        BindSpeed(slow);
        BindSpeed(quick);
        dials.AddDial(TakesSpec.Number("other", 0, 0, 5), 0f, TakesSpec.ToFloat);
        BootWith(SpeedRound(3)); // The original of the first, and news for the second.
        Play("a");
        Push(With(BasedRound(3), "id", "r2"));
        Play("a");
        Assert.AreEqual(3, quick.speed, "they loved it like that");
        Play("original");
        Assert.AreEqual(6, quick.speed);
    }

    [Test]
    public void A_held_feel_that_leaves_out_a_dial_has_the_landed_version_there()
    {
        dials.AddDial(TakesSpec.Number("other", 0, 0, 5), 0f, TakesSpec.ToFloat);
        var mover = NewMover();
        BindSpeed(mover);
        Put("live.json", "{\"version\":1,\"round\":\"r1\",\"take\":\"yours\",\"mix\":{},\"kept\":[],\"amount\":{},\"held\":{\"other\":2}}");
        BootWith(BasedRound(9));
        Tick();
        Assert.IsTrue(takes.Holding);
        Assert.AreEqual(9, mover.speed);
    }

    // ---------- Files that come at an awkward time

    [TestCase(false)] [TestCase(true)]
    public void Stopping_at_a_menu_keeps_the_place(bool holding)
    {
        Mover mover;
        if (holding) mover = HoldingRound();
        else
        {
            mover = NewMover();
            BindSpeed(mover);
            BootWith(SpeedRound(9));
            takes.SwitchTo("a");
            takes.More("p");
            Tick();
        }
        for (var i = 0; i < 2; i++) // Two menus in a row
        {
            takes.Stop();
            dials = new TakesRegistry();
            dials.AddDial(TakesSpec.Boolean("menu", false), false, TakesSpec.ToBool);
            Boot();
            Until(() => !Equals(Live()["at"], 0.0), "the menu runs");
            Assert.IsNull(Live()["round"]);
        }
        takes.Stop();
        Assert.IsNull(Live()["round"]);
        dials = new TakesRegistry();
        BindSpeed(mover);
        Boot();
        Until(() => takes.Round != null, "the round lands");
        Tick();
        Assert.AreEqual(10.6f, mover.speed);
        Assert.AreEqual(holding, takes.Holding);
        Assert.AreEqual(!holding, takes.IsKept("p"));
        Until(() => Live()["round"] != null, "live.json has the round");
        Assert.IsFalse(Live().ContainsKey("resume"));
    }

    [Test]
    public void The_same_round_again_is_not_news()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        var id = takes.Round.Id;
        takes.SwitchTo("heavy");
        takes.ToggleKeep("freeze");
        for (var i = 0; i < 20; i++) Tick(0.2);
        Told("more");
        Until(() => takes.Sent.Seq == 1, "the answer is saved");
        var played = takes.SecondsOn("heavy");
        Put("round.json", TakesJson.Write(CaseRound("plain")) + " ");
        Put("cursor.json", "{\"seq\":1}");
        Until(() => takes.Sent == null || takes.Sent.Read, "the files are read");
        for (var i = 0; i < 10; i++) { Tick(); Thread.Sleep(5); }
        Assert.IsNotNull(takes.Sent);
        Assert.IsTrue(takes.IsKept("freeze"));
        Assert.GreaterOrEqual(takes.SecondsOn("heavy"), played);

        // The agent takes back a round that was waiting for new code.
        Put("round.json", With(DodgeRound("r9"), "restart", true));
        Until(() => takes.NeedsRestart == "r9", "the round waits");
        Put("round.json", CaseRound("plain"));
        Until(() => takes.NeedsRestart == null, "it is gone");
        Assert.AreEqual(id, takes.Round.Id);
        Assert.IsTrue(takes.IsKept("freeze"));
        AddDodge();
        Tick(2);
        Assert.AreEqual(id, takes.Round.Id);
    }

    // They keep a bit more of A, answer and play on. Round 2 then holds a feel that is none of its slots.
    Mover HoldingRound()
    {
        var mover = NewMover();
        BindSpeed(mover);
        BootWith(SpeedRound(9));
        takes.SwitchTo("a");
        takes.More("p");
        Tick();
        Push(SpeedRound(12, "r2"));
        Tick();
        Assert.IsTrue(takes.Holding);
        Assert.AreEqual(10.6f, mover.speed);
        return mover;
    }

    [Test]
    public void Live_json_has_what_they_hold_until_the_first_switch()
    {
        HoldingRound();
        Until(() => Equals(Live()["round"], "r2"), "live.json has the round");
        CollectionAssert.AreEqual(new Json { { "speed", 10.6 } }, (Json)Live()["held"]);
        Assert.AreEqual("original", Live()["take"]);
        takes.SwitchTo("a");
        Until(() => Equals(Live()["take"], "a"), "the switch is reported");
        Assert.IsFalse(Live().ContainsKey("held"));
        takes.SwitchTo("original");
        Tick();
        Push(SpeedRound(8, "r3"));
        Until(() => Equals(Live()["round"], "r3"), "live.json has the round");
        Assert.IsFalse(Live().ContainsKey("held"), "they landed on a slot");
    }

    [Test]
    public void Held_says_original_where_the_slot_would_say_something_else()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        takes.SwitchTo("quick");
        Tick();
        Push(CaseRound("based"));
        Assert.IsTrue(takes.Holding);
        Until(() => Equals(Live()["round"], "r2"), "live.json has the round");
        Assert.AreEqual("yours", Live()["take"]);
        // Yours has 90, true and 7. Quick had 0, true and 5, with its own swing and tint.
        CollectionAssert.AreEquivalent(new Json { { "hitstop_ms", 0.0 }, { "windup_ms", 40.0 }, { "speed", 5.0 }, { "tint", "#ffc53d" }, { "trail", true } }, (Json)Live()["held"]);
        AssertValues(new Json { { "hitstop_ms", 0.0 }, { "windup_ms", 40.0 }, { "speed", 5.0 } }, Now, "game");
    }

    [TestCase(false)] [TestCase(true)]
    public void A_restart_brings_the_held_feel_back(bool late)
    {
        var mover = HoldingRound();
        Until(() => Equals(Live()["round"], "r2"), "live.json has the round");
        takes.Stop();
        Assert.AreEqual(5, mover.speed);
        Assert.IsTrue(Live().ContainsKey("held"));

        dials = new TakesRegistry();
        dials.AddDial(TakesSpec.Boolean("other", false), false, TakesSpec.ToBool);
        if (!late) BindSpeed(mover);
        Boot();
        for (var i = 0; i < 6; i++) { Tick(); Thread.Sleep(5); }
        if (late) { Assert.IsNull(takes.Round); BindSpeed(mover); }
        Until(() => takes.Round != null, "the round lands");
        Tick();
        Assert.IsTrue(takes.Holding && takes.Fresh);
        Assert.AreEqual(10.6f, mover.speed);
        Assert.AreEqual(10.6, Speed(Told("more")));
        takes.Next();
        Tick();
        Assert.AreEqual(12, mover.speed);
    }

    [TestCase("\"held\":7")] [TestCase("\"held\":{}")] [TestCase("\"held\":{\"speed\":\"fast\"}")] [TestCase("\"held\":{\"speed\":500}")] [TestCase("\"held\":{\"speed\":null,\"gone\":3}")]
    public void A_held_value_that_does_not_fit_is_the_original(string held)
    {
        var mover = NewMover();
        BindSpeed(mover);
        Put("live.json", "{\"version\":1,\"round\":\"r1\",\"take\":\"original\",\"mix\":{},\"kept\":[],\"amount\":{}," + held + "}");
        BootWith(SpeedRound(9));
        Tick();
        Assert.AreEqual(5, mover.speed);
        takes.Next();
        Tick();
        Assert.AreEqual(9, mover.speed);
    }

    // ---------- Play time

    [Test]
    public void Only_time_somebody_plays_counts()
    {
        var mover = NewMover();
        BindSpeed(mover);
        BootWith(SpeedRound(9));
        takes.SwitchTo("a");
        Action<int, bool, bool> play = (seconds, focused, input) => { for (var i = 0; i < seconds * 10; i++) takes.Tick(time += 0.1, 0.1, focused, input); };
        Func<double> on = () => takes.SecondsOn("a");
        play(1, true, true);
        var start = on();
        play(30, true, false);
        Assert.AreEqual(20, on() - start, 0.11, "20 seconds after the last input it stops");
        play(1, true, true);
        Assert.AreEqual(21, on() - start, 0.21, "and goes on with the next one");
        play(5, false, true);
        Assert.AreEqual(21, on() - start, 0.21, "another window does not count");
        play(60, false, false);
        play(1, true, false);
        Assert.AreEqual(21, on() - start, 0.21, "coming back is not input for the game");
        play(1, true, true);
        takes.Captured = true;
        play(5, true, true);
        takes.Captured = false;
        Assert.AreEqual(22, on() - start, 0.31, "neither does the panel");
        play(1, true, true);
        Assert.AreEqual(Math.Round(on()), ((Json)Told()["seconds"])["a"]);
    }

    // ---------- The base

    [TestCase("missing")] [TestCase("null")] [TestCase("empty")]
    public void Without_a_base_a_round_starts_from_the_original(string kind)
    {
        CaseDials();
        var round = new Json(CaseRound("based"));
        round.Remove("base");
        if (kind != "missing") round["base"] = kind == "null" ? null : new Json();
        BootWith(round);
        Tick();
        Assert.AreEqual("original", takes.Current.Id);
        Assert.IsFalse(takes.Holding);
        CollectionAssert.AreEqual(new[] { "heavy", "quick", "original" }, takes.AllSlots.Select(s => s.Id));
        takes.SwitchTo("quick");
        Tick();
        AssertValues(new Json { { "hitstop_ms", 0.0 }, { "windup_ms", 40.0 }, { "speed", 5.0 } }, Now, "what quick leaves out is original");
        Assert.AreEqual("original", ((Json)Told()["mix"])["freeze"]);

        // In a running game the feel stays until they switch, and there is still no way back to "yours".
        Push(With(round, "id", "r5"));
        Assert.IsTrue(takes.Holding);
        Tick();
        AssertValues(new Json { { "windup_ms", 40.0 }, { "trail", true } }, Now, "held");
        Assert.IsNull(takes.Slot("yours").Id);
    }

    [Test]
    public void Time_before_the_first_switch_belongs_to_no_take()
    {
        HoldingRound();
        for (var i = 0; i < 20; i++) Tick(0.2);
        var reply = Told("more");
        foreach (var pair in (Json)reply["seconds"]) Assert.AreEqual(0.0, pair.Value, pair.Key);
        Assert.AreEqual(10.6, Speed(reply), "the values are right even when no slot has them");
        Assert.AreEqual("original", ((Json)reply["mix"])["p"]);
        takes.SwitchTo("original");
        for (var i = 0; i < 10; i++) Tick(0.2);
        Assert.AreEqual(2, takes.SecondsOn("original"), 0.01);
    }

    [TestCase(true)] [TestCase(false)]
    public void A_script_reload_keeps_the_place_until_a_late_dial_is_there(bool holding)
    {
        Mover mover;
        if (holding) mover = HoldingRound();
        else
        {
            mover = NewMover();
            BindSpeed(mover);
            BootWith(SpeedRound(9));
            takes.SwitchTo("a");
            takes.More("p");
        }
        for (var i = 0; i < 10; i++) Tick(0.2);
        Assert.AreEqual(10.6f, mover.speed);
        var played = takes.SecondsOn("a");
        LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("no dial called speed"));
        for (var again = 0; again < 2; again++) // The second reload comes before the dial.
        {
            var memory = takes.Memory;
            takes.Stop();
            Assert.AreEqual(5, mover.speed);
            dials = new TakesRegistry();
            takes = new TakesRuntime(folder, "Tests", dials) { Memory = memory };
            takes.Start();
            for (var i = 0; i < 6; i++) { Tick(); Thread.Sleep(5); }
            Assert.IsNull(takes.Round);
        }
        Until(() => { Tick(0.2); return takes.RefusedReason != null; }, "the wait is over");
        BindSpeed(mover);
        Tick();
        Assert.AreEqual(10.6f, mover.speed);
        Assert.AreEqual(holding, takes.Holding);
        Assert.AreEqual(holding, takes.Fresh);
        Assert.AreEqual(!holding, takes.IsKept("p"));
        Assert.AreEqual(played, takes.SecondsOn("a"), 0.1);
    }

    [Test]
    public void New_limits_while_a_round_plays_do_not_break_the_answer()
    {
        var speed = dials.AddDial(TakesSpec.Number("speed", 5, 0, 20), 5f, TakesSpec.ToFloat);
        BootWith(SpeedRound(9));
        takes.SwitchTo("a");
        takes.More("p");
        Tick();
        Assert.AreEqual(10.6f, speed.Value);
        Assert.AreSame(speed, dials.AddDial(TakesSpec.Number("speed", 5, 0, 10), 5f, TakesSpec.ToFloat));
        Tick();
        Assert.AreEqual(10, speed.Value);
        Assert.AreEqual(10.0, Speed(Told()));
        dials.AddDial(TakesSpec.Number("speed", 5, 4, 8), 5f, TakesSpec.ToFloat);
        var reply = Told();
        Assert.AreEqual(5.0, Speed(reply), "the take no longer fits, so the original plays");
        Tick();
        Assert.AreEqual(5, speed.Value);
        Assert.IsFalse(takes.CanAdjust("p", 1));
        Assert.IsTrue(takes.StartBlind() || !takes.IsBlind);
        takes.StopBlind();
        Tick();
        Until(() => ((Json)((Json)Live()["dials"])["speed"])["max"].Equals(8.0), "live.json has the new limits");
    }

    [Test]
    public void Floats_reach_the_answer_unrounded()
    {
        var mover = NewMover(100000.25f);
        dials.Bind(v => TakesSpec.Number("speed", v, 0, 1e6f), "speed", () => mover.speed, v => mover.speed = v, TakesSpec.ToFloat);
        var round = SpeedRound(0);
        ((Json)((Json)((List<object>)round["takes"])[0])["set"])["speed"] = 0.1234567891;
        BootWith(round);
        Assert.AreEqual(100000.25, Speed(Told("none")));
        takes.SwitchTo("a");
        Tick();
        var reply = Told();
        Assert.AreEqual(mover.speed, (float)(double)Speed(reply));
        Assert.AreEqual(TakesJson.FromFloat(mover.speed), Speed(reply), "exactly what the game had, not what the round said");
        Assert.AreEqual(100000.25, Speed(reply, "originals"));
        StringAssert.Contains("100000.25", takes.Sent.Json);
    }

    [Test]
    public void Stopping_with_the_panel_open_gives_everything_back()
    {
        var mover = NewMover();
        BindSpeed(mover);
        var paused = false;
        dials.SetPause(on => paused = on);
        BootWith(SpeedRound(9));
        takes.SwitchTo("a");
        takes.Captured = true;
        TakesRuntime.SetBusyKeys(true);
        Tick();
        Assert.IsTrue(paused);
        takes.Stop();
        takes = null;
        Assert.IsFalse(paused);
        Assert.IsFalse(Takes.Busy);
        Assert.AreEqual(5, mover.speed);
    }

    // ---------- A round that needs new code

    static Json DodgeRound(string id) { return TakesJson.ParseObject(TakesJson.Write(SpeedRound(9, id)).Replace("\"speed\"", "\"dodge\"")); }
    void AddDodge() { dials.AddDial(TakesSpec.Number("dodge", 5, 0, 20), 5f, TakesSpec.ToFloat); }

    [Test]
    public void A_round_for_new_code_waits_for_a_restart()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        takes.SwitchTo("heavy");
        for (var i = 0; i < 20; i++) Tick(0.2);
        var base_ = (Json)Told("more")["values"];
        var next = With(With(With(DodgeRound("r9"), "restart", true), "base", base_), "ask", "a dodge");
        Put("round.json", next);
        Until(() => takes.NeedsRestart == "r9", "the round waits");
        Until(() => Equals(Live()["needs_restart"], "r9"), "live.json says so");
        Assert.IsNull(Live()["error"]);
        Assert.IsNull(takes.RefusedReason);
        Assert.AreEqual(CaseRound("plain")["id"], takes.Round.Id);
        for (var i = 0; i < 30; i++) Tick(0.2);
        Assert.AreEqual(1, changes.Count(c => c == TakesChange.RestartNeeded));
        takes.SwitchTo("original");
        takes.SwitchTo("heavy");
        Tick();
        Assert.AreEqual("use", Told()["action"], "the current round can still be answered");
        AssertValues(base_, Now, "still playing");
        LogAssert.NoUnexpectedReceived();
        takes.Stop();

        // Play mode again, now with the new code.
        dials = new TakesRegistry();
        CaseDials();
        AddDodge();
        Boot();
        Until(() => takes.Round != null, "the round lands");
        Assert.AreEqual("r9", takes.Round.Id);
        Assert.AreEqual("yours", takes.Current.Id);
        Assert.IsNull(takes.NeedsRestart);
        AssertValues(base_, Now, "their own mix");
        Until(() => Equals(Live()["round"], "r9") && Live()["needs_restart"] == null, "live.json has moved on");
    }

    [Test]
    public void A_restart_does_not_excuse_other_faults_or_old_code()
    {
        CaseDials();
        BootWith(CaseRound("plain"));
        for (var i = 0; i < 20; i++) Tick(0.2);
        LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("ghost"));
        Put("round.json", With(With(DodgeRound("r8"), "restart", true), "start", "ghost"));
        Until(() => takes.RefusedReason != null, "a wrong round is refused");
        Assert.IsNull(takes.NeedsRestart);
        Put("round.json", With(DodgeRound("r9"), "restart", true));
        Until(() => takes.NeedsRestart == "r9", "the round waits");
        Assert.IsNull(takes.RefusedReason);
        // The dial appears without a restart after all.
        AddDodge();
        Tick();
        Assert.AreEqual("r9", takes.Round.Id);
        takes.Stop();

        LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("no dial called dodge"));
        dials = new TakesRegistry();
        CaseDials();
        Boot();
        Until(() => { Tick(0.2); return takes.RefusedReason != null; }, "a restart without the new code");
        Assert.IsNull(takes.NeedsRestart);
    }

    [Test]
    public void A_setter_that_fails_is_let_go()
    {
        var value = 1f;
        dials.Bind(v => TakesSpec.Number("speed", v, 0, 20), "speed", () => value, v => throw new InvalidOperationException("no"), TakesSpec.ToFloat);
        BootWith(SpeedRound(9));
        LogAssert.Expect(LogType.Warning, new System.Text.RegularExpressions.Regex("let go of speed"));
        takes.SwitchTo("a");
        Tick();
        Tick(1);
        Assert.AreEqual(0, dials.Find("speed").Targets.Count);
    }

    [Test]
    public void A_bad_dial_is_reported_and_still_gives_its_original()
    {
        LogAssert.Expect(LogType.Error, new System.Text.RegularExpressions.Regex("ignores the dial \"bad name\""));
        Assert.AreEqual(3, dials.AddDial(TakesSpec.Number("bad name", 3, 0, 5), 3f, TakesSpec.ToFloat).Value);
        Assert.AreEqual(0, dials.Count);
        var a = dials.AddDial(TakesSpec.Number("x", 3, 0, 5), 3f, TakesSpec.ToFloat);
        Assert.AreSame(a, dials.AddDial(TakesSpec.Number("x", 3, 0, 5), 3f, TakesSpec.ToFloat));
        LogAssert.Expect(LogType.Error, new System.Text.RegularExpressions.Regex("different type"));
        Assert.IsTrue(dials.AddDial(TakesSpec.Boolean("x", true), true, TakesSpec.ToBool).Value);
        Assert.AreEqual(30, TakesSpec.Number("y", 30, 0, 20).Max);
    }

    [Test]
    public void A_color_keeps_its_alpha_and_its_exact_original()
    {
        var original = new Color(0.123f, 2, 0.5f, 0.25f);
        var tint = dials.AddDial(TakesSpec.Color("tint", original), original, TakesSpec.ToColor);
        BootWith(TakesJson.ParseObject("{\"version\":1,\"id\":\"r1\",\"parts\":[{\"id\":\"p\",\"name\":\"P\",\"dials\":[\"tint\"]}],\"takes\":[{\"id\":\"a\",\"name\":\"A\",\"set\":{\"tint\":\"#FF8000\"}}]}"));
        takes.SwitchTo("a");
        Tick();
        Assert.AreEqual(new Color(1, 128 / 255f, 0, 0.25f), tint.Value);
        takes.SwitchTo("original");
        Tick();
        Assert.IsTrue(tint.Value.Equals(original));
    }

    // ---------- Cost

    [Test]
    public void An_idle_frame_allocates_nothing()
    {
        CaseDials();
        var mover = NewMover();
        dials.Bind(v => TakesSpec.Number("bound", v, 0, 20), "bound", () => mover.speed, v => mover.speed = v, TakesSpec.ToFloat);
        BootWith(CaseRound("plain"));
        takes.SwitchTo("heavy");
        for (var i = 0; i < 100; i++) { Tick(); Thread.Sleep(5); }
        TestDelegate frames = () => { for (var i = 0; i < 100; i++) Tick(); };
        frames();
        Assert.That(frames, Is.Not.AllocatingGCMemory());
    }

    [Test]
    public void The_panel_asks_the_game_to_pause_and_stops_the_clock()
    {
        CaseDials();
        var calls = new List<bool>();
        dials.SetPause(calls.Add);
        BootWith(CaseRound("plain"));
        Assert.IsFalse(Takes.Busy);
        takes.Captured = true;
        Assert.IsTrue(Takes.Busy);
        var before = takes.SecondsOn("original");
        Tick(1);
        Assert.AreEqual(before, takes.SecondsOn("original"));
        takes.Captured = false;
        Assert.IsFalse(Takes.Busy);
        CollectionAssert.AreEqual(new[] { true, false }, calls);
    }
}
