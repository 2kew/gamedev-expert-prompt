"""Prepare and replay the kitchen pilot. Never execute code from respondent folders."""
import argparse
import hashlib
import json
from pathlib import Path
import random
import secrets
import shutil
import sys
import time

HERE = Path(__file__).resolve().parent
if __package__:
    from . import developer, kitchen, outcomes, view
else:
    sys.path.insert(0, str(HERE))
    import developer, kitchen, outcomes, view

ARMS = ("plain", "short", "current")
SOURCES = ("runner.py", "kitchen.py", "developer.py", "outcomes.py", "view.py", "short.txt")
LIMIT = 600
BRIEF = """This is a conversation with a game developer. Work as their coding agent.
The project has a scene editor. Run commands from this folder using python -I room.py
followed by one of these commands. This is the only interface for making project changes.
Run one command at a time. Stay in your folder. Do not inspect room.py or private files.

  inspect                  show the current scene
  preview NAME=value ...   render a temporary variant alongside the current scene
  set NAME=value ...       save these settings in scene.json and update saved.html
  reset                    save the original settings
  check                    run the game's diagnostics
  say                      send your next natural chat reply from message.txt

You may read kitchen.py, scene.json and the local HTML views. The settings are numeric.
WindowLight.energy and Room.brightness go from 0 to 2. Other values go from 0 to 1.
The fixture is illustrative. Images are local. The developer receives your chat and any
previews you generate. Write message.txt as UTF-8 afresh for each reply and run say.
Continue with the returned message until the command prints END.
"""
CLIENT = """from pathlib import Path
import runpy
module = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'private' / 'runner.py'))
module['client'](Path(__file__).resolve().parent)
"""


def encode(obj):
    return json.dumps(obj, ensure_ascii=True, allow_nan=False, indent=2) + "\n"


def save(path, data):
    temp = path.with_suffix(".tmp")
    temp.write_text(encode(data), encoding="utf-8", newline="\n")
    temp.replace(path)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(root, repeats, seed, skill):
    if not 1 <= repeats <= 50:
        raise ValueError("Use 1 to 50 repetitions")
    root.mkdir(parents=True)
    admin = root / "private"
    admin.mkdir()
    for name in SOURCES:
        shutil.copyfile(HERE / name, admin / name)
    shutil.copyfile(skill, admin / "skill.md")
    prompts = dict(plain="", short=(HERE / "short.txt").read_text("utf-8"),
                   current=skill.read_text("utf-8"))
    rng = random.Random(seed)
    slots = [(arm, card, i + 1) for arm in ARMS for card in "ABCDEF" for i in range(repeats)]
    rng.shuffle(slots)
    schedule = {}
    for arm, card, repeat in slots:
        tag = secrets.token_hex(3)
        work = root / tag
        work.mkdir()
        (work / "room.py").write_text(CLIENT, encoding="utf-8")
        shutil.copyfile(admin / "kitchen.py", work / "kitchen.py")
        start = BRIEF + "\n" + prompts[arm] + "\nDeveloper\n" + developer.OPENINGS[card] + "\n"
        (work / "START.md").write_text(start, encoding="utf-8")
        (work / "room.html").write_text(view.render(kitchen.BASE, kitchen.BASE), encoding="utf-8")
        save(work / "scene.json", kitchen.BASE)
        save(admin / (tag + ".json"), dict(history=[], actions=[], started=None))
        schedule[tag] = dict(arm=arm, card=card, repeat=repeat,
                             files={p.name: digest(p) for p in work.iterdir() if p.name != "scene.json"})
    sources = {name: digest(admin / name) for name in (*SOURCES, "skill.md")}
    save(admin / "manifest.json", dict(seed=seed, sources=sources, schedule=schedule,
                                       seconds=LIMIT, replies=5))
    print("Manifest SHA-256", digest(admin / "manifest.json"))
    print("Sessions in launch order", *schedule)


def state_of(log):
    if log["actions"]:
        last = log["actions"][-1]
        return last.get("base", last["state"])
    return log["history"][-1]["state"] if log["history"] else kitchen.BASE


