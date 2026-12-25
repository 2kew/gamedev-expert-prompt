using System;
using System.IO;
using System.Threading;

// Stands in for a running game in "offline.mjs e2e": the real runtime, the real files, a scripted developer.
static class Pilot
{
    public static void Play(string project)
    {
        var dials = new TakesRegistry();
        var freeze = dials.AddDial(TakesSpec.Number("hitstop_ms", 0, 0, 250), 0f, TakesSpec.ToFloat);
        var shake = dials.AddDial(TakesSpec.Number("shake_px", 0, 0, 24), 0f, TakesSpec.ToFloat);
        var sound = dials.AddDial(TakesSpec.Choice("sound", "tick", new[] { "tick", "thud" }), "tick", TakesSpec.ToText);
        dials.SetMoment(() => Console.WriteLine("moment"));
        var takes = new TakesRuntime(project, "Offline", dials);
        var clock = System.Diagnostics.Stopwatch.StartNew();
        double last = 0;
        Action<Func<bool>> until = done =>
        {
            for (var end = clock.Elapsed.TotalSeconds + 40; !done(); Thread.Sleep(5))
            {
                var now = clock.Elapsed.TotalSeconds;
                if (now > end) throw new TimeoutException();
                takes.Tick(now, now - last);
                last = now;
            }
        };
        Action<double> pass = s => { var end = clock.Elapsed.TotalSeconds + s; until(() => clock.Elapsed.TotalSeconds > end); };
        Action<string> say = what => Console.WriteLine(what + ": " + freeze.Value + " " + shake.Value + " " + sound.Value);
        takes.Start();
        until(() => takes.Round != null);
        say("landed " + takes.Round.Id);
        takes.Next();
        takes.Replay();
        pass(1.2);
        say("switched");
        takes.ToggleKeep("freeze");
        takes.Less("freeze");
        pass(0.1);
        say("kept, less");
        takes.Answer("more", "less shake but I love the freeze");
        var first = takes.Round.Id;
        until(() => takes.Sent == null || takes.Sent.Read);
        Console.WriteLine("the agent has it");
        until(() => takes.Round.Id != first);
        say("landed " + takes.Round.Id + (takes.Holding ? " holding" : " on " + takes.Current.Id));
        takes.Next();
        pass(0.1);
        say("switched");
        takes.Answer("more", "and let me dodge");
        until(() => takes.NeedsRestart != null);
        say("waiting for a restart with " + takes.NeedsRestart + ", still on " + takes.Round.Id);
        until(() => File.Exists(Path.Combine(project, "restart")));
        takes.Stop();
        say("stopped");

        // Play mode again, now with the new code.
        dials = new TakesRegistry();
        freeze = dials.AddDial(TakesSpec.Number("hitstop_ms", 0, 0, 250), 0f, TakesSpec.ToFloat);
        shake = dials.AddDial(TakesSpec.Number("shake_px", 0, 0, 24), 0f, TakesSpec.ToFloat);
        sound = dials.AddDial(TakesSpec.Choice("sound", "tick", new[] { "tick", "thud" }), "tick", TakesSpec.ToText);
        var dodge = dials.AddDial(TakesSpec.Number("dodge_ms", 0, 0, 400), 0f, TakesSpec.ToFloat);
        takes = new TakesRuntime(project, "Offline", dials);
        takes.Start();
        until(() => takes.Round != null);
        pass(0.3);
        say("restarted " + takes.Round.Id + (takes.Holding ? " holding" : " on " + takes.Current.Id) + " " + dodge.Value);
        takes.Next();
        pass(0.1);
        say("switched " + dodge.Value);
        takes.Answer("use");
        pass(0.5);
        takes.Stop();
        say("stopped " + dodge.Value);
    }
}
