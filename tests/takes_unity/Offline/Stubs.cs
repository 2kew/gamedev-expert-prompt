// Just enough of Unity to run RuntimeTests.cs without an Editor or a licence. It proves the rules, the files and the
// numbers. It proves nothing about the engine itself, so it never replaces run.mjs play and run.mjs edit.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using NUnit.Framework;
using NUnit.Framework.Constraints;

namespace UnityEngine
{
    public class Object
    {
        bool dead;
        public static bool operator ==(Object a, Object b) { return ReferenceEquals(a, b) || Dead(a) && Dead(b); }
        public static bool operator !=(Object a, Object b) { return !(a == b); }
        static bool Dead(Object o) { return ReferenceEquals(o, null) || o.dead; }
        public override bool Equals(object o) { return ReferenceEquals(this, o); }
        public override int GetHashCode() { return base.GetHashCode(); }
        public static void Destroy(Object o) { DestroyImmediate(o); }
        public static void DestroyImmediate(Object o)
        {
            o.dead = true;
            if (o is GameObject) foreach (var c in ((GameObject)o).components) c.dead = true;
        }
        public static void DontDestroyOnLoad(Object o) { }
    }
    public class Component : Object { public GameObject gameObject; }
    public class MonoBehaviour : Component { public bool enabled = true, useGUILayout; }
    public class GameObject : Object
    {
        internal readonly List<Component> components = new List<Component>();
        public GameObject(string name, params Type[] types) { foreach (var t in types) Add((Component)Activator.CreateInstance(t)); }
        T Add<T>(T c) where T : Component { c.gameObject = this; components.Add(c); return c; }
        public T AddComponent<T>() where T : Component, new() { return Add(new T()); }
    }
    public class MissingReferenceException : Exception { }
    public class UnassignedReferenceException : Exception { }
    public struct Color : IEquatable<Color>
    {
        public float r, g, b, a;
        public Color(float r, float g, float b, float a = 1) { this.r = r; this.g = g; this.b = b; this.a = a; }
        public static Color white { get { return new Color(1, 1, 1); } }
        public float this[int i] { get { return i == 0 ? r : i == 1 ? g : i == 2 ? b : a; } }
        public bool Equals(Color o) { return r.Equals(o.r) && g.Equals(o.g) && b.Equals(o.b) && a.Equals(o.a); }
    }
    public static class ColorUtility
    {
        public static string ToHtmlStringRGB(Color c) { return string.Concat(new[] { c.r, c.g, c.b }.Select(v => ((int)Math.Round(v * 255)).ToString("X2"))); }
    }
    public static class Mathf
    {
        public static float Clamp01(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }
        public static int RoundToInt(float v) { return (int)Math.Round(v); }
    }
    // The names the overlay uses, with Unity's numbers.
    public enum KeyCode
    {
        None = 0, Backspace = 8, Tab = 9, Return = 13, Escape = 27, Space = 32, Alpha1 = 49, Alpha2, Alpha3, Alpha4, Alpha5, Alpha6,
        LeftBracket = 91, Backslash, RightBracket, A = 97, B, C, D, E, F, G, H, I, J, K, L, M, N, O, P, Q, R, S, T, U, V, W, X, Y, Z, Delete = 127,
        Keypad1 = 257, Keypad2, Keypad3, Keypad4, Keypad5, Keypad6, KeypadEnter = 271, UpArrow = 273, DownArrow, RightArrow, LeftArrow, Home = 278, End,
        F5 = 286, RightShift = 303, LeftShift, RightControl, LeftControl, RightAlt, LeftAlt, RightCommand, LeftCommand, LeftWindows, RightWindows, AltGr,
        JoystickButton6 = 336
    }
    public enum CursorLockMode { None, Locked, Confined }
    public static class Cursor { public static CursorLockMode lockState; public static bool visible = true; }
    public static class Random
    {
        static System.Random random = new System.Random();
        public static void InitState(int seed) { random = new System.Random(seed); }
        public static float value { get { return (float)random.NextDouble(); } }
    }
    public enum LogType { Error, Warning, Log, Exception }
    public static class Debug
    {
        public static void Log(object o) { }
        public static void LogWarning(object o) { TestTools.LogAssert.Got(LogType.Warning, o); }
        public static void LogError(object o) { TestTools.LogAssert.Got(LogType.Error, o); }
        public static void LogException(Exception e) { TestTools.LogAssert.Got(LogType.Exception, e); }
    }
    public static class Application
    {
        public static bool isPlaying = true, isFocused = true, isBatchMode = true;
        public static string dataPath = "Assets", productName = "Offline";
        public delegate void LogCallback(string text, string stack, LogType type);
        public static event LogCallback logMessageReceived;
        internal static void Logged(LogType type, object text) { if (logMessageReceived != null) logMessageReceived(text.ToString(), "", type); }
    }
    public static class Time { public static double realtimeSinceStartupAsDouble; public static float unscaledDeltaTime; }
    public enum RuntimeInitializeLoadType { SubsystemRegistration, BeforeSceneLoad }
    public class RuntimeInitializeOnLoadMethodAttribute : Attribute { public RuntimeInitializeOnLoadMethodAttribute(RuntimeInitializeLoadType t) { } }
    public class DefaultExecutionOrderAttribute : Attribute { public DefaultExecutionOrderAttribute(int order) { } }
    public class DisallowMultipleComponentAttribute : Attribute { }
    public class SerializeFieldAttribute : Attribute { }
    public class HideInInspectorAttribute : Attribute { }
    public class AddComponentMenuAttribute : Attribute { public AddComponentMenuAttribute(string s) { } }
}
namespace UnityEngine.InputSystem
{
    public class InputAction
    {
        public static readonly List<InputAction> All = new List<InputAction>();
        public bool enabled;
        public InputAction(bool on) { enabled = on; All.Add(this); }
        public void Enable() { enabled = true; }
        public void Disable() { enabled = false; }
    }
    public static class InputSystem
    {
        public static int ListEnabledActions(List<InputAction> list)
        {
            var n = 0;
            foreach (var a in InputAction.All) if (a.enabled) { list.Add(a); n++; }
            return n;
        }
    }
}
// Painting and reading devices needs the engine. The overlay behind them is tested with TakesFakeKeys.
internal sealed class TakesScreen
{
    public bool Active { get { return true; } }
    public string Draft { get; set; }
    public TakesScreen(TakesRuntime takes, UnityEngine.GameObject host) { }
    public void Frame(bool focused) { }
    public void Paint() { }
    public void Stop() { }
}
namespace UnityEngine.SceneManagement
{
    public struct Scene { }
    public enum LoadSceneMode { Single }
    public static class SceneManager { public static event Action<Scene, LoadSceneMode> sceneLoaded { add { } remove { } } }
}
namespace UnityEngine.TestTools
{
    // Like Unity, an unexpected error fails the test and an unexpected warning does not. A missing expected line fails it.
    public static class LogAssert
    {
        static readonly List<KeyValuePair<LogType, Regex>> expected = new List<KeyValuePair<LogType, Regex>>();
        static readonly List<string> bad = new List<string>();
        public static bool ignoreFailingMessages;
        public static void Expect(LogType type, Regex text) { lock (bad) expected.Add(new KeyValuePair<LogType, Regex>(type, text)); }
        public static void NoUnexpectedReceived() { lock (bad) Assert.IsEmpty(bad); }
        internal static void Got(LogType type, object message)
        {
            Application.Logged(type, message);
            lock (bad)
            {
                var at = expected.FindIndex(e => e.Key == type && e.Value.IsMatch(message.ToString()));
                if (at >= 0) expected.RemoveAt(at);
                else if (type != LogType.Warning) bad.Add(type + ": " + message);
            }
        }
        internal static void Begin() { lock (bad) { expected.Clear(); bad.Clear(); ignoreFailingMessages = false; } }
        internal static void End()
        {
            lock (bad)
            {
                if (!ignoreFailingMessages) Assert.IsEmpty(bad);
                Assert.IsEmpty(expected.Select(e => "expected " + e.Value));
            }
        }
    }
}
namespace UnityEngine.TestTools.Constraints
{
    public class Is : NUnit.Framework.Is { }
    public static class AllocationExtensions
    {
        public static AllocationConstraint AllocatingGCMemory(this ConstraintExpression chain) { var c = new AllocationConstraint(); chain.Append(c); return c; }
    }
    public class AllocationConstraint : Constraint
    {
        static readonly MethodInfo counter = typeof(GC).GetMethod("GetAllocatedBytesForCurrentThread");
        public override string Description { get { return "allocates GC memory"; } }
        public override ConstraintResult ApplyTo(object actual)
        {
            if (counter == null) Assert.Ignore("this runtime cannot count allocations");
            var bytes = (Func<long>)Delegate.CreateDelegate(typeof(Func<long>), counter);
            var before = bytes();
            GC.KeepAlive(new byte[5000]);
            if (bytes() - before < 5000) Assert.Ignore("this runtime does not count allocations");
            var run = (TestDelegate)actual;
            before = bytes();
            run();
            var used = bytes() - before;
            return new ConstraintResult(this, used + " bytes", used > 0);
        }
    }
}

