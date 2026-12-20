"""Bounded, read-only settings and scene evidence for a project.inspect_project scan."""

import os
import re
import stat

import project


MAX_FACTS = 64
MAX_FILES = 16
MAX_BYTES = 2 * 1024 * 1024
MAX_FILE_BYTES = project.MAX_FILE_BYTES
MAX_LINE = 2048


def _safe(relative):
    """Conservative cross-platform subset for paths from settings and scan results."""
    if not isinstance(relative, str) or not 0 < len(relative) <= 240:
        return False
    parts = relative.split("/")
    return len(parts) <= project.MAX_DEPTH + 1 and all(
        re.fullmatch(r"[\w-][\w. -]*", part) and not part.endswith((" ", "."))
        and not re.fullmatch(r"(?:con|prn|aux|nul|(?:com|lpt)[0-9¹²³]) *", part.split(".")[0], re.I)
        and part.lower() not in project.SKIP and not project.SENSITIVE.search(part)
        for part in parts
    )


class _Report:
    def __init__(self, root):
        self.root = project._root(root)
        self.facts = []
        self.warnings = set()
        self.remaining = MAX_BYTES
        self.files = 0

    def add(self, path, line, key, value, kind="configured", owner_line=None):
        if value is None:
            return
        if len(self.facts) >= MAX_FACTS:
            self.warnings.add("Project fact limit reached. Some settings were omitted.")
            return
        fact = dict(key=key, value=value, path=path, line=line, kind=kind)
        if owner_line is not None:
            fact["owner_line"] = owner_line
        self.facts.append(fact)

    def read(self, relative, *, optional=False):
        if not _safe(relative):
            self.warnings.add("Skipped an unsafe or unsupported project path.")
            return []
        if self.files >= MAX_FILES or not self.remaining:
            self.warnings.add("Project fact read limit reached.")
            return []
        self.files += 1
        path = self.root / relative
        limit = min(self.remaining, MAX_FILE_BYTES)
        try:
            if not project._plain_directory(path.parent):
                self.warnings.add("Skipped a linked or changed settings or scene directory.")
                return []
            info = path.lstat()
            if project._linked(info) or not stat.S_ISREG(info.st_mode):
                self.warnings.add("Skipped a linked or non-regular project file.")
                return []
            if info.st_size > limit:
                self.warnings.add("Skipped a project file too large for the fact scan.")
                return []
            with path.open("rb") as stream:
                opened = os.fstat(stream.fileno())
                if project._linked(opened) or not os.path.samestat(info, opened):
                    self.warnings.add("Skipped a changed project file.")
                    return []
                data = stream.read(limit)
            self.remaining -= len(data)
            if len(data) != info.st_size or b"\0" in data:
                self.warnings.add("Skipped a changed or binary project file.")
                return []
            # Unicode separators in a value or comment do not start a declaration.
            return data.decode("utf-8-sig").replace("\r\n", "\n").split("\n")
        except FileNotFoundError:
            if not optional:
                self.warnings.add("A referenced project file was missing.")
        except (OSError, UnicodeError):
            self.warnings.add("Skipped an unreadable or non-UTF-8 project file.")
        return []


def _number(value):
    if re.fullmatch(r"-?\d{1,9}(?:\.\d{1,15})?(?:[eE][+-]?\d{1,2})?", value, re.ASCII):
        return float(value) if any(c in value for c in ".eE") else int(value)


def _positive(value):
    number = _number(value)
    if number is not None and number > 0:
        return number


def _integer(value):
    if re.fullmatch(r"[1-9]\d{0,5}", value, re.ASCII):
        return int(value)


def _boolean(value):
    return {"1": True, "true": True, "0": False, "false": False}.get(value.lower())


def _declarations(lines):
    """Yield complete physical lines outside multiline strings, without comments."""
    quoted = False
    for line, raw in enumerate(lines, 1):
        continuation = quoted
        escaped = False
        # Even an oversized line can open or close a string.
        for index, char in enumerate(raw):
            if escaped:
                escaped = False
            elif quoted and char == "\\":
                escaped = True
            elif char == '"':
                quoted = not quoted
            elif not quoted and char == ";":
                raw = raw[:index]
                break
        if continuation:
            continue
        if not quoted:
            yield line, raw.strip()
        elif raw.lstrip().startswith("["):
            # An unsupported multiline header still ends the previous owner.
            yield line, "["


