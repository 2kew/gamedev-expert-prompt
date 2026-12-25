extends Node
## Takes for Godot 4.3 and later. Playable options inside the running game.
##
## Install as an autoload named Takes. In the game:
##   Takes.dial("hitstop_ms", 0.0, 0.0, 250.0)              # name, original, min, max
##   Takes.dial("hit_sound", "tick", ["tick", "thud"])       # or a bool or a Color
##   var ms: float = Takes.value("hitstop_ms")               # read it where it is used
##   Takes.bind("move_speed", player, "speed", 0.0, 20.0)    # or an existing property, also "position:x"
##   Takes.moment(func() -> void: arena.restart())           # optional restart point
##
## The tree is paused while the player types in the panel, so most games need nothing more. A node that reads
## Input while paused, or a pad, starts with: if Takes.busy: return
## Takes.config({"dock": "bl", "keys": {"next": KEY_N, "panel": KEY_M}}) moves the overlay or changes its keys.
##
## It talks to the agent through the .takes folder in the project. The agent's PROTOCOL.md describes the files.
## Release builds and exported games only ever see the originals.

## Something the player can see has changed: round, refused, take, part, blind, sent, read, moment
## or empty (they tried to switch and there is no round).
signal changed(what: StringName)

const AMOUNTS: Array[float] = [0.4, 0.7, 1.0, 1.4, 1.8]
const ORIGINAL := "original"
const YOURS := "yours"
const MIX := "*" # Their own mix in a blind test. No take can have this id.
const NONE := {}
const POLL_SECONDS := 0.25
const HEARTBEAT_MS := 1750 # Checked four times a second, so live.json is never older than 2 seconds.
const START_MS := 3000 # A missing dial is not an error this soon after the game starts,
const IDLE_MS := 20000 # Play time stops this long after the last input.
const SETTLE_MS := 1000 # or this soon after another dial was registered.

# Read these from the overlay. Change them only through the functions below.
var active := false
var loaded := {} ## The round being played. Empty when there is none.
var current := ORIGINAL ## The slot last switched to.
var fresh := false ## A round has landed and nobody has switched yet.
var waiting := false ## A round is here, but the game has not registered all of its dials yet.
var needs_restart := "" ## The id of a round that uses dials from code the running game does not have.
var error := {} ## round and reason of a refused round.
var sent := {} ## The last answer: reply, seq (0 until it is on disk), read, at (Time.get_ticks_msec).
## After a blind pick: picked (a slot or "mix"), name, number, names (the whole list), freed (how many keeps it let go)
## and top (another take played more with names on, or "").
var reveal := {}
## True while the overlay has the keyboard, a pad or the pointer. Check it before reading input that ignores the pause.
var busy: bool:
	get:
		return is_instance_valid(_overlay) and _overlay.busy()

var _overlay: Node
var _config := {}

var _folder := ""
var _session := ""
var _random := RandomNumberGenerator.new() # The game's own random sequence stays untouched.
var _dials := {} # name: {type, original, min, max, choices}
var _broken := {} # name: why it could not be registered
var _values := {} # name: what the game reads
var _links := {} # name: {key: {id, steps, plain, holder, path, key}}. The objects that were bound, and what their paths lead to.
var _targets := {} # name: {key: {id, path, original, moved, wrote, seen, back, due, halted}}. The properties behind the links.
var _arrivals: Array[Dictionary] = [] # {dial, target, looks}. Bound a moment ago, so the game may still set them up.
var _looking := false
var _resting := false # The game is paused for the panel.
var _wakes := 0 # How often to look again after it has resumed
var _moment := Callable()
var _had_moment := false

var _base := {}
var _sets := {} # take id: its values
var _part_of := {} # dial name: part id
var _keep := {} # part id: {from, amount}
var _held := {} # What they had when the round landed, until the first switch. Null where the game's own value was playing.
var _idle := {} # The dials whose base value only repeats the original.
var _had := {} # The bound dials that were moved when the round landed: their values
var _blind := {} # {entries: [{id, name, all, values, chosen}], index, top, out}
var _seconds := {}
var _counted_at := 0
var _input_at := 0
var _away := false

var _round_text := ""
var _pending := {}
var _saved := {} # live.json from before a restart
var _first_id := "" # The round that was already there when the game started
var _outbox: Array[Dictionary] = []
var _started_at := -1
var _dials_at := 0
var _dials_dirty := false
var _live_dirty := true
var _live_at := 0
var _dials_text := ""
var _writing := -1 # The worker task that is saving live.json
var _written := true
var _warned := false
var _fights := {} # The dials whose property the game writes itself. Each is reported once.


# ---------- For the game

## Register a live value. For text, pass the list of choices in place of the minimum.
func dial(dial_name: String, original: Variant, min_or_choices: Variant = null, max_value: Variant = null) -> void:
	if active:
		_register(dial_name, original, min_or_choices, max_value)
	else:
		_values[dial_name] = original


## The value the game should use now, in the type it was registered with.
func value(dial_name: String) -> Variant:
	if not _values.has(dial_name):
		push_error("Takes: no dial is called %s. Register it with Takes.dial first." % dial_name)
		return null
	return _values[dial_name]


## Turn an existing property into a dial. Its value right now is the original.
## Several objects can share one dial. Each goes back to its own original.
func bind(dial_name: String, target: Object, property: String, min_or_choices: Variant = null, max_value: Variant = null) -> void:
	if target == null:
		push_error("Takes: %s has nothing to bind to." % dial_name)
		return
	var steps := property.split(":")
	var link := {"id": target.get_instance_id(), "steps": steps, "plain": steps.size() == 1, "holder": 0, "path": NodePath(), "key": ""}
	var key := _reach(link)
	var found: Variant = null if key.is_empty() else instance_from_id(link["holder"]).get_indexed(link["path"])
	if found == null:
		push_error("Takes: %s has no property %s to bind %s to." % [target, property, dial_name])
		return
	if not active:
		_values[dial_name] = found
		return
	if not _targets.has(dial_name):
		_targets[dial_name] = {}
		_links[dial_name] = {}
	if not _dials.has(dial_name) or not _shared(dial_name, key):
		_settle()
		_follow(dial_name)
		var old: Dictionary = _targets[dial_name].get(key, {})
		# Bound before, so the property may hold a take. If not, the last object that shared it may just have given it back.
		found = old["original"] if old.has("original") else instance_from_id(link["holder"]).get_indexed(link["path"])
		if old.is_empty() or _allows(_dials[dial_name], found):
			_register(dial_name, found, min_or_choices, max_value)
	if not _dials.has(dial_name):
		return
	if _type_of(found) != _dials[dial_name]["type"]:
		push_error("Takes: %s is a %s, but %s on %s is not." % [dial_name, _dials[dial_name]["type"], property, target])
		return
	_links[dial_name]["%d:%s" % [link["id"], property]] = link
	var targets: Dictionary = _targets[dial_name]
	if not targets.has(key):
		targets[key] = _target(link, found)
		_arrivals.append({"dial": dial_name, "target": targets[key], "looks": 2})
		if not _looking:
			_looking = true
			_look.call_deferred()
	_push(dial_name, targets[key])


## Give the player a way back to the same situation, so every take gets a fair try.
func moment(restart: Callable) -> void:
	_moment = restart


