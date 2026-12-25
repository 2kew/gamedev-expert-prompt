#if UNITY_EDITOR || DEVELOPMENT_BUILD
using System;
using System.Collections.Generic;
using System.Globalization;

// How the overlay looks. Sizes are the design's pixels at scale 1.
internal sealed partial class TakesOverlay
{
    const uint White = TakesCanvas.White, Dim = TakesCanvas.Dim, Dark = TakesCanvas.Dark, Edge = TakesCanvas.Edge, Rule = TakesCanvas.Rule, Lit = TakesCanvas.Lit;

    TakesCanvas picture;
    TakesHit box; // Where the pill or the panel is
    float scale = 1, wide, high;
    bool narrow, small; // At most 520 wide. At most 480 high and wider than that.

    public float Scale { get { return scale; } }
    public TakesCanvas Picture { get { return picture; } }
    /// <summary>Where the caret is, in pixels, for the window of an input method.</summary>
    public float CaretX { get; private set; }
    public float CaretY { get; private set; }

    public static float ScaleFor(int height) { return height < 1200 ? 1 : height < 1800 ? 1.5f : 2; }

    /// <summary>Rebuilds the picture for a window of this size. Measure works in unscaled sizes.</summary>
    public void Build(int width, int height, Func<string, int, bool, float> measure)
    {
        Dirty = false;
        scale = ScaleFor(height);
        wide = width / scale;
        high = height / scale;
        narrow = wide <= 520;
        small = !narrow && high <= 480;
        picture = new TakesCanvas(measure);
        box = new TakesHit();
        if (!options.Overlay) return;
        if (Open) Panel(); else Pill();
        showFocus = false;
    }

    bool AtRight { get { return options.Corner == TakesCorner.TopRight || options.Corner == TakesCorner.BottomRight; } }
    bool AtTop { get { return options.Corner == TakesCorner.TopRight || options.Corner == TakesCorner.TopLeft; } }

    void Box(float x, float y, float w, float h)
    {
        box = new TakesHit { X = x, Y = y, W = w, H = h };
        picture.Fill(x - 1, y - 1, w + 2, h + 2, 0x000000);
        picture.Fill(x, y, w, h, Edge);
        picture.Fill(x + 1, y + 1, w - 2, h - 2, Dark);
    }

    string Clock
    {
        get
        {
            var s = Math.Max(0, (long)(takes.Now - takes.Sent.At));
            return (s / 60).ToString(CultureInfo.InvariantCulture) + ":" + (s % 60).ToString("00", CultureInfo.InvariantCulture);
        }
    }

    // ---------- Pill and card

    struct Hint { public string Key, Words; public Hint(string key, string words) { Key = key; Words = words; } }

    float HintWidth(TakesCanvas c, Hint h, int size, bool bold) { return (h.Key == null ? 0 : c.KeyWidth(h.Key) + 4) + c.Width(h.Words, size, bold); }
    void Draw(TakesCanvas c, Hint h, float x, float middle, int size, bool bold)
    {
        if (h.Key != null) { c.Key(x, middle, h.Key); x += c.KeyWidth(h.Key) + 4; }
        c.Text(x, middle - 9, c.Width(h.Words, size, bold), 18, h.Words, size, bold);
    }

    Hint Status(bool card)
    {
        var none = new Hint(null, null);
        if (card && flashTitle != null) return none;
        if (card && takes.KeptCount == 0) return none;
        if (takes.Undelivered) return new Hint(null, "Not connected");
        // An answer sent after the news still shows that it went out.
        if (takes.NeedsRestart != null && !takes.IsBlind && (takes.Sent == null || takes.Sent.At <= restartAt)) return new Hint(null, "Restart to load");
        if (takes.Sent != null) return new Hint(null, takes.Sent.Action != "more" ? "Sent" : (takes.Sent.Read ? "Working " : "Sent ") + Clock);
        if (takes.IsBlind) return none;
        if (takes.Fresh) return touch ? none : new Hint(Label(options.Next), "try the first");
        if (takes.RefusedReason != null) return new Hint(null, "Did not fit");
        if (takes.Round == null) return touch ? new Hint(null, "Ask for changes") : new Hint(Label(options.Panel), "ask for changes");
        if (takes.KeptCount > 0) return new Hint(null, takes.KeptCount.ToString(CultureInfo.InvariantCulture) + (takes.Aside ? " set aside" : " kept"));
        if (opened == 0 && switches > 1) return touch ? new Hint(null, "Tap to answer") : new Hint(Label(options.Panel), "keep or answer");
        return none;
    }

