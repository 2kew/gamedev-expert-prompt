"""Generate one self-contained module per rule. The native checks use these exact files."""

from .rules import ARITY, catalog


TARGETS = {
    "unity": ("C#", ".cs", "C# 5+ with System.Math",
              "Place under Assets. Call the static method from the owning component and cast the result to float if needed."),
    "godot": ("GDScript", ".gd", "Godot 4.x",
              "Place at res:// or change the preload path. Call the static function from the owning node."),
    "unreal": ("C++", ".h", "C++17 with <cmath>",
               "Place beside the calling .cpp in the game module. Include the header there and call from native code."),
    "threejs": ("JavaScript", ".mjs", "ES2015 modules with Math",
                "Import from a sibling module and apply the return value before rendering the scene."),
    "bevy": ("Rust", ".rs", "Rust edition 2021 with std",
             "Declare the sibling module once at file scope and call inside the system that writes this component."),
    "custom": ("Python", ".py", "Python 3.10+",
               "Put the sibling module on the import path and call it from the owning simulation or presentation loop."),
}


def render(node, names, engine, grouped=False):
    op, *children = node
    if op == "slot":
        return "v_" + names[children[0]]
    if op == "number":
        return repr(children[0]) + ("_f64" if engine == "bevy" else "")
    # Parenthesize operands wherever precedence could change the expression.
    nest = op not in ARITY and op != "if"
    parts = [render(item, names, engine, nest or (op == "if" and engine != "bevy"))
             for item in children]

    def group(value):
        return f"({value})" if grouped else value

    plain = engine in ("custom", "godot")
    if op == "if":
        test, yes, no = parts
        if plain:
            return group(f"{yes} if {test} else {no}")
        if engine == "bevy":
            return group(f"if {test} {{ {yes} }} else {{ {no} }}")
        return group(f"{test} ? {yes} : {no}")
    if op == "neg":
        return group(f"-{parts[0]}")
    if op == "not":
        return group(f"not {parts[0]}" if plain else f"!{parts[0]}")
    if op not in ARITY:
        if not plain:
            op = {"and": "&&", "or": "||"}.get(op, op)
        return group(f" {op} ".join(parts))

    if engine == "unity":
        fn = "System.Math." + ("Ceiling" if op == "ceil" else op.capitalize())
    elif engine == "unreal":
        fn = "std::" + {"min": "fmin", "max": "fmax"}.get(op, op)
    elif engine == "threejs":
        fn = "Math." + op
    elif engine == "bevy":
        fn = "f64::" + {"pow": "powf", "log": "ln"}.get(op, op)
    elif engine == "godot":
        fn = op + "f" if op in ("min", "max", "abs", "floor", "ceil") else op
    else:
        fn = op if op in ("abs", "min", "max") else "math." + op
    return f"{fn}({', '.join(parts)})"


def symbol(rule):
    return "gdt_" + rule.id.replace("-", "_")


def call(rule, engine, values):
    name = symbol(rule)
    args = ", ".join(render(("number", value), (), engine) for value in values)
    ref = {
        "custom": name + ".sample",
        "bevy": name + "::sample",
        "unity": name + ".Sample",
        "threejs": name,
        "godot": f'preload("res://{name}.gd").sample',
        "unreal": "gdt::" + name,
    }
    return f"{ref[engine]}({args})"


def source(rule, engine):
    name = symbol(rule)
    # Each signature also defines the local declaration, statement end and closing braces.
    layouts = {
        "custom": ("import math\n\ndef sample(@) -> float:", "{}: float", "", "", ""),
        "bevy": ("pub fn sample(@) -> f64 {", "{}: f64", "let ", ";", "}"),
        "unity": (f"public static class {name}\n{{\n    public static double Sample(@)\n    {{",
                  "double {}", "double ", ";", "    }\n}"),
        "unreal": ("#pragma once\n#include <cmath>\nnamespace gdt {\ninline double " + name + "(@) {",
                   "double {}", "const double ", ";", "}\n}"),
        "threejs": ("export function " + name + "(@) {", "{}", "const ", ";", "}"),
        "godot": ("extends RefCounted\n\nstatic func sample(@) -> float:", "{}: float", "var ", "", ""),
    }
    header, parameter, declaration, end, close = layouts[engine]
    params = ", ".join(parameter.format("v_" + item) for item in rule.inputs)
    comment = "#" if engine in ("godot", "custom") else "//"
    indent = "        " if engine == "unity" else "    "
    args = ", ".join(map(str, rule.cases[0][:-1]))
    lines = [f"{comment} {rule.id} | {rule.output}", f"{comment} {rule.tuning}",
             f"{comment} Example ({args}) -> {rule.cases[0][-1]}", header.replace("@", params)]
    locals_ = rule.names[len(rule.inputs):]
    for var, expr in zip(locals_, rule.steps[:-1]):
        lines.append(f"{indent}{declaration}v_{var} = {render(expr, rule.names, engine)}{end}")
    value = render(rule.steps[-1], rule.names, engine)
    lines.append(f"{indent}return {value}{end}")
    if close:
        lines.append(close)
    return "\n".join(lines) + "\n"


def describe(rule, engine):
    if engine not in TARGETS:
        raise ValueError(f"Unknown engine {engine!r}")
    language, extension, requires, guidance = TARGETS[engine]
    name = symbol(rule)
    filename = name + extension
    setup = {
        "custom": f"import {name}\n",
        "bevy": f"mod {name};\n",
        "unity": "",
        "godot": "",
        "threejs": f'import {{ {name} }} from "./{filename}";\n',
        "unreal": f'#include "{filename}"\n',
    }[engine]
    binding = dict(unity="double", godot="var", unreal="const double", bevy="let", threejs="const")
    prefix = binding[engine] + " " if engine in binding else ""
    end = "" if engine in ("custom", "godot") else ";"
    example = setup + prefix + "result = " + call(rule, engine, rule.cases[0][:-1]) + end
    return dict(**rule.info(), engine=engine, language=language, filename=filename, requires=requires,
                integration=guidance, example=example, code=source(rule, engine))


def show(rule_id, engine):
    if rule_id not in catalog():
        raise ValueError(f"Unknown rule {rule_id!r}. Try python -m kit find.")
    return describe(catalog()[rule_id], engine)