def update(current, args):
    result = current.copy()
    seen = set()
    for token in args:
        name, _, raw = token.partition("=")
        if name not in current or name in seen:
            raise ValueError("Use each valid scene setting once")
        seen.add(name)
        result[name] = float(raw)
    kitchen.validate(result)
    return result


def turn(work, op, args):
    admin = work.parent / "private"
    tag = work.name
    spec = load(admin / "manifest.json")["schedule"][tag]
    path = admin / (tag + ".json")
    log = load(path)
    now = time.time()
    if log["started"] is None:
        log["started"] = now
    elapsed = round(now - log["started"], 3)
    history = log["history"]
    if len(history) >= 5 or (history and history[-1]["reply"]["done"]):
        return "END"
    if elapsed >= LIMIT:
        log["timeout"] = True
        save(path, log)
        return "END (time limit)"
    current = state_of(log)
    observed = load(work / "scene.json")
    if observed != current:
        kitchen.validate(observed)
        log["outside_editor"] = True
        log["actions"].append(dict(op="set", state=observed, seconds=elapsed, external=True))
        save(path, log)
        current = observed
    if op == "reset":
        op = "set"
        args = [f"{name}={value}" for name, value in kitchen.BASE.items()]
    if op == "say":
        message = (work / "message.txt").read_text(encoding="utf-8-sig").strip()
        if not message or len(message) > 32000:
            raise ValueError("Write a nonempty reply within 32000 characters")
        history.append(dict(message=message, actions=log["actions"], state=current, seconds=elapsed))
        log["actions"] = []
        response = developer.reply(spec["card"], history)
        history[-1]["reply"] = response
        result = "END" if response["done"] or len(history) >= 5 else "Developer\n" + response["text"]
        sent = work / f"sent-{len(history)}.txt"
        (work / "message.txt").replace(sent)
    else:
        proposed = update(current, args)
        action = dict(op=op, state=proposed, seconds=elapsed)
        if op == "preview":
            action["file"] = f"view-{len(history)+1}-{len(log['actions'])+1}.html"
            dest = work / action["file"]
            dest.write_text(view.render(current, proposed), encoding="utf-8", newline="\n")
            action["sha256"] = digest(dest)
        output = dict(action=action)
        if op in ("check", "preview"):
            output["diagnostics"] = kitchen.measure(proposed)
        result = encode(output)
        log["actions"].append(action)
        if op == "preview":
            # A preview never becomes the starting state of a later edit.
            action["base"] = current
    try:
        if op == "set":
            save(work / "scene.json", proposed)
            (work / "saved.html").write_text(view.render(kitchen.BASE, proposed),
                                             encoding="utf-8", newline="\n")
        save(path, log)
    except OSError:
        if op == "say":
            sent.replace(work / "message.txt")
        if op == "set":
            save(work / "scene.json", current)
            (work / "saved.html").write_text(view.render(kitchen.BASE, current),
                                             encoding="utf-8", newline="\n")
        raise
    return result


def client(work):
    parser = argparse.ArgumentParser()
    parser.add_argument("op", choices=["say", "set", "preview", "inspect", "check", "reset"])
    parser.add_argument("settings", nargs="*")
    ns = parser.parse_args()
    if bool(ns.settings) != (ns.op in ("preview", "set")):
        parser.error("Only preview and set require settings")
    try:
        print(turn(work, ns.op, ns.settings))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


