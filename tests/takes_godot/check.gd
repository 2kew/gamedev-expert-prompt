extends Node
## Runs one suite inside a real headless game and prints what failed. The suite name is the first user argument.

var failed := 0
var passed := 0
var rounds := 0
var box := ProjectSettings.globalize_path("res://.takes")


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	var args := OS.get_cmdline_user_args()
	if Takes == null or args[0] == "compile":
		print("RESULT 1 passed, 0 failed" if Takes != null else "RESULT 0 passed, 1 failed")
		get_tree().quit()
		return
	# Never leave a game behind when a suite gets stuck.
	get_tree().create_timer(25.0, true, false, true).timeout.connect(func() -> void:
		print("FAIL the suite took too long")
		get_tree().quit(1))
	await get_tree().process_frame
	await call("suite_" + args[0])
	print("RESULT %d passed, %d failed" % [passed, failed])
	get_tree().quit(1 if failed else 0)


func ok(good: bool, what: String) -> void:
	if good:
		passed += 1
	else:
		failed += 1
		print("FAIL ", what)


func eq(got: Variant, want: Variant, what: String) -> void:
	var same: bool = is_equal_approx(got, want) if num(got) and num(want) else typeof(got) == typeof(want) and got == want
	ok(same, "%s: got %s, want %s" % [what, got, want])


func num(v: Variant) -> bool:
	return v is int or v is float


## Real seconds, whatever the game does to time.
func rest(seconds: float) -> void:
	await get_tree().create_timer(seconds, true, false, true).timeout


func frames(count: int) -> void:
	for i in count:
		await get_tree().process_frame


func until(done: Callable, seconds: float) -> bool:
	var end := Time.get_ticks_msec() + int(seconds * 1000)
	while not done.call():
		if Time.get_ticks_msec() > end:
			return false
		await rest(0.02)
	return true


func write(file: String, text: String) -> void:
	DirAccess.make_dir_absolute(box)
	var f := FileAccess.open(box.path_join(file + ".test.tmp"), FileAccess.WRITE)
	f.store_string(text)
	f.close()
	for i in 20:
		if DirAccess.rename_absolute(box.path_join(file + ".test.tmp"), box.path_join(file)) == OK:
			return
		OS.delay_msec(5)


func read(file: String) -> String:
	return FileAccess.get_file_as_string(box.path_join(file))


func live() -> Dictionary:
	for i in 50: # The rename leaves a short gap on Windows. The runtime's own reader is quiet about it.
		var found := Takes._read_json("live.json")
		if not found.is_empty():
			return found
		OS.delay_msec(2)
	return {}


## Decoded one by one. Godot 4.3 gives up on a whole text when a single line is torn inside a character.
func lines() -> Array[String]:
	var all: Array[String] = []
	var bytes := FileAccess.get_file_as_bytes(box.path_join("replies.jsonl"))
	var start := 0
	while start < bytes.size():
		var end := bytes.find(10, start)
		if end < 0:
			end = bytes.size()
		var whole := end - start > 1 and bytes[start] == 123 and bytes[end - 1] == 125
		all.append(bytes.slice(start, end).get_string_from_utf8() if whole else "")
		start = end + 1
	return all


func replies() -> Array:
	return lines().map(func(line: String) -> Variant: return null if line.is_empty() else JSON.parse_string(line))


## Builds a round in which every part owns the dials of the same position in names.
func make(sets: Dictionary, parts: Dictionary, base: Dictionary = {}, extra: Dictionary = {}) -> Dictionary:
	rounds += 1
	var r := {"version": 1, "id": "r%d" % rounds, "parts": [], "takes": []}
	for p: String in parts:
		(r["parts"] as Array).append({"id": p, "name": p.to_upper(), "dials": parts[p]})
	for t: String in sets:
		(r["takes"] as Array).append({"id": t, "name": t.capitalize(), "set": sets[t]})
	if not base.is_empty():
		r["base"] = base
	r.merge(extra)
	return r


## Through JSON, so numbers arrive as floats the way they do from a file.
func offer(r: Dictionary) -> void:
	Takes._pending = JSON.parse_string(JSON.stringify(r))
	Takes._consider()


func send(r: Dictionary) -> bool:
	write("round.json", JSON.stringify(r))
	return await until(func() -> bool: return Takes.loaded.get("id") == r["id"], 1.0)


# ---------- Suites

func suite_cases() -> void:
	var file := FileAccess.open(OS.get_cmdline_user_args()[1], FileAccess.READ)
	var data: Dictionary = JSON.parse_string(file.get_as_text())
	for d: String in data["dials"]:
		var spec: Dictionary = data["dials"][d]
		var original: Variant = Color(spec["original"] as String) if spec["type"] == "color" else spec["original"]
		Takes.dial(d, original, spec.get("choices", spec.get("min")), spec.get("max"))
	for c: Dictionary in data["refused"]:
		Takes.error = {}
		offer(c["round"])
		ok(Takes.loaded.is_empty(), c["name"] + " was applied")
		if c["name"] == "an unknown dial":
			ok(Takes.waiting and Takes.error.is_empty(), "an unknown dial waits at first")
			Takes._started_at -= 5000
			Takes._dials_at -= 5000
			Takes._consider()
		eq(Takes.error.get("round"), c["round"]["id"], c["name"] + " names the round")
		ok(not (Takes.error.get("reason", "") as String).is_empty(), c["name"] + " gives a reason")
		print(c["name"], " > ", Takes.error.get("reason"))
	for by_hand: bool in [false, true]:
		for c: Dictionary in data["cases"]:
			var r: Dictionary = (data["rounds"][c["round"]] as Dictionary).duplicate(true)
			var mix: Dictionary = c["mix"]
			var amount: Dictionary = c["amount"]
			var case_name: String = c["name"] + (" by hand" if by_hand else " restored")
			rounds += 1
			r["id"] = "c%d" % rounds
			if not by_hand:
				Takes._saved = {"round": r["id"], "take": c["take"], "mix": mix, "kept": mix.keys(), "amount": amount}
				offer(r)
			else:
				if amount.has("sound"):
					continue # Less is not offered on a part without numbers. The restored run covers the rule.
				offer(r)
				for p: String in mix:
					Takes.go(mix[p])
					ok(Takes.keep(p), "%s keeps %s" % [case_name, p])
					for i in 5:
						var now: float = Takes.part(p)["amount"]
						if amount.get(p, 1.0) < now:
							Takes.less(p)
						elif amount.get(p, 1.0) > now:
							Takes.more(p)
				Takes.go(c["take"])
			for d: String in c["values"]:
				eq(Takes._plain(Takes.value(d)), c["values"][d], "%s, %s" % [case_name, d])
			Takes.answer("more", "x")
			var felt: Dictionary = Takes.sent["reply"]["values"]
			for d: String in felt:
				eq(felt[d], (c.get("answer", c["values"]) as Dictionary)[d], "%s, answer %s" % [case_name, d])
			eq(Takes.sent["reply"]["kept"], Takes._kept(), case_name + ", kept")


func suite_bound() -> void:
	var player := get_tree().current_scene.get_node("Player")
	var start: Color = player.tint
	eq(player.writes, 0, "binding writes nothing")
	var sets := {"a": {"speed": 9, "lives": 5, "x": 40, "tint": "#ff0000", "armor": 7, "watched": 2}, "b": {"speed": 1}}
	var r := make(sets, {"p": ["speed", "lives", "x"], "q": ["tint", "armor", "watched"]})
	ok(await send(r), "round loads from the file")
	eq(player.writes, 0, "a landed round writes nothing")
	eq(player.speed, 5.5, "a landed round changes nothing")
	Takes.next()
	eq(player.speed, 9.0, "float property")
	eq(player.lives, 5, "int property")
	ok(player.lives is int and Takes.value("lives") is int, "int stays int")
	eq(player.position, Vector2(40, 34), "one axis of a vector")
	eq(player.tint, Color(1, 0, 0, 0.5), "color keeps its alpha")
	eq(player.stats.armor, 7.0, "property inside a resource")
	Takes.less("p")
	eq(player.lives, 4, "int is rounded: 3 + 2 * 0.7")
	Takes.go("a")
	Takes.release("p")

	# Bound a second time while a take is on: the original must not become the take.
	Takes.bind("speed", player, "speed", 0.0, 20.0)
	var other := Node2D.new()
	other.set_script(load("res://player.gd"))
	other.speed = 2.25
	Takes.bind("speed", other, "speed", 0.0, 20.0)
	eq(other.speed, 9.0, "an object bound during a take gets the take")
	Takes.go("original")
	eq(player.speed, 5.5, "original again after a second bind")
	eq(other.speed, 2.25, "each object has its own original")
	eq(player.tint, start, "exact color again")
	eq(player.position, Vector2(12, 34), "exact position again")

	var parent := player.get_parent()
	parent.remove_child(player)
	Takes.go("a")
	parent.add_child(player)
	eq(player.speed, 9.0, "outside the tree and back")
	other.free()
	Takes.go("b")
	eq(player.speed, 1.0, "a freed object is skipped")
	Takes.go("a")
	get_tree().reload_current_scene()
	await rest(0.1)
	var again := get_tree().current_scene.get_node("Player")
	ok(again != player, "the scene was reloaded")
	eq(again.speed, 9.0, "the new player gets the take")
	Takes.go("original")
	eq(again.speed, 5.5, "the new player's original")
	eq(again.lives, 3, "the new player's int original")
	eq(again.stats.armor, 2.0, "the new resource's original")
	ok(Takes._targets["speed"].size() <= 2, "freed objects do not pile up")
	var spec: Dictionary = live()["dials"]
	eq(spec["lives"], {"type": "number", "original": 3.0, "min": 1.0, "max": 9.0}, "int dial in live.json")
	eq(spec["tint"]["original"], "#336699", "color in live.json")

	# Nothing runs per frame.
	ok(not Takes.is_processing() and not Takes.is_physics_processing() and not Takes.is_processing_input(), "no per-frame callbacks")