static class OfflineRunner
{
    static int Main(string[] args)
    {
        if (args[0] == "pilot") { Pilot.Play(args[1]); return 0; }
        if (args[0] == "photos") { Photos.Take(args[1], args[2]); return 0; }
        int passed = 0, failed = 0, skipped = 0, seen = 0;
        int shard = int.Parse(args[0]), shards = int.Parse(args[1]);
        const BindingFlags all = BindingFlags.Static | BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        foreach (var method in new[] { typeof(RuntimeTests), typeof(OverlayTests) }.SelectMany(t => t.GetMethods(all)))
        {
            var runs = method.GetCustomAttributes<TestCaseAttribute>().Select(a => a.Arguments).ToList();
            foreach (var source in method.GetCustomAttributes<TestCaseSourceAttribute>())
                runs.AddRange(((IEnumerable<string>)method.DeclaringType.GetProperty(source.SourceName, all).GetValue(null)).Select(v => new object[] { v }));
            if (method.GetCustomAttribute<TestAttribute>() != null) runs.Add(null);
            foreach (var run in runs)
            {
                var name = method.Name + (run == null ? "" : "(" + string.Join(", ", run) + ")");
                if (args.Length > 2 && !name.Contains(args[2]) || seen++ % shards != shard) continue;
                var clock = System.Diagnostics.Stopwatch.StartNew();
                var fixture = Activator.CreateInstance(method.DeclaringType);
                Action<string> hook = n => { var m = method.DeclaringType.GetMethod(n); if (m != null) m.Invoke(fixture, null); };
                Exception error = null;
                UnityEngine.TestTools.LogAssert.Begin();
                hook("SetUp");
                try { method.Invoke(fixture, run); }
                catch (TargetInvocationException e) { error = e.InnerException; }
                try { hook("TearDown"); UnityEngine.TestTools.LogAssert.End(); }
                catch (Exception e) { error = error ?? e; }
                if (clock.ElapsedMilliseconds > 4000) Console.WriteLine("SLOW " + name + " took " + clock.ElapsedMilliseconds + " ms");
                if (error == null) passed++;
                else if (error is IgnoreException) { skipped++; Console.WriteLine("SKIPPED " + name + ": " + error.Message); }
                else { failed++; Console.WriteLine("FAILED " + name + "\n" + error); }
            }
        }
        Console.WriteLine("TOTAL " + passed + " " + failed + " " + skipped);
        return failed == 0 ? 0 : 1;
    }
}
