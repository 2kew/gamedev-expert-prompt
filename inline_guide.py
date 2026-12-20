"""Small, stateless teaching turns. All images served here come from the installed copy."""
import json
from copy import deepcopy
from pathlib import Path
import re
import stat

import lessons
import teaching

ROOT = Path(__file__).resolve().parent
ILLUSTRATIONS = {
    "reflections": "Compare the wet floor. Light and architecture reappear below their sources.",
    "shafts": "With scattering, the path of light through the air becomes visible.",
    "occlusion": "Look where objects meet the floor. Small contact areas darken.",
    "bounce": "Indirect light carries color from bright surfaces into shade.",
    "shadows": "Compare the edge of the cast shadow. The transition softens.",
    "fog": "The same valley with distance haze, low mist, a fog bank and light shafts.",
    "distance": "The far ridge fades while the trail remains visible.",
    "height": "Low mist hides the valley floor while the roof stays visible.",
    "local": "Mist hides the crossing but leaves its approach clear.",
    "coyote": "A press just after leaving a ledge still jumps. A later press misses the window.",
    "buffer": "A press just before landing is remembered. An earlier press expires.",
}
LAB_IDS = frozenset(row["id"] for row in lessons.guidance())
ASSETS = {f"assets/comparisons/{key}.jpg" for key in ILLUSTRATIONS}
ASSETS.update(f"assets/lab-pairs/{key}.jpg" for key in LAB_IDS)
PAIR_INDEX = "assets/lab-pairs/index.json"
# Fixed publisher-hosted reference pairs. Do not fetch these during a tool call.
_MEDIA = "https://images.nvidia.com/geforce-com/international/"
_CONTROL = "https://www.nvidia.com/en-gb/geforce/guides/control-graphics-and-performance-guide/"


def _reference(game, article, section, slug, number, a, b, suffix, observation):
    folder = game.lower().replace(" ", "-")
    base = f"{folder}/{folder}-{slug}"
    return dict(game=game, url=article, locator=section, observation=observation,
                comparison=f"{_MEDIA}comparisons/{base}-interactive-comparison-{number}-{b}-vs-{a}.html",
                frames=[dict(label=preset.title(), url=f"{_MEDIA}images/{base}-{number}-{preset}.{suffix}")
                        for preset in (a, b)])


REFERENCES = {
    "reflections": _reference("Control", _CONTROL, "Screen Space Reflections Quality (SSR), first comparison",
                              "screen-space-reflections", "001", "medium", "high", "jpg",
                              "Compare the clarity of reflected detail on Medium and High. Both views use reflections."),
    "occlusion": _reference("Control", _CONTROL, "Screen Space Ambient Occlusion (SSAO), first comparison",
                            "screen-space-ambient-occlusion", "001", "off", "on", "jpg",
                            "With ray tracing disabled, look for extra shading where surfaces meet."),
    "shafts": _reference("Fallout 4", "https://www.nvidia.com/en-us/geforce/news/fallout-4-graphics-performance-and-tweaking-guide/",
                         "Godrays Quality, example 006", "god-rays-quality", "006", "off", "ultra", "png",
                         "Compare the shafts of sunlight with Godrays Quality off and on Ultra."),
}


def _read(path, limit):
    if path not in ASSETS and path != PAIR_INDEX:
        return None
    try:
        actual = ROOT
        for name in Path(path).parts:
            actual /= name
            info = actual.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return None
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            return None
        with actual.open("rb") as stream:
            data = stream.read(limit + 1)
        return data if len(data) <= limit else None
    except OSError:
        return None


def image_bytes(path):
    data = _read(path, 256 * 1024)
    return data if data and data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9") else None


def _illustration(choice, fog_set):
    key = choice["id"]
    if fog_set:
        key = "fog"
    if key in ILLUSTRATIONS and choice.get("lesson") not in ("light-02", "light-03"):
        path = f"assets/comparisons/{key}.jpg"
        caption = ILLUSTRATIONS[key]
    else:
        lab = choice.get("lesson")
        if not isinstance(lab, str) or lab not in LAB_IDS:
            return None
        path = f"assets/lab-pairs/{lab}.jpg"
        try:
            pair = json.loads(_read(PAIR_INDEX, 65536) or b"{}")[lab]
            note = {
                "combat": "Windup, hitstop and knockback all change. Match two of them before judging the third.",
                "audio": "Mint shows bell gain, lilac reverb and gold backing. Distance, blocking, reverb and ducking all change.",
            }.get(lab, lessons.by_id(lab)["why"])
            caption = f"A · {pair['a']} / B · {pair['b']}. " + note
        except (ValueError, KeyError, TypeError):
            return None
    if image_bytes(path):
        return dict(path=path, caption=caption, kind="Original demonstration")
    return None


def _selection(guidance, pick):
    if isinstance(pick, str) or len(pick) > 8:
        raise ValueError("Pick one or more of the displayed options.")
    ids = [row["id"] for row in guidance["choices"]]
    names = {row["term"].casefold(): row["id"] for row in guidance["choices"]}
    chosen = []
    for value in pick:
        if not isinstance(value, str):
            raise ValueError("Use a choice ID or displayed number as a string.")
        if value not in ids:
            value = names.get(value.strip().casefold(), value)
        if value in map(str, range(1, len(ids) + 1)):
            value = ids[int(value) - 1]
        if value not in ids or value in chosen:
            raise ValueError("Use distinct choices from this request.")
        chosen.append(value)
    return chosen