func suite_rounds() -> void:
	var seen: Array[StringName] = []
	Takes.changed.connect(func(what: StringName) -> void: seen.append(what))
	Takes.dial("freeze", 0, 0, 250)
	Takes.dial("sound", "tick", ["tick", "thud"])
	eq(Takes.value("early"), 1.0, "a dial from an earlier autoload")

	# A dial that arrives with a late enemy.
	var late := make({"a": {"freeze": 100, "lunge": 4}}, {"p": ["freeze"], "q": ["lunge"]})
	write("round.json", JSON.stringify(late))
	await rest(1.0)
	ok(Takes.waiting and Takes.error.is_empty() and live()["error"] == null, "waits quietly after the start")
	ok(await until(func() -> bool: return not Takes.error.is_empty(), 4.0), "refused once the start is over")
	ok("lunge" in Takes.error["reason"], "the reason names the dial")
	ok(await until(func() -> bool: return live()["error"] != null, 0.6), "live.json has the refusal")
	eq(live()["round"], null, "no round is claimed")
	Takes.dial("lunge", 1.5, 0, 10)
	ok(await until(func() -> bool: return Takes.loaded.get("id") == late["id"], 0.6), "the late dial loads the round")
	eq(Takes.error, {}, "the refusal is cleared")
	ok(&"refused" in seen and &"round" in seen, "signals for refusal and round")
	eq(Takes.value("freeze"), 0, "still the original")

	# Paused, and with time stopped.
	Takes.go("a")
	eq(Takes.value("freeze"), 100, "int dial from a JSON float")
	ok(Takes.value("freeze") is int, "int dial stays int")
	get_tree().paused = true
	Engine.time_scale = 0.0
	Takes.keep("p")
	Takes.less("p")
	eq(Takes.value("freeze"), 70, "less while paused")
	var second := make({"b": {"freeze": 10}, "c": {"sound": "thud"}}, {"p": ["freeze"], "s": ["sound"]}, {"freeze": 55, "lunge": 4}, {"start": "c"})
	ok(await send(second), "a round arrives while paused at time scale 0")
	get_tree().paused = false
	Engine.time_scale = 1.0

	# Hold exactly what they had until the first switch.
	eq(Takes.value("freeze"), 70, "the feel is held")
	eq(Takes.current, "yours", "held on yours")
	ok(Takes.fresh and Takes._kept().is_empty(), "parts are released")
	ok(not Takes.keep("p"), "a held value belongs to no take, so it cannot be kept")
	Takes.answer("use")
	eq(Takes.sent["reply"]["values"], {"freeze": 70, "sound": "tick", "lunge": 4}, "an answer has the held values")
	Takes.previous()
	eq(Takes.current, "c", "the first switch goes to start")
	eq(Takes.value("freeze"), 55, "falls back to the base")
	eq(Takes.value("sound"), "thud", "choice")
	eq(Takes.part("p")["from"], "yours", "a part the take leaves alone comes from the base")
	eq(Takes.part("s"), {"from": "c", "kept": false, "kept_from": "c", "amount": 1.0, "same": false, "can_keep": true, "can_scale": false}, "part state")
	Takes.next()
	eq(Takes.current, "original", "order: original after the takes")
	eq(Takes.value("lunge"), 1.5, "the original ignores the base")
	Takes.next()
	eq(Takes.current, "yours", "order: then yours")
	Takes.next()
	eq(Takes.current, "b", "wraps to the first take")

	# Keeps and amounts are set aside on the original and come back.
	Takes.keep("p")
	Takes.more("p")
	eq(Takes.value("freeze"), 14, "more")
	Takes.go("original")
	eq(Takes.value("freeze"), 0, "the original is untouched")
	ok(not Takes.less("p") and Takes.part("p")["kept"], "kept, but set aside")
	eq(live()["version"], 1.0, "live.json is readable")
	Takes.go("c")
	eq(Takes.value("freeze"), 14, "the kept part returns")

	# Refused through the file: the old round keeps running.
	var bad := make({"z": {"freeze": 400}}, {"p": ["freeze"]})
	write("round.json", JSON.stringify(bad))
	ok(await until(func() -> bool: return Takes.error.get("round") == bad["id"], 1.0), "refused at once")
	eq(Takes.error["reason"], "Z sets freeze to 400. The game allows 0 to 250.", "a reason in plain words")
	eq(Takes.value("freeze"), 14, "the previous round keeps running")

	# A half written file is read again.
	var third := make({"d": {"freeze": 1}}, {"p": ["freeze"]})
	var text := JSON.stringify(third)
	write("round.json", text.left(40))
	await rest(0.4)
	ok(Takes.loaded["id"] == second["id"], "half a file is ignored")
	write("round.json", "\ufeff" + text)
	ok(await until(func() -> bool: return Takes.loaded["id"] == third["id"], 1.0), "the whole file loads")

	# Heartbeat.
	var oldest := 0.0
	for i in 26:
		oldest = maxf(oldest, Time.get_unix_time_from_system() * 1000 - live()["at"])
		await rest(0.1)
	ok(oldest < 2100, "live.json is at most 2 s old, was %d ms" % oldest)


func suite_answers() -> void:
	DirAccess.make_dir_absolute(box)
	var f := FileAccess.open(box.path_join("replies.jsonl"), FileAccess.WRITE)
	f.store_string('{"version":1,"seq":7,"action":"more"}\nnot json\n{"version":1,"seq":8,"no')
	f.store_buffer(PackedByteArray([0xe2, 0x82])) # Torn inside a character.
	f.close()
	ok(not Takes.answer("use") and not Takes.answer("more", "  "), "nothing to say without a round")
	ok(Takes.answer("more", "  hits feel\tweak \"é\" "), "a note without a round")
	var last: Dictionary = replies()[-1]
	eq(last["seq"], 8.0, "seq follows the last valid line")
	eq(last["round"], null, "no round")
	eq([last["mix"], last["values"], last["kept"], last["note"]], [{}, {}, [], "hits feel weak \"é\""], "empty maps and the note")
	eq(replies().size(), 4, "the torn line stays on its own")
	ok('"seq":8,' in lines()[3], "seq is written as an integer")

	Takes.dial("freeze", 0.0, 0, 250)
	Takes.dial("trail", false)
	Takes.dial("step", 0.1)
	var r := make({"a": {"freeze": 100}, "b": {"freeze": 20, "trail": true}, "c": {"trail": true}, "d": {"freeze": 20, "trail": true}},
		{"p": ["freeze"], "q": ["trail"], "z": ["step"]})
	ok(await send(r), "round")
	seed(5)
	var expected := randi()
	seed(5)
	Takes.go("b")
	ok(not Takes.keep("z") and Takes.part("z")["same"], "a part no take touches cannot be kept")
	Takes.keep("q")
	await rest(1.1)
	get_tree().paused = true
	await rest(0.6)
	get_tree().paused = false
	Takes.go("a")
	eq(Takes._mix(), {"p": "a", "q": "b", "z": "original"}, "mix names where each part comes from")
	Takes.more("p")
	Takes.more("p")
	Takes.more("p")
	eq(Takes.value("freeze"), 180.0, "more stops at 1.8")

	ok(Takes.blind_start(), "blind starts")
	var count: int = Takes.blind_state()["count"]
	eq(count, 4, "four entries, identical ones dropped")
	ok(not Takes.keep("p") and not Takes.answer("use") and not Takes.go("a"), "no keep, answer or names while blind")
	var entries: Array = Takes._blind["entries"]
	eq(entries.filter(func(e: Dictionary) -> bool: return e["id"] == "original").size(), 1, "the original is in it")
	for i in count:
		eq(Takes.value("freeze"), entries[Takes.blind_state()["number"] - 1]["all"]["freeze"], "blind values")
		Takes.next()
	Takes.blind_stop()
	eq([Takes.value("freeze"), Takes.value("trail")], [180.0, true], "stopping restores the mix")
	Takes.blind_start()
	entries = Takes._blind["entries"]
	while entries[Takes._blind["index"]]["id"] != "b":
		Takes.next()
	Takes.blind_pick()
	eq([Takes.current, Takes.reveal["picked"], Takes.value("freeze")], ["b", "b", 20.0], "picking reveals and stays")
	eq(randi(), expected, "the game's random sequence is untouched")

	ok(Takes.answer("use", "x".repeat(600)), "use")
	last = replies()[-1]
	eq([last["seq"], last["round"], last["action"], last["blind"]], [9.0, r["id"], "use", true], "blind answer")
	eq(last["values"], {"freeze": 20.0, "trail": true, "step": 0.1}, "values")
	eq(last["originals"], {"freeze": 0.0, "trail": false, "step": 0.1}, "originals")
	eq((last["note"] as String).length(), 500, "note length")
	eq(last["seconds"]["b"], 1.0, "paused time is not play time")
	eq((last["seconds"] as Dictionary).keys(), ["a", "b", "c", "d", "original"], "seconds per take")
	ok(not Takes.sent["read"], "not read yet")
	write("cursor.json", '{"version":1,"seq":9}')
	ok(await until(func() -> bool: return Takes.sent["read"], 0.6), "the agent has read it")

	Takes.keep("p")
	Takes.go("original")
	Takes.answer("more")
	last = replies()[-1]
	eq([last["values"]["freeze"], last["kept"], last["blind"], Takes.value("freeze")], [20.0, ["p"], false, 0.0], "more on the original carries kept parts")
	Takes.go("a")
	Takes.dial("freeze", 300.0, 0, 250)
	ok(Takes.value("freeze") == 20.0 and Takes.answer("more"), "a bad second registration changes nothing")
	eq([replies()[-1]["values"]["freeze"], replies()[-1]["originals"]["freeze"]], [20.0, 0.0], "and the answer still goes out")
	Takes.answer("none")
	last = replies()[-1]
	eq([last["mix"], last["kept"], last["values"]], [{"p": "original", "q": "original", "z": "original"}, [], last["originals"]], "none puts everything back")
	eq([Takes.current, Takes.value("freeze")], ["original", 0.0], "at once")

	Takes.go("a")
	Takes.keep("p")
	Takes.go("original")
	ok(Takes.answer("use", "leave it"), "use on the original")
	last = replies()[-1]
	eq([last["action"], last["mix"].values(), last["kept"], last["values"], last["note"]],
		["none", ["original", "original", "original"], [], last["originals"], "leave it"], "becomes none with nothing kept")
	Takes.next()
	eq(Takes._kept(), ["p"] as Array[String], "the game still remembers the keep")
	Takes.go("a")
	Takes.answer("use")
	eq(replies()[-1]["action"], "use", "use on a take stays use")

	# An answer that cannot be written is kept.
	var path := box.path_join("replies.jsonl")
	DirAccess.rename_absolute(path, path + ".away")
	DirAccess.make_dir_absolute(path)
	Takes.answer("use", "kept")
	eq([Takes.sent["seq"], Takes._outbox.size()], [0, 1], "waiting to be written")
	DirAccess.remove_absolute(path)
	DirAccess.rename_absolute(path + ".away", path)
	ok(await until(func() -> bool: return Takes._outbox.is_empty(), 0.8), "written later")
	eq([replies()[-1]["note"], replies()[-1]["seq"], Takes.sent["seq"]], ["kept", 15.0, 15], "with the right seq")

	var restarts := [0]
	ok(not Takes.has_moment() and not Takes.replay(), "no moment")
	Takes.moment(func() -> void: restarts[0] += 1)
	ok(Takes.replay() and restarts[0] == 1, "replay calls the game")
	ok(await until(func() -> bool: return live()["moment"], 0.6), "live.json knows the moment")


