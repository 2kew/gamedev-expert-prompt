"""Offline engine integration suggestions for resolved concepts and static project leads."""

import re
from functools import cache

import gamedev
import project
import vocabulary


UNITY = "https://docs.unity3d.com/6000.0/Documentation/"
GODOT = "https://docs.godotengine.org/en/stable/"
UNREAL = "https://dev.epicgames.com/documentation/en-us/unreal-engine/"


def _guide(domain, components, approach, pitfall, performance, check, url):
    return dict(domain=domain, components=components.split("|"), approach=approach, pitfall=pitfall,
                performance=performance, check=check, url=url)


_UNITY = {
    "hitscan": _guide(
        "combat", "Physics.Raycast|RaycastHit|LayerMask",
        "On a legal shot cast from the view to find the aim point. Cast from the muzzle toward that point with cover and hurtboxes in the mask.",
        "A camera-only ray can hit through cover beside the muzzle. Exclude the shooter's colliders.",
        "Run queries once per accepted shot and record ray counts for bursts.",
        "Peek over a low wall with the muzzle behind it. Confirm the wall blocks the shot.",
        UNITY + "ScriptReference/Physics.Raycast.html"),
    "hitscan2d": _guide(
        "combat", "Physics2D.Raycast|RaycastHit2D",
        "Cast from the weapon socket toward the aim point on each accepted shot. Include solid cover and hurtboxes, then resolve the first eligible collision.",
        "An origin inside the shooter can yield a zero-distance result. Filter the shooter's layer.",
        "Count casts per burst and reuse result storage for piercing shots.",
        "Place an enemy just behind a thin wall and confirm the wall intercepts the shot.",
        UNITY + "ScriptReference/Physics2D.Raycast.html"),
    "ik": _guide(
        "animation", "Animator|OnAnimatorIK|AvatarIKGoal",
        "On a Humanoid rig enable IK Pass on the driving layer. In OnAnimatorIK set each foot's target from its support and ramp the weight with stance.",
        "Cache each plant in the support's local space. A world-space lock slides on a moving platform.",
        "Mask ground probes and skip them when the foot has zero influence.",
        "Walk up stairs onto a moving platform. Watch heel drift, knee extension and release at toe-off.",
        UNITY + "ScriptReference/MonoBehaviour.OnAnimatorIK.html"),
    "duck": _guide(
        "audio", "AudioMixerGroup|AudioMixerSnapshot.TransitionTo",
        "Create normal and dialogue snapshots with separate music and voice groups. Transition on the first voice and restore after the last voice ends.",
        "Count interrupted lines too. One early completion can restore full music over another voice.",
        "Trigger transitions on voice state changes and measure mixer DSP usage during crossfades.",
        "Overlap two lines, interrupt one and verify music recovers only after the remaining line ends.",
        UNITY + "ScriptReference/Audio.AudioMixerSnapshot.TransitionTo.html"),
    "hitstop": _guide(
        "combat", "Animator.speed|Time.unscaledDeltaTime",
        "On confirmed contact cache the attacker's animation speed, set it to zero and restore it on an independent clock. Gate repeated hits separately.",
        "Animator speed only freezes playback. Decide explicitly whether movement and action timers should pause too.",
        "Use one expiry per actor so simultaneous hits cannot stack restoration callbacks.",
        "Land two hits together and interrupt the move. Check playback speed, damage count and the next input.",
        UNITY + "ScriptReference/Animator-speed.html"),
    "shake": _guide(
        "camera", "Camera|Transform.localPosition",
        "Apply a decaying local offset on a lens child after following the target. Expose an intensity slider down to zero.",
        "Adding offsets to the previous shaken position causes drift. Retain an unshaken baseline.",
        "Combine simultaneous impulses into one bounded offset per view.",
        "Stack three impacts, wait for decay and compare the final view with shake disabled.",
        UNITY + "ScriptReference/Transform-localPosition.html"),
    "spatial": _guide(
        "audio", "AudioSource|AudioListener|Spatial Blend",
        "Attach a spatial source to the emitter and audition its rolloff with a moving listener. Add a separate occlusion filter if needed.",
        "A 2D spatial blend can hide changes to distance attenuation.",
        "Compare voice count and DSP usage as distant emitters enter the listening range.",
        "Walk a circle at fixed radius, then double the distance. Compare panning and loudness separately.",
        UNITY + "Manual/class-AudioSource.html"),
    "movement": _guide(
        "movement", "CharacterController|CharacterController.Move",
        "Collect input edges once. Integrate gravity into velocity and pass one combined displacement to Move. Read CollisionFlags.Below after the move.",
        "Move expects a displacement and supplies no gravity. A second call can change the contact result.",
        "Count controller sweeps per step on stairs before adding ground probes.",
        "Log vertical speed and the first grounded frame on a ledge, flat ground and stairs at two frame rates.",
        UNITY + "ScriptReference/CharacterController.Move.html"),
    "body": _guide(
        "movement", "Rigidbody|FixedUpdate",
        "Buffer input until FixedUpdate and apply forces to the existing body there. Track support contacts separately from wall contacts.",
        "Writing the Transform between physics ticks can undo the solver's response.",
        "Check fixed steps per frame and awake body count during a hitch.",
        "Run onto a moving platform and compare contact and takeoff speed with interpolation on and off.",
        UNITY + "ScriptReference/Rigidbody.html"),
    "body2d": _guide(
        "movement", "Rigidbody2D|Collider2D|FixedUpdate",
        "Consume input in FixedUpdate. Apply forces to a dynamic body or use MovePosition for a kinematic step. Filter ground contacts by normal.",
        "A wall contact can renew a jump if every collision counts as ground.",
        "Count active Physics 2D bodies and contact queries during repeated landings.",
        "Slide down a wall, then touch a slope. Only valid support should reset the airborne state.",
        UNITY + "ScriptReference/Rigidbody2D.html"),
    "combat": _guide(
        "combat", "Physics.OverlapSphereNonAlloc|Collider|LayerMask",
        "During active attack ticks query the hurtbox mask, map colliders to owners and remember each owner until the attack resets.",
        "A full results buffer can hide targets. Process only the returned count and detect saturation.",
        "Reuse the collider array and record peak occupancy in a crowd.",
        "Overlap two colliders on one enemy and a second enemy. Verify one hit per owner, then repeat after recovery.",
        UNITY + "ScriptReference/Physics.OverlapSphereNonAlloc.html"),
    "combat2d": _guide(
        "combat", "Physics2D.OverlapCircle|ContactFilter2D|Collider2D",
        "Query the hurtbox layers into a reusable array during active ticks. Deduplicate results by recipient until the swing ends.",
        "The single-result overload can miss a second overlapping target.",
        "Record result count and detect buffer saturation in crowds.",
        "Hit two overlapping enemies, cancel the swing and verify no damage during recovery.",
        UNITY + "ScriptReference/Physics2D.OverlapCircle.html"),
    "graphics": _guide(
        "graphics", "Light|Camera|Lighting window",
        "Confirm the render pipeline for the active quality level. Isolate one light and its shadow settings in a scene with a neutral reference surface.",
        "Baked illumination can remain after a realtime light is disabled. Rebuild the bake when comparing baked changes.",
        "Compare GPU frame time and shadow draws with one shadow caster toggled.",
        "Lock exposure and compare the same camera path past a moving occluder.",
        UNITY + "Manual/Lighting.html"),
    "fog": _guide(
        "graphics", "HDRP Asset|Volume|Fog|Light",
        "In HDRP 17 enable volumetrics in the pipeline and camera frame settings, then add a Fog override and adjust one light's volumetric contribution.",
        "Confirm HDRP first. For URP or Built-in, prototype a depth-faded beam mesh or check an existing renderer feature before changing pipelines.",
        "Limit fog depth and compare GPU time at two volumetric resolutions.",
        "View the beam from the side. Disable only its fog contribution and check that the wall stays lit.",
        "https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@17.0/manual/Volumetric-Lighting.html"),
    "post": _guide(
        "graphics", "Camera|Volume|VolumeProfile",
        "For URP enable camera post-processing, include the Volume layer in the camera mask and isolate one checked override in a test profile.",
        "Check pipeline compatibility first. A higher priority Volume or an unchecked override can mask the change.",
        "Compare GPU pass timings at native resolution and a lower render scale.",
        "Walk through a local Volume boundary in both directions and verify restoration of the global look.",
        UNITY + "Manual/urp/post-processing-in-urp.html"),
    "audio": _guide(
        "audio", "AudioSource|AudioMixer|AudioMixerGroup",
        "Route the source to a dedicated mixer group. Isolate its effect chain and crossfade mixer snapshots for transitions.",
        "A source routed directly to the listener bypasses group effects. Check routing before increasing gain.",
        "Watch active voices and DSP load during overlapping one-shots. Share bus effects where possible.",
        "Solo the group, bypass one effect, then restore the mix and listen for clipping and lost dialogue.",
        UNITY + "Manual/AudioMixer.html"),
    "music": _guide(
        "audio", "AudioSource.PlayScheduled|AudioSettings.dspTime",
        "Alternate two AudioSources. Compute the next bar from a shared DSP start time and schedule the incoming clip ahead of that boundary.",
        "Rounding each bar to an Update frame accumulates drift.",
        "Measure decode lead time for streamed clips before shortening the scheduling window.",
        "Record ten transitions during frame hitches and compare downbeat spacing against a click track.",
        UNITY + "ScriptReference/AudioSource.PlayScheduled.html"),
    "ai": _guide(
        "ai", "NavMeshAgent|NavMeshSurface|Physics.Raycast",
        "Check the baked surface and agent type. Gate pursuit on a sight query, store the last seen point and wait for pathPending to clear before testing pathStatus.",
        "An incomplete path can stop short of the target. Give search and arrival distinct exits.",
        "Stagger sight checks and call SetDestination only after meaningful target movement.",
        "Hide behind cover, then move across a disconnected island. Verify search ends without endless repathing.",
        UNITY + "ScriptReference/AI.NavMeshAgent.html"),
    "animation": _guide(
        "animation", "Animator|Animator Controller|OnAnimatorMove",
        "Drive blend parameters from measured motion. For root-driven clips route Animator.deltaPosition through the motor in OnAnimatorMove.",
        "Let one system own displacement. Check Apply Root Motion, transition exit times and interrupted clips.",
        "Profile Animator evaluation with distant characters culled. Preserve gameplay updates for hidden actors.",
        "Interrupt a stride and compare capsule travel against foot placement through the blend.",
        UNITY + "Manual/class-Animator.html"),
    "camera": _guide(
        "camera", "Camera|LateUpdate|Physics.SphereCast",
        "Follow the settled target in LateUpdate. For a chase rig sweep from pivot to desired lens position, shorten on collision and ease back on release.",
        "Exclude the player layer and allow clearance for the near plane. Check for a second camera writer.",
        "Restrict obstruction tests to blocking layers and count queries per active camera.",
        "Orbit a pillar and reverse sharply near a wall. Check clipping, jitter and recovery time.",
        UNITY + "ScriptReference/Camera.html"),
    "networking": _guide(
        "networking", "NetworkObject|NetworkBehaviour|NetworkVariable",
        "If using Netcode for GameObjects 2.4, validate requests on the server and publish durable state through a NetworkVariable. Initialize views in OnNetworkSpawn.",
        "A transient RPC alone leaves a late joiner without current state. Confirm the installed netcode package and authority model.",
        "Measure bytes per tick and dirty only values that changed.",
        "Join after a change, then issue simultaneous requests from two clients and compare the final state on both.",
        "https://docs.unity3d.com/Packages/com.unity.netcode.gameobjects@2.4/manual/basics/networkvariable.html"),
    "vfx": _guide(
        "vfx", "ParticleSystem|ParticleSystemRenderer",
        "Choose local or world simulation space in Main, then set the emission burst, lifetime and Max Particles together.",
        "A pooled emitter may resume with stale particles. Clear on reuse and let intended trails finish first.",
        "Inspect transparent overdraw at peak overlap and reduce screen coverage before cutting the burst.",
        "Fire twice from a moving socket, then reuse the emitter elsewhere and check for stray particles.",
        UNITY + "Manual/PartSysMainModule.html"),
    "materials": _guide(
        "materials", "Renderer|Material|Shader",
        "Check the shader and texture inputs on a shared reference material. For an instance-only edit cache the Renderer.material instance and manage its lifetime.",
        "Editing sharedMaterial can affect every renderer using the asset.",
        "Track material count and draw calls across repeated spawns. Reuse variants with identical parameters.",
        "Change one of two identical props under fixed lighting, then despawn it and verify the other stays unchanged.",
        UNITY + "ScriptReference/Renderer-material.html"),
    "systems": _guide(
        "systems", "ScriptableObject|MonoBehaviour",
        "Store rule defaults in a ScriptableObject asset. Let a session component own mutable values and notify consumers after a valid transition.",
        "Mutating a shared asset can leak one player's state into another session.",
        "Share definitions across instances and profile allocations during repeated state changes.",
        "Run two consumers of one definition, reset one and check the other's state.",
        UNITY + "ScriptReference/ScriptableObject.html"),
    "ui": _guide(
        "ui", "UI Toolkit|UIDocument|VisualElement",
        "For UI Toolkit bind a view to state changes and set keyboard focus when opening and closing a panel.",
        "Re-enabling a view can register the same callback twice. Pair registration with teardown.",
        "Profile layout rebuilds when text changes and reuse repeated elements.",
        "Navigate without a pointer, resize the view and reopen it. Verify one action per activation.",
        UNITY + "Manual/UIToolkits.html"),
    "tools": _guide(
        "tools", "Unity Profiler|CPU Usage|Memory",
        "Capture a reproducible action in a development player. Inspect its main-thread timeline and allocations against an idle capture.",
        "Editor overhead and Deep Profiling can change the timing being investigated.",
        "Compare peak frame time and retained memory over repeated runs on target hardware.",
        "Repeat after a clean launch with the same input and confirm the same sample dominates.",
        UNITY + "Manual/Profiler.html"),
}

