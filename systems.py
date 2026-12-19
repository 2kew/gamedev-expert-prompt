"""Offline composition of game systems. Contracts here are proposals, not game evidence."""
import argparse
import json
import re
import sys
from dataclasses import dataclass
from graphlib import TopologicalSorter

import gamedev
import vocabulary


@dataclass(frozen=True)
class Mechanism:
    terms: tuple[str, ...]
    owner: str
    trigger: str
    inputs: str
    state: str
    output: str
    rule: str
    alternative: str
    tradeoff: str
    edge: str
    test: str


# Each record can be used alone. Contracts *between* records live in CONNECTIONS.
MECHANISMS = {
    "stamina": Mechanism(
        ("Stamina",), "Exertion budget", "Action request or recovery tick",
        "available energy, action cost, rest delay", "balance and last spend tick", "EnergySpent(actor, action, amount)",
        "Reserve the full cost before accepting an action. Regenerate up to capacity after the rest delay.",
        "Allow debt.", "A final move remains possible but can extend exhaustion.",
        "Return a reservation if the action fails before starting.",
        "Submit two actions that together exceed the balance. Only the affordable prefix starts."),
    "sprint": Mechanism(
        ("Sprint",), "Locomotion controller", "Run input or movement eligibility changes",
        "held input, travel direction, movement permissions", "running flag and speed cap", "SprintChanged(actor, active)",
        "Raise the speed cap during eligible movement. Restore the normal cap immediately on release or interruption.",
        "Toggle sprint.", "Reduces button holding but requires explicit cancellation.",
        "Clear the flag when control switches characters.",
        "Release run while moving forward. Speed returns to the walk range without stopping."),
    "dodge-roll": Mechanism(
        ("Dodge roll",), "Evasion controller", "Accepted dodge input",
        "input direction, collision sweep, duration", "travel progress and remaining distance", "RollStarted(actor, direction, tick)",
        "Capture a legal direction on entry and sweep the remaining displacement each tick. End on obstruction or completion.",
        "Allow steering.", "Late corrections reduce commitment.",
        "Discard repeated presses in the same tick.",
        "Roll toward a thin wall. Travel stops on the near side and control returns once."),
    "cooldown": Mechanism(
        ("Cooldown",), "Action timer", "An action commits",
        "action ID, simulation clock, duration", "next eligible tick per action", "ReadyChanged(actor, action, ready)",
        "Allow a request at or after the ready tick. Advance the deadline only on success.",
        "Use charges.", "Charges permit bursts but need per-charge recovery.",
        "Keep paused time out of the simulation clock.",
        "Press before, at and just after the deadline. Only the boundary press succeeds."),
    "experience-points": Mechanism(
        ("Experience points",), "Progression ledger", "A credited activity ends",
        "recipient, activity ID, award", "total experience and credited IDs", "ExperienceAdded(actor, total, delta)",
        "Credit each completed activity once and process every threshold crossed by the new total.",
        "Advance only at milestones.", "Predictable pacing reduces freedom to train elsewhere.",
        "Ignore duplicate completion messages.",
        "Grant enough experience for two levels in one event. Both thresholds fire exactly once."),
    "skill-tree": Mechanism(
        ("Skill tree",), "Skill allocator", "A node purchase is requested",
        "node, prerequisite ranks, available points", "owned ranks and unspent points", "SkillLearned(actor, node, rank)",
        "Check prerequisite ranks and cost together. Commit the debit and rank increase atomically.",
        "Use independent perks.", "Fewer dependencies simplify respecs but remove specialization paths.",
        "Reject a refund that would orphan a dependent rank.",
        "Buy a locked node, buy its parent and retry. Only the last child request spends points."),
    "reputation-system": Mechanism(
        ("Reputation system",), "Faction ledger", "A faction observes a committed outcome",
        "faction, event ID, standing delta", "standing and tier per faction", "StandingChanged(faction, tier, value)",
        "Apply a bounded delta once per event and refresh the tier on a threshold crossing.",
        "Use binary allegiance.", "Fewer states simplify writing but remove incremental trust.",
        "Keep unrelated factions unchanged.",
        "Replay a favor at a tier boundary. Only one increase and one tier change occur."),
    "item-durability": Mechanism(
        ("Item durability",), "Equipment condition", "An item use succeeds",
        "instance ID, wear, maximum condition", "condition per item instance", "ConditionChanged(item, remaining)",
        "Apply wear once per committed use and clamp at zero. Reject use of a broken item.",
        "Track wear per stack.", "Less bookkeeping loses individual tool history.",
        "Cancelled attempts cause no wear.",
        "Use one of two identical tools until broken. The unused tool remains intact."),
    "equipment-repair": Mechanism(
        ("Equipment repair",), "Repair service", "A repair is confirmed",
        "item, missing condition, repair cost", "pending quote and item revision", "Repaired(item, restored)",
        "Recheck the quote against the item revision. Pay only for missing condition and commit restoration once.",
        "Restore a fixed amount.", "Quick repairs may waste resources near the cap.",
        "Reject stale repair requests after a trade.",
        "Submit the same repair twice. Condition stays within bounds and only one payment settles."),
    "food-spoilage": Mechanism(
        ("Food spoilage",), "Perishable stock", "Elapsed storage time or storage change",
        "batch, storage conditions, elapsed time", "freshness and last simulated time by batch", "FreshnessChanged(batch, value)",
        "Integrate decay under the previous storage conditions before moving a batch. Clamp at zero.",
        "Assign a fixed expiry time.", "Cheaper checks cannot reflect changing storage.",
        "Preserve age when splitting a stack.",
        "Move half a batch into cold storage. Only that half decays more slowly."),
    "day-and-night-cycle": Mechanism(
        ("Day and night cycle",), "World clock", "Simulation advances",
        "elapsed seconds, day length", "day index and time of day", "TimeAdvanced(day, hour, elapsed)",
        "Advance an absolute clock and enumerate crossed day boundaries even during fast forward.",
        "Advance on actions.", "Predictable time costs remove continuous sunsets.",
        "Do not fire midnight twice when restoring a snapshot.",
        "Skip across two midnights. The day index advances twice and the hour wraps correctly."),
    "weather": Mechanism(
        ("Dynamic weather", "Wetness"), "Weather simulation", "Weather tick or shelter change",
        "storm intensity, shelter mask", "exposure by cell", "RainExposure(cell, rate, dt)",
        "Multiply local rainfall by the uncovered fraction. Integrate over simulation time.",
        "Use one rain rate per zone.", "Zones cost less but ignore small overhangs.",
        "Recompute exposure when a roof breaks during a storm.",
        "Move identical probes across a roof edge. Only the exposed probe accumulates rain."),
    "scent": Mechanism(
        ("Scent trail", "Stimulus decay"), "Scent field", "Ground travel and each simulation tick",
        "position, distance travelled, elapsed time", "bounded samples of source, position, age and strength",
        "ScentSample(id, point, strength, age)",
        "Deposit markers at distance intervals. Spread strength to nearby connected cells with distance falloff. "
        "Subtract dry decay times elapsed seconds, clamp at zero and retire exhausted samples.",
        "Diffuse scent across a continuous grid.", "A grid blends overlapping trails but costs more per active cell.",
        "Break the trail on teleport. Cap repeated deposits at one stationary point.",
        "Walk an L, then stop. Fresh samples follow both legs, fade with distance and eventually disappear."),
    "bait": Mechanism(
        ("Distraction item", "Resource reservation"), "Food lure", "Drop, consume or expire bait",
        "item ID, landing point, lifetime", "active food sources and claimant IDs", "LureChanged(id, point, appeal, active)",
        "Emit one attraction source at the settled food position. Reserve it for the first successful claimant. "
        "Withdraw the attraction on consumption or expiry.",
        "Allow several enemies to investigate a shared lure.", "Shared lures gather groups but can trivialize patrols.",
        "Release a claim if its owner is removed or cannot reach it.",
        "Drop one piece of food between two enemies. Both can detect it but exactly one consumes it."),
    "noise": Mechanism(
        ("Noise propagation", "Hearing threshold"), "Acoustic simulation", "A world action emits noise",
        "origin, loudness, barrier costs", "remaining strength per reachable room", "NoiseHeard(id, point, strength)",
        "Propagate a pulse through connected rooms, subtracting distance and doorway losses. Stop below threshold.",
        "Test straight-line distance.", "Cheaper range checks can carry noise across sealed walls.",
        "Keep the strongest arrival per pulse to suppress duplicate paths.",
        "Repeat a footstep with the door open and closed. A listener near threshold hears only the open case."),
    "sight": Mechanism(
        ("Line of sight", "Vision cone"), "Vision sensor", "Observation tick",
        "eye pose, target bounds, occluders", "visible sample count", "Sighted(id, point, fraction)",
        "Reject targets outside the view cone and test exposed body points against solid cover.",
        "Use one chest ray.", "Fewer tests miss a head above cover.",
        "Ignore the observer's own collider.",
        "Peek over a crate, then crouch completely. Only the peek generates a sighting."),
    "memory": Mechanism(
        ("Sensory memory", "Stimulus", "Stimulus decay"), "AI perception and sensory memory",
        "Sensor update or elapsed simulation time", "local observations, detection threshold",
        "per-agent clues with sense, observed point, confidence and timestamp", "CluesUpdated(agent, observations)",
        "Record only detectable signals. Freeze the observed point between observations. Reduce confidence "
        "as clues age and discard expired entries.",
        "Keep only the strongest clue.", "A single slot saves memory but loses competing leads.",
        "Key observations by sense and source so a weak clue cannot overwrite a stronger unrelated one.",
        "Move an unseen target. The remembered point stays fixed and confidence falls without new evidence."),
    "decision": Mechanism(
        ("Utility AI", "Utility curve", "Hysteresis"), "AI action selector", "Evidence or action validity changes",
        "available actions, travel costs, confidence", "current goal, score and switch margin", "GoalChanged(agent, clue, point)",
        "Discard invalid actions. Score investigation by confidence and relevance minus travel cost. "
        "Keep the current goal until a challenger exceeds it by a margin. Fall back to patrol if none qualify.",
        "Use fixed action priorities.", "Predictable priorities can ignore unusually strong new evidence.",
        "Invalidate an impossible goal before applying the switch margin.",
        "Alternate two nearly tied clues. The agent holds its goal until the margin is crossed, then switches once."),
    "investigation": Mechanism(
        ("Investigation state", "Pathfinding", "Search pattern"), "Navigation and investigation",
        "Goal change, arrival or blocked path", "goal point, walkable areas", "route, search radius and visited points",
        "SearchEnded(agent, clue, outcome)",
        "Route to the nearest reachable location at the reported point. Search a bounded set of nearby spots, "
        "then report success, unreachable or exhausted.",
        "Send the agent to one waypoint.", "A single stop costs less but misses nearby hiding places.",
        "Cancel stale routes immediately when the goal changes.",
        "Seal the only access mid-route. The agent reports failure once and stops walking into the barrier."),
    "inventory": Mechanism(
        ("Inventory management", "Inventory reservation"), "Inventory", "A transfer is requested",
        "item ID, quantity, capacity", "owned stacks and reservations", "StockChanged(item, delta, revision)",
        "Reserve stock and destination space together, then commit once or release both.",
        "Use unlimited slots.", "Simpler transfers remove carrying decisions.",
        "Release reservations if either container disappears.",
        "Attempt two withdrawals of the last unit. Exactly one succeeds and the count stops at zero."),
    "crafting": Mechanism(
        ("Crafting", "Crafting recipe"), "Recipe processor", "A recipe is selected",
        "recipe ID, ingredients, available space", "pending job and reserved quantities", "Crafted(job, product, quantity)",
        "Check all ingredients and output space before starting. Exchange the full batch in one commit.",
        "Process jobs instantly.", "Instant exchange removes queue management but simplifies cancellation.",
        "Cancel a job before completion and release its inputs exactly once.",
        "Try a recipe one ingredient short, then supply it. Only the second attempt yields a product."),
    "production": Mechanism(
        ("Production chain", "Throughput"), "Factory scheduler", "Machine tick or buffer change",
        "machine links, processing times", "input and output buffers per machine", "BatchReady(machine, goods, count)",
        "Move completed batches downstream only when space is available. Pause blocked upstream work.",
        "Pool all buffers.", "Shared pools simplify routing but hide bottlenecks.",
        "Resolve competing transfers in a stable order.",
        "Block the final output, let buffers fill and reopen it. Every input is accounted for after restart."),
    "farming": Mechanism(
        ("Soil moisture", "Harvest yield"), "Crop simulation", "Growth tick",
        "water supplied, crop requirements", "moisture and maturity by plot", "HarvestReady(plot, yield)",
        "Clamp stored water to soil capacity. Advance growth during hydrated ticks and consume water once.",
        "Use a watered flag per day.", "A daily flag is easier to read but loses partial watering.",
        "Apply catch-up ticks once when a plot reloads.",
        "Compare identical planted plots. The watered one reaches harvest before the dry one."),
    "market": Mechanism(
        ("Supply and demand", "Vendor"), "Market", "Trade or restock",
        "stock level, demand, base price", "stock and quote revision per good", "PriceChanged(good, price, revision)",
        "Reprice from bounded scarcity after settled trades. Confirm stale quotes before charging.",
        "Update only at daybreak.", "Stable daily prices invite trades just before the reset.",
        "Clamp the minimum stock divisor and reject purchases of unavailable goods.",
        "Buy out half a stock, then replenish it. With demand fixed, price rises and returns to baseline."),
    "loot": Mechanism(
        ("Loot table", "Drop rate"), "Reward resolver", "A reward source is claimed",
        "eligible entries, weights, source ID", "claim ledger and random stream", "LootGranted(claim, item, count)",
        "Filter by eligibility and draw once from positive weights. Record the outcome by claim ID.",
        "Use a fixed reward list.", "Fixed prizes are predictable but reduce repeat variety.",
        "Handle an empty eligible set explicitly.",
        "Replay a claim twice. Both reads show the same result and only one grant occurs."),
    "dungeon": Mechanism(
        ("Procedural generation", "World seed", "Generation constraint"), "Map generator",
        "A level is requested", "seed, room pool, layout limits", "room graph and generator version",
        "LayoutReady(seed, rooms, links)", "Connect entrance and exit first. Add branches using a seeded stream, "
        "validate traversal and use a known valid fallback after bounded retries.",
        "Shuffle handcrafted sections.", "Fewer combinations make it easier to verify connectivity.",
        "Reject a layout with an isolated exit.",
        "Build twice with the same seed and version. Room links match and a traversal reaches the exit."),
    "locks": Mechanism(
        ("Lock and key", "Generation constraint"), "Progression validator", "A gate is placed or opened",
        "traversal graph, key locations", "reachable nodes and unlocked gates", "GateChanged(gate, open)",
        "Traverse from the entrance, collecting reachable keys and expanding through matching gates until stable.",
        "Use one reusable key.", "Simpler validation loses ordering puzzles.",
        "Reject a key locked behind its own door.",
        "Swap a key from before to after its gate. The second layout fails validation."),
    "waves": Mechanism(
        ("Wave spawning", "Spawn budget"), "Encounter director", "Wave entry or enemy defeat",
        "wave definition, spawn points, budget", "living cost and pending enemies", "WaveCleared(wave, encounter)",
        "Admit spawns while the live cost fits. End only when the queue and living set are empty.",
        "Schedule fixed timed spawns.", "Fixed schedules can overwhelm a slow group.",
        "Reject a unit whose cost exceeds the entire budget.",
        "Delay the last spawn with a blocked point. Clearing waits until it appears and is defeated."),
    "deck": Mechanism(
        ("Deckbuilding", "Draw pile"), "Deck manager", "Card acquisition or draw",
        "card instance, pile order, hand limit", "owned cards, hand and discard", "DeckChanged(card, fromPile, toPile)",
        "Move each instance between disjoint piles. Shuffle discards only when a draw needs an empty pile.",
        "Retain the discard order.", "Predictable draws permit planning but repeat combos.",
        "End a draw when both piles are empty.",
        "Draw across a reshuffle. Every owned instance appears in exactly one pile or the hand."),
    "turns": Mechanism(
        ("Action points", "Turn-based"), "Turn controller", "Action request or turn boundary",
        "actor, cost, turn number", "active actor and remaining budget", "ActionCommitted(actor, turn, cost)",
        "Validate turn and available points before committing a move and deducting its cost.",
        "Allow a single move per turn.", "Shorter turns reduce combinations.",
        "Discard queued moves from the previous turn.",
        "Spend the final point, then request another paid move. The second request leaves state unchanged."),
    "quest": Mechanism(
        ("Quest stage", "Quest prerequisite"), "Quest tracker", "An objective event arrives",
        "objective ID, actor, prerequisite facts", "current stage and credited events", "StageChanged(quest, stage)",
        "Accept events only for the active objective. Record each completion once and reevaluate available stages.",
        "Use one linear stage list.", "Simpler tracking limits parallel objectives.",
        "Ignore duplicate turn-ins and stale objective IDs.",
        "Complete a prerequisite and replay the same event. The next stage unlocks exactly once."),
    "dialogue": Mechanism(
        ("Dialogue tree", "Dialogue flags"), "Conversation controller", "Conversation start or option selection",
        "speaker, selected option, world facts", "current node and committed choices", "ChoiceMade(node, option, flags)",
        "Evaluate conditions before displaying choices. Commit a valid selection once and resolve the next node.",
        "Branch briefly and rejoin.", "Rejoining bounds script size but weakens long-term consequences.",
        "Provide a valid exit when every conditional option is hidden.",
        "Choose different replies from the same start. The selected flag changes which follow-up appears."),
    "sound": Mechanism(
        ("Spatial audio", "Audio occlusion"), "Spatial mixer", "Emitter or listener moves",
        "listener pose, emitter position, blockers", "active voices and obstruction gain", "CueLocated(id, origin, time)",
        "Position the sound relative to the listener. Smooth attenuation as the direct path becomes obstructed.",
        "Use authored room sends.", "Room mixes are cheaper but less precise at doors.",
        "Release voices when their source despawns.",
        "Circle a fixed ringing source. Direction tracks the source and closing a solid door attenuates it."),
    "captions": Mechanism(
        ("Closed captions", "Directional captions"), "Caption presenter", "A labeled cue starts or ends",
        "cue ID, text, timestamp, optional origin", "active labels, priority and reading time", "CaptionShown(id, label)",
        "Resolve text before audio gain. For located cues, update direction in view space and pair it with a label.",
        "Group repeating cues by source.", "Grouping reduces clutter but can hide individual beats.",
        "Keep critical warnings visible when ambient cues overlap.",
        "Mute playback and rotate past a located warning. Its text remains legible and its direction updates."),
    "access": Mechanism(
        ("Redundant coding", "Colorblind mode"), "Accessible cue renderer", "A status or display preference changes",
        "semantic status ID, player settings", "symbol and text mapping", "CueRendered(status, symbol)",
        "Pair each distinct state with a unique shape and text label that survive a palette change.",
        "Use an optional high-contrast palette.", "An overlay aids contrast but may obscure background detail.",
        "Retain the mapping on an immediate settings change.",
        "Remove all color from two opposing statuses. Both remain distinguishable by shape and label."),
    "music": Mechanism(
        ("Adaptive music", "Music quantization"), "Music director", "Intensity band changes",
        "intensity, beat clock, available layers", "active section and pending transition", "SectionChanged(section, beat)",
        "Queue one transition at the next musical boundary. Replace obsolete requests before playback.",
        "Crossfade immediately.", "Faster feedback can interrupt a phrase.",
        "Cancel a pending transition when danger ends before the boundary.",
        "Enter danger just before a bar. The next bar changes once without restarting the beat."),
    "rhythm": Mechanism(
        ("Timing window", "Audio clock"), "Rhythm judge", "A timestamped note input arrives",
        "chart, playback clock, calibration", "unjudged notes and accumulated score", "NoteJudged(note, offset, grade)",
        "Compare corrected input time with the nearest eligible note on the audio timeline. Consume it once.",
        "Widen early and late windows.", "More forgiving timing reduces precision differences.",
        "Freeze pending judgments while playback is paused.",
        "Replay identical input times at two frame rates. Every note receives the same grade."),
    "fog": Mechanism(
        ("Volumetric fog", "Local fog volume"), "Atmosphere renderer", "Per view during scene rendering",
        "camera depth, local density, lighting", "scattering and transmittance", "FogIntegrated(view, transmittance)",
        "Integrate light and density up to opaque depth. Composite the scene before drawing interface elements.",
        "Use height-based fog.", "Lower cost sacrifices local variation.",
        "Invalidate temporal history after a camera cut.",
        "Cross a fog boundary. Distant scenery fades and a foreground interface stays sharp."),
    "beam": Mechanism(
        ("Light shafts", "Volumetric lighting"), "Light renderer", "Light or blocker moves",
        "light direction, opaque depth, shadow visibility", "visible lit segments", "BeamLit(view, segments)",
        "Restrict lit segments to unobstructed space and taper intensity toward the beam edge.",
        "Use a clipped translucent shape.", "Cheaper geometry can reveal intersections when viewed from inside.",
        "Clip against near obstacles even when the lamp is offscreen.",
        "Close one gap in a row of shutters. Its shaft disappears while neighboring shafts remain."),
    "budget": Mechanism(
        ("Frame time histogram", "Profiler"), "Frame profiler", "A repeatable scene is played",
        "CPU and GPU timings, target frame time", "per-pass timings and slow frames", "BudgetExceeded(pass, duration)",
        "Warm the scene, record a fixed path, isolate one costly pass and rerun at the same resolution.",
        "Capture individual frames.", "Single frames reveal details but can miss periodic spikes.",
        "Separate first-use stalls from steady play.",
        "Repeat the same camera route with the suspect pass disabled. Compare slow-frame counts against the target."),
    "online": Mechanism(
        ("Server authority", "State replication"), "Authoritative simulation", "A player command arrives",
        "player ID, sequence, action, tick", "accepted sequences and world revision", "CommandAccepted(player, seq, tick)",
        "Validate ownership and preconditions once. Commit accepted commands in tick order and replicate confirmed changes.",
        "Run the authority on a player host.", "Hosting saves infrastructure but needs a host departure policy.",
        "Reject stale commands after reconnection.",
        "Delay and duplicate an action. Both peers converge on one confirmed result."),
    "prediction": Mechanism(
        ("Client-side prediction", "Server reconciliation"), "Local prediction", "Local input or acknowledgement",
        "input history, confirmed snapshot", "pending commands and predicted pose", "PoseCorrected(seq, pose)",
        "Apply movement locally. Restore the confirmed pose on correction and replay only unacknowledged input.",
        "Wait for confirmation.", "Simpler synchronization adds input delay.",
        "Suppress duplicate presentation events during replay.",
        "Reject one predicted move and accept the next. After acknowledgement both poses agree."),
    "save": Mechanism(
        ("World persistence", "Serialization"), "Save store", "A stable simulation boundary is reached",
        "durable IDs, committed state, format version", "last complete snapshot", "Saved(slot, revision)",
        "Serialize committed records by stable ID. Validate a replacement snapshot before publishing it.",
        "Journal changes between snapshots.", "Smaller writes increase recovery complexity.",
        "Recover the previous snapshot after an interrupted write.",
        "Save, change the world, then reload. Durable values match the saved revision and events do not repeat."),
    "authoring": Mechanism(
        ("Data-driven design", "Asset validation", "Property inspector"), "Content authoring tools",
        "An author edits or imports a definition", "schema, property values, referenced assets",
        "draft and last valid revision", "DefinitionPublished(id, version)",
        "Expose named fields with units and stable IDs. Reject invalid ranges and missing references before publishing.",
        "Use constrained presets.", "Presets reduce mistakes but limit novel combinations.",
        "Keep the last valid definition active if validation fails.",
        "Break a reference in a draft. The editor identifies the exact field and runtime keeps its previous version."),
}


