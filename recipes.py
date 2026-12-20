"""Curated design proposals. Only component observations come from the catalog."""
import re
from dataclasses import dataclass

import gamedev
import systems


@dataclass(frozen=True)
class _Recipe:
    id: str
    title: str
    # All signals must occur in the same positive clause.
    signals: tuple[str, ...]
    components: tuple[tuple[str, str], ...]
    interactions: tuple[str, ...]
    decisions: tuple[str, ...]
    alternative: str
    risk: str
    tuning: str
    tests: tuple[str, ...]
    veto: str


_IMPACT = (r"heavy|heavier|weight\w*|impact\w*|punchy|punchier|powerful|weak|floaty|"
           r"satisfying|meaty|hit ?stop|wet noodles")
# Combat can also be the setting for an unrelated action. Require a modifier
# of combat itself when the request doesn't name a melee action or weapon.
_COMBAT_FEEL = (rf"(?:{_IMPACT}) combat|combat (?:should |must |to )?"
                rf"(?:(?:be|is|feel|feels|with|has|have) )?(?:more |really )?(?:{_IMPACT})")
_ACTION = r"(?:melee|swords?|punch(?:es|ing)?|hits?|strikes?|attacks?|hammers?|blows?|swings?)"
_WEIGHT = (rf"{_COMBAT_FEEL}|(?:{_IMPACT}) (?:weapon |sword |hammer )?{_ACTION}|"
           rf"{_ACTION} (?:(?:should|must|to|need to) )?(?:(?:be|is|are|feel|feels|with|has|have) )?"
           rf"(?:(?:more|really|too|a|some|much) ){{0,2}}(?:{_IMPACT})")


