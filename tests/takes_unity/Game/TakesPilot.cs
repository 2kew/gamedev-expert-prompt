using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using UnityEngine;

// Plays the developer for the end-to-end run, started with -pilot. Reflection, because a game has no access to the
// runtime. Round 1: take the first take, keep a part, ask for less of it and answer "more". Round 2: "use".
public sealed class TakesPilot : MonoBehaviour
{
    const BindingFlags Any = BindingFlags.Static | BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

    [RuntimeInitializeOnLoadMethod]
    static void Begin()
    {
        if (!Environment.GetCommandLineArgs().Contains("-pilot")) return;
        Application.runInBackground = true;
        new GameObject("demo", typeof(TakesDemo), typeof(TakesPilot));
    }

    static object Runtime()
    {
        var driver = Type.GetType("TakesDriver, Takes");
        return driver == null ? null : driver.GetProperty("Runtime", Any).GetValue(null);
    }
    static object Do(string method, params object[] args) { var r = Runtime(); return r.GetType().GetMethod(method, Any).Invoke(r, args); }
    static object Get(object from, string name) { return from == null ? null : (from.GetType().GetProperty(name, Any)?.GetValue(from) ?? from.GetType().GetField(name, Any)?.GetValue(from)); }
    static string Round() { return Get(Get(Runtime(), "Round"), "Id") as string; }

    IEnumerator Start()
    {
        Debug.Log("PILOT original " + TakesDemo.Report);
        if (Runtime() == null) { yield return new WaitForSecondsRealtime(3); Debug.Log("PILOT off " + TakesDemo.Report); Application.Quit(); yield break; }
        while (Round() == null) yield return null;
        var first = Round();
        yield return new WaitForSecondsRealtime(0.5f);
        Debug.Log("PILOT landed " + first + " " + TakesDemo.Report);
        Do("Next");
        yield return null; yield return null;
        Debug.Log("PILOT switched " + TakesDemo.Report);
        Do("ToggleKeep", "freeze");
        Do("Less", "freeze");
        yield return new WaitForSecondsRealtime(1.2f);
        Debug.Log("PILOT less " + TakesDemo.Report);
        Do("Answer", "more", "less shake but I love the freeze");
        while (Round() == first) yield return null;
        yield return new WaitForSecondsRealtime(0.3f);
        Debug.Log("PILOT second " + Round() + " " + TakesDemo.Report);
        Do("Next");
        yield return new WaitForSecondsRealtime(0.5f);
        Debug.Log("PILOT chose " + TakesDemo.Report);
        Do("Answer", "use", "");
        yield return new WaitForSecondsRealtime(0.5f);
#if UNITY_EDITOR
        UnityEditor.EditorApplication.Exit(0);
#else
        Application.Quit();
#endif
    }
}
