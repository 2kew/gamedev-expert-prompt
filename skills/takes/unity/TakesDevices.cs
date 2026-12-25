#if UNITY_EDITOR || DEVELOPMENT_BUILD
#if TAKES_INPUT_SYSTEM && ENABLE_INPUT_SYSTEM
#define TAKES_NEW
#elif ENABLE_LEGACY_INPUT_MANAGER
#define TAKES_OLD
#if UNITY_EDITOR_WIN || (UNITY_STANDALONE_WIN && !UNITY_EDITOR)
#define TAKES_XINPUT
#endif
#endif
using System;
using System.Collections.Generic;
using System.Text;
using UnityEngine;
#if TAKES_NEW
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.Controls;
using UnityEngine.InputSystem.LowLevel;
#endif
#if TAKES_XINPUT
using System.Runtime.InteropServices;
#endif
#if TAKES_UGUI
using UnityEngine.EventSystems;
#endif
#if TAKES_UITK
using UnityEngine.UIElements;
#endif

/// <summary>
/// Reads the devices. The Input System is used when the project has it on, otherwise the old Input Manager. The old one
/// cannot read a d-pad without project settings, so there a pad works on Windows only, through XInput.
/// </summary>
internal sealed class TakesDevices : TakesKeys
{
    [Flags] enum Pad { None = 0, Up = 1, Down = 2, Left = 4, Right = 8, A = 16, B = 32, Modifier = 64 }
    Pad pads;

    /// <summary>Captured means that the panel has the keyboard.</summary>
    public void Read(bool focused, bool captured)
    {
#if TAKES_NEW
        // In this mode input is only read in FixedUpdate, which never runs while a pause hook holds the time scale at 0.
        if (captured && Time.timeScale == 0 && InputSystem.settings.updateMode == InputSettings.UpdateMode.ProcessEventsInFixedUpdate) InputSystem.Update();
#endif
        Text = "";
        Active = Fresh = Pressed = Released = Holding = false;
        Scroll = 0;
        X = Y = -1;
        Devices(focused);
        // A locked cursor points at nothing. With the panel open Takes has freed it, and a game that locks it on every click comes too late.
        if (!captured && UnityEngine.Cursor.lockState == CursorLockMode.Locked && !Touch) { X = Y = -1; Pressed = Released = Holding = false; Scroll = 0; }
        if (focused && Touched()) Active = true;
        var now = focused ? Pads() : Pad.None;
        var hit = now & ~pads;
        pads = now;
        PadModifier = (now & Pad.Modifier) != 0;
        PadUp = (hit & Pad.Up) != 0;
        PadDown = (hit & Pad.Down) != 0;
        PadLeft = (hit & Pad.Left) != 0;
        PadRight = (hit & Pad.Right) != 0;
        PadA = (hit & Pad.A) != 0;
        PadB = (hit & Pad.B) != 0;
        PadHeld = (now & ~Pad.Modifier) != 0;
    }

    static bool Modifies(KeyCode key) { return key >= KeyCode.RightShift && key <= KeyCode.AltGr; }
    // Delete and the arrow keys of a Mac arrive as characters too.
    static bool Printable(char c) { return c >= ' ' && c != '\x7f' && (c < '\xF700' || c > '\xF8FF'); }

#if TAKES_NEW
    const int Codes = 700;
    readonly bool[] now = new bool[Codes], before = new bool[Codes];
    readonly Key[] places = new Key[Codes];
    readonly List<int> used = new List<int>();
    readonly StringBuilder typed = new StringBuilder();
    Keyboard keyboard;
    bool mouseWas, touchWas, writing;

    public TakesDevices()
    {
        // KeyCode and Key name most places the same.
        foreach (KeyCode code in Enum.GetValues(typeof(KeyCode)))
        {
            if (code == KeyCode.None || code >= KeyCode.Mouse0 && code < KeyCode.Mouse0 + 200 || (int)code >= Codes || used.Contains((int)code)) continue;
            var name = code.ToString();
            name = name == "Return" ? "Enter" : name == "Numlock" ? "NumLock" : name.Replace("Alpha", "Digit").Replace("Keypad", "Numpad").Replace("Control", "Ctrl");
            Key key;
            if (!Enum.TryParse(name, true, out key) || key == Key.None) continue;
            places[(int)code] = key;
            used.Add((int)code);
        }
    }

