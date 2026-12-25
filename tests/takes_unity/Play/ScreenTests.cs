using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using NUnit.Framework;
using UnityEngine;
using UnityEngine.TestTools;
#if TAKES_INPUT_SYSTEM && ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
#endif

/// <summary>What needs a real engine: painting, real input devices, the game's own EventSystem, and pictures to look at.</summary>
public class ScreenTests
{
    static string Folder { get { return Path.Combine(Application.dataPath, "..", ".takes"); } }
    static int rounds;
    static TakesRuntime Game { get { return TakesDriver.Runtime; } }
    static TakesOverlay View { get { return UnityEngine.Object.FindAnyObjectByType<TakesDriver>().View.Overlay; } }

    static IEnumerator Fresh()
    {
        foreach (var driver in UnityEngine.Object.FindObjectsByType<TakesDriver>(FindObjectsSortMode.None)) UnityEngine.Object.DestroyImmediate(driver.gameObject);
        if (Directory.Exists(Folder)) Directory.Delete(Folder, true);
        TakesOptions.Shared.Reset();
        TakesStage.AddDials(TakesRegistry.Shared);
        TakesRegistry.Shared.SetMoment(() => { });
        new GameObject("Takes (development only)", typeof(TakesDriver));
        yield return Until(() => File.Exists(Path.Combine(Folder, "live.json")));
    }
    static IEnumerator Round(string ask = "hits feel weak", params string[] takes)
    {
        var id = "s" + ++rounds;
        File.WriteAllText(Path.Combine(Folder, "round.json"), TakesStage.RoundJson(id, ask, takes));
        yield return Until(() => Game.Round != null && Game.Round.Id == id || Game.RefusedRound == id);
        yield return null;
    }
    static IEnumerator Until(Func<bool> done)
    {
        for (var end = Time.realtimeSinceStartup + 8; !done();)
        {
            if (Time.realtimeSinceStartup > end) Assert.Fail("Nothing happened in 8 seconds.");
            yield return null;
        }
    }

    [UnityTest] public IEnumerator The_real_font_measures_like_the_design()
    {
        yield return Fresh();
        if (Application.isBatchMode) Assert.Ignore("Batch mode draws no GUI. Run: run.mjs photos");
        yield return new WaitForEndOfFrame();
        yield return new WaitForEndOfFrame();
        Assert.Greater(View.Picture.Items.Count, 5);
        foreach (var item in View.Picture.Items) if (item.Shape == TakesShape.Text) Assert.Greater(item.W, 0, item.Words);
    }

#if TAKES_INPUT_SYSTEM && ENABLE_INPUT_SYSTEM
    [UnityTest] public IEnumerator Real_devices_drive_it_and_the_game_hears_nothing()
    {
        yield return Fresh();
        yield return Round();
        var devices = new Devices();
        var keys = devices.Keys;
        var pad = devices.Pad;
        var heard = 0;
        var jump = new InputAction("jump", InputActionType.Button, "<Keyboard>/space");
        var off = new InputAction("off", InputActionType.Button, "<Keyboard>/k");
        jump.performed += _ => heard++;
        jump.Enable();
        Cursor.visible = false;
        try
        {
            yield return Tap(keys, Key.RightBracket);
            Assert.AreEqual("heavy", Game.Current.Id);
            yield return Tap(keys, Key.Space);
            Assert.AreEqual(1, heard);
            yield return Tap(keys, Key.Backslash);
            Assert.IsTrue(Takes.Busy);
            Assert.IsFalse(jump.enabled);
            Assert.IsTrue(Cursor.visible);
            yield return Tap(keys, Key.Space);
            Assert.AreEqual(1, heard);
            Assert.AreEqual(1, Game.KeptCount);
            yield return Tap(keys, Key.Enter);
            InputSystem.QueueTextEvent(keys, 'h');
            InputSystem.QueueStateEvent(keys, new KeyboardState(Key.H));
            yield return null;
            InputSystem.QueueStateEvent(keys, new KeyboardState());
            yield return null;
            yield return Tap(keys, Key.Enter);
            Assert.AreEqual("h", Game.Sent.Note);
            Assert.IsFalse(Takes.Busy);
            Assert.IsTrue(jump.enabled);
            Assert.IsFalse(off.enabled);
            Assert.IsFalse(Cursor.visible);
            Assert.AreEqual(1, heard);

            // Play time stops 20 seconds after the last input, so a held stick counts and its drift does not.
            var view = UnityEngine.Object.FindObjectsByType<TakesDriver>(FindObjectsSortMode.None)[0].View;
            foreach (var push in new[] { 0f, 0.1f, 0.9f })
            {
                InputSystem.QueueStateEvent(pad, new GamepadState { leftStick = new Vector2(0, push) });
                for (var i = 0; i < 3; i++) yield return null;
                Assert.AreEqual(push > 0.5f, view.Active, "stick at " + push);
            }
            InputSystem.QueueStateEvent(pad, new GamepadState());
            yield return null;

            InputSystem.QueueStateEvent(pad, new GamepadState().WithButton(GamepadButton.Select));
            yield return null;
            yield return null;
            Assert.IsTrue(Takes.Busy);
            InputSystem.QueueStateEvent(pad, new GamepadState().WithButton(GamepadButton.Select).WithButton(GamepadButton.DpadRight));
            yield return null;
            yield return null;
            Assert.AreEqual("quick", Game.Current.Id);
        }
        finally
        {
            Cursor.visible = true;
            jump.Dispose();
            off.Dispose();
            devices.Dispose();
        }
    }

