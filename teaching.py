"""Turn an offline answer into a small, stateless choice of player outcomes."""
import re
from collections.abc import Sequence

import gamedev
import lessons
import recipes
import systems


_LIGHT = [
    dict(id="reflections", term="Screen space reflections", lesson="surface-01",
         outcome="See moving scenery reflected in puddles and polished floors.",
         approach="Trace through visible depth and reuse the camera image for nearby detail.",
         tradeoff="Screen space reflections (SSR) miss hidden or off-screen objects.",
         test="Keep a puddle visible and pan until the reflected building leaves the screen. Watch for a sudden pop."),
    dict(id="shafts", term="Volumetric lighting", lesson="light-01",
         outcome="Follow a beam of light through dusty air to a doorway.",
         approach="Sample how much light reaches the air along the view, letting blockers cut the beam.",
         tradeoff="More samples cost frame time. Dense scattering can hide silhouettes.",
         test="Move across the beam and close the door. Check that the beam ends at the door without trailing."),
    dict(id="occlusion", term="Ambient occlusion", lesson="light-12",
         outcome="See where a crate touches the floor.",
         approach="Darken sheltered creases slightly. Tune the radius to the size of nearby gaps.",
         tradeoff="A wide radius can leave dirty halos around props.",
         test="Lift the crate and check that the darkening fades as the gap opens."),
    dict(id="bounce", term="Global illumination", lesson="light-06",
         outcome="Read the shape of a room beyond the patch of sunlight.",
         approach="Let light bounce from lit surfaces onto nearby walls and floors.",
         tradeoff="Precomputed light can go stale when the scene changes. Live updates cost frame time.",
         test="Hold exposure fixed and compare the unlit side of a doorway with and without bounced light."),
    dict(id="shadows", term="Penumbra", lesson="light-09",
         outcome="Judge how far a platform floats above the floor.",
         approach="Tune the light source size so the shadow edge softens as the gap opens.",
         tradeoff="An overly soft edge makes contact hard to judge.",
         test="Raise a box slowly. Its shadow should start sharp at contact and soften as it rises."),
]
_CONTACT = dict(id="contact-shadows", term="Contact shadows",
                outcome="See a thin shadow under a boot or a nearby railing.",
                approach="Check for close blockers toward the light to fill gaps in the main cast shadow.",
                tradeoff="Screen-space checks can miss blockers outside the camera view.",
                test="Rotate the light. The short shadow should follow it and stay attached to the boot.")
_JUMP = [
    dict(id="coyote", term="Coyote time",
         outcome="A jump pressed just after walking off a ledge still works.",
         approach="Tune a short grace window after losing support without jumping. Spend it on the first jump.",
         tradeoff="Too much grace lets players clear gaps they should miss.",
         test="Walk off and press just inside and outside the window. Only the first should work. Check for a second jump in midair."),
    dict(id="buffer", term="Jump buffering",
         outcome="A jump pressed just before landing fires on touchdown.",
         approach="Tune how long an early press stays valid. Consume it once on landing and clear it on respawn.",
         tradeoff="A long buffer can cause an unwanted hop after the player changes plans.",
         test="Tap just before landing, then earlier than the window. Check for one jump on the first run and none on the second."),
]
_FOG = {
    "Distance fog": ("distance", "Keep the path clear while the far ridge fades."),
    "Height fog": ("height", "Navigate by rooftops above low mist."),
    "Local fog volume": ("local", "Hide one crossing while keeping its approach clear."),
    "Volumetric fog": ("shafts", "Spot a way out by the light cutting through mist."),
}
_NEXT = {
    "acceleration": "How far should a short tap move the player?",
    "deceleration": "How far should you coast after releasing at full speed?",
    "reflections": "Must moving objects stay visible in the reflection after they leave the screen?",
    "reflection-probe": "Which room transitions need a smooth blend between captures?",
    "shafts": "Should the beam move with a light or stay fixed in one opening?",
    "contact-shadows": "Which small object needs a sharper shadow against the ground?",
    "occlusion": "What is the smallest gap where players still need to see daylight?",
    "bounce": "Will doors or lights change during play enough to require live updates?",
    "shadows": "How high above the floor should the shadow first look soft?",
    "coyote": "How far past the edge should a player at full speed still be able to jump?",
    "buffer": "Should releasing the button before landing cancel the queued jump?",
    "distance": "How far ahead must players see the next turn?",
    "height": "Which hazards near the ground must stay visible?",
    "local": "Where on the approach should players first lose sight of the crossing?",
}
_SIGNALS = {
    "reflections": r"reflections?(?! (?:probes?|captures?))|ssr",
    "shafts": r"volumetrics?(?: lights?| lighting)?|(?:light|sun|sunlight|moonlight) (?:shafts?|beams?|rays?)|god ?rays?|sunbeams?|"
              r"(?:shafts?|beams?|rays?) of (?:sunlight|light|sunshine|moonlight)|"
              r"(?:sunlight|light|moonlight) stream(?:s|ing)? (?:in|through)|"
              r"beams? (?:coming )?(?:through|at) (?:the |a )?(?:window|skylight)s?",
    "occlusion": r"(?:ambient|ambulant) occlusion|ssao|ao",
    "contact-shadows": r"contact shadows?",
    "bounce": r"global illumination|gi|(?:bounce[ds]?|indirect) light(?:ing)?|light bounces?",
    "shadows": r"(?<!contact )shadows?|penumbra",
    "coyote": r"coyote time|ledge grace|late jump forgiveness|jump\w* (?:just )?after (?:leaving|walking off)",
    "buffer": r"jump buffer(?:ing)?|buffered jumps?|jump (?:right |just )?before landing",
}