def _settings(lines):
    section = ""
    for line, text in _declarations(lines):
        if text.startswith("["):
            section = text[1:-1] if text.endswith("]") and len(text) <= MAX_LINE else ""
        elif "=" in text and len(text) <= MAX_LINE:
            name, value = text.split("=", 1)
            yield line, section, name.strip(), value.strip()


def _string(value):
    if len(value) >= 2 and value.startswith('"') and value.endswith('"'):
        return value[1:-1]
    return value


def _string_choice(choices):
    return lambda value: choices.get(_string(value))


def _field(report, path, line, fields, name, raw, owner=None):
    if name in fields:
        key, parse = fields[name]
        report.add(path, line, key, parse(raw), owner_line=owner)


_GODOT = {
    "rendering/renderer/rendering_method": ("render_pipeline", _string_choice(project.RENDERERS)),
    "rendering/renderer/rendering_method.mobile": ("mobile_render_pipeline", _string_choice(project.RENDERERS)),
    "physics/common/physics_ticks_per_second": ("physics_ticks_per_second", _integer),
    "physics/common/physics_interpolation": ("physics_interpolation", _boolean),
    "physics/2d/default_gravity": ("gravity_2d", _number),
    "physics/3d/default_gravity": ("gravity_3d", _number),
    "display/window/size/viewport_width": ("viewport_width", _integer),
    "display/window/size/viewport_height": ("viewport_height", _integer),
    "application/run/max_fps": ("max_fps", _number),
}
_GODOT_CAMERA = {
    "current": ("camera_current", _boolean),
    "projection": ("camera_projection", {"0": "Perspective", "1": "Orthographic", "2": "Frustum"}.get),
    "fov": ("camera_fov_degrees", _positive),
}
_GODOT_LIGHT = {
    "shadow_enabled": ("light_shadows", _boolean),
    "light_energy": ("light_energy", _number),
}
_ENVIRONMENT = {
    name: (name, _boolean) for name in (
        "fog_enabled", "volumetric_fog_enabled", "glow_enabled", "ssao_enabled", "ssil_enabled",
    )
}
_PLATFORMS = {"Android", "iOS", "Windows Desktop", "Linux", "Linux/X11", "macOS", "Web"}


def _godot_scene(report, path, lines):
    fields = {}
    owner = None
    for line, text in _declarations(lines):
        if text.startswith("["):
            fields = {}
            owner = line
            if len(text) > MAX_LINE or not text.endswith("]"):
                continue
            match = re.search(r' type="(\w+)"', text)
            if not match:
                continue
            component = match[1]
            if text.startswith("[sub_resource ") and component == "Environment":
                fields = _ENVIRONMENT
            elif text.startswith("[node "):
                if component in ("Camera2D", "Camera3D"):
                    report.add(path, line, "camera", component)
                    fields = _GODOT_CAMERA if component == "Camera3D" else {"enabled": ("camera_enabled", _boolean)}
                elif component in ("DirectionalLight3D", "SpotLight3D", "OmniLight3D", "PointLight2D"):
                    report.add(path, line, "light", component)
                    fields = _GODOT_LIGHT
                elif component in ("CharacterBody2D", "CharacterBody3D", "RigidBody2D", "RigidBody3D",
                                   "AnimationTree", "SpringArm3D", "WorldEnvironment", "FogVolume"):
                    report.add(path, line, "component", component)
        elif fields and len(text) <= MAX_LINE:
            name, _, raw = text.partition("=")
            _field(report, path, line, fields, name.strip(), raw.strip(), owner)


def _paths(scan, suffixes, limit=4):
    paths = []
    for item in scan["evidence"][:project.MAX_EVIDENCE]:
        path = item["path"]
        if path.endswith(suffixes) and path not in paths and _safe(path):
            paths.append(path)
            if len(paths) == limit:
                break
    return paths