    sealed class Devices : IDisposable
    {
        public readonly Keyboard Keys = InputSystem.AddDevice<Keyboard>();
        public readonly Gamepad Pad = InputSystem.AddDevice<Gamepad>();
        public readonly Mouse Mouse = InputSystem.AddDevice<Mouse>();
        readonly InputSettings.BackgroundBehavior background = InputSystem.settings.backgroundBehavior;
        readonly InputSettings.UpdateMode mode = InputSystem.settings.updateMode;
#if UNITY_EDITOR
        readonly InputSettings.EditorInputBehaviorInPlayMode editor = InputSystem.settings.editorInputBehaviorInPlayMode;
#endif
        public Devices()
        {
            InputSystem.settings.backgroundBehavior = InputSettings.BackgroundBehavior.IgnoreFocus;
#if UNITY_EDITOR
            InputSystem.settings.editorInputBehaviorInPlayMode = InputSettings.EditorInputBehaviorInPlayMode.AllDeviceInputAlwaysGoesToGameView;
#endif
        }
        public void Dispose()
        {
            InputSystem.RemoveDevice(Keys);
            InputSystem.RemoveDevice(Pad);
            InputSystem.RemoveDevice(Mouse);
            InputSystem.settings.backgroundBehavior = background;
            InputSystem.settings.updateMode = mode;
#if UNITY_EDITOR
            InputSystem.settings.editorInputBehaviorInPlayMode = editor;
#endif
        }
    }

    sealed class LocksOnClick : MonoBehaviour
    {
        public int Clicks;
        void Update()
        {
            if (!Mouse.current.leftButton.wasPressedThisFrame) return;
            Clicks++;
            Cursor.lockState = CursorLockMode.Locked;
        }
    }

    // Shooters lock the cursor again on every click, in Update, before Takes reads the mouse in LateUpdate.
    [UnityTest] public IEnumerator A_click_in_the_panel_counts_in_a_game_that_locks_the_cursor()
    {
        yield return Fresh();
        yield return Round();
        var game = new GameObject("shooter", typeof(LocksOnClick)).GetComponent<LocksOnClick>();
        using (var devices = new Devices())
        {
            yield return Tap(devices.Keys, Key.Backslash);
            Assert.IsTrue(View.Open);
            View.Build(Screen.width, Screen.height, (text, size, bold) => text.Length * size * 0.5f); // Batch mode never paints.
            var close = View.Picture.Hits.Find(h => h.Act == "close");
            var at = new Vector2((close.X + close.W / 2) * View.Scale, Screen.height - (close.Y + close.H / 2) * View.Scale);
            InputSystem.QueueStateEvent(devices.Mouse, new MouseState { position = at });
            yield return null;
            yield return null;
            InputSystem.QueueStateEvent(devices.Mouse, new MouseState { position = at }.WithButton(MouseButton.Left));
            yield return null;
            yield return null;
            InputSystem.QueueStateEvent(devices.Mouse, new MouseState { position = at });
            yield return null;
            yield return null;
            Assert.AreEqual(1, game.Clicks, "the game saw the click and locked the cursor");
            Assert.IsFalse(View.Open, "the panel saw it too");
        }
        Cursor.lockState = CursorLockMode.None;
        UnityEngine.Object.Destroy(game.gameObject);
    }

