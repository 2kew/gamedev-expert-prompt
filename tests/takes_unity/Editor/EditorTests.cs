using System;
using System.Collections;
using System.IO;
using System.Linq;
using System.Text;
using NUnit.Framework;
using UnityEditor;
using UnityEditor.Build.Player;
using UnityEngine;
using UnityEngine.TestTools;
using Json = System.Collections.Generic.Dictionary<string, object>;

// What only an Editor can show: script reloads, play mode without a domain reload, and what a release build contains.
public class EditorTests
{
    static string Box { get { return Path.Combine(Application.dataPath, "..", ".takes"); } }
    static string At(string name) { return Path.Combine(Box, name); }
    const string Round = "{\"version\":1,\"id\":\"r1\",\"parts\":[{\"id\":\"freeze\",\"name\":\"Freeze\",\"dials\":[\"demo_hitstop_ms\"]},{\"id\":\"speed\",\"name\":\"Speed\",\"dials\":[\"demo_speed\"]}]," +
        "\"takes\":[{\"id\":\"heavy\",\"name\":\"Heavy\",\"set\":{\"demo_hitstop_ms\":130,\"demo_speed\":9}},{\"id\":\"quick\",\"name\":\"Quick\",\"set\":{\"demo_hitstop_ms\":20}}]}";

    static object Demo(string field) { return Type.GetType("TakesDemo, Assembly-CSharp", true).GetProperty(field).GetValue(null); }

    static IEnumerator Until(Func<bool> done, string what)
    {
        for (var end = EditorApplication.timeSinceStartup + 10; !done(); )
        {
            if (EditorApplication.timeSinceStartup > end) Assert.Fail("Timed out waiting until " + what);
            yield return null;
        }
    }
    static void Begin()
    {
        if (Directory.Exists(Box)) Directory.Delete(Box, true);
        Directory.CreateDirectory(Box);
        File.WriteAllText(At("round.json"), Round);
        new GameObject("demo", Type.GetType("TakesDemo, Assembly-CSharp", true));
    }
    [TearDown] public void TearDown() { EditorSettings.enterPlayModeOptionsEnabled = false; }

    [UnityTest]
    public IEnumerator A_script_reload_during_play_keeps_the_place()
    {
        Begin();
        yield return new EnterPlayMode();
        yield return Until(() => TakesDriver.Runtime != null && TakesDriver.Runtime.Round != null, "the round lands");
        TakesDriver.Runtime.SwitchTo("heavy");
        TakesDriver.Runtime.ToggleKeep("freeze");
        TakesDriver.Runtime.Less("freeze");
        TakesDriver.Runtime.SwitchTo("quick");
        yield return Until(() => (float)Demo("Hitstop") == 91, "the values apply");

        EditorUtility.RequestScriptReload();
        yield return new WaitForDomainReload();
        Assert.IsTrue(EditorApplication.isPlaying);
        yield return Until(() => TakesDriver.Runtime != null && TakesDriver.Runtime.Round != null, "the round is back");
        yield return null;
        Assert.AreEqual("quick", TakesDriver.Runtime.Current.Id);
        Assert.AreEqual(0.7, TakesDriver.Runtime.Amount("freeze"));
        Assert.AreEqual(91f, Demo("Hitstop"));
        Assert.AreEqual(1, Resources.FindObjectsOfTypeAll<TakesDriver>().Length);
        TakesDriver.Runtime.SwitchTo("heavy");
        yield return Until(() => (float)Demo("Speed") == 9, "a binding works after the reload");
        TakesDriver.Runtime.SwitchTo("original");
        yield return Until(() => (float)Demo("Speed") == 5, "its original was not lost");
        yield return new ExitPlayMode();
        Assert.AreEqual(0, TakesJson.ParseObject(File.ReadAllText(At("live.json")))["at"]);
        Assert.AreEqual(0, Resources.FindObjectsOfTypeAll<TakesDriver>().Length);
    }

    [UnityTest]
    public IEnumerator Play_mode_works_twice_without_a_domain_reload()
    {
        EditorSettings.enterPlayModeOptionsEnabled = true;
        EditorSettings.enterPlayModeOptions = EnterPlayModeOptions.DisableDomainReload;
        Begin();
        for (var run = 0; run < 2; run++)
        {
            yield return new EnterPlayMode(false);
            yield return Until(() => TakesDriver.Runtime != null && TakesDriver.Runtime.Round != null, "the round lands in run " + run);
            if (run == 1) Assert.AreEqual("heavy", TakesDriver.Runtime.Current.Id, "the place is restored");
            Assert.AreEqual(1, TakesRegistry.Shared.Find("demo_speed").Targets.Count);
            TakesDriver.Runtime.SwitchTo("heavy");
            yield return Until(() => (float)Demo("Hitstop") == 130 && (float)Demo("Speed") == 9, "the take applies in run " + run);
            yield return new ExitPlayMode();
            Assert.AreEqual(0f, Demo("Hitstop"), "a static dial is original again in edit mode");
            Assert.IsNull(TakesDriver.Runtime);
        }
    }

    // Both kinds compile the same game code. Only the development build may contain the runtime.
    [TestCase(ScriptCompilationOptions.None, false)]
    [TestCase(ScriptCompilationOptions.DevelopmentBuild, true)]
    public void A_player_compiles(ScriptCompilationOptions options, bool live)
    {
        var folder = Path.Combine("Temp", "takes-player-" + live);
        var result = PlayerBuildInterface.CompilePlayerScripts(new ScriptCompilationSettings {
            target = BuildTarget.StandaloneWindows64, group = BuildTargetGroup.Standalone, options = options }, folder);
        CollectionAssert.Contains(result.assemblies, "Takes.dll");
        CollectionAssert.Contains(result.assemblies, "Assembly-CSharp.dll");
        var runtime = File.ReadAllBytes(Path.Combine(folder, "Takes.dll"));
        var game = File.ReadAllBytes(Path.Combine(folder, "Assembly-CSharp.dll"));
        Assert.AreEqual(live, Has(runtime, Encoding.Unicode.GetBytes("replies.jsonl")), "file access");
        Assert.AreEqual(live, Has(runtime, Encoding.ASCII.GetBytes("TakesDriver")), "the driver");
        Assert.AreEqual(live, Has(game, Encoding.Unicode.GetBytes("demo_speed")), "the Bind call in the game");
        Assert.IsTrue(Has(game, Encoding.Unicode.GetBytes("demo_hitstop_ms")), "the Dial in the game");
    }
    static bool Has(byte[] all, byte[] part)
    {
        for (var i = 0; i + part.Length <= all.Length; i++)
        {
            var n = 0;
            while (n < part.Length && all[i + n] == part[n]) n++;
            if (n == part.Length) return true;
        }
        return false;
    }
}
