#!/usr/bin/env python3
"""Find local project markers and gameplay integration leads without running the game."""

import argparse
import json
import os
import re
import stat
import sys
from pathlib import Path

try:
    import tomllib
except ImportError:  # Python 3.10
    tomllib = None


MAX_ENTRIES = 20_000
MAX_DEPTH = 12
MAX_FILES = 512
MAX_BYTES = 8 * 1024 * 1024
MAX_FILE_BYTES = 256 * 1024
MAX_EVIDENCE = 60

SKIP = {
    "bin", "binaries", "build", "builds", "cache", "coverage", "deriveddatacache",
    "dist", "export", "exports", "generated", "intermediate", "library", "logs",
    "node_modules", "obj", "packages", "saved", "temp", "thirdparty", "third_party",
    "usersettings", "vendor", "__pycache__", "game-dev-translator", "target",
}
SENSITIVE = re.compile(
    r"secret|password|passwd|credential|token|private.?key|api.?key|keystore|"
    r"^(?:keys?|auth|env)(?:[._-]|$)", re.I
)
SCRIPTS = {".cs", ".gd", ".cpp", ".h", ".hpp", ".c", ".cc", ".cxx", ".lua",
           ".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx", ".rs"}
MANIFESTS = {"package.json": "threejs", "Cargo.toml": "bevy"}
SCENES = {".tscn", ".tres", ".prefab", ".unity", ".controller"}
MEDIA = {".gdshader", ".shader", ".shadergraph", ".hlsl", ".mat", ".mixer", ".anim"}
VERSION = {
    "unity": re.compile(r"^\s*m_EditorVersion:\s*([0-9]{1,4}\.\d{1,3}\.\d{1,4}[abfp]\d{1,3})\s*$"),
    "godot": re.compile(r'^\s*config/features\s*=\s*PackedStringArray\(\s*"(\d{1,2}\.\d{1,3})"'),
    "unreal": re.compile(r'"EngineAssociation"\s*:\s*"(\d{1,2}\.\d{1,3}(?:\.\d{1,3})?)"'),
}
GODOT_RENDERER = re.compile(
    r'^\s*renderer/rendering_method\s*=\s*"(forward_plus|mobile|gl_compatibility)"\s*(?:;.*)?$'
)
RENDERERS = {"forward_plus": "Forward+", "mobile": "Mobile", "gl_compatibility": "Compatibility"}

