-- Layered effects and a timeline for Roblox. Save it as a ModuleScript that clients can require.
--
-- 1. Build templates once, in Edit mode, from your own uploaded textures (scripts/vfx_textures.py draws them):
--        local Kit = require(path.to.VfxKit)
--        Kit.make("impact", { colour = Color3.fromRGB(255, 170, 40), textures = { glow = "rbxassetid://...", ... } }).Parent = folder
--    kinds: impact, slash, charge, reveal, land, pickup, aura
--    options: colour, core, dark, scale (1), power (1 = normal, 2 = strong, 3 = hero: more layers and particles),
--             look ("painted", "hard" or "pixel", as drawn), ground (true: rings lie flat), textures
--    The result is a normal invisible part with emitters. Tune it by eye, it is only a start.
-- 2. Play them on the client:
--        Kit.play({
--            { at = 0,    burst = folder.impact, where = hitCFrame },
--            { at = 0,    stop = { myTrack, theirTrack }, time = 0.07 },
--            { at = 0,    shake = 0.5, time = 0.3, from = hitCFrame.Position },
--            { at = 0,    flash = enemyModel, time = 0.1 },
--            { at = 0.02, grow = ringMesh, size = Vector3.new(10, 1, 10), time = 0.35, fade = true, where = hitCFrame },
--        })
--    Pass { speed = 0.15 } as second argument to watch the whole effect in slow motion.
-- 3. Tie effects to an animation: Kit.on(track, { Hit = function() ... end, StepLeft = function() ... end })

local RunService = game:GetService("RunService")
local TweenService = game:GetService("TweenService")
local GuiService = game:GetService("GuiService")

local Kit = {}