    List<Hint> Hints()
    {
        var hints = new List<Hint>();
        if (touch || takes.Round == null) return hints;
        string next = Label(options.Next), panel = Label(options.Panel);
        if (takes.IsBlind) { hints.Add(new Hint(next, "next")); hints.Add(new Hint(panel, "pick this one")); }
        else if (takes.Fresh) hints.Add(new Hint(next, "try the first"));
        else
        {
            if (switches < 3) hints.Add(new Hint(next, "next"));
            if (opened == 0) hints.Add(new Hint(panel, "keep or answer"));
            else if (replays == 0 && takes.HasMoment) hints.Add(new Hint(Label(options.Replay), "same moment again"));
        }
        return hints;
    }

    string Mystery { get { return "Mystery " + (takes.BlindIndex + 1).ToString(CultureInfo.InvariantCulture) + " of " + takes.BlindCount.ToString(CultureInfo.InvariantCulture); } }

    void Pill()
    {
        var card = Flashing;
        var c = picture;
        var steps = takes.Round != null;
        float most = narrow ? Math.Min(320, wide - 20) : 320, stepW = !steps ? 0 : touch ? 44 : card ? 36 : 28, barH = touch || card ? 44 : 32;
        var letter = takes.IsBlind ? "?" : takes.Current.Letter;
        var name = card && flashTitle != null ? flashTitle : takes.IsBlind ? Mystery : takes.Current.Name;
        var status = Status(card);
        float chip = letter.Length == 0 ? 0 : card ? 30 : 22, size = card ? 16 : 14;
        var statusW = status.Words == null ? 0 : 17 + HintWidth(c, status, 12, true);
        var nameW = (float)Math.Ceiling(c.Width(name, (int)size, true)) + 1;
        if (narrow && !card) nameW = Math.Min(nameW, 92);
        var fixedW = 2 + 2 * stepW + 16 + (chip > 0 ? chip + 8 : 0) + statusW;
        var w = card ? most : Math.Min(most, fixedW + nameW);
        if (card && nameW > w - fixedW) { size = 14; nameW = (float)Math.Ceiling(c.Width(name, 14, true)) + 1; }
        nameW = Math.Min(nameW, w - fixedW);

        // The words under the bar are laid out first, because a card at the bottom grows upwards.
        var more = c.Blank();
        float textH = 0;
        if (card)
        {
            textH = 9;
            textH += more.Flow(12, textH, w - 26, 13, 18, 3, -1, new TakesRun(flashText));
            if (!string.IsNullOrEmpty(flashSub)) { if (textH > 9) textH += 2; textH += more.Flow(12, textH, w - 26, 13, 18, 3, -1, new TakesRun(flashSub, Dim)); }
            var hints = Hints();
            if (hints.Count > 0)
            {
                if (textH > 9) textH += 8;
                float x = 12;
                foreach (var hint in hints)
                {
                    var hw = HintWidth(more, hint, 13, false);
                    if (x > 12 && x + hw > w - 14) { x = 12; textH += 22; }
                    Draw(more, hint, x, textH + 9, 13, false);
                    x += hw + 14;
                }
                textH += 18;
            }
            textH = textH > 9 ? textH + 11 : 0;
        }

        float h = barH + 2 + textH, margin = narrow ? 10 : 16;
        float left = AtRight ? wide - margin - w : margin, top = AtTop ? margin : high - margin - h, middle = top + 1 + barH / 2;
        Box(left, top, w, h);
        if (steps)
        {
            Step(left + 1, top + 1, stepW, barH, "<", "previous", false);
            Step(left + w - 1 - stepW, top + 1, stepW, barH, ">", "next", takes.Fresh);
        }
        float bar = left + 1 + stepW, barW = w - 2 - 2 * stepW;
        if (hover == "panel") c.Fill(bar, top + 1, barW, barH, Lit);
        c.Hit(bar, top + 1, barW, barH, "panel");
        var at = bar + 8;
        if (chip > 0) { c.Chip(at, middle, letter, chip, chip, card ? 18 : 13); at += chip + 8; }
        c.Text(at, middle - 11, nameW, 22, c.Shorten(name, nameW, (int)size, true), (int)size, true);
        if (status.Words != null)
        {
            var sx = bar + barW - 8 - statusW + 8;
            c.Fill(sx, middle - 8, 1, 16, Edge);
            Draw(c, status, sx + 9, middle, 12, true);
        }
        if (textH > 0) { c.Fill(left + 1, top + 1 + barH, w - 2, 1, Rule); c.Add(more, left + 1, top + 1 + barH); }
    }