## Exact numbers, and properties the game changes by itself.
func suite_values() -> void:
	for v: float in [0.1, -0.35, 1.0 / 3.0, 1234.5678, 16777.125, 3.14159274, 0.00000123, 100000.25, 8388607.5, 1e-9, 0.7]:
		var small := PackedFloat32Array([v])[0]
		var shown: float = JSON.parse_string(JSON.stringify(Takes._plain(small)))
		eq(PackedFloat32Array([shown])[0] == small, true, "%s survives as a 32 bit number" % v)
		ok(Takes._plain(v) == v or PackedFloat32Array([v])[0] == v, "%s stays as it is" % v)
	eq([str(Takes._plain(PackedFloat32Array([0.1])[0])), str(Takes._plain(PackedFloat32Array([-0.35])[0]))], ["0.1", "-0.35"], "short")

	var node := Node2D.new()
	node.set_script(load("res://player.gd"))
	add_child(node)
	node.speed = 5.0
	Takes.bind("speed", node, "speed", 0, 20)
	Takes.dial("gold", 200000, 0, 1000000)
	Takes.dial("tiny", 0.0, 0.0, 1.0)
	Takes.dial("big", 200000.0)
	var parts := {"p": ["speed"], "q": ["gold", "tiny", "big"]}
	var sets := {"mix": {"speed": 9, "gold": 200001, "tiny": 0.000008, "big": 200000.25}, "same": {"speed": 5}}
	offer(make(sets, parts))
	Takes.go("mix")
	eq([Takes.value("gold"), Takes.value("tiny"), Takes.value("big")], [200001, 0.000008, 200000.25], "small steps are not lost")
	Takes.answer("use")
	eq(Takes.sent["reply"]["values"], {"speed": 9, "gold": 200001, "tiny": 0.000008, "big": 200000.25}, "nor in the answer")
	Takes._seconds["mix"] = 9000
	Takes.blind_start()
	while Takes._blind_id() != "mix":
		Takes.next()
	Takes.blind_pick()
	eq([Takes.current, Takes.reveal["name"]], ["mix", "Mix"], "a take called mix is a take")

	Takes.go("original")
	node.speed = 8.0 # A power-up
	Takes.go("same")
	eq(node.speed, 5.0, "a take equal to the old original moves it")
	Takes.answer("use")
	eq([Takes.sent["reply"]["values"]["speed"], Takes.sent["reply"]["originals"]["speed"]], [5, 8], "and says so")
	Takes.go("original")
	eq(node.speed, 8.0, "going back does not undo the power-up")
	node.speed = 11.0
	Takes.answer("none")
	eq(Takes.sent["reply"]["values"]["speed"], 11, "the answer has what the game used")
	eq(node.speed, 11.0, "and leaves it alone")
	node.speed = 30.0
	Takes.go("mix")
	eq([node.speed, Takes._dials["speed"]["original"]], [9.0, 30.0], "out of range is still the original")
	Takes.go("original")
	eq(node.speed, 30.0, "and comes back")

	# The restart point resets the object, now or at the end of the frame, or brings a new one.
	node.speed = 5.0
	Takes.go("mix")
	Takes.moment(func() -> void: node.speed = 5.0)
	Takes.replay()
	eq(node.speed, 9.0, "the take is back after a restart")
	Takes.moment(func() -> void: node.set_deferred("speed", 5.0))
	Takes.replay()
	await get_tree().process_frame
	eq(node.speed, 9.0, "also after a deferred one")
	var fresh := Node2D.new()
	fresh.set_script(load("res://player.gd"))
	Takes.moment(func() -> void:
		add_child(fresh)
		fresh.speed = 5.0
		Takes.bind("speed", fresh, "speed", 0, 20))
	Takes.replay()
	eq(fresh.speed, 9.0, "and on a new object")

	# A round that lands on a mix which is in no slot
	Takes.keep("p")
	Takes.go("same")
	offer(make(sets, parts))
	eq([Takes.here()["name"], node.speed], ["As you left it", 9.0], "held")
	await rest(0.6)
	eq([Takes._seconds["original"], live()["held"]], [0, {"speed": 9.0}], "held time belongs to no take")

	Takes.go("mix")
	var parent := Takes.get_parent()
	parent.remove_child(Takes)
	eq([node.speed, fresh.speed, Takes.value("gold")], [5.0, 5.0, 200000], "without Takes the game is what it was")
	Takes.queue_free()


## Several objects on one dial, each with its own original.
func suite_several() -> void:
	var a := Node2D.new()
	var b := Node2D.new()
	a.rotation = 1.0
	b.rotation = 2.0
	Takes.bind("r", a, "rotation", 0, 5)
	Takes.bind("r", b, "rotation", 0, 5)
	Takes.dial("x", 0.0)
	var now := func() -> Array: return [a.rotation, b.rotation]
	var parts := {"p": ["r"], "q": ["x"]}
	offer(make({"one": {"r": 1}, "three": {"r": 3}, "other": {"x": 1}}, parts))
	Takes.go("one")
	eq(now.call(), [1.0, 1.0], "a take equal to the first original reaches both")
	Takes.go("original")
	eq(now.call(), [1.0, 2.0], "each gets its own back")
	Takes.go("three")
	eq(now.call(), [3.0, 3.0], "another take")
	Takes.go("one")
	eq(now.call(), [1.0, 1.0], "and straight back")
	Takes.keep("p")
	Takes.go("other")
	eq(now.call(), [1.0, 1.0], "kept")
	Takes.release("p")
	eq(now.call(), [1.0, 2.0], "a take that leaves the dial alone")
	Takes._seconds = {"one": 9000, "three": 0, "other": 0, "original": 0}
	Takes.blind_start()
	for i in 4:
		var want: Array = {"one": [1.0, 1.0], "three": [3.0, 3.0]}.get(Takes._blind_id(), [1.0, 2.0])
		eq(now.call(), want, "blind")
		Takes.next()
	Takes.blind_stop()

	Takes.go("one")
	Takes.moment(func() -> void:
		a.rotation = 1.5
		b.rotation = 2.5)
	Takes.replay()
	eq(now.call(), [1.0, 1.0], "after a restart point too")
	a.rotation = 1.0
	Takes.go("original")
	b.rotation = 2.0
	a.rotation = 1.0
	Takes.go("one")
	offer(make({"two": {"r": 2}}, parts, {"r": 1, "x": 0}))
	eq([Takes.current, now.call()], ["yours", [1.0, 1.0]], "a round does not change what they feel")
	Takes.go("original")
	offer(make({"two": {"r": 2}}, parts, {"r": 1, "x": 0}))
	eq([Takes.current, now.call()], ["yours", [1.0, 2.0]], "in either direction")
	Takes.go("two")
	eq(now.call(), [2.0, 2.0], "and takes still reach both")
	a.free()
	b.free()


## One object the game owns, with every property a dial of the same name.
func unit(speed: float, dials: Array[String] = ["speed"]) -> Node2D:
	var node := Node2D.new()
	node.set_script(load("res://player.gd"))
	add_child(node)
	node.speed = speed
	for d in dials:
		if d == "tint":
			Takes.bind(d, node, d)
		else:
			Takes.bind(d, node, "stats:armor" if d == "armor" else d, 0, 20)
	return node


func blind_to(id: String) -> void:
	for i in 5:
		if Takes._blind_id() == id:
			return
		Takes.next()


## A blind test writes nothing the takes do not move.
func suite_blind() -> void:
	var node := unit(5.0, ["speed", "lives", "armor"])
	offer(make({"a": {"speed": 9}, "b": {"speed": 12}}, {"p": ["speed"], "q": ["armor"]}))
	Takes.go("a")
	Takes.blind_start()
	blind_to("a")
	node.lives = 1 # Two hits
	node.stats.armor = 6.0 # Picked up
	Takes.next()
	eq([node.lives, node.stats.armor], [1, 6.0], "a blind switch leaves the game's own changes alone")
	blind_to("original")
	node.speed = 7.0
	blind_to("b")
	eq(node.speed, 12.0, "a take still sets its own")
	node.lives = 0
	blind_to("original")
	eq([node.speed, node.lives], [7.0, 0], "a power-up on the hidden original too")
	Takes.blind_stop()
	eq([node.speed, node.lives, node.stats.armor], [9.0, 0, 6.0], "after the test")


## A new level after a round landed on an experiment.
func suite_level() -> void:
	var node := unit(5.0, ["speed", "lives"])
	Takes.dial("gravity", 10.0, 0, 50)
	Takes.dial("freeze", 0.0, 0, 250)
	var parts := {"p": ["freeze"], "q": ["speed", "gravity"]}
	offer(make({"a": {"freeze": 100}}, parts))
	Takes.go("a")
	offer(make({"b": {"freeze": 50}}, parts))
	eq([Takes.here()["id"], Takes.value("freeze")], ["", 100.0], "held")
	node.free()
	node = unit(7.0, ["speed", "lives"])
	Takes.dial("gravity", 20.0, 0, 50)
	eq([node.speed, Takes.value("gravity"), Takes.value("freeze")], [7.0, 20.0, 100.0], "the new level brings its own values")
	Takes.answer("use")
	eq(Takes.sent["reply"]["values"], {"freeze": 100, "speed": 7, "gravity": 20}, "the answer has them")

	# The same with a base that names everything, as push fills it in.
	offer(make({"c": {"freeze": 20}}, parts, {"freeze": 100, "speed": 7, "gravity": 20}))
	eq([Takes.current, Takes.here()["id"]], ["yours", "yours"], "lands on yours")
	node.free()
	node = unit(8.0, ["speed", "lives"])
	Takes.dial("gravity", 30.0, 0, 50)
	eq([node.speed, Takes.value("gravity"), Takes.value("freeze")], [8.0, 30.0, 100.0], "a base that only repeats the original moves nothing")
	Takes.go("c")
	offer(make({"c": {"freeze": 20}}, parts, {"freeze": 100, "speed": 12}))
	eq([Takes.here()["id"], node.speed, Takes.value("freeze")], ["", 8.0, 20.0], "held beside another base")
	node.speed = 9.0
	Takes._apply()
	eq(node.speed, 9.0, "what no take moved belongs to the game")
	eq(Takes.value("speed"), 9.0, "and the dial says so")
	Takes.next()
	eq([node.speed, Takes.value("freeze")], [12.0, 20.0], "until the first switch")

	# Two objects with their own originals, and a take that equals the first one.
	Takes.go("original")
	var other := unit(3.0)
	offer(make({"one": {"speed": 9}}, {"p": ["speed"]}))
	Takes.go("one")
	eq([node.speed, other.speed], [9.0, 9.0], "both have the take")
	offer(make({"two": {"speed": 4}}, {"p": ["speed"]}))
	eq([node.speed, other.speed], [9.0, 9.0], "and keep it when a round lands")