    public override bool Down(KeyCode key) { return (int)key < Codes && now[(int)key] && !before[(int)key]; }
    public override bool Held(KeyCode key) { return (int)key < Codes && now[(int)key]; }
    public override KeyCode Latest()
    {
        foreach (var code in used) if (now[code] && !before[code] && !Modifies((KeyCode)code)) return (KeyCode)code;
        return KeyCode.None;
    }
    public override string Printed(KeyCode key)
    {
        return keyboard == null || (int)key >= Codes || places[(int)key] == Key.None ? null : keyboard[places[(int)key]].displayName;
    }

    void Typed(char c) { if (Printable(c)) typed.Append(c); }
    void Composed(IMECompositionString text) { Composing = text.ToString(); }
    void Follow(Keyboard next)
    {
        if (keyboard == next) return;
        if (keyboard != null) { keyboard.onTextInput -= Typed; keyboard.onIMECompositionChange -= Composed; }
        keyboard = next;
        if (keyboard != null) { keyboard.onTextInput += Typed; keyboard.onIMECompositionChange += Composed; }
        Composing = "";
        writing = false;
    }

    void Devices(bool focused)
    {
        Follow(Keyboard.current);
        if (typed.Length > 0) { if (focused) Text = typed.ToString(); typed.Length = 0; }
        foreach (var code in used)
        {
            before[code] = now[code];
            now[code] = focused && keyboard != null && On(keyboard[places[code]]);
            if (now[code] && !before[code] && !Modifies((KeyCode)code)) Fresh = true;
        }
        var touch = Touchscreen.current;
        var finger = focused && touch != null && On(touch.primaryTouch.press);
        if (finger || touchWas)
        {
            Touch = true;
            Point(touch == null ? Vector2.zero : touch.primaryTouch.position.ReadValue(), finger, touchWas);
            touchWas = finger;
            return;
        }
        var mouse = Mouse.current;
        if (mouse == null || !focused) { mouseWas = false; return; }
        var at = mouse.position.ReadValue();
        var button = On(mouse.leftButton);
        // After a touch the mouse only counts again once it is used.
        if (Touch && !button && mouse.delta.ReadValue() == Vector2.zero) return;
        Touch = false;
        Point(at, button, mouseWas);
        mouseWas = button;
        // Notches are 1 or 120, depending on a project setting.
        var scroll = mouse.scroll.ReadValue().y;
        Scroll = Mathf.Abs(scroll) >= 20 ? scroll / 120 : scroll;
    }
    // A tap may begin and end between two frames. wasPressedThisFrame alone repeats when input runs in FixedUpdate.
    static bool On(ButtonControl button) { return button != null && (button.isPressed || button.wasPressedThisFrame); }
    void Point(Vector2 at, bool down, bool was)
    {
        X = at.x;
        Y = Screen.height - at.y;
        Pressed = down && !was;
        Released = was && !down;
        Holding = down;
    }

    // Any button of any device, held ones too. A stick has buttons for its directions, so drift does not count.
    bool Touched()
    {
        var mouse = Mouse.current;
        if (mouse != null && (mouse.delta.ReadValue() != Vector2.zero || mouse.scroll.ReadValue() != Vector2.zero)) return true;
        var all = InputSystem.devices;
        for (var i = 0; i < all.Count; i++)
        {
            var controls = all[i].allControls;
            for (var c = 0; c < controls.Count; c++)
                if (On(controls[c] as ButtonControl) && controls[c].name != "isTracked") return true; // A tracked controller may lie on a table.
        }
        return false;
    }

