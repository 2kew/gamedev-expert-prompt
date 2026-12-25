extends Node2D

var speed := 5.5
var lives := 3
var tint := Color(0.2, 0.4, 0.6, 0.5)
var stats := Stats.new()
var writes := 0
var watched := 1.0:
	set(v):
		writes += 1
		watched = v


class Stats extends Resource:
	var armor := 2.0


func _ready() -> void:
	if OS.get_cmdline_user_args()[0] != "bound":
		return
	Takes.bind("speed", self, "speed", 0.0, 20.0)
	Takes.bind("lives", self, "lives", 1, 9)
	Takes.bind("x", self, "position:x", -100, 100)
	Takes.bind("tint", self, "tint")
	Takes.bind("armor", self, "stats:armor", 0, 10)
	Takes.bind("watched", self, "watched", 0, 10)