# A directed connection means the receiver needs the producer's output to
# implement this particular behavior. The reverse runtime notification (e.g.
# route invalidation) does not imply a second build dependency.
CONNECTIONS = {
    ("stamina", "sprint"): (
        "Pay the running cost per simulation step. Exit sprint when the next step is unaffordable.",
        "Hold run to exhaustion at two frame rates. Both runs stop at the same simulation time."),
    ("stamina", "dodge-roll"): (
        "Reserve a single roll cost before movement begins. Reject an unaffordable roll without moving.",
        "Attempt a roll just below and exactly at cost. Only the second moves and empties the balance."),
    ("cooldown", "dodge-roll"): (
        "Check the roll deadline before authorizing movement. Restart the timer on a successful roll.",
        "Mash dodge through one deadline. Only the first legal press begins another roll."),
    ("quest", "experience-points"): (
        "Credit the completed objective by quest instance and recipient before publishing the new total.",
        "Repeat a turn-in after reconnecting. The experience total increases once."),
    ("waves", "experience-points"): (
        "Grant the wave award on a confirmed clear using the encounter and wave as a unique key.",
        "Clear two waves and replay the last clear. Only two awards appear."),
    ("experience-points", "skill-tree"): (
        "Make earned points available after each level threshold, before validating pending unlocks.",
        "Cross a threshold with a purchase queued. The earned point can be spent only once."),
    ("quest", "reputation-system"): (
        "Apply the quest outcome to the affected faction once per completed stage.",
        "Abandon then finish the quest. Only the completed stage changes standing."),
    ("dialogue", "reputation-system"): (
        "Apply faction consequences on committed replies. Previewing a choice leaves standing unchanged.",
        "Preview a hostile reply and select a neutral reply. Standing stays unchanged."),
    ("reputation-system", "market"): (
        "Requote faction offers when the standing tier changes. Require confirmation of a revised price.",
        "Cross a discount threshold with a shop open. Only the matching merchant revises its quote."),
    ("inventory", "item-durability"): (
        "Bind condition to the transferred item instance across bag and equipment slots.",
        "Move a worn tool out and back. Its remaining uses stay unchanged."),
    ("item-durability", "equipment-repair"): (
        "Quote restoration against the latest condition and cap the result at the original maximum.",
        "Wear the tool after a quote. The old quote must be refreshed before payment."),
    ("inventory", "food-spoilage"): (
        "Move each batch with its original freshness record. Keep different ages separate when stacking.",
        "Merge old and fresh food. The older units still expire first."),
    ("food-spoilage", "crafting"): (
        "Revalidate ingredient freshness at commitment and release the reservation if a batch expired.",
        "Let a reserved ingredient expire during a queued job. No product or second debit appears."),
    ("day-and-night-cycle", "food-spoilage"): (
        "Calculate storage age from elapsed world time including skipped nights.",
        "Sleep overnight and compare with waiting the same hours. Freshness matches."),
    ("day-and-night-cycle", "farming"): (
        "Process each elapsed growth interval once, including intervals crossed during sleep.",
        "Skip one day and compare with normal speed. Plot maturity and water consumption agree."),
    ("day-and-night-cycle", "market"): (
        "Use the day index to run each scheduled restock once, including missed days.",
        "Reload at the restock boundary. No extra goods enter the market."),
    ("weather", "scent"): (
        "Before sensing, subtract wash rate × local rain exposure × elapsed seconds from each exposed marker. "
        "Clamp once with dry decay. Keep sheltered markers on dry decay.",
        "Lay matching trails outdoors and under a roof. In rain only the exposed trail vanishes early. "
        "Stopping rain must not resurrect it."),
    ("scent", "memory"): (
        "Sample nearby markers above threshold. Record the strongest fresh point, never the hidden player's current coordinates.",
        "Turn a corner and remove the next marker. Tracking ends at the last sampled point."),
    ("bait", "memory"): (
        "Give each detectable food source its own clue ID. Revoke eligibility when the source is claimed or disappears.",
        "Drop bait beside another clue, then remove it. The other clue remains available."),
    ("sight", "memory"): (
        "Refresh the observed point only on a confirmed sighting.",
        "Hide behind a wall and move. The last visible point stays on the near side."),
    ("noise", "memory"): (
        "Store the audible origin with confidence proportional to the remaining pulse strength.",
        "Play a pulse below and then above threshold. Only the second creates a clue."),
    ("memory", "decision"): (
        "Rescore on confidence changes. Exclude consumed, expired and unreachable observations before choosing.",
        "Let the winning clue expire during a near tie. The remaining valid lead wins immediately."),
    ("bait", "decision"): (
        "Weight food appeal by freshness and proximity. Compare against the incumbent goal including the switch margin.",
        "Offer weak then strong food near a tracking enemy. Only the stronger offer diverts it. Consumption forces a new decision."),
    ("decision", "investigation"): (
        "Replace the route on a goal change. Report exhausted or unreachable clues back to the selector before rescoring.",
        "Block the selected route. The next decision changes target or resumes patrol without repeatedly choosing the failed clue."),
    ("inventory", "bait"): (
        "Create a lure only after a successful item transfer to the ground.",
        "Try to drop the last food twice. One debit creates one world source."),
    ("inventory", "crafting"): (
        "Reserve required stacks by revision and settle them against the job ID.",
        "Start two jobs with one batch of inputs. Exactly one completes."),
    ("crafting", "production"): (
        "Release a completed recipe into its machine's reserved output slot.",
        "Block the belt during completion. The product waits once and moves once after release."),
    ("weather", "farming"): (
        "Apply local rain as water before growth and cap it at soil capacity.",
        "Plant identical plots under cover and outside. A storm advances only the exposed dry plot."),
    ("farming", "inventory"): (
        "Transfer a harvest once per plot cycle after confirming space.",
        "Harvest with a full bag, free a slot and retry. The crop remains until one successful transfer."),
    ("farming", "market"): (
        "Count harvested units offered for sale in the next supply update.",
        "Compare two equal markets after a bumper harvest reaches one. The supplied market quotes less."),
    ("inventory", "market"): (
        "Update available supply from committed merchant stock changes.",
        "Cancel a pending purchase. Neither the price nor available units change."),
    ("production", "market"): (
        "Publish delivered production as supply only at delivery.",
        "Block deliveries through a price update. Undelivered batches have no effect on quotes."),
    ("waves", "loot"): (
        "Use the cleared encounter and wave index together as the claim ID.",
        "Defeat the last two enemies in the same tick. The wave grants one reward."),
    ("loot", "inventory"): (
        "Use the claim ID as a transfer key. Hold undelivered items until space is available.",
        "Retry a full-bag grant after freeing space. It arrives once with its original roll."),
    ("loot", "deck"): (
        "Convert eligible card drops into unique card instances on acceptance.",
        "Accept the same reward notification twice. Deck size increases by one."),
    ("turns", "deck"): (
        "Move a played card out of hand only after the turn controller authorizes its cost.",
        "Attempt a card above budget. It stays in hand and points are unchanged."),
    ("dungeon", "locks"): (
        "Validate key reachability on the generated graph before exposing the level.",
        "Generate a seed with a circular key dependency. Reject that layout before play."),
    ("dungeon", "waves"): (
        "Choose spawn sites in reachable rooms of the generated layout.",
        "Isolate one room. No required enemy spawns in that room."),
    ("dungeon", "loot"): (
        "Derive each room's reward stream from the dungeon seed, generation version and stable room ID.",
        "Open two rooms in reverse order on a replay. Each room grants its original reward once."),
    ("dialogue", "quest"): (
        "Map committed choice flags to quest prerequisites. Ignore merely highlighted choices.",
        "Preview then cancel a reply. The quest changes only after a committed choice."),
    ("quest", "loot"): (
        "Use a unique completed stage instance as the reward claim.",
        "Revisit the quest giver after hand-in. No extra reward is awarded."),
    ("waves", "quest"): (
        "Credit the matching encounter objective on the final clear.",
        "Leave one queued wave. The quest stays active until that wave is cleared."),
    ("noise", "sound"): (
        "Play the audible event at its world origin. Keep playback volume separate from simulation strength.",
        "Mute playback and repeat a noisy action. The same enemies hear it."),
    ("sound", "captions"): (
        "Share cue ID, timestamp and source position before mixing, even for a silent output device.",
        "Mute the speakers. A moving source still gets one caption pointing to the correct side."),
    ("dialogue", "captions"): (
        "Resolve localized speaker and line text at the committed node. Cancel pending text on a skip.",
        "Skip a line during a choice. Its caption clears before the new line appears."),
    ("captions", "access"): (
        "Give each critical caption a non-color symbol alongside the label.",
        "View simultaneous danger and objective cues in grayscale. Both remain identifiable."),
    ("decision", "music"): (
        "Derive intensity from current pursuit goals and debounce changes before queuing musical transitions.",
        "Switch pursuit on and off within one beat. No obsolete danger section starts."),
    ("waves", "music"): (
        "Drop intensity after a confirmed clear at the next phrase boundary.",
        "Clear the last wave mid-bar. Combat music resolves once on the following boundary."),
    ("music", "rhythm"): (
        "Use the section beat origin from the playback clock when scheduling chart judgments.",
        "Switch sections on a downbeat. An on-beat input at the switch receives one correct judgment."),
    ("beam", "fog"): (
        "Accumulate light only inside the lit segments up to opaque depth.",
        "Slide a wall through the mist. Scattered light ends at the wall on that frame."),
    ("weather", "fog"): (
        "Drive local density smoothly from the weather sample while preserving foreground readability.",
        "Enter then leave a storm. Haze rises and returns to the same clear baseline."),
    ("online", "prediction"): (
        "Return the last accepted sequence and confirmed pose to each client.",
        "Reorder two confirmations. The older revision cannot rewind a newer confirmed pose."),
}


