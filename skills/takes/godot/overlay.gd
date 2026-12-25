extends Node
## What the player sees of Takes: a pill while playing and a panel on request. takes.gd creates it.
##
## It draws into a viewport of its own, so the game's theme, stretch settings and focus stay out of it, and it reads
## input before the game does. Per frame it only checks the window size. It redraws when something changes.
## Sizes are written for a window under 1200 pixels high and multiplied for larger ones.

const Runtime := preload("takes.gd")

const BOX := Color("14181a")
const EDGE := Color("6b7679")
const TEXT := Color.WHITE
const DIM := Color("bcc4c6")
const LINE := Color("98a3a6")
const RULE := Color("3a4346")
const LIT := Color("2b3437")
const HUE := {"A": Color("ffc53d"), "B": Color("5cc8ff"), "C": Color("ff8f7a"), "D": Color("8ee07a")}
const SHAPED := {"\\": KEY_BACKSLASH, "[": KEY_BRACKETLEFT, "]": KEY_BRACKETRIGHT}
const LAYER := 1000000

enum Weight { NORMAL, SEMIBOLD, BOLD, BLACK }


## A list of rectangles, lines of text and places to click, measured from the corner of the box.
class Sheet:
	var ops: Array[Dictionary] = []
	var hits: Array[Dictionary] = []

	func box(area: Rect2, color: Color) -> void:
		ops.append({"area": area, "color": color, "edge": 0.0})

	func edge(area: Rect2, color: Color, width: float = 1.0) -> void:
		ops.append({"area": area, "color": color, "edge": width})

	func words(what: RefCounted, at: Vector2, color: Color, row: int = -1) -> void:
		ops.append({"words": what, "at": at, "color": color, "row": row})

	func hit(area: Rect2, act: String, arg: String = "", stop: String = "") -> void:
		hits.append({"area": area, "act": act, "arg": arg, "stop": stop})

	func add(other: Sheet, down: float) -> void:
		for op in other.ops:
			if op.has("area"):
				op["area"].position.y += down
			else:
				op["at"].y += down
			ops.append(op)
		for h in other.hits:
			h["area"].position.y += down
			hits.append(h)


var _takes: Runtime
var _root: Window
var _view := SubViewport.new()
var _face := Control.new()
var _clip := Control.new()
var _note := LineEdit.new()
var _layer := CanvasLayer.new()
var _stamp := Node2D.new()
var _full: SubViewport # Only for the Compatibility renderer with viewport stretch
var _fonts: Array[Font] = []

var _dock := "tr"
var _keys := {"next": KEY_BRACKETRIGHT, "previous": KEY_BRACKETLEFT, "panel": KEY_BACKSLASH, "replay": KEY_BACKSPACE}
var _pad_key := JOY_BUTTON_BACK

# Where things are. Everything but _origin and _spot is in unscaled units.
var _scale := 1.0
var _area := Vector2(1280, 720)
var _seen_size := Vector2i.ZERO
var _seen_stretch := Transform2D()
var _origin := Vector2.ZERO # Pixels. Black bars push the game away from the window's corner.
var _spot := Vector2.ZERO # Pixels
var _size := Vector2(100, 32)
var _fixed := Sheet.new()
var _middle := Sheet.new()
var _window := Rect2() # The part of the box that scrolls
var _tall := 0.0
var _scroll := 0.0
var _note_area := Rect2()
var _note_scrolls := false

var _open := false
var _captured := false
var _at := "" # What the keyboard is on: part:<id>, replay, blind, note, send, use, none ...
var _page := "mix" # mix, reveal or receipt
var _flash := {} # title, text, sub, until
var _message := {} # at, text
var _lesson := true
var _did := {"switch": 0, "panel": 0, "replay": 0, "keep": 0, "mix": 0} # A hint goes away once its key was used.
var _was_blind := false
var _touch := OS.has_feature("mobile")
var _hover := ""
var _shown_clock := ""

var _was_paused := false
var _old_mouse := Input.MOUSE_MODE_VISIBLE
var _old_focus: Control
var _resuming := false
var _wait_for := "" # The key or button that closed the panel. The game goes on once it is up.
var _cause := ""
var _device := 0
var _eaten := {}
var _pad_held := false
var _pressing := false
var _finger := 0
var _shutting := false # This press closed the panel, so nothing else may come of it.
var _press_at := Vector2.ZERO
var _press_scroll := 0.0
var _dragged := false
var _muted := false
var _mute_was := false


# ---------- For takes.gd

func configure(options: Dictionary) -> void:
	_dock = options.get("dock", _dock)
	_pad_key = options.get("pad", _pad_key)
	_keys.merge(options.get("keys", {}), true)
	if is_inside_tree():
		_render()


func busy() -> bool:
	return _captured or _resuming or _pad_held or _pressing


## The panel has the keyboard. It can also stay open beside the running game.
func has_keyboard() -> bool:
	return _captured


## Four times a second.
func tick() -> void:
	var old: bool = not _flash.is_empty() and Time.get_ticks_msec() > _flash["until"]
	if old:
		_flash = {}
	if old or _shown_clock != _clock():
		_render()


# ---------- Setting up

func _ready() -> void:
	_takes = get_parent()
	_root = get_tree().root
	for weight: int in [400, 600, 700, 800]:
		var font := SystemFont.new()
		font.font_names = PackedStringArray(["Segoe UI", "SF Pro Text", "Roboto", "Noto Sans", "Helvetica Neue", "Arial", "sans-serif"])
		font.font_weight = weight
		_fonts.append(font)

	_view.disable_3d = true
	_view.size = Vector2i(2, 2)
	add_child(_view)
	_view.add_child(_face)
	_face.draw.connect(func() -> void: _paint(_face, _fixed, Vector2.ZERO))
	_clip.clip_contents = true
	_clip.draw.connect(func() -> void: _paint(_clip, _middle, -_window.position - Vector2(0, _scroll)))
	_face.add_child(_clip)
	for control: Control in [_face, _clip]:
		control.mouse_filter = Control.MOUSE_FILTER_IGNORE

	_note.max_length = 500
	_note.context_menu_enabled = false
	_note.caret_blink = true
	_note.add_theme_font_override("font", _fonts[Weight.NORMAL])
	for state: String in ["normal", "focus", "read_only"]:
		_note.add_theme_stylebox_override(state, StyleBoxEmpty.new())
	for part: String in ["font_color", "font_selected_color", "caret_color"]:
		_note.add_theme_color_override(part, BOX)
	_note.add_theme_color_override("font_placeholder_color", Color("596467"))
	_note.add_theme_color_override("selection_color", HUE["B"])
	_note.add_theme_color_override("font_outline_color", Color.TRANSPARENT)
	_note.add_theme_constant_override("outline_size", 0)
	_note.add_theme_constant_override("caret_width", 1)
	_note.add_theme_constant_override("minimum_character_width", 0)
	_note.text_changed.connect(func(_new: String) -> void: _render())
	_note.draw.connect(_place_ime)
	_face.add_child(_note)

	_layer.layer = LAYER
	add_child(_layer)
	_stamp.draw.connect(func() -> void: _stamp.draw_texture_rect(_view.get_texture(), Rect2(_spot, _view.size), false))
	_layer.add_child(_stamp)

	# The signal comes before any node in the game sees the event.
	_root.window_input.connect(_on_input)
	RenderingServer.frame_pre_draw.connect(_follow_window)
	_takes.changed.connect(_heard)
	_render()


func _exit_tree() -> void:
	_resuming = _resuming or _captured
	_captured = false
	_resume()
	_unmute()
	if _root.window_input.is_connected(_on_input):
		_root.window_input.disconnect(_on_input)
		RenderingServer.frame_pre_draw.disconnect(_follow_window)
		_takes.changed.disconnect(_heard)
	if _full != null:
		RenderingServer.viewport_set_parent_viewport(_root.get_viewport_rid(), RID())
		_attach(_root, Rect2(_origin, _area * _scale))


# ---------- What happened, in words

