// Draws every state of the overlay to a page, with the widths of Arial, which Unity's built-in font copies.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Text;
using UnityEngine;

static class Photos
{
    const KeyCode Next = KeyCode.RightBracket, Panel = KeyCode.Backslash;

    static readonly Dictionary<string, Action<TakesStage>> scenes = new Dictionary<string, Action<TakesStage>> {
        { "empty", s => s.Frame() },
        { "nothing to switch", s => s.Press(Next) },
        { "empty panel", s => s.Press(Panel) },
        { "round lands", s => s.Round() },
        { "pill before the first switch", s => s.Round().Wait(9.5) },
        { "panel before the first switch", s => s.Round().Press(Panel) },
        { "just switched", s => s.Round().Press(Next) },
        { "two tried", s => s.Round().Press(Next).Press(Next).Wait(4) },
        { "panel", s => s.Round().Press(Next).Press(Panel) },
        { "kept", s => s.Round().Press(Next).Wait(3).Press(Next).Wait(3).Press(Next).Press(Panel).Press(KeyCode.A).Press(KeyCode.Space) },
        { "turned", s => s.Round().Press(Next).Wait(3).Press(Next).Wait(3).Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.C).Press(KeyCode.Alpha3).Press(KeyCode.LeftArrow) },
        { "one kept", s => s.Round().Press(Next).Press(Panel).Press(KeyCode.Space).Press(Panel) },
        { "note", s => s.Round().Press(Next).Press(Panel).Press(KeyCode.Return, "").Type("heavier, less shake") },
        { "original aside", s => s.Round().Press(Next).Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.Alpha3).Press(KeyCode.O) },
        { "aside card", s => s.Round().Press(Next).Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.Alpha3).Press(Panel).Press(KeyCode.LeftBracket) },
        { "as you left it", s => { Blind(s); s.Takes.StopBlind(); s.Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.C).Round("heavier, less shake").Press(Panel).Press(Panel); } },
        { "blind card", Blind },
        { "blind panel", s => { Blind(s); s.Press(Next).Press(Panel); } },
        { "picked", s => { Blind(s); s.Press(Next).Press(Panel).Press(KeyCode.Return, ""); } },
        { "picked original", s => { Blind(s); s.Press(Panel).Press(KeyCode.Return, ""); } },
        { "sent", s => s.Round().Press(Next).Press(Panel).Press(KeyCode.Return, "").Type("heavier").Press(KeyCode.Return, "").Until(() => s.Takes.Sent.Seq > 0).Wait(4) },
        { "unread", s => s.Round().Press(Next).Press(Panel).Press(KeyCode.Return, "").Type("heavier").Press(KeyCode.Return, "").Until(() => s.Takes.Sent.Seq > 0).Wait(41).Press(Panel) },
        { "use this", s => s.Round().Press(Next).Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.C).Do(t => t.Answer("use")) },
        { "left as it was", s => s.Round().Press(Next).Press(Panel).Press(KeyCode.Alpha1).Press(KeyCode.O).Do(t => t.Answer("none")) },
        { "refused card", s => s.Round().Press(Next).Round("more", TakesStage.Take("heavy", "Heavy", "No.", "{\"hitstop_ms\":400}")) },
        { "refused panel", s => s.Round().Press(Next).Round("more", TakesStage.Take("heavy", "Heavy", "No.", "{\"hitstop_ms\":400}")).Press(Panel) },
        { "restart card", s => s.Round().Press(Next).Restart() },
        { "restart panel", s => s.Round().Press(Next).Restart().Press(Panel) },
        { "four long versions", s => s.Round("The dodge feels unfair when two of them attack at the same time and I cannot tell which one is going to hit me first",
            TakesStage.Heavy.Replace("\"Heavy\"", "\"Heavy as a wet sandbag\""), TakesStage.Quick, TakesStage.Launch, TakesStage.Heavy.Replace("\"heavy\"", "\"fourth\"").Replace("\"Heavy\"", "\"Somewhere in the middle\""))
            .Press(Next).Press(Panel).Press(KeyCode.D).Press(KeyCode.DownArrow) },
    };
    static void Blind(TakesStage s)
    {
        s.Round().Press(Next).Wait(6).Press(Next).Wait(3).Press(Panel);
        s.Takes.Random = n => n - 1;
        s.Takes.StartBlind();
        s.Frame();
    }

    static Func<string, int, bool, float> Widths(string file)
    {
        var tables = File.ReadAllLines(file).Select(l => l.Split(' ').Select(float.Parse).ToArray()).ToArray();
        return (text, size, bold) => text.Sum(c => tables[bold ? 1 : 0][c < 256 ? c : c == '\u2026' ? 256 : 'm']) * size / 1000;
    }

    public static void Take(string widths, string to)
    {
        System.Globalization.CultureInfo.DefaultThreadCurrentCulture = System.Globalization.CultureInfo.CurrentCulture = System.Globalization.CultureInfo.InvariantCulture;
        var measure = Widths(widths);
        Page(Path.Combine(to, "states.html"), 392, 640, 1, scenes.Select(p => Shot(p.Key, p.Value, 1280, 720, measure)), 1280);
        var small = new[] { "round lands", "two tried", "kept", "turned", "note", "picked", "use this", "four long versions" };
        Page(Path.Combine(to, "phone.html"), 390, 844, 1, small.Select(n => Shot(n, scenes[n], 390, 844, measure, true)), 390);
        Page(Path.Combine(to, "short.html"), 800, 480, 1, small.Skip(2).Select(n => Shot(n, scenes[n], 800, 480, measure)), 800);
        Page(Path.Combine(to, "tiny.html"), 560, 300, 1, small.Skip(2).Select(n => Shot(n, scenes[n], 560, 300, measure)), 560);
        Page(Path.Combine(to, "scaled.html"), 588, 960, 1.5f, small.Skip(2).Take(3).Select(n => Shot(n, scenes[n], 2560, 1440, measure)), 2560);
    }

    static KeyValuePair<string, string> Shot(string name, Action<TakesStage> play, int w, int h, Func<string, int, bool, float> measure, bool touch = false)
    {
        using (var s = new TakesStage())
        {
            s.Width = w;
            s.Height = h;
            s.Measure = measure;
            s.View.Dirty = true;
            if (touch) s.ClickAt(-5, 200, true); else s.Keys.X = s.Keys.Y = -5;
            play(s);
            var html = new StringBuilder();
            Func<float, string> px = v => Math.Floor(v * s.View.Scale + 0.5) + "px";
            float ox = 0, oy = 0;
            var origins = new Stack<float[]>();
            foreach (var i in s.View.Picture.Items)
            {
                if (i.Shape == TakesShape.Unclip) { html.Append("</div>"); var o = origins.Pop(); ox = o[0]; oy = o[1]; continue; }
                var box = "left:" + px(i.X - ox) + ";top:" + px(i.Y - oy) + ";width:" + px(i.W) + ";height:" + px(i.H);
                if (i.Shape == TakesShape.Clip) { html.Append("<div class=c style='" + box + "'>"); origins.Push(new[] { ox, oy }); ox = i.X; oy = i.Y; }
                else if (i.Shape == TakesShape.Fill) html.Append("<i style='" + box + ";background:#" + i.Color.ToString("X6") + "'></i>");
                else html.Append("<b style='" + box + ";line-height:" + px(i.H) + ";color:#" + i.Color.ToString("X6") + ";font-size:" + px(i.Size) + ";font-weight:" + (i.Bold ? 700 : 400)
                    + ";text-align:" + (i.Align < 0 ? "left" : i.Align > 0 ? "right" : "center") + "'>" + i.Words.Replace("&", "&amp;").Replace("<", "&lt;") + "</b>");
            }
            return new KeyValuePair<string, string>(name, html.ToString());
        }
    }

    // Shows the right edge of a wide window, where the overlay is.
    static void Page(string file, int w, int h, float scale, IEnumerable<KeyValuePair<string, string>> shots, int window)
    {
        File.WriteAllText(file, "<!doctype html><meta charset=utf-8><style>body{margin:0;background:#888;display:flex;flex-wrap:wrap;gap:12px;font-family:Arial}figure{margin:0}figcaption{font-size:14px;height:18px}"
            + ".w{position:relative;overflow:hidden;background:#7FB23E;width:" + w + "px;height:" + h + "px}.s{position:absolute;right:0;top:0;height:100%;width:" + window + "px}"
            + "i,b,.c{position:absolute;display:block;white-space:pre}b{overflow:visible}.c{overflow:hidden}</style>"
            + string.Concat(shots.Select(s => "<figure><figcaption>" + s.Key + "</figcaption><div class=w><div class=s>" + s.Value + "</div></div></figure>")));
    }
}