# Match observable actions separately so they recombine across genres.
CUES = {
    "stamina": r"stamina|endurance (?:meter|bar|cost)",
    "sprint": r"sprint(?:s|ing|ed)?(?! rac)",
    "dodge-roll": r"dodge rolls?|dodge rolling|roll(?:ing)? (?:to dodge|out of danger)|evasive rolls?",
    "cooldown": r"cool ?downs?|recharge delay",
    "experience-points": r"xp|experience points?|(?:gain|earn|award|grant|give)\w* (?:\w+ ){0,2}experience",
    "skill-tree": r"skill trees?|talent trees?|(?:unlock|learn|buy)\w* (?:\w+ ){0,2}(?:skills?|talents?)",
    "reputation-system": r"reputation|faction (?:standing|trust)|standing with (?:the )?factions?",
    "item-durability": r"durability|(?:tools?|weapons?|gear|equipment) (?:wear\w* (?:out|down)|break\w* (?:with|after))",
    "equipment-repair": r"(?:equipment|weapon|tool|gear) repairs?|repair\w* (?:\w+ ){0,2}(?:gear|tools?|equipment|weapons?)",
    "food-spoilage": r"food spoilage|(?:food|meat|produce|ingredients?) (?:\w+ ){0,2}(?:spoil\w*|rot\w*|go\w* bad)|perishable food",
    "day-and-night-cycle": r"day (?:and )?night cycle|world clock|time of day|day/night cycle|each dawn|every morning",
    "weather": r"rain(?:s|y|ing|fall|storm)?|downpours?|storms?|showers?|dynamic weather",
    "scent": r"scents?|smells?|odou?rs?|sniff\w*|follow where i walked|pick up (?:my|our) trail",
    "bait": r"bait|follow (?:the )?(?:food|meat|treats?)|lure\w*|distract\w*|decoy\w*|entic\w*|divert\w*|attract\w*|draw \w+ (?:off|away)|throw\w*|toss\w*|drop\w*|leave (?:some )?(?:food|meat)",
    "noise": r"footsteps?|hear\w* (?:\w+ ){0,3}(?:footsteps?|steps?|player|noises?|shots?|walking|running)|noise propagation|noise attracts?|sound travels?",
    "sight": r"last saw (?:me|us|the player)|line of sight|vision cones?|see (?:me|us|the player) through|spot (?:me|us|the player)|lose sight",
    "memory": r"sensory memory|remember\w* (?:\w+ ){0,3}(?:clues?|last|saw|heard)|last known position|last (?:saw|seen|heard)|sensor[y]? clues?",
    "decision": r"utility ai|prioriti[sz]\w* targets?|pick (?:a|their) target|(?:guards?|enemies|agents?) (?:\w+ ){0,2}choose (?:between|which)|weigh (?:their )?options",
    "investigation": r"investigat\w*|search (?:the )?area|pathfinding|navigate around|find (?:a|their) (?:path|way) around",
    "inventory": r"inventory|inventories|bag space|backpacks?|storage slots?|carry limit|item stacks?|(?:stash|store|carry)\w* (?:\w+ ){0,2}(?:items?|loot|gear|harvests?)|(?:fill|into|from) (?:\w+ ){0,2}bags?",
    "crafting": r"craft(?:s|ing|ed)?|recipes?|combine ingredients?|make \w+ from \w+",
    "production": r"production (?:chain|line)s?|conveyors?|assembly lines?|factories|factory|machines? (?:feed|make|produce)",
    "farming": r"crops?|farming|grow (?:\w+ ){0,2}(?:seeds?|plants?|wheat|vegetables?)|irrigat\w*|soil moisture|harvests?|watering plants",
    "market": r"buy(?! (?:\w+ ){0,2}(?:skills?|talents?)\b)|sell(?:s|ing)?|prices?|supply and demand|market(?:s|place)?|vendors?|merchants?|trading posts?|shops?|shopkeepers?",
    "loot": r"loot(?:ing)?|drop rates?|item drops?|random rewards?|rewards? (?:items?|players?|cards?)|drop (?:items?|cards?|rewards?)",
    "dungeon": r"procedural(?:ly)? (?:generat\w* )?(?:levels?|maps?|rooms?|dungeons?|generation)|random(?:ly)? (?:generat\w* )?(?:rooms?|levels?|maps?|dungeons?)|world seed|dungeons? (?:change|shuffle|different)|different (?:layout|dungeon|map) (?:each|every)",
    "locks": r"lock and key|locked (?:gates?|doors?)|keys? (?:\w+ ){0,3}(?:door|gate|lock)\w*|keys? before locks?",
    "waves": r"enemy waves?|waves? (?:of |spawn|attack|clear|end|drop)|(?:clear|survive|defeat|spawn)\w* (?:\w+ ){0,3}waves?|horde mode|wave spawning",
    "deck": r"deck ?build\w*|decks?|draw (?:a |more )?cards?|discard pile|reshuffl\w*",
    "turns": r"turn based|action points?|moves? (?:per|each) turn|turn budget",
    "quest": r"quests?|objectives?|mission progress|questline\w*",
    "dialogue": r"dialog(?:ue)?s?|conversations?|replies|branching (?:story|choices)|talk (?:to|with) \w+",
    "sound": r"spatial (?:audio|sound)|3d (?:audio|sound)|directional (?:audio|sound)|sounds? (?:from|behind|through)|muffl\w*|audio occlusion|footsteps? (?:behind|through|from)",
    "captions": r"captions?|captioning|subtitles?|visual sound cues?|show (?:\w+ ){0,4}(?:sound|noise|alarm|footsteps?) (?:came|comes|is coming) from|deaf players?|hard of hearing",
    "access": r"colou?r ?blind\w*|red green|redundant coding|high contrast|gr[ae]yscale|distinguish by shape|icons? (?:and|instead of) colou?r",
    "music": r"change (?:the )?music|adaptive music|soundtrack|music (?:\w+ ){0,3}(?:combat|fight\w*|intens\w*|switch\w*|fade\w*|chang\w*|danger|build\w*|react\w*|ramp\w*)|battle music|music layers?",
    "rhythm": r"rhythm of|rhythm game|timing windows?|hit (?:the )?(?:notes?|beats?)|on (?:the )?beat|in time (?:to|with) the music",
    "fog": r"fog(?:gy)?|mist(?:y)?|haze|hazy",
    "beam": r"light shafts?|god rays?|sunbeams?|rays? of (?:sun)?light|sunlight (?:\w+ ){0,2}through|visible beams?|beams? of light|flashlight beams?",
    "budget": r"frame (?:rate|time|budget)|fps|profil(?:e|ing)|gpu (?:time|budget|cost)|slow frames?|performance budget",
    "online": r"multiplayer|online co ?op|server auth\w*|networked|replicat\w*|sync (?:between|players|clients|state)|across clients",
    "prediction": r"client (?:side )?prediction|server reconciliation|rubber ?band\w*|predict\w* (?:\w+ ){0,2}movement|input (?:delay|lag) (?:online|over)",
    "save": r"save(?:s|d| game| file)?|saving|autosav\w*|(?:persist\w*|keep|remember) (?:\w+ ){0,2}(?:sessions?|reloads?|world)|after (?:reloading|loading|quitting)|world persistence",
    "authoring": r"content authoring|authoring tools?|data driven|asset validation|editor tools?|editors?|designers? (?:\w+ ){0,4}(?:edit|set|make|creat\w*|tun\w*|add|chang\w*|author\w*|adjust)|without (?:writing )?(?:code|coding)",
}
PATTERNS = {key: re.compile(r"\b(?:" + pattern + r")\b") for key, pattern in CUES.items()}
FOOD = re.compile(r"\b(?:food|bait|meat|treats?|snacks?|steaks?|fish|bones?|sausages?|rations?)\b")

