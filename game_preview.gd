extends SceneTree
## Runs only in the disposable project. No user-supplied code or property expressions here.


func _initialize() -> void:
	_preview.call_deferred()


func _fail(message: String) -> void:
	printerr("Preview failed: " + message)
	quit(1)


func _capture() -> Image:
	RenderingServer.force_draw(false, 0.0)
	return root.get_texture().get_image()


func _matches(scene, target, path: NodePath, key: String, expected: Variant) -> bool:
	# Render callbacks can free or replace nodes, move the camera, or change the value.
	return (is_instance_valid(scene) and current_scene == scene and scene.is_inside_tree()
		and not scene.is_queued_for_deletion() and is_instance_valid(target)
		and target.is_inside_tree() and not target.is_queued_for_deletion()
		and scene.get_node_or_null(path) == target
		and (not target is Camera2D or target.is_current())
		and target.get(key) == expected)


func _set_value(target, key: String, value: Variant) -> void:
	if is_instance_valid(target):
		target.set(key, value)
		if is_instance_valid(target) and target is Camera2D and target.is_inside_tree() and target.is_current():
			target.force_update_scroll()


func _preview() -> void:
	if not FileAccess.file_exists("user://.preview-marker"):
		return _fail("Could not isolate user data.")
	var folder := OS.get_cmdline_user_args()[0]
	var request: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(folder + "/request.json"))
	var packed := load(request.scene) as PackedScene
	if packed == null:
		return _fail("Could not load the scene.")
	var scene := packed.instantiate()
	if scene == null:
		return _fail("Could not instantiate the scene.")
	root.add_child(scene)
	current_scene = scene
	for i in range(int(request.frame)):
		await RenderingServer.frame_post_draw
	# Stay outside the renderer's callback when issuing the two synchronous draws.
	await process_frame
	if not is_instance_valid(scene) or current_scene != scene:
		return _fail("The running scene changed.")
	var path := NodePath(request.node)
	var target := scene.get_node_or_null(path)
	if target == null or (target != scene and not scene.is_ancestor_of(target)):
		return _fail("No such scene-local node.")

	var key: String
	var replacement: Variant = request.value
	if request.property == "camera-zoom" and target is Camera2D and target.is_current():
		key = "zoom"
		replacement = Vector2.ONE * float(request.value)
	elif request.property == "light-energy" and target is Light2D:
		key = "energy"
	elif request.property == "light-energy" and target is Light3D:
		key = "light_energy"
	else:
		return _fail("Expected the active Camera2D or a matching Light2D or Light3D.")

	var original: Variant = target.get(key)
	var tick := Engine.get_process_frames()
	var physics_tick := Engine.get_physics_frames()
	var baseline := _capture()
	if not _matches(scene, target, path, key, original):
		_set_value(target, key, original)
		return _fail("The scene or target changed during baseline capture.")
	_set_value(target, key, replacement)
	if not is_instance_valid(target):
		return _fail("Target disappeared during the change.")
	var applied: Variant = target.get(key)
	var matches: bool = applied == replacement if applied is Vector2 else is_equal_approx(request.value, applied)
	if not matches or not _matches(scene, target, path, key, applied):
		_set_value(target, key, original)
		return _fail("Could not apply the requested property.")
	var variant := _capture()
	var captured := _matches(scene, target, path, key, applied)
	_set_value(target, key, original)
	if not captured or not _matches(scene, target, path, key, original):
		return _fail("Property change or restoration failed.")
	if tick != Engine.get_process_frames() or physics_tick != Engine.get_physics_frames():
		return _fail("Game advanced during capture.")
	if not baseline or not variant or baseline.is_empty() or baseline.get_size() != variant.get_size():
		return _fail("Viewport readback failed.")
	if baseline.save_png(folder + "/baseline.png") != OK or variant.save_png(folder + "/variant.png") != OK:
		return _fail("Could not save the comparison.")
	var report := {
		"godot": Engine.get_version_info().string,
		"node_type": target.get_class(),
		"property_name": key,
		"before": [original.x, original.y] if original is Vector2 else original,
		"after": [applied.x, applied.y] if applied is Vector2 else applied,
		"restored": true,
		"process_frame": tick,
		"physics_frame": physics_tick,
		"width": baseline.get_width(),
		"height": baseline.get_height(),
	}
	var file := FileAccess.open(folder + "/report.json", FileAccess.WRITE)
	if file == null:
		return _fail("Could not write the report.")
	file.store_string(JSON.stringify(report))
	file.close()
	quit()