func _heard(what: StringName) -> void:
	match what:
		&"round":
			var count := (_takes.loaded["takes"] as Array).size()
			_page = "mix"
			if not (_captured and _at == "note"):
				_at = "" # Whoever is typing goes on typing.
			_message = {}
			_was_blind = false
			_say("1 version to try" if count == 1 else "%d versions to try" % count, _why(), "Your game is the same until you switch.", 9.0)
		&"refused":
			_say("Those did not fit", "You are still on what you had. Your agent has been told why.", "", 7.0)
		&"restart":
			_say("New versions are ready", _restart(), "", 9.0)
		&"empty":
			_say("Nothing to switch yet", "%s and say what feels wrong." % ("Tap here" if _touch else "Press " + _label("panel")), "", 3.5)
		&"take":
			_switched()
			var kept := _takes._kept().size()
			var text: String = _takes.here()["say"]
			if _aside():
				text = "The game exactly as it was. Your kept %s back when you switch." % ("part comes" if kept == 1 else "parts come")
			elif _takes._part_ids().all(func(id: String) -> bool: return not _takes.part(id)["can_keep"] or _takes.part(id)["kept"]):
				text = "Every part is kept, so nothing changes. Release one first."
			_say("", text, "", 1.8 if _did["panel"] else 3.6)
		&"blind":
			_heard_blind()
		&"sent":
			_flash = {}
			_note.text = ""
			if _takes.sent["reply"]["action"] == "more":
				_page = "mix"
				_at = ""
				_close()
			else:
				_page = "receipt"
				_at = "first"
	_render()


func _heard_blind() -> void:
	var blind := not _takes.blind_state().is_empty()
	if blind and not _was_blind:
		_at = ""
		_say("", "The names are hidden. One of these is the original.", _left_out(), 7.0)
		_was_blind = true
		_close()
	elif blind:
		_switched()
		_say("", "", "", 1.8)
	elif _was_blind:
		_flash = {}
		_page = "mix" if _takes.reveal.is_empty() else "reveal"
		_at = "" if _takes.reveal.is_empty() else "first"
	_was_blind = blind


func _switched() -> void:
	_did["switch"] += 1
	_did["mix"] += 1 if not _takes._kept().is_empty() and _takes.current != Runtime.ORIGINAL else 0
	_page = "mix"
	_message = {}
	_lesson = _did["keep"] == 0


func _say(title: String, text: String, sub: String, seconds: float) -> void:
	_flash = {"title": title, "text": text, "sub": sub, "until": Time.get_ticks_msec() + int(seconds * 1000)}


## What just happened to a part. It stays above the parts until they move on.
func _tell(id: String, text: String) -> void:
	_did["keep"] += 1
	_lesson = false
	_message = {"at": "part:" + id, "text": text}
	_stop_at("part:" + id)


func _why() -> String:
	return "" if _takes._text(_takes.loaded, "ask").is_empty() else "For: " + _takes.loaded["ask"]


func _restart() -> String:
	return "Stop and start the game to load them." + (" You come back to your own mix." if _takes.pending_base() else "")


func _left_out() -> String:
	var full: Array[String] = []
	var twins: Array[String] = []
	for o: Dictionary in _takes.blind_state()["out"]:
		if o["twin"] == "":
			full.append(o["name"])
		else:
			twins.append("%s, the same as %s" % [o["name"], "your mix" if o["twin"] == "Your mix" else o["twin"]])
	var says: Array[String] = []
	if not full.is_empty():
		says.append("Left out: %s. Four is the most." % " and ".join(full))
	if not twins.is_empty():
		says.append("Left out: %s." % ". ".join(twins))
	return " ".join(says)


func _aside() -> bool:
	return _takes.current == Runtime.ORIGINAL and _takes.blind_state().is_empty() and not _takes._kept().is_empty()


func _action_sent() -> String:
	return "" if _takes.sent.is_empty() else _takes.sent["reply"]["action"]


func _clock() -> String:
	if _action_sent() != "more":
		return ""
	var seconds := floori((Time.get_ticks_msec() - _takes.sent["at"]) / 1000.0)
	return "%d:%02d" % [floori(seconds / 60.0), seconds % 60]


# ---------- Actions

func _act(what: String, arg: String = "") -> void:
	match what:
		"next": _takes.next()
		"previous": _takes.previous()
		"go": _takes.go(arg)
		"mystery": _takes.blind_go(int(arg))
		"panel":
			if _open and _captured:
				_close()
			else:
				_show()
		"close": _close()
		"stop": _stop_at(arg)
		"keep":
			_toggle(arg)
		"less", "more":
			if _takes.less(arg) if what == "less" else _takes.more(arg):
				var state := _takes.part(arg)
				var amount: String = ["Much less", "A bit less", "Back to how it came", "A bit more", "Much more"][Runtime.AMOUNTS.find(state["amount"])]
				var feel := ("Tap Replay" if _takes.has_moment() else "Close this") if _touch else "Press " + _label("replay" if _takes.has_moment() else "panel")
				_tell(arg, "%s, kept from %s. %s to feel it." % [amount, _takes.slot(state["kept_from"])["name"], feel])
		"replay":
			if _takes.has_moment():
				_did["replay"] += 1
				_takes.replay()
				_close()
		"blind": _takes.blind_start()
		"pick": _takes.blind_pick()
		"names":
			_takes.blind_stop()
		"write":
			_page = "mix"
			_stop_at("note")
		"send": _takes.answer("more", _note.text)
		"use", "none": _takes.answer(what, _note.text)
		"play":
			_page = "mix"
			_close()
		"copy":
			DisplayServer.clipboard_set(JSON.stringify(_takes.sent["reply"], "  ", false))
			_message = {"at": "copy", "text": "Copied. Paste it to your agent."}
			_stop_at("copy")
	_render()


func _toggle(id: String) -> void:
	var state := _takes.part(id)
	var title: String = _part(id)["name"]
	if state["kept"]:
		if _takes.release(id):
			_tell(id, "Released. %s changes with the version again." % title)
		return
	if not _takes.keep(id):
		return
	var term := _takes._text(_part(id), "term")
	var text := "Kept from %s." % _takes.slot(_takes.current)["name"]
	if not term.is_empty():
		text += " The word for this is %s." % term
	if _did["mix"] == 0 and _takes.current != Runtime.ORIGINAL:
		text += " Now pick another letter to change the rest." if _touch else " Now press %s to change the rest." % _label("next")
	_tell(id, text)


func _part(id: String) -> Dictionary:
	for p: Dictionary in _takes.loaded.get("parts", []):
		if p["id"] == id:
			return p
	return {}


func _show() -> void:
	_takes._count() # Play time up to here
	if not _open:
		_did["panel"] += 1
		_message = {}
		_flash = {}
		_lesson = _did["keep"] == 0
		if _page == "receipt":
			_page = "mix"
	_open = true
	_capture(true)


func _close() -> void:
	_takes._count()
	_open = false
	_capture(false)


## While the panel has the keyboard the game is paused, so games that poll Input do not hear it either.
func _capture(on: bool) -> void:
	if on == _captured:
		return
	_takes._count()
	_captured = on
	if on:
		if not _resuming:
			_was_paused = get_tree().paused
			_old_mouse = Input.mouse_mode
			_old_focus = _root.gui_get_focus_owner()
			_takes.rest(true)
		_resuming = false
		get_tree().paused = true
		if Input.mouse_mode in [Input.MOUSE_MODE_CAPTURED, Input.MOUSE_MODE_HIDDEN, Input.MOUSE_MODE_CONFINED_HIDDEN]:
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
		return
	_note.release_focus()
	_resuming = true
	_wait_for = _cause
	if _cause.is_empty():
		_resume()
	else:
		_wait_up() # The game must not see this Enter or B as its own.


## A release that never arrives, as when the window loses focus, must not leave the game paused.
func _wait_up() -> void:
	if not _resuming or _captured:
		return
	var code := int(_wait_for.substr(3))
	var down := Input.is_physical_key_pressed(code as Key) or Input.is_key_pressed(code as Key)
	if _wait_for.begins_with("pad"):
		down = Input.is_joy_button_pressed(_device, code as JoyButton)
	elif _wait_for == "touch":
		down = _pressing
	elif _wait_for == "click":
		down = _pressing and Input.is_mouse_button_pressed(MOUSE_BUTTON_LEFT)
	if down:
		get_tree().create_timer(0.05, true, false, true).timeout.connect(_wait_up)
	else:
		_resume()


func _resume() -> void:
	if not _resuming or _captured:
		return
	_resuming = false
	if _shutting:
		_shutting = false
		_pressing = false
	_takes._count()
	if get_tree().paused:
		get_tree().paused = _was_paused
	_takes.rest(false) # After the game's own pause hooks
	if _old_mouse != Input.MOUSE_MODE_VISIBLE and Input.mouse_mode == Input.MOUSE_MODE_VISIBLE:
		Input.mouse_mode = _old_mouse
	if is_instance_valid(_old_focus) and _old_focus.is_inside_tree() and _old_focus.is_visible_in_tree() and _root.gui_get_focus_owner() == null:
		_old_focus.grab_focus()
	_old_focus = null


# ---------- Input, before the game gets it

func _on_input(event: InputEvent) -> void:
	_unmute()
	if _handle(event):
		_mute_was = _root.gui_disable_input
		_root.gui_disable_input = true
		_muted = true
		_unmute.call_deferred()