_NEGATIVE = r"without|avoid|exclude|excluding|remove|disable|never|neither|no|not(?! only)|skip|leave out|instead of|rather than|omit|disallow|forbid"
_EXCEPTION = r"unless|except(?: for)?|other than|only if|only when"
_BREAK = re.compile(r"([,;.!?:+—]|\b(?:" + _NEGATIVE + "|" + _EXCEPTION +
                    r"|but|while|plus|and(?! night cycle\b| demand\b| key\b)|or|nor|versus|vs|then|afterwards?|finally|followed by)\b)")
_FRESH = re.compile(r"(?:please )?(?:let|make|keep|enable|i|we|add|give|use|show|allow|include|also|just|turn on|(?:enemies|guards|hounds|players?|rain|it|they) (?:should|must|can|will))\b")
_WASH = re.compile(r"\b(?:wash\w*|wip\w*|eras\w*|remov\w*|weaken\w*|affect\w*|clear\w*|dilut\w*|fad\w*|lose|loses|disappear\w*|vanish\w*)\b")
_BOOST = re.compile(r"\b(?:intensif\w*|strengthen\w*|stronger|amplif\w*|enhanc\w*|boost\w*)\b")
_CADENCE = re.compile(r"\brhythm of (?:my |the |our |your |their )?attacks?\b")
_ATTACK_RHYTHM = Mechanism(
    ("Audio clock", "Timing window"), "Attack cadence tracker", "An attack starts",
    "attack ID, audio clock", "last four distinct attack onsets", "CadenceChanged(period, time)",
    "Timestamp committed attacks on the audio clock. After two onsets, average the gaps in the rolling window.",
    "Use only the latest interval.", "Faster response makes an isolated late swing more audible.",
    "Clear the window after two seconds of silence or a pause. Ignore repeated notifications for one attack.",
    "Attack at 0, 0.4 and 1 seconds. Report a half-second mean interval after the third attack.")


