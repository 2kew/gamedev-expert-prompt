# Compare game feel in Visual Labs

Keep the extracted files together and open [Visual Labs](../labs/index.html). Each experiment runs two versions of a short action locally with the same input, clock and random seed. It opens paused at a useful comparison point or your last saved position. Measurements describe these examples. Your game may use different units or models.

## Try one change

1. Open [Movement](../labs/index.html#movement) and choose **In flight**. The clock pauses at 1.45 seconds. Both couriers started running and jumped at the same time.
2. Choose **Copy A to B** to give both profiles the same settings. This selects B. Lower **Gravity** on B, leaving jump speed and acceleration unchanged.
3. Turn on **Overlays** to trace the two arcs. Choose **Replay from start**, then pause at **In flight** again. Read **Height** under Measurements. A positive **Δ B − A** means B is higher at this instant.
4. Use **Edit A** and **Edit B** to choose which side the sliders and presets affect. Type an exact value into either side’s field. **Reset A** restores the first preset and **Reset B** restores the second. **Swap A/B** exchanges both configurations and histories. Tuning pauses the comparison at the current time.

On a phone, select **A** or **B** above the scene to switch views. Both readings stay visible. Choose an active parameter and use the number field or − and + buttons next to the stage. **Viewing A · Editing B** means the controls affect B while you watch A. Choose **View edited side** or **Stack views** to inspect both settings. **Keep** separately records the version you prefer.

Use the timeline arrows or the **−1** and **+1** buttons to step one simulation tick (1/60 s). The clock rounds seconds for display. Choose a speed and turn **Loop** off to stop at the end. Each experiment remembers speed, loop and stacked view when browser storage is available. Longer seeks rebuild history in small batches. Cancel a seek or choose another time to supersede it. Save becomes available once both sides finish. Leaving the page pauses playback and mutes sound.

## Start with a gameplay question

Try the [fog comparison](../labs/fog.html) to decide how much of a route to hide. For an experiment like [a floaty jump](../labs/index.html?focus=1#movement), a focused link opens the original two presets, a player goal and one thing to try. Choose **Show full controls** to adjust settings or save the comparison. Tuning in this view is temporary. [Agents can match a description and open the example directly](agent-access.md#show-a-feature-as-the-developer-describes-it).

## Pick an experiment

Choose **Browse** and search for a term, effect, control or ID. For example, search for “god rays” or “light-01”. Use a pack filter and page through 12 results at a time. Enter opens the first search match and Escape returns to Browse. The arrow buttons next to Browse step through the filtered list when the selected lab belongs to it. Use **Clear filters** to return to the full list. Share a bare experiment link such as [Light shafts](../labs/index.html#light-01) to share the test without your settings or notes.

The six packs contain 16 experiments each. A missing pack leaves the others available. Restore the extracted files together and reload to retry.

| Pack | First experiment |
| --- | --- |
| [Light](../labs/index.html#light-01) | Adjust sampling along a beam and check the spacing of its bands. |
| [Surface](../labs/index.html#surface-01) | Extend a reflection trace and check how much of the rail appears. |
| [Terrain](../labs/index.html#terrain-01) | Vary noise frequency and count peaks across a slice. |
| [Dynamics](../labs/index.html#dynamics-01) | Change cloth stiffness and compare the strain in a wind vane. |
| [Motion](../labs/index.html#motion-01) | Change the importance of the desired trajectory when choosing a turn. |
| [Image](../labs/index.html#image-01) | Vary the weight of previous frames and check the trail behind a moving edge. |

The nine **Core** shortcuts retain their original links. Use Left and Right on a shortcut to switch between them.

| Lab | A comparison to try |
| --- | --- |
| [Movement](../labs/index.html#movement) | Lower gravity at a fixed jump speed and compare height and airtime. |
| [Combat](../labs/index.html#combat) | Match windup and change hitstop. Look for the first moment the target moves. |
| [Lighting](../labs/index.html#light) | Change bloom, then light radius. Watch the glow and the far shadow edge separately. |
| [Camera](../labs/index.html#camera) | Compare the courier's screen position when the sprint reverses. |
| [Materials](../labs/index.html#materials) | Sweep the same light over two roughness settings and compare highlight area. |
| [Animation](../labs/index.html#animation) | Pause on a step and adjust foot IK. Check the boot's distance from the ground. |
| [Stealth AI](../labs/index.html#ai) | Vary time to alert and check suspicion when the courier reaches cover. |
| [Audio](../labs/index.html#audio) | Choose **Enable sound**, then **Solo A** or **Solo B**. Listen as the bell passes behind the wall. The meters also work muted. |
| [VFX](../labs/index.html#vfx) | Keep the shard count fixed and compare gravity, lifetime and trails. |

Each **How it works** panel explains the model, its limits and related [field guide](../index.html) terms. Use [Motion Lab](../playground/index.html) to control the courier directly, [Games](../profiles/index.html) for examples or [Reference finder](../references/index.html) to investigate a photo or clip.

## Read the difference

The table reports A, B and the signed change B − A. A higher value may be undesirable, for instance a bigger error. **Measured** values come from sampled output, **simulated** values come from a model, and **illustrative** values describe the simplified core examples. A missing reading disables the corresponding difference. Copy A to B to check for equal results.

Open **Measurement settings** for the seed, evaluation grid, actual source sizes, renderer and sample counts. Both sides normally use a 384 × 216 evaluation grid. Resizing the window leaves that grid unchanged. The clock reports actual playback speed after a second. After two seconds of slow playback, the lab reduces display resolution for both sides, then shows fewer synchronized pairs if needed. The evaluation grid and simulation steps stay fixed. If playback still falls behind, it pauses. Step through difficult frames or choose **Start fresh at 256 × 144** to run both sides at the smaller grid. Earlier captures stay intact. When comparing saved runs, check the model revision and render settings first.

On spatial experiments, the **Lens** changes both views together. **Reset camera** restores the authored view. **Calibration** adds gray and white reference patches and suppresses decorative lighting and shadows where supported. It starts enabled for selected lighting and surface tests. See the [stage notes](stage.md) for rendering limits.

If WebGL fails, the comparison pauses and both sides switch to labeled CPU diagrams. These approximate the geometry. Shader effects can disappear, so use **Retry renderer** before drawing conclusions about pixels.
If Canvas 2D is unavailable, Light 15–16 and Image 14–16 show **CPU output samples**. The table and paired meters use the same exposure, blur, palette, dithering and pointer calculations as the Canvas view. Each meter pair runs from zero to the larger displayed reading, or one when both are zero. These are simulated signals. For example, halo pixels count background grid cells that receive at least 0.025 extra linear light before display. The tone ramps stay fixed as you step through time.

Other labs show **CPU input samples** with meters for the active parameter and no output readings. In either view you can edit inputs, seek and step through ticks. Playback and capture are unavailable until Canvas recovers. **Retry renderer** keeps the current tick and settings.

## Keep a comparison

Choose a preferred side under **Keep**. **Save to handoff** pauses at the current frame and records both profiles, their settings and units, the input, seed, tick, model revision, overlay state, measurement and source grids, renderer, fallback status, readings and differences. Add notes to describe what you want to keep. Save more labs to include them in the same handoff.

**Handoff** opens the saved comparisons without changing them. **Restore** runs both sides again from the saved controls. A quality warning identifies unknown or changed renderer settings. **Update handoff** replaces that lab's snapshot and retains its notes. **Remove** deletes the snapshot and notes, leaving the sliders alone. Choose Markdown or JSON, then **Download** or **Copy**. Both exports include notes. If the browser blocks clipboard access, copy the selected preview manually. Use **Send to System designer** to work on a testable change.

Settings and handoffs use local browser storage when available. Sound always starts disabled. If a note fails to save and another tab changes the saved handoff, updates pause. Compare the stored note with your local draft, then choose **Use saved version** or **Save my version**. Export first to keep a copy of the local draft. If you see **Session only**, download your handoff before reloading, navigating away or closing the tab. Keep a downloaded copy when moving the extracted folder or switching browsers.

## Measure playback on your computer

With [the offline Chrome test setup](guide.md), run the following from the repository root.

```sh
node tests/lab-performance.js light-01 light-15 surface-02 terrain-07 dynamics-12 motion-02 image-03 image-09
```

Omit the IDs to measure all 96 new experiments. Allow about 40 minutes for both viewport sizes. Each JSON line records the browser, detected graphics device, evaluation grid, renderer, fallback and pause state. `peakStageBytes` is the peak of [the stage allocation estimate](stage.md) during playback and seeks. `medianFps` is the median of ten one-second counts while `pairedFps` covers the entire timed interval. After two seconds of warmup the script times ten seconds of completed A/B updates, then seeks backward ten times and compares the resulting readings. The 95th percentile for ten seeks is the slowest seek. The update rate measures completed pairs in the desk, without timing the monitor or GPU presentation. Both layouts run in the same desktop browser. A 390 × 844 viewport tests the narrow layout, leaving mobile processor and battery limits untested.

### Reference measurements

On Windows with desktop Chrome 159.0.8154.108 and an NVIDIA GeForce RTX 5080, all 96 new experiments completed both passes at a 384 × 216 evaluation grid. No experiment fell back or paused, and the repeated seeks reproduced the readings. The first run identified slow sampling in Surface 11, Surface 12 and Image 10. These results use a repeat of both layouts for those three after optimization and the original measurements for the other 93.

| Desktop viewport | Median paired updates per second in each experiment | Slowest p95 pair interval | Slowest p95 backward seek | Peak estimated stage allocation |
| --- | ---: | ---: | ---: | ---: |
| 1366 × 768 | 60 | 21.9 ms | 52.2 ms | 8,957,952 bytes |
| 390 × 844 | 60 | 22.2 ms | 44.8 ms | 8,957,952 bytes |

The slowest backward seeks occurred in Image 05. The stage estimate omits browser and driver overhead, mesh buffers, host outputs and other temporary JavaScript allocations. Expect different results on integrated graphics, physical phones or a different evaluation grid.
