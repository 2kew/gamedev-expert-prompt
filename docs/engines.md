# Choose an engine implementation

Use a resolved glossary name or a reviewed mechanic ID. The optional [local project scan](project.md) can identify a likely integration point. Advice works offline and never opens a URL or launches an editor.

```python
import engines
import project

scan = project.inspect_project("../My Game")
for suggestion in engines.advise(None, ["Foot IK", "landing-recovery"], scan):
    print(suggestion["domain"], suggestion["components"])
    print(suggestion["approach"])
    print(suggestion["check"])
    print(suggestion["url"])

# Without a project, select the engine explicitly.
audio = engines.advise("godot", ["audio-ducking"])
```

`engines.advise(engine, concepts, scan=None)` returns a list of dictionaries in input order. Choose `unity`, `godot` or `unreal`. Passing `None` uses the scan's engine. A known conflicting project marker raises `ValueError`. An unknown engine or an empty selection gives an empty list. Unrecognized concepts are skipped.

| Field | How to use it |
| --- | --- |
| `domain`, `engine` | Identify the system and engine. |
| `components` | Find these components, classes or settings in the editor. This is a list of strings. |
| `approach` | Try one integration path and confirm any matching scan labels against the active object. |
| `pitfall` | Check a likely failure, version assumption or renderer constraint. |
| `performance` | Measure the suggested cost on the target device. |
| `check` | Exercise the behavior and the integration together. |
| `url` | Open a relevant official reference for the proposed approach. |

All fields except `components` are strings. Each distinct combination of route and component list appears once. If several concepts share a path, the first supplies the glossary check. Exact routes distinguish cases such as weapon bloom and post-processing bloom. Broader terms use the glossary topic. Specialized terms without a dedicated integration use a general data and state suggestion. For example, a behavior tree sequence needs a rule for retaining the active child. Navigation settings alone cannot implement that rule. Rules such as a mulligan fall back to engine-specific data and state ownership with the term's playtest. These are implementation suggestions. Keep the individual glossary entries or mechanic brief for the full behavior and constraints.

The catalog index is built once per Python process. Restart a long-running caller after updating the bundled vocabulary. The index does not store scans, paths or source text.

## Verify the target version

| Reference baseline | Examples and checks |
| --- | --- |
| Unity 6.0 | Check whether the active character uses [CharacterController.Move](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/CharacterController.Move.html) or [Rigidbody2D](https://docs.unity3d.com/6000.0/Documentation/ScriptReference/Rigidbody2D.html). Check installed packages before trying [HDRP 17 volumetric lighting](https://docs.unity3d.com/Packages/com.unity.render-pipelines.high-definition@17.0/manual/Volumetric-Lighting.html) or [Netcode for GameObjects 2.4](https://docs.unity3d.com/Packages/com.unity.netcode.gameobjects@2.4/manual/basics/networkvariable.html). |
| Godot 4 | Confirm the editor and export renderer. [Volumetric fog](https://docs.godotengine.org/en/stable/tutorials/3d/volumetric_fog.html) requires Forward+. For [SkeletonModifier3D](https://docs.godotengine.org/en/4.3/classes/class_skeletonmodifier3d.html) check for 4.3 or newer. Stable documentation can move ahead of the project's feature version. |
| Unreal Engine 5 | Choose the project's version in the documentation. Check [Character Movement](https://dev.epicgames.com/documentation/en-us/unreal-engine/understanding-networked-movement-in-the-character-movement-component-for-unreal-engine), [Animation Blueprints](https://dev.epicgames.com/documentation/en-us/unreal-engine/animation-blueprints-in-unreal-engine) and [Niagara](https://dev.epicgames.com/documentation/en-us/unreal-engine/overview-of-niagara-effects-for-unreal-engine) in the editor when binary assets own the behavior. |

The scan supplies leads from selected text files. It cannot establish active scenes, installed packages, runtime authority, platform overrides or the absence of a system. Mixed projects can contain both 2D and 3D implementations. Verify the suggested components before editing, especially when the scan reaches a limit.
