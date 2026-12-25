// Takes: playable options inside a running game. skills/takes/PROTOCOL.md is the contract.
// Everything here is live in the Editor and in development builds. In a release build a dial is its original
// value and the other calls are not compiled into the game at all.
#if UNITY_EDITOR || DEVELOPMENT_BUILD
#define TAKES
#endif
using System;
using System.Diagnostics;
using UnityEngine;

/// <summary>One live value the game reads.</summary>
public sealed class Dial<T>
{
    internal T current;
    internal Dial(T original) { current = original; }
    public T Value { get { return current; } }
}

/// <summary>Where the overlay sits.</summary>
public enum TakesCorner { TopRight, TopLeft, BottomRight, BottomLeft }

public static class Takes
{
    const float Low = float.NegativeInfinity, High = float.PositiveInfinity;

    /// <summary>A new number. The original must leave the game exactly as it was, such as 0 for an effect that did not exist.</summary>
    public static Dial<float> Dial(string name, float original, float min = Low, float max = High)
    {
#if TAKES
        return TakesRegistry.Shared.AddDial(TakesSpec.Number(name, original, min, max), original, TakesSpec.ToFloat);
#else
        return new Dial<float>(original);
#endif
    }

    public static Dial<bool> Dial(string name, bool original)
    {
#if TAKES
        return TakesRegistry.Shared.AddDial(TakesSpec.Boolean(name, original), original, TakesSpec.ToBool);
#else
        return new Dial<bool>(original);
#endif
    }

    /// <summary>One of a few strings. The original is added to the choices if it is missing.</summary>
    public static Dial<string> Dial(string name, string original, params string[] choices)
    {
#if TAKES
        return TakesRegistry.Shared.AddDial(TakesSpec.Choice(name, original, choices), original, TakesSpec.ToText);
#else
        return new Dial<string>(original);
#endif
    }

    public static Dial<Color> Dial(string name, Color original)
    {
#if TAKES
        return TakesRegistry.Shared.AddDial(TakesSpec.Color(name, original), original, TakesSpec.ToColor);
#else
        return new Dial<Color>(original);
#endif
    }

    /// <summary>
    /// A value the game already has. The original is read now. Call it from OnEnable, so it also runs again after a
    /// scene load or a script reload. Several objects may bind the same name, and each one gets its own original back.
    /// </summary>
    [Conditional("UNITY_EDITOR"), Conditional("DEVELOPMENT_BUILD")]
    public static void Bind(string name, Func<float> get, Action<float> set, float min = Low, float max = High)
    {
#if TAKES
        if (TakesDriver.Wanted) TakesRegistry.Shared.Bind(v => TakesSpec.Number(name, v, min, max), name, get, set, TakesSpec.ToFloat);
#endif
    }

    [Conditional("UNITY_EDITOR"), Conditional("DEVELOPMENT_BUILD")]
    public static void Bind(string name, Func<bool> get, Action<bool> set)
    {
#if TAKES
        if (TakesDriver.Wanted) TakesRegistry.Shared.Bind(v => TakesSpec.Boolean(name, v), name, get, set, TakesSpec.ToBool);
#endif
    }

    [Conditional("UNITY_EDITOR"), Conditional("DEVELOPMENT_BUILD")]
    public static void Bind(string name, Func<string> get, Action<string> set, params string[] choices)
    {
#if TAKES
        if (TakesDriver.Wanted) TakesRegistry.Shared.Bind(v => TakesSpec.Choice(name, v, choices), name, get, set, TakesSpec.ToText);
#endif
    }

    [Conditional("UNITY_EDITOR"), Conditional("DEVELOPMENT_BUILD")]
    public static void Bind(string name, Func<Color> get, Action<Color> set)
    {
#if TAKES
        if (TakesDriver.Wanted) TakesRegistry.Shared.Bind(v => TakesSpec.Color(name, v), name, get, set, TakesSpec.ToColor);
#endif
    }

    /// <summary>Optional. Puts the player back in the situation being judged, the same way every time.</summary>
    [Conditional("UNITY_EDITOR"), Conditional("DEVELOPMENT_BUILD")]
    public static void Moment(Action restart)
    {
#if TAKES
        if (TakesDriver.Wanted) TakesRegistry.Shared.SetMoment(restart);
#endif
    }

    /// <summary>True while the Takes panel has the keyboard. Games that poll Input can write: if (Takes.Busy) return;</summary>
    public static bool Busy
    {
#if TAKES
        get { return TakesRuntime.Busy; }
#else
        get { return false; }
#endif
    }

    /// <summary>Optional. Called with true while the Takes panel has the keyboard, and with false afterwards.</summary>
    [Conditional("UNITY_EDITOR"), Conditional("DEVELOPMENT_BUILD")]
    public static void Pause(Action<bool> hook)
    {
#if TAKES
        if (TakesDriver.Wanted) TakesRegistry.Shared.SetPause(hook);
#endif
    }

    /// <summary>
    /// Optional. Moves the overlay, changes its keys or turns it off. Call it from OnEnable, because a script reload forgets it. A KeyCode names a place on a US keyboard. The pad
    /// modifier is one of JoystickButton0 to 9, and 6 is View. Hold it and press the d-pad.
    /// </summary>
    [Conditional("UNITY_EDITOR"), Conditional("DEVELOPMENT_BUILD")]
    public static void Setup(TakesCorner corner = TakesCorner.TopRight, KeyCode next = KeyCode.RightBracket, KeyCode previous = KeyCode.LeftBracket,
        KeyCode panel = KeyCode.Backslash, KeyCode replay = KeyCode.Backspace, KeyCode padModifier = KeyCode.JoystickButton6, bool overlay = true)
    {
#if TAKES
        TakesOptions.Shared.Set(corner, next, previous, panel, replay, padModifier, overlay);
#endif
    }
}