_RECIPES = (
    _Recipe(
        "forgiving-platforming", "Forgiving, precise platforming",
        (r"platform(?:er|ing|ers)?|jump\w*(?! (?:cuts?|scares?)\b)|ledge\w*",
         r"forgiv\w*|precis\w*|tight|responsive|early|late|lenien\w*|miss\w*|just (?:before|after)|coyote time"),
        (("Coyote time", "Keep one jump available just past an edge."),
         ("Jump buffering", "Hold one early press until the next legal takeoff."),
         ("Variable jump height", "Use release to cut a jump short."),
         ("Ground detection", "Distinguish a walk-off from a deliberate takeoff.")),
        ("Record the last supported tick. Arm edge grace only when walking off.",
         "Consume the press and grace together on takeoff. Apply the current button state to ascent."),
        ("Should a tap released before landing still produce a short hop?",
         "How far past the edge can a sprinting player reasonably expect to jump?"),
        "Require a held button at touchdown to reduce accidental second jumps.",
        "Refreshing grace on takeoff can grant a second jump.",
        "Tune grace by distance at top speed. Tune the input lifetime separately using early presses.",
        ("Walk off and press on the last grace tick, then one tick later. Only the first jumps.",
         "Press once just before touching down. Count one takeoff even if the button stays down."),
        r"grace|coyote|buffer\w*|variable (?:height|jumps?)|early (?:press\w*|jumps?)|late jumps?"),
    _Recipe(
        "weighty-melee", "Weighty melee combat",
        (_WEIGHT,),
        (("Hitbox", "Confirm contact once per victim and swing."),
         ("Hitstop", "Hold the fighters briefly at contact."),
         ("Hit reaction", "Show the direction of the blow on release."),
         ("Recovery", "Return control after the committed part of the swing.")),
        ("Only a damaging contact starts the hold. Group simultaneous hits into one pause for the attacker.",
         "Keep reading input while combat motion waits. Resume the victim reaction and attacker recovery together."),
        ("Do glancing blows deserve the full pause?", "Which follow-up can interrupt recovery?"),
        "Use a stronger recoil pose alone to keep rapid combos moving.",
        "Stacked holds on crowds make a single swing feel unresponsive.",
        "Increase hold duration on finishers first. Shorten it if a follow-up press feels lost.",
        ("Swing through two targets. Each takes damage once and the attacker pauses once.",
         "Repeat just out of range. Recovery plays with no contact hold or victim reaction."),
        r"freez\w*|paus\w*|hit ?(?:stop|pause|lag)|stopping time|slow\w* time|flinch\w*|reactions?|recoil|animation"),
    _Recipe(
        "searching-enemies", "Intelligent searching enemies",
        (r"guards?|enemy|enemies|sentr(?:y|ies)|ai|patrols?|monsters?",
         r"search\w*|look for|investigat\w*|hunt\w*|last (?:saw|seen|known)|los\w* sight|give up|hid(?:e|ing)|track\w*"),
        (("Last known position", "Store a point and time for the last sighting."),
         ("Search pattern", "Check reachable hiding places near that point."),
         ("Line of sight", "Gate fresh sightings on a clear view."),
         ("Alert states", "Switch between pursuit, search and patrol.")),
        ("On loss of sight freeze the destination. A fresh sighting cancels the search and resumes pursuit.",
         "Skip unreachable checks. Resume patrol when the search budget runs out."),
        ("How far can a player travel unseen before the first check?", "Can another guard share a confirmed sighting?"),
        "Inspect just the last corner for a shorter, more predictable escape.",
        "Ranking hiding places by distance to the hidden player leaks their position.",
        "Set the search radius from player speed and time unseen. Cap the number of checks separately.",
        ("Hide left and right after the same turn. The guard checks the same first spot both times.",
         "Step into view midway through a check. Pursuit replaces the remaining search route."),
        r"memory|remember\w*|vision|sightings?|search\w*|patrol\w*|pathfind\w*|give up|forget\w*|time ?out"),
    _Recipe(
        "cinematic-interiors", "Cinematic interior lighting",
        (r"interiors?|indoors?|rooms?|hallways?|corridors?|windows?|cabins?|dungeons?|kitchens?",
         r"light\w*|cinematic|moody|dark|sunlit|atmospheric|exposure|bright\w*|shadow\w*"),
        (("Key light", "Choose a main direction from a window or lamp."),
         ("Global illumination", "Carry reflected light into recesses."),
         ("Auto exposure", "Limit eye adaptation between bright and dark views."),
         ("Tone mapping", "Retain detail near the bright end of the display range.")),
        ("Frame the main subject and set its key first. Check bounced light in the doorway before adding more fixtures.",
         "Meter the playable space, clamp adaptation, then shape highlight rolloff on the display."),
        ("Which doorway must remain readable from the window?", "Can players switch the main lamp off?"),
        "Lock exposure for a fixed shot to preserve contrast at the cost of flexibility.",
        "A small bright window can drive the room into silhouette as the camera turns.",
        "Narrow the exposure range until the floor stays readable. Then adjust adaptation speed on turns.",
        ("Pan from the window to a dark exit. The threshold stays visible throughout the turn.",
         "Walk behind a pillar. The shaded wall retains color while the direct patch disappears."),
        r"gi|bounce\w*|indirect light\w*|adapt\w*|exposure|tone ?map\w*|post process\w*|ray ?trac\w*|rtx"),
    _Recipe(
        "satisfying-loot", "Satisfying loot drops",
        (r"loot|drops?|gear|item rewards?|rare items?",
         r"satisf\w*|reward\w*|exciting|meaningful|useful|fair|better|bad luck|duplicates?|rare|droughts?|pity|junk|boring"),
        (("Loot table", "Define eligible pools for this encounter."),
         ("Smart loot", "Weight usable gear toward the current build."),
         ("Pity timer", "Limit streaks without a qualifying reward."),
         ("Salvage", "Give unwanted items a material value.")),
        ("Filter for eligibility before weighting. Count one miss per completed eligible encounter.",
         "Guarantee a qualifying result at the cap. Commit the award and streak reset together before salvage."),
        ("Which rewards reset the streak?", "Should players find equipment for other builds?"),
        "Offer a choice of three drops to give players control, at the cost of another decision after combat.",
        "Overweighting current equipment can trap players in their first build.",
        "Compare the longest dry streak and share of upgrades across builds before raising rarity.",
        ("Force misses until one draw short of the cap. The next award qualifies and resets the counter once.",
         "Repeat an ineligible encounter. It neither advances the streak nor consumes a guarantee."),
        r"pity|guarantee\w*|smart (?:drops?|loot)|salvag\w*|random\w*|rng|streaks?"),
    _Recipe(
        "living-settlements", "Believable settlements",
        (r"settlements?|villages?|towns?|cities|city|villagers?|npcs?|residents?",
         r"believ\w*|alive|living|lived in|bustling|daily|routine\w*|schedul\w*|inhabited|empty|lifeless|busy|"
         r"go about their day|go home|go to work"),
        (("NPC schedule", "Give each resident a home, shift and evening destination."),
         ("Operating hours", "Open a service when its staffed shift begins."),
         ("Day and night cycle", "Provide a shared local clock."),
         ("Pathfinding", "Route residents between scheduled stops.")),
        ("Resolve each resident's current destination from the clock. Allow travel time before a shift.",
         "Require both staffed arrival and open hours for service. Recompute both after a time skip."),
        ("What happens when a vendor cannot reach work?", "Where do regular customers go after closing?"),
        "Simulate only visible journeys and place distant residents at scheduled stops to save processing time.",
        "Identical shift times can jam narrow streets and leave shops empty.",
        "Stagger departures by route length. Measure late openings and queue lengths at the busiest crossing.",
        ("Block a bridge before the morning shift. The absent vendor cannot trade from across town.",
         "Skip to midnight and return. Day shops are closed and each resident exists in one place."),
        r"routines?|clock|day night|schedules?|navigation|pathfind\w*|shops?|vendors?|merchants?"),
    _Recipe(
        "dodge-roll", "Responsive dodge rolls",
        (r"dodg\w*|evasi\w*|roll\w* through|tumbl\w* through",
         r"rolls?|rolling|tumb(?:le|ling)|invulnerab\w*|i ?frames?|through (?:a |an |incoming )?(?:hits?|attacks?|bullets?|projectiles?|swing\w*)"),
        (("Dodge roll", "Commit to a direction and sweep travel against obstacles."),
         ("Invulnerability frames", "Ignore weapon hits for part of the roll."),
         ("Perfect dodge", "Reward a last-moment evasion with an earlier counterattack."),
         ("Stamina", "Pay once when the roll is accepted."),
         ("Recovery", "Delay the next roll until control returns.")),
        ("Check the cost and recovery together before starting travel. Start protection on the chosen animation beat.",
         "A strike avoided at the start of protection unlocks a counter during recovery. A wall ends travel and protection immediately."),
        ("Which damage types bypass protection?", "Can players steer after leaving the ground?"),
        "Use displacement alone to reward spacing and make sustained hazards harder to cross.",
        "Chainable protection can make a whole attack sequence harmless.",
        "Match travel to one enemy swing's reach. Set the protected interval separately from recovery.",
        ("Strike on the final protected tick and one tick later. Only the later strike deals damage.",
         "Roll into a wall and press again. The player stays on the near side and pays once."),
        r"i ?frames?|invinc\w*|immun\w*|protect\w*|invulnerab\w*|stamina|energy|recovery|cooldown|counter\w*"),
    _Recipe(
        "camera-feel", "Smooth follow camera feel",
        (r"camera|view|screen|framing",
         r"follow\w*|smooth\w*|feels?|jitter\w*|jerk\w*|lag\w*|snaps?|snapping|look ?ahead|dead ?zone|see ahead|anticipat\w*|floaty"),
        (("Camera dead zone", "Hold framing through tiny movements."),
         ("Camera lookahead", "Open space in the direction of travel."),
         ("Camera damping", "Ease toward the framing target."),
         ("Camera bounds", "Keep the view inside the room.")),
        ("Ignore idle drift before changing lookahead. Shift the target only after sustained travel.",
         "Ease toward the target using elapsed time, then clamp the viewport. Reset velocity on room cuts."),
        ("How much of the next jump must be visible at full speed?", "How long should a reversal take to reframe?"),
        "Use a fixed room view for compact arenas where opponents must stay visible.",
        "Long damping combined with a wide dead zone can hide a hazard until too late.",
        "Set lead distance from stopping distance. Reduce damping until fast reversals show the landing.",
        ("Tap left and right within the idle zone. The background stays still.",
         "Sprint into a room edge at two frame rates. The view stops at the same boundary with no empty strip."),
        r"damp\w*|smooth\w*|dead ?zones?|look ?ahead|ease|easing|lag|delay|bounds?|clamp\w*|moving (?:it|the camera)"),
    _Recipe(
        "balanced-economy", "Balanced game economy",
        (r"(?<!action )(?<!turn )econom\w*|currenc\w*|gold|coins?|money|prices?|inflation",
         r"economy|balanc\w*|stable|meaningful|worthless|too much|too little|earn\w*|spend\w*|inflation|sinks?|faucets?|runaway|scarce|afford\w*|pacing"),
        (("Resource faucet", "Track new currency created by rewards."),
         ("Resource sink", "Track currency retired by purchases and upkeep."),
         ("Economy balancing", "Compare disposable income to milestone costs.")),
        ("Record creation and retirement separately from transfers between players.",
         "Subtract routine costs before estimating the sessions needed to afford a milestone."),
        ("How soon should a newcomer afford a first upgrade?", "Which costs continue after progression ends?"),
        "Offer optional prestige purchases in place of upkeep to spare low earners, with less predictable spending.",
        "Balancing around average wealth can leave new players unable to recover from a setback.",
        "Compare time to first upgrade for low and high earners. Adjust one recurring cost per trial.",
        ("Transfer 100 coins between players. Total supply is unchanged. Spend 10 at a sink and it falls by 10.",
         "Replay a low-income route from an empty wallet. The first upgrade remains reachable within the target sessions."),
        r"sinks?|faucets?|upkeep|recurring costs?|spending|purchases?|prestige"),
    _Recipe(
        "clear-dialogue", "Readable dialogue over music",
        (r"dialogue|voices?|speech|lines?|characters? speaking",
         r"music|loud|hear\w*|drown\w*|mix\w*|duck\w*|subtitles?|captions?|understand\w*"),
        (("Audio ducking", "Lower music while a line is audible."),
         ("Subtitles", "Display the active line and speaker."),
         ("Closed captions", "Describe important sounds that compete with speech.")),
        ("Give each playing line its own handle. Lower music on the first start and restore it after the final stop.",
         "Remove only the interrupted line's text. Keep critical sound captions in a separate slot."),
        ("Which ambient chatter deserves priority?", "How much reading time can a short line retain?"),
        "Keep a permanently quieter music mix for consistent levels, at the cost of quieter instrumental passages.",
        "Quick gain changes between short lines can make the music pulse.",
        "Set attenuation against the quietest critical line, then lengthen release across brief gaps.",
        ("Overlap two lines and interrupt the first. The second remains visible and music recovers once it ends.",
         "Mute audio during a warning. Both the spoken instruction and the alarm are identified on screen."),
        r"duck\w*|quiet\w*|lower\w*|music|subtitles?|captions?|audio|sound"),
    _Recipe(
        "short-retries", "Short retries after death",
        (r"death|dying|die|respawn\w*|retr(?:y|ies)|run ?backs?|checkpoints?",
         r"quick\w*|short\w*|fast\w*|long|frustrat\w*|repeat\w*|run ?backs?|backtrack\w*|boss\w*|fair|less"),
        (("Checkpoint", "Save a safe return location."),
         ("Shortcut", "Let players reopen a route near the challenge."),
         ("Quest prerequisite", "Preserve required progress through the return route.")),
        ("Unlock the return path from the far side. Save the unlock with its required quest state.",
         "On failure restore the last valid spawn before enabling movement and checking access."),
        ("Which progress survives death?", "How much traversal belongs in the repeated challenge?"),
        "Place a checkpoint at the encounter door for faster practice and less reason to explore.",
        "Restoring a shortcut without its prerequisite can strand the player beyond a locked gate.",
        "Measure time from death to the next meaningful input and from there to the next attempt.",
        ("Die before opening the shortcut. The original route is available and the shortcut is locked.",
         "Open it, die and reload. The shorter path stays open and the encounter can be started again."),
        r"checkpoints?|shortcuts?|quests?|prerequisites?|unlock\w*"),
    _Recipe(
        "remembered-choices", "Dialogue choices with lasting consequences",
        (r"dialogue|conversations?|choices?|decisions?|npcs?|stor(?:y|ies)|narrative",
         r"remember\w*|consequence\w*|react\w*|matter\w*|branch\w*|earlier|past|reputation|lasting"),
        (("Dialogue tree", "Offer a promise with a clear alternative."),
         ("Dialogue flags", "Record the committed answer."),
         ("Quest prerequisite", "Use that answer to open a later task.")),
        ("Set the flag only when the choice commits. Read the same flag for both the greeting and task eligibility.",
         "Save the answer before leaving the scene. Keep an alternate route available if the promise was declined."),
        ("Can players change their mind later?", "How soon should someone acknowledge the choice?"),
        "Change the next greeting alone when adding a separate quest would cost too much.",
        "A single missed line can silently block progress if the task is mandatory.",
        "Adjust the delay to the first acknowledgment until players can connect it to their answer.",
        ("Accept and reload. Both the greeting and the task reflect the promise.",
         "Exit before answering. The offer remains available and the task stays closed."),
        r"flags?|quests?|prerequisites?|branch\w*|lock\w*|sav\w*"),
)