_GODOT = {
    "hitscan": _guide(
        "combat", "RayCast3D|target_position|force_raycast_update",
        "Aim the muzzle ray using a local target_position. Include cover and enable area collisions for hurtboxes. Refresh after aiming if firing in the same physics step.",
        "The cached collision can belong to the previous aim direction. Exclude the shooter.",
        "Count forced updates during bursts and avoid polling inactive weapons.",
        "Snap between two targets and fire on the turn tick. Verify the new ray and first blocker.",
        GODOT + "classes/class_raycast3d.html"),
    "ik": _guide(
        "animation", "Skeleton3D|SkeletonModifier3D|RayCast3D",
        "In Godot 4.3 or later use a custom SkeletonModifier3D after animation playback. Convert the support target into skeleton space and solve the leg during stance.",
        "Keep the knee bend direction stable and release the foot lock when the support disappears.",
        "Skip probes during swing and cap the number of characters receiving leg corrections.",
        "Stop with each foot on a different tread, then turn and check for knee flips or sliding.",
        GODOT + "classes/class_skeletonmodifier3d.html"),
    "duck": _guide(
        "audio", "AudioEffectCompressor|Audio bus layout",
        "Route speech and music separately. Put a compressor on music, set its sidechain to the dialogue bus and tune threshold, attack and release against quiet speech.",
        "A short release can make music swell between syllables. Check background noise on the speech bus.",
        "Use a single bus compressor and compare DSP load with it bypassed.",
        "Alternate loud and quiet lines, pause briefly and listen for pumping and a clean return to full music.",
        GODOT + "classes/class_audioeffectcompressor.html"),
    "shake2d": _guide(
        "camera", "Camera2D|offset",
        "Apply a decaying impulse to the saved Camera2D offset. Reduce it near room limits and support a zero intensity setting.",
        "Offsets can push the visible view past a camera limit and reveal empty space.",
        "Combine simultaneous hits into one bounded offset per frame.",
        "Trigger shake in a room corner and disable it mid-decay. Verify the original framing returns.",
        GODOT + "classes/class_camera2d.html"),
    "spatial2d": _guide(
        "audio", "AudioStreamPlayer2D|AudioListener2D",
        "Position the player on the emitter. Tune max_distance in pixels and check panning against the active listener.",
        "A listener following the camera can shift the stereo image during camera motion.",
        "Measure simultaneous voices at the densest point in the level.",
        "Cross the emitter in both directions and verify the pan reverses and volume falls smoothly with distance.",
        GODOT + "classes/class_audiostreamplayer2d.html"),
    "hitstop": _guide(
        "combat", "AnimationPlayer|speed_scale",
        "For direct playback cache speed_scale on impact and restore it from an independent timer. If AnimationTree drives the pose, control its playback branch instead.",
        "Freezing a clip alone leaves overlap detection active. Deduplicate damage per attack.",
        "Coalesce simultaneous hits into one expiry per actor.",
        "Interrupt a freeze by changing state. Confirm playback recovers and the overlapping target takes damage once.",
        GODOT + "classes/class_animationplayer.html"),
    "shake": _guide(
        "camera", "Camera3D|h_offset|v_offset",
        "Layer a decaying impulse on the camera's baseline offsets and scale it by the player's shake preference.",
        "Retain the unshaken aiming direction so the visual impulse cannot steer shots.",
        "Combine impulses before sampling noise once per rendered view.",
        "Stack impacts and disable shake mid-decay. Confirm the view returns to its starting offsets.",
        GODOT + "classes/class_camera3d.html"),
    "spatial": _guide(
        "audio", "AudioStreamPlayer3D|AudioListener3D",
        "Place the player at the emitter and check the current listener. Tune unit_size and attenuation before adding room effects.",
        "A hard max_distance can cut off a quiet tail while crossing the boundary.",
        "Compare active voices with distant sources limited to their useful range.",
        "Orbit the source and cross the audible boundary at walking speed. Listen for abrupt cuts.",
        GODOT + "classes/class_audiostreamplayer3d.html"),
    "movement": _guide(
        "movement", "CharacterBody3D|move_and_slide",
        "In _physics_process integrate acceleration into velocity, call move_and_slide once and compare is_on_floor before and after the move.",
        "Godot 4 velocity is speed. Multiplying it by delta a second time makes travel tick-rate dependent.",
        "Count slide collisions before raising max_slides or adding extra floor rays.",
        "Compare travel and landing ticks on flat ground, a slope and a ledge at two physics rates.",
        GODOT + "classes/class_characterbody3d.html"),
    "combat": _guide(
        "combat", "Area3D|CollisionShape3D|area_entered",
        "Filter the attack Area by hurtbox layers. Track overlaps, sample them on active physics ticks and deduplicate by owner per swing.",
        "An enemy already inside when the window opens may produce no new entry signal. Overlap lists update on physics steps.",
        "Limit monitoring to relevant pairs and count callbacks on a dense pack.",
        "Begin a swing inside one hurtbox, enter another and cancel. Verify hit counts before and after cancellation.",
        GODOT + "classes/class_area3d.html"),
    "graphics": _guide(
        "graphics", "WorldEnvironment|Environment|Camera3D",
        "Check the active renderer and camera Environment override. Isolate sky, ambient lighting and post-processing in a test Environment.",
        "A camera-specific Environment can mask the world settings. Feature availability also varies by rendering method.",
        "Compare GPU time at target resolution with each screen effect disabled in turn.",
        "Switch between two cameras looking at the same scene and verify which settings follow the camera.",
        GODOT + "tutorials/3d/environment_and_post_processing.html"),
    "fog": _guide(
        "graphics", "WorldEnvironment|FogVolume|SpotLight3D",
        "On Forward+ enable volumetric fog in the Environment. Start with low global density and localize a patch with FogVolume. Adjust the light's volumetric fog energy.",
        "Mobile and Compatibility lack volumetric fog. Try a translucent beam mesh on those renderers for a localized approximation.",
        "Restrict the fog length and compare GPU time before raising volume depth.",
        "Move the light past a blocker and watch for reprojection trails. Disable its fog energy and verify the wall stays lit.",
        GODOT + "tutorials/3d/volumetric_fog.html"),
    "audio": _guide(
        "audio", "AudioStreamPlayer|AudioServer|Audio bus layout",
        "Route the player to a named bus, insert the effect there and trace sends through to Master. Use a separate bus for dialogue.",
        "Renaming a bus can leave a player falling back to Master. Check routing before adjusting the mix.",
        "Compare effect CPU cost with the bus bypassed and cap simultaneous voices on repeating sources.",
        "Mute just the target bus while dialogue plays, restore it and inspect Master peaks during overlapping events.",
        GODOT + "tutorials/audio/audio_buses.html"),
    "music": _guide(
        "audio", "AudioStreamPlayer|AudioServer",
        "Estimate audible time from playback position plus time since the last mix minus output latency. Derive beat indices from that timeline.",
        "Clamp small backward jumps between mix blocks and explicitly reset the clock on a seek or loop.",
        "Cache the output latency estimate and recheck it after an audio device change.",
        "Compare visual beats to a recorded click track before and after a long frame and a loop boundary.",
        GODOT + "tutorials/audio/sync_with_audio.html"),
    "ai": _guide(
        "ai", "NavigationAgent3D|NavigationRegion3D|CharacterBody3D",
        "After the navigation map synchronizes, set target_position on a goal change. Fetch get_next_path_position each physics step until finished and move the parent body.",
        "The agent computes paths without moving its parent. Reissuing the target every frame can cause oscillation.",
        "Enable avoidance only where needed and stagger target refreshes for crowds.",
        "Block a corridor and then restore it. Check that an unreachable target exits pursuit and a fresh goal resumes travel.",
        GODOT + "tutorials/navigation/navigation_using_navigationagents.html"),
    "animation": _guide(
        "animation", "AnimationPlayer|AnimationTree|AnimationNodeStateMachinePlayback",
        "Keep clips in AnimationPlayer, set AnimationTree parameters and travel between states. For root motion convert the extracted delta to body velocity once per physics step.",
        "Direct playback calls can conflict with an active tree. A shared animation resource can also couple multiple actors.",
        "Compare animation update time for visible and off-screen actors before adding blend layers.",
        "Reverse direction during a transition and verify feet, body travel and state exit on two independent instances.",
        GODOT + "tutorials/animation/animation_tree.html"),
    "camera": _guide(
        "camera", "SpringArm3D|Camera3D",
        "Place Camera3D under SpringArm3D at a pivot on the target. Configure the collision mask, exclusion and margin before adding smoothing.",
        "Including the player collider can retract the arm even in open space.",
        "Restrict the sweep mask and compare physics time with several active views.",
        "Back into a corner, orbit and step away. Confirm unobstructed framing returns without popping.",
        GODOT + "classes/class_springarm3d.html"),
    "camera2d": _guide(
        "camera", "Camera2D|position_smoothing_enabled",
        "Set room limits and drag margins on the active Camera2D. Tune smoothing after the margins work and reset smoothing on teleports.",
        "The node position can differ from the actual screen center while smoothing or clamped.",
        "Read get_screen_center_position for diagnostics instead of recomputing camera bounds per sprite.",
        "Reverse at a room edge and teleport across rooms. Check the visible center on the next frame.",
        GODOT + "classes/class_camera2d.html"),
    "networking": _guide(
        "networking", "MultiplayerAPI|MultiplayerSpawner|MultiplayerSynchronizer",
        "In a server-authoritative scene validate RPC senders against the controlled actor. Spawn through MultiplayerSpawner and synchronize durable properties.",
        "RPCs rely on matching NodePaths. Verify stable names and authority on every peer before accepting input.",
        "Limit replicated properties and visibility per peer. Compare bandwidth at two synchronization intervals.",
        "Connect a late peer, move one actor and disconnect its owner. Check spawn count, authority and final state.",
        GODOT + "tutorials/networking/high_level_multiplayer.html"),
    "vfx": _guide(
        "vfx", "GPUParticles3D|ParticleProcessMaterial",
        "Set amount, lifetime and local_coords for one burst. Fit the visibility bounds to its full motion and explicitly restart on retrigger.",
        "An undersized visibility box can make a still-visible trail disappear near the screen edge.",
        "Compare GPU time with less particle coverage and a smaller amount in the busiest view.",
        "Trigger at the screen edge while moving the emitter and verify the last particles remain visible until expiry.",
        GODOT + "classes/class_gpuparticles3d.html"),
    "materials": _guide(
        "materials", "MeshInstance3D|StandardMaterial3D|ORMMaterial3D",
        "Check UVs, normal orientation and roughness under a moving light. With an ORM texture map occlusion to red, roughness to green and metallic to blue.",
        "Duplicate a shared material resource before changing a single object's appearance.",
        "Compare texture memory and draw cost for packed maps versus separate inputs.",
        "Rotate a light over two test props and change only one roughness value. Compare highlight width.",
        GODOT + "tutorials/3d/standard_material_3d.html"),
    "systems": _guide(
        "systems", "Resource|Node|signal",
        "Author rule parameters as a Resource. Keep session state on the owning Node and emit a signal after each accepted transition.",
        "Loaded Resources can be shared. Mutating defaults can affect another scene instance.",
        "Reuse immutable Resources and inspect node count after repeated scene changes.",
        "Instance two scenes using the same definition, reset one and compare state.",
        GODOT + "tutorials/scripting/resources.html"),
    "ui": _guide(
        "ui", "Control|Container|focus_neighbor",
        "Lay out Controls in Containers and set focus neighbors for controller navigation. Return focus when closing a modal.",
        "A decorative Control with a blocking mouse filter can intercept clicks meant for another Control.",
        "Check redraw and layout time while updating text only when values change.",
        "Switch between mouse and keyboard, resize the viewport and check the focused Control remains visible.",
        GODOT + "classes/class_control.html"),
    "tools": _guide(
        "tools", "Debugger|Profiler|Monitors",
        "Reproduce one event with the profiler recording. Select a spike and separate script self time from physics and frame time.",
        "Inclusive function times overlap. Summing parent and child samples can count the same work twice.",
        "Compare peak script time and node counts over several scene reloads.",
        "Reopen the scene and repeat the trigger with the suspected system disabled. Confirm whether the spike follows it.",
        GODOT + "tutorials/scripting/debug/the_profiler.html"),
}

