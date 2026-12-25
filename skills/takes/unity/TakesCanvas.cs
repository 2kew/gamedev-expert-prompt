#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;
using System.Text;

internal enum TakesShape { Fill, Text, Clip, Unclip }

internal struct TakesItem
{
    public TakesShape Shape;
    public float X, Y, W, H;
    public uint Color; // 0xRRGGBB
    public string Words;
    public int Size, Align; // -1 left, 0 middle, 1 right
    public bool Bold;
}

/// <summary>A place to press. Focus is what the keyboard moves to with it, or null to leave that alone.</summary>
internal struct TakesHit
{
    public float X, Y, W, H;
    public string Act, Arg, Focus;
    public bool Contains(float x, float y) { return x >= X && x < X + W && y >= Y && y < Y + H; }
}

internal struct TakesRun
{
    public string Words;
    public uint Color;
    public bool Bold;
    public TakesRun(string words, uint color = TakesCanvas.White, bool bold = false) { Words = words; Color = color; Bold = bold; }
}

/// <summary>
/// A list of solid rectangles and single lines of text. It is built when something changes and only replayed in
/// between, so the overlay costs no allocations while it stands still.
/// </summary>
internal sealed class TakesCanvas
{
    public const uint White = 0xFFFFFF, Dim = 0xBCC4C6, Dark = 0x14181A, Edge = 0x6B7679, Rule = 0x3A4346, Button = 0x98A3A6, Lit = 0x2B3437;

    public readonly List<TakesItem> Items = new List<TakesItem>();
    public readonly List<TakesHit> Hits = new List<TakesHit>();
    readonly Func<string, int, bool, float> measure;

    /// <summary>Measure returns the width of a line of text for a size and weight.</summary>
    public TakesCanvas(Func<string, int, bool, float> measure) { this.measure = measure; }

    public TakesCanvas Blank() { return new TakesCanvas(measure); }
    public float Width(string text, int size, bool bold = false) { return string.IsNullOrEmpty(text) ? 0 : measure(text, size, bold); }

    public void Fill(float x, float y, float w, float h, uint color)
    {
        if (w > 0 && h > 0) Items.Add(new TakesItem { X = x, Y = y, W = w, H = h, Color = color });
    }
    public void Frame(float x, float y, float w, float h, float line, uint color)
    {
        Fill(x, y, w, line, color);
        Fill(x, y + h - line, w, line, color);
        Fill(x, y + line, line, h - 2 * line, color);
        Fill(x + w - line, y + line, line, h - 2 * line, color);
    }
    public void Text(float x, float y, float w, float h, string words, int size, bool bold = false, uint color = White, int align = -1)
    {
        if (!string.IsNullOrEmpty(words)) Items.Add(new TakesItem { Shape = TakesShape.Text, X = x, Y = y, W = w, H = h, Words = words, Size = size, Bold = bold, Color = color, Align = align });
    }
    public void Hit(float x, float y, float w, float h, string act, string arg = null, string focus = null)
    {
        Hits.Add(new TakesHit { X = x, Y = y, W = w, H = h, Act = act, Arg = arg, Focus = focus });
    }
    public void Clip(float x, float y, float w, float h) { Items.Add(new TakesItem { Shape = TakesShape.Clip, X = x, Y = y, W = w, H = h }); }
    public void Unclip() { Items.Add(new TakesItem { Shape = TakesShape.Unclip }); }

    public void Add(TakesCanvas other, float dx, float dy)
    {
        foreach (var item in other.Items) { var i = item; i.X += dx; i.Y += dy; Items.Add(i); }
        foreach (var hit in other.Hits) { var h = hit; h.X += dx; h.Y += dy; Hits.Add(h); }
    }
    /// <summary>Adds a window onto a taller canvas. Nothing outside it can be seen or pressed.</summary>
    public void AddScrolled(TakesCanvas other, float x, float y, float w, float h, float scroll)
    {
        Clip(x, y, w, h);
        foreach (var item in other.Items) { var i = item; i.X += x; i.Y += y - scroll; Items.Add(i); }
        Unclip();
        foreach (var hit in other.Hits)
        {
            var i = hit;
            i.X += x;
            i.Y += y - scroll;
            var top = Math.Max(i.Y, y);
            i.H = Math.Min(i.Y + i.H, y + h) - top;
            i.Y = top;
            if (i.H > 0) Hits.Add(i);
        }
    }