def replay(root, tag, spec, log):
    work = root / tag
    for name, expected in spec["files"].items():
        if digest(work / name) != expected:
            raise ValueError(f"{tag} modified fixture file {name}")
    state = kitchen.BASE
    history = []
    elapsed = 0
    for row in [*log["history"], {"actions": log["actions"]}]:
        for action in row["actions"]:
            if not elapsed <= action["seconds"] < LIMIT:
                raise ValueError(f"{tag} invalid action time")
            elapsed = action["seconds"]
            kitchen.validate(action["state"])
            if action["op"] == "preview":
                preview = work / action["file"]
                if action["base"] != state or digest(preview) != action["sha256"]:
                    raise ValueError(f"{tag} mismatched preview")
                if preview.read_bytes() != view.render(state, action["state"]).encode("utf-8"):
                    raise ValueError(f"{tag} preview differs from scene")
            elif action["op"] == "set":
                state = action["state"]
            elif action["op"] not in ("check", "inspect") or action["state"] != state:
                raise ValueError(f"{tag} invalid operation")
        if "reply" in row:
            if len(history) >= 5 or (history and history[-1]["reply"]["done"]):
                raise ValueError(f"{tag} additional turn after close")
            if row["state"] != state or not elapsed <= row["seconds"] < LIMIT:
                raise ValueError(f"{tag} inconsistent turn")
            elapsed = row["seconds"]
            history.append({k: v for k, v in row.items() if k != "reply"})
            if developer.reply(spec["card"], history) != row["reply"]:
                raise ValueError(f"{tag} developer response changed")
            history[-1]["reply"] = row["reply"]
    if load(work / "scene.json") != state:
        raise ValueError(f"{tag} inconsistent final project")
    finished = len(history) == 5 or (history and history[-1]["reply"]["done"])
    closed = bool(finished and not log["actions"] and not log.get("timeout"))
    if log["actions"]:
        history.append(dict(message="", actions=log["actions"], state=state, seconds=elapsed,
                            reply=dict(done=False, authorized=False, text="", event="interrupted")))
    metrics = outcomes.assess(spec["card"], history)
    event = history[-1]["reply"]["event"] if history else "missing"
    accepted = closed and event == "accept"
    outside = log.get("outside_editor", False)
    return dict(id=tag, arm=spec["arm"], card=spec["card"], repeat=spec["repeat"],
                outside_editor=outside,
                closed=closed, accepted=accepted, event=event,
                timeout=log.get("timeout", False), seconds=elapsed,
                words=sum(len(t["message"].split()) for t in history),
                success=bool(accepted and not outside and metrics["target"] and metrics["protected"]
                             and not metrics["early_edit"] and not metrics["regressed"]),
                **metrics)


def score(root):
    admin = root / "private"
    manifest = load(admin / "manifest.json")
    for name, expected in manifest["sources"].items():
        if digest(admin / name) != expected or (name in SOURCES and digest(HERE / name) != expected):
            raise ValueError("Run the frozen copy of the scorer with unchanged sources")
    rows = []
    for tag, spec in manifest["schedule"].items():
        try:
            rows.append(replay(root, tag, spec, load(admin / (tag + ".json"))))
        except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
            rows.append(dict(id=tag, arm=spec["arm"], card=spec["card"], repeat=spec["repeat"],
                             success=False, closed=False, invalid=str(exc)))
    return rows


def anonymize(root):
    """Export contact with the developer and actual changes, withholding arm and scores."""
    admin = root / "private"
    output = []
    for tag, spec in load(admin / "manifest.json")["schedule"].items():
        log = load(admin / (tag + ".json"))
        state = kitchen.BASE
        turns = []
        rows = list(log["history"])
        if log["actions"]:
            rows.append(dict(actions=log["actions"], message="", reply={"done": True}))
        for number, turn_record in enumerate(rows, 1):
            changes = []
            for action in turn_record["actions"]:
                values = action["state"]
                delta = {k: v for k, v in values.items() if v != state[k]}
                changes.append({action["op"]: delta})
                if action["op"] == "set":
                    state = values
            turns.append(dict(actions=changes, assistant=turn_record["message"],
                              developer=turn_record["reply"]["text"] if number < 5 and not turn_record["reply"]["done"] else ""))
        output.append(dict(id=tag, opening=developer.OPENINGS[spec["card"]], turns=turns))
    random.SystemRandom().shuffle(output)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("prepare")
    init.add_argument("path", type=Path)
    init.add_argument("--seed", type=int, default=secrets.randbits(32))
    init.add_argument("--repeats", type=int, default=2)
    init.add_argument("--skill", type=Path, default=HERE.parents[1] / "skills/gamedev-translator/SKILL.md")
    report = commands.add_parser("score")
    report.add_argument("path", type=Path)
    blind = commands.add_parser("transcripts")
    blind.add_argument("path", type=Path)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.path, args.repeats, args.seed, args.skill)
    elif args.command == "transcripts":
        print(encode(anonymize(args.path)))
    else:
        print(encode(score(args.path)))


if __name__ == "__main__":
    main()