## Optional. "dock" is tr, tl, br or bl. "keys" has next, previous, panel and replay as physical KEY_ codes.
## "pad" is the button held with the d-pad. "overlay": false only hides the overlay and frees
## its keys. It does not turn Takes off: the version being played stays. Removing the autoload brings the originals back.
func config(options: Dictionary) -> void:
	_config.merge(options, true)
	if active and is_inside_tree():
		_show_overlay()


func _show_overlay() -> void:
	if _config.get("overlay", true) and _overlay == null:
		_overlay = (load((get_script() as Script).resource_path.get_base_dir().path_join("overlay.gd")) as GDScript).new()
		add_child(_overlay)
	elif not _config.get("overlay", true) and _overlay != null:
		remove_child(_overlay) # Gives back the pause, the mouse and the keyboard now.
		_overlay.queue_free()
		_overlay = null
	if _overlay != null:
		_overlay.configure(_config)


# ---------- For the overlay

## Everything the player can switch to, in order: the takes, the original, then their own mix.
func slots() -> Array[Dictionary]:
	var all: Array[Dictionary] = []
	for t: Dictionary in loaded.get("takes", []):
		all.append({"id": t["id"], "letter": "ABCD"[all.size()], "name": t["name"], "say": _text(t, "say")})
	all.append({"id": ORIGINAL, "letter": "O", "name": "Original", "say": "The game exactly as it was."})
	if not _base.is_empty():
		all.append({"id": YOURS, "letter": "Y", "name": "Yours", "say": "What you had when you last answered."})
	return all


## The slot being played. Before the first switch it can be a mix that is in no slot, which has no letter.
func here() -> Dictionary:
	if not _held.is_empty():
		return {"id": "", "letter": "", "name": "As you left it", "say": "What you were playing when these arrived."}
	return slot(current)


func slot(id: String) -> Dictionary:
	for s in slots():
		if s["id"] == id:
			return s
	return {}


func next() -> void:
	step(1)


func previous() -> void:
	step(-1)


## The first switch of a round goes to its start take, whichever way it was made.
func step(by: int) -> void:
	if not _blind.is_empty():
		blind_go(posmod(int(_blind["index"]) + by, (_blind["entries"] as Array).size()))
		return
	if loaded.is_empty():
		changed.emit(&"empty")
		return
	var ids := _slot_ids()
	if fresh:
		var start := _text(loaded, "start")
		go(ids[0] if start.is_empty() else start)
	else:
		go(ids[posmod(ids.find(current) + by, ids.size())])


func go(id: String) -> bool:
	if loaded.is_empty() or not _blind.is_empty() or not id in _slot_ids():
		return false
	_count()
	current = id
	fresh = false
	reveal = {}
	_held = {}
	_refresh(&"take")
	return true


## How one part stands: from, kept, kept_from, amount, same (no take touches it), can_keep and can_scale.
## On the original a kept part still says where it comes from, but it is set aside until the next switch.
func part(id: String) -> Dictionary:
	var kept := _keep.has(id)
	var same := true
	for changes: Dictionary in _sets.values():
		same = same and not _touches(id, changes)
	var from := _source(id)
	var steady := _blind.is_empty() and _held.is_empty() # Held values belong to no take, so there is nothing to keep.
	var moves := false
	for d: String in _part_dials(id):
		moves = moves or _dials[d]["type"] == "number" and not _same(_raw(d, from), _dials[d]["original"])
	return {
		"from": from, "kept": kept, "kept_from": _keep[id]["from"] if kept else current, "amount": _keep[id]["amount"] if kept else 1.0, "same": same,
		"can_keep": steady and not same, "can_scale": steady and moves and current != ORIGINAL,
	}


func keep(id: String) -> bool:
	if not _part_of.values().has(id) or _keep.has(id) or not part(id)["can_keep"]:
		return false
	return _set_keep(id, current, 1.0)


func release(id: String) -> bool:
	if not _keep.has(id) or not _blind.is_empty():
		return false
	_keep.erase(id)
	reveal = {}
	_refresh(&"part")
	return true


func less(id: String) -> bool:
	return _nudge(id, -1)


func more(id: String) -> bool:
	return _nudge(id, 1)


## Worth offering once there is something to compare: two takes played for two seconds each, or the only one.
func can_blind() -> bool:
	if loaded.is_empty() or not _blind.is_empty():
		return false
	var played := 0
	for id: String in _sets:
		played += 1 if _seconds[id] >= 2000 else 0
	return played >= mini(2, _sets.size())


## Hide the names and shuffle in the original. False when there is nothing to tell apart.
func blind_start() -> bool:
	if loaded.is_empty() or not _blind.is_empty():
		return false
	_count()
	_sync()
	var ids: Array[String] = []
	for id: String in _sets:
		ids.append(id)
	ids.sort_custom(func(a: String, b: String) -> bool:
		return a == current if (a == current) != (b == current) else _seconds[a] > _seconds[b])
	var entries: Array[Dictionary] = []
	var out: Array[Dictionary] = []
	_add_entry(entries, out, ORIGINAL, "Original", _values_on(ORIGINAL))
	if not _held.is_empty() or current == YOURS or current != ORIGINAL and not _keep.is_empty():
		_add_entry(entries, out, MIX, here()["name"] if _keep.is_empty() else "Your mix", _values)
	for id in ids:
		_add_entry(entries, out, id, slot(id)["name"], _values_on(id))
	if entries.size() < 2:
		return false
	for i in range(entries.size() - 1, 0, -1):
		var j := _random.randi_range(0, i)
		var other := entries[i]
		entries[i] = entries[j]
		entries[j] = other
	var top := ""
	for id: String in _seconds:
		if _seconds[id] > 5000 and (top.is_empty() or _seconds[id] > _seconds[top]):
			top = id
	_blind = {"entries": entries, "index": 0, "top": top, "out": out}
	fresh = false
	reveal = {}
	_refresh(&"blind")
	return true


## number (from 1), count and out (left out: name, and twin when it equals another) while the test runs, otherwise empty.
func blind_state() -> Dictionary:
	if _blind.is_empty():
		return {}
	return {"number": int(_blind["index"]) + 1, "count": (_blind["entries"] as Array).size(), "out": _blind["out"]}


func blind_go(index: int) -> bool:
	if _blind.is_empty() or index < 0 or index >= (_blind["entries"] as Array).size():
		return false
	_count()
	_blind["index"] = index
	_refresh(&"blind")
	return true


## Reveal the one being played and stay on it. Sending an answer is a separate step.
func blind_pick() -> bool:
	if _blind.is_empty():
		return false
	_count()
	var picked := _blind_id()
	var names: Array[String] = []
	for e: Dictionary in _blind["entries"]:
		names.append(e["name"])
	reveal = {
		"picked": picked, "name": names[_blind["index"]], "number": int(_blind["index"]) + 1, "names": names,
		"freed": 0 if picked == MIX else _keep.size(), "top": "" if _blind["top"] == picked else _blind["top"],
	}
	_blind = {}
	if picked != MIX:
		current = picked
		_keep = {}
		_held = {}
	_refresh(&"blind")
	return true


## Back to what they had before the test.
func blind_stop() -> bool:
	if _blind.is_empty():
		return false
	_count()
	_blind = {}
	_refresh(&"blind")
	return true


## An answer could not be written to disk yet.
func undelivered() -> bool:
	return not _outbox.is_empty()