func _unmute() -> void:
	if _muted:
		_muted = false
		_root.gui_disable_input = _mute_was


## True when the game must not get this event.
func _handle(event: InputEvent) -> bool:
	if event is InputEventKey:
		var key := event as InputEventKey
		var code := key.physical_keycode if key.physical_keycode != KEY_NONE else key.keycode
		if not key.pressed:
			if _resuming and _wait_for == "key%d" % code:
				_resume()
			return _eaten.erase(code)
		# A key held down repeats. Only a key that was pressed in the panel may repeat in it.
		if key.echo and not (_captured and _eaten.get(code, false)):
			return _captured or _eaten.has(code)
		var inside := _captured
		_cause = "key%d" % code
		var taken := _press_key(key, code)
		_cause = ""
		if taken:
			_eaten[code] = inside
		return taken
	if event is InputEventJoypadButton:
		_cause = "pad%d" % (event as InputEventJoypadButton).button_index
		_device = event.device
		var taken := _press_pad(event as InputEventJoypadButton)
		_cause = ""
		return taken
	if event is InputEventJoypadMotion:
		return _captured
	if event is InputEventScreenTouch or event is InputEventScreenDrag:
		if event.device == InputEvent.DEVICE_ID_EMULATION:
			return _mouse_shows() and _copied(event) # The click itself does the work.
		return _pointer(event, true)
	if event is InputEventMouse:
		if event.device == InputEvent.DEVICE_ID_EMULATION:
			return _copied(event) # The touch itself does the work.
		return _pointer(event, false)
	return false


## The printed character counts first, then the place on the keyboard.
func _action(key: InputEventKey, code: int) -> String:
	var plain := not (key.ctrl_pressed or key.alt_pressed or key.meta_pressed)
	var printed: int = SHAPED.get(String.chr(key.unicode), KEY_NONE) if key.unicode > 0 else KEY_NONE
	var altgr := key.alt_pressed and not key.meta_pressed and (key.ctrl_pressed or code != printed)
	if printed != KEY_NONE and (plain or altgr) and _keys.values().has(printed):
		return _keys.find_key(printed)
	return _keys.find_key(code) if plain and _keys.values().has(code) else ""


func _press_key(key: InputEventKey, code: int) -> bool:
	var enter := code == KEY_ENTER or code == KEY_KP_ENTER
	var chord := key.ctrl_pressed or key.alt_pressed or key.meta_pressed
	if _captured and _at == "note":
		if chord or DisplayServer.has_feature(DisplayServer.FEATURE_IME) and not DisplayServer.ime_get_text().is_empty():
			_type(key)
		elif enter:
			if not key.echo and (not _note.text.strip_edges().is_empty() or not _takes.loaded.is_empty()):
				_act("send")
		elif code == KEY_ESCAPE:
			_act("close")
		elif code == KEY_UP or code == KEY_TAB and key.shift_pressed:
			_move(-1)
		elif code == KEY_DOWN or code == KEY_TAB:
			_move(1)
		else:
			_type(key) # Every character is text here, also ] and \.
		return true

	var action := _action(key, code)
	if not _captured:
		if action.is_empty() or action == "replay" and not _takes.has_moment() or _game_is_typing():
			return false
		if not key.echo:
			_act(action)
		return true
	if action == "panel" or code == KEY_ESCAPE:
		if not key.echo:
			_act("close")
		return true
	if not action.is_empty():
		if not key.echo:
			_act(action)
		return true
	if chord:
		return true

	var part := _at.trim_prefix("part:") if _at.begins_with("part:") else ""
	var blind := not _takes.blind_state().is_empty()
	var letter := String.chr(key.unicode).to_upper() if key.unicode > 32 else OS.get_keycode_string(code)
	if not blind:
		for s in _takes.slots():
			if s["letter"] == letter and not _takes.loaded.is_empty():
				_act("go", s["id"])
				return true
	var number := code - KEY_1 if code >= KEY_1 and code <= KEY_6 else code - KEY_KP_1 if code >= KEY_KP_1 and code <= KEY_KP_6 else -1
	if number >= 0:
		var ids := _takes._part_ids()
		if blind:
			_act("mystery", str(number))
		elif _page == "mix" and number < ids.size():
			_stop_at("part:" + ids[number])
			_act("keep", ids[number])
		return true
	match code:
		KEY_DOWN: _move(1)
		KEY_UP: _move(-1)
		KEY_TAB: _move(-1 if key.shift_pressed else 1)
		KEY_LEFT: _turn(part, -1)
		KEY_RIGHT: _turn(part, 1)
		KEY_SPACE when not key.echo: _press_stop(part)
		KEY_ENTER, KEY_KP_ENTER when not key.echo:
			if part.is_empty():
				_press_stop("")
			else:
				_stop_at("note")
	_render()
	return true


## The game's own text fields can also be in a window or a viewport of their own.
func _game_is_typing() -> bool:
	for view: Viewport in [_root] + _root.find_children("*", "Viewport", true, false):
		var field := view.gui_get_focus_owner()
		if view == _view or not (field is LineEdit or field is TextEdit) or not field.get("editable") or not field.is_visible_in_tree():
			continue
		var frame := view.get_parent()
		if view is Window and (view as Window).visible or not view is Window and not (frame is CanvasItem and not (frame as CanvasItem).is_visible_in_tree()):
			return true
	return false


func _press_pad(event: InputEventJoypadButton) -> bool:
	var button := event.button_index
	if button == _pad_key:
		_pad_held = event.pressed
		return _captured
	if not event.pressed:
		if _resuming and _wait_for == _cause:
			_resume()
		return _eaten.erase(_cause) or _captured
	if not _pad_held and not _captured:
		return false
	var part := _at.trim_prefix("part:") if _at.begins_with("part:") else ""
	if _pad_held:
		match button:
			JOY_BUTTON_DPAD_RIGHT: _act("next")
			JOY_BUTTON_DPAD_LEFT: _act("previous")
			JOY_BUTTON_DPAD_DOWN: _act("panel")
			JOY_BUTTON_DPAD_UP: _act("replay")
			_: return _captured
	else:
		match button:
			JOY_BUTTON_DPAD_DOWN: _move(1)
			JOY_BUTTON_DPAD_UP: _move(-1)
			JOY_BUTTON_DPAD_LEFT: _turn(part, -1)
			JOY_BUTTON_DPAD_RIGHT: _turn(part, 1)
			JOY_BUTTON_A: _press_stop(part)
			JOY_BUTTON_B: _act("close")
		_render()
	_eaten[_cause] = true
	return true


func _turn(part: String, by: int) -> void:
	if part.is_empty():
		_move(by)
	else:
		_act("less" if by < 0 else "more", part)


func _press_stop(part: String) -> void:
	if not part.is_empty():
		_act("keep", part)
		return
	for h in _hits():
		if h["stop"] == _at and h["act"] != "stop":
			_act(h["act"], h["arg"])
			return


func _hits() -> Array[Dictionary]:
	return _fixed.hits + _middle.hits


## Everything the arrow keys visit, from top to bottom.
func _stops() -> Array[String]:
	var found := _hits().filter(func(h: Dictionary) -> bool: return h["stop"] != "")
	found.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var from: Vector2 = a["area"].position
		var to: Vector2 = b["area"].position
		return from.x < to.x if absf(from.y - to.y) < 1.0 else from.y < to.y)
	# Until it is scrolled, the middle can reach below the fixed answers. It still comes first.
	var ids: Array[String] = []
	for inside: bool in [true, false]:
		for h: Dictionary in found:
			if (h in _middle.hits) == inside:
				ids.append(h["stop"])
	return ids


func _move(by: int) -> void:
	var ids := _stops()
	if not ids.is_empty():
		_stop_at(ids[posmod(ids.find(_at) + by, ids.size())])


func _stop_at(id: String) -> void:
	if id != _at and _message.get("at", id) != id:
		_message = {}
	if id != _at and _at != "":
		_lesson = false
	_at = id
	for h in _middle.hits:
		if h["stop"] == id:
			_scroll = clampf(_scroll, h["area"].end.y - _window.end.y, h["area"].position.y - _window.position.y)
	_render()


func _type(event: InputEvent) -> void:
	_view.push_input(event, true)
	_render()


## The composition window belongs at the caret, not at the corner of our own viewport.
func _place_ime() -> void:
	if _captured and _at == "note" and DisplayServer.has_feature(DisplayServer.FEATURE_IME):
		var before := _note.text.left(_note.caret_column)
		var x := _fonts[Weight.NORMAL].get_string_size(before, HORIZONTAL_ALIGNMENT_LEFT, -1, _note.get_theme_font_size("font_size")).x
		var at := _origin + _spot + _note.get_global_rect().position + Vector2(minf(x, _note.size.x), _note.size.y)
		DisplayServer.window_set_ime_position(Vector2i(at), _root.get_window_id())


