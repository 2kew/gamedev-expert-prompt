# Install Game Dev Translator in a game

## Mentor only

For a portable setup, copy the [skill folder](../skills/gamedev-translator) into your client's supported skills directory. The instructions work alone, with no Python dependency. For a project that reads `AGENTS.md`, you can instead use Python 3.10 or newer from the full checkout.

```sh
python install.py "../My Game" --skill-only --dry-run
python install.py "../My Game" --skill-only
```

This adds a managed instruction block and copies the skill, its display metadata, license, checksum manifest and Godot ignore marker under `tools/game-dev-translator/`. Start a new session. To add the optional catalog, labs and scripts later, omit `--skill-only`. Using the flag on a full installation refreshes only the mentor files and instructions and leaves the other tools in place.

## Full local tools

Use Python 3.10 or newer. From the extracted translator folder or repository, point the installer at an **existing game root**. For example, if the translator and game folders sit side by side, run

```sh
python install.py "../My Game"
```

Use `python3` if needed. Add `--dry-run` to preview file changes without writing anything. The installer works offline and leaves global settings, editor plugins and package environments alone.

Use a trusted local checkout and game folder. Keep both stable during installation. The installer rechecks directories before writing, but another process could still swap paths between checks. UNC paths and linked installation paths are unsupported.

Start with a clean translator folder. If another tool left compiled Python caches in that folder, move the old installation aside before a fresh install. A stale unchecked bytecode cache can change which code Python runs.

## Try it

Open the game folder in a new agent session. Ask *“I want my character to land heavily but keep running at full speed. Which mechanics should I compare? Leave the code alone.”* Look for a distinction between a visible landing pose and a change to velocity.

To check a full installation yourself, run this from the **game root**.

```sh
python tools/game-dev-translator/gamedev.py graph landing-recovery
```

You can also open `tools/game-dev-translator/index.html` in a browser.

## What changes

- The installer appends a marked block to the game's UTF-8 `AGENTS.md`, creating the file if needed. If your agent reads another file such as `AGENTS.override.md` or `CLAUDE.md`, copy the block there. See [agent setup](agent-access.md) for other clients.
- `tools/game-dev-translator/` gets the lookup scripts, reviewed data, vocabulary, skill, guides, browser tools, license and a file of checksums named `.translator-install.json`. Keep that file with the installation. An empty `.gdignore` keeps Godot from importing the folder.
- Only named files in `install.py` are copied. The private research queue, model cache, virtual environment, Git history and unrelated files stay behind. Keep the tools folder out of game exports.

## Update or remove

Run the same command from a newer download or checkout. The installer restores missing files and updates unchanged copies. It checks for conflicts before writing, leaves other files alone and never deletes retired files. Unchanged game evidence withdrawn from the source is renamed with a `.retired` extension so it stops appearing in search. Edited files are preserved and reported. If interrupted during a write, rerun the command from the same checkout.

Keep extra Python modules, packages and links out of the translator's top-level folder. They can change which code runs during an import, so the installer stops if it finds them. Ordinary notes such as `notes.md` can stay. If the installer rejects a damaged checksum file, restore it from a trusted backup or move the tool folder aside and install a clean copy.

If a file conflicts, save your version outside the installed folder and move the conflicting file out of the way. Retry, then compare your saved version with the update. If you customized the marked instructions, move your additions outside the block and remove the old block before retrying. For a linked folder or file, use a regular directory or file instead.

To uninstall, save any local work in the tool folder, remove `tools/game-dev-translator/`, and delete just the lines from `<!-- game-dev-translator:start -->` through `<!-- game-dev-translator:end -->` in the project's instructions.