func has_moment() -> bool:
	return _moment.is_valid()


func replay() -> bool:
	if not active or not has_moment():
		return false
	_sync()
	for d: String in _targets:
		for target: Dictionary in _targets[d].values():
			target["halted"] = _stopped(target)
			if target["moved"] and not target["halted"]:
				target["seen"] = _read(target)
	_moment.call()
	# The game may have reset the bound properties, or be about to at the end of this frame.
	_write_again()
	_write_again.call_deferred()
	return true


## Does the round that waits for a restart have a base, so they come back to their own mix?
func pending_base() -> bool:
	return _pending.get("base") is Dictionary and not (_pending["base"] as Dictionary).is_empty()


## Send "use", "more" or "none" to the agent. Without a round only "more" with a note makes sense.
## There is nothing to build while the original shows, so "use" becomes "none" there. sent has the action that went out.
func answer(action: String, note: String = "") -> bool:
	var words := _one_line(note).left(500)
	if not active or not _blind.is_empty() or not action in ["use", "more", "none"]:
		return false
	if loaded.is_empty() and (action != "more" or words.is_empty()):
		return false
	_count()
	_sync()
	var unseen := not reveal.is_empty()
	if action == "use" and current == ORIGINAL and _held.is_empty():
		action = "none"
	var none := action == "none"
	var mix := _mix()
	if none:
		# Nothing is kept in the answer. The game still remembers the keeps in case they change their mind.
		current = ORIGINAL
		fresh = false
		_held = {}
		_apply()
		for id: String in mix:
			mix[id] = ORIGINAL
	var aside := current == ORIGINAL and _held.is_empty()
	var felt := {}
	var originals := {}
	for d: String in _part_of.keys() + _base.keys():
		# The game may have changed a property that no take was moving, so what it used beats what the mix says.
		felt[d] = _plain(_dials[d]["original"] if none else _mixed(d) if aside else _in_use(d))
		originals[d] = _plain(_dials[d]["original"])
	var seconds := {}
	for id: String in _seconds:
		seconds[id] = roundi(_seconds[id] / 1000.0)
	var reply := {
		"version": 1, "seq": 0, "session": _session, "at": _now(), "round": loaded.get("id"), "action": action,
		"mix": mix, "kept": [] if none else _kept(), "amount": {} if none else _amounts(), "values": felt, "originals": originals,
		"note": words, "seconds": seconds, "blind": unseen,
	}
	sent = {"reply": reply, "seq": 0, "read": false, "at": Time.get_ticks_msec()}
	_outbox.append(reply)
	_deliver()
	changed.emit(&"sent")
	return true


# ---------- Dials

func _register(dial_name: String, original: Variant, low: Variant, high: Variant) -> void:
	var spec := {"type": _type_of(original), "original": original}
	var why := _fill(spec, dial_name, low, high)
	if not why.is_empty() and _dials.has(dial_name):
		push_error("Takes: %s stays as it was first registered. %s" % [dial_name, why])
		return # A round may be using it.
	if not why.is_empty():
		push_error("Takes: %s cannot be a dial. %s" % [dial_name, why])
		_broken[dial_name] = why
		_values[dial_name] = original # The game still runs as it did.
	elif _dials.get(dial_name) == spec:
		return
	else:
		_broken.erase(dial_name)
		_dials[dial_name] = spec # The latest wins, so a new level can bring its own original.
		if _held.get(dial_name) != null:
			_held[dial_name] = _own(spec, _held[dial_name])
		if not _values.has(dial_name):
			_values[dial_name] = original
		_put(dial_name, _value_now(dial_name))
	_dials_at = Time.get_ticks_msec()
	_dials_dirty = true


func _fill(spec: Dictionary, dial_name: String, low: Variant, high: Variant) -> String:
	if not _fits(dial_name, "^[A-Za-z_][A-Za-z0-9_.]{0,63}$"):
		return "The name needs letters, digits, _ and . only, starting with a letter or _, at most 64."
	match spec["type"]:
		"number":
			for limit: Array in [["min", low], ["max", high]]:
				if limit[1] == null:
					continue
				if not _is_number(limit[1]):
					return "Its %s is not a number." % limit[0]
				spec[limit[0]] = limit[1]
			if not _is_number(spec["original"]) or not _inside(spec, spec["original"]):
				return "Its original %s is not %s." % [_show(spec["original"]), _range(spec)]
		"choice":
			if not (low is Array or low is PackedStringArray):
				return "Text needs a list of choices."
			var choices: Array[String] = []
			for c: Variant in low:
				choices.append(str(c))
			if not str(spec["original"]) in choices:
				return "Its original %s is not one of its choices." % _show(spec["original"])
			spec["choices"] = choices
		"":
			return "It has to be a number, a bool, a Color or text with choices. For a vector, bind one axis such as offset:x."
	return ""


func _type_of(v: Variant) -> String:
	match typeof(v):
		TYPE_INT, TYPE_FLOAT: return "number"
		TYPE_BOOL: return "boolean"
		TYPE_COLOR: return "color"
		TYPE_STRING, TYPE_STRING_NAME: return "choice"
	return ""


## Does anything other than this one still use the dial?
func _shared(dial_name: String, key: String) -> bool:
	var targets: Dictionary = _targets[dial_name]
	for other: String in targets.keys():
		if not is_instance_id_valid(targets[other]["id"]):
			targets.erase(other)
		elif other != key:
			return true
	return false


## Follow a path from the bound object into the objects behind it. Returns a key for the property it ends at, or "" when
## something on the way is gone. Two nodes that share a resource get the same key, so it counts as one target.
func _reach(link: Dictionary) -> String:
	var holder := instance_from_id(link["id"])
	var steps: PackedStringArray = link["steps"]
	var at := 0
	while at < steps.size() - 1:
		var inner: Variant = holder.get(steps[at])
		if typeof(inner) != TYPE_OBJECT:
			break
		if not is_instance_valid(inner):
			return ""
		holder = inner
		at += 1
	if holder.get_instance_id() != link["holder"]:
		link["holder"] = holder.get_instance_id()
		link["path"] = NodePath(":".join(steps.slice(at)))
		link["key"] = "%d:%s" % [link["holder"], link["path"]]
	return link["key"]


func _target(link: Dictionary, original: Variant) -> Dictionary:
	return {"id": link["holder"], "path": link["path"], "original": original, "moved": false, "wrote": original, "seen": original, "back": original, "due": false, "halted": false}


func _put(dial_name: String, v: Variant) -> void:
	_values[dial_name] = v
	var targets: Dictionary = _targets.get(dial_name, {})
	for key: String in targets.keys():
		if is_instance_id_valid(targets[key]["id"]):
			_push(dial_name, targets[key])
		else:
			targets.erase(key)


## Nothing is written to a property that was never moved, so with everything original the game is untouched.
## Several objects can have different originals. A take that names the dial reaches all of them.
func _push(dial_name: String, target: Dictionary, again: bool = false) -> void:
	var v: Variant = _values[dial_name]
	var moved := (_chosen(dial_name) or not _same(v, _dials[dial_name]["original"])) and not _same(v, target["original"])
	if not moved:
		if not target["moved"]:
			return
		v = target["original"]
	elif target["original"] is int:
		v = roundi(v)
	if again or not moved or not target["moved"] or typeof(target["wrote"]) != typeof(v) or target["wrote"] != v:
		target["wrote"] = v
		target["back"] = v
		if _resting:
			target["due"] = true
		if not _stopped(target):
			_write(target, v)
	target["moved"] = moved