_UNREAL = {
    "hitscan": _guide(
        "combat", "Line Trace By Channel|FHitResult",
        "Trace from the reticle to obtain an aim point, then trace from the muzzle to that point on a weapon channel. Resolve the first blocking hit.",
        "Set cover to Block on the weapon channel. A camera trace alone can fire through nearby cover.",
        "Count traces per shot and restrict complex collision to hits needing surface detail.",
        "Aim over a barricade with the muzzle still hidden. Verify the barricade receives the hit.",
        UNREAL + "traces-in-unreal-engine---overview"),
    "ik": _guide(
        "animation", "Animation Blueprint|Two Bone IK|Effector Location",
        "Trace from each foot toward the ground and feed support targets into Two Bone IK after the base pose. Weight the correction by the planted phase.",
        "Match effector and joint target spaces. A mismatched knee target can flip the leg during turns.",
        "Limit the skeletal control by LOD and count ground traces for distant actors.",
        "Turn on uneven stairs and check knee direction, ankle reach and release on lift-off.",
        UNREAL + "animation-blueprint-two-bone-ik-in-unreal-engine"),
    "duck": _guide(
        "audio", "Sound Class|Sound Mix|Audio Component",
        "Group music under a separate Sound Class. Push a mix that lowers this class on the first speech event and pop it after the final active voice ends.",
        "Handle cancelled speech and level transitions so a mix cannot remain active indefinitely.",
        "Track active mix changes under rapid dialogue and avoid pushing an adjustment every tick.",
        "Skip a line mid-fade and start another. Check voice gain stays steady and music returns exactly once.",
        UNREAL + "sound-classes-in-unreal-engine"),
    "hitstop": _guide(
        "combat", "Anim Instance|Montage Pause|Montage Resume",
        "On a confirmed hit pause the specific attack montage. Schedule a guarded resume outside the paused montage and gate damage separately.",
        "An empty montage reference pauses all active montages. Cancel pending resumes when the action changes.",
        "Keep one pending resume per combatant and avoid a world-wide time change.",
        "Interrupt the attack during a freeze. Verify the old montage stays stopped and the next attack plays normally.",
        UNREAL + "BlueprintAPI/Animation/Montage/MontagePause"),
    "shake": _guide(
        "camera", "Camera Shake Base|Player Camera Manager",
        "Author a finite shake pattern with blend-out and start it on the affected local player's camera manager. Scale it by accessibility settings.",
        "Repeated starts can overwhelm aiming. Choose restart or overlap deliberately.",
        "Bound simultaneous shake instances per local player.",
        "Trigger a burst in split-screen and verify the other player stays steady.",
        UNREAL + "camera-shakes-in-unreal-engine"),
    "spatial": _guide(
        "audio", "Audio Component|Sound Attenuation",
        "Assign a Sound Attenuation asset, tune the inner shape and falloff, then add occlusion on an appropriate trace channel.",
        "An unexpected collision response can filter a sound even with a clear line of sight.",
        "Profile occlusion traces across active voices and stagger checks for distant emitters.",
        "Move behind a door without changing distance. Check attenuation and filtering independently.",
        UNREAL + "sound-attenuation-in-unreal-engine"),
    "movement": _guide(
        "movement", "ACharacter|UCharacterMovementComponent",
        "Feed AddMovementInput and apply acceleration, air control and braking in Character Movement. Use movement mode transitions to detect landing.",
        "Moving the actor separately can fight prediction. Account for montage root motion before adding another displacement.",
        "Profile floor sweeps and correction frequency on simulated clients.",
        "Compare horizontal velocity just before and after landing on the server and a client under latency.",
        UNREAL + "understanding-networked-movement-in-the-character-movement-component-for-unreal-engine"),
    "combat": _guide(
        "combat", "Sphere Trace By Channel|FHitResult|Collision channels",
        "Sweep between previous and current weapon socket positions during the hit window. Ignore the owner, filter by trace channel and deduplicate hit actors per attack.",
        "A blocking response can end a multi-trace early. Set explicit overlap and block responses for targets and cover.",
        "Draw traces during development, then measure trace count with debug drawing off.",
        "Sweep through two targets and a wall at low frame rate. Verify no double hits or damage behind cover.",
        UNREAL + "traces-in-unreal-engine---overview"),
    "graphics": _guide(
        "graphics", "Post Process Volume|Camera Component|Post Process Settings",
        "Lock exposure for the comparison, establish an unbound baseline and blend a single local override at higher priority.",
        "Camera overrides and overlapping volumes can hide a change. Check blend weight and each property's override flag.",
        "Compare GPU passes at two screen percentages and the target scalability level.",
        "Cross the volume boundary in both directions, then cut cameras and check the baseline returns.",
        UNREAL + "post-process-effects-in-unreal-engine"),
    "fog": _guide(
        "graphics", "Exponential Height Fog|Volumetric Fog|Spot Light",
        "Enable Volumetric Fog on Exponential Height Fog. Set View Distance around the playable space and tune the light's Volumetric Scattering Intensity.",
        "Temporal reprojection can leave trails behind fast flashes. Test those lights with scattering set to zero.",
        "Compare GPU fog cost with Cast Volumetric Shadow toggled on one light at a time.",
        "Move behind a pillar with fixed exposure. Confirm the beam is occluded when shadows are active and the lit surface remains readable.",
        UNREAL + "volumetric-fog-in-unreal-engine"),
    "audio": _guide(
        "audio", "Audio Component|Sound Class|Sound Mix",
        "Assign related sounds to a child Sound Class. Apply a Sound Mix adjustment for the gameplay state and release it on every exit.",
        "A parent class gain change can also lower dialogue. Check the class hierarchy and active mixes.",
        "Review active voices and concurrency limits while many copies play together.",
        "Interrupt the state mid-fade, restart it and verify music and dialogue return to their original levels.",
        UNREAL + "sound-classes-in-unreal-engine"),
    "music": _guide(
        "audio", "Quartz Clock Handle|Audio Component|Play Quantized",
        "Start a Quartz clock at the track tempo and queue playback for a beat or bar boundary on that clock.",
        "Game-thread notifications can arrive after the audio boundary. Schedule sound on the clock before the transition.",
        "Measure queue lead time under streaming load and leave enough time for the next audio buffer.",
        "Trigger near a bar line during a frame hitch and check the recorded transition against the beat grid.",
        UNREAL + "overview-of-quartz-in-unreal-engine"),
    "ai": _guide(
        "ai", "AIController|Behavior Tree|Blackboard|AI Perception",
        "Write perceived targets and last known locations to separate Blackboard keys. Use decorators with observer aborts to switch between Move To and search.",
        "A stale target key can keep pursuit active after sight is lost. Clear it and give search a timeout.",
        "Prefer perception events to per-frame service traces and profile path requests in a crowd.",
        "Break line of sight and reappear during search. Verify the active branch and target key both change.",
        UNREAL + "behavior-trees-in-unreal-engine"),
    "animation": _guide(
        "animation", "Animation Blueprint|AnimGraph|Blend Space|Anim Montage",
        "Read movement speed and direction into the Animation Blueprint. Drive a locomotion Blend Space and layer actions through a Montage slot.",
        "Check slot placement and Root Motion Mode before blending an action that moves the capsule.",
        "Profile AnimGraph evaluation and skeletal mesh updates at crowd scale.",
        "Interrupt an action while turning. Confirm the pose returns to locomotion without a capsule snap.",
        UNREAL + "animation-blueprints-in-unreal-engine"),
    "camera": _guide(
        "camera", "USpringArmComponent|UCameraComponent",
        "Attach the camera to the Spring Arm socket. Set Target Arm Length, Probe Size and Probe Channel, then tune camera lag.",
        "Check pawn control rotation and rotation inheritance together to avoid applying yaw twice.",
        "Profile collision probes and lag substepping during a frame hitch.",
        "Back into a wall and make a quick turn. Check retraction, near-plane clearance and return to full arm length.",
        UNREAL + "using-spring-arm-components-in-unreal-engine"),
    "networking": _guide(
        "networking", "Replicated Actor|Server RPC|RepNotify",
        "Submit intent through a client-owned actor, validate on the server and replicate the resulting property. Use RepNotify to update remote presentation.",
        "A multicast alone misses late joiners. Wake a dormant actor before changing replicated state.",
        "Measure actor relevancy and update frequency before raising bandwidth limits.",
        "Join late under packet loss and issue competing inputs. Confirm server state and remote views converge.",
        UNREAL + "networking-overview-for-unreal-engine"),
    "vfx": _guide(
        "vfx", "Niagara System|Niagara Emitter|Niagara Component",
        "Expose impact position and intensity as user parameters. Set them before activation and separate spawn, update and renderer work.",
        "Incorrect bounds can cull an effect in view. Verify bounds after changing simulation space.",
        "Measure emitter count and translucent overdraw before switching simulation targets.",
        "Trigger several impacts at the edge of the screen and verify orientation, lifetime and cleanup.",
        UNREAL + "overview-of-niagara-effects-for-unreal-engine"),
    "materials": _guide(
        "materials", "Material Instance|Dynamic Material Instance",
        "Expose scalar, vector and texture parameters on the parent. Create and cache a dynamic instance for the affected mesh slot when runtime changes are needed.",
        "Static switches require compiled variants. Use a scalar for a continuously changing value.",
        "Track shader permutations and instance count while spawning repeated props.",
        "Change one slot on one actor and verify neighboring slots and the parent asset remain unchanged.",
        UNREAL + "instanced-materials-in-unreal-engine"),
    "systems": _guide(
        "systems", "Data Asset|Actor Component",
        "Define reusable rule data in a Data Asset and let an Actor Component validate transitions and own mutable state per actor.",
        "Changing the shared definition can couple unrelated actors. Keep save data separate.",
        "Inspect hard asset references and measure load time before increasing the number of definitions.",
        "Start two actors from one definition, reset one actor and confirm their state is independent.",
        UNREAL + "data-assets-in-unreal-engine"),
    "ui": _guide(
        "ui", "UMG|Widget Blueprint|Player Controller",
        "Create the widget for the owning player. Push state changes to it and restore input mode and focus when the panel closes.",
        "Adding a second copy to the viewport can duplicate callbacks and intercept input.",
        "Compare widget tick and layout time before and after replacing repeated polling with events.",
        "Open and close the panel twice, switch input device and verify gameplay receives the next input once.",
        UNREAL + "umg-ui-designer-quick-start-guide-in-unreal-engine"),
    "tools": _guide(
        "tools", "Unreal Insights|Timing Insights",
        "Trace the smallest repeatable scenario. Correlate Game Thread, Render Thread and GPU tracks around the same slow frame.",
        "A waiting thread can reflect a bottleneck elsewhere. Check preceding tasks and dependencies.",
        "Capture only relevant trace channels and compare against an untraced run.",
        "Repeat in a standalone build and verify the same event precedes the slowdown.",
        UNREAL + "unreal-insights-in-unreal-engine"),
}

