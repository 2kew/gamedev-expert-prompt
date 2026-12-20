# Compare a saved Godot scene

Use this local CLI to see how a different zoom or light level looks in your own saved scene. Save your work first. Unsaved editor changes and the state of a running game are unavailable.

**Only run a trusted project with a trusted editor.** The required `--trust-project` switch allows Godot to import assets and execute project code with your account's permissions. The temporary copy is **not a sandbox**. Plugins, native extensions, autoloads and scripts can access the network, run programs and write outside the copy, including to the original project via absolute paths. Use a stable local checkout without concurrent writers.

## Try a comparison

From the translator checkout, use Python 3.10+ and a standalone Godot 4 editor binary that can run by itself when copied. Choose the same version you use for the project. The capture opens a game window briefly and requires a working graphical display. The Windows console launcher and editors that need companion libraries are unsuitable.

```sh
python -I game_preview.py --trust-project --godot "C:/Tools/Godot.exe" --project "../My Game" --scene "res://rooms/Start.tscn" --node "Player/View" --property camera-zoom --value 1.5 --output "../closer"
```

Use a **new directory outside the game** under an existing, private parent. Use a fresh name for each run. Point `--project` at the folder containing `project.godot`. Use forward slashes for a relative `.tscn` or `.scn` path. Give the node path from the scene root, omitting the root name. Use `.` for the root itself.

| Property | Target | Absolute value |
| --- | --- | --- |
| `camera-zoom` | Current `Camera2D` | 0.01–100 on both axes. Try 2 to zoom in. |
| `light-energy` | `Light2D` or `Light3D` | 0–1000. Try 0 to see the scene without that light's contribution. |

For example, switch off the light named `Sun` in the same room.

```sh
python -I game_preview.py --trust-project --godot "C:/Tools/Godot.exe" --project "../My Game" --scene "rooms/Start.tscn" --node Sun --property light-energy --value 0 --frame 30 --output "../sun-off"
```

## Read the result

Compare `baseline.png` and `variant.png`. Check whether the change helps the player, for example whether a closer camera hides an approaching obstacle. The CLI writes `metadata.json` last and prints the same JSON. It records scene and node paths, original and applied values, Godot version, process and physics counters, dimensions, restoration, PNG SHA-256 hashes and whether the PNG bytes differ. Review images and names for private information before sharing.

Godot instantiates the selected scene directly, warms up for `--frame` draws (1–600, default 8) at a fixed 60 fps and renders the root viewport twice synchronously. It changes one allowlisted property in memory for the second draw. After each draw it checks that the same scene and target are still present at the expected path, the selected camera is still current and the property still has the expected value. It restores the original value and checks that neither process nor physics counters advanced. If a check fails, the driver tries to restore the property on the surviving target and rejects the comparison. A deleted target or a terminated process can prevent restoration. To keep a change, review it separately in your own editor.

These checks cannot detect a change that is undone inside a draw. Time-dependent shaders, temporal effects and callbacks on render signals may still differ between draws. A scene that needs a main-menu startup sequence or existing saves may behave differently. An offscreen light or a baked effect may produce identical images. To check for incidental differences, rerun with the original value and a fresh output directory.

## Limits and cleanup

- The CLI copies the project beside the output, skipping `.gamedev`, `.godot`, `.git`, `.hg` and `.svn`. Other files, including private files, may be copied. It rejects linked files, symlinks, Windows reparse points and special files encountered during the copy. It allows 20,000 entries, 32 directory levels and 512 MiB total project data, plus up to 512 MiB for the editor and 64 MiB per result image. Allow extra disk space for imports and caches.
- Before launching Godot the CLI checks the copied `project.godot` (UTF-8, up to 4 MiB). It rejects feature overrides such as `config/custom_user_dir_name.windows`, `config/use_custom_user_dir.debug` and feature-specific file logging settings. It also rejects `project_settings_override`, root-level `override.cfg`, `project.binary`, `godot.pck` and `godot.exe.pck`. This conservative text check can also reject comments, quoted escapes and Unicode escapes. Use a trusted plain source checkout for comparison.
- Godot imports the copy headlessly, then runs the capture with dummy audio. Portable mode redirects editor data. The CLI sets a disposable `user://` directory in the copied settings before import and verifies its marker before loading the scene. Import tools and autoloads can run before the marker check. Project code can still change settings or access real saves directly. Temporary directories are cleaned up on normal exit and handled failures. Forced termination can leave temporary data behind.
- The CLI disables Godot file logging in the copy and limits combined stdout and stderr to 1 MiB per process. Excess output, a reported engine error or a nonzero process exit fails the run. The CLI does not echo engine messages. For details, diagnose the scene separately in your trusted editor. These limits do not constrain files written by scripts or plugins.
- Before creating the output directory the CLI checks the report fields, requested property and applied value. Both images must match the reported dimensions and pass PNG chunk, checksum, compressed data and scanline checks. Supported captures are non-interlaced 8-bit RGB or RGBA, up to 16,384 pixels per side and 256 MiB of decompressed scanlines per image. Text, EXIF and unknown ancillary chunks are rejected. The checks cannot establish which content was actually drawn.
- `--timeout` sets a shared deadline for the editor version check, import and capture (default 60 seconds, maximum 300). It covers the Godot processes only. It cannot control programs launched by trusted game code. A nonzero exit means the comparison failed. Discard incomplete output and choose a fresh directory for a retry.

## Reproduce the fixture

The [tests](../tests/test_game_preview.py) create a 320 × 180 room with a moving arrow, a `Camera2D` and a `DirectionalLight2D`. Run the command below in PowerShell with your standalone editor. Without the environment variable, the native tests are skipped.

```powershell
$env:GODOT_PREVIEW_EXE = (Resolve-Path "C:/Tools/Godot.exe").Path
python -B -m unittest discover -s tests -p test_game_preview.py -v
```

The native tests render zoom 2, energy 0 and unchanged zoom 1, check matching baselines, SHA-256 hashes and untouched source bytes and timestamps, then try a wrong node type. Render callbacks also change zoom, switch the current scene, rename the camera or delete it during capture. The tests verify rejection and check restoration whenever the camera survives. All fixtures and results are disposable.