    Pad Pads()
    {
        var pad = Gamepad.current;
        if (pad == null) return Pad.None;
        return (On(pad.dpad.up) ? Pad.Up : 0) | (On(pad.dpad.down) ? Pad.Down : 0) | (On(pad.dpad.left) ? Pad.Left : 0) | (On(pad.dpad.right) ? Pad.Right : 0)
            | (On(pad.buttonSouth) ? Pad.A : 0) | (On(pad.buttonEast) ? Pad.B : 0) | (On(Button(pad, TakesOptions.Shared.PadModifier)) ? Pad.Modifier : 0);
    }
    static ButtonControl Button(Gamepad pad, KeyCode code)
    {
        switch (code)
        {
            case KeyCode.JoystickButton0: return pad.buttonSouth;
            case KeyCode.JoystickButton1: return pad.buttonEast;
            case KeyCode.JoystickButton2: return pad.buttonWest;
            case KeyCode.JoystickButton3: return pad.buttonNorth;
            case KeyCode.JoystickButton4: return pad.leftShoulder;
            case KeyCode.JoystickButton5: return pad.rightShoulder;
            case KeyCode.JoystickButton6: return pad.selectButton;
            case KeyCode.JoystickButton7: return pad.startButton;
            case KeyCode.JoystickButton8: return pad.leftStickButton;
            case KeyCode.JoystickButton9: return pad.rightStickButton;
            default: return null;
        }
    }

    /// <summary>Turns the input method on while the note has the keyboard.</summary>
    public void Write(bool on, float x, float y)
    {
        if (keyboard == null) return;
        if (on != writing) { writing = on; keyboard.SetIMEEnabled(on); if (!on) Composing = ""; }
        if (on) keyboard.SetIMECursorPosition(new Vector2(x, y));
    }
    public void Stop() { Follow(null); }

#elif TAKES_OLD
    readonly StringBuilder typed = new StringBuilder();
    IMECompositionMode ime;
    bool writing;

    public override bool Down(KeyCode key) { return Input.GetKeyDown(key); }
    public override bool Held(KeyCode key) { return Input.GetKey(key); }
    public override KeyCode Latest()
    {
        for (var k = KeyCode.Backspace; k < KeyCode.Mouse0; k++) if (!Modifies(k) && Input.GetKeyDown(k)) return k;
        return KeyCode.None;
    }

    void Devices(bool focused)
    {
        if (!focused) { Composing = ""; return; }
        var text = Input.inputString;
        if (text.Length > 0)
        {
            foreach (var c in text) if (Printable(c)) typed.Append(c);
            Text = typed.ToString();
            typed.Length = 0;
        }
        Composing = writing ? Input.compositionString ?? "" : "";
        Fresh = Input.anyKeyDown;
        for (var i = 0; i < 3 && Fresh; i++) if (Input.GetMouseButtonDown(i)) Fresh = false;
        for (var k = KeyCode.RightShift; k <= KeyCode.AltGr && Fresh; k++) if (Input.GetKeyDown(k)) Fresh = false;

        Vector2 at = Input.mousePosition;
        if (Input.touchCount > 0)
        {
            var touch = Input.GetTouch(0);
            Touch = true;
            at = touch.position;
            Pressed = touch.phase == TouchPhase.Began;
            Released = touch.phase == TouchPhase.Ended || touch.phase == TouchPhase.Canceled;
            Holding = !Released;
        }
        else
        {
            Pressed = Input.GetMouseButtonDown(0);
            Released = Input.GetMouseButtonUp(0);
            Holding = Input.GetMouseButton(0);
            Scroll = Input.mouseScrollDelta.y;
            if (Pressed || Scroll != 0) Touch = false;
        }
        X = at.x;
        Y = Screen.height - at.y;
    }

    public void Write(bool on, float x, float y)
    {
        if (on != writing)
        {
            writing = on;
            if (on) { ime = Input.imeCompositionMode; Input.imeCompositionMode = IMECompositionMode.On; }
            else Input.imeCompositionMode = ime;
        }
        if (on) Input.compositionCursorPos = new Vector2(x, y);
    }
    public void Stop() { }