def _has(text, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", text))


def _reference(query, games, specs):
    """Leave questions about a release to the reference lookup."""
    if systems.game_question(query, games):
        return True
    if _has(query, r"my game|our game|prototype|design brief|(?:i|we) want .+ like|"
                   r"(?:i|we|help me|how to|want to) (?:make|build|design|add|create|adapt|implement)"):
        return False
    if re.match(r"(?:please )?(?:make|build|create|design|implement|add|give me a recipe)\b", query):
        return False
    if _has(query, r"(?:what|which) games?|how (?:does|did)|what makes|examples? (?:of|from)|"
                   r"who (?:uses|invented)|games? (?:that|with)"):
        return True
    runs = gamedev._runs(re.sub(r"'s\b", "", query))
    # Some titles are ordinary verbs in these goals (e.g. JUMP).
    return any(gamedev._joined(name) in runs
               and not any(re.fullmatch(signal, name, re.I) for spec in specs for signal in spec.signals)
               for key, game in games.items() for name in gamedev._game_names(key, game))


def _example(term, row, games):
    # A shared game summary can cover many mechanics and cannot stand in for a
    # missing observation. Keep the locator and claim from the same record.
    fields = ("observation", "url", "locator", "kind", "reviewed")
    for game_id in term.get("examples", ()):
        item = term.get("observations", {}).get(game_id, {})
        if game_id in games and all(item.get(k) for k in fields):
            return {"game": games[game_id]["title"], **{k: item[k] for k in fields}}
    for item in row.get("examples", ()):
        if item.get("game") and all(item.get(k) for k in fields):
            return {"game": item["game"], **{k: item[k] for k in fields}}


def _resolve(specs, rows, terms, games, veto=""):
    """Omit incomplete recipes instead of changing the contracts between parts."""
    by_term = {item["term"]: item for item in terms}
    glossary = {row["term"]: row for row in rows if "definition" in row}
    denied = gamedev._runs(veto)
    results = []
    for spec in specs:
        components = []
        cited = 0
        for name, role in spec.components:
            term, row = by_term.get(name, {}), glossary.get(name, {})
            if not (term or row):
                break
            aliases = [name, *term.get("aliases", ()), *row.get("note", {}).get("aliases", ())]
            if any(gamedev._joined(form) in denied for a in aliases
                   for form in (a, a + "s", a + "es", a.removesuffix("s"))):
                break
            part = dict(term=name, role=role, examples=[])
            if term:
                part["id"] = term["id"]
            if cited < 2 and (example := _example(term, row, games)):
                part["examples"].append(example)
                cited += 1
            components.append(part)
        else:
            if cited:
                results.append(dict(id=spec.id, title=spec.title, kind="proposal", components=components,
                                    interactions=list(spec.interactions), decisions=list(spec.decisions),
                                    alternatives=[spec.alternative], risks=[spec.risk], tuning=[spec.tuning],
                                    tests=list(spec.tests)))
    return results


def all_recipes(rows, terms, games):
    """List supported proposals in editorial order, with direct component evidence."""
    return _resolve(_RECIPES, rows, terms, games)


_ZERO = r"(?<!\.)(?:zero|0+(?:\.0+)?)"
_COMBAT_PART = (r"(?:stamina|hit[ -]?stop|i[ -]?frames?|invulnerability(?: frames)?|"
                r"immunity|invincibility|recovery|perfect dodges?|hit ?boxes|camera shake)")
_TRAILING_VETO = re.compile(
    rf"\b(?:with )?({_COMBAT_PART}(?: (?:and|or) {_COMBAT_PART})*) "
    r"(?:(?:is|are|should|must|will) )?(?:be )?(?:off|disabled|excluded|unwanted|"
    r"not (?:be )?(?:used|required|needed|allowed|enabled|charged|spent))\b", re.I)


def normalize_constraints(query):
    """Turn trailing combat refusals into prefix vetoes before matching game features."""
    # Feed the planner and the recipe matcher the same coordinated exclusions.
    query = _TRAILING_VETO.sub(
        lambda m: "without " + re.sub(r" (?:and|or) ", " and without ", m[1], flags=re.I), query)
    query = re.sub(rf"\b((?:dodge )?rolls?|dodges?) (?:with (?:a )?(?:{_ZERO}|no) cost|"
                   rf"(?:at |for ){_ZERO} cost|costs? nothing|(?:with )?a cost of {_ZERO}(?!\.\d))\b",
                   r"\1 without stamina cost", query, flags=re.I)
    return re.sub(rf"\b(?:with (?:a )?)?(?:(?:costs? |costing )?{_ZERO} stamina(?: cost)?|"
                  rf"stamina costs? (?:of |is |to |= )?{_ZERO}(?!\.\d))\b",
                  "without stamina cost", query, flags=re.I)


def scope(query):
    """Keep proposal constraints available to follow-up decisions and experiments."""
    text = normalize_constraints(systems._normalize(query))
    text = re.sub(r"\b(?:turn off|switch off|get rid of)\b", "disable", text)
    # Keep the subject and trailing negation together through clause splitting.
    text = re.sub(r"\b(?:(?:is|are|was|were|will|should|must|can) )?not (?:be )?"
                  r"(?:used|required|wanted|needed|allowed|enabled|included|charged|spent)\b", "unwanted", text)
    # Keep the trailing refusal with its subject when scope splits on "not".
    text = re.sub(r"\bso (?:that )?(?=\w)", "then ", text)
    text = re.sub(r"\bwith ([^,.;!?]+?) (?:disabled|excluded|unwanted)\b", r"without \1", text)
    text = re.sub(r"\b(?:have|has) no weight\b", "feel weak", text)
    clauses, denied, exceptions, choices = systems.scope(text)
    wanted = []
    for clause in clauses:
        if _has(clause, r"disabled|excluded|unwanted|turned off|switched off|"
                        r"(?:hit ?stop|i ?frames?|damping|buffering|exposure|stamina) off"):
            denied.append(clause)
        else:
            wanted.append(clause)
    goal = " ".join(wanted)
    veto = " ".join(denied + exceptions)
    if _has(text, r"free (?:rolls?|dodges?)|stamina free|stamina (?:costs? )?unwanted"):
        veto += " stamina"
    if _has(goal, r"keep (?:time|the action) moving|(?:make|keep|want) .{0,40}\bweightless|"
                  r"(?:must|should) (?:be|feel) weightless"):
        veto += " hitstop"
    if _has(goal, r"keep (?:the )?camera (?:still|fixed)"):
        veto += " moving the camera"
    return wanted, veto, choices or _has(text, r"compare|difference between|either|which is better")


def recommend(query, rows, terms, games, *, limit=3):
    """Select positive goals only. Return an empty list for ambiguity or a miss."""
    if limit <= 0 or not query.strip():
        return []
    wanted, veto, alternatives = scope(query)
    if not wanted or alternatives:
        return []
    goal = " ".join(wanted)
    specs = []
    for spec in _RECIPES:
        # Adjacent visual requests can share a location after the conjunction.
        if (spec.id == "cinematic-interiors" and
                _has(goal, r"light\w* (?:and )?reflections? (?:in|for) (?:my |the |a )?(?:kitchen|room|interior)")):
            if not _has(veto, spec.veto):
                specs.append(spec)
            continue
        if any(_has(clause, spec.id.replace("-", " ")) or clause == spec.title.casefold()
               or all(_has(clause, pattern) for pattern in spec.signals) for clause in wanted):
            if not _has(veto, spec.veto):
                specs.append(spec)
    if not specs or _reference(systems._normalize(query), games, specs):
        return []
    return _resolve(specs, rows, terms, games, veto)[:limit]
