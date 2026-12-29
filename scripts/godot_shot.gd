extends SceneTree
# Screenshots and measurements of a Godot 4 project from the command line. Changes nothing in the project.
#
#   godot --path PROJECT -s /full/path/godot_shot.gd -- --scene res://main.tscn --out /full/path/shots
#
# --scene    scene to load (default: the main scene)
# --frames   frames to wait before the picture (default 40; global illumination and temporal smoothing need time to settle)
# --size     1280x720
# --camera   name of a Camera3D. Without it the active camera is used, "all" takes every camera in the scene
# --at --to  own camera instead: --at 4,2,6 --to 0,1,0, with --fov 50
# --views    comma list: beauty,albedo,light,overdraw,wire,normals,occlusion,gi (default beauty)
# --aa       try another smoothing without touching the project: none, msaa2, msaa4, fxaa, smaa, taa, or two joined with +
# --series   number of pictures in a row at 60 per second, for frame_check.py --sequence
#
# --headless draws nothing. On a machine without a screen: xvfb-run -a godot ...

const VIEWS := {
	"beauty": Viewport.DEBUG_DRAW_DISABLED, "albedo": Viewport.DEBUG_DRAW_UNSHADED, "light": Viewport.DEBUG_DRAW_LIGHTING,
	"overdraw": Viewport.DEBUG_DRAW_OVERDRAW, "wire": Viewport.DEBUG_DRAW_WIREFRAME, "normals": Viewport.DEBUG_DRAW_NORMAL_BUFFER,
	"occlusion": Viewport.DEBUG_DRAW_SSAO, "gi": Viewport.DEBUG_DRAW_GI_BUFFER,
}

func _initialize() -> void:
	run.call_deferred()

func option(options: Dictionary, name: String, fallback: String) -> String:
	return options.get(name, fallback)

func vector(text: String) -> Vector3:
	var p := text.split_floats(",")
	return Vector3(p[0], p[1], p[2])

func run() -> void:
	var options := {}
	var words := OS.get_cmdline_user_args()
	for i in words.size():
		if words[i].begins_with("--"):
			options[words[i].substr(2)] = words[i + 1] if i + 1 < words.size() and not words[i + 1].begins_with("--") else "true"
	if DisplayServer.get_name() == "headless":
		printerr("Started with --headless, there is no picture. Use a screen or xvfb-run")
		quit(1)
		return
	var path := option(options, "scene", ProjectSettings.get_setting("application/run/main_scene", ""))
	var packed: PackedScene = load(path) if path != "" else null
	if packed == null:
		printerr("Scene not found: " + path)
		quit(1)
		return
	var size := option(options, "size", "1280x720").split_floats("x")
	root.size = Vector2i(int(size[0]), int(size[1]))
	RenderingServer.set_debug_generate_wireframes(true)
	if options.has("aa"):
		root.msaa_3d = Viewport.MSAA_DISABLED
		root.screen_space_aa = Viewport.SCREEN_SPACE_AA_DISABLED
		root.use_taa = false
		for part in String(options["aa"]).split("+"):
			match part:
				"msaa2": root.msaa_3d = Viewport.MSAA_2X
				"msaa4": root.msaa_3d = Viewport.MSAA_4X
				"fxaa": root.screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA
				"smaa": root.screen_space_aa = Viewport.SCREEN_SPACE_AA_SMAA
				"taa": root.use_taa = true
	var scene := packed.instantiate()
	root.add_child(scene)
	current_scene = scene
	await process_frame

	var cameras: Array[Camera3D] = []
	if options.has("at"):
		var own := Camera3D.new()
		root.add_child(own)
		own.name = "shot"
		own.fov = float(option(options, "fov", "50"))
		own.look_at_from_position(vector(options["at"]), vector(option(options, "to", "0,0,0")))
		cameras.append(own)
	else:
		var wanted := option(options, "camera", "")
		for c: Camera3D in scene.find_children("*", "Camera3D", true, false):
			if wanted == "all" or c.name == wanted:
				cameras.append(c)
		if wanted == "" and root.get_camera_3d():
			cameras.append(root.get_camera_3d())
	if cameras.is_empty():
		printerr("No camera found. Name one with --camera or place one with --at and --to")
		quit(1)
		return

	var folder := option(options, "out", "shots")
	DirAccess.make_dir_recursive_absolute(folder)
	RenderingServer.viewport_set_measure_render_time(root.get_viewport_rid(), true)
	print("== GODOT %s, %s, %s ==" % [Engine.get_version_info().string, RenderingServer.get_current_rendering_method(), RenderingServer.get_video_adapter_name()])
	for camera in cameras:
		camera.make_current()
		for i in int(option(options, "frames", "40")):
			await process_frame
		for view in option(options, "views", "beauty").split(","):
			if not VIEWS.has(view):
				printerr("Unknown view " + view)
				continue
			root.debug_draw = VIEWS[view]
			for i in 4:
				await RenderingServer.frame_post_draw
			var file := folder.path_join("%s_%s.png" % [camera.name, view])
			root.get_texture().get_image().save_png(file)
			print("- " + file)
		root.debug_draw = Viewport.DEBUG_DRAW_DISABLED
		await RenderingServer.frame_post_draw
		var rid := root.get_viewport_rid()
		var visible := RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE
		var shadow := RenderingServer.VIEWPORT_RENDER_INFO_TYPE_SHADOW
		print("  %s: %d draw calls (+%d for shadows), %d triangles, GPU %.1f ms on this machine" % [camera.name,
			RenderingServer.viewport_get_render_info(rid, visible, RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME),
			RenderingServer.viewport_get_render_info(rid, shadow, RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME),
			RenderingServer.viewport_get_render_info(rid, visible, RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME),
			RenderingServer.viewport_get_measured_render_time_gpu(rid)])
		for i in int(option(options, "series", "0")):
			await RenderingServer.frame_post_draw
			root.get_texture().get_image().save_png(folder.path_join("%s_%04d.png" % [camera.name, i]))
	print("  texture memory %.0f MB" % (RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED) / 1048576.0))
	quit()
