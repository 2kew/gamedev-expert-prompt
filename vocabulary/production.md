# Animation, audio, networking and production tools vocabulary

Baseline suggestions only. Check the fit before building.

## Animation timing and keyframes

| Term | What someone might ask for |
| --- | --- |
| Dope sheet | Show all the pose timings together so I can move the blink earlier. |
| Graph editor | Let me edit the curve of the wrist rotation over time. |
| Stepped interpolation | Hold each pose until the next key while I block out the punch. |
| Broken tangents | Let me adjust the curve after the bounce without changing the incoming slope. |
| Auto keying | Add a key at the current frame whenever I move the wrist. |
| Onion skinning | Show faint copies of the previous and next drawings around this one. |
| Motion path | Trace the arc of the sword tip through the swing. |
| Time remapping | Stretch the pause at the top of the swing without changing the poses. |
| Animation baking | Save the motion on every frame so it survives export without the rig controls. |
| Keyframe reduction | Remove redundant keys from the recording while preserving the hand motion. |

## Character rigs and posing

| Term | What someone might ask for |
| --- | --- |
| Bind pose | Show the original pose used when the model was attached to its skeleton. |
| Forward kinematics | Let me pose the arm by rotating the shoulder, elbow and wrist in order. |
| IK/FK matching | Stop the arm popping when I switch from hand placement to joint rotations. |
| Space switching | Let the hand follow the steering wheel, then move independently when released. |
| Twist bone | Spread the wrist rotation along the forearm so the sleeve stops pinching. |
| Joint limits | Stop the elbow bending backwards when I drag the hand too far. |
| Driven keys | Let one slider curl all the fingers through poses I define. |
| Pose library | Save these hand grips so I can reuse them across shots. |
| Pose mirroring | Copy the left arm pose onto the right arm with the angles flipped. |
| Viseme | Use the same closed mouth shape for the sounds M, B and P. |

## Audio mixing and playback

| Term | What someone might ask for |
| --- | --- |
| Noise gate | Silence the microphone hiss in the gaps between spoken lines. |
| High-pass filter | Cut the low rumble from the dialogue without losing the consonants. |
| Parametric equalizer | Let me narrow the band of frequencies I cut around that whistle. |
| Peak limiter | Set a ceiling on sudden loud peaks when several explosions overlap. |
| Audio clipping | Loud hits sound distorted and the waveform has flat tops. |
| Phase cancellation | The bass nearly disappears when I combine the left and right channels. |
| Reverb send | Let each instrument feed a different amount into the same room effect. |
| Wet/dry mix | Let me balance the original voice against the processed version. |
| Mix snapshot | Recall the pause menu volume and filter settings together. |
| Voice virtualization | Keep inaudible engines advancing silently so they resume at the right point. |
| Audio buffer underrun | I hear clicks whenever the game runs out of sound samples to play. |

## Music editing and scheduling

| Term | What someone might ask for |
| --- | --- |
| Loop points | Play the intro once and repeat only the section between these two markers. |
| Pre-roll | Start playback two bars before the edit so I can hear the lead-in. |
| Pickup notes | Let the melody start just before the first downbeat of the new section. |
| Exit cue | Mark where the next section should take over while the last chord rings out. |
| Reverb tail | Let the echo of the final bell decay after the track stops. |
| Sample-accurate scheduling | Start both drum tracks on the same audio sample even if a frame runs late. |
| Time stretching | Speed up the song without making the singer sound higher. |
| Pitch shifting | Raise the melody an octave without changing how long it lasts. |

## Network updates and message delivery

| Term | What someone might ask for |
| --- | --- |
| Server tick rate | How many times a second does the server advance the simulation? |
| Snapshot rate | Send world updates less often while keeping the server simulation at full speed. |
| Round-trip time | Measure how long a message takes to reach the server and come back. |
| Packet loss | How many of the thousand updates the server sent went missing? |
| Packet reordering | An older position update arrived after a newer one. |
| Sequence number | Number each update so we can tell which arrived out of order. |
| Acknowledgment | Have the receiver confirm which messages made it through. |
| Reliable ordered delivery | Make sure every lobby change arrives in the order it was sent. |
| Head-of-line blocking | One missing message is holding up later messages that already arrived. |
| Network dormancy | Stop checking idle doors for changes until something wakes them up. |
| Position quantization | Send coordinates rounded to centimeters to fit them into fewer bits. |
| Clock synchronization | Keep the client's clock from drifting away from the server's time. |
| Relay server | Route messages through an intermediary when the two players cannot connect directly. |

## Level editor tools

| Term | What someone might ask for |
| --- | --- |
| Transform gizmo | Give me arrows and rings to move and rotate the selected prop. |
| Grid snapping | Move walls in fixed increments so the corridor pieces line up. |
| Vertex snapping | Drag this roof corner exactly onto the matching corner of the wall. |
| Surface snapping | Make props stick to the hillside as I drag them around the editor. |
| Pivot editing | Move the door's rotation point from its center to the hinge. |
| Selection lock | Keep this chair selected even when I accidentally click the floor. |
| Multi-object editing | Change the volume on all selected speakers at once. |
| Prefab override | Make only this lamp taller while keeping other changes linked to the original. |
| Spline editor | Let me bend the road by dragging a few handles along its length. |
| Play in editor | Start testing from this room without launching a separate build. |

## Asset imports and content builds

| Term | What someone might ask for |
| --- | --- |
| Import preset | Apply the same scale and axis settings to every incoming model. |
| Asset reimport | Refresh this model from its source file without breaking existing placements. |
| Reference viewer | Show me which maps use this door before I delete it. |
| Circular dependency | These two packages each need the other one to load first. |
| Asset cooking | Convert the source assets into formats the target console can load. |
| Incremental build | Rebuild just the changed files and everything that depends on them. |
| Derived data cache | Let artists reuse processed assets so each workstation skips the same conversion. |
| Asset bundle | Package the winter costumes together so players can download them separately. |
| Build manifest | List the files and versions that went into this release. |
| Delta patch | Download only the parts of this large file that changed since yesterday. |

## Runtime debugging and crash analysis

| Term | What someone might ask for |
| --- | --- |
| Conditional breakpoint | Pause inside the update loop only when this enemy's health goes negative. |
| Watchpoint | Stop on the exact instruction that overwrites my score. |
| Call stack | Show me which functions called each other to reach this crash. |
| Symbolication | Turn the addresses in this crash report into function names and line numbers. |
| Crash dump | Save the program's memory and thread state when it crashes for later inspection. |
| Assertion | Check that every item has an owner and fail loudly if that rule breaks. |
| Memory snapshot | Capture which objects are still in memory after I leave the level. |
| Race condition | The final score changes depending on which thread finishes first. |
| Deadlock | The game freezes because two threads are each waiting for the other. |
| Off-by-one error | My loop always skips the very last item in the list. |
| Frame advance | Let me step through the paused simulation one frame at a time. |