## #rrggbb cannot hold a glow.
func suite_glow() -> void:
	var glow := Color(2, 1.5, 0.5)
	var node := unit(5.0, ["speed"])
	node.tint = glow
	Takes.bind("tint", node, "tint")
	offer(make({"a": {"speed": 9}, "b": {"tint": "#112233"}}, {"p": ["speed"], "q": ["tint"]}))
	Takes.go("a")
	Takes.answer("more")
	var had: Dictionary = Takes.sent["reply"]["values"]
	eq(had["tint"], "#ffff80", "what the answer can say")
	offer(make({"c": {"speed": 12}, "d": {"tint": "#445566"}}, {"p": ["speed"], "q": ["tint"]}, had))
	eq([Takes.current, node.tint], ["yours", glow], "yours")
	Takes.go("c")
	eq(node.tint, glow, "a take that never mentions it")
	Takes.go("d")
	eq(node.tint, Color("#445566"), "a take that does")
	Takes.go("yours")
	eq(node.tint, glow, "and back")


## The game may leave the range of a dial. An answer says what it really used.
func suite_boost() -> void:
	var node := unit(5.0, ["speed", "lives"])
	offer(make({"a": {"lives": 9}, "b": {"speed": 10}}, {"p": ["speed"], "q": ["lives"]}))
	Takes.go("a")
	node.speed = 25.0
	Takes.answer("more")
	var reply: Dictionary = Takes.sent["reply"]
	eq([reply["values"]["speed"], reply["originals"]["speed"], node.speed], [25, 25, 25.0], "a boost past the maximum")
	Takes.bind("speed", node, "speed", 0, 20)
	Takes.go("b")
	eq(node.speed, 10.0, "a take moves it")
	Takes.less("p")
	eq(node.speed, 14.5, "less starts from what the game had")
	Takes.go("original")
	eq(node.speed, 25.0, "and going back restores the boost")
	node.speed = NAN
	Takes.answer("none")
	ok(replies()[-1] is Dictionary and node.speed != node.speed, "a value JSON cannot hold does not break the answer")


## The game writes a property while a take is moving it. The answer says what the property holds.
func suite_overwritten() -> void:
	overlay_round()
	var node := unit(5.0, ["speed", "lives"])
	var other := unit(6.0)
	offer(make({"a": {"speed": 9, "lives": 7}, "b": {"speed": 12}}, {"p": ["speed"], "q": ["lives"]}))
	await frames(4) # Values set in the first two frames belong to the new object.
	Takes.go("a")
	var said := func() -> Array:
		Takes.answer("use")
		var reply: Dictionary = Takes.sent["reply"]
		return [reply["values"]["speed"], reply["values"]["lives"], reply["originals"]["speed"], reply["originals"]["lives"]]
	eq(said.call(), [9, 7, 5, 3], "the take")
	node.speed = 13.5
	node.lives = 6
	eq(said.call(), [13.5, 6, 5, 3], "inside the range")
	node.speed = 25.0
	node.lives = -1
	eq(said.call(), [25, -1, 5, 3], "outside the range")
	eq([node.speed, node.lives, other.speed], [25.0, -1, 9.0], "asking changes nothing")
	key(KEY_BACKSLASH, "\\")
	eq(said.call(), [25, -1, 5, 3], "in the panel")
	key(KEY_ESCAPE)
	await rest(0.4)
	eq([node.speed, node.lives], [25.0, -1], "which changes nothing either")
	node.speed = 5.0
	node.lives = 3
	ok(await until(func() -> bool: return node.speed == 9.0 and node.lives == 7, 0.6), "back at the original gets the take again")
	node.speed = 13.5
	await rest(0.4)
	eq(node.speed, 13.5, "any other value is left alone")
	node.speed = 5.0
	eq(said.call()[0], 9, "also when they answer at once")
	node.speed = 13.5
	Takes.go("original")
	eq([node.speed, node.lives, other.speed], [5.0, 3, 6.0], "the original is the one from before")
	Takes.go("b")
	other.speed = 14.0
	eq(said.call()[0], 12, "the first object speaks")
	node.free()
	eq(said.call().slice(0, 1) + said.call().slice(2, 3), [14, 6], "then the next one")
	other.speed = NAN
	eq(said.call()[0], 12, "a value JSON cannot hold")

	# A pause hook puts its own value there for a while.
	Takes.bind("pace", Engine, "time_scale", 0.0, 2.0)
	await frames(4)
	offer(make({"a": {"pace": 0.8}, "b": {"pace": 0.5}}, {"p": ["pace"]}))
	for polls: bool in [false, true]:
		var kind := "polled: " if polls else "at once: "
		var pauser: Pauser = Pauser.new() if polls else Listener.new()
		pauser.polls = polls
		add_child(pauser)
		Takes.go("a")
		Engine.time_scale = 0.6
		key(KEY_BACKSLASH, "\\")
		await rest(0.3)
		eq(Engine.time_scale, 0.0, kind + "stopped")
		Takes.answer("use")
		eq(Takes.sent["reply"]["values"]["pace"], 0.6, kind + "the answer has what comes back")
		key(KEY_ESCAPE)
		await rest(0.3)
		eq(Engine.time_scale, 0.6, kind + "and it does")
		key(KEY_BACKSLASH, "\\")
		await rest(0.3)
		Takes.go("b")
		Takes.answer("use")
		eq(Takes.sent["reply"]["values"]["pace"], 0.5, kind + "or the version they switched to")
		key(KEY_ESCAPE)
		await rest(0.3)
		eq(Engine.time_scale, 0.5, kind + "which plays")
		Takes.go("original")
		eq(Engine.time_scale, 1.0, kind + "the original")
		pauser.free()


## The restart point may reset what a take has moved.
func suite_replay() -> void:
	var node := unit(5.0)
	offer(make({"a": {"speed": 12}, "b": {"speed": 10}}, {"p": ["speed"]}))
	node.speed = 8.0 # A power-up
	Takes.go("a")
	Takes.moment(func() -> void: node.speed = 5.0)
	Takes.replay()
	eq(node.speed, 12.0, "the take is back")
	Takes.go("original")
	eq(node.speed, 5.0, "the restart took the power-up away")
	Takes.go("a")
	Takes.moment(func() -> void: node.set_deferred("speed", 6.0))
	Takes.replay()
	await get_tree().process_frame
	eq(node.speed, 12.0, "after a deferred reset too")
	Takes.go("original")
	eq(node.speed, 6.0, "and its value is the original")
	Takes.go("a")
	Takes.moment(func() -> void: pass)
	Takes.replay()
	Takes.go("b") # Before the second look at the end of the frame
	await get_tree().process_frame
	Takes.go("original")
	eq(node.speed, 6.0, "a hook that resets nothing changes no original")


## The object behind a path can be replaced, as when a weapon is swapped.
func suite_swap() -> void:
	var node := unit(5.0, ["armor"])
	var first: Resource = node.stats
	var second: Resource = first.duplicate()
	second.armor = 5.0
	offer(make({"a": {"armor": 20}}, {"p": ["armor"]}))
	Takes.go("a")
	eq(first.armor, 20.0, "the first one")
	node.stats = second
	Takes.answer("use")
	eq([second.armor, first.armor, Takes.sent["reply"]["values"]["armor"], Takes.sent["reply"]["originals"]["armor"]], [20.0, 2.0, 20, 5], "an answer and the game agree")
	Takes.go("original")
	eq(second.armor, 5.0, "the second one has its own original")
	Takes.go("a")
	node.stats = first
	ok(await until(func() -> bool: return first.armor == 20.0, 0.6), "followed without a switch")
	eq(second.armor, 5.0, "what was put away is as it was")
	node.stats = null
	Takes.go("original")
	Takes.go("a")
	node.stats = first
	Takes.go("a")
	eq(first.armor, 20.0, "gone for a while")

	# Two owners of one resource, until one gets its own.
	var other := unit(5.0, [])
	other.stats = first
	Takes.bind("armor", other, "stats:armor", 0, 20)
	other.stats = second
	Takes.go("a")
	eq([first.armor, second.armor], [20.0, 20.0], "both are followed")
	Takes.go("original")
	eq([first.armor, second.armor], [2.0, 5.0], "and restored")


## Every enemy uses one settings resource, which is what Godot does unless told otherwise.
func suite_shared() -> void:
	var first := unit(1.0, [])
	var stats: Resource = first.stats
	first.free()
	stats.armor = 5.0
	var enemy := func() -> Node2D:
		var node := unit(1.0, [])
		node.stats = stats
		Takes.bind("armor", node, "stats:armor", 0, 20)
		return node
	var a: Node2D = enemy.call()
	var b: Node2D = enemy.call()
	offer(make({"a": {"armor": 9}, "b": {"armor": 12}}, {"p": ["armor"]}))
	Takes.go("a")
	Takes.answer("use")
	eq([stats.armor, Takes.sent["reply"]["values"]["armor"], Takes.sent["reply"]["originals"]["armor"]], [9.0, 9, 5], "the answer")
	Takes.go("original")
	eq(stats.armor, 5.0, "original")
	Takes.go("a")
	a.free()
	await rest(0.4)
	eq(stats.armor, 9.0, "one enemy less")
	Takes.go("original")
	eq(stats.armor, 5.0, "and back")
	Takes.go("a")
	a = enemy.call()
	eq(stats.armor, 9.0, "one more during the take")
	a.free()
	b.free()
	ok(await until(func() -> bool: return stats.armor == 5.0, 0.6), "the last one gives it back")
	a = enemy.call()
	eq(stats.armor, 9.0, "the next one plays the take")
	a.free()
	a = enemy.call() # A reloaded scene binds before anybody has looked.
	eq([stats.armor, Takes._dials["armor"]["original"]], [9.0, 5.0], "the original is from before any take")
	Takes.go("original")
	eq(stats.armor, 5.0, "after a reload")
	Takes.go("b")
	b = enemy.call()
	Takes.get_parent().remove_child(Takes)
	eq(stats.armor, 5.0, "without Takes")
	Takes.queue_free()


