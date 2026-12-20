#!/usr/bin/env python3
"""Install or update Game Dev Translator in one existing game project."""

import argparse
import hashlib
import json
import re
import stat
import sys
import tempfile
from pathlib import Path

import gamedev
import inline_guide
import vocabulary

ROOT = Path(__file__).resolve().parent
DEST = Path("tools/game-dev-translator")
MANIFEST = ".translator-install.json"
# List public files individually except for the validated, public evidence directory.
FILES = """
.gitignore LICENSE README.md CONTRIBUTING.md PROMPT.md llms.txt assets/icon.svg
studio.py game_memory.py project_facts.py recipes.py diagnostics.py game_preview.py game_preview.gd
agent_benchmark.py research/agent-tasks.json research/agent-pilot.json
mentor_benchmark.py research/mentor-tasks.json docs/mentor-benchmark.md
docs/studio.md docs/game-memory.md docs/project-facts.md docs/recipes.md docs/diagnostics.md docs/game-preview.md docs/agent-benchmark.md
gamedev.py answer.py compose.py project.py vocabulary.py semantic.py translator_mcp.py online.py local_host.py lessons.py teaching.py inline_guide.py
atlas.py research/atlas.json research/arcade.py research/storefront.py engines.py intent.py
designer/index.html designer/designer.js designer/designer.css designer/examples.js designer/model.js
systems.py quality.py profiles.py profiles/games.json evaluate.py evaluate_online.py codex_retrieval.py codex_lookup.py research/design-queries.json research/compound-queries.json research/unseen.json research/features.py
kit/__init__.py kit/__main__.py kit/rules.py kit/ports.py kit/check.py kit/bundle.py
kit/packs/__init__.py kit/packs/_rounding.py kit/packs/motion.py kit/packs/survival.py kit/packs/systems.py
kit/packs/vehicles.py kit/packs/flight.py kit/packs/production.py kit/packs/settlement.py kit/packs/rendering.py
kit/packs/sound.py kit/packs/tactics.py kit/packs/tabletop.py
labs/fog.html labs/fog.css labs/fog.js
labs/index.html labs/labs.css labs/labs.js labs/scenes.js labs/stage.js labs/light.js labs/terrain.js labs/dynamics.js labs/motion.js labs/image.js
references/index.html references/reference.css references/reference.js references/measure.js
proposals.py research.py pipeline.py batches.py intake.py research/games.tsv requirements-agent.txt
skills/gamedev-translator/SKILL.md skills/gamedev-translator/agents/openai.yaml
data/games.json data/graph.json
data/terms/actions.json data/terms/camera.json data/terms/combat.json
data/terms/discoveries.json data/terms/locomotion.json data/terms/movement.json
data/terms/progression.json data/terms/world.json
data/terms/design-action.json data/terms/design-systems.json
data/terms/design-combat.json data/terms/design-strategy.json
vocabulary/README.md vocabulary/action.md vocabulary/systems.md vocabulary/technology.md
vocabulary/platforms.md vocabulary/graphics.md vocabulary/production.md vocabulary/arcade.md vocabulary/specialists.md vocabulary/notes.json vocabulary/cues.json
docs/agent-access.md docs/online.md docs/proposals.md docs/research.md docs/batches.md docs/install.md
index.html web/catalog.js web/guide.js web/guide.css web/handoff.js labs/surface.js profiles/catalog.js profiles/index.html profiles/app.js profiles/profiles.css
playground/README.md playground/index.html playground/app.js playground/brief.js
playground/physics.js playground/scene.js playground/style.css
vocabulary/patterns.md
""".split()
FILES.extend(f"data/terms/design-patterns-{i:02}.json" for i in range(1, 37))
FILES.extend([inline_guide.PAIR_INDEX, *sorted(inline_guide.ASSETS)])
OPTIONAL = ("docs/inline.md", "docs/compose.md", "docs/project.md", "docs/guide.md", "docs/evidence.md", "docs/engines.md",
            "docs/atlas.md", "docs/intent.md", "docs/labs.md", "docs/references.md", "docs/arcade.md", "docs/storefront.md",
            "docs/kit.md", "docs/stage.md", "docs/systems.md", "docs/quality.md", "docs/profiles.md",
            "docs/designer.md")
