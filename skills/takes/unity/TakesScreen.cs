#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;
using UnityEngine;
#if TAKES_UGUI
using UnityEngine.EventSystems;
#endif

/// <summary>
/// Paints the overlay with IMGUI. That needs no package, no EventSystem, no theme and no font asset, and it draws after
/// the cameras of every render pipeline. It is only used to paint. With the Input System alone, OnGUI gets no input
/// events, so TakesDevices reads the keyboard, mouse, touch and pad itself.
/// </summary>
internal sealed class TakesScreen
{
    readonly TakesRuntime takes;
    readonly TakesCapture capture = new TakesCapture();
    readonly TakesDevices devices = new TakesDevices();
    readonly Func<string, int, bool, float> measure;
    readonly GUIContent content = new GUIContent();
    readonly float[] left = new float[8], top = new float[8];
    GUIStyle style;
    int width, height;

    public readonly TakesOverlay Overlay;
    public bool Active { get { return devices.Active; } }
    public string Draft { get { return Overlay.Draft; } set { Overlay.Draft = value; } }

    public TakesScreen(TakesRuntime takes, GameObject host)
    {
        this.takes = takes;
        measure = Measure;
        takes.Resuming = capture.Listen;
        Overlay = new TakesOverlay(takes, TakesOptions.Shared) { Copy = text => GUIUtility.systemCopyBuffer = text, Paste = () => GUIUtility.systemCopyBuffer };
#if TAKES_UGUI
        var shield = host.GetComponent<TakesShield>();
        if (shield == null) shield = host.AddComponent<TakesShield>();
        shield.Covers = at => TakesOptions.Shared.Overlay && (takes.Captured || Overlay.Covers(at.x, Screen.height - at.y));
#endif
    }

    public void Frame(bool focused)
    {
        devices.Read(focused, takes.Captured);
        Overlay.Frame(devices);
        devices.Write(Overlay.Writing, Overlay.CaretX, Overlay.CaretY);
        capture.Hold(takes.Captured, TakesRuntime.Busy);
    }

    public void Stop()
    {
        devices.Write(false, 0, 0);
        devices.Stop();
        capture.Stop();
    }

    public void Paint()
    {
        GUI.depth = -32000;
        var now = Event.current;
        if (now.type != EventType.Repaint)
        {
            // The game's own OnGUI must not hear the panel either.
            if (takes.Captured && now.isKey || now.isMouse && Overlay.Covers(now.mousePosition.x, now.mousePosition.y)) now.Use();
            return;
        }
        if (Overlay.Dirty || width != Screen.width || height != Screen.height)
        {
            width = Screen.width;
            height = Screen.height;
            Overlay.Build(width, height, measure);
        }
        var before = GUI.color;
        var matrix = GUI.matrix;
        GUI.matrix = Matrix4x4.identity;
        var depth = 0;
        left[0] = top[0] = 0;
        var items = Overlay.Picture.Items;
        for (var i = 0; i < items.Count; i++)
        {
            var item = items[i];
            if (item.Shape == TakesShape.Unclip) { GUI.EndClip(); depth--; continue; }
            // Both edges are rounded, so neighbours always touch at any scale.
            float x = Round(item.X), y = Round(item.Y), w = Round(item.X + item.W) - x, h = Round(item.Y + item.H) - y;
            var at = new Rect(x - left[depth], y - top[depth], w, h);
            if (item.Shape == TakesShape.Clip)
            {
                GUI.BeginClip(at);
                depth++;
                left[depth] = x;
                top[depth] = y;
                continue;
            }
            var color = new Color32((byte)(item.Color >> 16), (byte)(item.Color >> 8), (byte)item.Color, 255);
            if (item.Shape == TakesShape.Fill)
            {
                GUI.color = color;
                GUI.DrawTexture(at, Texture2D.whiteTexture, ScaleMode.StretchToFill, false);
                continue;
            }
            GUI.color = Color.white;
            Style(item.Size, item.Bold);
            style.normal.textColor = color;
            style.alignment = item.Align < 0 ? TextAnchor.MiddleLeft : item.Align > 0 ? TextAnchor.MiddleRight : TextAnchor.MiddleCenter;
            content.text = item.Words;
            style.Draw(at, content, false, false, false, false);
        }
        GUI.matrix = matrix;
        GUI.color = before;
    }

    float Round(float v) { return Mathf.Floor(v * Overlay.Scale + 0.5f); }

    void Style(int size, bool bold)
    {
        if (style == null)
            style = new GUIStyle { font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf"), richText = false, wordWrap = false, clipping = TextClipping.Overflow };
        style.fontSize = Mathf.RoundToInt(size * Overlay.Scale);
        style.fontStyle = bold ? FontStyle.Bold : FontStyle.Normal;
    }

    float Measure(string text, int size, bool bold)
    {
        Style(size, bold);
        content.text = text;
        return style.CalcSize(content).x / Overlay.Scale;
    }
}

#if TAKES_UGUI
/// <summary>Stops a click on the overlay from also pressing a uGUI button of the game behind it.</summary>
[AddComponentMenu("")]
internal sealed class TakesShield : BaseRaycaster
{
    public Func<Vector2, bool> Covers;
    public override Camera eventCamera { get { return null; } }
    public override int sortOrderPriority { get { return int.MaxValue; } }
    public override int renderOrderPriority { get { return int.MaxValue; } }
    public override void Raycast(PointerEventData data, List<RaycastResult> results)
    {
        if (Covers != null && Covers(data.position))
            results.Add(new RaycastResult { gameObject = gameObject, module = this, screenPosition = data.position, index = results.Count, sortingOrder = short.MaxValue });
    }
}
#endif
#endif