## Pauses the way many games do, at once or when it next looks.
class Pauser extends Node:
	var saved := 0.0
	var polls := false
	var was := false

	func _init() -> void:
		process_mode = Node.PROCESS_MODE_ALWAYS

	func _process(_delta: float) -> void:
		if polls and was != Takes.busy:
			was = Takes.busy
			turn(was)

	func turn(on: bool) -> void:
		if on:
			saved = Engine.time_scale
			Engine.time_scale = 0.0
		else:
			Engine.time_scale = saved


## The game's own node hears the pause as a notification.
class Listener extends Pauser:
	func _init() -> void:
		process_mode = Node.PROCESS_MODE_PAUSABLE

	func _notification(what: int) -> void:
		if what == NOTIFICATION_PAUSED or what == NOTIFICATION_UNPAUSED:
			turn(what == NOTIFICATION_PAUSED)


func suite_pausing() -> void:
	overlay_round()
	Takes.bind("pace", Engine, "time_scale", 0.0, 2.0)
	var node := unit(5.0)
	offer(make({"a": {"pace": 0.8, "speed": 9}, "b": {"pace": 0.5, "speed": 12}}, {"p": ["pace"], "q": ["speed"]}))
	for polls: bool in [false, true]:
		var kind := "polled: " if polls else "at once: "
		var pauser: Pauser = Pauser.new() if polls else Listener.new()
		pauser.polls = polls
		add_child(pauser)
		var visit := func(from: String, through: Array) -> Array:
			Takes.go(from)
			key(KEY_BACKSLASH, "\\")
			await frames(4)
			var stopped := Engine.time_scale == 0.0
			for id: String in through:
				Takes.go(id)
				await rest(0.3)
				stopped = stopped and Engine.time_scale == 0.0
			Takes.answer("use")
			var said: Dictionary = Takes.sent["reply"]
			var speed: float = node.speed
			key(KEY_ESCAPE)
			await frames(4)
			await rest(0.3)
			return [stopped, Engine.time_scale, Takes.value("pace"), said["values"]["pace"], said["originals"]["pace"], speed]
		eq(await visit.call("a", []), [true, 0.8, 0.8, 0.8, 1, 9.0], kind + "nothing switched")
		eq(await visit.call("a", ["b"]), [true, 0.5, 0.5, 0.5, 1, 12.0], kind + "to another take")
		eq(await visit.call("b", ["original"]), [true, 1.0, 1.0, 1, 1, 5.0], kind + "to the original")
		eq(await visit.call("original", ["a"]), [true, 0.8, 0.8, 0.8, 1, 9.0], kind + "from the original")
		eq(await visit.call("original", ["a", "original"]), [true, 1.0, 1.0, 1, 1, 5.0], kind + "there and back")
		eq(await visit.call("original", []), [true, 1.0, 1.0, 1, 1, 5.0], kind + "only looking")
		Takes.go("a")
		Takes.moment(func() -> void: node.speed = 5.0)
		key(KEY_BACKSLASH, "\\")
		await frames(4)
		Takes.replay()
		await frames(4)
		eq([Engine.time_scale, node.speed], [0.0, 9.0], kind + "a restart in the panel")
		key(KEY_ESCAPE)
		await frames(4)
		Takes.go("original")
		eq([Engine.time_scale, node.speed], [1.0, 5.0], kind + "and the original after it")
		pauser.free()

	# Removed with the panel open
	var last := Listener.new()
	add_child(last)
	Takes.go("a")
	key(KEY_BACKSLASH, "\\")
	Takes.go("b")
	Takes.get_parent().remove_child(Takes)
	eq([Engine.time_scale, node.speed, get_tree().paused], [1.0, 5.0, false], "without Takes")
	Takes.queue_free()


## A spawner gives an object its values once it is in the tree and has bound itself.
func suite_spawn() -> void:
	unit(5.0)
	offer(make({"a": {"speed": 9}, "same": {"speed": 5}}, {"p": ["speed"]}))
	for id: String in ["a", "same"]:
		Takes.go(id)
		var want: float = {"a": 9.0, "same": 5.0}[id]
		var enemy := unit(5.0)
		enemy.speed = 3.0
		await get_tree().process_frame
		eq(enemy.speed, want, id + ": it plays the take")
		var late := unit(5.0)
		await get_tree().process_frame
		late.speed = 4.0
		await get_tree().process_frame
		await get_tree().process_frame
		eq(late.speed, want, id + ": also a frame later")
		Takes.go("original")
		eq([enemy.speed, late.speed], [3.0, 4.0], id + ": and has its own original")
	Takes.go("a")
	var fast := unit(5.0)
	fast.speed = 3.0
	Takes.go("original") # Before anybody has looked
	eq(fast.speed, 3.0, "at once")


## What the path leads through is missing for a moment.
func suite_gone() -> void:
	var node := unit(5.0, ["armor"])
	var stats: Resource = node.stats
	offer(make({"a": {"armor": 20}, "b": {"armor": 15}}, {"p": ["armor"]}))
	Takes.go("a")
	node.stats = null
	await rest(0.6)
	eq(stats.armor, 2.0, "nothing holds on to it")
	Takes.go("b")
	Takes.answer("use")
	node.stats = stats
	ok(await until(func() -> bool: return stats.armor == 15.0, 0.6), "back under the take")
	node.stats = null
	Takes.go("original")
	node.stats = stats
	await rest(0.4)
	eq([stats.armor, Takes._dials["armor"]["original"]], [2.0, 2.0], "and back on the original")
	Takes.go("a")
	node.stats = null
	Takes.get_parent().remove_child(Takes)
	eq(stats.armor, 2.0, "stopped while it was missing")
	Takes.queue_free()


## Bullets bind when they appear and are gone a moment later.
func suite_crowd() -> void:
	var node := unit(5.0)
	for i in 300:
		var bullet := Node2D.new()
		bullet.set_script(load("res://player.gd"))
		Takes.bind("speed", bullet, "speed", 0, 20)
		bullet.free()
	ok(await until(func() -> bool: return Takes._targets["speed"].size() == 1, 0.6), "freed objects are forgotten, %d left" % Takes._targets["speed"].size())
	offer(make({"a": {"speed": 9}}, {"p": ["speed"]}))
	Takes.go("a")
	var other := unit(3.0)
	node.free()
	Takes.answer("use")
	eq([other.speed, Takes.sent["reply"]["originals"]["speed"]], [9.0, 3], "the first one still there speaks for the dial")


## Stopped at a main menu that has no dials yet.
func suite_place() -> void:
	Takes.dial("freeze", 0.0, 0, 250)
	Takes.dial("trail", false)
	await send(make({"a": {"freeze": 100}, "b": {"trail": true}}, {"p": ["freeze"], "q": ["trail"]}))
	Takes.go("a")
	Takes.keep("p")
	Takes.less("p")
	Takes.go("b")


func suite_place_menu() -> void:
	ok(await until(func() -> bool: return live().get("dials", {}).keys() == ["early"], 1.0), "a menu without dials")
	var now := live()
	eq(now["round"], null, "nothing is loaded at the menu")
	eq(now.get("resume"), {"round": "r1", "take": "b", "mix": {"p": "a", "q": "b"}, "kept": ["p"], "amount": {"p": 0.7}}, "but the place is not lost")


func suite_place_back() -> void:
	Takes.dial("freeze", 0.0, 0, 250)
	Takes.dial("trail", false)
	ok(await until(func() -> bool: return not Takes.loaded.is_empty(), 1.0), "loads")
	eq([Takes.current, Takes._kept(), Takes.value("freeze"), Takes.value("trail"), Takes.fresh], ["b", ["p"] as Array[String], 70.0, true, false], "back where they were")
	ok(await until(func() -> bool: return live()["round"] == "r1" and not live().has("resume"), 0.6), "and the copy is gone")


## The panel fills a narrow window. The press that closes it is not a shot.
func suite_narrow() -> void:
	overlay_round()
	var o := Takes._overlay
	var tree := get_tree()
	tree.root.size = Vector2i(480, 800)
	o._follow_window()
	await tree.process_frame
	for touch: bool in [false, true]:
		var kind := "touch" if touch else "click"
		key(KEY_BACKSLASH, "\\")
		ok(o._open and tree.paused and o._narrow(), kind + ": open")
		ears.take()
		point(Vector2(200, 5), touch, true, false)
		ok(not o._open and tree.paused, kind + ": closed, and the game waits")
		await rest(0.2)
		ok(tree.paused and Takes.busy, kind + ": for as long as it is held")
		point(Vector2(200, 5), touch, false, true)
		eq([tree.paused, Takes.busy, ears.take()], [false, false, [] as Array[String]], kind + ": the game goes on and heard nothing")
		point(Vector2(200, 5), touch)
		eq(ears.take(), (["click", "touch"] if touch else ["click"]) as Array, kind + ": the next one is the game's")
	Input.emulate_touch_from_mouse = true
	key(KEY_BACKSLASH, "\\")
	ears.take()
	point(Vector2(200, 5))
	eq(ears.take(), [] as Array[String], "nor the touch Godot makes of a click")
	Input.emulate_touch_from_mouse = false


## Only time in which somebody plays counts.
func suite_seconds() -> void:
	overlay_round()
	Takes.go("a")
	var counts := func() -> bool:
		Takes._count()
		var before: int = Takes._seconds["a"]
		OS.delay_msec(30)
		Takes._count()
		return Takes._seconds["a"] > before
	ok(counts.call(), "playing")
	key(KEY_BACKSLASH, "\\")
	ok(not counts.call(), "reading the panel")
	point(Vector2(300, 400))
	ok(Takes._overlay._open and not get_tree().paused and counts.call(), "playing on beside the open panel counts")
	key(KEY_BACKSLASH, "\\")
	key(KEY_ESCAPE)
	ok(counts.call(), "closed")
	get_tree().root.propagate_notification(NOTIFICATION_APPLICATION_FOCUS_OUT)
	ok(not counts.call(), "in another window")
	get_tree().root.propagate_notification(NOTIFICATION_APPLICATION_FOCUS_IN)
	ok(counts.call(), "back")
	Takes._input_at -= 20100
	ok(not counts.call(), "20 seconds without input")
	key(KEY_W, "w", true, false)
	Takes._input_at -= 20100
	ok(counts.call(), "a key held down is input")
	key(KEY_W, "w", false, true)