func _read(target: Dictionary) -> Variant:
	return instance_from_id(target["id"]).get_indexed(target["path"])


func _write(target: Dictionary, v: Variant) -> void:
	instance_from_id(target["id"]).set_indexed(target["path"], v)
	target["seen"] = _read(target) # A setter may have made something else of it.


## Has the game changed it since it was last written?
func _touched(target: Dictionary) -> bool:
	var now: Variant = _read(target)
	return typeof(now) != typeof(target["seen"]) or now != target["seen"]


## Many games pause by saving a value such as Engine.time_scale and setting it to 0. Writing it now would start the game
## behind the panel. It gets its value once the game has resumed.
func _stopped(target: Dictionary) -> bool:
	return _resting and _touched(target)


## The overlay pauses the game for the panel, and lets it go on.
func rest(on: bool) -> void:
	if on:
		_sync()
	for d: String in _targets:
		for target: Dictionary in _targets[d].values():
			if not on:
				target["due"] = target["due"] or target["moved"]
			elif is_instance_id_valid(target["id"]):
				target["seen"] = _read(target)
				target["back"] = target["seen"]
				target["due"] = false
	_resting = on
	_wakes = 0 if on else 3
	if not on:
		_wake()


## The game has put back what it saved, or does so when it next looks at Takes.busy. What was there before
## goes on top, or what they have switched to since.
func _wake() -> void:
	if _resting:
		return
	_wakes -= 1
	for d: String in _targets:
		for target: Dictionary in _targets[d].values():
			if target["due"] and is_instance_id_valid(target["id"]) and (_touched(target) or _wakes == 2 and not _same(target["seen"], target["back"])):
				_write(target, target["back"])
			target["due"] = target["due"] and _wakes > 0
	if _wakes > 0 and is_inside_tree() and not get_tree().process_frame.is_connected(_wake):
		get_tree().process_frame.connect(_wake, CONNECT_ONE_SHOT)


## What the game is really using. It can write a property itself while a take is moving it. The first object speaks for
## the dial. Behind the panel a pause hook may have put its own value there, so then it is what will come back.
func _in_use(dial_name: String) -> Variant:
	var wanted: Variant = _values[dial_name]
	for target: Dictionary in _targets.get(dial_name, {}).values():
		var paused: bool = (_resting or target["due"]) and _touched(target)
		var now: Variant = target["back"] if paused else _read(target)
		var usable: bool = _type_of(now) == _dials[dial_name]["type"] and _finite(now)
		return now if usable and not _same(now, wanted) else wanted
	return wanted


## Does what is playing set this dial, rather than leave it alone? The value cannot tell when it equals the original.
func _chosen(dial_name: String) -> bool:
	if not _blind.is_empty():
		return _blind["entries"][_blind["index"]]["chosen"].has(dial_name)
	if current == ORIGINAL and _held.is_empty():
		return false
	var id: String = _part_of.get(dial_name, "")
	if _keep.has(id):
		return _chosen_by(dial_name, _keep[id]["from"])
	return _had.has(dial_name) if _held.has(dial_name) else _chosen_by(dial_name, current)


## The base names every dial of the last answer, so there it only counts when the dial was being moved.
func _chosen_by(dial_name: String, id: String) -> bool:
	if id == ORIGINAL:
		return false
	return _sets.get(id, {}).has(dial_name) or _base.has(dial_name) and _had.has(dial_name) and _same(_had[dial_name], _raw(dial_name, YOURS))


func _split(dial_name: String) -> bool:
	var all: Array = _targets.get(dial_name, {}).values()
	return all.any(func(target: Dictionary) -> bool: return not _same(target["original"], all[0]["original"]))


func _sync() -> void:
	_settle()
	for d: String in _targets:
		if _dials.has(d):
			_follow(d)


## A spawner sets the values of a new object just after _ready has bound it. Those are its originals, and it plays the take.
func _settle() -> void:
	var late := {}
	for one in _arrivals:
		var target: Dictionary = one["target"]
		if is_instance_id_valid(target["id"]) and _touched(target) and not _resting:
			_give_back(target)
			late[one["dial"]] = true
	for d: String in late:
		_follow(d)
		_put(d, _value_now(d))


func _look() -> void:
	_looking = false
	_settle()
	for one in _arrivals:
		one["looks"] -= 1
	_arrivals = _arrivals.filter(func(one: Dictionary) -> bool: return one["looks"] > 0)
	if not _arrivals.is_empty() and is_inside_tree():
		_looking = true
		get_tree().process_frame.connect(_look, CONNECT_ONE_SHOT)


## What the game does to a property while no take moves it is the original. Going back must not undo a power-up. The game
## may also free an object or put another one in its place, as when a weapon is swapped.
func _follow(dial_name: String) -> void:
	var links: Dictionary = _links[dial_name]
	var before: Dictionary = _targets[dial_name]
	var now := {}
	var speaker := {} # With several objects the first one still there speaks for the dial.
	var arrived := false
	for bound: String in links.keys():
		var link: Dictionary = links[bound]
		if not is_instance_id_valid(link["id"]):
			links.erase(bound)
			continue
		var key: String = link["key"] if link["plain"] else _reach(link)
		if key.is_empty() or now.has(key):
			continue
		var found: Variant = instance_from_id(link["holder"]).get_indexed(link["path"])
		var target: Dictionary = before.get(key, NONE)
		if target.is_empty():
			if _type_of(found) != _dials[dial_name]["type"] or not _finite(found):
				continue
			target = _target(link, found)
			arrived = true
		elif not target["moved"] and not _resting and not target["due"] and (typeof(found) != typeof(target["original"]) or found != target["original"]):
			_adopt(target, found)
		elif target["moved"] and not _resting and not target["due"] and (typeof(found) != typeof(target["seen"]) or found != target["seen"]):
			_overwritten(dial_name, target, found)
		now[key] = target
		if speaker.is_empty():
			speaker = target
	for key: String in before:
		if not now.has(key) and before[key]["moved"]:
			_put_away(before[key])
	_targets[dial_name] = now
	if speaker.is_empty():
		return
	var spec: Dictionary = _dials[dial_name]
	var spoke: bool = typeof(spec["original"]) != typeof(speaker["original"]) or spec["original"] != speaker["original"]
	if spoke:
		spec["original"] = speaker["original"] # Also outside min and max. The game really uses it.
		_dials_dirty = true
	if arrived or spoke and speaker["moved"]:
		_put(dial_name, _value_now(dial_name))
	elif spoke:
		_values[dial_name] = spec["original"]


## The game writes a property while a take is on it. A reset to the original gets the take again. Anything else is left
## alone, since writing it back would only fight with the game.
func _overwritten(dial_name: String, target: Dictionary, found: Variant) -> void:
	if not _fights.has(dial_name):
		_fights[dial_name] = true
		push_warning("Takes: the game writes the property behind %s while a version is playing. Make it a dial the game reads instead: Takes.dial(\"%s\", ...) and Takes.value(\"%s\")." % [dial_name, dial_name, dial_name])
	if _same(found, target["original"]):
		_write(target, target["wrote"])