    void Step(float x, float y, float w, float h, string words, string act, bool hot)
    {
        if (hot || hover == act) picture.Fill(x, y, w, h, hot ? White : Lit);
        picture.Fill(act == "next" ? x : x + w - 1, y, 1, h, Rule);
        picture.Text(x, y, w, h, words, 16, true, hot ? Dark : White, 0);
        picture.Hit(x, y, w, h, act);
    }

    // ---------- Panel

    // Where the focused thing is, so the scrolling part can show it.
    TakesCanvas focusOn;
    float focusTop, focusBottom;
    void Focused(TakesCanvas c, float top, float bottom) { focusOn = c; focusTop = top; focusBottom = bottom; }

    void Panel()
    {
        float w = narrow ? wide : 360, pad = small ? 8 : 12, inner = w - (narrow ? 24 : 26);
        TakesCanvas top = picture.Blank(), middle = picture.Blank(), bottom = picture.Blank();
        float topH, middleH = 0, bottomH = 0;
        focusOn = null;

        topH = Head(top, inner);
        var main = false;
        if (page == Page.Receipt && takes.Sent != null) topH = Receipt(top, topH, inner);
        else if (page == Page.Reveal && takes.Revealed != null) topH = Revealed(top, topH, inner);
        else if (takes.IsBlind) topH = Blind(top, topH, inner);
        else if (takes.Round == null) topH = Empty(top, topH, inner);
        else
        {
            main = true;
            topH = Main(top, topH, inner);
            middleH = Parts(middle, inner);
            bottomH = Bottom(bottom, inner);
        }

        var room = narrow ? high * (high <= 620 ? 0.84f : 0.64f) : high - (small ? 8 : 32);
        if (!main || high <= 320)
        {
            // Too little height to keep anything in place, so all of it scrolls.
            var down = focusOn == bottom ? topH + middleH : focusOn == middle ? topH : 0;
            focusTop += down;
            focusBottom += down;
            top.Add(middle, 0, topH);
            top.Add(bottom, 0, topH + middleH);
            middleH = topH + middleH + bottomH + 4; // Room for the focus ring of the last button
            if (focusOn != null) focusOn = top;
            middle = top;
            top = picture.Blank();
            topH = bottomH = 0;
        }
        var frame = 2 * pad + 2;
        var view = Math.Min(middleH, Math.Max(44, room - frame - topH - bottomH));
        var h = Math.Min(frame + topH + view + bottomH, Math.Max(room, 60));
        float x = narrow ? 0 : AtRight ? wide - 16 - w : 16, y = narrow ? high - h : small ? 4 : AtTop ? 16 : high - 16 - h;
        if (narrow)
        {
            box = new TakesHit { X = 0, Y = y, W = w, H = h };
            picture.Fill(0, y - 1, w, h + 1, 0x000000);
            picture.Fill(0, y, w, h, Edge);
            picture.Fill(0, y + 1, w, h - 1, Dark);
        }
        else Box(x, y, w, h);

        if (showFocus && focusOn == middle)
        {
            if (focusTop < scroll) scroll = focusTop;
            if (focusBottom > scroll + view) scroll = focusBottom - view;
        }
        scroll = Math.Max(0, Math.Min(scroll, middleH - view));
        float cx = x + (narrow ? 12 : 13), cy = y + 1 + pad;
        picture.Clip(x, y, w, h);
        picture.Add(top, cx, cy);
        // The middle is wider than its content, because a kept part has its bar in the margin.
        var shifted = picture.Blank();
        shifted.Add(middle, 11, 0);
        picture.AddScrolled(shifted, cx - 11, cy + topH, inner + 22, view, scroll);
        if (middleH > view + 0.5f)
        {
            var thumb = Math.Max(20, view * view / middleH);
            picture.Fill(cx + inner + 6, cy + topH + (view - thumb) * scroll / (middleH - view), 4, thumb, Edge);
        }
        picture.Add(bottom, cx, cy + topH + view);
        picture.Unclip();
        if (Writing) { CaretX = (cx + caretAt) * scale; CaretY = (cy + (focusOn == middle ? focusBottom - scroll : topH + view + focusBottom)) * scale; }
    }