## What they had when a round landed survives a restart, also for a dial that comes late.
func suite_held() -> void:
	Takes.dial("freeze", 0.0, 0, 250)
	Takes.dial("trail", false)
	Takes.dial("tint", Color.RED)
	await send(make({"a": {"freeze": 100, "tint": "#00ff00"}}, {"p": ["freeze", "tint"]}))
	Takes.go("a")
	await send(make({"b": {"trail": true}}, {"q": ["trail"]}))
	eq([Takes.here()["id"], Takes.value("freeze"), Takes.value("tint")], ["", 100.0, Color.GREEN], "held")


func suite_held_again() -> void:
	Takes.dial("trail", false)
	Takes.dial("freeze", 0.0, 0, 250)
	ok(await until(func() -> bool: return not Takes.loaded.is_empty(), 1.0), "loads")
	eq([Takes.here()["id"], Takes.value("freeze"), Takes.fresh], ["", 100.0, true], "still held")
	Takes.dial("tint", Color.RED)
	eq(Takes.value("tint"), Color.GREEN, "the late dial too")
	Takes.next()
	eq([Takes.current, Takes.value("freeze"), Takes.value("tint")], ["b", 0.0, Color.RED], "until the first switch")


## A round for code the running game does not have yet.
func suite_newer() -> void:
	Takes.dial("freeze", 0.0, 0, 250)
	await send(make({"a": {"freeze": 100}}, {"p": ["freeze"]}))
	Takes.go("a")
	Takes.answer("more", "and a jump")
	var r := make({"b": {"freeze": 50, "jump": 9}}, {"p": ["freeze"], "q": ["jump"]}, {"freeze": 100}, {"restart": true})
	r["id"] = "n2"
	write("round.json", JSON.stringify(r))
	ok(await until(func() -> bool: return Takes.needs_restart == "n2", 1.0), "it waits for a restart")
	var o := Takes._overlay
	eq([o._flash["title"], o._flash["text"], o._status()], ["New versions are ready", "Stop and start the game to load them. You come back to your own mix.", ["", "Restart to load"]], "and says so")
	ok(await until(func() -> bool: return live()["needs_restart"] == "n2", 0.6), "to the agent too")
	eq([live()["error"], live()["round"], Takes.error, Takes.value("freeze")], [null, "r1", {}, 100.0], "nothing is refused or changed")
	Takes.go("original")
	Takes.go("a")
	ok(Takes.keep("p") and Takes.answer("more", "still here") and replies()[-1]["round"] == "r1", "the round goes on and can be answered")
	for base: Variant in [null, {}]:
		var plain := r.duplicate(true)
		plain["id"] = "n1"
		plain["base"] = base
		offer(plain)
		eq(o._flash["text"], "Stop and start the game to load them.", "no mix of their own to come back to")
		offer(r)
	var bad := r.duplicate(true)
	bad["id"] = "n3"
	bad["takes"][0]["set"]["freeze"] = 900
	write("round.json", JSON.stringify(bad))
	ok(await until(func() -> bool: return Takes.error.get("round") == "n3", 1.0) and Takes.needs_restart == "", "any other fault is refused at once")
	write("round.json", JSON.stringify(r))
	ok(await until(func() -> bool: return Takes.needs_restart == "n2" and Takes.error.is_empty(), 1.0), "and a good one replaces it")


func suite_newer_again() -> void:
	Takes.dial("freeze", 0.0, 0, 250)
	await rest(0.4)
	ok(Takes.waiting and Takes.needs_restart == "", "after a restart a late dial is only late")
	ok(await until(func() -> bool: return live()["needs_restart"] == null, 1.0), "and the agent hears that")
	Takes.dial("jump", 5.0, 0, 20)
	ok(await until(func() -> bool: return not Takes.loaded.is_empty(), 1.0), "loads")
	eq([Takes.loaded["id"], Takes.current, Takes.value("freeze"), Takes.value("jump")], ["n2", "yours", 100.0, 5.0], "back on their own mix")


func suite_inactive() -> void:
	ok(not Takes.active, "off without a project folder")
	eq(Takes._find_folder(false, box.get_base_dir(), box.get_base_dir()), "", "off in a release build")
	eq(Takes._find_folder(true, "", ""), "", "off in an export")
	ok(Takes._find_folder(true, box.get_base_dir(), "") != "", "on in a debug export with a folder")
	Takes.dial("freeze", 12, 0, 250)
	eq(Takes.value("freeze"), 12, "value is the original")
	var node := Node2D.new()
	Takes.bind("turn", node, "rotation", 0, 1)
	eq(Takes.value("turn"), 0.0, "bound value is the original")
	ok(not Takes.answer("more", "x") and not Takes.replay(), "no answers")
	node.free()
	await rest(0.6)
	ok(not DirAccess.dir_exists_absolute(box), "no folder is made")


func suite_errors() -> void:
	Takes.dial("low", -5, 0, 10)
	eq(Takes.value("low"), -5, "a bad dial still gives the original")
	Takes.dial("sound", "tick")
	Takes.dial("spot", Vector2(1, 2))
	Takes.dial("no good", 1)
	Takes.bind("gone", self, "missing")
	eq(Takes.value("nope"), null, "an unknown dial")
	ok(await until(func() -> bool: return not live().is_empty(), 1.0), "live.json")
	eq(live()["dials"].keys(), ["early"], "only good dials are listed")
	offer(make({"a": {"low": 1}}, {"p": ["low"]}))
	eq(Takes.error["reason"], "The game could not register low. Its original -5 is not 0 to 10.", "the agent hears why")


func suite_first() -> void:
	Takes.dial("freeze", 0.0, 0, 250)
	Takes.dial("trail", false)
	var r := make({"a": {"freeze": 100}, "b": {"freeze": 20, "trail": true}}, {"p": ["freeze"], "q": ["trail"]})
	ok(await send(r), "round")
	Takes.go("a")
	Takes.keep("p")
	Takes.less("p")
	Takes.go("b")
	eq([Takes.value("freeze"), Takes.value("trail")], [70.0, true], "before the restart")
	# Quits at once. The way out must save the place.


func suite_second() -> void:
	Takes.dial("trail", false)
	await rest(0.8)
	ok(Takes.waiting and Takes.value("trail") == false, "waits for the late dial")
	Takes.dial("freeze", 0.0, 0, 250)
	ok(await until(func() -> bool: return not Takes.loaded.is_empty(), 1.0), "loads")
	eq([Takes.current, Takes.value("freeze"), Takes.value("trail"), Takes.fresh], ["b", 70.0, true, false], "the place is restored")
	eq(Takes.part("p"), {"from": "a", "kept": true, "kept_from": "a", "amount": 0.7, "same": false, "can_keep": true, "can_scale": true}, "with its keep and amount")


## The launcher replaced the round, with a base, while the game was closed.
func suite_third() -> void:
	Takes.dial("trail", false)
	await rest(0.6)
	ok(Takes.waiting and Takes.loaded.is_empty(), "waits for the late dial")
	Takes.dial("freeze", 0.0, 0, 250)
	ok(await until(func() -> bool: return not Takes.loaded.is_empty(), 1.0), "loads")
	eq([Takes.current, Takes.value("freeze"), Takes.value("trail"), Takes.fresh], ["yours", 70.0, true, true], "starts on what they had")
	ok(Takes._kept().is_empty() and Takes.keep("p"), "parts are released and can be kept")


## A round with a base reaches a game that has been running without one.
func suite_running() -> void:
	Takes.dial("freeze", 0.0, 0, 250)
	await rest(0.4)
	ok(await send(make({"a": {"freeze": 100}}, {"p": ["freeze"]}, {"freeze": 70})), "round")
	eq([Takes.current, Takes.value("freeze"), Takes.fresh], ["original", 0.0, true], "nothing changes under their hands")
	offer(make({"b": {"freeze": 50}}, {"p": ["freeze"]}, {}, {"base": {}}))
	eq(Takes._slot_ids(), ["b", "original"] as Array[String], "an empty base counts as none")


## The launcher drives this one with takes.mjs.
func suite_tool() -> void:
	Takes.dial("hitstop_ms", 0, 0, 250)
	Takes.dial("trail", false)
	Takes.moment(func() -> void: pass)
	print("READY")
	ok(await until(func() -> bool: return not Takes.loaded.is_empty(), 8.0), "the pushed round loads")
	key(KEY_BRACKETRIGHT, "]")
	key(KEY_BACKSLASH, "\\")
	key(KEY_1, "1")
	key(KEY_LEFT)
	key(KEY_ENTER)
	for c in "less shake, love the freeze":
		key(OS.find_keycode_from_string(c), c)
	key(KEY_ENTER)
	ok(not Takes._overlay._open and not Takes.sent.is_empty(), "sent with the keyboard")
	ok(await until(func() -> bool: return Takes.sent["read"], 8.0), "wait marks it read")
	ok(await until(func() -> bool: return Takes.loaded["id"] == "r2", 8.0), "the second round loads")
	eq(Takes.value("hitstop_ms"), 77, "nothing changes until a switch")
	eq([Takes.current, Takes._base.get("hitstop_ms")], ["yours", 77.0], "push filled the base with the answer")
	Takes.next()
	eq(Takes.value("hitstop_ms"), 77, "a take that forgot it still has it")


# ---------- The overlay

class Ears extends Node:
	var heard: Array[String] = []

	func _input(event: InputEvent) -> void:
		if event is InputEventKey and event.is_pressed():
			heard.append(OS.get_keycode_string((event as InputEventKey).physical_keycode))
		elif event is InputEventJoypadButton and event.is_pressed():
			heard.append("pad%d" % (event as InputEventJoypadButton).button_index)
		elif event is InputEventMouseButton and event.is_pressed():
			heard.append("click")
		elif event is InputEventScreenTouch and event.is_pressed():
			heard.append("touch")

	func take() -> Array[String]:
		var all := heard.duplicate()
		heard.clear()
		return all


var ears: Ears


func overlay_round() -> void:
	get_tree().root.size = Vector2i(1280, 720) # A headless window starts smaller than the panel.
	Takes._overlay._follow_window()
	ears = Ears.new()
	ears.process_mode = Node.PROCESS_MODE_ALWAYS
	add_child(ears)
	Takes.dial("freeze", 0, 0, 250)
	Takes.dial("shake", 0.0, 0.0, 10.0)
	Takes.dial("sound", "tick", ["tick", "thud"])
	var r := make({"a": {"freeze": 100, "shake": 4}, "b": {"freeze": 50, "shake": 8}}, {"p": ["freeze"], "q": ["shake"], "s": ["sound"]})
	r["ask"] = "hits feel weak"
	r["parts"][0].merge({"term": "hitstop", "notice": "The game holds still."})
	offer(r)


func press(event: InputEvent) -> void:
	Input.parse_input_event(event)
	Input.flush_buffered_events()