# Only emit these fixed labels. Never copy a matched identifier or source line.
SIGNALS = {
    "rendering": (
        "WorldEnvironment", "volumetric_fog_enabled", "glow_enabled", "FogVolume",
        "VolumeProfile", "PostProcessVolume", "ExponentialHeightFog", "Bloom",
        "APostProcessVolume", "AExponentialHeightFog", "UExponentialHeightFogComponent",
        "FPostProcessSettings", "UniversalRenderPipelineAsset", "HDRenderPipelineAsset",
        "UniversalAdditionalCameraData", "HDAdditionalCameraData", "LocalVolumetricFog",
        "DirectionalLight3D", "SpotLight3D", "USpotLightComponent", "ReflectionProbe",
        "WebGLRenderer", "WebGPURenderer", "EffectComposer", "DirectionalLight", "DistanceFog",
    ),
    "audio": (
        "AudioStreamPlayer", "AudioStreamPlayer2D", "AudioStreamPlayer3D", "AudioServer",
        "AudioBusLayout", "AudioEffectLowPassFilter", "AudioEffectCompressor",
        "AudioSource", "AudioMixer", "AudioMixerGroup", "AudioMixerController", "PlayScheduled",
        "AudioComponent", "UAudioComponent", "USoundClass", "USoundCue", "USoundMix",
        "USoundSubmix", "UMetaSoundSource", "UQuartzClockHandle",
        "PositionalAudio", "AudioListener", "AudioPlayer", "PlaybackSettings", "SpatialListener",
    ),
    "ai": (
        "NavMeshAgent", "NavMeshSurface", "SetDestination", "NavigationAgent2D",
        "NavigationAgent3D", "NavigationRegion2D", "NavigationRegion3D", "get_next_path_position",
        "AAIController", "UAIPerceptionComponent", "UBehaviorTree", "UBlackboardComponent",
        "RunBehaviorTree", "MoveToActor", "BehaviorTree", "Blackboard",
    ),
    "camera": (
        "Camera", "Camera2D", "Camera3D", "SpringArm3D", "CinemachineBrain",
        "CinemachineVirtualCamera", "CinemachineCamera", "USpringArmComponent",
        "UCameraComponent", "APlayerCameraManager", "UCameraShakeBase",
        "PerspectiveCamera", "OrthographicCamera", "OrbitControls",
    ),
    "networking": (
        "NetworkObject", "NetworkBehaviour", "NetworkVariable", "NetworkTransform",
        "NetworkManager", "ServerRpc", "ClientRpc", "MultiplayerAPI", "MultiplayerSpawner",
        "MultiplayerSynchronizer", "ENetMultiplayerPeer", "is_multiplayer_authority", "rpc",
        "GetLifetimeReplicatedProps", "DOREPLIFETIME", "HasAuthority", "bReplicates",
        "ReplicatedUsing", "NetMulticast", "NetDormancy",
        "WebSocket", "RTCDataChannel",
    ),
    "vfx": (
        "ParticleSystem", "VisualEffect", "TrailRenderer", "GPUParticles3D", "GPUParticles2D",
        "CPUParticles3D", "CPUParticles2D", "ParticleProcessMaterial", "UNiagaraComponent",
        "UNiagaraSystem", "UNiagaraFunctionLibrary", "UParticleSystemComponent",
        "PointsMaterial", "InstancedMesh",
    ),
    "materials": (
        "MaterialPropertyBlock", "ShaderGraph", "Shader", "sharedMaterial", "ShaderProperty",
        "StandardMaterial3D", "ShaderMaterial", "shader_type", "set_shader_parameter",
        "UMaterialInstanceDynamic", "UMaterialInterface", "CreateDynamicMaterialInstance",
        "SetScalarParameterValue", "SetVectorParameterValue",
        "MeshStandardMaterial", "MeshPhysicalMaterial", "StandardMaterial", "MeshMaterial3d",
    ),
    "combat": (
        "Hitbox", "Hurtbox", "OnTriggerEnter", "OnTriggerEnter2D", "OverlapSphereNonAlloc",
        "Area2D", "Area3D", "area_entered", "body_entered", "RayCast2D", "RayCast3D",
        "ApplyDamage", "TakeDamage", "OnComponentBeginOverlap", "LineTraceSingleByChannel",
        "SweepMultiByChannel", "UAbilitySystemComponent",
        "Raycaster", "MeshRayCast", "intersectObjects",
    ),
    "controller": (
        "CharacterController", "Rigidbody", "Rigidbody2D", "CharacterBody2D",
        "CharacterBody3D", "KinematicBody", "KinematicBody2D", "move_and_slide",
        "ACharacter", "UCharacterMovementComponent", "GetCharacterMovement",
        "PlayerController", "PlayerMovement",
        "MovePlayer", "KinematicCharacterController", "PlayerInput",
    ),
    "animation": (
        "Animator", "AnimatorController", "AnimationTree", "AnimationPlayer",
        "UAnimInstance", "UAnimMontage", "PlayAnimMontage", "UAnimNotify",
        "AnimationNodeStateMachine", "AnimationClip", "BlendTree", "UBlendSpace",
        "OnAnimatorIK", "SkeletonModifier3D", "FAnimNode_TwoBoneIK",
        "AnimationMixer", "AnimationAction", "AnimationGraph", "AnimationTransitions",
    ),
    "root-motion": (
        "applyRootMotion", "OnAnimatorMove", "deltaPosition", "root_motion_track",
        "get_root_motion_position", "get_root_motion_rotation", "RootMotionMode",
        "ERootMotionMode", "HasAnimRootMotion", "RootMotion",
    ),
}
MECHANICS = {
    "jump-buffering": ("jumpbuffer", "bufferedjump", "bufferjump"),
    "input-buffering": ("inputbuffer",),
    "coyote-time": ("coyote",),
    "wall-jump": ("walljump",),
    "double-jump": ("doublejump",),
    "ground-detection": ("isgrounded", "isonfloor", "groundcheck", "ismovingonground"),
    "landing-recovery": ("landingrecovery", "landingbrak", "landingslow"),
    "deceleration": ("deceleration", "brakingdeceleration"),
    "air-control": ("aircontrol",),
    "apex-gravity": ("apexgravity", "apexhang"),
    "hitstop": ("hitstop", "hitpause"),
    "camera-shake": ("camerashake",),
}
IDENTIFIERS = {
    label.lower().replace("_", ""): (kind, label)
    for kind, labels in SIGNALS.items() for label in labels
}
WORD = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]*")
MECHANIC_PREFIXES = tuple(prefix for starts in MECHANICS.values() for prefix in starts)


