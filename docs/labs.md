# Compare game feel in Visual Labs

Keep the extracted files together and open [Visual Labs](../labs/index.html). The nine experiments run locally. Each plays a short, repeatable action twice using the same input, clock and random seed. The measurements describe these examples. Your game may use different units or models.

## Try one change

1. Open [Movement](../labs/index.html#movement) and choose **In flight**. The clock pauses at 1.45 seconds. Both couriers started running and jumped at the same time.
2. Choose **Copy A to B** to give both profiles the same settings. This selects B. Lower **Gravity** on B, leaving jump speed and acceleration unchanged.
3. Turn on **Overlays** to trace the two arcs. Choose **Replay from start**, then pause at **In flight** again. Read **Height** under Measurements. A positive **Δ B − A** means B is higher at this instant.
4. Choose either profile above the scene or use **Edit A** and **Edit B**. The two preset buttons apply to the selected profile. **Reset A** restores the first preset and **Reset B** restores the second. Editing a slider keeps the current time.

On a phone, swipe along the experiment names to reach the other labs. Select A or B above the scene to switch views without restarting. Both measurements stay visible. With a keyboard, Tab to a control and use the arrow keys to change a slider or switch experiments. Left and Right on the timeline step by 0.01 seconds. With reduced motion enabled, each lab opens paused on an event. Leaving the page pauses playback and mutes sound.

## Pick an experiment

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

Each **Try this** panel links to relevant [field guide](../index.html) entries. Use [Motion Lab](../playground/index.html) to control the courier directly or [Reference finder](../references/index.html) to investigate a photo, clip or game.

## Keep a comparison

**Save to handoff** pauses at the current frame and records both profiles, their settings and units, the input, seed, time, overlay state, measurements and differences. Add notes to describe what you want to keep. Save more labs to include them in the same handoff.

**Handoff** opens the saved comparisons without changing them. **Update handoff** replaces that lab's snapshot and retains its notes. **Remove** deletes the snapshot and notes, leaving the sliders alone. Choose Markdown or JSON, then **Download** or **Copy**. If the browser blocks clipboard access, copy the selected preview manually.

Settings and handoffs use local browser storage when available. Sound always starts disabled. If a note fails to save and another tab changes the saved handoff, updates pause. Compare the stored note with your local draft, then choose **Use saved version** or **Save my version**. Export first to keep a copy of the local draft. If you see **Session only**, download your handoff before reloading, navigating away or closing the tab. Keep a downloaded copy when moving the extracted folder or switching browsers.