    float Head(TakesCanvas c, float w)
    {
        var key = Label(options.Panel);
        var closeW = c.Width("Close", 12) + (touch ? 0 : 4 + c.KeyWidth(key));
        c.Text(w - closeW, 1, closeW, 18, "Close", 12);
        if (!touch) c.Key(w - c.KeyWidth(key), 10, key);
        var grow = touch ? 12 : 4;
        c.Hit(w - closeW - grow, -grow, closeW + 2 * grow, touch ? 44 : 28, "close");
        var y = Math.Max(20, c.Flow(0, 1, w - closeW - 8, 12, 17, 9, -1, new TakesRun(takes.Round == null ? "Takes" : Why, Dim)) + 2);
        if (takes.Undelivered) y = Warn(c, y, w, "Not connected to your agent.", "You can still switch and keep. Your answer is saved here and goes out when the connection is back.");
        if (takes.NeedsRestart != null) y = Warn(c, y, w, Ready + ".", HowToReload);
        if (takes.RefusedReason != null) y = Warn(c, y, w, "The last versions did not fit this game.", takes.RefusedReason + " You are still on what you had.");
        if (takes.Sent != null && takes.Sent.Action == "more" && !takes.Sent.Read && !takes.Undelivered && takes.Now - takes.Sent.At > 20)
            y = Warn(c, y, w, "Nobody has read this yet.", "It is saved. Tell your agent: read my answer in Takes.");
        return y;
    }
    float Warn(TakesCanvas c, float y, float w, string strong, string words)
    {
        y += 8;
        var h = c.Flow(12, y, w - 12, 13, 18, 12, -1, new TakesRun(strong, White, true), new TakesRun(words));
        c.Fill(0, y, 4, h, White);
        return y + h;
    }

    float Tabs(TakesCanvas c, float y, float w)
    {
        y += 8;
        var n = takes.IsBlind ? takes.BlindCount : takes.AllSlots.Count;
        float each = (w - 4 * (n - 1)) / n, h = touch ? 44 : 36;
        for (var i = 0; i < n; i++)
        {
            var letter = takes.IsBlind ? (i + 1).ToString(CultureInfo.InvariantCulture) : takes.AllSlots[i].Letter;
            var on = takes.IsBlind ? i == takes.BlindIndex : !takes.Holding && takes.AllSlots[i].Id == takes.Current.Id;
            var x = i * (each + 4);
            if (on)
            {
                c.Fill(x, y, each, h, TakesCanvas.Hue(letter));
                if (letter == "O") c.Frame(x + 1, y + 1, each - 2, h - 5, 3, Dark);
            }
            else
            {
                c.Frame(x, y, each, h, 1, Edge);
                c.Fill(x, y + h - 4, each, 4, letter == "O" ? Edge : TakesCanvas.Hue(letter));
            }
            c.Text(x, y, each, h - 3, letter, 16, true, on ? Dark : White, 0);
            c.Hit(x, y, each, h, "go", takes.IsBlind ? letter : takes.AllSlots[i].Id);
        }
        return y + h;
    }

    float Main(TakesCanvas c, float y, float w)
    {
        y = Tabs(c, y, w) + (small ? 6 : 10);
        y += c.Flow(0, y, w, 18, 23, 3, -1, new TakesRun(takes.Current.Name, White, true));
        if (!small && !(narrow && high <= 620)) y += c.Flow(0, y, w, 13, 18, 4, -1, new TakesRun(takes.Current.Say, Dim));
        y += small ? 2 : 8;
        y += Math.Max(36, c.Flow(0, y, w, 13, 18, 6, -1, new TakesRun(Help())));
        return y + (small ? 6 : 8);
    }