def _linked(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ) or (stat.S_ISREG(info.st_mode) and info.st_nlink > 1)


def _plain_directory(folder):
    for part in (*reversed(folder.parents), folder):
        info = part.lstat()
        if _linked(info) or not stat.S_ISDIR(info.st_mode):
            return False
    return True


def _root(path):
    try:
        supplied = Path(path)
        start = Path(os.path.abspath(supplied.anchor or "."))
        if start.drive.startswith("\\\\"):
            raise ValueError("Choose a local project directory.")
        parts = supplied.parts[1:] if supplied.anchor else supplied.parts
        root = start
        for part in parts:
            if part == "..":
                if not _plain_directory(root):
                    raise ValueError("Choose a project directory without symlinks or reparse points.")
                root = root.parent
            else:
                if Path(part).drive:
                    raise ValueError("Choose a local project directory.")
                root /= part
        if os.name == "nt" and root.drive.startswith("\\\\"):
            raise ValueError("Choose a local project directory.")
        if not _plain_directory(root):
            raise ValueError("Choose a project directory without symlinks or reparse points.")
        return root
    except OSError:
        raise ValueError("Cannot access project directory.") from None


def _marker(relative):
    if relative == "ProjectSettings/ProjectVersion.txt":
        return "unity"
    if relative == "project.godot":
        return "godot"
    if "/" not in relative and relative.lower().endswith(".uproject"):
        return "unreal"
    return None


def _candidates(root, warnings):
    """Collect bounded paths first so root markers take priority over source files."""
    pending = [(root, 0)]
    remaining = MAX_ENTRIES
    while pending:
        folder, depth = pending.pop()
        children = []
        try:
            if not _plain_directory(folder):
                warnings.add("Skipped changed or linked directories.")
                continue
            with os.scandir(folder) as entries:
                for entry in entries:
                    if not remaining:
                        warnings.add("Entry limit reached. Some directories were not checked.")
                        return
                    remaining -= 1
                    name = entry.name.lower()
                    if name.startswith(".") or name in SKIP or SENSITIVE.search(name):
                        continue
                    if not name.isprintable() or name.endswith((".g.cs", ".generated.cs", ".generated.h", ".gen.cpp",
                                                               ".min.js", ".bundle.js", ".d.ts", ".generated.ts")):
                        continue
                    path = Path(entry.path)
                    try:
                        # DirEntry.stat() may omit hard-link counts on Windows.
                        info = path.lstat()
                    except OSError:
                        warnings.add("Some entries could not be checked.")
                        continue
                    if _linked(info):
                        warnings.add("Skipped symlinks, hard links or reparse points.")
                    elif stat.S_ISDIR(info.st_mode):
                        if depth >= MAX_DEPTH:
                            warnings.add("Directory depth limit reached.")
                        else:
                            children.append((path, depth + 1))
                    elif stat.S_ISREG(info.st_mode):
                        relative = path.relative_to(root).as_posix()
                        if relative in MANIFESTS or _marker(relative) or path.suffix.lower() in SCRIPTS | SCENES | MEDIA:
                            yield relative
        except OSError:
            if folder == root:
                raise ValueError("Cannot read project directory.") from None
            warnings.add("Some directories could not be read.")
        # Check Unity's marker before walking a potentially large Assets tree.
        children.sort(key=lambda item: (item[0].name != "ProjectSettings", item[0]), reverse=True)
        pending.extend(children)