def _removes_trail(clause, previous=""):
    """Require the disappearing trail or its pronoun within the same clause."""
    for verb in _WASH.finditer(clause):
        if verb[0].startswith("affect"):
            continue
        before, after = clause[:verb.start()].strip(), clause[verb.end():].strip()
        if re.match(r"(?:(?:away|off|out|the|all|old|existing|our|my|your|their|ground|fresh|a) )*"
                    r"(?:scents?|odou?rs?|smells?|trails?|markers?|tracks?)\b(?! of )", after):
            return True
        if re.match(r"(?:it|them)\b", after) and (PATTERNS["weather"].search(before) or "weather" in before) and (
                "scent" in _signals(previous) or "scent" in _signals(before)):
            return True
        # A trail can fade or be washed away. A trail mentioned earlier
        # in the sentence is not the subject of "rain washes away debris".
        subject = re.search(r"\b(?:scents?|trails?|odou?rs?|smells?|markers?|tracks?)"
                            r"(?: (?:can|will|should|might|is|are|get|gets|be|being|slowly|gradually))*$", before)
        if (re.search(r"\b(?:scents?|trails?|odou?rs?|smells?|tracks?) (?:that|which) (?:the )?rain$", before)
                and re.fullmatch(r"(?:away|off|out)?(?: like .+)?", after)):
            return True
        if subject and (verb[0].startswith(("fad", "disappear", "vanish", "weaken", "dilut"))
                        or re.match(r"(?:away|off|out|in rain)\b", after)
                        or re.search(r"\b(?:is|are|get|gets|be|being)$", before)):
            return True
    return False