-- Templates ----------------------------------------------------------------
-- tex: texture name. Numbers in pairs are { min, max }. size and alpha are curves { time, value, spread }, alpha 1 = solid.
-- around: flies out flat in all directions, ground: sits at the bottom of the part.
-- tone: which colours the particle passes through. from: "point" or "shape" (inside the part). min: only from this power on.
local FLIPBOOK = { slash = true, puff = true, burst = true, dissolve = true }
local ONCE = { { 0, 1 }, { 0.7, 1 }, { 1, 0 } }
Kit.templates = {
	impact = {
		{ name = "Flash", tex = "flare", count = 1, life = { 0.1, 0.1 }, size = { { 0, 3 }, { 0.35, 8 }, { 1, 0 } }, alpha = { { 0, 1 }, { 1, 1 } },
			tone = "core", light = 1, spin = { 0, 90 }, z = 2 },
		{ name = "Burst", tex = "burst", count = 1, life = { 0.34, 0.34 }, size = { { 0, 5 }, { 0.3, 6.6 }, { 1, 7.2 } }, alpha = ONCE, tone = "hot", light = 0.35,
			spin = { 0, 360 }, z = 1 },
		{ name = "Ring", tex = "ring", count = 1, life = { 0.32, 0.32 }, size = { { 0, 1.5 }, { 0.25, 6 }, { 1, 8.5 } }, alpha = { { 0, 1 }, { 0.3, 0.85 }, { 1, 0 } },
			tone = "main", light = 0.2, flat = true, delay = 0.02 },
		{ name = "Sparks", tex = "streak", count = 12, life = { 0.16, 0.38 }, speed = { 26, 58 }, spread = 180, drag = 7, size = { { 0, 2, 0.6 }, { 1, 0.2 } },
			alpha = { { 0, 1 }, { 1, 1 } }, tone = "hot", light = 0.6, along = true },
		{ name = "Shards", tex = "shard", count = 7, life = { 0.45, 0.8 }, speed = { 16, 30 }, spread = 180, drag = 1.5, fall = 75, size = { { 0, 0.8, 0.3 }, { 0.6, 0.65, 0.2 }, { 1, 0 } },
			alpha = { { 0, 1 }, { 1, 1 } }, tone = "body", spin = { 0, 360 }, turn = { -420, 420 } },
		{ name = "Dust", tex = "puff", count = 5, life = { 0.45, 0.7 }, speed = { 7, 14 }, spread = 180, drag = 6, size = { { 0, 1.3, 0.3 }, { 1, 2.7, 0.5 } }, alpha = ONCE,
			tone = "smoke", spin = { -25, 25 }, delay = 0.04, z = -1 },
		{ name = "Afterglow", tex = "dissolve", count = 1, life = { 0.5, 0.5 }, size = { { 0, 4 }, { 1, 6.5 } }, alpha = { { 0, 0.8 }, { 1, 0 } }, tone = "main", light = 0.3, z = -2, min = 2 },
	},
	slash = {
		{ name = "Arc", tex = "slash", count = 1, life = { 0.3, 0.3 }, size = { { 0, 8 }, { 1, 9 } }, alpha = ONCE, tone = "hot", light = 0.35, z = 1 },
		{ name = "ArcGlow", tex = "slash", count = 1, life = { 0.24, 0.24 }, size = { { 0, 8.4 }, { 1, 10 } }, alpha = { { 0, 0.5 }, { 1, 0 } }, tone = "main", light = 1 },
		{ name = "Glints", tex = "flare", count = 5, life = { 0.12, 0.3 }, speed = { 6, 18 }, spread = 70, drag = 5, size = { { 0, 0 }, { 0.2, 1.6, 0.6 }, { 1, 0 } },
			alpha = { { 0, 1 }, { 1, 1 } }, tone = "core", light = 1, delay = 0.05, from = "shape" },
	},
	charge = { -- pulls energy in, 0.5 s before something big
		{ name = "Pull", tex = "streak", count = 18, life = { 0.28, 0.4 }, speed = { 9, 12 }, inward = true, size = { { 0, 0 }, { 0.3, 1.8, 0.5 }, { 1, 0.4 } },
			alpha = { { 0, 0 }, { 0.3, 1 }, { 1, 1 } }, tone = "hot", light = 0.7, along = true, from = "shape", over = 0.35 },
		{ name = "Core", tex = "glow", count = 1, life = { 0.5, 0.5 }, size = { { 0, 0.5 }, { 0.7, 3.5 }, { 0.9, 4.5 }, { 1, 1 } }, alpha = { { 0, 0 }, { 0.2, 1 }, { 1, 1 } },
			tone = "core", light = 0.9 },
		{ name = "Shrink", tex = "ring", count = 1, life = { 0.42, 0.42 }, size = { { 0, 9 }, { 0.6, 3.5 }, { 1, 0.5 } }, alpha = { { 0, 0 }, { 0.4, 0.9 }, { 1, 1 } },
			tone = "main", light = 0.4, delay = 0.06 },
	},
	reveal = { -- the moment itself. Play "charge" before it
		{ name = "Flash", tex = "glow", count = 1, life = { 0.16, 0.16 }, size = { { 0, 7 }, { 0.3, 15 }, { 1, 18 } }, alpha = { { 0, 1 }, { 0.4, 0.9 }, { 1, 0 } }, tone = "core", light = 0.8, z = 3 },
		{ name = "Star", tex = "flare", count = 1, life = { 0.32, 0.32 }, size = { { 0, 5 }, { 0.2, 15 }, { 1, 0 } }, alpha = { { 0, 1 }, { 1, 1 } }, tone = "core", light = 1, z = 4 },
		{ name = "Rays", tex = "rays", count = 2, life = { 1.6, 2 }, size = { { 0, 4 }, { 0.12, 12, 2 }, { 1, 14, 2 } }, alpha = { { 0, 0 }, { 0.1, 0.75 }, { 0.6, 0.55 }, { 1, 0 } },
			tone = "main", light = 0.8, spin = { 0, 360 }, turn = { -24, 24 }, z = -3 },
		{ name = "Burst", tex = "burst", count = 1, life = { 0.42, 0.42 }, size = { { 0, 8 }, { 0.3, 10.5 }, { 1, 11.5 } }, alpha = ONCE, tone = "hot", light = 0.4, spin = { 0, 360 }, z = 1 },
		{ name = "Ring", tex = "ring", count = 1, life = { 0.5, 0.5 }, size = { { 0, 2 }, { 0.25, 11 }, { 1, 15 } }, alpha = { { 0, 1 }, { 0.3, 0.8 }, { 1, 0 } }, tone = "main", light = 0.3, flat = true, delay = 0.02 },
		{ name = "Ring2", tex = "ring", count = 1, life = { 0.55, 0.55 }, size = { { 0, 1 }, { 0.3, 7.5 }, { 1, 11 } }, alpha = { { 0, 0.9 }, { 1, 0 } }, tone = "body", flat = true, delay = 0.14, min = 2 },
		{ name = "Confetti", tex = "shard", count = 14, life = { 0.9, 1.6 }, speed = { 24, 46 }, spread = 65, drag = 2.6, fall = 34, size = { { 0, 0.9, 0.35 }, { 0.75, 0.75, 0.3 }, { 1, 0 } },
			alpha = { { 0, 1 }, { 1, 1 } }, tone = "main", spin = { 0, 360 }, turn = { -360, 360 } },
		{ name = "Confetti2", tex = "shard", count = 10, life = { 0.9, 1.6 }, speed = { 22, 42 }, spread = 65, drag = 2.6, fall = 34, size = { { 0, 0.8, 0.3 }, { 0.75, 0.65, 0.25 }, { 1, 0 } },
			alpha = { { 0, 1 }, { 1, 1 } }, tone = "core", spin = { 0, 360 }, turn = { -360, 360 } },
		{ name = "Clouds", tex = "puff", count = 9, life = { 0.6, 0.95 }, speed = { 26, 40 }, around = true, drag = 5, size = { { 0, 1.7, 0.4 }, { 1, 3.6, 0.6 } }, alpha = ONCE, tone = "smoke",
			spin = { -25, 25 }, delay = 0.03, z = -1 },
		{ name = "Twinkle", tex = "flare", count = 9, life = { 0.35, 0.7 }, speed = { 1, 3 }, spread = 180, size = { { 0, 0 }, { 0.3, 2, 0.8 }, { 1, 0 } }, alpha = { { 0, 1 }, { 1, 1 } },
			tone = "core", light = 1, from = "shape", delay = 0.25, over = 0.9 },
	},
	land = {
		{ name = "Dust", tex = "puff", count = 10, life = { 0.4, 0.65 }, speed = { 12, 20 }, around = true, drag = 6, size = { { 0, 1, 0.3 }, { 1, 2.2, 0.4 } }, alpha = ONCE, tone = "smoke", spin = { -25, 25 }, ground = true },
		{ name = "Ring", tex = "ring", count = 1, life = { 0.3, 0.3 }, size = { { 0, 2 }, { 0.3, 6 }, { 1, 8 } }, alpha = { { 0, 0.7 }, { 1, 0 } }, tone = "smoke", flat = true, ground = true },
		{ name = "Crack", tex = "crack", count = 1, life = { 1.6, 1.6 }, size = { { 0, 5 }, { 0.04, 8 }, { 1, 8 } }, alpha = { { 0, 0.8 }, { 0.6, 0.8 }, { 1, 0 } }, tone = "ink", flat = true, ground = true, min = 2 },
		{ name = "Pebbles", tex = "shard", count = 6, life = { 0.4, 0.7 }, speed = { 14, 24 }, spread = 40, fall = 90, size = { { 0, 0.6, 0.2 }, { 1, 0.3 } }, alpha = { { 0, 1 }, { 1, 1 } }, tone = "body",
			spin = { 0, 360 }, turn = { -400, 400 }, ground = true, min = 2 },
	},
	pickup = {
		{ name = "Star", tex = "flare", count = 1, life = { 0.22, 0.22 }, size = { { 0, 1 }, { 0.3, 4.5 }, { 1, 0 } }, alpha = { { 0, 1 }, { 1, 1 } }, tone = "core", light = 1, z = 1 },
		{ name = "Ring", tex = "ring", count = 1, life = { 0.28, 0.28 }, size = { { 0, 0.6 }, { 0.3, 3 }, { 1, 4 } }, alpha = { { 0, 0.9 }, { 1, 0 } }, tone = "main", light = 0.3 },
		{ name = "Bits", tex = "glow", count = 7, life = { 0.3, 0.55 }, speed = { 8, 15 }, spread = 180, drag = 5, fall = -12, size = { { 0, 0.8, 0.2 }, { 1, 0 } }, alpha = { { 0, 1 }, { 1, 1 } }, tone = "hot", light = 0.6 },
	},
	aura = { -- runs all the time, keep it quiet
		{ name = "Rise", tex = "streak", rate = 10, life = { 0.8, 1.4 }, speed = { 3, 5 }, spread = 4, size = { { 0, 0 }, { 0.3, 1.8, 0.6 }, { 1, 0 } }, alpha = { { 0, 0 }, { 0.3, 0.8 }, { 1, 0 } },
			tone = "main", light = 0.5, along = true, from = "shape" },
		{ name = "Twinkle", tex = "flare", rate = 5, life = { 0.5, 0.9 }, speed = { 0.2, 0.8 }, spread = 180, size = { { 0, 0 }, { 0.4, 1.3, 0.5 }, { 1, 0 } }, alpha = { { 0, 1 }, { 1, 1 } }, tone = "core", light = 1, from = "shape" },
		{ name = "Floor", tex = "ring", rate = 0.8, life = { 1.8, 1.8 }, size = { { 0, 2 }, { 1, 7 } }, alpha = { { 0, 0 }, { 0.3, 0.6 }, { 1, 0 } }, tone = "main", light = 0.3, flat = true, ground = true },
	},
}