# ---------- Mouse and touch

func _local(at: Vector2) -> Vector2:
	return (at - _origin - _spot) / _scale


func _over(at: Vector2) -> bool:
	return Rect2(Vector2.ZERO, _size).has_point(at)


func _hit_at(at: Vector2) -> Dictionary:
	var inside := _window.has_point(at)
	var from := _middle.hits if inside else _fixed.hits
	var spot := at + Vector2(0, _scroll) if inside else at
	for i in range(from.size() - 1, -1, -1):
		if (from[i]["area"] as Rect2).has_point(spot):
			return from[i]
	return {}


## Godot can make a click of a touch and a touch of a click. The copy comes first and goes the way of its source.
func _copied(event: InputEvent) -> bool:
	return _pressing or _over(_local(event.get("position"))) or _open and _narrow()


func _pointer(event: InputEvent, touch: bool) -> bool:
	var at := _local(event.get("position"))
	var over := _over(at)
	if touch and _pressing and event.get("index") != _finger:
		return over # Another finger, perhaps on the game's own stick.
	if event is InputEventScreenDrag and not _pressing:
		return false
	if event is InputEventScreenDrag or event is InputEventMouseMotion:
		if _pressing and touch and absf(at.y - _press_at.y) > 8.0:
			_dragged = true
			_scroll = _press_scroll + _press_at.y - at.y
			_render()
		var hit := _hit_at(at) if over and not touch and _mouse_shows() else {}
		var hover: String = "" if hit.is_empty() else hit["act"] + ":" + hit["arg"]
		if hover != _hover:
			_hover = hover
			_render()
		if _captured and _at == "note" and not touch:
			_point_note(event, at)
		return _pressing or over and _open and _mouse_shows() # A captured mouse is looking around, wherever it is.
	if not touch:
		if not _mouse_shows():
			return false # The game holds the mouse, so there is no pointer to click with.
		var button := event as InputEventMouseButton
		if button.button_index == MOUSE_BUTTON_WHEEL_UP or button.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			if over and _open and button.pressed:
				_scroll += 42.0 if button.button_index == MOUSE_BUTTON_WHEEL_DOWN else -42.0
				_render()
			return over and _open
		if button.button_index != MOUSE_BUTTON_LEFT:
			return over
	elif not _touch and over:
		_touch = true
		_render()
	var pressed: bool = event.get("pressed")
	if pressed and not over:
		if not _open:
			return false
		var closes := _narrow()
		if closes:
			# The panel fills the window, so this press is about the panel and not a shot. The game goes on once it is up.
			_pressing = true
			_shutting = true
			_finger = event.get("index") if touch else 0
			_cause = "touch" if touch else "click"
			_close()
			_cause = ""
		else:
			_capture(false) # The game has the keyboard again. The panel stays, to turn a part and swing.
		_render()
		return closes
	if pressed:
		_pressing = true
		_finger = event.get("index") if touch else 0
		_dragged = false
		_press_at = at
		_press_scroll = _scroll
		if _open:
			_capture(true)
			if _hit_at(at).get("stop", "") == "note":
				_stop_at("note")
				_point_note(event, at)
		_render()
		return true
	if not _pressing:
		return false
	_pressing = false
	if _shutting:
		_shutting = false
		_resume()
		return true
	if _captured and _at == "note":
		_point_note(event, at)
	var up := _hit_at(at)
	if not _dragged and over and not up.is_empty() and up == _hit_at(_press_at):
		_act(up["act"], up["arg"])
	return true


func _mouse_shows() -> bool:
	return Input.mouse_mode in [Input.MOUSE_MODE_VISIBLE, Input.MOUSE_MODE_CONFINED]


func _point_note(event: InputEvent, at: Vector2) -> void:
	var copy: InputEvent = event.duplicate()
	copy.set("position", at * _scale + Vector2.ONE)
	copy.set("global_position", at * _scale + Vector2.ONE)
	_view.push_input(copy, true)


# ---------- Drawing

func _narrow() -> bool:
	return _area.x <= 520.0


func _short() -> bool:
	return _area.y <= 480.0 and not _narrow()


func _label(action: String) -> String:
	var code: int = _keys[action]
	if code == KEY_BACKSPACE:
		return "Bksp"
	for way: String in ["keyboard_get_label_from_physical", "keyboard_get_keycode_from_physical"]:
		if DisplayServer.has_method(way) and DisplayServer.get_name() != "headless":
			var printed: int = DisplayServer.call(way, code)
			if printed > 32 and printed < KEY_SPECIAL:
				return String.chr(printed)
	return String.chr(code) if code > 32 and code < KEY_SPECIAL else OS.get_keycode_string(code)


## Window.size_changed stays silent when only the scale or the black bars change.
func _follow_window() -> void:
	if _root.size != _seen_size or _root.get_final_transform() != _seen_stretch:
		_render.call_deferred() # This frame is being drawn. A redraw asked for now would get lost.


func _render() -> void:
	if _takes == null or not is_inside_tree():
		return
	# The size of the game's picture in real pixels, whatever the stretch settings make of it.
	var stretch := _root.get_final_transform()
	_seen_stretch = stretch
	_seen_size = _root.size
	_origin = stretch.origin
	_scale = 1.0 if _root.size.y < 1200 else 1.5 if _root.size.y < 1800 else 2.0
	_area = (_root.get_visible_rect().size * stretch.get_scale() / _scale).max(Vector2(200, 100))
	_shown_clock = _clock()
	_fixed = Sheet.new()
	_middle = Sheet.new()
	_window = Rect2()
	_note_area = Rect2()
	_note_scrolls = false
	var sheet := false
	if _open:
		sheet = _narrow()
		_build_panel()
	else:
		_build_pill()

	var gap := Vector2(16, 16)
	if sheet:
		gap = Vector2.ZERO
	elif _open and _short():
		gap.y = 4.0
	elif _narrow():
		gap = Vector2(10, 10)
	var low := sheet or _dock.begins_with("b") and not (_open and _short())
	var place := Vector2(gap.x if _dock.ends_with("l") or sheet else _area.x - gap.x - _size.x, _area.y - gap.y - _size.y if low else gap.y)
	_spot = (place * _scale).round() - Vector2.ONE

	var pixels := Vector2i((_size * _scale).round()) + Vector2i(2, 2)
	if _view.size != pixels:
		_view.size = pixels
	_face.position = Vector2.ONE
	_face.size = Vector2(pixels - Vector2i(2, 2))
	_clip.position = (_window.position * _scale).round()
	_clip.size = (_window.end * _scale).round() - _clip.position
	_place_note()
	_face.queue_redraw()
	_clip.queue_redraw()
	_show_on_screen(stretch)


func _place_note() -> void:
	var home := _clip if _note_scrolls else _face
	if _note.get_parent() != home:
		_note.reparent(home, false)
	_note.visible = _note_area.has_area()
	var size := roundi((16 if _touch else 14) * _scale)
	if _note.get_theme_font_size("font_size") != size:
		_note.add_theme_font_size_override("font_size", size)
	var corner := _note_area.position - (_window.position + Vector2(0, _scroll) if _note_scrolls else Vector2.ZERO)
	_note.position = (corner * _scale).round()
	_note.size = (_note_area.size * _scale).round()
	var typing := _captured and _open and _at == "note" and _note.visible
	if typing and not _note.has_focus():
		_note.grab_focus()
		if _note.has_method("edit"):
			_note.call("edit") # Since 4.4 focus alone does not start typing.
		_note.caret_column = _note.text.length()
	elif not typing and _note.has_focus():
		_note.release_focus()