# Topic routing is intentionally exact. A phrase such as "weapon bloom" should
# never select post-processing by substring. Unlisted rule topics use systems.
_TOPICS = {
    "movement": (
        "Ground movement", "Traversal", "Contact and collision", "Slopes and surface physics",
        "Jumps and landings", "Landing measurements and movement rules", "Player controls",
        "Vehicle handling", "Racing and other vehicles", "Platforming and acrobatic movement",
    ),
    "animation": (
        "Animation transitions and state changes", "Animation playback and principles",
        "Character gait and balance", "Character skeletons and rig controls",
        "Skin deformation and corrective shapes", "Principles of character animation",
        "Rigging and procedural motion", "Animation timing and keyframes", "Character rigs and posing",
    ),
    "camera": ("Camera views and framing", "Camera behavior", "Cinematic shot composition", "Projecting the game world"),
    "combat": (
        "Fighting game fundamentals", "Fighting game combos and inputs", "Combat timing and hit response",
        "Action RPG combat", "Shooting and ballistics", "Weapon handling",
    ),
    "fog": ("Fog, clouds and participating media",),
    "graphics": (
        "Illuminating arenas and interiors", "Indirect light in changing game worlds",
        "Shadow quality in playable spaces", "Sky and underwater light transport",
        "Light sources and indirect lighting", "Shadows and reflections", "Lighting and atmosphere", "Rendering",
    ),
    "post": ("Camera effects and post-processing", "Image reconstruction and artifacts",
             "Lens and full-screen effects during play", "Reconstructing sharp game frames"),
    "materials": ("Surface materials and shading", "Texture coordinates and filtering", "Art direction and materials",
                  "Light response on game surfaces", "Filtering and sampling game textures", "Texture painting and baking"),
    "vfx": ("Particle behavior and compositing", "Visual effects", "Simulating sparks, smoke and splashes"),
    "audio": ("Audio mixing and playback", "Sound design", "Designing game effects", "Acoustics of game spaces",
              "Locating sounds in play", "Processing game sound effects", "Balancing gameplay mixes",
              "Runtime playback and routing", "Auditioning the game mix"),
    "music": ("Music editing and scheduling", "Adaptive music", "Rhythm game rules", "Scoring gameplay transitions"),
    "networking": (
        "Network updates and message delivery", "Networking and netcode", "Multiplayer modes",
        "Matchmaking and fair play", "Social and community", "Multiplayer state replication",
        "Game packet transport", "Game server hosting and worlds",
    ),
    "ai": ("Enemy and companion AI", "Stealth and detection", "Encounter design",
           "Guard senses and memory", "Navigating walkable surfaces", "Steering crowds and followers"),
    "ui": ("HUD and on-screen information", "Menus and interaction", "Onboarding and guidance",
           "Accessibility", "Localization", "Focus and menu navigation", "Game panel layout",
           "Game entry and menu structure", "Controls for game settings", "Accessible navigation and input",
           "Combat and match readouts", "Status messages and waiting screens", "Inventory and shop interactions"),
    "tools": (
        "Measuring frame and load costs", "Optimizing game logic", "Allocating game memory",
        "Game object lifetimes", "Scheduling engine work", "Investigating gameplay failures",
        "Performance", "Rendering performance and memory", "Graphics diagnostics",
        "Level editor tools", "Asset imports and content builds", "Runtime debugging and crash analysis",
        "Testing and quality", "Development tools",
    ),
}