_VETO = {
    "noise": r"(?:enemy|guard|ai) hearing|hearing|hear\w*|noises?",
    "bait": r"food|bait|lures?|distract\w*|decoys?",
    "scent": r"smell\w*|sniff\w*|scent\w*|odou?rs?|track\w* by smell|tracking",
    "weather": r"weather",
    "sound": r"sounds?|audio|speakers?",
    "music": r"music",
    "online": r"online|servers?|network\w*|co ?op",
    "decision": r"utility|scor\w* (?:their )?(?:actions|targets|options)",
    "memory": r"memory|remember\w*",
    "fog": r"volumetrics?|volumetric lighting",
    "beam": r"volumetrics?|volumetric lighting",
    "investigation": r"navigation|pathfind\w*|follow (?:me|us|the player)",
}


def _normalize(text):
    text = text.casefold().replace("’", "'").replace("-", " ")
    text = re.sub(r"\b(?:cannot|can't|dont|doesnt|shouldnt|mustnt|\w+n't|do not|should not|must not|can not)\b", "not", text)
    text = re.sub(r"[\r\n]+", "; ", text)
    return " ".join(text.split())


_NO_CODE = re.compile(
    r"\b(?:(?:no|without|avoid|skip|omit|exclude)(?: writing)?|"
    r"(?:not|never)(?: (?:write|show|give|generate|include|provide|send|output|return|add|"
    r"supply|produce|suggest|implement|want|need|use|share|print)(?: me| us)?)?) "
    r"(?:any |the |actual )?(?:source |example |sample |implementation )?(?:code|coding|snippets?)\b"
)


def refuses_code(query):
    return bool(_NO_CODE.search(_normalize(query)))


def game_question(query, games):
    """Identify a named game in an explanation request, never an implementation brief."""
    if refuses_code(query):
        # A refusal is a constraint on the reply, not a request to build the game.
        query = _NO_CODE.sub("", _normalize(query)).rstrip(" .;,!?")
    if (not games or not re.search(r"\b(?:how|why|what|explain|describe|analy[sz]e)\b", query, re.I)
            or re.search(r"\b(?:how (?:to|(?:do|can|should|would|could) (?:i|we|you))|"
                         r"(?:my|our) (?:game|project)|prototype|code|help me)\b", query, re.I)):
        return None
    candidates = re.findall(r"\b(?:in|from|about)\s+([^?!,;]+?)(?:\s+(?:work|play|function))?[.?!,;]*$"
                            r"|\b(?:does|did|is|(?:how|why)(?!\s+(?:does|did|is)\b))\s+(.+?)\s+(?:handles?|uses?|simulates?|implements?|models?|do|plays?|works?)\b",
                            query, re.I)
    names = {gamedev._joined(left or right) for left, right in candidates}
    if names:
        return next((key for key, game in games.items()
                     if any(gamedev._joined(name) in names for name in gamedev._game_names(key, game))), None)
    return None


def scope(text):
    """Return positive clauses, vetoes, conditions and positive choice boundaries."""
    wanted, excluded, exceptions = [], [], []
    choices = []
    group = wanted
    coordinated = rejected_use = False
    # In a weather rule "remove" is the requested action, whereas in
    # "remove rain" it is an imperative exclusion.
    text = re.sub(r"\b(rain|showers?|storms?|downpours?) ((?:should |can |must |will )?)remove\b",
                  r"\1 \2erase", text)
    pieces = _BREAK.split(text)
    for marker, phrase in zip([""] + pieces[1::2], pieces[::2]):
        phrase = phrase.strip()
        if re.fullmatch(_EXCEPTION, marker):
            group = exceptions
        elif group is exceptions and re.fullmatch(_NEGATIVE, marker):
            # A condition can itself be negative ("unless no stock remains").
            pass
        elif re.fullmatch(_NEGATIVE, marker):
            group = excluded
            coordinated = marker in {"not", "never", "neither"}
            # A switch from rejecting an existing feature to adding a new one
            # starts a fresh instruction ("do not use X and add Y").
            rejected_use = phrase.startswith("use ")
        elif marker == "or" and group is excluded and (
                phrase.startswith("with ") or (not coordinated and _FRESH.match(phrase))):
            group = wanted
        elif marker not in ("or", "nor", "and", ",", "versus", "vs") or (
                marker in ("and", ",") and _FRESH.match(phrase) and not (
                    group is excluded and coordinated and marker == "and"
                    and not (rejected_use and phrase.startswith("add "))
                    and re.match(r"(?:use|add|enable|include|allow|show|make|give|let)\b", phrase))):
            group = wanted
        if group is wanted and marker in ("or", "versus", "vs") and wanted:
            choices.append(len(wanted))
        if group is wanted and marker == "and" and wanted and re.search(r"\b(?:choose|decide|pick) between\b", wanted[-1]):
            choices.append(len(wanted))
        if group is wanted:
            phrase = phrase.removesuffix(" with")
        if phrase and (group is not wanted or phrase not in {
                "i", "we", "please", "the", "i want", "use", "add", "include", "first", "also",
                "give me code", "show me code", "show me the code", "give me the code"}):
            group.append((marker + " " + phrase).strip() if group is not wanted else phrase)
    return wanted, excluded, exceptions, choices


def _signals(text, veto=False):
    found = {k for k, p in PATTERNS.items() if p.search(text)}
    # A caption or spatial mix can name a footstep without asking for AI perception.
    if (not veto and found & {"captions", "sound"} and
            not re.search(r"\b(?:hear\w*|guards?|enemies|investigat\w*|noise propagation)\b", text)):
        found.discard("noise")
    if not FOOD.search(text):
        found.discard("bait")
    if re.search(r"\bfog of war\b", text) and not PATTERNS["fog"].search(text.replace("fog of war", "")):
        found.discard("fog")
    if re.search(r"\b(?:information scent|smell test)\b", text):
        found.discard("scent")
    if veto:
        found.update(k for k, p in _VETO.items() if re.search(r"\b(?:" + p + r")\b", text))
    return found


def _unique(values):
    return list(dict.fromkeys(values))


def _source(term, row, games):
    """Catalog references identify related concepts. Never attribute composed rules to a title."""
    references = []
    if term:
        references.append(dict(kind="mechanic", term=term["term"], id=term["id"],
                               path="data/terms", reviewed=term.get("reviewed")))
    if row:
        references.append(dict(kind="glossary", term=row["term"], path=row.get("source")))
    # Include at most one located observation per concept. An example game
    # without a term-specific observation is not evidence for this behavior.
    if row and row.get("examples"):
        example = row["examples"][0]
        if example.get("url") and example.get("locator"):
            references.append(dict(kind="observation", term=row["term"], **{
                k: example.get(k) for k in ("game", "url", "locator", "observation", "reviewed")
            }, evidence_kind=example.get("kind")))
    elif term:
        for game_id, example in term.get("observations", {}).items():
            if game_id in games and example.get("url") and example.get("locator"):
                references.append(dict(kind="observation", term=term["term"], game=games[game_id]["title"],
                                       **{k: example.get(k) for k in ("url", "locator", "observation", "reviewed")},
                                       evidence_kind=example.get("kind")))
                break
    return references


def _part(key, spec, reason, references):
    return dict(id=key, term=spec.terms[0], reason=reason, owner=spec.owner, trigger=spec.trigger,
                inputs=spec.inputs.split(", "), outputs=[spec.output], state=spec.state, rule=spec.rule,
                alternative=spec.alternative, tradeoff=spec.tradeoff, edge_case=spec.edge, test=spec.test,
                sources=references, requires=[])