## What the property holds now is the game's own.
func _adopt(target: Dictionary, now: Variant) -> void:
	if target["original"] is float and now is int:
		now = float(now)
	if _type_of(now) == _type_of(target["original"]) and _finite(now):
		target["original"] = now


## The game has set this itself, so what it holds is the original and not a take.
func _give_back(target: Dictionary) -> void:
	target["seen"] = _read(target)
	_adopt(target, target["seen"])
	target["moved"] = false


## Nothing leads to this object any more. Unless the game has changed it since, it gets its own value back.
func _put_away(target: Dictionary) -> void:
	if is_instance_id_valid(target["id"]) and not _touched(target):
		_write(target, target["original"])
	target["moved"] = false


func _finite(v: Variant) -> bool:
	return not v is float or is_finite(v)


func _allows(spec: Dictionary, now: Variant) -> bool:
	match spec["type"]:
		"number": return _is_number(now) and _inside(spec, now)
		"choice": return str(now) in spec["choices"]
	return true


## After the restart point. A property that it changed has a new original, and the version being played goes back on top.
func _write_again() -> void:
	for d: String in _targets:
		for target: Dictionary in _targets[d].values():
			if target["moved"] and is_instance_id_valid(target["id"]) and not target["halted"] and _touched(target):
				_give_back(target)
	_apply()


## Without Takes the game is what it was.
func _let_go() -> void:
	# While the whole game closes, its objects have left the tree already and their setters may need it.
	if get_parent().get_children().any(func(n: Node) -> bool: return not n.is_inside_tree()):
		return
	current = ORIGINAL
	_held = {}
	_blind = {}
	_apply()


# ---------- Working out values

func _raw(dial_name: String, id: String) -> Variant:
	var spec: Dictionary = _dials[dial_name]
	if id == ORIGINAL:
		return spec["original"]
	var changes: Dictionary = _sets.get(id, {})
	if not changes.has(dial_name) and _idle.has(dial_name):
		return spec["original"]
	var v: Variant = _typed(spec, changes.get(dial_name, _base.get(dial_name)))
	return spec["original"] if v == null or _same(v, spec["original"]) else v


## A value from a file in the type the game uses, or null when it does not fit.
func _typed(spec: Dictionary, from: Variant) -> Variant:
	var v: Variant = _plain(from)
	if v == null or not _problem(spec, v).is_empty():
		return null
	match spec["type"]:
		"number":
			v = _number(spec, from)
		"color":
			var color := Color.html(v)
			color.a = (spec["original"] as Color).a
			v = color
		"choice":
			if spec["original"] is StringName:
				v = StringName(v)
	return v


## A value this file wrote earlier, or null when it was the game's own. #rrggbb cannot hold every color, so one that reads
## like the original is the original. A value the dial would refuse can only have come from the game.
func _own(spec: Dictionary, from: Variant) -> Variant:
	var v: Variant = _typed(spec, from)
	return null if v == null or _same(v, spec["original"]) or v is Color and _plain(v) == _plain(spec["original"]) else v


func _number(spec: Dictionary, v: float) -> Variant:
	if spec["original"] is int:
		return roundi(v)
	return v


func _scaled(dial_name: String, id: String, amount: float) -> Variant:
	var spec: Dictionary = _dials[dial_name]
	var v: Variant = _raw(dial_name, id)
	if spec["type"] != "number" or amount == 1.0:
		return v
	var from: float = spec["original"]
	return _number(spec, clampf(from + (float(v) - from) * amount, spec.get("min", -INF), spec.get("max", INF)))


func _value_now(dial_name: String) -> Variant:
	if not _blind.is_empty():
		return _blind["entries"][_blind["index"]]["values"].get(dial_name, _dials[dial_name]["original"])
	# The original is always the untouched game. Kept parts are set aside and return on the next switch.
	if current == ORIGINAL and _held.is_empty():
		return _dials[dial_name]["original"]
	return _mixed(dial_name)


## What an answer carries: the same as what they feel, plus the kept parts that the original sets aside.
func _mixed(dial_name: String) -> Variant:
	var id: String = _part_of.get(dial_name, "")
	if _keep.has(id):
		return _scaled(dial_name, _keep[id]["from"], _keep[id]["amount"])
	if _held.has(dial_name):
		return _dials[dial_name]["original"] if _held[dial_name] == null else _held[dial_name]
	return _raw(dial_name, current)


func _values_on(id: String) -> Dictionary:
	var out := {}
	for d: String in _dials:
		out[d] = _raw(d, id)
	return out


func _apply() -> void:
	_sync()
	for d: String in _dials:
		_put(d, _value_now(d))
	_live_dirty = true


func _refresh(what: StringName) -> void:
	_apply()
	changed.emit(what)


func _same(a: Variant, b: Variant) -> bool:
	if _is_number(a) and _is_number(b):
		# is_equal_approx would swallow a take that sets 200001 where the game had 200000.
		return a == b if a is int and b is int else absf(a - b) <= 1e-7 * maxf(absf(a), absf(b))
	if a is Color and b is Color:
		return (a as Color).is_equal_approx(b)
	return typeof(a) == typeof(b) and a == b


# ---------- Parts

func _slot_ids() -> Array[String]:
	var ids: Array[String] = []
	for s in slots():
		ids.append(s["id"])
	return ids


func _part_dials(id: String) -> Array:
	return _part_of.keys().filter(func(d: String) -> bool: return _part_of[d] == id)


func _touches(id: String, changes: Dictionary) -> bool:
	return _part_dials(id).any(func(d: String) -> bool: return changes.has(d))


func _matches(id: String, from: String) -> bool:
	return _part_dials(id).all(func(d: String) -> bool: return _same(_value_now(d), _raw(d, from)))


## Where a part really comes from. A take that leaves a part alone does not own it.
func _source(id: String) -> String:
	var from: String = _keep[id]["from"] if _keep.has(id) else current
	if not _keep.has(id) and not _held.is_empty() and _blind.is_empty():
		for plain: String in [ORIGINAL, YOURS]:
			if _matches(id, plain):
				from = plain
	if _sets.has(from) and not _touches(id, _sets[from]):
		return ORIGINAL if _base.is_empty() else YOURS
	return ORIGINAL if from == YOURS and _base.is_empty() else from


func _set_keep(id: String, from: String, amount: float) -> bool:
	_keep[id] = {"from": from, "amount": amount}
	reveal = {}
	_refresh(&"part")
	return true


func _nudge(id: String, by: int) -> bool:
	if not _part_of.values().has(id):
		return false
	var state := part(id)
	if not state["can_scale"]:
		return false
	return _set_keep(id, state["kept_from"], AMOUNTS[clampi(AMOUNTS.find(state["amount"]) + by, 0, AMOUNTS.size() - 1)])


func _part_ids() -> Array[String]:
	var ids: Array[String] = []
	for p: Dictionary in loaded.get("parts", []):
		ids.append(p["id"])
	return ids


func _mix() -> Dictionary:
	var out := {}
	for id in _part_ids():
		out[id] = _source(id)
	return out


func _kept() -> Array[String]:
	var ids: Array[String] = []
	for id in _part_ids():
		if _keep.has(id):
			ids.append(id)
	return ids


func _amounts() -> Dictionary:
	var out := {}
	for id in _kept():
		if _keep[id]["amount"] != 1.0:
			out[id] = _keep[id]["amount"]
	return out