def _godot(report, scan):
    path = "project.godot"
    scene = None
    for line, section, name, raw in _settings(report.read(path)):
        if section == "application" and name == "run/main_scene":
            scene = line, _string(raw)
        else:
            _field(report, path, line, _GODOT, f"{section}/{name}", raw)
    presets = "export_presets.cfg"
    for line, section, name, raw in _settings(report.read(presets, optional=True)):
        platform = _string(raw)
        if re.fullmatch(r"preset\.\d+", section) and name == "platform" and platform in _PLATFORMS:
            report.add(presets, line, "export_platform", platform)
    if not scene:
        return
    line, raw = scene
    if raw.startswith("res://") and raw.endswith(".tscn") and _safe(raw[6:]):
        target = raw[6:]
        report.add(path, line, "startup_scene", target)
        _godot_scene(report, target, report.read(target))
    elif re.fullmatch(r"uid://[a-z0-9]{1,20}", raw):
        # Only try candidates the original scan already identified. Never read the UID cache.
        matches = []
        for candidate in _paths(scan, ".tscn", limit=8):
            lines = report.read(candidate)
            _, header = next(_declarations(lines[:1]), (None, ""))
            if header.startswith("[gd_scene ") and header.endswith("]") and f' uid="{raw}"' in header:
                matches.append((candidate, lines))
        if len(matches) == 1:
            target, lines = matches[0]
            report.add(path, line, "startup_scene", target, "inferred")
            _godot_scene(report, target, lines)
        else:
            report.warnings.add("Could not resolve the main scene UID uniquely among scanned scenes.")
    else:
        report.warnings.add("Skipped an unsafe or unsupported main scene reference.")


def _pipeline(value):
    if re.fullmatch(r"\{fileID: 0\}", value):
        return "Built-in"
    if re.fullmatch(r"\{fileID: -?[1-9]\d*, guid: [0-9a-fA-F]{32}, type: \d+\}", value):
        return "Scriptable"


_UNITY = {
    "TimeManager": {
        "Fixed Timestep": ("fixed_timestep_seconds", _positive),
        "Maximum Allowed Timestep": ("max_timestep_seconds", _positive),
        "m_TimeScale": ("time_scale", _number),
    },
    "GraphicsSettings": {"m_CustomRenderPipeline": ("render_pipeline", _pipeline)},
    "ProjectSettings": {
        "defaultScreenWidth": ("default_screen_width", _integer),
        "defaultScreenHeight": ("default_screen_height", _integer),
        "activeInputHandler": ("input_handler", {"0": "Legacy", "1": "Input System", "2": "Both"}.get),
    },
}
_UNITY_COMPONENTS = {
    "Camera": ("camera", {
        "m_Enabled": ("camera_enabled", _boolean),
        "field of view": ("camera_fov_degrees", _positive),
        "orthographic": ("camera_projection", {"0": "Perspective", "1": "Orthographic"}.get),
        "orthographic size": ("camera_orthographic_size", _positive),
    }),
    "Light": ("light", {
        "m_Enabled": ("light_enabled", _boolean),
        "m_Type": ("light_type", {"0": "Spot", "1": "Directional", "2": "Point", "3": "Area", "4": "Disc"}.get),
        "m_Intensity": ("light_intensity", _number),
    }),
    "RenderSettings": (None, {"m_Fog": ("fog_enabled", _boolean)}),
    "Animator": ("component", {"m_ApplyRootMotion": ("apply_root_motion", _boolean)}),
    "CharacterController": ("component", {}),
    "Rigidbody": ("component", {}),
    "Rigidbody2D": ("component", {}),
}


def _unity_scene(report, path):
    fields = {}
    owner = None
    for line, raw in enumerate(report.read(path), 1):
        if raw and not raw.startswith(" "):
            owner = line
            header = raw.rstrip()
            component = header[:-1] if header.endswith(":") else ""
            key, fields = _UNITY_COMPONENTS.get(component, (None, {}))
            if key:
                report.add(path, line, key, component)
        elif fields and raw.startswith("  ") and len(raw) <= MAX_LINE:
            name, _, value = raw[2:].partition(":")
            _field(report, path, line, fields, name, value.strip(), owner)


def _unity(report, scan):
    for file, fields in _UNITY.items():
        path = f"ProjectSettings/{file}.asset"
        for line, raw in enumerate(report.read(path, optional=True), 1):
            if len(raw) <= MAX_LINE and raw.startswith("  "):
                name, _, value = raw[2:].partition(":")
                _field(report, path, line, fields, name, value.strip())
    path = "ProjectSettings/EditorBuildSettings.asset"
    in_scenes = enabled = False
    for line, raw in enumerate(report.read(path, optional=True), 1):
        if not in_scenes:
            in_scenes = raw.rstrip() == "  m_Scenes:"
        elif raw.startswith("  - "):
            if enabled:
                break  # Don't promote a later scene if the first enabled entry is incomplete.
            enabled = raw.strip() == "- enabled: 1"
        elif enabled and raw.startswith("    path:"):
            target = raw.partition(":")[2].strip()
            if target.startswith("Assets/") and target.endswith(".unity") and _safe(target):
                report.add(path, line, "startup_scene", target)
                _unity_scene(report, target)
            else:
                report.warnings.add("Skipped an unsafe or unsupported build scene reference.")
            return
        elif raw.strip() and not raw.startswith("    "):
            break