## Normally the box is one more picture on a layer above the game, with the stretch undone. When the game is stretched
## as a small picture that layer would be as coarse as the game, so the box goes to the screen by itself.
func _show_on_screen(stretch: Transform2D) -> void:
	var coarse := _root.content_scale_mode == Window.CONTENT_SCALE_MODE_VIEWPORT and DisplayServer.get_name() != "headless"
	_view.render_target_update_mode = SubViewport.UPDATE_ALWAYS if _captured or coarse else SubViewport.UPDATE_ONCE
	_layer.visible = not coarse
	if not coarse:
		_layer.transform = Transform2D(0.0, Vector2.ONE / stretch.get_scale(), 0.0, Vector2.ZERO)
		_stamp.queue_redraw()
		return
	if RenderingServer.get_rendering_device() != null:
		RenderingServer.viewport_set_parent_viewport(_view.get_viewport_rid(), RID()) # Drawn after the game
		_attach(_view, Rect2(_origin + _spot, _view.size))
		return
	# The Compatibility renderer puts one picture on the screen, so the game and the box are joined first.
	if _full == null:
		_full = SubViewport.new()
		_full.disable_3d = true
		_full.render_target_update_mode = SubViewport.UPDATE_ALWAYS
		add_child(_full)
		var canvas := Node2D.new()
		canvas.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
		canvas.draw.connect(func() -> void:
			canvas.draw_rect(Rect2(Vector2.ZERO, _full.size), Color.BLACK)
			canvas.draw_texture_rect(_root.get_texture(), Rect2(_origin, _area * _scale), false)
			canvas.draw_texture_rect(_view.get_texture(), Rect2(_origin + _spot, _view.size), false))
		_full.add_child(canvas)
		RenderingServer.viewport_set_parent_viewport(_full.get_viewport_rid(), RID())
		RenderingServer.viewport_set_parent_viewport(_root.get_viewport_rid(), _full.get_viewport_rid())
		RenderingServer.viewport_set_parent_viewport(_view.get_viewport_rid(), _full.get_viewport_rid())
	_full.size = _root.size
	(_full.get_child(0) as Node2D).queue_redraw()
	RenderingServer.viewport_attach_to_screen(_root.get_viewport_rid(), Rect2(), DisplayServer.INVALID_WINDOW_ID)
	_attach(_full, Rect2(Vector2.ZERO, _root.size))


func _attach(view: Viewport, area: Rect2) -> void:
	RenderingServer.viewport_attach_to_screen(view.get_viewport_rid(), area, _root.get_window_id())


func _paint(on: Control, sheet: Sheet, from: Vector2) -> void:
	if on == _face:
		on.draw_rect(Rect2(-Vector2.ONE, on.size + Vector2(2, 2)), Color.BLACK)
	for op in sheet.ops:
		if op.has("words"):
			var at: Vector2 = ((op["at"] + from) * _scale).round()
			if op["row"] < 0:
				(op["words"] as TextLine).draw(on.get_canvas_item(), at, op["color"])
			else:
				(op["words"] as TextParagraph).draw_line(on.get_canvas_item(), at, op["row"], op["color"])
			continue
		var area := Rect2(((op["area"].position + from) * _scale).round(), Vector2.ZERO)
		area.end = ((op["area"].end + from) * _scale).round()
		if op["edge"] == 0.0:
			on.draw_rect(area, op["color"])
			continue
		var w := maxf(1.0, roundf(op["edge"] * _scale))
		on.draw_rect(Rect2(area.position, Vector2(area.size.x, w)), op["color"])
		on.draw_rect(Rect2(area.position.x, area.end.y - w, area.size.x, w), op["color"])
		on.draw_rect(Rect2(area.position, Vector2(w, area.size.y)), op["color"])
		on.draw_rect(Rect2(area.end.x - w, area.position.y, w, area.size.y), op["color"])


# ---------- Text

func _line(text: String, size: int, weight: Weight, widest: float = -1.0) -> TextLine:
	var line := TextLine.new()
	line.add_string(text, _fonts[weight], roundi(size * _scale))
	if widest >= 0.0 and line.get_line_width() > widest * _scale:
		line.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
		line.width = widest * _scale
	return line


func _wide(line: TextLine) -> float:
	return ceilf(line.get_line_width() / _scale)


## One line, centred in a band. Returns its width.
func _write(on: Sheet, text: String, x: float, y: float, height: float, size: int, weight: Weight, color: Color, widest: float = -1.0) -> float:
	var line := _line(text, size, weight, widest)
	on.words(line, Vector2(x, y + (height - line.get_size().y / _scale) / 2.0), color)
	return _wide(line)


## Wrapped text. Returns the height it takes.
func _wrap(on: Sheet, text: String, x: float, y: float, width: float, size: int, row: float, color: Color, most: int = 0, lead: String = "", right: bool = false) -> float:
	if text.is_empty() and lead.is_empty():
		return 0.0
	var paragraph := TextParagraph.new()
	paragraph.width = width * _scale
	if most > 0:
		paragraph.max_lines_visible = most
		paragraph.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	if not lead.is_empty():
		paragraph.add_string(lead + " ", _fonts[Weight.BOLD], roundi(size * _scale))
	paragraph.add_string(text, _fonts[Weight.NORMAL], roundi(size * _scale))
	var rows := paragraph.get_line_count()
	if most > 0:
		rows = mini(rows, most)
	for i in rows:
		var indent := width - paragraph.get_line_width(i) / _scale if right else 0.0
		on.words(paragraph, Vector2(x + indent, y + i * row + (row - paragraph.get_line_size(i).y / _scale) / 2.0), color, i)
	return rows * row


func _key_width(label: String) -> float:
	return maxf(18.0, _wide(_line(label, 11, Weight.SEMIBOLD)) + 10.0)


## A key cap, centred on a height. Returns its width.
func _key(on: Sheet, label: String, x: float, middle: float, back: Color = BOX, front: Color = TEXT) -> float:
	var width := _key_width(label)
	var area := Rect2(x, middle - 9.0, width, 18)
	on.box(area, back)
	on.edge(area, LINE)
	var line := _line(label, 11, Weight.SEMIBOLD)
	on.words(line, Vector2(x + (width - _wide(line)) / 2.0, middle - line.get_size().y / _scale / 2.0), front)
	return width


func _chip(on: Sheet, letter: String, x: float, middle: float, width: float, height: float, size: int) -> void:
	var area := Rect2(x, middle - height / 2.0, width, height)
	on.box(area, BOX if letter == "O" else HUE.get(letter, Color.WHITE))
	if letter == "O":
		on.edge(area, DIM, 2.0)
	var line := _line(letter, size, Weight.BLACK)
	on.words(line, area.get_center() - Vector2(_wide(line), line.get_size().y / _scale) / 2.0, TEXT if letter == "O" else BOX)


func _button(on: Sheet, area: Rect2, act: String, stop: String, text: String, solid: bool = false, key: String = "") -> void:
	var lit := _hover == act + ":" and not solid
	on.box(area, Color.WHITE if solid else LIT if lit else BOX)
	on.edge(area, Color.WHITE if solid else LINE)
	var label := "" if key.is_empty() or _touch else key
	var line := _line(text, 13, Weight.SEMIBOLD, area.size.x - 12.0)
	var width := _wide(line) + (0.0 if label.is_empty() else _key_width(label) + 8.0)
	var x := area.position.x + (area.size.x - width) / 2.0
	on.words(line, Vector2(x, area.get_center().y - line.get_size().y / _scale / 2.0), BOX if solid else TEXT)
	if not label.is_empty():
		_key(on, label, x + _wide(line) + 8.0, area.get_center().y)
	if _captured and _at == stop:
		var gap := 2.0 if solid else 1.0
		on.edge(area.grow(gap + 2.0), Color.WHITE, 2.0)
	on.hit(area, act, "", stop)


## Buttons side by side in equal widths: [act, stop, text, solid, key]. Returns the height.
func _buttons(on: Sheet, x: float, y: float, width: float, all: Array) -> float:
	var height := 44.0 if _touch else 34.0
	var each := (width - 6.0 * (all.size() - 1)) / all.size()
	for i in all.size():
		var b: Array = all[i]
		_button(on, Rect2(x + i * (each + 6.0), y, each, height), b[0], b[1], b[2], b[3] if b.size() > 3 else false, b[4] if b.size() > 4 else "")
	return height


# ---------- The pill

func _hints() -> Array:
	if _touch:
		return []
	if not _takes.blind_state().is_empty():
		return [["next", "next"], ["panel", "pick this one"]]
	if _takes.fresh:
		return [["next", "try the first"]]
	var all := []
	if _did["switch"] < 3:
		all.append(["next", "next"])
	if _did["panel"] == 0:
		all.append(["panel", "keep or answer"])
	elif _did["replay"] == 0 and _takes.has_moment():
		all.append(["replay", "same moment again"])
	return all


## [key, text]. The key is empty for plain text.
func _status() -> Array:
	var kept := _takes._kept().size()
	if _takes.undelivered():
		return ["", "Not connected"]
	if not _takes.blind_state().is_empty():
		return ["", ""]
	if not _takes.needs_restart.is_empty() and _takes.sent.is_empty():
		return ["", "Restart to load"]
	if _action_sent() == "more":
		return ["", "%s %s" % ["Working" if _takes.sent["read"] else "Sent", _clock()]]
	if not _takes.sent.is_empty():
		return ["", "Sent"]
	if _takes.fresh:
		return ["", ""] if _touch else ["next", "try the first"]
	if not _takes.error.is_empty():
		return ["", "Did not fit"]
	if _takes.loaded.is_empty():
		return ["", "Ask for changes"] if _touch else ["panel", "ask for changes"]
	if kept > 0:
		return ["", "%d set aside" % kept if _aside() else "%d kept" % kept]
	if _did["panel"] == 0 and _did["switch"] > 1:
		return ["", "Tap to answer"] if _touch else ["panel", "keep or answer"]
	return ["", ""]