    float Parts(TakesCanvas c, float w)
    {
        c.Fill(-11, 0, w + 22, 1, Rule);
        float y = 1, rowH = small ? touch ? 46 : 36 : touch ? 48 : 42;
        for (var i = 0; i < takes.Round.Parts.Count; i++)
        {
            var part = takes.Round.Parts[i];
            string id = part.Id, stop = "part:" + id;
            bool kept = takes.IsKept(id), aside = kept && takes.Aside, focused = takes.Captured && at == stop;
            var turns = (kept || focused || hover == stop) && (takes.CanAdjust(id, 1) || takes.CanAdjust(id, -1));
            float mid = y + (rowH - 1) / 2, keepW = touch ? 54 : 50, keepH = touch ? 42 : 28, turnW = touch ? 34 : 26, left = touch ? 8 : 0;
            if (focused) { c.Fill(0, y, w, rowH - 1, Lit); c.Frame(0, y, w, rowH - 1, 1, TakesCanvas.Button); }
            if (focused) Focused(c, y, y + rowH);
            c.Fill(0, y + rowH - 1, w, 1, Rule);
            if (kept) c.Fill(-10, y, 4, rowH - 1, aside ? Edge : White);
            c.Hit(0, y, w, rowH, "focus", null, stop);
            if (!touch)
            {
                c.Text(left, mid - 9, 12, 18, (i + 1).ToString(CultureInfo.InvariantCulture), 12, false, Dim, 1);
                left += 20;
            }
            float keepX = w - keepW - (focused ? 2 : 0), chipX = w - keepW - 8 - turnW - 32, textW = chipX - turnW - 8 - left;
            var line = small ? 16 : 17;
            c.Text(left, mid - (string.IsNullOrEmpty(part.Term) ? line / 2f : line), textW, line, c.Shorten(part.Name, textW, 14, true), 14, true);
            c.Text(left, mid, textW, line, c.Shorten(part.Term, textW, 13, false), 13, false, Dim);
            if (!takes.Holding) c.Chip(chipX, mid, takes.Slot(takes.PlayingFrom(id)).Letter, 32);
            if (turns)
            {
                if (takes.CanAdjust(id, -1)) Turn(c, chipX - turnW, mid, turnW, "-", "less", id, stop);
                if (takes.CanAdjust(id, 1)) Turn(c, chipX + 32, mid, turnW, "+", "more", id, stop);
                var step = Array.IndexOf(TakesRuntime.Steps, takes.Amount(id));
                for (var n = 0; n < 5; n++) c.Fill(chipX + n * 7, mid + 14, 4, 4, n == step ? White : 0x566164);
            }
            if (takes.CanKeep(id))
            {
                var solid = kept && !aside;
                if (solid) c.Fill(keepX, mid - keepH / 2, keepW, keepH, White);
                else c.Frame(keepX, mid - keepH / 2, keepW, keepH, 1, aside ? Edge : TakesCanvas.Button);
                c.Text(keepX, mid - keepH / 2, keepW, keepH, kept ? "Kept" : "Keep", 13, true, solid ? Dark : aside ? Dim : White, 0);
                c.Hit(keepX, mid - keepH / 2, keepW, keepH, "keep", id, stop);
            }
            else if (!takes.Holding) c.Text(keepX, mid - 9, keepW, 18, "Same", 13, true, Dim, 0);
            y += rowH;
        }
        if (takes.HasMoment || takes.CanBlind)
        {
            y += 8;
            var both = takes.HasMoment && takes.CanBlind;
            var each = both ? (w - 6) / 2 : w;
            if (takes.HasMoment) Button(c, 0, y, each, "replay", "Replay", Label(options.Replay));
            if (takes.CanBlind) Button(c, both ? each + 6 : 0, y, each, "blind", "Test me blind");
            y += ButtonH;
        }
        return y + 4;
    }
    static void Turn(TakesCanvas c, float x, float mid, float w, string words, string act, string part, string stop)
    {
        c.Text(x, mid - 18, w, 36, words, 18, true, White, 0);
        c.Hit(x, mid - 18, w, 36, act, part, stop);
    }

    float ButtonH { get { return touch ? 44 : 34; } }
    void Button(TakesCanvas c, float x, float y, float w, string stop, string words, string key = null, bool solid = false)
    {
        var h = ButtonH;
        var focused = takes.Captured && at == stop;
        if (focused) { Focused(c, y - 4, y + h + 4); var gap = solid ? 2 : 1; c.Frame(x - gap - 2, y - gap - 2, w + 2 * gap + 4, h + 2 * gap + 4, 2, White); }
        if (solid) c.Fill(x, y, w, h, White); else c.Frame(x, y, w, h, 1, TakesCanvas.Button);
        if (touch) key = null;
        float textW = c.Width(words, 13, true), all = textW + (key == null ? 0 : 8 + c.KeyWidth(key)), left = x + (w - all) / 2;
        c.Text(left, y, textW, h, words, 13, true, solid ? Dark : White);
        if (key != null) c.Key(left + textW + 8, y + h / 2, key);
        c.Hit(x, y, w, h, "press", null, stop);
    }

