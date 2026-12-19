"""Build portable source bundles from trusted catalog records, entirely in memory."""

from .ports import TARGETS, call, describe, symbol
from .rules import catalog


# Each runner imports the shipped modules and fails on a mismatch, including NaN.
# Keep the tolerance consistent with check.verify.
_START = {
    "custom": '''def expect(label, actual, expected, tolerance):
    if not abs(actual - expected) <= tolerance:
        raise AssertionError(f"{label} expected {expected}, got {actual}")
''',
    "threejs": '''function expect(label, actual, expected, tolerance) {
    if (typeof actual !== "number" || !(Math.abs(actual - expected) <= tolerance))
        throw new Error(label + " expected " + expected + ", got " + actual);
}
''',
    "unity": '''class Check {
    static void Expect(string label, double actual, double expected, double tolerance) {
        if (!(System.Math.Abs(actual - expected) <= tolerance))
            throw new System.Exception(label + " expected " + expected + ", got " + actual);
    }
    static void Main() {''',
    "bevy": '''fn expect(label: &str, actual: f64, expected: f64, tolerance: f64) {
    assert!((actual - expected).abs() <= tolerance, "{} expected {}, got {}", label, expected, actual);
}
fn main() {''',
    "unreal": '''#include <cstdlib>
#include <iostream>
void expect(const char* label, double actual, double expected, double tolerance) {
    if (!(std::abs(actual - expected) <= tolerance)) {
        std::cerr.precision(17);
        std::cerr << label << " expected " << expected << ", got " << actual << std::endl;
        std::exit(1);
    }
}
int main() {''',
    "godot": '''extends SceneTree
var failed := false

func expect(label: String, actual: float, expected: float, tolerance: float) -> void:
    if not (absf(actual - expected) <= tolerance):
        failed = true
        push_error("%s expected %s, got %s" % [label, expected, actual])

func _init() -> void:''',
}

_END = {
    "custom": 'print("{}")',
    "threejs": 'console.log("{}");',
    "unity": '        System.Console.WriteLine("{}");\n    }}\n}}',
    "bevy": '    println!("{}");\n}}',
    "unreal": '    std::cout << "{}" << std::endl;\n}}',
    "godot": '    if not failed:\n        print("{}")\n    quit(1 if failed else 0)',
}

_COMMANDS = {
    "custom": "python -E -S -B check.py",
    "threejs": "node check.mjs",
    "godot": "godot --headless --path . --script check.gd",
    "bevy": "rustc --edition=2021 check.rs -o check.exe && ./check.exe",
    "unreal": "c++ -std=c++17 check.cpp -o check.exe && ./check.exe",
    "unity": "dotnet run --project check.csproj",
}

_TOOLS = {
    "custom": "Use Python 3.10 or newer.",
    "threejs": "Use Node.js with ES module support. The test needs no Three.js package.",
    "godot": "Use the Godot 4 console executable (substitute godot4 if needed). "
             "Require the pass message and no script errors.",
    "bevy": "Use rustc with a working host linker. The test needs no Bevy crates.",
    "unreal": "Use a C++17 compiler. In a Visual Studio Developer Command Prompt use "
              "`cl /nologo /EHsc /std:c++17 /Fe:check.exe check.cpp && check.exe`.",
    "unity": "Use the .NET SDK with the net8.0 targeting pack and runtime, or change "
             "TargetFramework to your installed SDK's framework. Alternatively in Windows cmd use "
             "`%WINDIR%\\Microsoft.NET\\Framework64\\v4.0.30319\\csc.exe /nologo /out:check.exe *.cs && check.exe`.",
}


def _tests(rules, engine):
    lines = []
    for rule in rules:
        name = symbol(rule)
        setup = {
            "custom": f"import {name}",
            "threejs": f'import {{ {name} }} from "./{name}.mjs";',
            "bevy": f"mod {name};",
            "unreal": f'#include "{name}.h"',
        }.get(engine)
        if setup:
            lines.append(setup)
    lines.append(_START[engine])
    indent = {"custom": "", "threejs": "", "unity": "        "}.get(engine, "    ")
    end = "" if engine in ("custom", "godot") else ";"
    fn = "Expect" if engine == "unity" else "expect"
    count = 0
    for rule in rules:
        for i, row in enumerate(rule.cases):
            expected = row[-1]
            tolerance = min(1e-6, abs(expected) * 1e-7) if expected else 1e-10
            invocation = call(rule, engine, row[:-1])
            lines.append(f'{indent}{fn}("case/{rule.id}/{i}", {invocation}, {expected}, {tolerance}){end}')
            count += 1
    lines.append(_END[engine].format(f"Passed {count} cases"))
    extension = ".cpp" if engine == "unreal" else TARGETS[engine][1]
    files = {"check" + extension: "\n".join(lines) + "\n"}
    if engine == "godot":
        files["project.godot"] = 'config_version=5\n[application]\nconfig/name="Kit tests"\n'
    elif engine == "unity":
        files["check.csproj"] = (
            '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
            '<TargetFramework>net8.0</TargetFramework></PropertyGroup></Project>\n')
        files["NuGet.Config"] = "<configuration><packageSources><clear /></packageSources></configuration>\n"
    return files