func key(code: Key, text: String = "", down: bool = true, up: bool = true) -> void:
	for pressed: bool in ([true] if down else []) + ([false] if up else []):
		var e := InputEventKey.new()
		e.physical_keycode = code
		e.keycode = code
		e.unicode = text.unicode_at(0) if pressed and not text.is_empty() else 0
		e.pressed = pressed
		press(e)


func echo(code: Key, text: String = "") -> void:
	var e := InputEventKey.new()
	e.physical_keycode = code
	e.keycode = code
	e.unicode = text.unicode_at(0) if not text.is_empty() else 0
	e.pressed = true
	e.echo = true
	press(e)


func pad(button: JoyButton, down: bool = true, up: bool = true) -> void:
	for pressed: bool in ([true] if down else []) + ([false] if up else []):
		var e := InputEventJoypadButton.new()
		e.button_index = button
		e.pressed = pressed
		press(e)


func point(at: Vector2, touch: bool = false, down: bool = true, up: bool = true) -> void:
	for pressed: bool in ([true] if down else []) + ([false] if up else []):
		var e: InputEvent = InputEventMouseButton.new()
		if touch:
			e = InputEventScreenTouch.new()
		e.set("position", at)
		e.set("pressed", pressed)
		if not touch:
			e.set("button_index", MOUSE_BUTTON_LEFT)
		press(e)


## The middle of a control in window pixels.
func spot(act: String, arg: String = "") -> Vector2:
	var o := Takes._overlay
	for h: Dictionary in o._hits():
		if h["act"] == act and h["arg"] == arg:
			var at: Vector2 = h["area"].get_center() - Vector2(0, o._scroll if h in o._middle.hits else 0.0)
			return at * o._scale + o._origin + o._spot
	ok(false, "nothing to press for %s %s" % [act, arg])
	return Vector2.ZERO


func suite_keys() -> void:
	overlay_round()
	var o := Takes._overlay
	var tree := get_tree()
	key(KEY_A, "a")
	key(KEY_BRACKETRIGHT, "]")
	key(KEY_D, "d")
	eq(ears.take(), ["A", "D"] as Array[String], "the game hears everything but our key, also in the same frame")
	eq(Takes.current, "a", "] switches")
	key(KEY_BACKSPACE)
	eq(ears.take(), ["Backspace"] as Array[String], "the replay key is the game's while there is no moment")
	ok(not Takes.busy and not tree.paused, "playing")

	# A German keyboard prints ] with AltGr and 9. The key where ] is on a US keyboard prints +.
	var typed := InputEventKey.new()
	typed.physical_keycode = KEY_9
	typed.unicode = 93
	typed.pressed = true
	typed.ctrl_pressed = true
	typed.alt_pressed = true
	press(typed)
	eq(Takes.current, "b", "the printed character counts")
	key(KEY_BRACKETLEFT, "\u00fc")
	eq(Takes.current, "a", "and so does the place on the keyboard")
	ears.take()

	# The panel has the keyboard, and the game waits.
	key(KEY_BACKSLASH, "\\")
	ok(o._open and Takes.busy and tree.paused, "\\ opens the panel and pauses")
	key(KEY_1, "1")
	eq(Takes._kept(), ["p"] as Array[String], "1 keeps the first part")
	key(KEY_LEFT)
	eq(Takes.part("p")["amount"], 0.7, "left is less")
	key(KEY_RIGHT)
	key(KEY_RIGHT)
	eq(Takes.part("p")["amount"], 1.4, "right is more")
	key(KEY_B, "b")
	eq([Takes.current, Takes.value("freeze"), Takes.value("shake")], ["b", 140, 8.0], "a letter switches the rest")
	key(KEY_DOWN)
	key(KEY_SPACE, " ")
	eq(Takes._kept(), ["p", "q"] as Array[String], "down and space keep the second")
	key(KEY_2, "2")
	eq(Takes._kept(), ["p"] as Array[String], "2 releases it")
	key(KEY_O, "o")
	eq(Takes.current, "original", "O is the original")
	key(KEY_A, "a")
	var visits: Array[String] = []
	o._stop_at("part:p")
	for i in 7:
		visits.append(o._at)
		key(KEY_TAB)
	eq(visits, ["part:p", "part:q", "part:s", "note", "send", "use", "part:p"] as Array[String], "tab visits everything in order")

	# Text
	o._stop_at("part:p")
	key(KEY_ENTER)
	eq(o._at, "note", "enter goes to the note")
	for c in "b]\\ 1":
		key(OS.find_keycode_from_string(c), c)
	key(KEY_BACKSPACE)
	eq([o._note.text, Takes.current], ["b]\\ ", "a"], "in the note every character is text")
	eq(ears.take(), [] as Array[String], "the game heard none of it")
	key(KEY_ESCAPE, "", true, false)
	ok(not o._open and Takes.busy and tree.paused, "closed, and the game still waits for the key to come up")
	key(KEY_ESCAPE, "", false, true)
	ok(not Takes.busy and not tree.paused, "the game goes on")
	key(KEY_BACKSLASH, "\\")
	eq(o._note.text, "b]\\ ", "the note is still there")
	o._stop_at("note")
	key(KEY_ENTER, "", true, false)
	eq([Takes.sent["reply"]["action"], Takes.sent["reply"]["note"], o._open], ["more", "b]\\", false], "enter sends")
	eq(o._note.text, "", "and empties the note")
	await rest(0.4)
	echo(KEY_ENTER)
	ok(Takes.busy and tree.paused and replies().size() == 1, "a key held down sends once and stays the panel's")
	key(KEY_ENTER, "", false, true)
	ok(not Takes.busy and not tree.paused, "until it comes up")
	key(KEY_BACKSLASH, "\\", true, false)
	echo(KEY_BACKSLASH, "\\")
	key(KEY_BACKSLASH, "\\", false, true)
	ok(o._open, "holding the panel key opens it once")
	key(KEY_1, "1")
	key(KEY_ENTER, "", true, false)
	echo(KEY_ENTER)
	echo(KEY_ENTER)
	eq([o._at, o._open, replies().size()], ["note", true, 1], "holding enter on a part does not send an empty answer")
	key(KEY_ENTER, "", false, true)
	key(KEY_ESCAPE)
	Takes.release("p")
	eq(ears.take(), [] as Array[String], "the game heard none of the repeats")

	# A game that was paused stays paused, and its focus and typing are left alone.
	tree.paused = true
	key(KEY_BACKSLASH, "\\")
	key(KEY_ESCAPE)
	ok(tree.paused and not Takes.busy, "a paused game stays paused")
	tree.paused = false
	var field := LineEdit.new()
	add_child(field)
	field.grab_focus()
	if field.has_method("edit"):
		field.call("edit")
	ears.take()
	key(KEY_BRACKETRIGHT, "]")
	eq([Takes.current, field.text, ears.take()], ["a", "]", ["BracketRight"] as Array[String]], "typing in the game's own field")
	field.queue_free()
	var button := Button.new()
	add_child(button)
	button.grab_focus()
	key(KEY_BRACKETRIGHT, "]")
	key(KEY_BACKSLASH, "\\")
	key(KEY_DOWN)
	key(KEY_ENTER)
	key(KEY_ESCAPE)
	eq(tree.root.gui_get_focus_owner(), button as Control, "the game's focus is where it was")
	button.queue_free()

	# Its own keys
	Takes.config({"keys": {"next": KEY_N}, "dock": "bl"})
	ears.take()
	Takes.go("a")
	key(KEY_BRACKETRIGHT, "]")
	key(KEY_N, "n")
	eq([Takes.current, ears.take()], ["b", ["BracketRight"] as Array[String]], "a key of your own")
	ok(o._spot.x < 20 and o._spot.y > 400, "a corner of your own")
	Takes.config({"overlay": false})
	await rest(0.1)
	Takes.go("a")
	key(KEY_N, "n")
	eq([Takes.current, Takes.busy, ears.take()], ["a", false, ["N"] as Array[String]], "no overlay, no keys")


func suite_pointer() -> void:
	overlay_round()
	var o := Takes._overlay
	var tree := get_tree()

	# Gamepad
	pad(JOY_BUTTON_DPAD_RIGHT)
	eq([Takes.current, ears.take()], ["original", ["pad14"] as Array[String]], "the d-pad belongs to the game")
	pad(JOY_BUTTON_BACK, true, false)
	ok(Takes.busy, "busy while the button is held")
	pad(JOY_BUTTON_DPAD_RIGHT)
	eq(Takes.current, "a", "held with right is next")
	pad(JOY_BUTTON_DPAD_LEFT)
	eq(Takes.current, "original", "held with left is previous")
	pad(JOY_BUTTON_DPAD_RIGHT)
	pad(JOY_BUTTON_DPAD_DOWN)
	pad(JOY_BUTTON_BACK, false, true)
	ok(o._open and tree.paused, "held with down is the panel")
	eq(ears.take(), ["pad4"] as Array[String], "the game hears its own button and nothing else")
	pad(JOY_BUTTON_DPAD_DOWN)
	pad(JOY_BUTTON_A)
	eq(Takes._kept(), ["q"] as Array[String], "A keeps")
	pad(JOY_BUTTON_DPAD_LEFT)
	eq(Takes.part("q")["amount"], 0.7, "left is less")
	pad(JOY_BUTTON_B, true, false)
	ok(not o._open and tree.paused, "B closes and is not a jump")
	await rest(0.4)
	ok(tree.paused, "for as long as it is held")
	pad(JOY_BUTTON_B, false, true)
	ok(not tree.paused and ears.take().is_empty(), "the game goes on")

	# Mouse
	point(spot("next"))
	eq([Takes.current, ears.take()], ["b", [] as Array[String]], "a click on >")
	point(Vector2(300, 400))
	eq(ears.take(), ["click"] as Array[String], "clicks beside it are the game's")
	point(spot("panel"))
	ok(o._open and tree.paused, "a click opens the panel")
	point(spot("keep", "p"))
	eq(Takes._kept(), ["p", "q"] as Array[String], "a click keeps")
	point(spot("stop", "note"))
	key(KEY_X, "x")
	eq(o._note.text, "x", "a click goes into the note")
	point(Vector2(300, 400))
	ok(o._open and not tree.paused and not Takes.busy, "a click on the game gives it the keyboard and leaves the panel")
	ears.take()
	key(KEY_W, "w")
	eq(ears.take(), ["W"] as Array[String], "and the game hears keys")
	point(spot("go", "a"))
	eq([Takes.current, tree.paused], ["a", true], "a click on the panel takes it back")
	var off := spot("use")
	point(off, false, true, false)
	point(off + Vector2(0, 300), false, false, true)
	ok(Takes.sent.is_empty(), "letting go somewhere else sends nothing")
	point(spot("close"))
	ok(not tree.paused, "Close")

	# Touch
	ears.take()
	point(Vector2(300, 400), true)
	eq(ears.take(), ["click", "touch"] as Array[String], "touches, and the click Godot makes of them, beside it are the game's")
	point(spot("panel"), true)
	ok(o._open and o._touch, "a tap opens the panel and makes everything larger")
	point(spot("less", "q"), true)
	eq(Takes.part("q")["amount"], 0.4, "a tap on minus")
	point(spot("keep", "p"), true)
	eq(Takes._kept(), ["q"] as Array[String], "a tap releases")
	eq(ears.take(), [] as Array[String], "the game heard none of it")
	point(spot("use"), true)
	eq([Takes.sent["reply"]["action"], o._page], ["use", "receipt"], "a tap answers")
	point(spot("play"), true)
	ok(not o._open and not tree.paused and not Takes.busy, "back to the game")