## Four is the most anybody can compare, and two that feel the same would only confuse.
func _add_entry(entries: Array[Dictionary], out: Array[Dictionary], id: String, title: String, all: Dictionary) -> void:
	var chosen := {}
	for d: String in _dials:
		if _chosen(d) if id == MIX else _chosen_by(d, id):
			chosen[d] = true
	for e in entries:
		if _dials.keys().all(func(d: String) -> bool: return _same(e["all"][d], all[d]) and (e["chosen"].has(d) == chosen.has(d) or not _split(d))):
			out.append({"name": title, "twin": e["name"]})
			return
	if entries.size() < 4:
		var values := {} # Only what it moves. The rest belongs to the game, which goes on changing it.
		for d: String in all:
			if chosen.has(d) or not _same(all[d], _dials[d]["original"]):
				values[d] = all[d]
		entries.append({"id": id, "name": title, "all": all.duplicate(), "values": values, "chosen": chosen})
	else:
		out.append({"name": title, "twin": ""})


func _blind_id() -> String:
	return _blind["entries"][_blind["index"]]["id"]


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT or what == NOTIFICATION_APPLICATION_FOCUS_IN:
		_count()
		_away = what == NOTIFICATION_APPLICATION_FOCUS_OUT


func _on_window_input(event: InputEvent) -> void:
	if not event is InputEventJoypadMotion: # A worn stick reports all the time. A held one is read in _playing.
		_input_at = Time.get_ticks_msec()


## Not when they are in another window, in the panel or gone. Playing on beside an open panel counts.
func _playing(now: int) -> bool:
	if get_tree().paused or _away or _overlay != null and _overlay.has_keyboard():
		return false
	var held := Input.is_anything_pressed()
	for pad in Input.get_connected_joypads():
		for axis: JoyAxis in [JOY_AXIS_LEFT_X, JOY_AXIS_LEFT_Y, JOY_AXIS_RIGHT_X, JOY_AXIS_RIGHT_Y]:
			held = held or absf(Input.get_joy_axis(pad, axis)) > 0.3
	if held:
		_input_at = now
	return now - _input_at <= IDLE_MS


## Play time goes to the take last switched to.
func _count() -> void:
	var now := Time.get_ticks_msec()
	var passed := mini(now - _counted_at, 1000)
	_counted_at = now
	if loaded.is_empty() or not is_inside_tree() or not _playing(now):
		return
	var own := _blind.is_empty() or _blind_id() == MIX
	if own and not _held.is_empty():
		return # What they had when the round landed is none of its takes.
	var id := current if own else _blind_id()
	_seconds[id] = int(_seconds.get(id, 0)) + passed


# ---------- Rounds

## Late dials: a round that only lacks dials waits without an error during the first 3 seconds and for 1 second after
## the last registration. After that it is reported as refused, but it stays pending and loads once the dials exist.
func _consider() -> void:
	if _pending.is_empty():
		return
	var missing: Array[String] = []
	var why := _check(_pending, missing)
	var now := Time.get_ticks_msec()
	waiting = false
	if why.is_empty() and missing.is_empty():
		_load()
		return
	var id := _text(_pending, "id")
	# A game that started with the round has all the code there is, so there the ordinary rules apply.
	if why.is_empty() and _pending.get("restart") == true and id != _first_id:
		if needs_restart != id:
			needs_restart = id
			error = {}
			sent = {} # This is what came of it.
			_live_dirty = true
			changed.emit(&"restart")
		return
	needs_restart = ""
	if why.is_empty() and (now - _started_at < START_MS or now - _dials_at < SETTLE_MS):
		waiting = true
		if error.get("round", id) != id:
			error = {}
			_live_dirty = true
		return
	if why.is_empty():
		why = "The game has not registered %s yet. The round loads as soon as it does." % ", ".join(missing)
	if error.get("round") != id or error.get("reason") != why:
		error = {"round": id, "reason": why}
		_live_dirty = true
		changed.emit(&"refused")


func _check(r: Dictionary, missing: Array[String]) -> String:
	if not _is_number(r.get("version")) or r["version"] != 1:
		return "This runtime reads version 1 of the round format."
	if not _is_id(r.get("id")):
		return "The round has no usable id."
	if r.get("restart") != null and not r["restart"] is bool:
		return "\"restart\" must be true or false."
	for key: String in ["ask", "from", "start"]:
		if not _optional_text(r, key):
			return "\"%s\" must be text." % key
	var why := _check_list(r.get("parts"), 6, "part", ["term", "notice"])
	if why.is_empty():
		why = _check_list(r.get("takes"), 4, "take", ["say"])
	if not why.is_empty():
		return why
	var owned := {}
	for p: Dictionary in r["parts"]:
		if not p.get("dials") is Array or (p["dials"] as Array).is_empty():
			return "%s lists no dials." % p["name"]
		for d: Variant in p["dials"]:
			if not d is String:
				return "%s lists a dial that is not a name." % p["name"]
			if owned.has(d):
				return "%s and %s both use %s. A dial belongs to one part." % [owned[d], p["name"], d]
			owned[d] = p["name"]
			why = _find(d, missing)
			if not why.is_empty():
				return why
	var ids: Array[String] = []
	for t: Dictionary in r["takes"]:
		ids.append(t["id"])
		if not t.get("set") is Dictionary or (t["set"] as Dictionary).is_empty():
			return "%s sets nothing." % t["name"]
		for d: String in t["set"]:
			if not owned.has(d):
				return "%s sets %s, which belongs to no part." % [t["name"], d]
			why = _problem(_dials.get(d, {}), t["set"][d])
			if not why.is_empty():
				return "%s sets %s to %s. %s" % [t["name"], d, _show(t["set"][d]), why]
	var base: Variant = r.get("base")
	if base != null and not base is Dictionary:
		return "\"base\" must map dials to values."
	if base != null:
		for d: String in base:
			why = _find(d, missing)
			if why.is_empty():
				why = _problem(_dials.get(d, {}), base[d])
			if not why.is_empty():
				return "The base sets %s to %s. %s" % [d, _show(base[d]), why]
	var start := _text(r, "start")
	if not start.is_empty() and not start in ids:
		return "It starts on %s, which is not one of its takes." % start
	return ""


func _check_list(list: Variant, most: int, kind: String, texts: Array[String]) -> String:
	if not list is Array or (list as Array).is_empty() or (list as Array).size() > most:
		return "A round needs 1 to %d %ss." % [most, kind]
	var ids := {}
	var names := {}
	for item: Variant in list:
		if not item is Dictionary or not _is_id(item.get("id")):
			return "A %s has no usable id." % kind
		if item["id"] in [ORIGINAL, YOURS]:
			return "A %s uses the reserved id %s." % [kind, item["id"]]
		if not item.get("name") is String or (item["name"] as String).strip_edges().is_empty() or (item["name"] as String).length() > 24:
			return "The %s %s needs a name of 1 to 24 characters." % [kind, item["id"]]
		var plain := (item["name"] as String).strip_edges().to_lower()
		if ids.has(item["id"]) or names.has(plain):
			return "Two %ss are called %s." % [kind, item["name"]]
		ids[item["id"]] = true
		names[plain] = true
		for key in texts:
			if not _optional_text(item, key):
				return "\"%s\" of %s must be text." % [key, item["name"]]
	return ""