def _has(text, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", text))


def _scope(query):
    """Share list/contrast boundaries with composition, including postposed refusals."""
    text = lessons.normalize_methods(systems._normalize(query)).replace("anything but", "except")
    # Keep protected settings out of the positive cues, even when the request
    # continues with an unrelated change. Collect these before scope drops commas.
    preserve = (r"\b(?:leave|keep) ((?:(?!\b(?:leave|keep|but)\b)[^;.!?]){1,240}?) "
                r"(?:alone|unchanged|intact|the same|as is)\b")
    fixed = re.findall(preserve, text)
    text = re.sub(preserve, " ", text)
    text = re.sub(r"\b(?:turn off|switch off|get rid of)\b", "disable", text)
    text = re.sub(r",\s*(?=only\b|(?:lighting|reflections?) only\b)", " but ", text)
    effects = "|".join(_SIGNALS.values()) + r"|lighting|fog|mist|bloom|reflection probes?"
    text = re.sub(r"\b(" + effects + r") (?:is |are |should be |to be )?"
                  r"(?:off|disabled|removed|excluded|unwanted|not (?:wanted|needed|required))\b",
                  r"disable \1", text)
    wanted, denied, exceptions, alternatives = systems.scope(text)
    return " ".join(wanted), " ".join(denied + exceptions + fixed), alternatives


def _example(record, games, veto):
    """Never promote a related term's example or guess a missing source locator."""
    examples = gamedev._examples(record, games) if "id" in record else record.get("examples", ())
    fields = ("observation", "url", "locator", "kind")
    for item in examples:
        title = item.get("game") or item.get("title")
        if (item.get("id") == "celeste" and title == "Celeste" and
                item.get("url") == "https://maddymakesgames.com/articles/celeste_and_forgiveness/"):
            # The original catalog has one shared paragraph. Cite just the
            # developer's section on this mechanic, never the diagram's timings.
            sections = {
                "coyote-time": ("1. Coyote Time", "Players can still jump briefly after stepping off a ledge."),
                "jump-buffering": ("2. Jump Buffering", "Pressing and holding jump just before touchdown can trigger takeoff on landing."),
            }
            if record.get("id") in sections:
                locator, observation = sections[record["id"]]
                return dict(game=title, url=item["url"], locator=locator, observation=observation, kind="behavior")
        if _has(veto, "ray tracing|raytracing|rtx") and _has(item.get("observation", "").lower(), "ray tracing"):
            continue
        if title and all(item.get(field) for field in fields):
            return {"game": title, **{field: item[field] for field in fields}}


def _fog(design, lesson):
    choices = []
    check = next((s for s in design.get("checks", ()) if _has(s.casefold(), "fog|mist|haze")),
                 "Walk the route and check that the next safe turn stays visible.")
    for option in design.get("options", ()):
        term = option["title"]
        if (term not in _FOG or term in design.get("excluded_terms", ())
                or (lesson == "light-02" and term != "Distance fog")):
            continue
        key, outcome = _FOG[term]
        choices.append(dict(id=key, term=term, lesson=lesson or "fog", outcome=outcome,
                            approach=option["approach"], tradeoff=option["tradeoff"], test=check))
    if choices:
        return ("What should the fog hide from players?", choices, ["distance"],
                "Which landmark must players see before they commit to the next turn?")


def _lighting(goal, veto, blocked, lesson):
    # Match specific phrases before interpreting a remaining "lighting" as a broad goal.
    if lesson and lesson != "light" and all(lesson != card["lesson"] for card in _LIGHT):
        return None
    cards = [*_LIGHT, _CONTACT]
    specific = {c["id"] for c in cards if _has(goal, _SIGNALS[c["id"]])}
    no_ssr = _has(veto, "ssr|screen space")
    if _has(goal, "shafts?") and (specific or _has(goal, "lighting")):
        specific.add("shafts")
    broad = re.sub(r"\b(?:volumetric|bounce[ds]?|indirect) lighting\b", "", goal)
    requested_beam = "shafts" in specific
    if _has(broad, "lighting") and (not specific or "reflections" in specific or not _has(goal, "only")):
        specific.update(("shafts", "occlusion", "bounce", "shadows"))
    choices = []
    for item in cards:
        key = item["id"]
        if (key == "reflections" and key in specific and (specific == {key} or requested_beam)
                and no_ssr and not _has(goal, "ssr|screen space")
                and not _has(veto, r"probes?|captures?|(?<!screen space )reflections?")
                and "Reflection probe" not in blocked):
            choices.append(dict(id="reflection-probe", term="Reflection probe",
                                outcome="See the surrounding room reflected even when looking away from it.",
                                approach="Capture each room from a point inside it and blend the captures at doors.",
                                tradeoff="A fixed capture misses moving objects and can misplace nearby details.",
                                test="Carry a polished prop between rooms and watch for a sudden change in color."))
            continue
        if key == "reflections" and no_ssr:
            continue
        if key == "contact-shadows" and _has(veto, "shadows?"):
            continue
        if key not in specific or item["term"] in blocked or _has(veto, _SIGNALS[key]):
            continue
        if key == "shafts" and _has(veto, r"fog(?! of war)|mist|haze|shafts?|beams?|rays?(?! trac)"):
            continue
        if key == "occlusion" and _has(veto, r"(?<!audio )occlusion"):
            continue
        if key == "bounce" and _has(veto, r"bounce|indirect"):
            continue
        card = item.copy()
        if key == "reflections" and "Reflection probe" not in blocked and not _has(veto, "probes?|captures?"):
            card["approach"] += " Blend to a reflection probe for a captured view of the room where the trace fails."
            card["tradeoff"] += " A probe can miss changes in the scene."
        choices.append(card)
    if choices:
        if _has(goal, "kitchens?|countertops?|counters?"):
            for card in choices:
                if card["id"] == "reflections":
                    card.update(outcome="See the window reflected in the countertop as you move.",
                                test="Hold the counter in view and pan the window off screen. Watch for a sudden change in the reflection.")
                elif card["id"] == "shafts":
                    card.update(outcome="See the path of the light through the air above the counter.",
                                test="Hold exposure fixed. Move a dark utensil across the shaft and check that its silhouette stays readable.")
        return ("What should players notice first in the scene?", choices, ["reflections", "shafts" if requested_beam else "bounce"],
                "Which surface or landmark should players be able to read while the camera moves?")


_STOP_TIME = r"\bstop in ([1-9][0-9]{0,3}) ?(?:ms|milliseconds?)\b"


def _stop_example(goal, duration):
    # Scoped text keeps speeds belonging to protected settings out of the math.
    if duration:
        goal = re.sub(_STOP_TIME + r" (?:at|from)\b", "stop from", goal)
    speeds = re.findall(r"\b(?:run(?:s|ning)? at|sprint(?:s|ing)? at|(?:ground |running |release |player )speed(?: is| of)?|"
                        r"(?:releas(?:e|ing)|let go) (?:at|from)|stop from) "
                        r"([0-9]{1,6}(?:\.[0-9]{1,6})?)\s*(?:m/s|met(?:er|re)s? per second)\b", goal)
    speed = float(speeds[0]) if len(speeds) == 1 else 6
    times = [int(duration[1])] if duration else [200, 100]
    distances = [f"A {ms} ms stop travels {speed * ms / 20:g} cm." for ms in times]
    return f"Illustration from {speed:g} m/s under constant braking. " + " ".join(distances)


def _ground_motion(goal, veto, original=""):
    """Separate start and release response from a change in top speed."""
    if _has(goal, r"camera|vehicle|car|airborne|mid ?air|in (?:the )?air|air control|swimming|flight|enemy|enemies|mouse|cursor|aim"):
        return None
    if not _has(goal, r"movement|character|player|walking|running|controls|ground input|i let go|i release"):
        return None
    stop = (r"stop(?:ping|s)? (?:faster|sooner|quicker|more quickly)|brakes? too slowly|"
            r"slid(?:es?|ing) (?:too far )?(?:after|when|once) (?:i |you |we )?(?:let go|releas\w*|stop moving)")
    duration = re.search(_STOP_TIME, goal)
    start = r"(?:slow|sluggish) (?:start|to start)|takes? too long to (?:start|speed up|get moving)"
    broad = _has(goal, r"movement|walking|running") and _has(goal, r"responsive|unresponsive|sluggish|clunky")
    starting, stopping = _has(goal, start), bool(duration) or _has(goal, stop)
    if not (starting or stopping or broad):
        return None
    choices = []
    if (starting or (broad and not stopping)) and not _has(veto, r"acceleration|start\w*|speeding up"):
        choices.append(dict(id="acceleration", term="Acceleration",
                            outcome="Get moving sooner while keeping the same top speed.",
                            approach="Shorten the time to reach full ground speed from rest. Keep the input dead zone fixed.",
                            tradeoff="A very fast ramp makes tiny adjustments harder.",
                            test="Try the same short tap and a sustained run. Compare first-step distance and final speed.",
                            comparison="Illustration at 6 m/s with a linear ramp. In 120 ms a 240 ms ramp reaches 3 m/s, a 120 ms ramp reaches 6 m/s."))
    if (stopping or (broad and not starting)) and not _has(veto, r"deceleration|brak\w*|stop\w*|release distance|coast\w*"):
        # Scope normally treats periods as clause separators. Preserve decimals
        # only for reading a speed in the positive portion of the request.
        numeric = re.sub(r"(?<=\d)\.(?=\d)", "decimalpoint", original)
        speed_goal = _scope(numeric)[0].replace("decimalpoint", ".") if original else goal
        choices.append(dict(id="deceleration", term="Deceleration",
                            outcome="Travel less after releasing movement on the ground.",
                            approach="Shorten the stop time for ground input only. Leave external impulses and air control alone.",
                            tradeoff="A shared velocity brake can also erase knockback.",
                            test="Release on the same floor at full speed. Then repeat a hit with neutral input and verify unchanged knockback distance.",
                            comparison=_stop_example(speed_goal, duration)))
        if duration:
            ms = int(duration[1])
            choices[-1].update(
                outcome=f"Stop in {ms} ms after releasing ground input.",
                approach=f"Ramp player-controlled ground velocity to zero over {ms} ms. Keep air control and external impulses separate.",
                follow_up="Should releasing at half speed take the same time or use the same braking force?")
    if choices:
        return ("When does movement feel late?", choices, [choices[0]["id"]],
                "Does the delay happen when you press or when you let go?")


def _jump(goal, veto, blocked, reviewed):
    if _has(goal, r"jump scares?|jump cuts?|double jumps?|wall jumps?"):
        return None
    specific = {c["id"] for c in _JUMP if _has(goal, _SIGNALS[c["id"]])}
    windows = {"early": "buffer", "late": "coyote"}
    jump_context = _has(goal, r"jump(?:s|ing)?|coyote time")
    specific.update(windows[w] for w in lessons.jump_windows(goal, jump_context=jump_context))
    if not specific and _has(goal, r"jumps?|jumping") and _has(goal, r"forgiving|forgiveness|lenient"):
        specific = {"coyote", "buffer"}
    if not specific and len(reviewed) == 1 and _has(goal, r"jump\w*|ledge|platform|landing"):
        specific = {c["id"] for c in _JUMP if c["term"] == reviewed[0]["term"]}
    specific.difference_update(windows[w] for w in lessons.jump_windows(veto, jump_context=jump_context))
    if _has(veto, "buffering|buffer"):
        specific.discard("buffer")
    if _has(veto, "coyote|grace"):
        specific.discard("coyote")
    choices = [c.copy() for c in _JUMP if c["id"] in specific and c["term"] not in blocked
               and not _has(veto, _SIGNALS[c["id"]])]
    if choices:
        return ("Which mistimed jump should still count?", choices, ["coyote", "buffer"],
                "On the hardest gap, do players usually press too late at takeoff or too early before landing?")


def _direct(goal, record):
    note = record.get("note", {})
    names = (record["term"], record.get("id", ""), record.get("request", ""),
             *record.get("aliases", ()), *record.get("phrases", ()),
             *note.get("aliases", ()), *note.get("phrases", ()))
    topic = re.sub(r"^(?:(?:please|add|use|show me|explain|what is|i want|a|an|the) )+", "", goal)
    return gamedev._joined(topic) in {gamedev._joined(n) for n in names if n}


def _single(goal, result, records, blocked, lesson):
    """An authored lesson or an explicit name can justify a single suggestion. A rank cannot."""
    direct = {r["term"] for r in result.get("reviewed", []) + result.get("glossary", [])
              if r["term"] in records and _direct(goal, records[r["term"]])}
    if len(direct) == 1 and not blocked.intersection(direct):
        term = direct.pop()
        if lesson and term != lesson["terms"][0]:
            lesson = None
    elif lesson:
        names = [name for name in lesson["terms"] if name not in blocked]
        if not names:
            return None
        term = next((name for name in names if _has(goal, re.escape(name.casefold()))), names[0])
    else:
        return None
    record = records.get(term, {})
    key = record.get("id") or re.sub("[^a-z0-9]+", "-", term.casefold()).strip("-")
    if lesson:
        card = dict(id=lesson["id"], term=term, lesson=lesson["id"], outcome=lesson["why"],
                    approach=record.get("implementation", lesson["try"]),
                    tradeoff=record.get("tradeoff") or record.get("check") or
                    "A stronger effect can make the next action harder to read.",
                    test=lesson["try"])
    elif "id" in record:
        tests = record.get("plan", {}).get("tests")
        card = dict(id=key, term=term, outcome=record["definition"], approach=record["implementation"],
                    tradeoff=record["tradeoff"], test=tests[0] if tests else
                    f'Compare two runs against the player request “{record["phrases"][0]}”')
    else:
        card = dict(id=key, term=term, outcome=record["request"], approach=record["implementation"],
                    tradeoff=record["check"], test=record.get("note", {}).get("check") or
                    "Replay the same moment with the change on and off. Check whether the intended difference is visible.")
    return (f"What should players notice when you change {term}?", [card], [card["id"]],
            "In which part of play would losing this effect change the player's next action?")


OTHER_REFLECTIONS = r"(?:sound|audio|spell|projectile|bullet|damage|attack) reflections?"
NO_IMMUNITY = r"invulner\w*|invinc\w*|immun\w*|i ?frames?|protection"


def _options(goal, veto, result, records):
    if (result.get("status") in {"game", "profile"} or result.get("game") or result.get("game_choices")
            or any((result.get(k) or {}).get("conflicts") for k in ("brief", "architecture"))):
        return None
    design = result.get("intent", {})
    lesson = result.get("lesson")
    lab = lesson["id"] if lesson else None
    if fog := _fog(design, lab if lab in {"light-02", "light-03"} else None):
        return fog
    if (_has(goal, r"fog|foggy|mist|misty|haze|hazy|fogofwar")
            and not design.get("options") and lab not in {"light-02", "light-03"}):
        return None
    blocked = set(design.get("excluded_terms", ()))
    excluded = set(design.get("excluded_mechanics", ())) | set((result.get("brief") or {}).get("excluded", ()))
    if excluded:
        blocked.update(name for name, r in records.items() if r.get("id") in excluded)
    if (_has(goal, r"reflection probes?|planar reflections?|reflection captures?|" + OTHER_REFLECTIONS)
            or (_has(goal, "lighting|shadows?") and _has(goal, r"hid(?:e|ing)|(?:enemy|guard) (?:sight|detection|vision)"))):
        return _single(goal, result, records, blocked, None)
    for option in design.get("options", ()):
        if option["title"] == "Authored shafts" and "Volumetric lighting" in blocked and "Light shafts" not in blocked:
            card = dict(id="shafts", term="Light shafts", outcome="See rays of light through a gap.",
                        approach=option["approach"], tradeoff=option["tradeoff"], test=design["checks"][0])
            return ("Which opening should draw the player's eye?", [card], ["shafts"], _NEXT["shafts"])
    if jumps := _jump(goal, veto, blocked, result.get("reviewed", [])):
        return jumps
    if light := _lighting(goal, veto, blocked, lab):
        return light
    if lab in (None, "movement") and not (design.get("options") or design.get("questions")):
        if motion := _ground_motion(goal, veto, result.get("query", "")):
            return motion
        if veto and _ground_motion(goal, ""):
            return None
    if (design.get("questions") or design.get("options") or lab == "fog"
            or ((veto or blocked) and (_has(goal, r"forgiving|forgiveness|lenient|lighting")
                                      or any(_has(goal, p) for p in _SIGNALS.values())))):
        return None
    return _single(goal, result, records, blocked, lesson)


def blocked_question(query):
    """Keep fuzzy neighbors out of the menu when both offered methods were declined."""
    goal, veto, _ = _scope(query)
    if not veto:
        return None
    if (_has(goal, "reflections?") and _has(veto, "ssr|screen space")
            and _has(veto, "probes?|captures?")):
        return "Is the reflecting surface flat enough for a second camera to render a mirrored view?"
    if (_has(goal, "jumps?|jumping") and _has(goal, "forgiving|forgiveness|lenient")
            and lessons.jump_windows(veto, jump_context=True) == {"early", "late"}):
        return "Would a wider landing platform or more steering in the air help while keeping the timing strict?"


def guide(query, result, rows, terms, games, *, selected=(), blocked=()):
    """Resolve choices from this query alone, then validate and narrow in display order."""
    if isinstance(selected, str) or not isinstance(selected, Sequence) or any(
            not isinstance(key, str) or not key for key in selected) or len(set(selected)) != len(selected):
        raise ValueError("Select distinct choice IDs from this question.")
    records = {r["term"]: r for r in rows if "definition" in r}
    records.update((term["term"], term) for term in terms)
    goal, veto, alternatives = _scope(query)
    veto = " ".join((veto, recipes.scope(query)[1], *(k.replace("-", " ") for k in sorted(blocked)))).strip()
    options = _options(goal, veto, result, records) if goal and not alternatives else None
    if options and _has(veto, r"hit ?stop|hit pause|impact freeze") and any(
            card["id"] in {"combat", "hitstop"} for card in options[1]):
        options = None
    if options and blocked:
        question, choices, preferred, follow_up = options
        choices = [c for c in choices if c["id"] not in blocked
                   and re.sub("[^a-z0-9]+", "-", c["term"].casefold()).strip("-") not in blocked]
        options = (question, choices, preferred, follow_up) if choices else None
    if selected and (not options or not set(selected) <= {c["id"] for c in options[1]}):
        raise ValueError("Select only choice IDs offered for this question.")
    if not options:
        return None
    question, choices, preferred, follow_up = options
    if selected:
        choices = [c for c in choices if c["id"] in selected]
        if len(choices) > 1:
            follow_up = "Which of these changes should you test on its own first to see if it helps players?"
    ids = [c["id"] for c in choices]
    if len(ids) == 1:
        follow_up = choices[0].get("follow_up") or _NEXT.get(ids[0], follow_up)
    for choice in choices:
        if choice["id"] == "dodge-roll" and _has(veto, NO_IMMUNITY):
            choice.update(outcome="Roll clear of danger while remaining vulnerable throughout the movement.",
                          approach="Sweep the roll against walls and keep normal damage checks active.",
                          tradeoff="Players must have enough space and warning to leave the attack area.",
                          test="Roll along two paths. A blade that intersects the roll still deals damage. "
                               "A roll that clears the blade avoids the hit.")
            continue
        record = records.get(choice["term"])
        if record and (example := _example(record, games, veto)):
            choice["example"] = example
    recommended = ids if selected else [key for key in ids if key in preferred] or ids[:1]
    output = dict(question=question, choices=choices, recommended=recommended, follow_up=follow_up)
    if selected:
        output["selected"] = ids.copy()
    return output
