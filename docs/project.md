# Check a game's existing implementation

From the translator folder, pass the **game project root** to the offline scanner. Use Python 3.10 or newer.

```sh
python -I project.py "../My Game"
python -I project.py "../My Game" --json
```

After [installation](install.md), run `python -I tools/game-dev-translator/project.py .` from the game root. Use Python's isolated mode (`-I`) for the standalone scanner to keep neighboring files out of the import path. The scanner reads local files without opening the editor, running project code, writing a cache or sending a report anywhere.

## Use the leads

Suppose the player wants a heavy landing while keeping full speed. The report might flag a controller in `Assets/Hero.cs:18`, an animation setting in `Assets/Hero.prefab:42` and a jump buffer in `Assets/Hero.cs:73`.

1. Open those locations and confirm that the current player uses them. Trace who updates velocity on contact.
2. Check whether the active animation moves the character. Even a setting that disables root motion can appear as a match. Try the landing pose without extra braking and measure horizontal speed across contact.
3. Check whether a queued jump should skip the landing pose. Test a normal landing and a jump pressed just before contact.

These are identifier matches. Comments, strings, inactive code and NPCs can produce false positives. Custom names, binary assets such as Blueprints and skipped files can hide a feature. Verify the active scene and runtime behavior before recommending an edit.

For other systems, start with [engine-specific advice](engines.md) and follow the matching evidence back into the project. For example, a Godot project may contain both a `FogVolume` and a `Compatibility` renderer setting. Check which renderer the target platform uses before adjusting fog density. A Unity render pipeline class in a script is a lead only. Check the active pipeline asset at the intended quality level.

## Read the report

`project.inspect_project(path)` accepts a string or `pathlib.Path` and returns the same dictionary as `--json`.

| Field | Meaning |
| --- | --- |
| `engine` | `unity`, `godot`, `unreal`, `threejs`, `bevy` or `unknown`. Missing or multiple recognized root markers give `unknown`. |
| `version` | A recognized version string or `null`. Confirm the editor version separately. |
| `evidence` | Records with `kind`, project-relative `path`, one-based `line` and `detail`. An engine marker refers to the file itself at line 1. Other kinds are `version`, `controller`, `animation`, `root-motion`, `rendering`, `audio`, `ai`, `camera`, `networking`, `vfx`, `materials`, `combat` and `mechanic`. Mechanic leads include a catalog `term_id` for a graph lookup. |
| `warnings` | Uncertainties and scan limits encountered. |
| `guidance` | Suggested integration checks and playtests. |
| `files_scanned` | Files read, including any rejected as binary or invalid UTF-8. |

The scanner looks for Unity's `ProjectSettings/ProjectVersion.txt` and `m_EditorVersion`, Godot's `project.godot` and `config/features`, or a root `.uproject` and its numeric `EngineAssociation`. The Godot value is a feature version. An explicit Godot `renderer/rendering_method` can also yield a fixed `Forward+`, `Mobile` or `Compatibility` label. The scan does not resolve platform overrides. In a repository with several games, point the scan at one game at a time.

Two more root files can provide dependency evidence.

- **Three.js** uses a nonempty string for `three` in a root `package.json` dependency, dev dependency, peer dependency or optional dependency table. An `npm:` alias under that key must also name `three` as its target.
- **Bevy** uses a direct `bevy` dependency in root `Cargo.toml`, including [renamed crates, target tables and workspace declarations](https://doc.rust-lang.org/cargo/reference/specifying-dependencies.html). Automatic detection needs Python 3.11+ for [tomllib](https://docs.python.org/3/library/tomllib.html). On Python 3.10 the scanner warns and still reads Rust sources.

The scanner never runs package managers or follows dependency paths. A declaration may belong to tooling or an inactive target. Both dependency-based results leave `version` null. Check the resolved build separately. CDN imports, lockfiles, nested manifests and source identifiers alone do not select an engine.

An unknown engine is a successful scan. For a homegrown engine, pass `engines.advise("custom", concepts, scan)` explicitly when the root is unknown. See [engine advice](engines.md) for the Python API. Invalid, inaccessible or linked roots raise `ValueError` in Python and exit with status 1 in the CLI. Bad command syntax exits with status 2.

## Scope and privacy

Use a trusted, stable local checkout and a trusted copy of the scanner. The scanner rechecks file links and parent directories before reading. A concurrent change between the check and the read can still redirect it.

The scanner skips symlinks, files with multiple hard links, Windows reparse points, dot-prefixed names, common generated and dependency folders, the `game-dev-translator` folder and common secret or credential names. It reads only the markers above and selected game files, accepting UTF-8 text.

| Priority after markers | Extensions |
| --- | --- |
| Scripts | `.cs`, `.gd`, `.cpp`, `.h`, `.hpp`, `.c`, `.cc`, `.cxx`, `.lua`, `.js`, `.mjs`, `.cjs`, `.jsx`, `.ts`, `.tsx`, `.rs` |
| Scenes and resources | `.tscn`, `.tres`, `.prefab`, `.unity`, `.controller` |
| Shaders and media settings | `.gdshader`, `.shader`, `.shadergraph`, `.hlsl`, `.mat`, `.mixer`, `.anim` |

Output includes relative file names and fixed labels without source excerpts. Names can reveal private information. Treat paths as untrusted data and review reports before sharing.

A scan checks up to 20,000 directory entries through 12 subdirectory levels. It reads at most 512 files, 256 KiB per file and 8 MiB total, prioritizing markers and scripts before scene files. It keeps up to 60 records and shows each gameplay label once per file across up to three files. Follow up manually if the relevant code lies outside those limits.