# More specific routes take precedence over topic defaults. Includes reviewed IDs.
_EXACT = {
    "movement": """
        dash dodge-roll landing-recovery planar-speed ground-detection hysteresis pivot-turn
        wall-jump drifting coyote-time jump-buffering input-buffering variable-jump-height
        apex-gravity double-jump corner-correction air-control acceleration deceleration
        input-dead-zone toggle-controls
    """,
    "combat": """
        cooldown stamina hitstun knockback telegraphing active-frames hitbox hurtbox
        invulnerability-frames parry recovery timed-hit nonlethal-resolution slow-motion
        stomp-attack ground-pound fall-damage
    """,
    "hitstop": "hitstop",
    "hitscan": "hitscan",
    "spread": "weapon-bloom",
    "dispersion": "bullet-spread",
    "kick": "recoil recoil-pattern recoil-recovery",
    "pickup": "auto-pickup",
    "camera": """
        camera-dead-zone camera-damping camera-lookahead camera-collision parallax-scrolling
        aim-assist target-lock split-screen
    """,
    "shake": "camera-shake",
    "duck": "audio-ducking",
    "spatial": "spatial-audio distance-attenuation audio-occlusion doppler-effect binaural-audio",
    "music": "adaptive-music",
    "ai": "last-known-position flanking npc-schedule spawn-budget adaptive-pacing dynamic-difficulty",
    "animation": "animation-blending root-motion animation-cancel state-machine",
    "ik": "foot-ik foot-locking",
    "networking": "cooperative-play asymmetric-co-op ping-system quick-chat network-condition-simulation",
    "fog": "volumetric-lighting volumetric-fog light-shafts",
    "post": """
        bloom color-grading vignette film-grain chromatic-aberration tone-mapping ambient-occlusion
        temporal-anti-aliasing screen-space-reflections
    """,
    "materials": "emissive-material subsurface-scattering dissolve-effect vertex-displacement hit-flash",
    "ui": "oxygen-meter",
}


