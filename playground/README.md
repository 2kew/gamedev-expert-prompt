# Motion Lab

Open [index.html](index.html) locally in a modern browser. The folder contains the whole game, including its art. No build step, network connection, game engine or Python installation is required.

## Experiments

| I want to feel… | Try this |
| --- | --- |
| A quick descent without losing height | Select Quick fall, copy A to B and confirm. In B change Fall speed. Compare held jumps. |
| More time to line up a jump | Raise Apex hang in one profile. Gravity eases near the top of the arc. |
| A small hop or a full leap from one button | Select Short hop. In comparison, switch between Try tap and Try hold. |
| Heavier landings without slowing | In Land set both braking rates to zero. Adjust Knee bend and Blend time. Normal running and stopping still apply. |
| Braking after big jumps only | Set Low jump recovery to zero. Keep High jump recovery above zero. Watch the speed readout on landing. |
| A steadier camera | Run beyond the first flag. Adjust Camera settings and try turning mid-run. |
| A stronger sword hit | Walk up to a target, face it and press J. Adjust Hitstop or Knockback. Miss once for comparison. |

## What the numbers mean

- **A and B** hold independent complete settings. Changing profiles on the live course returns you to the start. Jump presets replace the five jump-shape values only. Reset in the tuning panel restores the current category. Restart resets gameplay while keeping the two profiles.
- **Run arc** previews a held jump from full running speed to contact on a flat surface. It appears when you stand still. Actual jumps use your current speed, steering, release time and the course geometry. Extreme custom settings can make some gaps unreachable.
- **Compare A & B** runs the same hold or 100 ms tap at each profile's full speed. The simulation uses a 120 Hz fixed step. Playback is slowed to half speed. Each row reports peak rise, airtime and speed leaving recovery. Wider screens also show travel to first contact. Both arcs share one scale. Use Play to return to the course for steering, ledge timing, camera and combat.
- **Landing** uses the magnitude of horizontal speed at takeoff and peak rise above takeoff. Fast starts at 5 m/s and high starts at 1.5 m. The live readout shows speed at contact and at the end of the recovery window. Walk-off falls skip the ordinary jump rules. A valid buffered jump wins over recovery. See [the underlying example](../data/terms/locomotion.json).
- **Persistence** uses browser storage for A, B, the active slot and the run arc toggle. Storage depends on the browser, profile and local file location. A blocked store shows Session only. Moving the folder, using private browsing or clearing site data can lose your settings. Save a brief to keep a portable record.
- **Build brief** copies or downloads a Markdown specification for the selected profile. It includes settings, units, exceptions, reference measurements and catalog IDs. If clipboard permission is unavailable, use the selected text or download button. The playground never sends anything to an agent itself.

## Development

The [simulation](physics.js) drives both the [renderer](scene.js) and the [brief](brief.js). [app.js](app.js) handles profiles, controls, timing and storage. Run the simulation and export tests from the repository root with a recent Node.js installation.

```sh
node --test tests/playground.test.js
```

For a manual check, use a fresh browser profile. Play both slots, compare the tap and hold metrics, then change one slider and reload. Confirm the other slot stayed unchanged. Check that the downloaded brief matches the active slot, including its measured peak and airtime. Repeat with storage blocked and confirm the game still runs.