local function shades(options)
	local main = options.colour or Color3.fromRGB(255, 180, 60)
	local h, s, v = main:ToHSV()
	local away = (0.72 - h + 0.5) % 1 - 0.5 -- shadows drift towards blue and purple
	local dark = options.dark or Color3.fromHSV((h + math.clamp(away, -0.05, 0.05)) % 1, math.min(1, s * 1.1), v * 0.55)
	local core = options.core or main:Lerp(Color3.new(1, 1, 1), 0.82)
	return {
		core = { core, core:Lerp(main, 0.35) },
		hot = { core, main, dark },
		main = { main, main, main:Lerp(dark, 0.5) },
		body = { main, main:Lerp(dark, 0.35), dark },
		smoke = { main:Lerp(Color3.new(1, 1, 1), 0.8), main:Lerp(Color3.new(0.92, 0.92, 0.96), 0.62), main:Lerp(Color3.new(0.68, 0.68, 0.76), 0.6) },
		ink = { dark:Lerp(Color3.new(0.12, 0.1, 0.16), 0.75), dark:Lerp(Color3.new(0.12, 0.1, 0.16), 0.75) },
	}
end

local function numbers(points, factor, solid)
	local keys = {}
	for _, p in ipairs(points) do
		local value = solid and 1 - p[2] or p[2] * factor
		table.insert(keys, NumberSequenceKeypoint.new(p[1], value, solid and 0 or math.min((p[3] or 0) * factor, value)))
	end
	return NumberSequence.new(keys)
