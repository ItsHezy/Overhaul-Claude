## Sound manager for Godot 4. Add it as an autoload with the name Sound. Reads sounds.json from sound_kit.py and music_kit.py.
##
##   Sound.play("ui_click")
##   Sound.play("hit", global_position)        # Vector3 or Vector2: in the world
##   Sound.combo("coin")                       # every coin in a row one step higher
##   Sound.music("music_cozy", 2.0)            # cross-fade in 2 seconds, "" stops
##   Sound.layers("cozy", {"drums": 0.0})      # the tracks of a song in sync, Sound.level("drums", 1.0) brings the drums in
##   Sound.duck(8.0, 1.0)                      # music steps back by 8 dB for a second
##   Sound.set_volume("Music", 0.6)            # 0 to 1, for the settings menu
extends Node

@export var folder := "res://sounds/"
## Exceptions per sound, for example {"hit": {"range": 60.0, "voices": 6, "db": -3.0, "duck": 3.0}}
@export var settings := {}

const STEPS := [0, 2, 4, 7, 9, 12, 14, 16]
const BUSES := ["UI", "World", "Ambience", "Music"]
const BUS_OF := {"ui": "UI", "hover": "UI", "coin": "UI", "reward": "UI", "sting": "UI", "riser": "UI", "music": "Music", "track": "Music", "bed": "Ambience"}

var book := {}
var _streams := {}
var _last := {}
var _combo := {}
var _song := {}
var _duck: Tween


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS # menus click while the game is paused
	for bus in BUSES:
		if AudioServer.get_bus_index(bus) < 0:
			AudioServer.add_bus()
			AudioServer.set_bus_name(AudioServer.bus_count - 1, bus)
			AudioServer.set_bus_send(AudioServer.bus_count - 1, "Master")
	if AudioServer.get_bus_effect_count(0) == 0:
		var limiter := AudioEffectHardLimiter.new()
		limiter.ceiling_db = -1.0
		AudioServer.add_bus_effect(0, limiter)
	# music gets its own volume for ducking, so that the setting of the player stays untouched
	AudioServer.add_bus_effect(AudioServer.get_bus_index("Music"), AudioEffectAmplify.new())
	var text := FileAccess.get_file_as_string(folder + "sounds.json")
	book = JSON.parse_string(text).get("sounds", {}) if text else {}
	for sound: String in book:
		var entry: Dictionary = book[sound]
		if entry.loop:
			var loop: AudioStream = load(folder + entry.files[0] + ".ogg")
			if loop is AudioStreamOggVorbis:
				loop.loop = true
			_streams[sound] = loop
			continue
		var mix := AudioStreamRandomizer.new() # never the same twice in a row
		mix.playback_mode = AudioStreamRandomizer.PLAYBACK_RANDOM_NO_REPEATS
		for file in entry.files:
			var stream: AudioStream = load(folder + file + ".ogg")
			if stream:
				mix.add_stream(-1, stream)
			else:
				push_warning("sound missing: " + file)
		var tuned: bool = entry.job in ["ui", "coin", "reward", "sting"]
		mix.random_pitch = 1.0 if tuned else 1.04
		mix.random_volume_offset_db = 1.0 if entry.files.size() > 1 else 0.0
		_streams[sound] = mix


func _setting(sound: String, key: String, usual: Variant) -> Variant:
	return settings.get(sound, {}).get(key, usual)