class SystemDesigner:
    """Compile once for a catalog snapshot. Each design owns its lists and references."""

    def __init__(self, rows, terms, graph, games):
        self.rows = {r["term"]: r for r in rows or () if r.get("term") and r.get("definition")}
        self.terms = {t["term"]: t for t in terms or () if t.get("term") and t.get("id")}
        self.games = games or {}
        self.nodes = (graph or {}).get("nodes", {})
        self.by_id = {t["id"]: n for n, t in self.terms.items()}
        self.names = {}
        self.phrases = {}
        for name in self.rows.keys() | self.terms.keys():
            row = self.rows.get(name, {})
            term = self.terms.get(name, {})
            note = row.get("note", {})
            for alias in [*term.get("aliases", ()), *note.get("aliases", ())]:
                self._register(self.names, alias, name)
            for phrase in [row.get("request"), *term.get("phrases", ()), *note.get("phrases", ())]:
                if phrase:
                    self._register(self.phrases, phrase, name)
        # Canonical names take precedence over incidental aliases.
        for name in (*self.rows, *self.terms):
            self.names[_normalize(name)] = name
        self.special = {m.terms[0]: key for key, m in MECHANISMS.items()}
        self.special.update({"Pathfinding": "investigation", "Vision cone": "sight",
                             "Directional captions": "captions", "Subtitles": "captions",
                             "Online co-op": "online", "Colorblind mode": "access"})

    @staticmethod
    def _register(index, phrase, name):
        normalized = _normalize(phrase.strip(".?!"))
        if index.setdefault(normalized, name) != name:
            index[normalized] = None

    def _named(self, clause):
        """Longest non-overlapping concepts. Avoid incidental one-word terms like 'turn'."""
        clause = re.sub(r"^(?:(?:" + _NEGATIVE + r"|and|or|nor|use|enable|implement|build|create|support|"
                        r"add|include|give|please|let|i|want|a|an|the|with|me|my|some|either|first) )+", "", clause)
        exact = self.names.get(clause) or self.phrases.get(clause)
        if exact:
            return [exact]
        words = clause.split()
        found = []
        i = 0
        while i < len(words):
            for j in range(min(i + 8, len(words)), i + 1, -1):
                name = self.names.get(" ".join(words[i:j]))
                if name:
                    found.append(name)
                    i = j
                    break
            else:
                i += 1
        return found

    def _catalog_spec(self, name):
        row, term = self.rows.get(name, {}), self.terms.get(name, {})
        node = self.nodes.get(term.get("id"), {})
        change = term.get("implementation") or row.get("implementation")
        check = next(iter(node.get("tests", ())), None) or row.get("check")
        if not change or not check:
            return None
        return Mechanism((name,), row.get("topic") or name, node.get("intent") or row.get("request") or name,
                         "current " + name.lower() + " settings", name + " state for the current trial",
                         name + " result", change, "Compare with the unchanged baseline.",
                         term.get("tradeoff") or "The baseline isolates the change but omits the proposed behavior.",
                         "Repeat after a reset to check for state carried across trials.", check)

    def _key(self, name):
        return self.special.get(name) or self.terms.get(name, {}).get("id") or "glossary:" + name

    def _recognize(self, clauses, veto=False):
        direct = {}
        for clause in clauses:
            detected = _signals(clause, veto)
            for key in sorted(detected):
                direct.setdefault(key, clause)
            phrase = self.phrases.get(clause)
            for name in [phrase] if phrase and not detected else self._named(clause):
                key = self._key(name)
                # An authored contract already covers the other related concepts.
                if any(name in MECHANISMS[k].terms for k in detected):
                    continue
                direct.setdefault(key, clause)
        return direct

    def _prerequisites(self, reasons, denied, conflicts, questions):
        """Expand only required graph edges. Preserve a veto through transitive dependencies."""
        pending = list(reasons)
        while pending:
            key = pending.pop()
            for edge in self.nodes.get(key, {}).get("links", ()):
                if edge.get("type") != "requires":
                    continue
                name = self.by_id.get(edge.get("target"))
                if not name:
                    questions.append(f"Which missing catalog entry supplies the prerequisite for {key}?")
                    continue
                dependency = self._key(name)
                if dependency in denied:
                    conflicts.append(f"{self.by_id[key]} requires excluded {name}.")
                elif dependency not in reasons:
                    reasons[dependency] = edge["why"]
                    pending.append(dependency)

    def design(self, query):
        text = _normalize(query)
        if game_question(query, self.games):
            return dict(query=query, status="unknown", matched=False, compound=False, specialized=False,
                        mechanisms=[], interactions=[], phases=[], exclusions=[], exceptions=[], conflicts=[],
                        questions=["Check game-specific evidence before proposing a new implementation."],
                        unknowns=[query], options=[], tests=[])
        # A literal entry such as "No-kill run" or "Squash and stretch" owns
        # its internal punctuation, conjunctions and negative wording.
        literal = text.strip(".!?")
        exact = self.names.get(literal) or self.phrases.get(literal)
        if exact:
            wanted, exclusions, exceptions = [literal], [], []
            direct = {self._key(exact): literal}
        else:
            wanted, exclusions, exceptions, choices = scope(text)
            direct = self._recognize(wanted)
        positive, negative = " ".join(wanted), " ".join(exclusions)
        denied = self._recognize(exclusions, True)
        conflicts, questions, unknowns = [], [], []
        alternatives = set()
        for boundary in ([] if exact else choices):
            if boundary >= len(wanted):
                questions.append("What is the other alternative?")
                continue
            left, right = wanted[boundary-1:boundary+1]
            # Keep shared resources outside the exclusive pair, e.g. "sprint
            # or dodge with stamina". Shared prerequisites still feed both.
            for clause, branch in ((left, left.rpartition(" for ")[2]),
                                   (right, re.split(r" (?:with|using|spending|consuming) ", right, maxsplit=1)[0])):
                alternatives.update(self._recognize([branch]) or self._recognize([clause]))
        if alternatives:
            questions.append("Which alternative should be prototyped first? Compare them separately before combining them.")
        if re.search(r"\b(?:without (?:writing )?(?:code|coding)|no code)\b", text):
            direct.setdefault("authoring", "editable without code")
        if "scent" in direct and _WASH.search(positive) and "weather" not in direct:
            if re.search(r"\b(?:water|rivers?|streams?)\b", positive):
                questions.append("Should immersion wash existing ground markers or only suppress new deposits?")
        rain_effect = "wash"
        protected = [clause for clause in exclusions if _WASH.search(clause) and re.search(
            r"\b(?:it|them|scents?|odou?rs?|smells?|trails?|markers?|tracks?)\b", clause)]
        if "weather" in direct and "scent" in denied and any("scent" in _signals(c) for c in protected):
            direct.setdefault("scent", "protected trail")
        if "weather" in direct and "scent" in direct and (
                protected or re.search(r"\b(?:no effect|leave\w* (?:\w+ ){0,3}intact)\b", text)):
            rain_effect = "independent"
            # In "rain must not erase my scent" the trail is the protected object.
            if not any("scent" in _signals(c, True) and not _WASH.search(c) for c in exclusions):
                denied.pop("scent", None)
            if any(_removes_trail(c, wanted[i-1] if i else "") for i, c in enumerate(wanted)):
                conflicts.append("Decide whether rain can remove existing scent markers.")
        elif "scent" in direct and re.search(r"\b(?:decay|fade|fading|expiry|expire|disappear)\b", negative):
            denied["scent"] = "no trail decay"
        if "weather" in direct and "scent" in direct and any(
                _BOOST.search(c) and (PATTERNS["weather"].search(c) or PATTERNS["scent"].search(c))
                for c in wanted):
            if _WASH.search(positive):
                conflicts.append("Should rain make scent easier or harder to detect?")
            rain_effect = "boost"
        if re.search(r"\b(?:forget|expire|forgetting)\b", negative):
            denied["memory"] = "no memory expiry"
        for key in sorted(direct.keys() & denied.keys()):
            conflicts.append(f"Resolve the request for {direct[key]!r} alongside {denied[key]!r} before adding {key}.")
        reasons = {k: v for k, v in direct.items() if k not in denied}
        # Only a positive source can activate an inferred consumer.
        if reasons.keys() & {"bait", "scent", "noise", "sight"}:
            for key, why in (("memory", "Retain a detected clue after its source changes."),
                             ("decision", "Choose a valid goal from available observations."),
                             ("investigation", "Move to the selected clue and report the result.")):
                if key not in denied:
                    reasons.setdefault(key, why)
                else:
                    questions.append(f"How should the agent handle clues without {MECHANISMS[key].owner.lower()}?")
        if "prediction" in reasons:
            if "online" in denied:
                conflicts.append("Movement prediction needs a source of confirmed state. Which authority is allowed?")
                del reasons["prediction"]
            else:
                reasons.setdefault("online", "Confirm movement on a shared timeline.")
        if ("weather" in reasons and "scent" in reasons and rain_effect == "wash"
                and not any(_removes_trail(c, wanted[i-1] if i else "") for i, c in enumerate(wanted))):
            rain_effect = "unspecified"
            questions.append("Should rain weaken existing markers, reduce new deposits or leave tracking unchanged?")
        if exceptions:
            questions.append("Which step changes under each exception, and what should happen at its boundary?")
        for clause in ([] if exact else wanted):
            if not self._recognize([clause]) and not re.fullmatch(
                    r"(?:i want )?(?:a )?(?:survival|stealth|action|role playing|strategy|puzzle|adventure) game", clause):
                unknowns.append(clause)
        if unknowns:
            questions.append("What observable change should the unmapped wording produce?")
        if any(c not in protected and not self._recognize([c], True)
               and not re.search(r"\b(?:code|coding|no effect)\b", c) for c in exclusions):
            questions.append("Which parts of the design should the exclusion constrain?")
        self._prerequisites(reasons, denied, conflicts, questions)
        parts = {}
        for key, why in reasons.items():
            spec = MECHANISMS.get(key)
            if key == "rhythm" and _CADENCE.search(positive):
                spec = _ATTACK_RHYTHM
            if not spec:
                name = self.by_id.get(key, key.removeprefix("glossary:"))
                spec = self._catalog_spec(name)
            if not spec:
                unknowns.append(why)
                questions.append("Which rule and observable check should cover this incomplete entry?")
                continue
            references = []
            for name in spec.terms:
                if self._key(name) not in denied:
                    references.extend(_source(self.terms.get(name), self.rows.get(name), self.games))
            if not references:
                questions.append(f"Verify {spec.terms[0]} against a local source before implementing it.")
            parts[key] = _part(key, spec, why, references)
            parts[key]["inferred"] = key not in direct
            parts[key]["specialized"] = key in MECHANISMS

        links = self._connect(parts, rain_effect, positive, alternatives)
        phases = []
        sorter = TopologicalSorter({k: p["requires"] for k, p in parts.items()})
        sorter.prepare()
        while sorter.is_active():
            ready = sorted(sorter.get_ready())
            phases.append(dict(step=len(phases) + 1, mechanisms=ready,
                               tests=[parts[k]["test"] for k in ready] +
                               [link["test"] for link in links if link["target"] in ready]))
            sorter.done(*ready)
        ordered = [parts[k] for phase in phases for k in phase["mechanisms"]]
        if not ordered and not (questions or conflicts):
            questions.append("What should trigger a change, and what should the player see afterward?")
        if parts and conflicts:
            questions.append("Which conflicting requirements take priority?")
        status = ("unknown" if not parts and not conflicts else
                  "clarify" if conflicts or questions else "proposal")
        return dict(query=query, status=status, matched=bool(parts), compound=len(parts) >= 2,
                    specialized=any(p["specialized"] for p in ordered), mechanisms=ordered,
                    interactions=links, phases=phases, exclusions=exclusions, exceptions=exceptions,
                    conflicts=conflicts, questions=_unique(questions), unknowns=_unique(unknowns),
                    options=[dict(mechanism=p["id"], approach=p["alternative"], tradeoff=p["tradeoff"]) for p in ordered],
                    tests=_unique(test for phase in phases for test in phase["tests"]))

    def _connect(self, parts, rain_effect, positive, alternatives):
        links = {}

        def depends_on(source, target):
            pending, seen = [source], set()
            while pending:
                current = pending.pop()
                if current == target:
                    return True
                if current not in seen:
                    seen.add(current)
                    pending.extend(parts[current]["requires"])
            return False

        def connect(source, target, rule, test, kind="contract"):
            if source not in parts or target not in parts or source == target or (source, target) in links:
                return
            if source in alternatives and target in alternatives:
                return
            event = parts[source]["outputs"][0]
            # Graph interactions can run both ways. Only producer contracts and
            # verified prerequisite links impose a build order.
            if kind == "contract" and depends_on(source, target):
                # Runtime feedback (e.g. an unlocked quest changes standing)
                # must not make its own prerequisites impossible to build.
                kind = "interacts"
            if kind != "interacts":
                parts[target]["requires"].append(source)
                parts[target]["inputs"].append(event)
            links[source, target] = dict(source=source, target=target, event=event,
                                         rule=rule, test=test, kind=kind)

        for pair, (rule, test) in CONNECTIONS.items():
            if pair == ("weather", "scent") and rain_effect == "unspecified":
                continue
            if pair in {("dialogue", "reputation-system"), ("quest", "reputation-system")}:
                content = pair[0]
                noun = CUES[content]
                standing = CUES["reputation-system"]
                if re.search(rf"\b(?:{standing}) (?:\w+ ){{0,2}}(?:unlock|open|gate|restrict|control|change)\w* "
                             rf"(?:\w+ ){{0,2}}(?:{noun})\b|\b(?:{noun}) (?:\w+ ){{0,2}}"
                             rf"(?:depend\w* on|requir\w*|gated by) (?:\w+ ){{0,2}}(?:{standing})\b", positive):
                    pair = ("reputation-system", content)
                    rule = f"Filter available {content} options by the latest faction tier and recheck on selection."
                    test = f"Cross the required standing threshold. The gated {content} option becomes available once."
            elif pair == ("dialogue", "quest") and re.search(
                    r"\b(?:quest|objective)s? (?:is |has |was )?(?:complete\w*|finish\w*|end\w*)\b"
                    r"|\b(?:complet\w*|finish\w*) (?:a |the |my )?(?:quest|objective)s?\b", positive):
                pair = ("quest", "dialogue")
                rule = "Choose the next conversation branch from the committed quest stage."
                test = "Speak before and after completion. Only the second conversation offers the new reply."
            elif pair == ("music", "rhythm") and _CADENCE.search(positive):
                pair = ("rhythm", "music")
                rule = "Use the attack cadence to schedule a musical layer at the next beat boundary."
                test = "Vary the attack cadence. Hear one transition at the next beat without changing attack timing."
            elif pair == ("weather", "scent") and rain_effect == "independent":
                rule = "Keep trail decay independent of rainfall. Ignore exposure when updating markers."
                test = "Run identical trails in dry weather and heavy rain. Strength and expiry match at every tick."
            elif pair == ("weather", "scent") and rain_effect == "boost":
                rule = "Multiply detectable strength by a bounded exposure factor above one during rain. Keep sample age unchanged."
                test = "Wet one of two identical trails. Its reading rises until the storm ends, then matches the dry one."
            connect(*pair, rule, test)
        for key, part in parts.items():
            if key in {"online", "authoring", "save", "budget", "prediction"}:
                continue
            owner = part["owner"]
            connect("authoring", key, f"Load validated {owner.lower()} settings by stable definition ID.",
                    f"Edit a valid {part['term']} setting. Only instances bound to that definition change.")
            if key not in {"sound", "music", "captions", "access", "beam", "fog", "rhythm"}:
                connect("online", key, f"Run {owner.lower()} on the confirmed tick. Replicate the resulting revision.",
                        f"Duplicate the same command from a peer. Both peers agree on {part['term']} after confirmation.")
                connect(key, "save", f"Checkpoint {part['state']} at a committed boundary.",
                        f"Reload after a {part['term']} change. Compare the restored state against the saved revision.")
            if key in {"beam", "fog", "sound", "waves", "dungeon", "investigation", "scent"}:
                connect(key, "budget", f"Tag {owner.lower()} work with the frame and active element count.",
                        f"Double active {part['term']} elements and compare the slowest frames on the same path.")
        catalog = {self.terms[p["term"]]["id"]: k for k, p in parts.items() if p["term"] in self.terms}
        # Resolve prerequisite direction before undirected associations,
        # independent of the order in which a player named the mechanisms.
        for relation in ("requires", "interacts"):
            for term_id, key in catalog.items():
                for edge in self.nodes.get(term_id, {}).get("links", ()):
                    if edge["type"] != relation or edge["target"] not in catalog:
                        continue
                    target = catalog[edge["target"]]
                    if (key, target) in links or (target, key) in links:
                        continue
                    if relation == "requires":
                        connect(target, key, edge["why"], parts[key]["test"], relation)
                    else:
                        connect(key, target, edge["why"], parts[target]["test"], relation)
        return list(links.values())