end

function Kit.make(kind, options)
	options = options or {}
	local scale, power, look = options.scale or 1, options.power or 1, options.look or "painted"
	local tones = shades(options)
	local part = Instance.new("Part")
	local wide = (kind == "charge" and 8 or 4) * scale -- layers with from = "shape" fill this box
	part.Name, part.Size, part.Transparency = kind, Vector3.new(wide, wide, wide), 1
	part.Anchored, part.CanCollide, part.CanQuery, part.CanTouch, part.CastShadow = true, false, false, false, false
	local point = Instance.new("Attachment")
	point.Name, point.Parent = "Point", part
	local floor = Instance.new("Attachment")
	floor.Name, floor.Position, floor.Parent = "Floor", Vector3.new(0, 0.15 - wide / 2, 0), part
	for _, layer in ipairs(Kit.templates[kind]) do
		if (layer.min or 1) <= power then
			local e = Instance.new("ParticleEmitter")
			e.Name = layer.name
			e.Texture = options.textures and options.textures[layer.tex] or ""
			e:SetAttribute("Texture", layer.tex) -- which drawing belongs here
			e.Enabled, e.Rate = layer.rate ~= nil, layer.rate or 0
			e:SetAttribute("EmitCount", layer.count and (layer.count > 2 and math.round(layer.count * (0.6 + 0.4 * power)) or layer.count) or 0)
			e:SetAttribute("EmitDelay", layer.delay or 0)
			e:SetAttribute("EmitOver", layer.over or 0) -- spread the particles over this many seconds
			e.Lifetime = NumberRange.new(layer.life[1], layer.life[2])
			local slow, fast = layer.speed and layer.speed[1] or 0.01, layer.speed and layer.speed[2] or 0.01
			e.Speed = NumberRange.new(slow * scale, fast * scale)
			e.SpreadAngle = Vector2.new(layer.spread or 0, layer.spread or 0)
			e.Drag = layer.drag or 0
			e.Acceleration = Vector3.new(0, -(layer.fall or 0) * scale, 0)
			e.Size = numbers(layer.size, scale)
			e.Transparency = numbers(layer.alpha, 1, true)
			local colours = {}
			for i, c in ipairs(tones[layer.tone]) do
				table.insert(colours, ColorSequenceKeypoint.new((i - 1) / (#tones[layer.tone] - 1), c))
			end
			e.Color = ColorSequence.new(colours)
			e.LightEmission = look == "painted" and (layer.light or 0) or math.min(layer.light or 0, 0.3)
			e.LightInfluence = layer.light and 0 or 0.4
			e.ZOffset = layer.z or 0
			local free = look ~= "pixel" -- pixels must stay on their grid
			e.Rotation = free and layer.spin and NumberRange.new(layer.spin[1], layer.spin[2]) or NumberRange.new(0)
			e.RotSpeed = free and layer.turn and NumberRange.new(layer.turn[1], layer.turn[2]) or NumberRange.new(0)
			if layer.along then e.Orientation = Enum.ParticleOrientation.VelocityParallel end
			if layer.flat and (layer.ground or options.ground) then e.Orientation = Enum.ParticleOrientation.VelocityPerpendicular end
			if FLIPBOOK[layer.tex] then
				e.FlipbookLayout, e.FlipbookMode = Enum.ParticleFlipbookLayout.Grid4x4, Enum.ParticleFlipbookMode.OneShot
				e.FlipbookBlendFrames = look == "painted" -- crisp drawings must not cross-fade
			end
			if layer.inward then
				e.Shape, e.ShapeInOut, e.ShapeStyle = Enum.ParticleEmitterShape.Sphere, Enum.ParticleEmitterShapeInOut.Inward, Enum.ParticleEmitterShapeStyle.Surface
			end
			if layer.around then e.EmissionDirection, e.SpreadAngle = Enum.NormalId.Front, Vector2.new(0, 360) end
			e.Parent = layer.from == "shape" and part or layer.ground and floor or point
		end
	end
	return part
end

-- Playing ------------------------------------------------------------------
local function longest(root)
	local time = 0
	for _, e in ipairs(root:GetDescendants()) do
		if e:IsA("ParticleEmitter") then
			time = math.max(time, (e:GetAttribute("EmitDelay") or 0) + (e:GetAttribute("EmitOver") or 0) + e.Lifetime.Max)
		end
	end
	return time
end

-- Copies a template to a place, fires its layers in order and cleans up after the last particle.
function Kit.burst(template, where, speed, parent)
	speed = speed or 1
	local copy = template:Clone()
	if where then copy:PivotTo(where) end
	copy.Parent = parent or workspace
	for _, e in ipairs(copy:GetDescendants()) do
		if e:IsA("ParticleEmitter") then
			e.TimeScale = math.min(speed, 1)
			local count, over = e:GetAttribute("EmitCount") or 0, (e:GetAttribute("EmitOver") or 0) / speed
			task.delay((e:GetAttribute("EmitDelay") or 0) / speed, function()
				local steps = over > 0 and math.min(count, 12) or 1
				for i = 1, steps do
					if not e.Parent then return end
					e:Emit(math.floor(count * i / steps) - math.floor(count * (i - 1) / steps))
					if i < steps then task.wait(over / steps) end
				end
			end)
		end
	end
	task.delay(longest(copy) / speed + 0.2, function() copy:Destroy() end)
	return copy
end

local calm = function() -- players can ask for less motion in the Roblox settings
	local ok, value = pcall(function() return GuiService.ReducedMotionEnabled end)
	return ok and value
end

local shakes, last, bound, left = {}, CFrame.new(), false, nil
function Kit.shake(strength, time, from)
	if calm() then return end
	local camera = workspace.CurrentCamera
	if from then strength *= math.clamp(1 - (camera.CFrame.Position - from).Magnitude / 90, 0, 1) end
	if strength <= 0.01 then return end
	table.insert(shakes, { strength = math.min(strength, 2), time = time or 0.3, start = os.clock(), seed = math.random() * 100 })
	if bound then return end
	bound = true
	RunService:BindToRenderStep("OverhaulShake", Enum.RenderPriority.Camera.Value + 2, function() -- after the camera scripts and after a cutscene
		local now, x, y, roll = os.clock(), 0, 0, 0
		for i = #shakes, 1, -1 do
			local s = shakes[i]
			local rest = 1 - (now - s.start) / s.time
			if rest <= 0 then
				table.remove(shakes, i)
			else
				local force = s.strength * rest * rest -- strongest at the hit, quickly gone
				x += math.noise(now * 22, s.seed) * force
				y += math.noise(now * 22, s.seed + 40) * force
				roll += math.noise(now * 18, s.seed + 80) * force
			end
		end
		local cam = workspace.CurrentCamera
		if cam.CFrame == left then cam.CFrame *= last:Inverse() end -- nobody moved the camera since, so take the old shake out first
		last = CFrame.new(x, y, 0) * CFrame.Angles(0, 0, math.rad(roll * 2.5))
		cam.CFrame *= last
		left = cam.CFrame
		if #shakes == 0 then
			RunService:UnbindFromRenderStep("OverhaulShake")
			last, bound, left = CFrame.new(), false, nil
		end
	end)
end

-- Freezes animation tracks for a moment. The hit feels heavier.
function Kit.stop(tracks, time)
	for _, track in ipairs(tracks) do
		local before = track.Speed
		if before > 0 then
			track:AdjustSpeed(0)
			task.delay(time or 0.06, function() if track.IsPlaying then track:AdjustSpeed(before) end end)
		end
	end
end

local function tween(object, time, goal, style, direction)
	local t = TweenService:Create(object, TweenInfo.new(time, style or Enum.EasingStyle.Quint, direction or Enum.EasingDirection.Out), goal)
	t:Play()
	return t
end

local fov, zooms = nil, 0 -- the normal field of view, kept while several pushes overlap

-- Each step has "at" in seconds plus one job. Returns the total length.
function Kit.play(steps, options)
	local speed = options and options.speed or 1
	local total = 0
	for _, s in ipairs(steps) do
		local time = (s.time or 0.3) / speed
		total = math.max(total, s.at / speed + time)
		task.delay(s.at / speed, function()
			if s.burst then Kit.burst(s.burst, s.where, speed, s.parent) end
			if s.shake then Kit.shake(s.shake, time, s.from) end
			if s.stop then Kit.stop(s.stop, time) end
			if s.call then s.call() end
			if s.flash then -- one short white blink on a character or object
				local h = Instance.new("Highlight")
				h.FillColor, h.FillTransparency, h.OutlineTransparency = s.colour or Color3.new(1, 1, 1), calm() and 0.6 or 0.1, 1
				h.DepthMode, h.Adornee, h.Parent = Enum.HighlightDepthMode.Occluded, s.flash, s.flash
				tween(h, time, { FillTransparency = 1 }).Completed:Once(function() h:Destroy() end)
			end
			if s.light then -- short pulse of light on a part or attachment
				local l = Instance.new("PointLight")
				l.Color, l.Range, l.Brightness, l.Parent = s.colour or Color3.new(1, 0.9, 0.7), s.range or 18, s.brightness or 6, s.light
				tween(l, time, { Brightness = 0 }).Completed:Once(function() l:Destroy() end)
			end
			if s.zoom and not calm() then -- negative = push in, returns by itself
				local cam = workspace.CurrentCamera
				fov = zooms > 0 and fov or cam.FieldOfView
				zooms += 1
				cam.FieldOfView = fov + s.zoom
				tween(cam, time, { FieldOfView = fov }).Completed:Once(function() zooms -= 1 end)
			end
			if s.grow then -- a mesh such as a ring or dome that expands and vanishes
				local m = s.grow:Clone()
				if s.where then m:PivotTo(s.where) end
				m.Parent = s.parent or workspace
				tween(m, time, { Size = s.size, CFrame = m.CFrame * CFrame.Angles(0, math.rad(s.spin or 0), 0) })
				if s.fade then tween(m, time, { Transparency = 1 }, Enum.EasingStyle.Quad, Enum.EasingDirection.In) end
				task.delay(time, function() m:Destroy() end)
			end
		end)
	end
	return total
end

-- Runs functions at the marks of an animation. Returns a function that disconnects them.
function Kit.on(track, marks)
	local links = {}
	for name, run in pairs(marks) do table.insert(links, track:GetMarkerReachedSignal(name):Connect(run)) end
	return function() for _, link in ipairs(links) do link:Disconnect() end end
end

return Kit