LEGACY_BLOCK = b"""<!-- game-dev-translator:start -->
For game design and gameplay requests, read
tools/game-dev-translator/skills/gamedev-translator/SKILL.md.
Look up the player's words from tools/game-dev-translator/ and check
the fit against this game's code. Explain choices in player language.
Keep my exceptions, and change the game only when I ask you to build.
<!-- game-dev-translator:end -->"""
LOOKUP_BLOCK = LEGACY_BLOCK.replace(b"game design and gameplay", b"game design, graphics, audio and technical game development")
BLOCK = b"""<!-- game-dev-translator:start -->
For game design, gameplay, graphics, audio and technical game development, read
tools/game-dev-translator/skills/gamedev-translator/SKILL.md.
Help me compare outcomes in chat and refine the one I choose. Check what else
could change in this game. Keep my exclusions. Edit only when asked to build.
<!-- game-dev-translator:end -->"""
SKILL_FILES = ("LICENSE", "skills/gamedev-translator/SKILL.md",
               "skills/gamedev-translator/agents/openai.yaml")


def checked(path):
    """Inspect a single component before descending, including broken links."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Refusing link or reparse point: {path}")
    return info


def read(root, name):
    path = root / name
    for part in Path(name).parts[:-1]:
        root /= part
        info = checked(root)
        if info is None:
            return None
        if not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Expected a directory: {root}")
    info = checked(path)
    if info is None:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise ValueError(f"Expected an unlinked regular file: {path}")
    return path.read_bytes()


def instructions(old):
    try:
        old.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("Expected UTF-8 text in AGENTS.md") from None
    text = old.replace(b"\r\n", b"\n")
    if b"\0" in old:
        raise ValueError("Expected UTF-8 text in AGENTS.md")
    if b"<!-- game-dev-translator:" in text:
        if text.count(b"<!-- game-dev-translator:") == 2:
            if BLOCK in text:
                return old
            for newline in (b"\n", b"\r\n"):
                for block in (LEGACY_BLOCK, LOOKUP_BLOCK):
                    legacy = block.replace(b"\n", newline)
                    if legacy in old:
                        return old.replace(legacy, BLOCK.replace(b"\n", newline))
        raise ValueError("Check the edited or duplicate translator block in AGENTS.md")
    newline = b"\r\n" if b"\r\n" in old else b"\n"
    gap = b"" if not old else newline if old.endswith(b"\n") else newline * 2
    return old + gap + BLOCK.replace(b"\n", newline) + newline


def digest(data):
    # Git may convert line endings when teammates check out the installed tree.
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def local(path):
    if str(path).replace("\\", "/").startswith("//"):
        raise ValueError("Choose a local game directory. UNC paths are unsupported.")


def directory(path):
    local(path)
    for part in (*reversed(path.parents), path):
        info = checked(part)
        if info is None or not stat.S_ISDIR(info.st_mode):
            raise ValueError(f"Expected an existing directory: {path}")


def check_imports(target, prefix=""):
    """A neighboring module can intercept imports when an installed script runs."""
    if checked(target) is None:
        return
    suffixes = (".py", ".pyw", ".pyc", ".pyo", ".pyd", ".so")
    for path in target.iterdir():
        info = checked(path)
        relative = prefix + path.name
        if relative not in FILES and path.name.lower().endswith(suffixes):
            raise ValueError(f"Unmanaged Python module in translator folder: {path}")
        if info and stat.S_ISDIR(info.st_mode) and path.name.isidentifier():
            if relative == "research" or relative + "/__init__.py" in FILES:
                check_imports(path, relative + "/")
                continue
            for child in path.iterdir():
                name = child.name.lower()
                if name.startswith("__init__.") and name.endswith(suffixes):
                    raise ValueError(f"Unmanaged Python package in translator folder: {path}")


def evidence_files():
    folder = ROOT / "vocabulary"
    if checked(folder) is None:
        return []
    try:
        paths = vocabulary.evidence_paths(folder)
        if paths:
            vocabulary.load(folder)
    except gamedev.DataError as error:
        raise ValueError(f"Invalid vocabulary evidence: {error}") from error
    return [path.relative_to(ROOT).as_posix() for path in paths]


def plan(game, *, skill_only=False):
    directory(game)
    target = game / DEST
    manifest = read(game, DEST / MANIFEST)
    if game.resolve() == ROOT or ROOT.is_relative_to(target.resolve()):
        raise ValueError("Choose a game outside the translator installation")
    check_imports(target)
    prior = {}
    if manifest is not None:
        record = json.loads(manifest)
        if (not isinstance(record, dict) or set(record) != {"translator_v1"}
                or not isinstance(record["translator_v1"], dict)
                or any(not isinstance(value, str) or not re.fullmatch("[0-9a-f]{64}", value)
                       for value in record["translator_v1"].values())):
            raise ValueError(f"Unrecognized install manifest: {target / MANIFEST}")
        prior = record["translator_v1"]

    changes = {}
    # A skill refresh must preserve the full install's ownership and local edits.
    hashes = prior.copy() if skill_only else {}
    sources = SKILL_FILES if skill_only else (*FILES, *OPTIONAL, *evidence_files())
    for name in (".gdignore", *sources):
        data = b"" if name == ".gdignore" else read(ROOT, name)
        if data is None:
            if name in OPTIONAL:
                continue
            raise ValueError(f"Missing source file: {name}")
        current = read(game, DEST / name)
        hashes[name] = digest(data)
        if current is not None:
            if digest(current) == hashes[name]:
                continue
            if digest(current) != prior.get(name):
                raise ValueError(f"Preserving local changes in {target / name}. "
                                 "Back up and move the file before retrying.")
        changes[DEST / name] = (current, data)
    # Withdraw only unchanged files we installed. Use directory entries, never
    # prior manifest keys, as paths. Keep backups outside the *.json lookup.
    if not skill_only and checked(target / "vocabulary") is not None:
        for path in vocabulary.evidence_paths(target / "vocabulary"):
            name = path.relative_to(target).as_posix()
            if name in hashes or name not in prior:
                continue
            current = read(game, DEST / name)
            if current is None or digest(current) != prior[name]:
                raise ValueError(f"Preserving local changes in {path}. Move the file before retrying.")
            changes[DEST / name] = (current, None)
    updated = (json.dumps({"translator_v1": hashes}, indent=2, sort_keys=True) + "\n").encode()
    if manifest is None or digest(manifest) != digest(updated):
        changes[DEST / MANIFEST] = (manifest, updated)
    old = read(game, "AGENTS.md")
    new = instructions(old or b"")
    if new != old:
        changes[Path("AGENTS.md")] = (old, new)
    return changes


def write(game, name, old, new):
    path = game / name
    directory(game)
    if read(game, name) != old:
        raise ValueError(f"Changed during installation: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    directory(path.parent)
    if new is None:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + ".", suffix=".retired",
                                         delete=False) as backup:
            saved = Path(backup.name)
        if read(game, name) != old:
            raise ValueError(f"Changed during installation: {path}")
        path.replace(saved)
        return
    stream = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(new)
        directory(game)
        if read(game, name) != old:
            raise ValueError(f"Changed during installation: {path}")
        if old is not None:
            temp.chmod(stat.S_IMODE(path.stat().st_mode))
        temp.replace(path)
    finally:
        directory(path.parent)
        temp.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="existing game root")
    parser.add_argument("--skill-only", action="store_true",
                        help="install just the chat mentor and project instructions, leaving any existing tools in place")
    parser.add_argument("--dry-run", action="store_true", help="preview without writing")
    args = parser.parse_args(argv)
    try:
        local(args.project)
        game = Path(args.project).expanduser().absolute()
        changes = plan(game, skill_only=args.skill_only)
        for name, (old, new) in changes.items():
            if args.dry_run:
                print("Create" if old is None else "Retire" if new is None else "Update", name)
            else:
                write(game, name, old, new)
        if args.dry_run:
            print(f"Dry run for {game}. {len(changes)} file(s) would change.")
        else:
            print(f"Game Dev Translator ready in {game / DEST}. {len(changes)} file(s) changed.")
            print("Start a new agent session in your game. Try asking how to improve the feel of movement.")
    except (OSError, ValueError, RuntimeError, gamedev.DataError) as exc:
        print(f"Install stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