def design(query, rows, terms, graph, games):
    return SystemDesigner(rows, terms, graph, games).design(query)


def markdown(result):
    """Render a self-contained implementation handoff without repeating every field."""
    lines = ["# Game system proposal", "", result["query"], "", "Status — " + result["status"]]
    for key, title in (("exclusions", "Keep out"), ("exceptions", "Exceptions"), ("conflicts", "Conflicts"),
                       ("unknowns", "Unmapped wording"), ("questions", "Open questions")):
        if result[key]:
            lines += ["", "## " + title, *("- " + value for value in result[key])]
    if not result["mechanisms"]:
        return "\n".join(lines)
    lines += ["", "## Build order", "Use the player's constraints above when adapting these proposed contracts. "
              "Resolve conflicts before building the affected steps."]
    for phase in result["phases"]:
        lines.append(f"{phase['step']}. " + ", ".join(phase["mechanisms"]))
    lines += ["", "## Architecture"]
    for part in result["mechanisms"]:
        lines.extend(["", f"### {part['term']} [{part['id']}]", part["rule"],
                      "- Owner — " + part["owner"], "- Trigger — " + part["trigger"],
                      "- Reads — " + ", ".join(part["inputs"]), "- Stores — " + part["state"],
                      "- Emits — " + ", ".join(part["outputs"]),
                      "- Alternative — " + part["alternative"] + " " + part["tradeoff"],
                      "- Edge case — " + part["edge_case"]])
        sources = [s["term"] + " (" + (s.get("id") or s.get("path") or s["kind"]) + ")"
                   for s in part["sources"] if s["kind"] != "observation"]
        lines.append("- Related concepts — " + (", ".join(sources) or "No local entry"))
    if result["interactions"]:
        lines += ["", "## Interactions"]
        for link in result["interactions"]:
            lines.append(f"- {link['source']} → {link['target']} via {link['event']} — {link['rule']}")
    lines += ["", "## Acceptance tests", *("- " + test for test in result["tests"])]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", type=gamedev._query, help="Describe what happens, what changes and what must stay the same")
    parser.add_argument("--json", action="store_true", help="Include structured contracts and source references")
    args = parser.parse_args(argv)
    try:
        terms, games = gamedev.load(gamedev.DATA_DIR)
        result = design(args.query, vocabulary.load(), terms, gamedev.load_graph(gamedev.DATA_DIR, terms), games)
    except gamedev.DataError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2) if args.json else markdown(result))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    raise SystemExit(main())