func _find(dial_name: String, missing: Array[String]) -> String:
	if _broken.has(dial_name):
		return "The game could not register %s. %s" % [dial_name, _broken[dial_name]]
	if not _dials.has(dial_name) and not dial_name in missing:
		missing.append(dial_name)
	return ""


## Why this value does not fit the dial, or "". A dial that is not registered yet has no opinion.
func _problem(spec: Dictionary, v: Variant) -> String:
	match spec.get("type"):
		"number":
			if not _is_number(v):
				return "The game needs a number."
			if not _inside(spec, v):
				return "The game allows %s." % _range(spec)
		"boolean":
			if not v is bool:
				return "The game allows true or false."
		"choice":
			if not v is String or not v in spec["choices"]:
				return "The game allows %s." % ", ".join(spec["choices"] as Array[String])
		"color":
			if not v is String or not _fits(v, "^#[0-9A-Fa-f]{6}$"):
				return "The game allows a color such as #ff8800."
	return ""


func _load() -> void:
	_count()
	_sync()
	var before := _values.duplicate()
	_had = {}
	for d: String in _targets:
		if _targets[d].values().any(func(target: Dictionary) -> bool: return target["moved"]):
			_had[d] = before[d]
	loaded = _pending
	_pending = {}
	_base = loaded["base"] if loaded.get("base") is Dictionary else {}
	_sets = {}
	_seconds = {}
	_part_of = {}
	for t: Dictionary in loaded["takes"]:
		_sets[t["id"]] = t["set"]
	for id in _slot_ids():
		_seconds[id] = 0
	for p: Dictionary in loaded["parts"]:
		for d: String in p["dials"]:
			_part_of[d] = p["id"]
	_keep = {}
	_held = {}
	_idle = {}
	for d: String in _base:
		var spec: Dictionary = _dials[d]
		var moved: bool = _had.has(d) or not _same(before[d], spec["original"])
		if _own(spec, _base[d]) == null and not (moved and _same(before[d], _typed(spec, _base[d]))):
			_idle[d] = true
	_blind = {}
	reveal = {}
	needs_restart = ""
	error = {}
	sent = {}
	if _saved.get("round") == loaded["id"] and _saved.get("take") in _slot_ids():
		_restore()
	elif loaded["id"] == _first_id and not _base.is_empty():
		current = YOURS # Restarted for this round. The base is what they had before.
		fresh = true
	else:
		_land(before)
		fresh = true
	_saved = {}
	_refresh(&"round")


## A new round must not change the feel. Stay on the slot that equals what they have now, or hold exactly that.
func _land(before: Dictionary) -> void:
	var options: Array[String] = [ORIGINAL]
	if not _base.is_empty():
		options.push_front(YOURS)
	current = options[0]
	var stays := func(d: String, id: String) -> bool:
		# With several objects a take can equal the first original and still move the others.
		return _same(before[d], _raw(d, id)) and (not _had.has(d) or not _split(d) or _chosen_by(d, id))
	for id in options:
		if _dials.keys().all(stays.bind(id)):
			current = id
			return
	for d: String in _dials:
		if not stays.call(d, current):
			_held[d] = before[d] if _had.has(d) or not _same(before[d], _dials[d]["original"]) else null


func _restore() -> void:
	current = _saved["take"]
	var mix: Variant = _saved.get("mix")
	var kept: Variant = _saved.get("kept")
	var amounts: Variant = _saved.get("amount")
	if mix is Dictionary and kept is Array:
		for id: Variant in kept:
			if not id in _part_ids() or not mix.get(id) in _slot_ids():
				continue
			var wanted: Variant = amounts.get(id, 1.0) if amounts is Dictionary else 1.0
			var amount := 1.0
			for a in AMOUNTS:
				if _is_number(wanted) and is_equal_approx(a, wanted):
					amount = a
			_keep[id] = {"from": mix[id], "amount": amount}
	var held: Variant = _saved.get("held")
	if held is Dictionary:
		for d: String in held:
			# A dial that comes later is converted when it registers.
			_held[d] = _own(_dials[d], held[d]) if _dials.has(d) else held[d]
	# Nobody has tried this round yet if they are still where it landed.
	fresh = _keep.is_empty() and not _sets.has(current)


# ---------- Files

func _init() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_folder = _find_folder(OS.is_debug_build(), OS.get_environment("TAKES_GAME"), ProjectSettings.globalize_path("res://"))
	active = not _folder.is_empty()
	_random.randomize()
	for i in 6:
		_session += "abcdefghjkmnpqrstuvwxyz23456789"[_random.randi_range(0, 30)]


## The .takes folder, or "" to stay off. TAKES_GAME names the project folder for a debug export.
func _find_folder(debug: bool, chosen: String, project: String) -> String:
	if not debug:
		return ""
	if not chosen.is_empty():
		return chosen.path_join(".takes") if DirAccess.dir_exists_absolute(chosen) else ""
	return project.path_join(".takes") if not project.is_empty() and FileAccess.file_exists(project.path_join("project.godot")) else ""


func _ready() -> void:
	if not active:
		return
	_saved = _read_json("live.json")
	if _saved.get("round") == null and _saved.get("resume") is Dictionary:
		_saved = _saved["resume"]
	get_tree().root.window_input.connect(_on_window_input)
	_show_overlay()
	_poll.call_deferred()


func _exit_tree() -> void:
	if not active:
		return
	get_tree().root.window_input.disconnect(_on_window_input)
	if _writing >= 0:
		WorkerThreadPool.wait_for_task_completion(_writing)
	if _dials_dirty:
		_dials_text = ""
	_write_live(_live_text(0))
	_let_go()
	for i in 20:
		_deliver()
		if _outbox.is_empty():
			return
		OS.delay_msec(10)


## Runs on real time, also while the tree is paused or Engine.time_scale is 0.
func _poll() -> void:
	if not is_inside_tree():
		return
	get_tree().create_timer(POLL_SECONDS, true, false, true).timeout.connect(_poll)
	var now := Time.get_ticks_msec()
	var first := _started_at < 0
	if first:
		_started_at = now # Loading the first scene can take longer than the grace period.
	_count()
	if has_moment() != _had_moment:
		_had_moment = has_moment()
		_live_dirty = true
		changed.emit(&"moment")
	_sync()
	var is_new := _read_round()
	if first and is_new:
		_first_id = _text(_pending, "id")
	if is_new or waiting or _dials_dirty:
		if _dials_dirty:
			_dials_text = ""
			_live_dirty = true
		_dials_dirty = false
		_consider()
	_deliver()
	_read_cursor()
	if _writing >= 0 and WorkerThreadPool.is_task_completed(_writing):
		WorkerThreadPool.wait_for_task_completion(_writing)
		_writing = -1
		_live_dirty = _live_dirty or not _written
	if _writing < 0 and (_live_dirty or now - _live_at >= HEARTBEAT_MS):
		_live_dirty = false
		_live_at = now
		# Saving a file can take several milliseconds. On the main thread the player would feel that.
		_writing = WorkerThreadPool.add_task(_write_live.bind(_live_text(_now())), false, "Takes live.json")
	if _overlay != null:
		_overlay.tick()


func _read_round() -> bool:
	var text := _read_text("round.json")
	if text.is_empty() or text == _round_text:
		return false
	var found := _parse(text)
	if found.is_empty():
		return false # Half written. The next poll reads it again.
	_round_text = text
	if found.get("id") == loaded.get("id"):
		return false
	_pending = found
	return true


