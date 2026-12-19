"""Offline checks against the exported files in temporary, engine-free projects."""

import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from .ports import TARGETS, call, source, symbol


def runner(rules, engine):
    # Emit one labeled number per case. Verify order and count as well as values.
    imports, checks = [], []
    for rule in rules:
        name = symbol(rule)
        imports.append({
            "unity": "", "godot": "", "custom": f"import {name}",
            "threejs": f'import {{ {name} }} from "./{name}.mjs";',
            "bevy": f"mod {name};", "unreal": f'#include "{name}.h"',
        }[engine])
        for index, row in enumerate(rule.cases):
            invocation = call(rule, engine, row[:-1])
            label = f"case/{rule.id}/{index} "
            checks.append({
                "custom": f'print("{label}" + str({invocation}))',
                "godot": f'    print("{label}%.15f" % ({invocation}))',
                "unreal": f'    std::cout << "{label}" << {invocation} << "\\n";',
                "unity": f'    System.Console.WriteLine("{label}" + {invocation}.ToString("R", System.Globalization.CultureInfo.InvariantCulture));',
                "threejs": f'console.log("{label}" + {invocation});',
                "bevy": f'    println!("{label}{{}}", {invocation});',
            }[engine])
    start, finish = {
        "custom": ("", ""), "threejs": ("", ""),
        "godot": ("extends SceneTree\nfunc _init():", "    quit()"),
        "unreal": ("#include <iostream>\nint main() {\n    std::cout.precision(17);", "}"),
        "bevy": ("fn main() {", "}"),
        "unity": ("class Check { static void Main() {", "} }"),
    }[engine]
    return "\n".join(line for line in [*imports, start, *checks, finish] if line) + "\n"


def invoke(work, *command):
    try:
        result = subprocess.run(command, cwd=work, capture_output=True, timeout=120,
                                text=True, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired) as error:
        raise RuntimeError(f"Cannot run {command[0]}: {error}") from error
    if result.returncode or "SCRIPT ERROR:" in result.stderr:
        raise RuntimeError(f"{command[0]} failed\n{result.stderr[:2500]}\n{result.stdout[:1500]}")
    return result.stdout


def run_native(work, engine):
    suffix = ".exe" if os.name == "nt" else ""
    binary = str(work / ("check" + suffix))
    if engine == "custom":
        return invoke(work, sys.executable, "-E", "-S", "check.py")
    if engine == "godot":
        (work / "project.godot").write_text('config_version=5\n[application]\nconfig/name="Kit"\n')
        godot = os.getenv("GODOT") or shutil.which("godot4") or "godot"
        return invoke(work, godot, "--headless", "--path", str(work), "--script", "check.gd")
    if engine == "threejs":
        return invoke(work, "node", "check.mjs")
    if engine == "bevy":
        invoke(work, os.getenv("RUSTC", "rustc"), "--edition=2021",
               "check.rs", "-o", binary)
    elif engine == "unreal":
        compiler = os.getenv("CXX") or shutil.which("cl") or "c++"
        if Path(compiler).stem.lower() == "cl":
            invoke(work, compiler, "/nologo", "/EHsc", "/std:c++17", "/Fe:check.exe", "check.cpp")
        else:
            invoke(work, compiler, "-std=c++17", "check.cpp", "-o", binary)
    elif engine == "unity":
        csc = Path(os.getenv("WINDIR", "C:/Windows")) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        if os.name == "nt" and csc.is_file():
            invoke(work, str(csc), "/nologo", "/out:check.exe", "*.cs")
        else:
            version = int(invoke(work, "dotnet", "--version").split(".")[0])
            (work / "NuGet.Config").write_text(
                "<configuration><packageSources><clear /></packageSources></configuration>")
            (work / "check.csproj").write_text(
                '<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><OutputType>Exe</OutputType>'
                f'<TargetFramework>net{version}.0</TargetFramework></PropertyGroup></Project>')
            invoke(work, "dotnet", "build", "-o", "build")
            return invoke(work, "dotnet", "build/check.dll")
    return invoke(work, binary)


def verify(rules, engine, output):
    actual = [line for line in output.splitlines() if line.startswith("case/")]
    expected = [(f"case/{r.id}/{i}", row) for r in rules for i, row in enumerate(r.cases)]
    if len(actual) != len(expected):
        raise ValueError(f"{engine} returned {len(actual)} results, expected {len(expected)}")
    failures = []
    for (label, row), line in zip(expected, actual):
        tag, value = line.split()
        # Never let relative tolerance cover a whole point at large counts,
        # or an absolute tolerance treat a rare positive probability as zero.
        tolerance = min(1e-6, abs(row[-1]) * 1e-7) if row[-1] else 1e-10
        if tag != label or not math.isclose(float(value), row[-1], rel_tol=0, abs_tol=tolerance):
            failures.append(f"{label} {row[:-1]} expected {row[-1]}, got {line}")
    if failures:
        raise ValueError(f"{engine} failed {len(failures)} checks\n" + "\n".join(failures[:20]))
    return len(expected)


def check(rules, engine):
    with tempfile.TemporaryDirectory(prefix="gdt-kit-") as directory:
        work = Path(directory)
        extension = TARGETS[engine][1]
        for rule in rules:
            (work / (symbol(rule) + extension)).write_text(source(rule, engine), encoding="utf-8")
        test_file = "check" + (".cpp" if engine == "unreal" else extension)
        (work / test_file).write_text(runner(rules, engine), encoding="utf-8")
        return verify(rules, engine, run_native(work, engine))