func _build_pill() -> void:
	var on := _fixed
	var here := _takes.here()
	var blind := _takes.blind_state()
	var card := not _flash.is_empty()
	var steps := not _takes.loaded.is_empty()
	var title: String = _flash.get("title", "")
	var status := _status()
	if not title.is_empty() or card and _takes._kept().is_empty():
		status = ["", ""]
	if title.is_empty():
		title = here["name"] if blind.is_empty() else "Mystery %d of %d" % [blind["number"], blind["count"]]
	var letter: String = here["letter"] if blind.is_empty() else "?"

	var height := 44.0 if card or _touch else 32.0
	var step := (44.0 if _touch else 36.0 if card else 28.0) if steps else 0.0
	var chip := 0.0 if letter.is_empty() else 30.0 if card else 22.0
	var widest := minf(320.0, _area.x - 20.0)
	var status_width := 0.0
	if status[1] != "":
		status_width = 17.0 + _wide(_line(status[1], 12, Weight.SEMIBOLD))
		if status[0] != "":
			status_width += _key_width(_label(status[0])) + 4.0
	var around := 2.0 + 2.0 * step + 16.0 + (chip + 8.0 if chip > 0.0 else 0.0) + status_width
	var room := maxf(30.0, widest - around)
	if _narrow() and not card and blind.is_empty():
		room = minf(room, 92.0)
	var name_line := _line(title, 16 if card else 14, Weight.BOLD if card else Weight.SEMIBOLD, room)
	_size = Vector2(widest if card else minf(widest, around + _wide(name_line)), height + 2.0)

	var bar := Rect2(1.0 + step, 1, _size.x - 2.0 - 2.0 * step, height)
	on.box(bar, LIT if _hover == "panel:" else BOX)
	on.hit(bar, "panel")
	var x := bar.position.x + 8.0
	var middle := 1.0 + height / 2.0
	if chip > 0.0:
		_chip(on, letter, x, middle, chip, chip, 18 if card else 13)
		x += chip + 8.0
	on.words(name_line, Vector2(x, middle - name_line.get_size().y / _scale / 2.0), TEXT)
	if status_width > 0.0:
		x = bar.end.x - status_width
		on.box(Rect2(x, middle - 8.0, 1, 16), EDGE)
		x += 9.0
		if status[0] != "":
			x += _key(on, _label(status[0]), x, middle) + 4.0
		_write(on, status[1], x, 1, height, 12, Weight.SEMIBOLD, TEXT)
	if steps:
		for side: Array in [["previous", "<", 1.0, bar.position.x - 1.0], ["next", ">", bar.end.x, bar.end.x]]:
			var area := Rect2(side[2], 1, step, height)
			var hot: bool = side[0] == "next" and _takes.fresh
			on.box(area, Color.WHITE if hot else LIT if _hover == side[0] + ":" else BOX)
			on.box(Rect2(side[3], 1, 1, height), RULE)
			var mark := _line(side[1], 16, Weight.BOLD)
			on.words(mark, area.get_center() - Vector2(_wide(mark), mark.get_size().y / _scale) / 2.0, BOX if hot else TEXT)
			on.hit(area, side[0])
	if card:
		_build_card(on, height + 1.0)
	on.edge(Rect2(Vector2.ZERO, _size), EDGE)


func _build_card(on: Sheet, top: float) -> void:
	var hints := _hints() if not _takes.loaded.is_empty() else []
	var text: String = _flash["text"]
	var sub: String = _flash["sub"]
	if text.is_empty() and sub.is_empty() and hints.is_empty():
		return
	var width := _size.x - 26.0
	var y := top + 10.0
	var body := Sheet.new()
	y += _wrap(body, text, 13, y, width, 13, 18, TEXT, 3)
	if not sub.is_empty():
		y += 2.0 if not text.is_empty() else 0.0
		y += _wrap(body, sub, 13, y, width, 13, 18, DIM, 3)
	if not hints.is_empty():
		y += 8.0 if not (text.is_empty() and sub.is_empty()) else 0.0
		var x := 13.0
		for h: Array in hints:
			var wide := _key_width(_label(h[0])) + 4.0 + _wide(_line(h[1], 13, Weight.NORMAL))
			if x > 13.0 and x + wide > 13.0 + width:
				x = 13.0
				y += 22.0
			var after := x + _key(body, _label(h[0]), x, y + 9.0) + 4.0
			_write(body, h[1], after, y, 18, 13, Weight.NORMAL, TEXT)
			x += wide + 14.0
		y += 18.0
	y += 10.0
	on.box(Rect2(1, top, _size.x - 2.0, y - top), BOX)
	on.box(Rect2(1, top, _size.x - 2.0, 1), RULE)
	on.add(body, 0.0)
	on.hit(Rect2(1, top, _size.x - 2.0, y - top), "panel")
	_size.y = y + 1.0


# ---------- The panel

func _build_panel() -> void:
	var width := _area.x if _narrow() else minf(360.0, _area.x - 32.0)
	var pad := 8.0 if _short() else 12.0
	var inner := width - 26.0
	var top := Sheet.new()
	var middle := Sheet.new()
	var bottom := Sheet.new()
	var top_height := _build_head(top, inner)
	var middle_height := 0.0
	var bottom_height := 0.0
	var blind := not _takes.blind_state().is_empty()
	if _page == "receipt" and not _takes.sent.is_empty():
		top_height = _build_receipt(top, top_height, inner)
	elif _page == "reveal" and not _takes.reveal.is_empty():
		top_height = _build_reveal(top, top_height, inner)
	elif blind:
		top_height = _build_blind(top, top_height, inner)
	elif _takes.loaded.is_empty():
		top_height = _build_empty(top, top_height, inner)
	else:
		top_height = _build_now(top, top_height, inner)
		middle_height = _build_parts(middle, inner)
		bottom_height = _build_answers(bottom, inner)

	var most := _area.y - 32.0
	if _narrow():
		most = _area.y * (0.84 if _area.y <= 620.0 else 0.64)
	elif _short():
		most = _area.y - 8.0
	var around := 2.0 + 2.0 * pad
	var room := most - around - top_height - bottom_height
	if room < minf(44.0, middle_height):
		# Too little height for fixed blocks, so everything scrolls together.
		top.add(middle, top_height)
		top.add(bottom, top_height + middle_height)
		middle = top
		middle_height += top_height + bottom_height
		top = Sheet.new()
		bottom = Sheet.new()
		top_height = 0.0
		bottom_height = 0.0
		room = most - around
		_note_area.position.y += middle_height
		_note_scrolls = _note_area.has_area()
	_tall = middle_height
	var shown := minf(middle_height, maxf(room, 0.0))
	_size = Vector2(width, around + top_height + shown + bottom_height)
	_window = Rect2(1, 1.0 + pad + top_height, width - 2.0, shown) if shown > 0.0 else Rect2()

	_fixed.box(Rect2(Vector2.ZERO, _size), BOX)
	_fixed.edge(Rect2(Vector2.ZERO, _size), EDGE)
	_fixed.add(top, 1.0 + pad)
	_fixed.add(bottom, 1.0 + pad + top_height + shown)
	_middle.add(middle, 1.0 + pad + top_height)
	if _note_scrolls:
		_note_area.position.y = _note_in(_middle).position.y
	elif _note_area.has_area():
		_note_area.position.y = _note_in(_fixed).position.y
	_scroll = clampf(_scroll, 0.0, maxf(0.0, _tall - shown))
	if _tall > shown + 1.0 and shown > 0.0:
		var share := shown / _tall
		_fixed.box(Rect2(width - 6.0, _window.position.y + _scroll * share, 4, shown * share), EDGE)


func _note_in(sheet: Sheet) -> Rect2:
	for h in sheet.hits:
		if h["stop"] == "note":
			return h["area"]
	return Rect2()