func _read_cursor() -> void:
	if sent.is_empty() or sent["read"] or sent["seq"] == 0:
		return
	var seq: Variant = _read_json("cursor.json").get("seq")
	if _is_number(seq) and seq >= sent["seq"]:
		sent["read"] = true
		changed.emit(&"read")


func _deliver() -> void:
	while not _outbox.is_empty():
		var reply := _outbox[0]
		if not _append(reply):
			return # It stays in the outbox and goes out with a later poll.
		_outbox.remove_at(0)
		if sent.get("reply") == reply:
			sent["seq"] = reply["seq"]


func _append(reply: Dictionary) -> bool:
	if not _make_folder():
		return false
	var path := _folder.path_join("replies.jsonl")
	var exists := FileAccess.file_exists(path)
	var file := FileAccess.open(path, FileAccess.READ_WRITE if exists else FileAccess.WRITE)
	if file == null:
		return false
	var before := file.get_buffer(file.get_length()) if exists else PackedByteArray()
	reply["seq"] = _last_seq(before) + 1
	var line := JSON.stringify(reply, "", false) + "\n"
	if not before.is_empty() and before[-1] != 10:
		line = "\n" + line # A crash tore the last line. Leave it behind on its own.
	file.seek_end()
	file.store_buffer(line.to_utf8_buffer())
	file.flush()
	return file.get_error() == OK


func _last_seq(bytes: PackedByteArray) -> int:
	var end := bytes.size()
	while end > 0:
		var start := bytes.rfind(10, end - 1) + 1
		# Only a whole object is decoded, so a torn line causes no Unicode errors in the console.
		if end - start > 1 and bytes[start] == 123 and bytes[end - 1] == 125:
			var seq: Variant = _parse(bytes.slice(start, end).get_string_from_utf8()).get("seq")
			if _is_number(seq) and seq >= 1:
				return int(seq)
		end = start - 1 if start < end else end - 1
	return 0


func _live_text(at: int) -> String:
	if _dials_text.is_empty():
		var dials := {}
		for d: String in _dials:
			var spec: Dictionary = _dials[d].duplicate()
			for key: String in ["original", "min", "max"]:
				if spec.has(key):
					spec[key] = _plain(spec[key])
			dials[d] = spec
		_dials_text = JSON.stringify(dials, "", false)
	var live := {
		"version": 1, "engine": "godot", "game": _one_line(str(ProjectSettings.get_setting("application/config/name", ""))),
		"at": at, "round": loaded.get("id"), "moment": has_moment(), "take": current, "mix": _mix(), "kept": _kept(),
		"amount": _amounts(), "error": null,
		"needs_restart": null,
	}
	if not error.is_empty():
		live["error"] = error
	if not needs_restart.is_empty():
		live["needs_restart"] = needs_restart
	if not _held.is_empty():
		var held := {} # For a restart before the first switch. No slot has these values.
		for d: String in _dials:
			if not _same(_values[d], _dials[d]["original"]) or not _same(_values[d], _raw(d, current)):
				held[d] = _plain(_values[d])
		for d: String in _held:
			if not _dials.has(d):
				held[d] = _held[d]
		live["held"] = held
	if loaded.is_empty() and _saved.get("round") is String:
		var resume := {} # A game stopped at its main menu must not lose their place.
		for key: String in ["round", "take", "mix", "kept", "amount", "held"]:
			if _saved.has(key):
				resume[key] = _saved[key]
		live["resume"] = resume
	return "%s,\"dials\":%s}" % [JSON.stringify(live, "", false).trim_suffix("}"), _dials_text]


## Runs on a worker thread, so it touches nothing but its own text and _written.
func _write_live(text: String) -> void:
	_written = false
	if not _make_folder():
		return
	var path := _folder.path_join("live.json")
	var draft := "%s.%d.tmp" % [path, OS.get_process_id()]
	var file := FileAccess.open(draft, FileAccess.WRITE)
	if file == null:
		return
	file.store_string(text)
	file.close()
	# Windows refuses while another program has the file open for a moment.
	for i in 20:
		if DirAccess.rename_absolute(draft, path) == OK:
			_written = true
			return
		OS.delay_msec(5)


func _make_folder() -> bool:
	if DirAccess.dir_exists_absolute(_folder) or DirAccess.make_dir_absolute(_folder) == OK:
		return true
	if DirAccess.dir_exists_absolute(_folder):
		return true # The tool made it in the same moment.
	if not _warned:
		_warned = true
		push_warning("Takes: cannot create %s, so the agent cannot be reached." % _folder)
	return false


func _read_text(file_name: String) -> String:
	var path := _folder.path_join(file_name)
	var file := FileAccess.open(path, FileAccess.READ) if FileAccess.file_exists(path) else null
	return file.get_as_text().trim_prefix("\ufeff") if file != null else ""


func _read_json(file_name: String) -> Dictionary:
	return _parse(_read_text(file_name))


func _parse(text: String) -> Dictionary:
	var json := JSON.new()
	if json.parse(text) == OK and json.data is Dictionary:
		return json.data
	return {}


# ---------- Small things

func _now() -> int:
	return int(Time.get_unix_time_from_system() * 1000.0)


func _is_number(v: Variant) -> bool:
	return v is int or v is float and is_finite(v)


func _inside(spec: Dictionary, v: float) -> bool:
	return v >= spec.get("min", -INF) and v <= spec.get("max", INF)


func _is_id(v: Variant) -> bool:
	return v is String and _fits(v, "^[a-z0-9][a-z0-9_-]{0,39}$")


func _fits(text: String, pattern: String) -> bool:
	return RegEx.create_from_string(pattern).search(text) != null and not text.contains("\n")


func _text(from: Dictionary, key: String) -> String:
	return from[key] if from.get(key) is String else ""


func _optional_text(from: Dictionary, key: String) -> bool:
	return from.get(key) == null or from[key] is String


## A value as JSON should show it: 110 and not 110.0, #ffc53d for a Color.
func _plain(v: Variant) -> Variant:
	if v is Color:
		return "#" + (v as Color).to_html(false)
	if v is StringName:
		return str(v)
	if v is float:
		if v == roundf(v) and absf(v) < 1e15:
			return int(v)
		# Vectors store 32 bits, so 0.1 comes back as 0.10000000149.
		if PackedFloat32Array([v])[0] == v:
			var lead := floorf(log(absf(v)) / log(10.0))
			for digits: float in [6.0, 7.0, 8.0]:
				var tens := pow(10.0, digits - lead)
				var short := roundf(v * tens) / tens
				if PackedFloat32Array([short])[0] == v:
					return short
	return v


func _show(v: Variant) -> String:
	return "\"%s\"" % v if v is String else str(_plain(v)) if v != null else "nothing"


func _range(spec: Dictionary) -> String:
	if spec.has("min") and spec.has("max"):
		return "%s to %s" % [_show(spec["min"]), _show(spec["max"])]
	if spec.has("min"):
		return "%s or more" % _show(spec["min"])
	return "%s or less" % _show(spec["max"]) if spec.has("max") else "any number"


## JSON.stringify leaves some control characters as they are, which other readers reject.
func _one_line(text: String) -> String:
	var out := ""
	for c in text:
		out += " " if c.unicode_at(0) < 32 or c.unicode_at(0) == 127 else c
	return out.strip_edges()