    float caretAt;

    float Note(TakesCanvas c, float y, float w)
    {
        float h = touch ? 44 : 36, room = w - 20;
        var size = touch ? 16 : 14;
        if (Writing) { Focused(c, y - 4, y + h + 4); c.Frame(-4, y - 4, w + 8, h + 8, 2, White); }
        c.Fill(0, y, w, h, White);
        c.Hit(0, y, w, h, "focus", null, "note");
        var composing = Writing && keys != null ? keys.Composing : "";
        var words = note.Insert(caret, composing);
        if (words.Length == 0)
            c.Text(10, y, room, h, c.Shorten("What should change? " + (takes.Round == null ? "Hits feel weak" : "Heavier, less shake"), room - (Writing || touch ? 0 : 44), size, false), size, false, 0x596467);
        var before = c.Width(words.Substring(0, caret + composing.Length), size);
        var shift = Writing ? Math.Max(0, before - room + 2) : 0; // The caret stays in sight.
        if (words.Length > 0)
        {
            c.Clip(10, y, room + 1, h);
            c.Text(10 - shift, y, c.Width(words, size) + 2, h, words, size, false, Dark);
            if (composing.Length > 0) c.Fill(10 - shift + before - c.Width(composing, size), y + h / 2 + 9, c.Width(composing, size), 1, Dark);
            c.Unclip();
        }
        caretAt = 10 - shift + before;
        if (Writing) c.Fill(caretAt, y + h / 2 - 9, 1, 18, Dark);
        else if (!touch && takes.Round != null && wide > 360 && c.Width(words, size) < room - 48) c.Key(w - 9 - c.KeyWidth("Enter"), y + h / 2, "Enter", true);
        return y + h;
    }

    float Bottom(TakesCanvas c, float w)
    {
        var y = Note(c, 10, w) + 8;
        var each = (w - 6) / 2;
        Button(c, 0, y, each, "send", "Get new versions", null, note.Trim().Length > 0);
        if (takes.Current.Id == TakesRuntime.Original) Button(c, each + 6, y, each, "none", "Leave it as it was");
        else Button(c, each + 6, y, each, "use", "Use this");
        y += ButtonH;
        if (takes.Sent != null && takes.Sent.Action == "more" && !small && !narrow)
            y += 8 + c.Flow(0, y + 8, w, 12, 16, 3, -1, new TakesRun((takes.Sent.Read ? "Your agent is on it. " : "Sent. ") + Clock, White, true), new TakesRun("Keep playing. New versions land right here.", Dim));
        return y;
    }

    // ---------- The other pages

    static float Title(TakesCanvas c, float y, float w, string title, string words)
    {
        y += 10;
        y += c.Flow(0, y, w, 18, 23, 3, -1, new TakesRun(title, White, true));
        return y + c.Flow(0, y, w, 13, 18, 9, -1, new TakesRun(words));
    }

    float Empty(TakesCanvas c, float y, float w)
    {
        y = Title(c, y, w, "What feels wrong?", "Say it in your own words. Your agent sends back versions you can play right here.");
        y = Note(c, y + 10, w) + 8;
        Button(c, 0, y, w, "send", "Send", "Enter", true);
        y += ButtonH;
        if (takes.Sent != null)
            y += 8 + c.Flow(0, y + 8, w, 12, 16, 3, -1, new TakesRun((takes.Sent.Read ? "Your agent is on it. " : "Sent. ") + Clock, White, true), new TakesRun("Keep playing. New versions land right here.", Dim));
        return y;
    }

    float Blind(TakesCanvas c, float y, float w)
    {
        y = Title(c, Tabs(c, y, w), w, Mystery, "One of these is the original. Play each one, then pick the one you want to keep playing.");
        y += c.Flow(0, y, w, 13, 18, 4, -1, new TakesRun(LeftOut(), Dim)) + 8;
        Button(c, 0, y, w, "pick", "Pick mystery " + (takes.BlindIndex + 1).ToString(CultureInfo.InvariantCulture), null, true);
        y += ButtonH + 8;
        var each = takes.HasMoment ? (w - 6) / 2 : w;
        if (takes.HasMoment) Button(c, 0, y, each, "replay", "Replay", Label(options.Replay));
        Button(c, w - each, y, each, "stop", "Show the names");
        return y + ButtonH;
    }