@cache
def _index():
    """One compact routing index per process. No game paths or reports are cached."""
    topics = {topic: key for key, names in _TOPICS.items() for topic in names}
    exact = {gamedev._joined(name): key for key, names in _EXACT.items() for name in names.split()}
    routes = {name: (key, "") for name, key in exact.items()}
    try:
        rows = vocabulary.load()
    except gamedev.DataError:
        rows = []  # Reviewed mechanics remain usable with a damaged glossary.
    for row in rows:
        name = gamedev._joined(row["term"])
        route = exact.get(name, topics.get(row["topic"], "systems"))
        routes[name] = (route, row.get("check", ""))
    try:
        terms, _ = gamedev.load(gamedev.DATA_DIR)
    except gamedev.DataError:
        terms = []
    for term in terms:
        name = gamedev._joined(term["id"])
        routes.setdefault(name, ("systems", ""))
        routes.setdefault(gamedev._joined(term["term"]), routes[name])
    return routes


_GUIDES = {"unity": _UNITY, "godot": _GODOT, "unreal": _UNREAL}
_BASELINE = {"unity": "Unity 6.0", "godot": "Godot 4", "unreal": "Unreal Engine 5"}
_KINDS = {
    "graphics": ("rendering",), "animation": ("root-motion", "animation"),
    "movement": ("controller", "root-motion", "mechanic"),
}
_LABELS = {kind: set(names) for kind, names in project.SIGNALS.items()}
_LABELS["rendering"].update(project.RENDERERS.values())
_LABELS["mechanic"] = set(project.MECHANICS)