func _build_head(on: Sheet, width: float) -> float:
	var close := 0.0 if _touch else _key_width(_label("panel")) + 4.0
	var word := _line("Close", 12, Weight.NORMAL)
	close += _wide(word)
	var x := 13.0 + width - close
	on.words(word, Vector2(x, 10.0 - word.get_size().y / _scale / 2.0), TEXT)
	if not _touch:
		_key(on, _label("panel"), x + _wide(word) + 4.0, 10)
	on.hit(Rect2(x - 12.0, -12, close + 25.0, 44) if _touch else Rect2(x - 4.0, -2, close + 8.0, 24), "close")
	var y := maxf(20.0, 2.0 + _wrap(on, "Takes" if _takes.loaded.is_empty() else _why(), 13, 2, width - close - 8.0, 12, 16, DIM))
	if _takes.undelivered():
		y = _warn(on, y, width, "Not connected to your agent.", "You can still switch and keep. Your answer is saved here and goes out when the connection is back.")
	if not _takes.error.is_empty():
		y = _warn(on, y, width, "The last versions did not fit this game.", "%s You are still on what you had." % _takes.error["reason"])
	if not _takes.needs_restart.is_empty():
		y = _warn(on, y, width, "New versions are ready.", _restart())
	if _action_sent() == "more" and not _takes.sent["read"] and Time.get_ticks_msec() - _takes.sent["at"] > 20000:
		y = _warn(on, y, width, "Nobody has read this yet.", "It is saved. Tell your agent: read my answer in Takes.")
	return y


func _warn(on: Sheet, y: float, width: float, lead: String, text: String) -> float:
	var height := _wrap(on, text, 25, y + 8.0, width - 12.0, 13, 18, TEXT, 0, lead)
	on.box(Rect2(13, y + 8.0, 4, height), Color.WHITE)
	return y + 8.0 + height


func _tabs(on: Sheet, y: float, width: float) -> float:
	var blind := _takes.blind_state()
	var all: Array[Dictionary] = []
	if blind.is_empty():
		for s in _takes.slots():
			all.append({"act": "go", "arg": s["id"], "sign": s["letter"], "on": s["id"] == _takes.current and _takes.here()["letter"] != ""})
	else:
		for i: int in blind["count"]:
			all.append({"act": "mystery", "arg": str(i), "sign": str(i + 1), "on": i == blind["number"] - 1})
	var height := 44.0 if _touch else 36.0
	var each := (width - 4.0 * (all.size() - 1)) / all.size()
	for i in all.size():
		var tab := all[i]
		var area := Rect2(13.0 + i * (each + 4.0), y, each, height)
		var hue: Color = HUE.get(tab["sign"], Color.WHITE)
		var original: bool = tab["sign"] == "O"
		if tab["on"]:
			on.box(area, hue)
			if original:
				on.edge(Rect2(area.position + Vector2.ONE, area.size - Vector2(2, 5)), BOX, 3.0)
		else:
			on.box(area, LIT if _hover == "%s:%s" % [tab["act"], tab["arg"]] else BOX)
			on.edge(area, EDGE)
			on.box(Rect2(area.position.x, area.end.y - 4.0, each, 4), EDGE if original else hue)
		var mark := _line(tab["sign"], 16, Weight.BLACK)
		var centre := area.get_center() - Vector2(0, 1.5)
		on.words(mark, centre - Vector2(_wide(mark), mark.get_size().y / _scale) / 2.0, BOX if tab["on"] else TEXT)
		on.hit(area, tab["act"], tab["arg"])
	return y + height


func _title(on: Sheet, y: float, text: String, width: float) -> float:
	return y + _wrap(on, "", 13, y, width, 18, 23, TEXT, 0, text)


func _build_now(on: Sheet, y: float, width: float) -> float:
	var here := _takes.here()
	y = _title(on, _tabs(on, y + 8.0, width) + (6.0 if _short() else 10.0), here["name"], width)
	if not (_short() or _narrow() and _area.y <= 620.0):
		y += _wrap(on, here["say"], 13, y, width, 13, 18, DIM)
	y += 2.0 if _short() else 8.0
	y += maxf(36.0, _wrap(on, _help(), 13, y, width, 13, 18, TEXT))
	return y + (6.0 if _short() else 8.0)


## One line, always in the same place. What just happened wins, then what they need to know, then what this control is.
func _help() -> String:
	if _message.get("at", "") == _at and not _message.is_empty():
		return _message["text"]
	var kept := _takes._kept().size()
	match _at:
		"replay": return "The same moment again, so each version gets a fair try."
		"blind": return "Hides the names and slips the original in. Find out what you like, not what sounds good."
		"note": return "Enter sends it. You go straight back to the game."
		"send":
			if _aside():
				return "New versions, starting from the original plus %s you kept." % ("the part" if kept == 1 else "the %d parts" % kept)
			return "New versions, starting from what you have now."
		"use": return "Your agent builds exactly this into the game."
		"none": return "Nothing gets built. Your agent is told the game was fine."
	if _aside():
		return "This is the untouched game. Your %s back when you switch." % ("kept part is set aside and comes" if kept == 1 else "%d kept parts are set aside and come" % kept)
	var id := _at.trim_prefix("part:")
	if _lesson or _part(id).is_empty():
		if not _takes.fresh:
			return "Keep what you like, then switch. Kept parts stay put."
		return "Pick a letter to try one. Nothing has changed yet." if _touch else "Press %s to try the first. Nothing has changed yet." % _label("next")
	var state := _takes.part(id)
	return "The same in every version this round." if state["same"] and not state["kept"] else _takes._text(_part(id), "notice")


func _build_parts(on: Sheet, width: float) -> float:
	var parts: Array = _takes.loaded["parts"]
	var ids := _takes._part_ids()
	if not _at in _known_stops(ids):
		_at = "part:" + ids[0]
	var height := (46.0 if _short() else 48.0) if _touch else 36.0 if _short() else 42.0
	var nudge := 34.0 if _touch else 26.0
	var keep := Vector2(54, 42) if _touch else Vector2(50, 28)
	var aside := _aside()
	on.box(Rect2(13, 0, width, 1), RULE)
	var y := 1.0
	for i in parts.size():
		var p: Dictionary = parts[i]
		var id: String = p["id"]
		var state := _takes.part(id)
		var kept: bool = state["kept"]
		var row := Rect2(13, y, width, height)
		var focused := _captured and _at == "part:" + id
		on.hit(row, "stop", "part:" + id, "part:" + id)
		if focused:
			on.box(row, LIT)
		on.box(Rect2(13, row.end.y - 1.0, width, 1), RULE)
		if focused:
			on.edge(row, LINE)
		if kept:
			on.box(Rect2(3, y, 4, height), EDGE if aside else Color.WHITE)
		var middle := y + height / 2.0
		var x := 13.0
		if not _touch:
			var number := _line(str(i + 1), 12, Weight.NORMAL)
			on.words(number, Vector2(x + 12.0 - _wide(number), middle - number.get_size().y / _scale / 2.0), DIM)
			x += 20.0
		else:
			x += 8.0
		var right := row.end.x - keep.x
		var chip := right - 8.0 - nudge - 32.0
		var room := chip - nudge - 8.0 - x
		var term := _takes._text(p, "term")
		if term.is_empty():
			_write(on, p["name"], x, y, height, 14, Weight.SEMIBOLD, TEXT, room)
		else:
			_write(on, p["name"], x, middle - 17.0, 17, 14, Weight.SEMIBOLD, TEXT, room)
			_write(on, term, x, middle, 17, 13, Weight.NORMAL, DIM, room)
		var from: String = Runtime.ORIGINAL if _takes.current == Runtime.ORIGINAL else state["from"]
		if _takes.here()["letter"] != "":
			_chip(on, _takes.slot(from)["letter"], chip, middle, 32, 22, 13)
		var pointed := _hover in ["stop:part:" + id, "less:" + id, "more:" + id, "keep:" + id]
		if state["can_scale"] and (kept or focused or pointed):
			for side: Array in [["less", "-", chip - nudge], ["more", "+", chip + 32.0]]:
				var area := Rect2(side[2], y + 1.0, nudge, height - 2.0)
				var mark := _line(side[1], 18, Weight.BOLD)
				on.words(mark, area.get_center() - Vector2(_wide(mark), mark.get_size().y / _scale) / 2.0, TEXT)
				on.hit(area, side[0], id)
			for j in Runtime.AMOUNTS.size():
				on.box(Rect2(chip + j * 7.0, middle + 14.0, 4, 4), Color.WHITE if Runtime.AMOUNTS[j] == state["amount"] else Color("566164"))
		var button := Rect2(right, middle - keep.y / 2.0, keep.x, keep.y)
		if state["can_keep"] or kept:
			on.box(button, Color.WHITE if kept and not aside else LIT if _hover == "keep:" + id or focused else BOX)
			on.edge(button, Color.WHITE if kept and not aside else EDGE if kept else LINE)
			var word := _line("Kept" if kept else "Keep", 13, Weight.SEMIBOLD)
			on.words(word, button.get_center() - Vector2(_wide(word), word.get_size().y / _scale) / 2.0, DIM if kept and aside else BOX if kept else TEXT)
			on.hit(button, "keep", id)
		elif state["same"]:
			var word := _line("Same", 13, Weight.SEMIBOLD)
			on.words(word, button.get_center() - Vector2(_wide(word), word.get_size().y / _scale) / 2.0, DIM)
		y = row.end.y
	var tools := []
	if _takes.has_moment():
		tools.append(["replay", "replay", "Replay", false, _label("replay")])
	if _takes.can_blind():
		tools.append(["blind", "blind", "Test me blind"])
	if not tools.is_empty():
		y += 8.0 + _buttons(on, 13, y + 8.0, width, tools)
	return y + 4.0