def _hints(text):
    seen = set()
    for line, raw in enumerate(text.splitlines(), 1):
        if raw.lstrip().startswith(("#", "//", "/*", "*", ";")):
            continue
        for match in WORD.finditer(raw.partition("//")[0].partition("#")[0]):
            key = match.group().lower().removeprefix("m_").replace("_", "")
            if key in IDENTIFIERS:
                kind, detail = IDENTIFIERS[key]
            elif key.startswith(MECHANIC_PREFIXES):
                detail = next(term for term, starts in MECHANICS.items() if key.startswith(starts))
                kind = "mechanic"
            else:
                continue
            if detail not in seen:
                seen.add(detail)
                yield kind, line, detail


def _guidance(kinds):
    steps = [
        "Trace the active player object's movement update and identify who writes velocity."
        if "controller" in kinds else
        "Locate the active player controller in the scene or update loop before choosing an integration point."
    ]
    if kinds & {"root-motion", "animation"}:
        steps.append("Check whether the active clip moves the player. Avoid applying the same displacement or braking twice.")
    if "mechanic" in kinds:
        steps.append("Follow the matching rule through its trigger, exceptions and reset before adding another implementation.")
    steps.extend(media_guidance(kinds))
    steps.append("Playtest the requested behavior and a nearby case that should stay unchanged.")
    return steps


def media_guidance(kinds):
    steps = []
    if "rendering" in kinds:
        steps.append("Check the active scene's lighting and post-processing settings. Toggle one effect at a time and compare frame time on the target device.")
    if "audio" in kinds:
        steps.append("Trace the playing sound to its mixer bus. Compare the same scene with the bus effect bypassed.")
    for kind, step in (
        ("ai", "Check the active agent's path and perception separately. Block its sight line while keeping a walkable route."),
        ("camera", "Identify the camera driving the view. Check follow and obstruction recovery in a tight corner."),
        ("networking", "Identify the authority for each state change. Test a late join and a repeated input under latency."),
        ("vfx", "Trigger overlapping bursts and inspect particle bounds, overdraw and cleanup after the last burst."),
        ("materials", "Change one instance and verify that other objects sharing the material keep their appearance."),
        ("combat", "Trace the active hit window and collision filters. Count hits when one swing crosses two colliders on the same target."),
    ):
        if kind in kinds:
            steps.append(step)
    return steps


def _dependency(relative, text, warnings):
    """Inspect only the bounded manifest already read. Never resolve a dependency."""
    try:
        if relative == "package.json":
            manifest = json.loads(text)
            if isinstance(manifest, dict):
                for section in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
                    deps = manifest.get(section)
                    if not isinstance(deps, dict) or not isinstance(deps.get("three"), str):
                        continue
                    spec = deps["three"].strip()
                    if spec.lower().startswith("npm:") and spec[4:].partition("@")[0] != "three":
                        continue
                    if spec:
                        return "threejs"
        elif tomllib is None:
            warnings.add("Automatic Bevy detection needs Python 3.11 or newer. Select bevy explicitly if appropriate.")
        else:
            manifest = tomllib.loads(text)
            sections = [manifest, manifest.get("workspace")]
            targets = manifest.get("target")
            if isinstance(targets, dict):
                sections.extend(targets.values())
            for section in sections:
                deps = section.get("dependencies") if isinstance(section, dict) else None
                if not isinstance(deps, dict):
                    continue
                for name, spec in deps.items():
                    if name == "bevy" and isinstance(spec, str) and spec.strip():
                        return "bevy"
                    if isinstance(spec, dict) and spec.get("package", name) == "bevy":
                        if spec.get("workspace") is True or any(
                            isinstance(spec.get(k), str) and spec[k].strip() for k in ("version", "git", "path")
                        ):
                            return "bevy"
    except (ValueError, RecursionError, OverflowError):
        warnings.add("Skipped an invalid or overly nested dependency manifest.")
    return None