_HOOKS = {
    "unity": "Attach the component to an active GameObject. Capture button edges in Update and queue "
             "them for FixedUpdate. Read contacts and Time.fixedDeltaTime there for physics. "
             "Apply camera results in LateUpdate with Time.deltaTime.",
    "godot": "Attach the script to a Node in the running scene. Connect the relevant signal "
             "(for example, Area3D.body_entered) to a handler that queues the observation. "
             "Consume it once in _physics_process(delta). Update presentation in _process(delta).",
    "unreal": "Use a placed actor with BeginPlay overridden. Bind overlap delegates there and queue "
              "contacts for the next gameplay step. Enable PrimaryActorTick.bCanEverTick in the "
              "constructor for Tick(DeltaSeconds). Apply visual results after movement.",
    "threejs": "Use your existing scene, camera and renderer. Queue input in event listeners. "
               "In renderer.setAnimationLoop, convert successive timestamp differences from milliseconds "
               "to seconds, advance the simulation and apply visual results before renderer.render.",
    "bevy": "With bevy::prelude::* in scope, register the startup system before app.run(). "
            "Collect input into a resource in PreUpdate. Read queued changes once in FixedUpdate, "
            "writing state through a mutable component query. Order camera work after movement in Update.",
    "custom": "Import from the simulation entry point. Queue input edges from the event pump, consume "
              "each once in the fixed tick, and update presentation after simulation before drawing.",
}


def _startup(rule, engine):
    name = symbol(rule)
    expr = call(rule, engine, rule.cases[0][:-1])
    return {
        "unity": f"""// KitProbe.cs
public class KitProbe : UnityEngine.MonoBehaviour {{
    void Start() {{
        UnityEngine.Debug.Log({expr});
    }}
}}""",
        "godot": f"""extends Node
func _ready() -> void:
    print({expr})""",
        "unreal": f"""#include "{name}.h"

// Inside your actor's BeginPlay after Super::BeginPlay()
UE_LOG(LogTemp, Display, TEXT("Kit result %.15g"), {expr});""",
        "bevy": f"""mod {name};
fn kit_probe() {{
    println!("{{}}", {expr});
}}
// Inside main after creating your app
app.add_systems(Startup, kit_probe);""",
        "threejs": f"""import {{ {name} }} from "./{name}.mjs";
console.log({expr});
renderer.render(scene, camera);""",
        "custom": f"""import {name}

if __name__ == "__main__":
    print({expr})""",
    }[engine]


def _guide(rules, entries, engine, steps):
    first = rules[0]
    language = {"custom": "python", "bevy": "rust", "godot": "gdscript", "threejs": "javascript",
                "unity": "csharp", "unreal": "cpp"}[engine]
    sections = [
        f"# Gameplay rules for {engine} ({TARGETS[engine][0]})",
        f"Source requirements: {TARGETS[engine][2]}. {_TOOLS[engine]}",
        "## Run from this directory",
        f"```sh\n{_COMMANDS[engine]}\n```",
        f"Expect `Passed {sum(len(r.cases) for r in rules)} cases` and exit status zero. "
        "Rebuild after editing any source. This checks the exported math outside your game.",
        "## Connect to your game",
        *steps[1:],
        f"Try this one-time probe for `{first.id}`. Expect approximately {first.cases[0][-1]} in the log.",
        f"```{language}\n{_startup(first, engine)}\n```",
        "Replace the constants with live values in the listed order. Use finite numbers, 0/1 flags, "
        "whole counts and fractions in [0, 1]. Unless specified otherwise, use seconds for time "
        "(including dt), radians for angles, consistent world units for lengths and rates per second. "
        "Explicit units override these defaults. For example, _ms means milliseconds, _db means "
        "decibels, _hz means hertz, and frames and ticks are counts. "
        "Use the same coordinate frame for positions. Keep prior values per entity. For one-shot "
        "events such as purchases, apply the result only on the event. Rules run independently. "
        "Only feed one output into another when their meanings and units match.",
        "Each snippet below stands alone. Keep imports and module declarations at file scope, "
        "and use distinct result names when combining calls.",
    ]
    for entry in entries:
        row = entry["cases"][0]
        inputs = ", ".join(f"`{key}={value}`" for key, value in zip(entry["inputs"], row))
        sections.extend([
            f"## {entry['id']} ({entry['filename']})",
            f"Inputs in order: {inputs}.",
            f"```{language}\n{entry['example']}\n```",
            f"Expected result: `{row[-1]}`. {entry['output']}",
            f"Tuning: {entry['tuning']}",
        ])
    return "\n\n".join(sections) + "\n"


def preview(rule_ids, engine):
    """Return a deterministic JSON-ready bundle without inspecting the host or running tests."""
    if not isinstance(engine, str) or engine not in TARGETS:
        raise ValueError(f"Unknown engine {engine!r}")
    if not isinstance(rule_ids, (list, tuple)) or not rule_ids:
        raise ValueError("Provide a nonempty list of rule IDs")
    selected = {}
    for key in rule_ids:
        if not isinstance(key, str) or key not in catalog():
            raise ValueError(f"Unknown rule {key!r}")
        if key in selected:
            raise ValueError(f"Duplicate rule {key!r}")
        selected[key] = catalog()[key]
    rules = list(selected.values())
    entries = [describe(rule, engine) for rule in rules]
    files = {entry["filename"]: entry["code"] for entry in entries}
    steps = [
        f"Run in the bundle directory: {_COMMANDS[engine]}",
        "Copy only the gdt_ source files into your project. " + TARGETS[engine][3],
        _HOOKS[engine],
    ]
    files.update(_tests(rules, engine))
    files["README.md"] = _guide(rules, entries, engine, steps)
    return dict(engine=engine, rule_ids=list(selected), files=files, steps=steps,
                test_command=_COMMANDS[engine], case_count=sum(len(rule.cases) for rule in rules))