func field_in(where: Node) -> LineEdit:
	var field := LineEdit.new()
	where.add_child(field)
	field.grab_focus()
	if field.has_method("edit"):
		field.call("edit")
	return field


func suite_typing() -> void:
	overlay_round()
	var o := Takes._overlay
	var tree := get_tree()

	# A round that lands in the middle of a note
	key(KEY_BACKSLASH, "\\")
	key(KEY_1, "1")
	key(KEY_ENTER)
	key(KEY_L, "l")
	key(KEY_S, "s")
	key(KEY_LEFT)
	key(KEY_E, "e")
	offer(make({"a": {"freeze": 10}, "b": {"freeze": 20}}, {"p": ["freeze"]}))
	key(KEY_B, "b")
	key(KEY_1, "1")
	eq([o._at, o._note.text, Takes.current, Takes._kept(), tree.paused], ["note", "leb1s", "original", [] as Array[String], true], "typing goes on where it was")
	key(KEY_ESCAPE)
	offer(make({"a": {"freeze": 10}}, {"p": ["freeze"]}))
	eq(o._note.text, "leb1s", "a draft survives a round too")

	# One note, one answer
	key(KEY_BRACKETRIGHT, "]")
	key(KEY_BACKSLASH, "\\")
	o._act("use")
	key(KEY_ENTER)
	key(KEY_BACKSLASH, "\\")
	o._act("send")
	eq(replies().map(func(r: Dictionary) -> Array: return [r["action"], r["note"]]), [["use", "leb1s"], ["more", ""]], "a note goes out once")

	key(KEY_BACKSLASH, "\\")
	o._stop_at("note")
	for c in "love it":
		key(OS.find_keycode_from_string(c) if c != " " else KEY_SPACE, c)
	key(KEY_ESCAPE)
	offer(make({"a": {"freeze": 10}}, {"p": ["freeze"]}))
	eq(o._note.text, "love it", "a note put aside survives a round")
	key(KEY_BRACKETRIGHT, "]")
	key(KEY_BACKSLASH, "\\")
	o._act("use")
	eq(o._page, "receipt", "the receipt")
	offer(make({"a": {"freeze": 10}}, {"p": ["freeze"]}))
	o._act("use")
	eq([replies()[-2]["note"], replies()[-1]["note"], o._note.text], ["love it", "", ""], "and is not sent again after a round lands on the receipt")
	key(KEY_ESCAPE)

	# The game's own fields
	var frame := SubViewportContainer.new()
	var view := SubViewport.new()
	add_child(frame)
	frame.add_child(view)
	field_in(view)
	Takes.go("original")
	ears.take()
	key(KEY_BRACKETRIGHT, "]")
	eq([Takes.current, ears.take()], ["original", ["BracketRight"] as Array[String]], "a field in a SubViewport")
	frame.hide()
	key(KEY_BRACKETRIGHT, "]")
	eq(Takes.current, "a", "not when it is hidden")
	frame.free()
	Takes.go("original")
	tree.root.gui_embed_subwindows = true
	var window := Window.new()
	window.size = Vector2i(200, 100)
	add_child(window)
	var inner := field_in(window)
	await tree.process_frame
	key(KEY_BRACKETRIGHT, "]")
	eq([Takes.current, inner.text], ["original", "]"], "a field in a window")
	window.free()

	# Turned off with the panel open
	Takes.go("a")
	var button := Button.new()
	add_child(button)
	button.grab_focus()
	key(KEY_BACKSLASH, "\\")
	ok(tree.paused, "the panel is open")
	Takes.config({"overlay": false})
	eq([tree.paused, Takes.busy, tree.root.gui_get_focus_owner()], [false, false, button], "no overlay, and the game goes on at once")


## The words from the design, in the states a player goes through.
func suite_words() -> void:
	var o := Takes._overlay
	eq(o._status(), ["panel", "ask for changes"], "no round yet")
	Takes.moment(func() -> void: pass)
	overlay_round()
	eq([o._flash["title"], o._flash["text"], o._flash["sub"]], ["2 versions to try", "For: hits feel weak", "Your game is the same until you switch."], "a round lands")
	eq([o._hints(), o._status()], [[["next", "try the first"]], ["next", "try the first"]], "how to start")
	key(KEY_BACKSLASH, "\\")
	eq(o._help(), "Press ] to try the first. Nothing has changed yet.", "panel before the first switch")
	key(KEY_ESCAPE)
	key(KEY_BRACKETRIGHT, "]")
	eq([o._flash["text"], o._status()], [Takes.here()["say"], ["", ""]], "switched")
	key(KEY_BACKSLASH, "\\")
	eq(o._help(), "Keep what you like, then switch. Kept parts stay put.", "nothing kept")
	key(KEY_1, "1")
	eq(o._help(), "Kept from A. The word for this is hitstop. Now press ] to change the rest.", "the first keep")
	eq(o._status(), ["", "1 kept"], "one kept")
	key(KEY_LEFT)
	eq(o._help(), "A bit less, kept from A. Press Bksp to feel it.", "less")
	key(KEY_DOWN)
	key(KEY_UP)
	eq(o._help(), "The game holds still.", "what the part is")
	key(KEY_1, "1")
	eq(o._help(), "Released. P changes with the version again.", "released")
	key(KEY_1, "1")
	key(KEY_3, "3")
	eq(o._help(), "The same in every version this round.", "a part no version touches")
	key(KEY_2, "2")
	key(KEY_O, "o")
	eq(o._help(), "This is the untouched game. Your 2 kept parts are set aside and come back when you switch.", "original in the panel")
	eq([o._flash["text"], o._status()], ["The game exactly as it was. Your kept parts come back when you switch.", ["", "2 set aside"]], "original")
	o._stop_at("send")
	eq(o._help(), "New versions, starting from the original plus the 2 parts you kept.", "more, from the original")
	o._stop_at("none")
	eq(o._help(), "Nothing gets built. Your agent is told the game was fine.", "leave it")
	key(KEY_A, "a")
	eq(o._flash["text"], "Every part is kept, so nothing changes. Release one first.", "every part kept")
	for stop: Array in [["send", "New versions, starting from what you have now."], ["use", "Your agent builds exactly this into the game."],
			["note", "Enter sends it. You go straight back to the game."], ["replay", "The same moment again, so each version gets a fair try."]]:
		o._stop_at(stop[0])
		eq(o._help(), stop[1], "help for " + stop[0])
	Takes._seconds = {"a": 9000, "b": 3000}
	o._act("blind")
	eq([o._open, o._flash["text"], o._hints()], [false, "The names are hidden. One of these is the original.", [["next", "next"], ["panel", "pick this one"]]], "blind")
	key(KEY_BACKSLASH, "\\")
	key(KEY_2, "2")
	eq(Takes.blind_state()["number"], 2, "a number goes to a mystery")
	key(KEY_ENTER)
	eq([o._open, o._page], [true, "reveal"], "a pick shows the names")
	key(KEY_ENTER)
	eq([o._page, o._status()], ["receipt", ["", "Sent"]], "and a second press answers")
	key(KEY_ENTER)
	Takes.answer("more", "less")
	eq(o._status(), ["", "Sent 0:00"], "sent")
	Takes.sent["read"] = true
	Takes.sent["at"] -= 24000
	eq(o._status(), ["", "Working 0:24"], "read")
	var bad := make({"a": {"freeze": 400}}, {"p": ["freeze"]})
	offer(bad)
	eq([o._flash["title"], o._flash["text"]], ["Those did not fit", "You are still on what you had. Your agent has been told why."], "refused")


## Time spent on the main thread, for the report.
func suite_cost() -> void:
	for i in 40:
		Takes.dial("d%d" % i, float(i), 0, 100)
	await rest(0.5)
	var times: Array[int] = []
	for i in 200:
		var from := Time.get_ticks_usec()
		Takes._live_text(1)
		times.append(Time.get_ticks_usec() - from)
	times.sort()
	print("COST heartbeat on the main thread, 41 dials: median %d us, worst of 200 %d us" % [times[100], times[-1]])
	var start := Time.get_ticks_usec()
	for i in 100:
		Takes._read_round()
	print("COST poll: %d us" % ((Time.get_ticks_usec() - start) / 100.0))
	start = Time.get_ticks_usec()
	for i in 100000:
		Takes.value("d7")
	print("COST value(): %.2f us" % ((Time.get_ticks_usec() - start) / 100000.0))
	var crowd: Array[Node2D] = []
	for i in 500:
		crowd.append(Node2D.new())
	start = Time.get_ticks_usec()
	for one in crowd:
		Takes.bind("turn", one, "rotation")
	print("COST bind(), 500 objects on one dial: %.1f us each" % ((Time.get_ticks_usec() - start) / 500.0))
	start = Time.get_ticks_usec()
	for i in 20:
		Takes._sync()
	print("COST looking at 500 bound objects: %d us" % ((Time.get_ticks_usec() - start) / 20.0))
	for one in crowd:
		one.free()
	start = Time.get_ticks_usec()
	Takes._sync()
	print("COST forgetting them: %d us" % (Time.get_ticks_usec() - start))
	overlay_round()
	start = Time.get_ticks_usec()
	for i in 100000:
		Takes._overlay._follow_window()
	print("COST overlay per frame: %.2f us" % ((Time.get_ticks_usec() - start) / 100000.0))
	key(KEY_BACKSLASH)
	start = Time.get_ticks_usec()
	for i in 100:
		Takes._overlay._render()
	print("COST laying out the panel: %d us" % ((Time.get_ticks_usec() - start) / 100.0))