def _signals(scan):
    """Only accept scanner labels. Neither paths nor arbitrary evidence become prose."""
    return {
        item.get("detail") for item in scan.get("evidence", [])[:project.MAX_EVIDENCE]
        if item.get("detail") in _LABELS.get(item.get("kind"), ())
    }


def _variant(engine, key, signals):
    if key in {"spread", "kick", "dispersion"}:
        trace = _variant(engine, "hitscan", signals)
        guidance = ("Widen the spread angle before firing each successive shot. Use a fixed seed for replays."
                    if key == "spread" else
                    "Randomize each shot direction within a fixed spread cone around the aim axis. "
                    "Use a fixed seed for replays." if key == "dispersion" else
                    "Add recoil after resolving each shot. Decay the kick without undoing deliberate aim.")
        return dict(trace, approach=guidance + " " + trace["approach"],
                    pitfall="Applying both camera kick and muzzle offset can double deflection.",
                    check="Compare a fixed burst and single shots on a marked target at the same distance.")
    if key == "pickup":
        collision = _variant(engine, "combat", signals)
        return dict(collision, domain="systems",
                    approach="Query a collection radius for pickup objects. Claim one item, check inventory "
                             "capacity and remove it only after a successful transfer.",
                    pitfall="Two colliders on one pickup can award it twice. Deduplicate by item identity.",
                    performance="Measure overlap candidates during a sprint through a dense group of pickups.",
                    check="Approach with a full inventory. Free a slot and verify one transfer and one removal.")
    if engine == "unity":
        if signals & {"Rigidbody2D", "OnTriggerEnter2D"} and not signals & {"Rigidbody", "CharacterController"}:
            key = {"movement": "body2d", "combat": "combat2d", "hitscan": "hitscan2d"}.get(key, key)
        elif key == "movement" and "Rigidbody" in signals and "CharacterController" not in signals:
            key = "body"
    if engine == "godot" and key in {"camera", "shake"} and "Camera2D" in signals and "Camera3D" not in signals:
        key += "2d"
    if engine == "godot" and key == "spatial" and "AudioStreamPlayer2D" in signals and "AudioStreamPlayer3D" not in signals:
        key = "spatial2d"
    guides = _GUIDES[engine]
    if key == "post" and (engine != "unity" or signals & {"HDRenderPipelineAsset", "HDAdditionalCameraData"}):
        key = "graphics"
    guide = guides[key]
    if engine == "godot":
        # These Godot 4 pairs share the integration steps and have separate class pages.
        pair = {"movement": "CharacterBody", "ai": "NavigationAgent", "hitscan": "RayCast",
                "combat": "Area", "vfx": "GPUParticles"}.get(key)
        if (key == "vfx" and signals & {"CPUParticles2D", "CPUParticles3D"}
                and not signals & {"GPUParticles2D", "GPUParticles3D"}):
            node = "CPUParticles2D" if "CPUParticles2D" in signals else "CPUParticles3D"
            return _guide("vfx", node+"|amount|lifetime",
                          "Set emission and lifetime on the CPU particle node. Restart the emitter for a new burst.",
                          "A local-space burst may follow the emitter instead of staying at the impact.",
                          "Profile CPU frame time while changing the particle count.",
                          "Move after emission and confirm the last particle vanishes on time.",
                          GODOT+"classes/class_"+node.lower()+".html")
        region2d = key == "ai" and "NavigationRegion2D" in signals
        if pair and (pair + "2D" in signals or region2d) and pair + "3D" not in signals:
            guide = dict(guide, components=[c.replace("3D", "2D") for c in guide["components"]],
                         url=guide["url"].replace("3d.html", "2d.html"))
    return guide