_UNREAL = {
    "/script/engine.renderersettings": {
        "r.dynamicglobalilluminationmethod": ("global_illumination",
                                              {"0": "None", "1": "Lumen", "2": "Screen Space", "3": "Plugin"}.get),
        "r.reflectionmethod": ("reflections", {"0": "None", "1": "Lumen", "2": "Screen Space"}.get),
        "r.forwardshading": ("forward_shading", _boolean),
        "r.defaultfeature.bloom": ("bloom_enabled", _boolean),
        "r.shadow.virtual.enable": ("virtual_shadow_maps", _boolean),
    },
    "/script/engine.physicssettings": {
        "bsubstepping": ("physics_substepping", _boolean),
        "maxsubstepdeltatime": ("max_substep_seconds", _positive),
        "maxsubsteps": ("max_substeps", _integer),
        "defaultgravityz": ("gravity_z", _number),
    },
    "/script/engine.engine": {
        "busefixedframerate": ("fixed_frame_rate_enabled", _boolean),
        "fixedframerate": ("fixed_frame_rate", _positive),
    },
    "/script/hardwaretargeting.hardwaretargetingsettings": {
        "targetedhardwareclass": ("target_hardware", _string_choice({"Desktop": "Desktop", "Mobile": "Mobile"})),
    },
}


def _unreal(report, scan):
    path = "Config/DefaultEngine.ini"
    for line, section, name, value in _settings(report.read(path, optional=True)):
        section, name = section.lower(), name.lower()
        if section == "/script/enginesettings.gamemapssettings" and name in ("gamedefaultmap", "editorstartupmap"):
            value = _string(value)
            if _safe(value[6:]) and re.fullmatch(r"/Game/[\w/]+(?:\.\w+)?", value):
                key = "startup_scene" if name == "gamedefaultmap" else "editor_startup_map"
                report.add(path, line, key, value)
        else:
            _field(report, path, line, _UNREAL.get(section, {}), name, value)


_SOURCE = {
    "godot": ((), (".gd", ".cs"), {
        "update_loop": ("_process", "_physics_process", "_Process", "_PhysicsProcess"),
    }),
    "unity": ((), (".cs",), {"update_loop": ("Update", "FixedUpdate", "LateUpdate")}),
    "unreal": ((), (".cpp", ".h", ".hpp"), {"update_loop": ("Tick", "TickComponent", "TickActor")}),
    "threejs": (("src/main.js", "src/main.ts", "main.js"), (".js", ".ts", ".tsx", ".jsx", ".mjs"), {
        "camera": ("PerspectiveCamera", "OrthographicCamera"),
        "light": ("DirectionalLight", "SpotLight", "PointLight", "AmbientLight", "HemisphereLight"),
        "render_pipeline": ("WebGLRenderer", "WebGPURenderer", "EffectComposer"),
        "update_loop": ("requestAnimationFrame", "setAnimationLoop"),
    }),
    "bevy": (("src/main.rs", "src/lib.rs"), (".rs",), {
        "camera": ("Camera2d", "Camera3d"),
        "light": ("DirectionalLight", "PointLight", "SpotLight", "AmbientLight"),
        "update_loop": ("FixedUpdate", "Update", "PostUpdate"),
    }),
}


def _source(report, scan):
    defaults, extensions, groups = _SOURCE[scan["engine"]]
    labels = {label: key for key, values in groups.items() for label in values}
    for path in dict.fromkeys([*defaults, *_paths(scan, extensions)]):
        seen = set()
        for line, raw in enumerate(report.read(path, optional=True), 1):
            if len(raw) > MAX_LINE or raw.lstrip().startswith(("//", "/*", "*", "#")):
                continue
            code = raw.partition("#" if path.endswith(".gd") else "//")[0]
            for word in project.WORD.findall(code):
                if word in labels and word not in seen:
                    report.add(path, line, labels[word], word, "signal")
                    seen.add(word)


def inspect(root, scan):
    """Read selected settings for the same root as scan, without changing the scan."""
    report = _Report(root)
    reader = {"godot": _godot, "unity": _unity, "unreal": _unreal}.get(scan["engine"])
    if reader:
        reader(report, scan)
    if scan["engine"] in _SOURCE:
        _source(report, scan)
    else:
        report.warnings.add("Project settings need one recognized engine marker.")
    return {"facts": report.facts, "warnings": sorted(report.warnings)}