def inspect_project(path: str | Path) -> dict:
    """Return JSON-ready static leads for one game root. Invalid roots raise ValueError."""
    root = _root(path)
    warnings = set()

    def priority(relative):
        suffix = Path(relative).suffix.lower()
        return relative not in MANIFESTS, not _marker(relative), suffix in MEDIA, suffix in SCENES, relative

    files = sorted(_candidates(root, warnings), key=priority)
    markers = [p for p in files if _marker(p)]
    engine = "unknown"
    version = None
    evidence = []
    scanned = 0
    remaining = MAX_BYTES
    counts = {}
    for relative in files:
        if scanned >= MAX_FILES or not remaining:
            warnings.add("File or byte limit reached. Some files were not checked.")
            break
        if len(evidence) >= MAX_EVIDENCE:
            warnings.add("Evidence limit reached. Additional matches may exist.")
            break
        file = root / relative
        try:
            if not _plain_directory(file.parent):
                warnings.add("Skipped files under changed or linked directories.")
                continue
            info = file.lstat()
            if _linked(info) or not stat.S_ISREG(info.st_mode):
                warnings.add("Skipped changed or linked files.")
                continue
            marker = _marker(relative)
            if marker:
                evidence.append({"kind": "engine", "path": relative, "line": 1, "detail": marker})
                if len(markers) == 1:
                    engine = marker
            size = min(remaining, MAX_FILE_BYTES)
            if info.st_size > size:
                warnings.add("Skipped files too large for the remaining scan budget.")
                continue
            with file.open("rb") as stream:
                data = stream.read(size)
            scanned += 1
            remaining -= len(data)
            if b"\0" in data:
                warnings.add("Skipped binary content.")
                continue
            text = data.decode("utf-8-sig")
        except (OSError, UnicodeError):
            warnings.add("Skipped unreadable or non-UTF-8 files.")
            continue
        if relative in MANIFESTS:
            dependency = _dependency(relative, text, warnings)
            if dependency:
                markers.append(relative)
                evidence.append({"kind": "engine", "path": relative, "line": 1, "detail": dependency})
                engine = dependency if len(markers) == 1 else "unknown"
            continue
        if marker:
            if engine == marker:
                section = ""
                for number, line in enumerate(text.splitlines(), 1):
                    if marker == "godot" and line.lstrip().startswith("["):
                        section = line.partition(";")[0].strip()
                    if len(evidence) >= MAX_EVIDENCE:
                        warnings.add("Evidence limit reached. Additional matches may exist.")
                        break
                    if not version and (found := VERSION[marker].search(line)):
                        version = found.group(1)
                        evidence.append({"kind": "version", "path": relative, "line": number, "detail": version})
                        if marker != "godot":
                            break
                    if marker == "godot" and section == "[rendering]" and (renderer := GODOT_RENDERER.fullmatch(line)):
                        detail = RENDERERS[renderer.group(1)]
                        if detail not in counts:
                            counts[detail] = 1
                            evidence.append({"kind": "rendering", "path": relative, "line": number, "detail": detail})
            continue
        for kind, number, detail in _hints(text):
            if len(evidence) >= MAX_EVIDENCE:
                warnings.add("Evidence limit reached. Additional matches may exist.")
                break
            counts[detail] = counts.get(detail, 0) + 1
            if counts[detail] <= 3:
                item = {"kind": kind, "path": relative, "line": number, "detail": detail}
                if kind == "mechanic":
                    item["term_id"] = detail
                evidence.append(item)

    if not markers:
        warnings.add("No supported project marker found at this root. Verify the project folder and engine.")
    elif len(markers) > 1:
        warnings.add("Multiple project markers found. Confirm which project to inspect.")
    if engine in MANIFESTS.values():
        warnings.add("A declared dependency may be inactive. Verify its resolved version and use in this game.")
    elif engine != "unknown" and version is None:
        warnings.add("No recognized engine version. Verify it in the editor.")
    if engine == "godot" and version:
        warnings.add("The Godot feature version may differ from the installed editor version.")
    warnings.add("Static matches are leads only. Missing matches do not rule out a behavior or a binary asset.")
    return {
        "engine": engine, "version": version, "files_scanned": scanned,
        "evidence": evidence, "warnings": sorted(warnings),
        "guidance": _guidance({item["kind"] for item in evidence}),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", help="local game project root")
    parser.add_argument("--json", action="store_true", help="print machine-readable output")
    args = parser.parse_args(argv)
    try:
        result = inspect_project(args.path)
    except ValueError as error:
        print(f"Project scan failed. {error}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['engine']} {result['version'] or '(version unknown)'} | {result['files_scanned']} files scanned")
        for item in result["evidence"]:
            print("{path}:{line}  {kind}  {detail}".format(**item))
        for warning in result["warnings"]:
            print(f"Warning: {warning}")
        for step in result["guidance"]:
            print(f"- {step}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
