"""Interpret coupled player goals. The caller owns catalog lookup and composition."""
import re

import gamedev
import lessons


def _has(text, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", text))


# A list can inherit a veto ("no shake or freeze"). A fresh instruction ends it.
_NEG = r"without|no|avoid|exclude|remove|disable|never|don'?t|do not|not(?! only)|skip|leave out"
_EXCEPT = r"unless|except(?: for)?|other than|excluding|(?:skip|but not|exclude) (?:the )?wall ?jumps?"
_BOUNDARY = re.compile(r"([,;.!?]|\b(?:but not|and|but|or|plus|while|yet|instead|" +
                       _EXCEPT + "|" + _NEG + r")\b)")


def _scope(text):
    wanted, veto, exceptions = [], [], []
    group = wanted
    parts = _BOUNDARY.split(text)
    for marker, body in zip([""] + parts[1::2], parts[::2]):
        body = body.strip()
        if re.fullmatch(_EXCEPT, marker) or (marker == "but not" and _has(body, "wall ?jumps?")):
            group = exceptions
        elif re.fullmatch(_NEG, marker) or marker == "but not":
            group = veto
        elif marker == "or" and group is wanted:
            # Preserve a choice between positive goals for the usual lookup.
            return [], veto, exceptions
        else:
            fresh = re.match(r"(?:please )?(?:let|keep|preserve|give|make|show|add|allow|i|we|use|want|reduce|"
                             r"(?:my|the) camera (?:clips?|snaps?))\b", body)
            if marker not in ("and", "or", ",") or (marker != "or" and fresh):
                group = wanted
            if group is veto and body and veto:
                joiner = ", " if marker == "," else f" {marker} "
                veto[-1] += joiner + body
                continue
            marker = ""
        clause = (marker + " " + body).strip()
        if clause and clause not in group:
            group.append(clause)
    return wanted, veto, exceptions


def _option(result, title, approach, tradeoff):
    result["options"].append(dict(title=title, approach=approach, tradeoff=tradeoff))


def _landing(goal, veto, result):
    if (not _has(goal, "land(?:ings?|s)?|touch ?down|hit the ground")
            or _has(goal, "land(?:ing)? (?:a |the |my )?hit|punch|blow|strike|attack|plane|aircraft|ship|hammer|before landing")):
        return
    weight = _has(goal, "heav(?:y|ier|ily)|weight(?:y|less)?|impact|thud|hard")
    brake = _has(goal, r"slow(?:down|ing)?|brak(?:e|ing)|decelerat\w*|(?:reduc\w*|los\w*|cut|drop|decrease) (?:\w+ ){0,3}(?:speed|momentum|velocity)")
    keep = (_has(goal, r"(?:keep|retain|preserve|maintain) (?:\w+ ){0,4}(?:momentum|speed|velocity)|full speed")
            or _has(veto, r"slow\w*|brak\w*|deceleration|(?:speed|momentum|velocity) (?:loss|reduction|drop)|(?:los\w*|reduc\w*) (?:\w+ ){0,3}(?:speed|momentum|velocity)"))
    again = _has(goal, "jump(?:ing)? (?:again|immediately|right away|instantly)|re ?jump|chain jumps")
    if not (brake or (weight and (keep or again))):
        return
    if (any(not _has(e, "wall ?jumps?") for e in result["exceptions"])
            or _has(goal, "wall ?jumps?|unless|short hops?")
            or any(_has(c, "only") and _has(c, r"land\w*|jump\w*|brak\w*|slow\w*|hop\w*")
                   for c in result.get("clauses", [goal]))):
        # Conditional braking and wall-only requests belong to compose.landing_mode.
        return
    result["requirements"].append("Give ordinary jump landings weight on the first walkable contact." if weight else
                                  "Apply landing recovery on the first walkable contact after an ordinary jump.")
    if (brake and keep) or _has(goal, "keep some (?:speed|momentum)"):
        result["questions"].append("Should horizontal speed stay unchanged or decrease briefly on landing?")
        return
    if brake:
        result["requirements"].append("Reduce horizontal speed briefly on landing. Stop braking as soon as a new jump starts.")
    elif keep:
        result["requirements"].append("Preserve horizontal momentum. Leave movement and steering under normal control.")
    else:
        result["assumptions"].append("Start with visual weight and unchanged speed.")
    if not brake:
        result["excluded_mechanics"].append("deceleration")
    if (_has(veto, "animation|pose|knee bend|blending")
            or "landing-recovery" in result["excluded_mechanics"]):
        result["questions"].append("Which cues should convey landing weight while leaving the pose unchanged?")
        return
    result["landing_mode"] = "brake" if brake else "pose"
    result["mechanics"].append("landing-recovery")
    if brake:
        _option(result, "Interruptible braking", "Check for a legal jump first. Otherwise apply a short speed reduction and blend into the landing pose.",
                "Too much braking can break the rhythm of chained jumps.")
        result["checks"].append("Land without jumping again. On flat ground, horizontal exit speed should be lower than contact speed.")
    else:
        _option(result, "In-place landing", "Blend into a knee bend on contact. Match stride to travel and leave root displacement unchanged.",
                "A fixed clip may slide at high running speeds.")
        _option(result, "Additive compression", "Layer a brief hip dip over the current stride and scale it with the fall.",
                "Check foot reach and leg extension on slopes.")
        result["checks"].append("Cross low and high jumps with slow and fast launches on flat ground. With no other forces, horizontal exit speed must equal contact speed in all four cases.")
    if result["exceptions"]:
        result["exceptions"] = ["Skip recovery after wall jumps. Remember the launch source even through a falling state."]
        result["checks"].append("Land from a wall jump, then a normal jump. Only the second should play the landing pose.")
    if again:
        result["requirements"].append("Let a legal jump interrupt recovery immediately, including on the contact tick.")
        result["terms"].append("Transition interruption")
        result["checks"].append("Press jump on contact and again in a separate run halfway through the blend. Each press should launch once with no further landing pose or braking.")
    result["checks"].append("Cross a stair seam without jumping. It should trigger no landing response.")


def _impact(goal, veto, result):
    if not _has(goal, "hammers?|hits?|punch(?:es)?|blows?|strikes?|attacks?|swords?") or _has(goal, "hit the ground|hit the floor"):
        return
    if _has(goal, r"(?:make|want|should|let|keep) (?:\w+ ){0,6}weightless"):
        result["requirements"].append("Keep the swing moving freely through contact so hits feel weightless.")
        result["excluded_mechanics"].append("hitstop")
        result["questions"].append("Should a clean hit have a subtle confirmation cue or look and sound the same as a miss?")
        return
    if _has(goal, "slow|slowdown|slow motion") or not _has(goal, "heav(?:y|ier|ily)|weight(?:y|less)?|punchy|impact|powerful|meaty|crunchy|harder"):
        return
    if not veto and not _has(goal, "land(?:ing)? (?:a |the )?(?:hit|punch|blow|strike)|steady|still|stable|weightless"):
        return
    result["requirements"].append("Give a confirmed strike weight. A miss should use the ordinary swing.")
    if "camera-shake" in result["excluded_mechanics"]:
        result["requirements"].append("Keep the camera steady on impact.")
        result["checks"].append("Compare aim and view offsets on a hit and a miss. Neither should receive a shake impulse.")
    if "hitstop" not in result["excluded_mechanics"]:
        result["mechanics"].append("hitstop")
        _option(result, "Short contact hold", "Hold just the two combat poses briefly on a confirmed hit. Continue reading input.",
                "Long holds can make repeated attacks feel unresponsive.")
    if not _has(veto, "animation|flinch|reaction"):
        result["terms"].append("Hit reaction")
        _option(result, "Directional reaction", "Turn the struck torso away from the impact on an animation layer while controls stay live.",
                "The pose needs enough room to read from the normal play distance.")
    if not _has(veto, "sound|audio|noise|sfx|loud"):
        result["terms"].append("Sound layering")
        _option(result, "Contact sound", "Trigger a short attack sound and a lower thud together at the confirmed point of contact.",
                "Repeated impacts can mask dialogue.")
    result["checks"].append("Swing through empty air, then connect for several frames. Expect zero impact cues on the miss and one set per confirmed hit.")


_GEOMETRY = r"fake|meshes|mesh|translucen\w*|transparen\w*|geometry|strips?|cards?"


def allows_lighting_advice(design, advice):
    """A generic engine tip may propose a different technique as a fallback."""
    if "Volumetric lighting" in design["excluded_terms"] and _has(advice.lower(), r"volumetric\w*|volume ray marching"):
        return False
    return not (_has(" ".join(design["exclusions"]), _GEOMETRY)
                and _has(advice.lower(), r"beam mesh|translucent (?:cone|strips?|mesh)"))


def _atmosphere(goal, veto, result):
    """Explain visual fog separately from team visibility and beam-only requests."""
    if _has(goal, r"flashlights?|light beams?|torches|headlights?|sun(?:light|shine|beams?)?|god rays?|light shafts?"):
        return
    options = [
        ("Distance fog", r"distance|distant|horizon|far away|far end|far off",
         "Soften the far ridge while keeping the trail clear. Blend surfaces toward the haze color as camera distance increases.",
         "A route marker can disappear along with the distant scenery."),
        ("Height fog", r"height|low lying|low fog|ground|floor|ankles?|valley",
         "Let players navigate by rooftops. Make the air denser near the ground and thinner above it.",
         "A clear skyline can still leave hazards at foot level hard to see."),
        ("Local fog volume", r"local|pocket|patch|bank|just the|only (?:in|around|on)",
         "Hide one crossing without obscuring the approach. Place a bounded region and fade its edges.",
         "Hard edges give away the boundary as players walk through it."),
        ("Volumetric fog", r"volumetric|scattering|shafts?|lit fog|beams?",
         "Lead the eye toward an exit. Sample lit and shadowed air along each sightline to reveal light shafts.",
         "More samples cost frame time. Check for bands and trails when the camera moves."),
    ]
    specific = [row for row in options if _has(goal, row[1])]
    result["requirements"].append("Choose what the player should still be able to see through the fog.")
    for name, pattern, approach, cost in options:
        if name in result["excluded_terms"] or _has(veto, pattern):
            result["excluded_terms"].append(name)
            continue
        if not specific or _has(goal, pattern):
            result["terms"].append(name)
            _option(result, name, approach, cost)
    if "Volumetric fog" in result["terms"]:
        result["assumptions"].append("Light scattering can accompany distance, height or local fog.")
    result["checks"].append("Walk the same route in clear air and fog. Confirm the next safe turn stays readable before the player must commit.")
    result["checks"].append("Check enemy detection separately. A visual fade alone does not change AI sight.")


def _lighting(goal, veto, result):
    beam = (_has(goal, "flashlights?|torches|torch|headlights?|spotlights?|light beams?|beam of light")
            and _has(goal, "beams?|cones?|shafts?|visible|show up|see"))
    sun = (_has(goal, "sun(?:light|shine|beams?)?|god rays?|rays of light")
           and _has(goal, "trees?|forest|canopy|branches|leaves|window|clouds?"))
    medium = _has(goal, "dust(?:y)?|mist(?:y)?|fog(?:gy)?|smok(?:e|y)|haze|hazy")
    if not ((beam and (medium or veto)) or (sun and medium)
            or (_has(veto, _GEOMETRY + "|volumetrics?|fog|mist") and _has(goal, "light shafts?|god rays?"))):
        return
    if beam and not _has(veto, "beam|cone of light"):
        result["requirements"].append("Make the beam visible from the side in the air between the lamp and the first blocker.")
        if "Volumetric lighting" not in result["excluded_terms"]:
            result["terms"].append("Volumetric lighting")
            _option(result, "Local scattering", "Light a thin patch of suspended particles inside the spotlight cone. Use shadows to cut off the beam at opaque objects.",
                    "Dense scattering can hide silhouettes. Check moving lights for trails.")
        else:
            result["terms"].append("Spotlight")
        if not _has(veto, _GEOMETRY):
            _option(result, "Shaped beam", "Fade a translucent cone at the edges and trim it to the first obstruction.",
                    "This needs extra handling at intersections and when the camera enters the cone.")
        result["checks"].append("Look across the beam, then move a door through it. The lit air should end at the door.")
        if _has(veto, r"bulb|glow|bloom|halo|emissi\w*|flare"):
            result["checks"].append("Compare the lamp up close with the beam effect off and on. Bulb brightness and the surrounding halo should stay unchanged.")
        if _has(veto, r"wash\w*|room|scene|bright\w*|exposure"):
            result["checks"].append("Hold exposure fixed and compare a dark wall outside the cone. Its brightness and contrast should stay the same.")
    if (sun or _has(goal, "light shafts?|god rays?")) and not _has(veto, "shafts?|god rays?|rays?"):
        result["requirements"].append("Show distinct shafts of sunlight through gaps in the canopy or other blockers.")
        result["terms"].append("Light shafts")
        if "Volumetric fog" not in result["excluded_terms"]:
            result["terms"].append("Volumetric fog")
            _option(result, "Shadowed mist", "Let sunlight scatter in thin mist. Use the gaps in the blocker shadows to shape each ray.",
                    "Thicker mist reduces contrast at a distance.")
        if not _has(veto, _GEOMETRY):
            _option(result, "Authored shafts", "Place soft translucent strips along the sun direction in selected gaps.",
                    "A moving sun or swaying branches can reveal the fixed placement.")
        result["checks"].append("Move sideways, then close one gap. The matching shaft should disappear while nearby shafts remain.")


def _look(goal, veto, result):
    if not (_has(goal, "cinematic|atmospheric|moody|filmic")
            and _has(goal, "grit(?:ty)?|too clean|artificial|sterile|plastic|grainy|pristine")):
        return
    result["requirements"].append("Reduce the overly clean look while preserving readable characters and interface text.")
    if not _has(veto, "grading|color|colour|post processing|post effects"):
        result["terms"].append("Color grading")
        _option(result, "Cinematic contrast", "Match exposure first. Shape midtone contrast and separate warm highlights from cooler shadows.",
                "A strong grade can hide enemies in dark areas.")
    if not _has(veto, "fog|mist|haze|aerial perspective"):
        result["terms"].append("Aerial perspective")
        _option(result, "Layer the distance", "Ease distant scenery toward the sky color while keeping the foreground crisp.",
                "Too much haze obscures distant landmarks.")
    if _has(goal, "grit(?:ty)?|grainy") and not _has(veto, "grain|noise|post processing|post effects"):
        result["terms"].append("Film grain")
        _option(result, "Subtle grain", "Add faint variation to scene midtones before drawing the interface.",
                "Fine noise can shimmer in motion.")
    elif not _has(veto, "roughness|materials?|surface wear"):
        result["terms"].append("Roughness map")
        _option(result, "Surface wear", "Vary roughness at touch points and exposed edges to break up uniform highlights.",
                "Each material needs a wear pattern that fits its use.")
    result["checks"].append("Toggle one change at a time on the same bright and dark shots. Pan past a distant character and check silhouettes and small text in motion.")


def _guards(goal, veto, result):
    if not _has(goal, "guards?|enemies|enemy|ai|npcs?|bots?"):
        return
    persistent = _has(veto, r"forget\w*|clear\w*|eras\w*|expir\w*|time ?out") or _has(goal, "forever|permanently")
    location = r"last (?:known|seen|saw|spotted|sighting|place)|(?:saw|spotted) (?:me|us|the player) last"
    if not (_has(goal, location) or (persistent and _has(veto, location))):
        if persistent:
            result["requirements"].append("Keep the guard's memory until it is replaced.")
            result["questions"].append("What should the guard remember after losing sight of the player?")
        return
    if not (_has(goal, "only|search|investigate|look|remember|check") or veto or persistent):
        return
    result["mechanics"].append("last-known-position")
    result["terms"].append("Line of sight")
    rule = "Store the last seen position only on a confirmed sighting. Keep that destination fixed while the player is hidden."
    checks = [
        "Break sight at a corner and change direction behind cover. The stored point should stay at the corner.",
        "Reappear elsewhere. Confirm one new sighting replaces the old destination.",
    ]
    if persistent:
        rule += " Retain the point after the search ends until a new sighting replaces it."
        checks.append("Finish the search and wait through a full patrol. The guard should still remember the same point.")
    else:
        result["assumptions"].append("Clear the point after the investigation ends.")
    result["requirements"].append(rule)
    result["checks"].extend(checks)
    result["component_overrides"]["last-known-position"] = dict(rule=rule, tests=checks)
    result["exclusions"].append("Do not update the destination from the hidden player's live position.")
    _option(result, "Inspect the spot", "Walk to the last visible point, pause there, then resume patrol.",
            "An immediate return to patrol can make enemies easy to lose.")
    _option(result, "Watch the spot", "Face the recorded position for a limited time before resuming patrol.",
            "A guard waiting at a distance can miss a nearby escape.")


def _feet(goal, veto, result):
    if not (_has(goal, "feet|foot|boots?") and _has(goal, "stairs?|steps?|slope|uneven|hill|ground")
            and _has(goal, r"slid\w*|skat\w*|slip\w*") and _has(goal, r"float\w*|hover\w*|sink\w*|plant\w*")
            and not _has(veto, "ik|inverse kinematics|locking|animation")):
        return
    result["requirements"].append("Keep the planted foot steady and resting on the surface during stance.")
    result["terms"].extend(["Foot IK", "Foot locking"])
    _option(result, "Adapt each step", "Sample support under the foot, adjust pelvis height for reach, then hold the ankle relative to its support until lift-off.",
            "Noisy ground samples can make a planted foot twitch.")
    _option(result, "Author the stance", "Mark planted intervals in the stride and fade the correction out before toe-off.",
            "Each new stride needs contact timing.")
    result["checks"].append("Walk up uneven steps, stop and turn. Each planted foot should stay on its tread and release on lift-off without stretching the leg.")


def _camera(goal, veto, result):
    if not (_has(goal, "camera|view") and _has(goal, "walls?|corners?|tunnels?|obstacles?")
            and _has(goal, r"clip\w*|through|collision|push\w*|zoom\w*")
            and _has(goal + " " + veto, r"snap\w*|jerk\w*|smooth\w*|ease|pop\w*")
            and not _has(veto, "damping|smoothing|camera collision")):
        return
    result["mechanics"].extend(["camera-collision", "camera-damping"])
    result["requirements"].append("Keep the camera clear of obstacles and smooth its return when space opens.")
    _option(result, "Ease outward", "Sweep from the target to the desired camera position. Immediately shorten the distance for a blocker and ease back only through clear space.",
            "A slow return can leave the target too large in frame.")
    _option(result, "Shift sideways", "Test a small shoulder offset for clearance before pulling the camera close.",
            "Frequent side changes can disorient the player.")
    result["checks"].append("Back against a wall and round a corner at two frame rates. Check for clipping on approach and a smooth, equally timed return in open space.")


def _dialogue(goal, veto, result):
    music = "music|soundtrack|score"
    speech = _has(goal, r"dialogue|dialog|speech|voices?|talk\w*|speak\w*")
    if "audio-ducking" in result["excluded_mechanics"] and (speech or _has(goal, "ducking")):
        result["requirements"].append("Keep the music level unchanged during dialogue.")
        result["questions"].append("Can the voice level or tone change to make speech clearer over the music?")
        return
    if not (speech and _has(goal, music) and _has(goal, r"hear|clear\w*|duck\w*|quiet\w*|lower|over|down|dip\w*")):
        return
    result["mechanics"].append("audio-ducking")
    result["terms"].append("Audio bus")
    result["requirements"].append("Lower music under dialogue while keeping other sound groups independent.")
    _option(result, "Line events", "Fade the music group down on the first line and restore its previous level after the last active line ends.",
            "Interrupted lines must also release their hold.")
    _option(result, "Voice activity", "Use the speech level to control a small music reduction with a gradual release.",
            "Short gaps between words can make the level pulse.")
    result["checks"].append("Overlap two voices and interrupt one. Music should stay low through the other line, then recover once. Effects should retain their original gain.")


def _explicit_matches(clauses, rows, catalog_names):
    """Supplement an interpreted goal with names from positive clauses only."""
    mentioned = set()
    glossary = set()
    for clause in clauses:
        mentioned.update(gamedev._mentioned_ids(clause, catalog_names))
        for part in re.split(r"\s+with\s+|\+", clause):
            part = re.sub(r"^(?:please )?(?:add|use|include|enable|give me) (?:a |an |the )?", "", part)
            glossary.add(gamedev._joined(part))
    matches = [row["term"] for row in rows if "definition" in row and any(
        gamedev._joined(name) in glossary for name in (row["term"], *row.get("note", {}).get("aliases", [])))]
    return mentioned, matches


def analyze(query, rows, terms):
    """Return proposed rules, restricted to names present in the supplied catalog."""
    text = " ".join(query.lower().replace("’", "'").replace("-", " ").split())
    clauses, exclusions, exceptions = _scope(lessons.normalize_atmosphere(text))
    goal = " ".join(clauses)
    veto = " ".join(exclusions)
    result = dict(matched=False, terms=[], mechanics=[], requirements=[], exclusions=exclusions,
                  exceptions=exceptions, questions=[], assumptions=[], options=[], checks=[],
                  excluded_terms=[], excluded_mechanics=[], landing_mode=None, component_overrides={})
    if not goal or _has(goal, "versus|vs|either") or _has(text, "should i use"):
        return result
    blocked = result["excluded_mechanics"]
    catalog_names = {gamedev._joined(name): term["id"] for term in terms
                     for name in (term["id"], term.get("term"), *term.get("aliases", [])) if name}
    # Carry named vetoes into composition even when they only appear as graph
    # neighbors or prerequisites, such as jump buffering on a landing.
    # The object of "never forget" is the thing to preserve.
    denied = re.sub(r"\b(?:forget|clear|erase) (?:the |my |their )?last known position\b", "", veto)
    if denied:
        blocked.extend(sorted(gamedev._mentioned_ids(denied, catalog_names)))
    if (_has(veto, r"duck\w*|music|soundtrack|score|audio bus")
            or _has(goal, r"(?:keep|leave) (?:the )?(?:music|soundtrack|score) (?:level |volume )?(?:unchanged|constant|steady)")):
        blocked.append("audio-ducking")
    if (_has(veto, r"shak\w*|rumbl\w*|camera motion|camera movement|moving the camera")
            or _has(goal, "keep (?:the |my )?(?:camera|view|screen) (?:still|steady|stable)")):
        blocked.append("camera-shake")
    if _has(veto, r"freez\w*|paus\w*|hit ?stop|hit ?lag|hit ?pause|stopping time|time stop|slow\w* time"):
        blocked.append("hitstop")
    if _has(veto, r"halo|glow\w*|bloom"):
        result["excluded_terms"].append("Bloom")
    if _has(veto, r"bulb|emissi\w*"):
        result["excluded_terms"].append("Emissive material")
    # Vetoing one distribution or map visibility need not forbid lit air.
    medium_veto = re.sub(r"\b(?:fog of war|(?:height|ground|distance|local|low) (?:fog|mist))\b", "", veto)
    if _has(medium_veto, "volumetrics?|fog|mist") and not _has(veto, "whole room|whole scene|entire room"):
        result["excluded_terms"].extend(["Volumetric lighting", "Volumetric fog"])
    if _has(veto, "grain|noise"):
        result["excluded_terms"].append("Film grain")
    # Check each goal independently. An unrelated option cannot resolve a
    # request whose every available technique was vetoed.
    fields = ("terms", "mechanics", "requirements", "questions", "options", "checks")
    landing_question = False
    for rule in (_landing, _impact, _lighting, _atmosphere, _look, _guards, _feet, _camera, _dialogue):
        if rule is _atmosphere and not lessons.atmospheric(text):
            continue
        part = {**result, "clauses": clauses, **{field: [] for field in fields}}
        rule(goal, veto, part)
        if not part["requirements"]:
            continue
        if not part["options"] and not part["questions"]:
            part["questions"].append("Which feedback channel can change while keeping these exclusions?")
            part.update(terms=[], mechanics=[])
        if rule is _landing:
            landing_question = bool(part["questions"])
            result.update(landing_mode=part["landing_mode"], exceptions=part["exceptions"])
        for field in fields:
            result[field].extend(part[field])
    if result["requirements"]:
        mentioned, glossary = _explicit_matches(clauses, rows, catalog_names)
        # A prompt re-jump after landing describes control responsiveness.
        # The fighting-game Rejump specifically extends a combo.
        if ("landing-recovery" in result["mechanics"] and _has(goal, "re ?jump")
                and not _has(goal, "combo|hitstun|string|opponent|jab|fighter")):
            mentioned.discard("rejump")
        if landing_question:
            # Don't let a named landing recovery silently choose default braking.
            mentioned.discard("landing-recovery")
        result["mechanics"].extend(sorted(mentioned))
        result["terms"].extend(glossary)
    names = {r["term"] for r in rows if "definition" in r}
    ids = {t["id"] for t in terms}
    for field, available in (("mechanics", ids), ("terms", names)):
        excluded = result["excluded_" + field]
        for key in result[field]:
            if _has(denied, re.escape(key.lower().replace("-", " "))):
                excluded.append(key)
        result["excluded_" + field] = list(dict.fromkeys(k for k in excluded if k in available))
        result[field] = list(dict.fromkeys(k for k in result[field] if k in available and k not in excluded))
    result["component_overrides"] = {k: v for k, v in result["component_overrides"].items()
                                     if k in result["mechanics"]}
    result["matched"] = bool(result["terms"] or result["mechanics"] or result["questions"])
    return result
