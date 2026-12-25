using System;
using System.Collections;
using System.IO;
using System.Linq;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using Json = System.Collections.Generic.Dictionary<string, object>;

// Nothing in these tests touches this class, exactly like a sword nobody has swung yet.
static class NeverTouched { static readonly Dial<float> Hitstop = Takes.Dial("never_touched_ms", 0f, 0f, 250f); }

public sealed class Binder : MonoBehaviour
{
    public float speed = 5;
    public static int Restarts;
    void OnEnable()
    {
        Takes.Bind("play_speed", () => speed, v => speed = v, 0f, 20f);
        Takes.Moment(() => Restarts++);
    }
}

// The runtime that starts by itself, in the real project folder.
public class PlayTests
{
    static string LiveFile { get { return Path.Combine(Application.dataPath, "..", ".takes", "live.json"); } }
    static Json Live()
    {
        try { return TakesJson.ParseObject(File.ReadAllText(LiveFile)); }
        catch (IOException) { return null; }
    }
    static IEnumerator Until(Func<bool> done, string what)
    {
        for (var end = Time.realtimeSinceStartup + 6; !done(); )
        {
            if (Time.realtimeSinceStartup > end) Assert.Fail("Timed out waiting until " + what);
            yield return null;
        }
    }
    static bool Lists(string dial) { var live = Live(); return live != null && ((Json)live["dials"]).ContainsKey(dial); }

    [UnityTest]
    public IEnumerator It_starts_alone_and_lists_dials_nobody_used_yet()
    {
        yield return Until(() => Lists("never_touched_ms"), "the dial is listed");
        Assert.AreEqual("unity", Live()["engine"]);
        Assert.Less(Math.Abs(DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() - (double)Live()["at"]), 6000);
        Assert.AreEqual(1, UnityEngine.Object.FindObjectsByType<TakesDriver>(FindObjectsSortMode.None).Length);
    }

    [UnityTest]
    public IEnumerator It_beats_while_time_stands_still()
    {
        yield return Until(() => Live() != null, "live.json exists");
        Time.timeScale = 0;
        try
        {
            var at = (double)Live()["at"];
            var start = Time.realtimeSinceStartup;
            yield return Until(() => { var live = Live(); return live != null && (double)live["at"] > at; }, "it beats");
            Assert.Less(Time.realtimeSinceStartup - start, 2.2f);
        }
        finally { Time.timeScale = 1; }
    }

    [UnityTest]
    public IEnumerator Scene_loads_bind_again_and_a_destroyed_driver_returns()
    {
        var first = new GameObject("binder").AddComponent<Binder>();
        yield return Until(() => Lists("play_speed") && (bool)Live()["moment"], "the binding is listed");
        var takes = TakesDriver.Runtime;
        Assert.IsTrue(takes.HasMoment);
        Binder.Restarts = 0;
        takes.Replay();
        yield return null;
        yield return null;
        Assert.AreEqual(1, Binder.Restarts);

        var old = SceneManager.GetActiveScene();
        var next = SceneManager.CreateScene("next " + Guid.NewGuid());
        SceneManager.SetActiveScene(next);
        UnityEngine.Object.Destroy(first.gameObject);
        yield return new WaitForSecondsRealtime(0.6f);
        Assert.IsFalse(takes.HasMoment);
        Assert.AreEqual(0, TakesRegistry.Shared.Find("play_speed").Targets.Count);
        Assert.IsTrue(Lists("play_speed"), "a dial stays listed between two objects");
        var second = new GameObject("binder").AddComponent<Binder>();
        Assert.AreEqual(1, TakesRegistry.Shared.Find("play_speed").Targets.Count);
        UnityEngine.Object.Destroy(second.gameObject);

        UnityEngine.Object.Destroy(UnityEngine.Object.FindAnyObjectByType<TakesDriver>().gameObject);
        yield return null;
        Assert.IsNull(TakesDriver.Runtime);
        Assert.AreEqual(0, Live()["at"]);
        SceneManager.LoadScene(0);
        yield return Until(() => TakesDriver.Runtime != null, "Takes returns with the next scene");
    }
}
