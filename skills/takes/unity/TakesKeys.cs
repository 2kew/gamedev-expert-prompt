#if UNITY_EDITOR || DEVELOPMENT_BUILD
using UnityEngine;

/// <summary>The four keys, the pad modifier and the corner. The game sets them with Takes.Setup.</summary>
internal sealed class TakesOptions
{
    public static readonly TakesOptions Shared = new TakesOptions();
    public TakesCorner Corner;
    public KeyCode Next, Previous, Panel, Replay, PadModifier;
    public bool Overlay;
    /// <summary>Goes up with every change.</summary>
    public int Version { get; private set; }

    public TakesOptions() { Reset(); }
    public void Reset() { Set(TakesCorner.TopRight, KeyCode.RightBracket, KeyCode.LeftBracket, KeyCode.Backslash, KeyCode.Backspace, KeyCode.JoystickButton6, true); }
    public void Set(TakesCorner corner, KeyCode next, KeyCode previous, KeyCode panel, KeyCode replay, KeyCode padModifier, bool overlay)
    {
        Corner = corner;
        Next = next;
        Previous = previous;
        Panel = panel;
        Replay = replay;
        PadModifier = padModifier;
        Overlay = overlay;
        Version++;
    }
}

/// <summary>
/// What the player did since the last frame, from whichever input system the project uses. A KeyCode here names a place
/// on a US keyboard. Text holds what the layout printed.
/// </summary>
internal abstract class TakesKeys
{
    public string Text = "";
    /// <summary>A key went down in this frame. Without that, Text is a key repeating.</summary>
    public bool Fresh;
    /// <summary>What an input method is still composing, or empty.</summary>
    public string Composing = "";

    /// <summary>They touched, moved or held anything in this frame, also what Takes has no use for.</summary>
    public bool Active;

    public float X, Y; // Pixels from the top left
    public bool Pressed, Released, Holding, Touch;
    public float Scroll; // Steps, up is positive

    public bool PadModifier, PadUp, PadDown, PadLeft, PadRight, PadA, PadB;
    /// <summary>Any pad button other than the modifier is down.</summary>
    public bool PadHeld;

    public abstract bool Down(KeyCode key);
    public abstract bool Held(KeyCode key);
    /// <summary>The key that went down in this frame, or None. Modifiers do not count.</summary>
    public abstract KeyCode Latest();
    /// <summary>What the layout prints on this key, or null when the platform does not say.</summary>
    public virtual string Printed(KeyCode key) { return null; }
    /// <summary>A text field of the game has the keyboard.</summary>
    public virtual bool TypingInGame { get { return false; } }

    public bool Control { get { return Held(KeyCode.LeftControl) || Held(KeyCode.RightControl); } }
    public bool Alt { get { return Held(KeyCode.LeftAlt) || Held(KeyCode.RightAlt) || Held(KeyCode.AltGr); } }
    public bool Command { get { return Held(KeyCode.LeftCommand) || Held(KeyCode.RightCommand) || Held(KeyCode.LeftWindows) || Held(KeyCode.RightWindows); } }
    public bool Shift { get { return Held(KeyCode.LeftShift) || Held(KeyCode.RightShift); } }
    public bool Enter { get { return Down(KeyCode.Return) || Down(KeyCode.KeypadEnter); } }
}
#endif