def _context(row, scan, signals):
    engine = row["engine"]
    domain = row["domain"]
    kinds = _KINDS.get(domain, (domain,))
    matches = sorted(label for kind in kinds for label in _LABELS.get(kind, ()) if label in signals)
    if matches:
        row["approach"] = f"Verify the scan leads ({', '.join(matches[:3])}) in the active scene. " + row["approach"]
    if engine == "godot" and domain == "graphics" and signals & {"Mobile", "Compatibility"}:
        row["pitfall"] = "Check the detected rendering method and platform overrides before using Forward+ effects. " + row["pitfall"]
    if engine == "unity" and domain == "graphics" and signals & {"UniversalRenderPipelineAsset", "UniversalAdditionalCameraData"}:
        row["pitfall"] = "The scan suggests URP. Verify the active quality level before following HDRP steps. " + row["pitfall"]
    if domain == "movement" and signals & _LABELS["root-motion"]:
        row["pitfall"] += " Check root motion for a second displacement on the same tick."
    version = scan.get("version")
    if isinstance(version, str) and re.fullmatch(r"[0-9]{1,4}\.[0-9]{1,3}(?:\.[0-9]{1,4}(?:[abfp][0-9]{1,3})?)?", version):
        label = "feature version" if engine == "godot" else "project version"
        row["pitfall"] += f" Verify the {label} {version} against the {_BASELINE[engine]} reference."
    elif scan:
        row["pitfall"] += f" Confirm the editor version before applying {_BASELINE[engine]} guidance."


def advise(engine, concepts, scan=None) -> list[dict]:
    """Return one suggestion per distinct implementation path, in concept order."""
    scan = scan or {}
    engine = (engine or scan.get("engine") or "").lower()
    if engine not in _GUIDES or not concepts:
        return []
    if scan.get("engine") not in (None, "unknown", engine):
        raise ValueError("Engine override conflicts with the project markers.")
    signals = _signals(scan)
    routes = _index()
    result, seen = [], set()
    for concept in concepts:
        route = routes.get(gamedev._joined(concept))
        if not route:
            continue
        key, check = route
        guide = _variant(engine, key, signals)
        path = (key, *guide["components"])
        if path in seen:
            continue
        seen.add(path)
        row = dict(guide, engine=engine, components=list(guide["components"]))
        if check:
            row["check"] = check + " " + row["check"]
        _context(row, scan, signals)
        result.append(row)
    return result