func _known_stops(ids: Array[String]) -> Array[String]:
	var all: Array[String] = ["note", "send", "none" if _takes.current == Runtime.ORIGINAL and _takes.here()["letter"] != "" else "use"]
	if _takes.has_moment():
		all.append("replay")
	if _takes.can_blind():
		all.append("blind")
	for id in ids:
		all.append("part:" + id)
	return all


func _build_note(on: Sheet, y: float, width: float) -> float:
	var height := 44.0 if _touch else 36.0
	var area := Rect2(13, y, width, height)
	on.box(area, Color.WHITE)
	on.hit(area, "stop", "note", "note")
	var typing := _captured and _at == "note"
	if typing:
		on.edge(area.grow(4), Color.WHITE, 2.0)
	var tag := 0.0
	if not (typing or _touch or _takes.loaded.is_empty() or _area.x <= 360.0):
		tag = _key_width("Enter") + 10.0
		_key(on, "Enter", area.end.x - tag + 1.0, area.get_center().y, Color.WHITE, BOX)
	_note_area = Rect2(area.position + Vector2(10, 0), Vector2(width - 20.0 - tag, height))
	_note.placeholder_text = "What should change? " + ("Hits feel weak" if _takes.loaded.is_empty() else "Heavier, less shake")
	return y + height


func _build_answers(on: Sheet, width: float) -> float:
	var y := _build_note(on, 10, width) + 8.0
	var other := ["none", "none", "Leave it as it was"] if "none" in _known_stops([]) else ["use", "use", "Use this"]
	y += _buttons(on, 13, y, width, [["send", "send", "Get new versions", not _note.text.strip_edges().is_empty()], other])
	if _action_sent() == "more" and not _short() and not _narrow():
		var lead := "%s %s" % ["Your agent is on it." if _takes.sent["read"] else "Sent.", _clock()]
		y += 8.0 + _wrap(on, "Keep playing. New versions land right here.", 13, y + 8.0, width, 12, 16, DIM, 0, lead)
	return y


func _build_empty(on: Sheet, y: float, width: float) -> float:
	_at = "send" if _at == "send" else "note"
	y = _title(on, y + 10.0, "What feels wrong?", width)
	y += _wrap(on, "Say it in your own words. Your agent sends back versions you can play right here.", 13, y, width, 13, 18, TEXT)
	y = _build_note(on, y + 10.0, width) + 8.0
	y += _buttons(on, 13, y, width, [["send", "send", "Send", true, "Enter"]])
	if _action_sent() == "more":
		var lead := "%s %s" % ["Your agent is on it." if _takes.sent["read"] else "Sent.", _clock()]
		y += 8.0 + _wrap(on, "Keep playing. New versions land right here.", 13, y + 8.0, width, 12, 16, DIM, 0, lead)
	return y


func _build_blind(on: Sheet, y: float, width: float) -> float:
	var blind := _takes.blind_state()
	if not _at in ["pick", "replay", "names"]:
		_at = "pick"
	y = _title(on, _tabs(on, y + 8.0, width) + 10.0, "Mystery %d of %d" % [blind["number"], blind["count"]], width)
	y += _wrap(on, "One of these is the original. Play each one, then pick the one you want to keep playing.", 13, y, width, 13, 18, TEXT)
	y += _wrap(on, _left_out(), 13, y, width, 13, 18, DIM) + 8.0
	y += _buttons(on, 13, y, width, [["pick", "pick", "Pick mystery %d" % blind["number"], true]]) + 8.0
	var tools := [["names", "names", "Show the names"]]
	if _takes.has_moment():
		tools.push_front(["replay", "replay", "Replay", false, _label("replay")])
	return y + _buttons(on, 13, y, width, tools)


func _build_reveal(on: Sheet, y: float, width: float) -> float:
	var reveal := _takes.reveal
	var original: bool = reveal["picked"] == Runtime.ORIGINAL
	if not _at in ["first", "write", "play"]:
		_at = "first"
	y = _title(on, y + 10.0, "You picked %s." % reveal["name"], width)
	var text := "The game as it was beat every version. Good to know before anybody builds one. Leave it alone, or say what is still missing."
	if not original:
		text = "You chose this without knowing what it was."
		if reveal["top"] != "":
			text = "With names on, you spent the most time on %s. %s" % [_takes.slot(reveal["top"])["name"], text]
	y += _wrap(on, text, 13, y, width, 13, 18, TEXT)
	if reveal["freed"] > 0:
		y += _wrap(on, "The parts you had kept are released.", 13, y, width, 13, 18, DIM)
	y += 8.0
	on.box(Rect2(13, y, width, 1), RULE)
	for i: int in (reveal["names"] as Array).size():
		_chip(on, str(i + 1), 13, y + 15.0, 22, 22, 13)
		_write(on, reveal["names"][i], 43, y, 30, 13, Weight.NORMAL, TEXT, width - 110.0)
		if i == reveal["number"] - 1:
			var word := _line("Your pick", 12, Weight.BOLD)
			on.words(word, Vector2(13.0 + width - _wide(word), y + 15.0 - word.get_size().y / _scale / 2.0), TEXT)
		y += 30.0
		on.box(Rect2(13, y - 1.0, width, 1), RULE)
	y += 8.0
	var answers := [["use", "first", "Use this", true], ["write", "write", "Get new versions"]]
	if original:
		answers = [["none", "first", "Leave it as it was", true], ["write", "write", "Say what is missing"]]
	y += _buttons(on, 13, y, width, answers) + 8.0
	return y + _buttons(on, 13, y, width, [["play", "play", "Keep playing"]])


func _build_receipt(on: Sheet, y: float, width: float) -> float:
	if not _at in ["first", "copy"]:
		_at = "first"
	if _action_sent() == "none":
		y = _title(on, y + 10.0, "Left as it was.", width)
		y += _wrap(on, "Your agent will not change this.", 13, y, width, 13, 18, TEXT)
		if not _takes._kept().is_empty():
			y += _wrap(on, "Changed your mind? Switch, and the parts you kept are still here.", 13, y, width, 13, 18, DIM)
		return y + 8.0 + _buttons(on, 13, y + 8.0, width, [["play", "first", "Keep playing", true]])
	y = _title(on, y + 10.0, "Sent.", width)
	y += _wrap(on, "Your agent is building this in. You can keep playing.", 13, y, width, 13, 18, TEXT) + 8.0
	on.box(Rect2(13, y, width, 1), RULE)
	var felt: Dictionary = _takes.sent["reply"]["values"]
	for p: Dictionary in _takes.loaded["parts"]:
		var says: Array[String] = []
		for d: String in p["dials"]:
			if felt[d] is bool and not felt[d] or _takes._is_number(felt[d]) and felt[d] == 0:
				continue
			var unit := " ms" if d.ends_with("_ms") else " px" if d.ends_with("_px") else ""
			says.append((str(snappedf(felt[d], 0.01)) if felt[d] is float else str(felt[d])) + unit)
		var term := _takes._text(p, "term")
		var letter: String = _takes.slot(_takes.part(p["id"])["from"]).get("letter", "")
		_chip(on, letter, 13, y + 15.0, 22, 22, 13)
		var wide := _write(on, term if not term.is_empty() else p["name"], 43, y, 30, 13, Weight.SEMIBOLD, TEXT, width * 0.5)
		var height := _wrap(on, ", ".join(says) if not says.is_empty() else "off", 51.0 + wide, y + 7.0, width - 38.0 - wide, 12, 16, DIM, 0, "", true)
		y += maxf(30.0, height + 14.0)
		on.box(Rect2(13, y - 1.0, width, 1), RULE)
	y += 8.0
	y += _buttons(on, 13, y, width, [["play", "first", "Keep playing", true], ["copy", "copy", "Copy"]]) + 8.0
	return y + maxf(18.0, _wrap(on, _message.get("text", ""), 13, y, width, 13, 18, TEXT))