func play(sound: String, at: Variant = null, semitones := 0.0) -> Node:
	if not _streams.has(sound):
		push_warning("sound '%s' does not exist" % sound)
		return null
	var now := Time.get_ticks_msec()
	if now - _last.get(sound, -1000) < _setting(sound, "cooldown", 35):
		return null
	_last[sound] = now
	var player: Node = _player(sound)
	if at is Vector3:
		player = AudioStreamPlayer3D.new() if not player is AudioStreamPlayer3D else player
		player.unit_size = _setting(sound, "near", 8.0)
		player.max_distance = _setting(sound, "range", 80.0)
	elif at is Vector2:
		player = AudioStreamPlayer2D.new() if not player is AudioStreamPlayer2D else player
		player.max_distance = _setting(sound, "range", 1500.0)
	if not player.is_inside_tree():
		player.stream = _streams[sound]
		player.bus = BUS_OF.get(book[sound].job, "World")
		player.max_polyphony = _setting(sound, "voices", 4) # the oldest makes room for the newest
		player.set_meta("sound", sound)
		add_child(player)
	if at != null:
		player.global_position = at
	player.volume_db = _setting(sound, "db", 0.0)
	player.pitch_scale = pow(2.0, semitones / 12.0)
	player.play()
	if _setting(sound, "duck", 0.0) > 0.0:
		duck(_setting(sound, "duck", 0.0), _setting(sound, "hold", 0.15))
	return player


# a player in the world that still sounds must not jump to a new place, so it stays and another one takes over
func _player(sound: String) -> Node:
	for child in get_children():
		if child.get_meta("sound", "") == sound and (child is AudioStreamPlayer or not child.playing):
			return child
	return AudioStreamPlayer.new()


func combo(sound: String, at: Variant = null, patience := 1.2) -> int:
	var state: Dictionary = _combo.get_or_add(sound, {"at": -10000, "step": -1})
	var now := Time.get_ticks_msec()
	state.step = 0 if now - state.at > patience * 1000.0 else mini(state.step + 1, STEPS.size() - 1)
	state.at = now
	play(sound, at, STEPS[state.step])
	return state.step + 1


func music(sound: String, seconds := 2.0) -> void:
	_start({"mix": sound} if sound else {}, {}, seconds)


func layers(song: String, levels := {}, seconds := 2.0) -> void:
	var tracks := {}
	for sound: String in book:
		if sound.begins_with("track_%s_" % song):
			tracks[sound.trim_prefix("track_%s_" % song)] = sound
	_start(tracks, levels, seconds)


# all tracks sit in one synchronised stream, they cannot drift apart
func _start(tracks: Dictionary, levels: Dictionary, seconds: float) -> void:
	if _song:
		var old: AudioStreamPlayer = _song.player
		var leave := create_tween()
		leave.tween_property(old, "volume_linear", 0.0, seconds).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_IN)
		leave.tween_callback(old.queue_free)
	_song = {}
	if tracks.is_empty():
		return
	var sync := AudioStreamSynchronized.new()
	sync.stream_count = tracks.size()
	var order := tracks.keys()
	for i in order.size():
		sync.set_sync_stream(i, _streams[tracks[order[i]]])
		sync.set_sync_stream_volume(i, linear_to_db(maxf(levels.get(order[i], 1.0), 0.0001)))
	var player := AudioStreamPlayer.new()
	player.stream = sync
	player.bus = "Music"
	player.volume_linear = 0.0
	add_child(player)
	player.play()
	create_tween().tween_property(player, "volume_linear", 1.0, seconds).set_trans(Tween.TRANS_SINE).set_ease(Tween.EASE_OUT)
	_song = {"player": player, "sync": sync, "order": order}


func level(track: String, value: float, seconds := 1.0) -> void:
	if not _song or not track in _song.order:
		return
	var i: int = _song.order.find(track)
	var sync: AudioStreamSynchronized = _song.sync
	create_tween().tween_method(func(v: float) -> void: sync.set_sync_stream_volume(i, linear_to_db(maxf(v, 0.0001))),
		db_to_linear(sync.get_sync_stream_volume(i)), value, seconds)


func duck(decibels: float, hold := 0.15) -> void:
	var amp: AudioEffectAmplify = AudioServer.get_bus_effect(AudioServer.get_bus_index("Music"), 0)
	if _duck:
		_duck.kill()
	_duck = create_tween()
	_duck.tween_property(amp, "volume_db", -decibels, 0.05)
	_duck.tween_interval(hold)
	_duck.tween_property(amp, "volume_db", 0.0, 0.6)


func set_volume(bus: String, value: float) -> void:
	AudioServer.set_bus_volume_linear(AudioServer.get_bus_index(bus), value * value) # squared: half the slider sounds like half