    [UnityTest] public IEnumerator The_panel_works_when_input_waits_for_a_FixedUpdate_that_never_comes()
    {
        yield return Fresh();
        TakesRegistry.Shared.SetPause(on => Time.timeScale = on ? 0 : 1);
        yield return Round();
        Game.SwitchTo("heavy");
        using (var devices = new Devices())
        {
            InputSystem.settings.updateMode = InputSettings.UpdateMode.ProcessEventsInFixedUpdate;
            Action<Key[]> hold = all => InputSystem.QueueStateEvent(devices.Keys, new KeyboardState(all));
            try
            {
                hold(new[] { Key.Backslash });
                yield return Until(() => View.Open);
                Assert.AreEqual(0, Time.timeScale);
                hold(new Key[0]);
                yield return null;
                yield return null;
                hold(new[] { Key.Digit1 });
                yield return Until(() => Game.KeptCount == 1);
                hold(new[] { Key.Escape });
                yield return Until(() => !View.Open);
                Assert.AreEqual(1, Time.timeScale);
                hold(new Key[0]);
                yield return Until(() => !Takes.Busy);
            }
            finally
            {
                Time.timeScale = 1;
                TakesRegistry.Shared.SetPause(null);
            }
        }
    }
    static IEnumerator Tap(Keyboard keys, Key key)
    {
        InputSystem.QueueStateEvent(keys, new KeyboardState(key));
        yield return null;
        yield return null;
        InputSystem.QueueStateEvent(keys, new KeyboardState());
        yield return null;
        yield return null;
    }
#endif

#if TAKES_UGUI
    [UnityTest] public IEnumerator The_games_event_system_gets_its_selection_back()
    {
        yield return Fresh();
        yield return Round();
        var events = new GameObject("events", typeof(UnityEngine.EventSystems.EventSystem)).GetComponent<UnityEngine.EventSystems.EventSystem>();
        var button = new GameObject("button");
        events.SetSelectedGameObject(button);
        Game.Captured = true;
        yield return null;
        yield return null;
        Assert.IsNull(events.currentSelectedGameObject);
        Assert.IsFalse(events.sendNavigationEvents);
        Assert.AreSame(events, UnityEngine.EventSystems.EventSystem.current, "game code reads EventSystem.current without asking");
        Game.Captured = false;
        yield return null;
        yield return null;
        Assert.AreSame(button, events.currentSelectedGameObject);
        Assert.IsTrue(events.sendNavigationEvents);
        UnityEngine.Object.Destroy(events.gameObject);
        UnityEngine.Object.Destroy(button);
    }
#endif

#if UNITY_EDITOR
    // Every state in a real game view. run.mjs photos puts the pictures in Photos of the throwaway project.
    [UnityTest] public IEnumerator Photos([Values("1280x720", "1920x1080")] string size)
    {
        if (Application.isBatchMode) Assert.Ignore("Batch mode draws no GUI. Run: run.mjs photos");
        int w = int.Parse(size.Split('x')[0]), h = int.Parse(size.Split('x')[1]);
        UnityEditor.PlayModeWindow.SetCustomRenderingResolution((uint)w, (uint)h, "Takes " + size);
        var made = Scene();
        yield return Until(() => Screen.width == w && Screen.height == h);
        var to = Path.Combine(Application.dataPath, "..", "Photos", size);
        Directory.CreateDirectory(to);

        yield return Fresh();
        yield return Shoot(to, "01-no-round");
        yield return Press(KeyCode.Backslash);
        yield return Shoot(to, "02-what-feels-wrong");
        yield return Press(KeyCode.Escape);
        yield return Round();
        yield return Shoot(to, "03-round-lands");
        yield return Press(KeyCode.Backslash);
        yield return Shoot(to, "04-nothing-changed-yet");
        yield return Press(KeyCode.Backslash);
        yield return Press(KeyCode.RightBracket);
        yield return Shoot(to, "05-switched");
        yield return new WaitForSecondsRealtime(2.2f);
        yield return Press(KeyCode.RightBracket);
        yield return new WaitForSecondsRealtime(2.2f);
        yield return Press(KeyCode.Backslash);
        yield return Shoot(to, "06-panel");
        yield return Press(KeyCode.Alpha1);
        yield return Shoot(to, "07-kept");
        yield return Press(KeyCode.C);
        yield return Press(KeyCode.Alpha3);
        yield return Press(KeyCode.LeftArrow);
        yield return Shoot(to, "08-a-bit-less");
        yield return Press(KeyCode.O);
        yield return Shoot(to, "09-original-sets-aside");
        yield return Press(KeyCode.C);
        yield return Press(KeyCode.Return);
        foreach (var c in "heavier, less shake") yield return Press(KeyCode.F5, c.ToString());
        yield return Shoot(to, "10-note");
        yield return Press(KeyCode.Escape);
        yield return Shoot(to, "11-two-kept");
        Game.Random = n => n - 1;
        Game.StartBlind();
        yield return null;
        yield return Shoot(to, "12-blind-card");
        yield return Press(KeyCode.RightBracket);
        yield return Press(KeyCode.Backslash);
        yield return Shoot(to, "13-blind-panel");
        yield return Press(KeyCode.Return);
        yield return Shoot(to, "14-picked");
        yield return Press(KeyCode.Return);
        yield return Shoot(to, "15-sent");
        yield return Press(KeyCode.Backslash);
        yield return Round("more", TakesStage.Take("heavy", "Heavy", "No.", "{\"hitstop_ms\":400}"));
        yield return Shoot(to, "16-refused-card");
        yield return Press(KeyCode.Backslash);
        yield return Shoot(to, "17-refused-panel");
        yield return Press(KeyCode.Backslash);
        foreach (var o in made) UnityEngine.Object.Destroy(o);
        Assert.AreEqual(17, Directory.GetFiles(to, "*.png").Length);
    }