def enrich(query, result, rows, terms, games, *, pick=(), images=True, blocked=(), preferred=()):
    guidance = teaching.guide(query, result, rows, terms, games, blocked=blocked)
    # A generic word such as "responsive" can resolve to an unrelated mechanic.
    # Do not carry that tentative plan into a ground-control decision or its graph.
    motion_ids = {c["id"] for c in (guidance or {}).get("choices", [])} & {"acceleration", "deceleration"}
    goal, _, alternatives = teaching._scope(query)
    if (not result.get("architecture") and not result.get("game") and not result.get("profile")
            and not result.get("game_choices") and not alternatives
            and not (result.get("brief") or {}).get("conflicts")
            and (motion_ids or (not guidance and teaching._ground_motion(goal, "")))):
        if not motion_ids or not set((result.get("brief") or {}).get("selected", ())) <= motion_ids:
            result.update(status="clarify", choices=[], reviewed=[], glossary=[], candidates=[], brief=None)
            result.pop("engine_guidance", None)
        if (result.get("lesson") or {}).get("id") == "movement":
            result.pop("lesson")
        if not motion_ids:
            result["warnings"].append("Keep the protected movement settings. Is the delay on input, or when reversing direction?")
            if pick:
                raise ValueError("There are no selectable options for this request.")
            return
    if not guidance:
        if pick:
            raise ValueError("There are no selectable options for this request.")
        brief = result.get("brief")
        if (result.get("status") == "clarify" and brief and not brief["selected"]
                and not brief["conflicts"] and not result.get("architecture")
                and (question := teaching.blocked_question(query))):
            result["choices"] = []
            brief.update(choices=[], questions=[question])
        return
    numbers = {c["id"]: i for i, c in enumerate(guidance["choices"], 1)}
    if pick:
        selected = _selection(guidance, pick)
        guidance = teaching.guide(query, result, rows, terms, games, selected=selected, blocked=blocked)
    elif preferred:
        matches = [c["id"] for c in guidance["choices"] if c["id"] in preferred]
        if matches:
            guidance["recommended"] = matches
    choices = guidance["choices"]
    fog_set = {c["id"] for c in choices} == {"distance", "height", "local", "shafts"}
    visual = images and not re.search(
        r"\b(?:text[- ]only|(?:just|only|plain) text|(?:no|without|skip|avoid|"
        r"(?:don['’]?t|do not|never) (?:show|include|embed|attach|send|use|display))"
        r"(?: any| me| the| inline)* (?:images?|illustrations?|pictures?|pics?|diagrams?|screenshots?|visuals?))\b", query, re.I)
    for choice in choices:
        choice["number"] = numbers[choice["id"]]
        if visual:
            if pair := _illustration(choice, fog_set):
                choice["illustration"] = pair
            if choice["id"] in REFERENCES and choice["term"] != "Light shafts":
                choice["game_comparison"] = deepcopy(REFERENCES[choice["id"]])
    if visual:
        guidance["image_order"] = [
            dict(choices=[c["id"] for c in choices if c.get("illustration") == shot],
                 caption=shot["caption"]) for shot in featured(guidance)]
    result["guidance"] = guidance


def featured(guidance):
    """Limit the first turn to two distinct visual comparisons."""
    choices = guidance["choices"]
    preferred = guidance.get("recommended", [])
    seen = set()
    for row in sorted(choices, key=lambda c: c["id"] not in preferred):
        shot = row.get("illustration")
        if shot and shot["path"] not in seen:
            seen.add(shot["path"])
            yield shot
            if len(seen) == 2:
                break


def markdown(guidance):
    choices = guidance["choices"]
    lines = [f"## {guidance['question']}", ""]
    focus = len(choices) == 1 or guidance.get("selected")
    for row in choices:
        lines.append(f"- **{row['number']} · {row['term']}** — {row['outcome']}")
        if "comparison" in row:
            lines.append(f"   - {row['comparison']}")
        if focus:
            lines += [f"   - Approach — {row['approach']}", f"   - Tradeoff — {row['tradeoff']}",
                      f"   - Check — {row['test']}"]
    if not focus:
        recommended = [str(i) for i, c in enumerate(choices, 1) if c["id"] in guidance["recommended"]]
        if recommended:
            lines += ["", "**Start with " + " + ".join(recommended) + ".**"]
    lines += ["", guidance["follow_up"]]
    for shot in featured(guidance):
        lines += ["", f"![{shot['caption']}]({shot['path']})", f"*Original demonstration · {shot['caption']}*"]
    for row in choices:
        if ref := row.get("game_comparison"):
            lines += ["", f"[{ref['game']} · {ref['locator']}]({ref['comparison']}) — {ref['observation']}"]
        elif ex := row.get("example"):
            lines += ["", f"[{ex['game']}]({ex['url']}) — {ex['observation']} ({ex.get('locator') or ex['kind']})"]
        else:
            continue
        if not focus:
            break
    return "\n".join(lines)
