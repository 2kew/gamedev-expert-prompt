#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;
using UnityEngine;
#if TAKES_INPUT_SYSTEM && ENABLE_INPUT_SYSTEM
using UnityEngine.InputSystem;
#endif
#if TAKES_UGUI
using UnityEngine.EventSystems;
#endif

/// <summary>
/// Keeps the game from hearing the panel and puts everything back afterwards: the cursor, the input actions that were
/// enabled, and the selection and navigation of the game's EventSystem. It never touches timeScale.
/// </summary>
internal sealed class TakesCapture
{
    bool on, closing;
    CursorLockMode locked;
    bool visible;

    /// <summary>
    /// Once per frame, after the game's own code. The cursor returns when the panel lets go. Actions stay off while Busy
    /// lasts, so the key that closed the panel does nothing in the game.
    /// </summary>
    public void Hold(bool captured, bool busy)
    {
        if (captured)
        {
            if (!on) { on = true; locked = CursorLockMode.None; visible = true; Mute(); }
            // Some games lock the cursor again in every frame or on every click.
            if (Cursor.lockState != CursorLockMode.None) { locked = Cursor.lockState; Cursor.lockState = CursorLockMode.None; }
            if (!Cursor.visible) { visible = false; Cursor.visible = true; }
            Silence();
            return;
        }
        if (on)
        {
            on = false;
            closing = true;
            if (locked != CursorLockMode.None) Cursor.lockState = locked;
            if (!visible) Cursor.visible = false;
        }
        if (!busy) { closing = false; Release(); }
        else if (closing) Silence(); // The pause hook has just found its actions as it left them, and changed them.
    }

    /// <summary>Puts everything back now.</summary>
    public void Stop() { Hold(false, false); }

#if TAKES_INPUT_SYSTEM && ENABLE_INPUT_SYSTEM
    readonly List<InputAction> silenced = new List<InputAction>(), enabled = new List<InputAction>();
    // Runs in every frame, because the game may enable more while the panel is open.
    void Silence()
    {
        enabled.Clear();
        InputSystem.ListEnabledActions(enabled);
        foreach (var action in enabled) { action.Disable(); silenced.Add(action); }
    }
    /// <summary>Gives back the actions it turned off.</summary>
    public void Listen()
    {
        foreach (var action in silenced)
            try { action.Enable(); }
            catch (Exception e) { Debug.LogException(e); } // Its asset may be gone by now.
        silenced.Clear();
    }
#else
    void Silence() { }
    public void Listen() { }
#endif

#if TAKES_UGUI
    EventSystem events;
    GameObject selected;
    bool navigates;
    void Mute()
    {
        if (events != null) return; // Opened again before the last key came up.
        events = EventSystem.current;
        if (events == null) return;
        navigates = events.sendNavigationEvents;
        selected = events.currentSelectedGameObject;
        events.sendNavigationEvents = false;
        events.SetSelectedGameObject(null); // A selected text field would type along with the note.
    }
    void Release()
    {
        Listen();
        if (events != null)
        {
            events.sendNavigationEvents = navigates;
            if (selected != null && events.currentSelectedGameObject == null) events.SetSelectedGameObject(selected);
        }
        events = null;
        selected = null;
    }
#else
    void Mute() { }
    void Release() { Listen(); }
#endif
}
#endif