    float Revealed(TakesCanvas c, float y, float w)
    {
        var r = takes.Revealed;
        var original = r.Id == TakesRuntime.Original;
        y = Title(c, y, w, "You picked " + r.Name + ".", original ? "The game as it was beat every version. Good to know before anybody builds one. Leave it alone, or say what is still missing."
            : (r.Most == null ? "" : "With names on, you spent the most time on " + takes.Slot(r.Most).Name + ". ") + "You chose this without knowing what it was.");
        if (r.Released > 0) y += c.Flow(0, y, w, 13, 18, 2, -1, new TakesRun("The parts you had kept are released.", Dim));
        y += 8;
        c.Fill(0, y, w, 1, Rule);
        y += 1;
        for (var i = 0; i < r.Names.Length; i++, y += 30)
        {
            c.Chip(0, y + 14.5f, (i + 1).ToString(CultureInfo.InvariantCulture));
            c.Text(30, y, w - 100, 29, c.Shorten(r.Names[i], w - 100, 13, false), 13);
            if (i + 1 == r.Number) c.Text(w - 70, y, 70, 29, "Your pick", 12, true, White, 1);
            c.Fill(0, y + 29, w, 1, Rule);
        }
        y += 8;
        var each = (w - 6) / 2;
        Button(c, 0, y, each, "first", original ? "Leave it as it was" : "Use this", null, true);
        Button(c, each + 6, y, each, "write", original ? "Say what is missing" : "Get new versions");
        y += ButtonH + 8;
        Button(c, 0, y, w, "play", "Keep playing");
        return y + ButtonH;
    }

    internal static string Show(string dial, object value)
    {
        if (!(value is double)) return value is bool ? (bool)value ? "on" : "off" : (string)value;
        // Copy has the exact number. Here a small one must not turn into 0 and a large one keeps its last digits.
        var number = (double)value;
        for (var places = 2; places <= 6; places++)
            if (places == 6 || Math.Abs(Math.Round(number, places) - number) <= Math.Abs(number) * 0.005) { number = Math.Round(number, places); break; }
        return number.ToString("0.######", CultureInfo.InvariantCulture)
            + (dial.EndsWith("_ms", StringComparison.Ordinal) ? " ms" : dial.EndsWith("_px", StringComparison.Ordinal) ? " px" : "");
    }

    float Receipt(TakesCanvas c, float y, float w)
    {
        if (takes.Sent.Action != "use")
        {
            y = Title(c, y, w, "Left as it was.", "Your agent will not change this.");
            if (takes.KeptCount > 0) y += c.Flow(0, y, w, 13, 18, 3, -1, new TakesRun("Changed your mind? Switch, and the parts you kept are still here.", Dim));
            Button(c, 0, y + 8, w, "first", "Keep playing", null, true);
            return y + 8 + ButtonH;
        }
        y = Title(c, y, w, "Sent.", "Your agent is building this in. You can keep playing.") + 8;
        c.Fill(0, y, w, 1, Rule);
        y += 1;
        foreach (var part in takes.Round.Parts)
        {
            var words = "";
            foreach (var dial in part.Dials)
            {
                object value;
                if (takes.Sent.Values == null || !takes.Sent.Values.TryGetValue(dial, out value) || Equals(value, 0.0) || Equals(value, false)) continue;
                words += (words.Length > 0 ? ", " : "") + Show(dial, value);
            }
            var name = c.Shorten(string.IsNullOrEmpty(part.Term) ? part.Name : part.Term, w * 0.45f, 13, true);
            var used = 30 + c.Width(name, 13, true) + 8;
            var row = Math.Max(29, c.Flow(used, y + 7, w - used, 12, 16, 6, 1, new TakesRun(words.Length > 0 ? words : "off", Dim)) + 13);
            c.Chip(0, y + row / 2, takes.Slot(takes.PlayingFrom(part.Id)).Letter);
            c.Text(30, y, w * 0.45f, row, name, 13, true);
            c.Fill(0, y + row, w, 1, Rule);
            y += row + 1;
        }
        y += 8;
        var each = (w - 6) / 2;
        Button(c, 0, y, each, "first", "Keep playing", null, true);
        Button(c, each + 6, y, each, "copy", "Copy");
        y += ButtonH + 8;
        return y + Math.Max(18, c.Flow(0, y, w, 13, 18, 2, -1, new TakesRun(Help())));
    }
}
#endif