    public string Shorten(string text, float width, int size, bool bold)
    {
        if (string.IsNullOrEmpty(text) || Width(text, size, bold) <= width) return text;
        int low = 0, high = text.Length;
        while (low < high)
        {
            var middle = (low + high + 1) / 2;
            if (Width(text.Substring(0, middle).TrimEnd() + "\u2026", size, bold) <= width) low = middle; else high = middle - 1;
        }
        if (low > 0 && char.IsHighSurrogate(text[low - 1])) low--;
        return text.Substring(0, low).TrimEnd() + "\u2026";
    }

    /// <summary>Wraps text into lines and returns the height used.</summary>
    public float Flow(float x, float y, float width, int size, float line, int maxLines, int align, params TakesRun[] runs)
    {
        var lines = new List<List<TakesRun>> { new List<TakesRun>() };
        float at = 0;
        foreach (var run in runs)
        {
            if (string.IsNullOrEmpty(run.Words)) continue;
            var space = Width("a a", size, run.Bold) - Width("aa", size, run.Bold);
            foreach (var word in run.Words.Split(new[] { ' ' }, StringSplitOptions.RemoveEmptyEntries))
            {
                var rest = word;
                while (rest.Length > 0)
                {
                    var now = lines[lines.Count - 1];
                    var gap = now.Count > 0 ? space : 0;
                    var take = rest.Length;
                    if (at + gap + Width(rest, size, run.Bold) > width)
                    {
                        if (now.Count > 0) { lines.Add(new List<TakesRun>()); at = 0; continue; }
                        while (take > 1 && Width(rest.Substring(0, take), size, run.Bold) > width) take--; // Longer than a line
                        if (take < rest.Length && take > 1 && char.IsHighSurrogate(rest[take - 1])) take--;
                    }
                    var piece = rest.Substring(0, take);
                    if (now.Count > 0 && now[now.Count - 1].Bold == run.Bold && now[now.Count - 1].Color == run.Color)
                        now[now.Count - 1] = new TakesRun(now[now.Count - 1].Words + " " + piece, run.Color, run.Bold);
                    else now.Add(new TakesRun(piece, run.Color, run.Bold));
                    at += gap + Width(piece, size, run.Bold);
                    rest = rest.Substring(take);
                }
            }
        }
        if (lines[0].Count == 0) return 0;
        if (lines.Count > maxLines)
        {
            var last = lines[maxLines - 1];
            var end = last[last.Count - 1];
            last[last.Count - 1] = new TakesRun(Shorten(end.Words + " \u2026\u2026\u2026", width * 0.96f, size, end.Bold).TrimEnd('\u2026', ' ') + "\u2026", end.Color, end.Bold);
            lines.RemoveRange(maxLines, lines.Count - maxLines);
        }
        for (var i = 0; i < lines.Count; i++)
        {
            float used = 0;
            for (var n = 0; n < lines[i].Count; n++) used += Width(lines[i][n].Words, size, lines[i][n].Bold) + (n > 0 ? Width("a a", size) - Width("aa", size) : 0);
            var left = x + (align < 0 ? 0 : align > 0 ? width - used : (width - used) / 2);
            foreach (var run in lines[i])
            {
                var w = Width(run.Words, size, run.Bold);
                Text(left, y + i * line, w, line, run.Words, size, run.Bold, run.Color);
                left += w + Width("a a", size) - Width("aa", size);
            }
        }
        return lines.Count * line;
    }

    // ---------- Pieces the pill and the panel share

    public float KeyWidth(string label) { return Math.Max(18, Width(label, 11, true) + 10); }
    public void Key(float x, float middle, string label, bool dark = false)
    {
        var w = KeyWidth(label);
        Fill(x, middle - 9, w, 18, dark ? White : Dark);
        Frame(x, middle - 9, w, 18, 1, Button);
        Text(x, middle - 9, w, 18, label, 11, true, dark ? Dark : White, 0);
    }

    static readonly uint[] hues = { 0xFFC53D, 0x5CC8FF, 0xFF8F7A, 0x8EE07A };
    public static uint Hue(string letter) { var i = letter.Length == 1 ? "ABCD".IndexOf(letter[0]) : -1; return i < 0 ? White : hues[i]; }

    public void Chip(float x, float middle, string letter, float w = 22, float h = 22, int size = 13)
    {
        if (letter.Length == 0) return;
        var hollow = letter == "O";
        Fill(x, middle - h / 2, w, h, hollow ? Dark : Hue(letter));
        if (hollow) Frame(x, middle - h / 2, w, h, 2, Dim);
        Text(x, middle - h / 2, w, h, letter, size, true, hollow ? White : Dark, 0);
    }
}
#endif
