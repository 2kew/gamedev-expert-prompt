extends Node
## An autoload listed before Takes. Dials must work from here too.

func _ready() -> void:
	Takes.dial("early", 1.0, 0.0, 2.0)