    Vector3 pointer;
    bool noAxes;
    // anyKey covers the mouse and joystick buttons. A locked cursor does not move, but its axes do.
    bool Touched()
    {
        var moved = Input.mousePosition != pointer;
        pointer = Input.mousePosition;
        if (moved || Input.anyKey || Input.touchCount > 0 || Input.mouseScrollDelta != Vector2.zero) return true;
        if (noAxes) return false;
        try { return Input.GetAxisRaw("Mouse X") != 0 || Input.GetAxisRaw("Mouse Y") != 0 || Mathf.Abs(Input.GetAxisRaw("Horizontal")) > 0.3f || Mathf.Abs(Input.GetAxisRaw("Vertical")) > 0.3f; }
        catch (ArgumentException) { noAxes = true; return false; } // The project renamed them.
    }

#if TAKES_XINPUT
    [StructLayout(LayoutKind.Sequential)]
    struct State { public uint Packet; public ushort Buttons; public byte LeftTrigger, RightTrigger; public short LeftX, LeftY, RightX, RightY; }
    [DllImport("xinput9_1_0.dll")] static extern uint XInputGetState(uint index, out State state);
    static readonly ushort[] masks = { 0x1000, 0x2000, 0x4000, 0x8000, 0x100, 0x200, 0x20, 0x10, 0x40, 0x80 };
    static bool Far(short axis) { return axis > 10000 || axis < -10000; } // Beyond the drift of a worn stick
    readonly float[] tryAgain = new float[4];
    bool missing;

    Pad Pads()
    {
        ushort all = 0;
        var time = Time.realtimeSinceStartup;
        for (uint i = 0; i < 4 && !missing; i++)
        {
            if (time < tryAgain[i]) continue;
            try
            {
                State state;
                if (XInputGetState(i, out state) == 0)
                {
                    all |= state.Buttons;
                    if (state.Buttons != 0 || state.LeftTrigger > 60 || state.RightTrigger > 60 || Far(state.LeftX) || Far(state.LeftY) || Far(state.RightX) || Far(state.RightY)) Active = true;
                }
                else tryAgain[i] = time + 2 + i * 0.5f; // Asking an empty slot is slow.
            }
            catch (Exception) { missing = true; }
        }
        var modifier = (int)TakesOptions.Shared.PadModifier - (int)KeyCode.JoystickButton0;
        return (Pad)(all & 15) | ((all & 0x1000) != 0 ? Pad.A : 0) | ((all & 0x2000) != 0 ? Pad.B : 0)
            | (modifier >= 0 && modifier < masks.Length && (all & masks[modifier]) != 0 ? Pad.Modifier : 0);
    }
#else
    Pad Pads() { return Pad.None; }
#endif

#else
    public TakesDevices() { Debug.LogWarning("Takes cannot read any keys. Install the Input System package, or turn on the old Input Manager in Player Settings."); }
    public override bool Down(KeyCode key) { return false; }
    public override bool Held(KeyCode key) { return false; }
    public override KeyCode Latest() { return KeyCode.None; }
    void Devices(bool focused) { }
    bool Touched() { return false; }
    Pad Pads() { return Pad.None; }
    public void Write(bool on, float x, float y) { }
    public void Stop() { }
#endif

    // Only asked when one of the Takes keys goes down.
    public override bool TypingInGame
    {
        get
        {
#if TAKES_UGUI
            var events = EventSystem.current;
            var chosen = events == null ? null : events.currentSelectedGameObject;
            if (chosen != null)
            {
                var field = chosen.GetComponent<UnityEngine.UI.InputField>();
                if (field != null && field.isFocused) return true;
                var other = chosen.GetComponent("TMP_InputField"); // Found by name, because TextMesh Pro may not be there.
                var focused = other == null ? null : other.GetType().GetProperty("isFocused");
                if (other != null && (focused == null || (bool)focused.GetValue(other, null))) return true;
            }
#endif
#if TAKES_UITK
#pragma warning disable CS0618 // Newer editors have a shorter call, which 2022.3 does not know.
            foreach (var document in UnityEngine.Object.FindObjectsByType<UIDocument>(FindObjectsSortMode.None))
#pragma warning restore CS0618
            {
                var root = document.rootVisualElement;
                var at = root == null || root.focusController == null ? null : root.focusController.focusedElement as VisualElement;
                for (; at != null; at = at.parent) if (at.ClassListContains("unity-base-text-field")) return true;
            }
#endif
            return false;
        }
    }
}
#endif
