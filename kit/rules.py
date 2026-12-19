"""Read-only catalog and restricted, typed expression parser for trusted packs."""

import ast
import math
import re
from dataclasses import dataclass
from functools import cache
from types import MappingProxyType

from .packs import PACKS


BINARY = {ast.Add: "+", ast.Sub: "-", ast.Mult: "*", ast.Div: "/"}
COMPARE = {ast.Eq: "==", ast.NotEq: "!=", ast.Lt: "<", ast.LtE: "<=", ast.Gt: ">", ast.GtE: ">="}
ARITY = {name: 1 for name in "abs floor ceil sqrt sin cos exp log".split()}
ARITY.update({name: 2 for name in "min max atan2 pow".split()})


def number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError(f"Expected a finite number, found {value!r}")
    return float(value)


def expression(node, names, boolean=False):
    """Lower whitelisted AST nodes to tuples. Names use slots for structural comparison."""
    def scalar(item):
        return expression(item, names)

    def predicate(item):
        return expression(item, names, True)

    if boolean:
        if isinstance(node, ast.Compare) and len(node.ops) == 1 and type(node.ops[0]) in COMPARE:
            return COMPARE[type(node.ops[0])], scalar(node.left), scalar(node.comparators[0])
        if isinstance(node, ast.BoolOp):
            return ("and" if isinstance(node.op, ast.And) else "or", *map(predicate, node.values))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return "not", predicate(node.operand)
    else:
        if isinstance(node, ast.Name) and node.id in names:
            return "slot", names.index(node.id)
        if isinstance(node, ast.Constant):
            return "number", number(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in BINARY:
            return BINARY[type(node.op)], scalar(node.left), scalar(node.right)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return "neg", scalar(node.operand)
        if isinstance(node, ast.IfExp):
            return "if", predicate(node.test), scalar(node.body), scalar(node.orelse)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            if ARITY.get(node.func.id) == len(node.args):
                return (node.func.id, *map(scalar, node.args))
    kind = "predicate" if boolean else "number"
    raise ValueError(f"Unsupported {kind} expression {ast.unparse(node)}")


@dataclass(frozen=True)
class Rule:
    domain: str
    id: str
    inputs: tuple[str, ...]
    names: tuple[str, ...]
    steps: tuple[tuple, ...]
    output: str
    tuning: str
    cases: tuple[tuple[float, ...], ...]

    def info(self):
        return dict(domain=self.domain, id=self.id, inputs=list(self.inputs), output=self.output,
                    tuning=self.tuning, cases=[list(row) for row in self.cases])


def parse(domain, rule_id, params, source, output, tuning, cases):
    for key in (domain, rule_id):
        if not re.fullmatch("[a-z][a-z0-9]*(-[a-z0-9]+)*", key):
            raise ValueError(f"Invalid ID {key!r}")
    if not output or not tuning or any(not s.isprintable() for s in (output, tuning)):
        raise ValueError("Expected single-line output description and tuning advice")
    inputs = tuple(params.split())
    names = list(inputs)
    *assignments, result = ast.parse(source.strip()).body
    steps = []
    for assignment in assignments:
        if not (isinstance(assignment, ast.Assign) and len(assignment.targets) == 1
                and isinstance(assignment.targets[0], ast.Name)):
            raise ValueError("Use single-name assignments")
        steps.append(expression(assignment.value, names))
        names.append(assignment.targets[0].id)
    if not inputs or len(set(names)) != len(names) or not isinstance(result, ast.Expr):
        raise ValueError("Use unique names and end with a result")
    if not all(re.fullmatch("[a-z][a-z0-9_]*", n) for n in names):
        raise ValueError("Invalid input or local name")
    steps.append(expression(result.value, names))
    used = set()

    def collect(node):
        op, *children = node
        if op == "slot":
            used.add(children[0])
        elif op != "number":
            for item in children:
                collect(item)

    for step in steps:
        collect(step)
    unused = [name for i, name in enumerate(names) if i not in used]
    if unused:
        raise ValueError(f"Unused input or local {unused}")
    rows = tuple(tuple(map(number, row)) for row in cases)
    if (any(len(row) != len(inputs) + 1 for row in rows)
            or len({row[:-1] for row in rows}) != len(rows) or len({row[-1] for row in rows}) < 2):
        raise ValueError("Expected distinct input rows followed by at least two different outcomes")
    return Rule(domain, rule_id, inputs, tuple(names), tuple(steps), output, tuning, rows)


@cache
def catalog(pack=None):
    records = [entry for key, entries in PACKS.items() if pack is None or pack == key for entry in entries]
    if not records:
        raise ValueError(f"Empty or unknown pack {pack!r}")
    rules, bodies = {}, {}
    for record in records:
        try:
            rule = parse(*record)
        except (SyntaxError, ValueError, TypeError) as error:
            raise ValueError(f"{record[1]}: {error}") from error
        if rule.id in rules:
            raise ValueError(f"Repeated ID {rule.id}")
        if rule.steps in bodies:
            raise ValueError(f"Identical implementations {rule.id} and {bodies[rule.steps]}")
        rules[rule.id] = rule
        bodies[rule.steps] = rule.id
    return MappingProxyType(rules)


def find(query="", limit=5):
    """Prefer exact catalog IDs, then matches in the ID, domain and description."""
    if limit < 1:
        raise ValueError("Limit must be positive")
    skip = {"a", "an", "and", "at", "for", "from", "i", "in", "is", "my", "of", "the", "to", "with"}
    terms = [word for word in re.findall("[a-z0-9]+", query.lower()) if word not in skip]

    def score(rule):
        title = rule.id.split("-")
        details = set(re.findall("[a-z0-9]+", (rule.domain + " " + rule.output).lower()))
        return (100 if terms == [word for word in title if word not in skip] else 0) + sum(
            4 if word in title else 1 if word in details else 0 for word in terms)

    ranked = sorted(catalog().values(), key=lambda r: (-score(r), r.id))
    return [r.info() for r in ranked if not query.strip() or score(r)][:limit]
