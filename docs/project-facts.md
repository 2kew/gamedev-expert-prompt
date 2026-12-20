# Read saved game settings

Use the [project scanner](project.md) first. Pass its result and the same game root to `project_facts.inspect`. Both calls run locally with the Python standard library. Neither opens the editor or runs game code.

```python
import project
import project_facts

root = "../My Game"
scan = project.inspect_project(root)
report = project_facts.inspect(root, scan)
for fact in report["facts"]:
    print(fact["kind"], fact["key"], fact["value"], fact["path"], fact["line"])
for warning in scan["warnings"] + report["warnings"]:
    print(warning)
```

The report contains a list of `facts` and a separate list of `warnings`. Each fact has a `key`, a string, number or boolean `value`, a project-relative `path`, a one-based `line` and a `kind`. Scene properties also have an `owner_line` pointing to their component or resource header. Keep repeated keys. Two cameras can have different settings, and a game can have multiple export presets.

| Kind | What it establishes |
| --- | --- |
| `configured` | A recognized setting or component appears in the saved file. Verify current quality, platform and runtime overrides separately. |
| `inferred` | A Godot main scene UID matched one scene header among the candidates checked. The citation points to the main scene setting. |
| `signal` | A fixed identifier appeared in source. Strings, comments, imports and unused code can match. Check the active code path before using it. |

For example, a configured `physics_ticks_per_second` of 120 and a signal for `_physics_process` suggest checking that callback when tuning a landing. Confirm the player uses it and measure actual behavior before changing any timing.

## Keys and scope

| Source | Keys |
| --- | --- |
| Godot `project.godot` | `startup_scene`, `render_pipeline`, `mobile_render_pipeline`, `physics_ticks_per_second`, `physics_interpolation`, `gravity_2d`, `gravity_3d`, `max_fps`, `viewport_width`, `viewport_height` |
| Godot `export_presets.cfg` | `export_platform` for recognized platform names in preset headers. A preset may be unused. |
| Unity `ProjectSettings` assets | `startup_scene`, `render_pipeline`, `fixed_timestep_seconds`, `max_timestep_seconds`, `time_scale`, `default_screen_width`, `default_screen_height`, `input_handler` |
| Godot and Unity startup scenes | `camera`, `camera_projection`, `camera_fov_degrees`, `camera_enabled`, `light`, `fog_enabled`, `component` |
| Godot scene nodes and embedded environments | `camera_current`, `light_energy`, `light_shadows`, `volumetric_fog_enabled`, `glow_enabled`, `ssao_enabled`, `ssil_enabled` |
| Unity scene components | `camera_orthographic_size`, `light_enabled`, `light_type`, `light_intensity`, `apply_root_motion` |
| Unreal `Config/DefaultEngine.ini` | `startup_scene`, `editor_startup_map`, `target_hardware`, `global_illumination`, `reflections`, `forward_shading`, `bloom_enabled`, `virtual_shadow_maps`, `physics_substepping`, `max_substep_seconds`, `max_substeps`, `gravity_z`, `fixed_frame_rate_enabled`, `fixed_frame_rate` |
| Source across all five engines | `update_loop` |
| Three.js and Bevy source | `camera`, `light`, plus `render_pipeline` for Three.js |

Godot uses the configured main `.tscn` path relative to the root, or checks up to eight scenes already cited by the scan for a matching UID. Unity uses the first enabled scene under `Assets/` in `EditorBuildSettings.asset`. Its graphics setting distinguishes the Built-in default from a Scriptable pipeline reference. Check the actual pipeline asset, quality overrides and build profile in Unity. Unreal preserves the virtual `/Game/…` map name as the value and keeps the editor startup map separate. Hardware class describes a group of devices.

Scene inspection covers direct text declarations only. External resources, instanced scenes, prefabs, binary scenes, Blueprints and runtime changes can alter the result. Check the camera that drives the view, whether a light is enabled and which environment a scene uses. A saved FOV can appear on an orthographic camera. Likewise, check whether fixed frame rate or substepping is enabled before interpreting its numeric setting.

## Limits and privacy

The reader counts LF and CRLF line endings. Unicode separators such as U+2028 and U+0085 stay on the same line. In Godot settings, export presets and scenes, the reader skips multiline strings and recognizes semicolon comments outside double quotes. It tracks escaped quotes and backslashes even on lines too long to report. An unclosed string can hide later settings. Numeric and boolean fields require unquoted values.

Use a trusted, stable checkout. As with the original scanner, invalid or linked roots raise `ValueError`. An unknown or ambiguous engine yields an empty facts list and a warning. The reader skips linked files and directories, hidden or sensitive paths, generated folders, unsupported path characters and invalid text. It rechecks the opened file before reading. Concurrent filesystem changes can still affect results.

There is no second directory walk. Each pass attempts up to 16 paths and reads at most 256 KiB per file, 2 MiB total, keeping up to 64 facts. The reader handles common single-line settings and skips unsupported forms. It checks up to four source paths already cited by the scan, plus `src/main.js`, `src/main.ts` and `main.js` for Three.js or `src/main.rs` and `src/lib.rs` for Bevy. Automatic Bevy recognition requires Python 3.11 or newer. Missing settings stay unknown.

The output contains selected scalar values, fixed labels and paths. Source excerpts, arbitrary setting strings, export credentials and raw UIDs are excluded. File and map names can reveal private details. Treat them as untrusted text and review the report before sharing.