    static List<GameObject> Scene()
    {
        var made = new List<GameObject>();
        var eye = new GameObject("eye", typeof(Camera));
        eye.transform.position = new Vector3(0, 1, -8);
        eye.GetComponent<Camera>().clearFlags = CameraClearFlags.SolidColor;
        eye.GetComponent<Camera>().backgroundColor = new Color(0.95f, 0.66f, 0.13f);
        made.Add(eye);
        var sun = new GameObject("sun", typeof(Light));
        sun.GetComponent<Light>().type = LightType.Directional;
        sun.transform.rotation = Quaternion.Euler(40, 30, 0);
        made.Add(sun);
        for (var i = 0; i < 5; i++)
        {
            var box = GameObject.CreatePrimitive(PrimitiveType.Cube);
            box.transform.position = new Vector3(i * 2 - 4, i * 0.6f, 0);
            made.Add(box);
        }
        return made;
    }
    static IEnumerator Press(KeyCode key, string text = null)
    {
        var fake = new TakesFakeKeys { Fresh = true, X = -5, Y = -5, Text = text ?? (key == KeyCode.RightBracket ? "]" : key == KeyCode.Backslash ? "\\" : "") };
        fake.Went.Add(key);
        View.Frame(fake);
        yield return null;
        yield return null;
    }
    static IEnumerator Shoot(string folder, string name)
    {
        yield return null;
        yield return new WaitForEndOfFrame();
        var picture = ScreenCapture.CaptureScreenshotAsTexture();
        // The panel is fully opaque, so its color must come through every pipeline and color space unchanged.
        if (View.Open)
        {
            var hit = View.Picture.Items[2];
            Color32 got = picture.GetPixel((int)((hit.X + 4) * View.Scale), picture.height - 1 - (int)((hit.Y + 4) * View.Scale));
            Assert.AreEqual("14181A", ColorUtility.ToHtmlStringRGB(got), name);
        }
        File.WriteAllBytes(Path.Combine(folder, name + ".png"), picture.EncodeToPNG());
        UnityEngine.Object.Destroy(picture);
    }
#endif
}
