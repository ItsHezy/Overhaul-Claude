--!nocheck
-- Cutscenes for Roblox: describe shots in plain words, look at them, check them, play them.
-- Save it as a ModuleScript that clients can require.
--
--     local Cutscene = require(path.to.Cutscene)
--     local scene = {
--         name = "BossIntro", kind = "boss", bars = true,
--         actors = { Hero = "player", Boss = workspace.Boss },
--         shots = {
--             { length = 2.2, on = { "Hero", "Boss" }, size = "wide", side = 20, height = "low", move = "push" },
--             { length = 1.4, on = "Hero", size = "close", side = 30 },
--             { length = 2.6, on = "Boss", size = "medium", side = -25, height = "low", move = "push", light = "drama" },
--         },
--         lines = { { at = 4.0, who = "Boss", text = "You made it this far?" } },
--         title = { at = 4.6, text = "STONE KING", sub = "Guardian of the Gate" },
--         clips = { { at = 3.6, actor = "Boss", animation = "rbxassetid://..." } },
--         calls = { { at = 3.6, run = roar }, { at = 6.2, run = startFight, always = true } },
--     }
--     print(Cutscene.check(scene))        -- finds jump cuts, crossed lines, blocked cameras, text too fast to read ...
--     print(Cutscene.still(scene, 2.4))   -- Edit mode: puts the Studio camera into that moment for a screenshot
--     Cutscene.restore()                  -- Edit mode: puts the Studio camera back
--     local run = Cutscene.play(scene)    -- on the client: run:Skip(), run:Stop(), run.Finished:Connect(function(reason) end)
--
-- A shot:
--   length  seconds
--   on      actor name, part, model, position, or two actors { "A", "B" } (A stands left in the picture)
--   size    insert, close, medium, full, wide, vista. Distance and lens follow from it
--   side    degrees around the subject: 0 = from the front, 90 = from its right side, -90 = left, 180 = from behind
--   height  low, eye, high, top, or degrees. Below 0 looks up at the subject
--   over    actor whose shoulder we look over, shoulder = "right" or "left"
--   place   -1 to 1, where the subject stands in the picture. Without it, it gets free space in front of its face
--   move    hold, push, pull, orbit, rise, fall, slide, vertigo. by = how much
--   path    instead of size and side: a list of parts or positions the camera flies through at even speed. look = target or list
--   follow  true: the camera travels with a moving subject
--   ease    in, out, inout, linear. Without it, moves only start and stop softly where the scene starts and stops
--   fov     lens in degrees (vertical), or { from, to }
--   into    how the shot begins: cut, dip (through black), flash
--   focus   false: no blurred background.  light = "soft" or "drama": lamps that follow the subject
--   roll    tilted horizon in degrees.  hand = 0.2: slight handheld movement in degrees
-- Scene: skip = "hold" (default), "tap" or false. finish = "blend" (default), "dip" or "cut". speed and from go into play(scene, { ... }).

local Players = game:GetService("Players")
local RunService = game:GetService("RunService")
local GuiService = game:GetService("GuiService")
local StarterGui = game:GetService("StarterGui")
local ContentProvider = game:GetService("ContentProvider")
local ContextActionService = game:GetService("ContextActionService")
local ProximityPromptService = game:GetService("ProximityPromptService")

local Cutscene = {}
local UP = Vector3.new(0, 1, 0)
local SAFE = 4 / 3 -- everything important stays inside this shape, so it survives every screen

-- frame: visible height as a multiple of the subject's height. centre: what lies in the middle of the picture, from the feet up
Cutscene.sizes = {
	insert = { frame = 0.26, fov = 16, thing = 1.25 },
	close = { frame = 0.48, fov = 18, thing = 1.7 },
	medium = { frame = 0.8, fov = 27, thing = 2.5 },
	full = { frame = 1.4, fov = 38, centre = 0.52, thing = 3.5 },
	wide = { frame = 3, fov = 50, centre = 0.95, thing = 8 },
	vista = { frame = 9, fov = 60, centre = 1.8, thing = 20 },
}
Cutscene.heights = { low = -14, eye = 2, high = 24, top = 62 }
Cutscene.limits = { intro = 20, fly = 12, boss = 8, death = 6, reveal = 4, ultimate = 3, round = 6 } -- usual length per kind of scene

local function calm() -- players can ask for less motion in the Roblox settings
	local ok, value = pcall(function() return GuiService.ReducedMotionEnabled end)
	return ok and value
end

-- Movement -------------------------------------------------------------------

local function glide(k, a, b) -- speeds up over the first part a, brakes over the last part b, even speed between
	local v = 1 / (1 - (a + b) / 2)
	if a > 0 and k < a then return v * k * k / (2 * a) end
	if b > 0 and k > 1 - b then return 1 - v * (1 - k) ^ 2 / (2 * b) end
	return v * (k - a / 2)
end

local EASES = {
	linear = function(k) return k end,
	["in"] = function(k) return k * k * k end,
	out = function(k) return 1 - (1 - k) ^ 3 end,
	inout = function(k) return k * k * (3 - 2 * k) end,
}

local function eased(scene, index, shot, k)
	if shot.ease then return EASES[shot.ease](k) end
	-- Between two cuts a move is already running and never visibly stops
	return glide(k, index == 1 and 0.25 or 0, index == #scene.shots and 0.35 or 0)
end

local function between(a, b, c, d, u) -- centripetal Catmull-Rom: passes every point, no loops
	local function gap(p, q) return math.max(math.sqrt((q - p).Magnitude), 1e-3) end
	local t1 = gap(a, b)
	local t2 = t1 + gap(b, c)
	local t3 = t2 + gap(c, d)
	local t = t1 + (t2 - t1) * u
	local a1 = a * ((t1 - t) / t1) + b * (t / t1)
	local a2 = b * ((t2 - t) / (t2 - t1)) + c * ((t - t1) / (t2 - t1))
	local a3 = c * ((t3 - t) / (t3 - t2)) + d * ((t - t2) / (t3 - t2))
	local b1 = a1 * ((t2 - t) / t2) + a2 * (t / t2)
	local b2 = a2 * ((t3 - t) / (t3 - t1)) + a3 * ((t - t1) / (t3 - t1))
	return b1 * ((t2 - t) / (t2 - t1)) + b2 * ((t - t1) / (t2 - t1))
end

local function curve(points) -- function(k) with even speed along the whole curve, and the length
	if #points == 1 then return function() return points[1] end, 0 end
	local n = #points
	local all = { points[1] * 2 - points[2] }
	for _, p in ipairs(points) do table.insert(all, p) end
	table.insert(all, points[n] * 2 - points[n - 1])
	local spots, way = { points[1] }, { 0 }
	for i = 2, n do
		for s = 1, 32 do
			local p = between(all[i - 1], all[i], all[i + 1], all[i + 2], s / 32)
			table.insert(way, way[#way] + (p - spots[#spots]).Magnitude)
			table.insert(spots, p)
		end
	end
	local total = way[#way]
	return function(k)
		local goal = math.clamp(k, 0, 1) * total
		local low, high = 1, #way
		while high - low > 1 do
			local mid = (low + high) // 2
			if way[mid] <= goal then low = mid else high = mid end
		end
		local step = way[high] - way[low]
		return spots[low]:Lerp(spots[high], step > 0 and (goal - way[low]) / step or 0)
	end, total
end

-- Subjects -------------------------------------------------------------------

local function find(scene, what)
	if type(what) == "string" then what = (scene.actors or {})[what] or error("Cutscene: no actor called " .. what, 0) end
	if type(what) == "function" then what = what() end
	if what == "player" then
		what = Players.LocalPlayer and Players.LocalPlayer.Character or scene.standin
		if not what then error("Cutscene: no player here. In Edit mode, set scene.standin to a character model", 0) end
	end
	return what
end

local function flat(v)
	local f = Vector3.new(v.X, 0, v.Z)
	return f.Magnitude > 0.01 and f.Unit or Vector3.new(0, 0, -1)
end

local function anchor(it) -- the calm part of an actor, without the bobbing of its animation
	if it:IsA("Model") then return it:FindFirstChild("HumanoidRootPart") or it.PrimaryPart or it:FindFirstChildWhichIsA("BasePart", true) end
	return it
end

local function measure(scene, what)
	local it = find(scene, what)
	if typeof(it) == "Vector3" or typeof(it) == "CFrame" then
		local at = typeof(it) == "CFrame" and it.Position or it
		return { thing = true, centre = at, eyes = at, feet = at, tall = 2, facing = typeof(it) == "CFrame" and flat(it.LookVector) or Vector3.new(0, 0, -1) }
	end
	if it:IsA("Attachment") then return { thing = true, centre = it.WorldPosition, eyes = it.WorldPosition, feet = it.WorldPosition, tall = 2, facing = flat(it.WorldCFrame.LookVector) } end
	local root, head = anchor(it), it:IsA("Model") and it:FindFirstChild("Head")
	if head and root then
		local low = math.huge
		for _, p in ipairs(it:GetChildren()) do
			if p:IsA("BasePart") and p ~= root then low = math.min(low, p.Position.Y - p.Size.Y / 2) end
		end
		local eyes = head.Position + UP * head.Size.Y * 0.08
		return { it = it, eyes = eyes, centre = root.Position, feet = Vector3.new(eyes.X, low, eyes.Z), tall = head.Position.Y + head.Size.Y / 2 - low,
			facing = flat(root.CFrame.LookVector), root = root, was = root.Position }
	end
	local cf, size
	if it:IsA("Model") then cf, size = it:GetBoundingBox() else cf, size = it.CFrame, it.Size end
	return { it = it, thing = true, centre = cf.Position, eyes = cf.Position, feet = cf.Position - UP * size.Y / 2, tall = math.max(size.X, size.Y, size.Z),
		facing = flat(cf.LookVector), root = root, was = root and root.Position }
end

local function spot(scene, what) -- position of any target
	local it = find(scene, what)
	if typeof(it) == "Vector3" then return it end
	if typeof(it) == "CFrame" then return it.Position end
	if it:IsA("Attachment") then return it.WorldPosition end
	return measure(scene, it).eyes
end

local function spots(scene, list)
	local out = {}
	for _, p in ipairs(list) do table.insert(out, spot(scene, p)) end
	return out
end

-- The picture ----------------------------------------------------------------

local function reach(frame, fov) return frame / 2 / math.tan(math.rad(fov) / 2) end

local function look(from, to, spare)
	local d = to - from
	if d.Magnitude < 1e-3 then d = Vector3.new(0, 0, -1) end
	if math.abs(d.Unit.Y) > 0.998 then return CFrame.lookAt(from, from + d, spare or Vector3.new(0, 0, -1)) end
	return CFrame.lookAt(from, from + d)
end

local MOVES = { push = 0.18, pull = 0.3, orbit = 18, rise = 0.35, fall = 0.35, slide = 0.3, vertigo = 2 }

-- What the camera sees in one shot at progress k: CFrame, lens, the point in focus, visible height there
local function picture(scene, index, k, memo)
	local shot = scene.shots[index]
	local saved = memo[index]
	if not saved then saved = {} memo[index] = saved end
	local e = eased(scene, index, shot, k)
	if memo.calm then e = shot.path and math.min(math.floor(k * 3), 2) / 2 or 0.5 end -- still pictures instead of camera moves
	local size = Cutscene.sizes[shot.size or "medium"] or error("Cutscene: unknown size " .. tostring(shot.size), 0)
	local lens = type(shot.fov) == "table" and shot.fov[1] + (shot.fov[2] - shot.fov[1]) * e or shot.fov

	if shot.path then
		if not saved.at then
			saved.at, saved.way = curve(spots(scene, shot.path))
			if type(shot.look) == "table" and #shot.look > 0 then saved.look = curve(spots(scene, shot.look)) end
		end
		local from, to = saved.at(e), nil
		if saved.look then to = saved.look(e)
		elseif shot.look then to = spot(scene, shot.look)
		else to = from + (saved.at(e + 0.03) - saved.at(e - 0.03)).Unit * 20 end
		return look(from, to), lens or 60, to, nil
	end

	if type(shot.on) == "table" and #shot.on == 2 then -- two actors
		saved.a = saved.a or measure(scene, shot.on[1])
		saved.b = saved.b or measure(scene, shot.on[2])
		local a, b = saved.a, saved.b
		if not saved.subject then
			local across = b.feet - a.feet
			local tall = math.max(a.tall, b.tall)
			local frame = math.max(size.frame * tall, 1.4 * tall, (Vector3.new(across.X, 0, across.Z).Magnitude + (a.tall + b.tall) * 0.45) / SAFE)
			local feet = a.feet:Lerp(b.feet, 0.5)
			saved.subject = { feet = feet, eyes = a.eyes:Lerp(b.eyes, 0.5), tall = tall, facing = flat(across):Cross(UP), pair = true }
			saved.frame, saved.centre = frame, feet + UP * (0.52 * tall + (frame - 1.4 * tall) * 0.12)
		end
	end
	saved.subject = saved.subject or measure(scene, shot.on or error("Cutscene: shot " .. index .. " needs on or path", 0))
	local s = saved.subject
	local shift = shot.follow and s.root and s.root.Position - s.was or Vector3.new()

	if shot.over then -- over the shoulder
		saved.front = saved.front or measure(scene, shot.over)
		local f = saved.front
		local unit, hand = f.tall / 5.2, shot.shoulder == "left" and -1 or 1
		local ahead = flat(s.eyes - f.eyes)
		local right = ahead:Cross(UP)
		local by = shot.move == "push" and (shot.by or 0.18) * e or 0
		local away = s.eyes - f.eyes
		local climb = away.Y / math.max(Vector3.new(away.X, 0, away.Z).Magnitude, 1) -- a taller subject: look up past the shoulder
		local from = f.eyes - ahead * (3 - 3 * by) * unit + right * hand * 1.45 * unit + UP * (0.35 - 2.6 * climb) * unit + shift
		from = Vector3.new(from.X, math.max(from.Y, f.feet.Y + 0.4), from.Z)
		local cf = look(from, s.eyes + shift) * CFrame.Angles(0, math.rad(hand * 5), 0)
		return cf, lens or 38, s.eyes + shift, 2 * (s.eyes - from).Magnitude * math.tan(math.rad(lens or 38) / 2)
	end

	local fov = lens or size.fov
	local frame = saved.frame or (s.thing and size.thing or size.frame) * s.tall
	local centre = saved.centre
	if not centre then
		if s.thing then centre = s.centre
		elseif size.centre then centre = s.feet + UP * size.centre * s.tall
		else centre = s.eyes - UP * frame * 0.13 end -- eyes near the upper third
	end
	centre += shift
	local side, height = shot.side or 0, shot.height or "eye"
	height = Cutscene.heights[height] or height
	local move, by = shot.move or "hold", shot.by or MOVES[shot.move or "hold"] or 0
	local distance = reach(frame, type(shot.fov) == "table" and shot.fov[1] or fov)
	if move == "push" then distance *= 1 - by * e
	elseif move == "pull" then distance *= 1 + by * e
	elseif move == "orbit" then side += by * e
	elseif move == "vertigo" then
		fov = fov * (1 + (by - 1) * e)
		distance = reach(frame, fov)
	end
	local r, h = math.rad(side), math.rad(height)
	local out = s.facing * math.cos(r) + s.facing:Cross(UP) * math.sin(r) -- from the subject towards the camera
	local from = centre + out * math.cos(h) * distance + UP * math.sin(h) * distance
	if move == "rise" then from += UP * by * frame * e elseif move == "fall" then from += UP * by * frame * (1 - e) end
	if from.Y < s.feet.Y + shift.Y + 0.4 and height < 0 then from = Vector3.new(from.X, s.feet.Y + shift.Y + 0.4, from.Z) end -- stay above the floor
	local cf = look(from, centre, -out)
	local place = shot.place or (s.pair or shot.size == "vista") and 0 or -0.3 * s.facing:Dot(cf.RightVector)
	local across = -place * frame * SAFE / 2
	if move == "slide" then across += by * frame * (e - 0.5) end
	cf += cf.RightVector * across
	return cf, fov, s.eyes + shift, frame
end

local function starts(scene)
	local list, t = {}, 0
	for i, shot in ipairs(scene.shots) do
		list[i] = t
		t += shot.length
	end
	return list, t
end

local function readable(line) return line.time or math.max(1.5, utf8.len(line.text) / 15 + 0.3) end

local function pulse(t, from, to, soft) return math.clamp(math.min((t - from) / soft, (to - t) / soft), 0, 1) end

-- Narrow screens and black bars get a wider lens, so the planned picture stays in view
local function fit(fov, aspect, bar)
	return math.min(math.deg(2 * math.atan(math.tan(math.rad(fov) / 2) * math.max(SAFE / aspect, 1) / (1 - 2 * bar))), 100)
end

local function bars(scene, aspect) -- height of one bar as a part of the screen. Long phones need less, upright ones none
	return scene.bars and aspect >= 1.5 and math.clamp((1 - aspect / 2.39) / 2, 0, 0.13) or 0
end

-- Everything visible at one moment. Depends only on the time, so seeking, slow motion and stills always agree.
function Cutscene.pose(scene, t, memo)
	memo = memo or {}
	local list, total = starts(scene)
	local index = 1
	for i, s in ipairs(list) do if t >= s then index = i end end
	local shot = scene.shots[index]
	local k = math.clamp((t - list[index]) / shot.length, 0, 1)
	local cf, fov, focus, frame = picture(scene, index, k, memo)
	if not memo.calm then
		if shot.hand then
			local a = math.rad(shot.hand) * 2
			cf *= CFrame.Angles(math.noise(t * 0.7, 3) * a, math.noise(t * 0.6, 17) * a, math.noise(t * 0.5, 31) * a * 0.5)
		end
		if shot.roll then cf *= CFrame.Angles(0, 0, math.rad(shot.roll)) end
	end
	local black, white = 0, 0
	for i, s in ipairs(list) do
		local into = scene.shots[i].into
		if into == "dip" or (memo.calm and into == "flash") then black = math.max(black, 1 - math.abs(t - s) / 0.25)
		elseif into == "flash" and t >= s then white = math.max(white, 0.9 * (1 - (t - s) / 0.12)) end
	end
	local line, title
	for _, l in ipairs(scene.lines or {}) do if t >= l.at and t < l.at + readable(l) then line = l end end
	if scene.title then title = pulse(t, scene.title.at, scene.title.at + (scene.title.time or 2.6), 0.25) end
	return { index = index, shot = shot, k = k, cframe = cf, fov = fov, focus = focus, frame = frame, black = math.max(black, 0), white = math.max(white, 0),
		line = line, title = title or 0, total = total, subject = memo[index].subject }
end

function Cutscene.length(scene)
	local _, total = starts(scene)
	return total
end

-- Look and check, in Edit mode -----------------------------------------------

function Cutscene.still(scene, t)
	local camera = workspace.CurrentCamera
	shared.OverhaulStill = shared.OverhaulStill or { camera.CFrame, camera.FieldOfView }
	local p = Cutscene.pose(scene, t)
	camera.FieldOfView, camera.CFrame, camera.Focus = p.fov, p.cframe, CFrame.new(p.focus)
	return string.format("shot %d of %d (%s %s), %.2f s of %.2f s, lens %.0f degrees", p.index, #scene.shots, p.shot.size or "path", p.shot.move or "hold", t, p.total, p.fov)
end

function Cutscene.restore()
	local was = shared.OverhaulStill
	if not was then return end
	workspace.CurrentCamera.CFrame, workspace.CurrentCamera.FieldOfView = was[1], was[2]
	shared.OverhaulStill = nil
end

function Cutscene.moments(scene) -- the times worth a screenshot: every shot, and both ends if the camera moves
	local out = {}
	for i, s in ipairs(starts(scene)) do
		local shot = scene.shots[i]
		local moves = shot.path or shot.move and shot.move ~= "hold" or shot.follow
		table.insert(out, s + (moves and 0.02 or shot.length / 2))
		if shot.path then table.insert(out, s + shot.length / 2) end
		if moves then table.insert(out, s + shot.length - 0.02) end
	end
	return out
end

local function names(shot) return type(shot.on) == "table" and table.concat(shot.on, "+") or shot.on end

function Cutscene.check(scene)
	local notes, info = {}, {}
	local function note(...) table.insert(notes, string.format(...)) end
	local list, total = starts(scene)
	local ignore = {}
	for name in pairs(scene.actors or {}) do
		local ok, it = pcall(find, scene, name)
		if ok and typeof(it) == "Instance" then table.insert(ignore, it) end
	end
	local rays = RaycastParams.new()
	rays.FilterType, rays.FilterDescendantsInstances = Enum.RaycastFilterType.Exclude, ignore

	local before, sizes, widest, far = nil, {}, 0, 0
	for i, shot in ipairs(scene.shots) do
		local memo = {}
		local poses = {}
		for s = 0, 24 do
			local cf, fov, focus, frame = picture(scene, i, s / 24, memo)
			poses[s] = { cf = cf, fov = fov, focus = focus, frame = frame }
		end
		local subject = memo[i].subject
		local tall = subject and subject.tall or 5
		sizes[shot.size or "path"] = true
		widest = math.max(widest, shot.path and 99 or shot.over and 1 or Cutscene.sizes[shot.size or "medium"].frame)

		if shot.length < 0.7 then note("shot %d: %.1f s is too short to understand, unless it is a deliberate flash of an image", i, shot.length) end
		local still = not shot.path and not shot.follow and (shot.move or "hold") == "hold" and not shot.hand
		if still and shot.length > 4 then note("shot %d: %.1f s without any camera movement, cut away or add a slow push", i, shot.length) end
		if not shot.path and shot.length > 7 then note("shot %d: %.1f s is long for one picture, split it", i, shot.length) end
		if not shot.path and not shot.over and poses[0].fov > 50 and (shot.size == "close" or shot.size == "insert" or shot.size == "medium") then
			note("shot %d: lens of %.0f degrees this close distorts faces, use 16 to 38", i, poses[0].fov)
		end
		if math.abs(shot.roll or 0) > 15 then note("shot %d: horizon tilted by more than 15 degrees", i) end

		local spin, zoom, speed = 0, 0, 0
		for s = 1, 24 do
			local a, b, dt = poses[s - 1], poses[s], shot.length / 24
			local turn = math.deg(math.acos(math.clamp(a.cf.LookVector:Dot(b.cf.LookVector), -1, 1))) / dt
			spin, zoom = math.max(spin, turn / b.fov), math.max(zoom, math.abs(a.fov - b.fov) / dt)
			speed = math.max(speed, (a.cf.Position - b.cf.Position).Magnitude / dt)
		end
		if spin > 1.3 then note("shot %d: turns too fast, the picture sweeps by %.1f times its height per second", i, spin) end
		if zoom > 15 and shot.move ~= "vertigo" then note("shot %d: lens changes by %.0f degrees per second, keep it below 15", i, zoom) end
		if shot.path then table.insert(info, string.format("shot %d flies %.0f studs, at most %.0f studs per second", i, memo[i].way, speed)) end

		local seen = {}
		for _, s in ipairs({ 0, 12, 24 }) do
			local p = poses[s]
			local from, line = p.focus, p.cf.Position - p.focus
			local hit = not shot.path and workspace:Raycast(from, line, rays)
			if hit and hit.Instance.Transparency < 0.9 and not seen[hit.Instance] then
				seen[hit.Instance] = true
				note("shot %d: %s stands between camera and subject", i, hit.Instance.Name)
			end
			for _, part in ipairs(workspace:GetPartBoundsInRadius(p.cf.Position, 0.5)) do
				if part.Transparency < 0.9 and not seen[part] then
					seen[part] = true
					note("shot %d: the camera touches or is inside %s", i, part.Name)
				end
			end
			if shot.on then
				local at = p.cf:PointToObjectSpace(p.focus)
				local edge = -at.Z * math.tan(math.rad(p.fov) / 2)
				if at.Z > 0 or math.abs(at.Y) > edge * 0.95 or math.abs(at.X) > edge * SAFE * 0.95 then
					if not seen.out then note("shot %d: the subject leaves the middle of the picture, phones may cut it off", i) end
					seen.out = true
				end
			end
		end

		-- Compared with the shot before
		local first, last = poses[0], poses[24]
		if before and not before.shot.path and not shot.path and names(before.shot) == names(shot) and names(shot) and not (shot.into == "dip") then
			local angle = math.deg(math.acos(math.clamp(before.last.cf.LookVector:Dot(first.cf.LookVector), -1, 1)))
			local change = math.max(before.last.frame / first.frame, first.frame / before.last.frame)
			if angle < 28 and change < 1.6 and before.shot.over == shot.over then
				note("shots %d and %d: jump cut, the angle changes by only %.0f degrees and the size barely. Turn at least 30 degrees or go two sizes closer or wider", i - 1, i, angle)
			end
		end
		if before then far = math.max(far, (before.last.cf.Position - first.cf.Position).Magnitude) end
		before = { shot = shot, last = last }
	end

	-- Two people facing each other: the camera stays on one side of the line between them
	local pair = scene.line
	if not pair then
		for _, shot in ipairs(scene.shots) do
			if type(shot.on) == "table" then pair = shot.on elseif shot.over and not pair then pair = { shot.over, shot.on } end
		end
	end
	if pair then
		local a, b = measure(scene, pair[1]).eyes, measure(scene, pair[2]).eyes
		local axis = flat(b - a)
		local was, whom
		for i, shot in ipairs(scene.shots) do
			local two = type(shot.on) == "table"
			if not shot.path and (two or shot.on == pair[1] or shot.on == pair[2]) then
				local cf = picture(scene, i, 0, {})
				local view = flat(cf.LookVector)
				local lean = axis:Cross(view).Y -- which way the line runs through the picture
				if math.abs(lean) > 0.17 then
					if was and lean * was < 0 and shot.into ~= "dip" then
						note("shots %d and %d: the camera crosses the line between %s and %s, they seem to swap sides", whom, i, pair[1], pair[2])
					end
					was, whom = lean, i
				end
			end
		end
	end

	if #scene.shots >= 3 then
		if widest < 1.3 then note("no shot shows where we are, open with a wide or full one") end
		local kinds = 0
		for _ in pairs(sizes) do kinds += 1 end
		if kinds == 1 and not sizes.path then note("all shots have the same size, mix wide, medium and close") end
	end
	local finish
	for _, l in ipairs(scene.lines or {}) do
		local n, time = utf8.len(l.text), readable(l)
		if n / time > 17 then note("line at %.1f s: %.0f characters per second, too fast to read. Give it %.1f s", l.at, n / time, n / 15 + 0.3) end
		if n > 84 then note("line at %.1f s: %d characters, more than two lines. Split it", l.at, n) end
		if l.at + time > total + 0.05 then note("line at %.1f s: needs until %.1f s, but the scene ends at %.1f s", l.at, l.at + time, total) end
		if finish and l.at < finish - 0.05 then note("line at %.1f s: starts before the line before it is over", l.at) end
		finish = l.at + time
	end
	local flashes = 0
	for i, shot in ipairs(scene.shots) do
		if shot.into == "flash" then
			flashes += 1
			if i > 1 and scene.shots[i - 1].into == "flash" and scene.shots[i - 1].length < 0.4 then note("shot %d: flashes follow too quickly, stay below three per second", i) end
		end
	end
	if flashes > 2 then note("%d white flashes, one per scene is stronger", flashes) end
	for _, c in ipairs(scene.calls or {}) do
		if c.at > total then note("call at %.1f s lies after the end", c.at) end
	end
	if scene.skip == false and total > 3 then note("players cannot skip %.1f s", total) end
	local limit = Cutscene.limits[scene.kind]
	if limit and total > limit then note("%.1f s is long for this kind of scene, usual are up to %d s", total, limit) end
	if workspace.StreamingEnabled and far > 300 then table.insert(info, string.format("shots lie up to %.0f studs apart, request streaming before each far one", far)) end

	local out = { string.format("== %s: %d shots, %.1f s ==", scene.name or "Cutscene", #scene.shots, total) }
	for i, shot in ipairs(scene.shots) do
		table.insert(out, string.format("  %d  %.2f s  %s %s%s", i, list[i], shot.path and "path" or shot.over and "over " .. shot.over or shot.size or "medium",
			shot.on and "on " .. tostring(names(shot)) or "", shot.move and ", " .. shot.move or ""))
	end
	for _, n in ipairs(notes) do table.insert(out, "- " .. n) end
	for _, n in ipairs(info) do table.insert(out, "- info: " .. n) end
	if #notes == 0 then table.insert(out, "- ok") end
	return table.concat(out, "\n")
end

-- Play, on the client --------------------------------------------------------

local function make(class, props, parent)
	local it = Instance.new(class)
	for k, v in pairs(props) do it[k] = v end
	it.Parent = parent
	return it
end

local BLACK, WHITE = Color3.new(0, 0, 0), Color3.new(1, 1, 1)
local FONT = Enum.Font.BuilderSansBold

-- Plain on purpose. Restyle it so it matches the HUD of the game.
local function screen(scene, parent)
	local back = make("ScreenGui", { Name = "CutsceneBack", DisplayOrder = 900, ResetOnSpawn = false, IgnoreGuiInset = true, ScreenInsets = Enum.ScreenInsets.None }, parent)
	local front = make("ScreenGui", { Name = "CutsceneText", DisplayOrder = 901, ResetOnSpawn = false, ScreenInsets = Enum.ScreenInsets.CoreUISafeInsets }, parent)
	local full = { BackgroundTransparency = 1, BorderSizePixel = 0, Size = UDim2.fromScale(1, 1) }
	local ui = { back = back, front = front }
	ui.white = make("Frame", full, back)
	ui.black = make("Frame", full, back)
	ui.white.BackgroundColor3, ui.black.BackgroundColor3 = WHITE, BLACK
	ui.top = make("Frame", { BackgroundColor3 = BLACK, BorderSizePixel = 0, Size = UDim2.new(1, 0, 0, 0) }, back)
	ui.bottom = make("Frame", { BackgroundColor3 = BLACK, BorderSizePixel = 0, Size = UDim2.new(1, 0, 0, 0), AnchorPoint = Vector2.new(0, 1), Position = UDim2.fromScale(0, 1) }, back)
	local function text(size, y, colour)
		local label = make("TextLabel", { BackgroundTransparency = 1, AnchorPoint = Vector2.new(0.5, 1), Position = UDim2.fromScale(0.5, y), Size = UDim2.new(0.86, 0, 0, size * 2.4),
			Font = scene.font or FONT, TextSize = size, TextColor3 = colour or WHITE, TextWrapped = true, RichText = true, TextTransparency = 1, Text = "",
			TextYAlignment = Enum.TextYAlignment.Bottom }, front)
		make("UIStroke", { Thickness = math.max(size / 14, 1.5), Color = BLACK, Transparency = 1 }, label)
		return label
	end
	local tall = workspace.CurrentCamera.ViewportSize.Y
	local base = math.clamp(tall * 0.05, 18, 40)
	ui.line, ui.title, ui.sub = text(base, 0.95), text(base * 2.4, 0.74, scene.titleColour), text(base * 1.1, 0.82)
	if scene.skip ~= false then
		local tap = scene.skip == "tap"
		ui.skip = make("TextButton", { AnchorPoint = Vector2.new(1, 0), Position = UDim2.new(1, -14, 0, 14), Size = UDim2.fromOffset(math.max(base * 5.6, 120), math.max(base * 1.9, 44)),
			BackgroundColor3 = BLACK, BackgroundTransparency = 0.45, AutoButtonColor = false, Font = FONT, TextSize = math.max(base * 0.8, 16), TextColor3 = WHITE,
			Text = scene.skipText or (tap and "Skip" or "Hold to skip"), Visible = false, ClipsDescendants = true }, front)
		make("UICorner", { CornerRadius = UDim.new(0.3, 0) }, ui.skip)
		ui.fill = make("Frame", { BackgroundColor3 = WHITE, BackgroundTransparency = 0.7, BorderSizePixel = 0, Size = UDim2.fromScale(0, 1) }, ui.skip)
	end
	return ui
end

local function shown(label, alpha)
	label.TextTransparency = 1 - alpha
	local stroke = label:FindFirstChildOfClass("UIStroke")
	if stroke then stroke.Transparency = 1 - alpha * 0.8 end
end

local LAMPS = { -- degrees from the camera around the subject, degrees up, brightness, angle, colour
	soft = { { 35, 35, 1.6, 70, Color3.fromRGB(255, 236, 214), false }, { 205, 40, 2.2, 60, Color3.fromRGB(200, 220, 255), false } },
	drama = { { 65, 40, 3, 55, Color3.fromRGB(255, 214, 170), true }, { 200, 30, 5, 60, Color3.fromRGB(130, 170, 255), false } },
}

local current
local home -- how the camera was before the first scene, until it is fully back
local blending = false

local function unblend()
	if not blending then return end
	blending = false
	RunService:UnbindFromRenderStep("CutsceneReal")
	RunService:UnbindFromRenderStep("CutsceneBlend")
end

function Cutscene.play(scene, options)
	options = options or {}
	if current then current:Stop("replaced") end
	local player, camera = Players.LocalPlayer, workspace.CurrentCamera
	local list, total = starts(scene)
	local memo = { calm = calm() }
	local done = Instance.new("BindableEvent")
	local run = { Time = 0, Speed = options.speed or 1, Finished = done.Event, Playing = true }
	local undo = {} -- runs once, newest first, however the scene ends
	local function later(f) table.insert(undo, f) end
	current = run

	local function clean()
		for i = #undo, 1, -1 do
			local ok, problem = pcall(undo[i])
			if not ok then warn("Cutscene cleanup: " .. tostring(problem)) end
		end
		table.clear(undo)
	end

	unblend()
	home = home or { cf = camera.CFrame, fov = camera.FieldOfView, kind = camera.CameraType }
	local was = home
	local function normal() -- hands the camera to the game again
		local human = player.Character and player.Character:FindFirstChildOfClass("Humanoid")
		if human then camera.CameraSubject = human end
		camera.CFrame, camera.FieldOfView, camera.CameraType = was.cf, was.fov, was.kind
	end
	local function back(how)
		if how ~= "blend" or was.kind == Enum.CameraType.Scriptable then
			normal()
			home = nil
			return
		end
		-- The normal camera runs again from the next frame on. We only show a mix, and give it its own picture back before it thinks again.
		local from, fov, real, k = camera.CFrame, camera.FieldOfView, nil, 0
		blending = true
		RunService:BindToRenderStep("CutsceneReal", Enum.RenderPriority.Camera.Value - 1, function()
			if real then camera.CFrame = real else normal() end
		end)
		RunService:BindToRenderStep("CutsceneBlend", Enum.RenderPriority.Camera.Value + 1, function(dt)
			real, k = camera.CFrame, math.min(k + dt / (scene.blend or 0.7), 1)
			local e = EASES.inout(k)
			camera.CFrame, camera.FieldOfView = from:Lerp(real, e), fov + (was.fov - fov) * e
			if k >= 1 then
				unblend()
				home = nil
			end
		end)
	end

	local function finish(reason)
		if not run.Playing then return end
		run.Playing = false
		if current == run then current = nil end
		RunService:UnbindFromRenderStep("Cutscene")
		clean()
		local how = scene.finish or "blend"
		if reason ~= "done" or memo.calm then how = "cut" end
		if reason ~= "replaced" then back(how) end
		done:Fire(reason)
		task.defer(function() done:Destroy() end)
	end

	-- Whatever the game needs afterwards has always = true and also runs when somebody skips
	local calls = table.clone(scene.calls or {})
	table.sort(calls, function(a, b) return a.at < b.at end)
	local next = 1
	local function fire(t, skipped)
		while calls[next] and calls[next].at <= t do
			local c = calls[next]
			next += 1
			if not skipped or c.always then task.spawn(c.run, run) end
		end
	end

	function run:Stop(reason)
		if not run.Playing then return end
		fire(math.huge, true)
		finish(reason or "stopped")
	end
	function run:Skip() run:Stop("skipped") end

	-- Prepare: anything that loads happens before the first picture
	local tracks, assets = {}, {}
	for _, c in ipairs(scene.clips or {}) do
		local track = c.track
		if not track then
			local animator = find(scene, c.actor):FindFirstChildWhichIsA("Animator", true)
			local animation = make("Animation", { AnimationId = c.animation })
			table.insert(assets, animation)
			track = animator:LoadAnimation(animation)
			track.Priority = Enum.AnimationPriority.Action4
		end
		table.insert(tracks, { at = c.at, track = track, fade = c.fade or 0.1, speed = c.speed or 1 })
	end
	for _, s in ipairs(scene.sounds or {}) do table.insert(assets, s.sound) end
	if #assets > 0 then
		local ready = false
		task.spawn(function()
			pcall(function() ContentProvider:PreloadAsync(assets) end)
			ready = true
		end)
		local limit = os.clock() + (scene.wait or 3)
		while not ready and os.clock() < limit do task.wait() end
		if not run.Playing then return run end -- stopped while loading
	end

	-- Take over: interface, controls, prompts, camera
	local gui = player:WaitForChild("PlayerGui")
	for _, g in ipairs(gui:GetChildren()) do
		if g:IsA("ScreenGui") and g.Enabled and not g:GetAttribute("KeepInCutscene") then
			g.Enabled = false
			later(function() g.Enabled = true end)
		end
	end
	for _, kind in ipairs({ "PlayerList", "Health", "Backpack", "Chat", "EmotesMenu" }) do
		pcall(function()
			local item = Enum.CoreGuiType[kind]
			if StarterGui:GetCoreGuiEnabled(item) then
				StarterGui:SetCoreGuiEnabled(item, false)
				later(function() StarterGui:SetCoreGuiEnabled(item, true) end)
			end
		end)
	end
	pcall(function()
		local controls = require(player.PlayerScripts.PlayerModule):GetControls()
		controls:Disable()
		later(function() controls:Enable() end)
	end)
	if ProximityPromptService.Enabled then
		ProximityPromptService.Enabled = false
		later(function() ProximityPromptService.Enabled = true end)
	end
	local ui = screen(scene, gui)
	later(function() ui.back:Destroy() ui.front:Destroy() end)
	local depth = make("DepthOfFieldEffect", { Name = "CutsceneFocus", FarIntensity = 0, NearIntensity = 0, Enabled = false }, camera)
	later(function() depth:Destroy() end)
	local lamps = {}
	later(function() for _, l in ipairs(lamps) do l.part:Destroy() end end)
	later(function() for _, t in ipairs(tracks) do if t.started and t.track.IsPlaying and not run.natural then t.track:Stop(0.2) end end end)
	later(function() for _, s in ipairs(scene.sounds or {}) do if s.started and not s.keep then s.sound:Stop() end s.started = nil end end)

	local links = {}
	later(function() for _, l in ipairs(links) do l:Disconnect() end end)
	table.insert(links, player.CharacterRemoving:Connect(function() run:Stop("died") end))
	local human = player.Character and player.Character:FindFirstChildOfClass("Humanoid")
	if human then table.insert(links, human.Died:Connect(function() run:Stop("died") end)) end

	local holding, held = false, 0
	if ui.skip then
		local function press(down)
			holding = down
			if down and scene.skip == "tap" then run:Skip() end
		end
		table.insert(links, ui.skip.InputBegan:Connect(function(input)
			if input.UserInputType == Enum.UserInputType.Touch or input.UserInputType == Enum.UserInputType.MouseButton1 then press(true) end
		end))
		table.insert(links, ui.skip.InputEnded:Connect(function() press(false) end))
		ContextActionService:BindActionAtPriority("CutsceneSkip", function(_, state)
			press(state == Enum.UserInputState.Begin)
			return Enum.ContextActionResult.Sink
		end, false, 3000, Enum.KeyCode.ButtonB, Enum.KeyCode.Backspace)
		later(function() ContextActionService:UnbindAction("CutsceneSkip") end)
	end

	local function light(p)
		local want = p.shot.light and LAMPS[p.shot.light]
		for i = 1, 2 do
			local set = want and want[i]
			if set and p.subject then
				local lamp = lamps[i]
				if not lamp then
					local part = make("Part", { Name = "CutsceneLamp", Anchored = true, CanCollide = false, CanQuery = false, CanTouch = false, Transparency = 1, Size = Vector3.new(0.2, 0.2, 0.2) }, workspace)
					lamp = { part = part, bulb = make("SpotLight", { Face = Enum.NormalId.Front }, part) }
					lamps[i] = lamp
				end
				local tall = p.subject.tall
				local out = CFrame.Angles(0, math.rad(set[1]), 0):VectorToWorldSpace(flat(p.cframe.Position - p.focus))
				local from = p.focus + out * tall * 1.5 * math.cos(math.rad(set[2])) + UP * tall * 1.5 * math.sin(math.rad(set[2]))
				lamp.part.CFrame = CFrame.lookAt(from, p.focus - UP * tall * 0.15)
				lamp.bulb.Brightness, lamp.bulb.Angle, lamp.bulb.Color, lamp.bulb.Shadows = set[3], set[4], set[5], set[6]
				lamp.bulb.Range, lamp.bulb.Enabled = math.min(tall * 4, 60), true
			elseif lamps[i] then
				lamps[i].bulb.Enabled = false
			end
		end
	end

	local function show(t)
		local p = Cutscene.pose(scene, t, memo)
		local view = camera.ViewportSize
		local aspect = view.X / math.max(view.Y, 1)
		if camera.CameraType ~= Enum.CameraType.Scriptable then camera.CameraType = Enum.CameraType.Scriptable end -- the normal camera scripts may take it back
		local bar = bars(scene, aspect)
		camera.CFrame, camera.Focus, camera.FieldOfView = p.cframe, CFrame.new(p.focus), fit(p.fov, aspect, bar)
		local near = p.shot.focus ~= false and not p.shot.path and not (p.subject and p.subject.pair) and (p.shot.size == "close" or p.shot.size == "insert") and 0.5
			or p.shot.focus ~= false and not p.shot.path and (p.shot.size or "medium") == "medium" and not p.shot.over and 0.25 or 0
		depth.Enabled = near > 0
		if near > 0 then
			depth.FarIntensity, depth.FocusDistance = near, (p.cframe.Position - p.focus).Magnitude
			depth.InFocusRadius = math.max(p.subject.tall * 0.7, 2)
		end
		light(p)
		bar *= pulse(t, 0, total + 1, 0.35)
		ui.top.Size, ui.bottom.Size = UDim2.fromScale(1, bar), UDim2.fromScale(1, bar)
		local over = scene.finish == "dip" and math.clamp(1 - (total - t) / 0.25, 0, 1) or 0
		ui.black.BackgroundTransparency, ui.white.BackgroundTransparency = 1 - math.max(p.black, over), 1 - p.white
		if p.line then
			ui.line.Text = (p.line.who and '<font color="#FFD866">' .. (p.line.name or p.line.who) .. ":</font> " or "") .. p.line.text
			shown(ui.line, 1)
		else
			shown(ui.line, 0)
		end
		if scene.title then
			ui.title.Text, ui.sub.Text = scene.title.text, scene.title.sub or ""
			shown(ui.title, p.title)
			shown(ui.sub, pulse(t, scene.title.at + 0.2, scene.title.at + (scene.title.time or 2.6), 0.25))
		end
	end

	local function advance(dt)
		run.Time += dt * run.Speed
		local t = math.min(run.Time, total)
		for _, c in ipairs(tracks) do
			if not c.started and t >= c.at then
				c.started = true
				c.track:Play(c.fade, 1, c.speed * run.Speed)
				if t - c.at > 0.1 then c.track.TimePosition = (t - c.at) * c.speed end
			end
		end
		for _, s in ipairs(scene.sounds or {}) do
			if not s.started and t >= s.at then
				s.started = true
				s.sound.TimePosition = t - s.at
				s.sound:Play()
			end
		end
		fire(t)
		if not run.Playing then return end -- a call may have stopped the scene
		show(t)
		if ui.skip then
			ui.skip.Visible = run.Time > 0.6 or holding
			held = holding and held + dt or 0
			ui.fill.Size = UDim2.fromScale(math.clamp(held / 0.8, 0, 1), 1)
			if held >= 0.8 then run:Skip() return end
		end
		if run.Time >= total then
			run.natural = true
			finish("done")
		end
	end

	run.Time = options.from or 0
	fire(run.Time - 0.001, true) -- somebody who joins late only gets what the game needs
	RunService:BindToRenderStep("Cutscene", Enum.RenderPriority.Camera.Value + 1, function(dt)
		local ok, problem = pcall(advance, dt)
		if not ok then
			warn("Cutscene stopped: " .. tostring(problem))
			run:Stop("error")
		end
	end)
	return run
end

-- A copy of a character that only this client sees, for scenes on a marked spot. It vanishes with destroy().
function Cutscene.double(character, where)
	local before = character.Archivable
	character.Archivable = true
	local copy = character:Clone()
	character.Archivable = before
	for _, d in ipairs(copy:GetDescendants()) do
		if d:IsA("LuaSourceContainer") or d:IsA("Sound") or d:IsA("ForceField") then d:Destroy() end
	end
	copy.Name = "CutsceneDouble"
	local human = copy:FindFirstChildOfClass("Humanoid")
	if human then human.DisplayDistanceType = Enum.HumanoidDisplayDistanceType.None end
	copy.HumanoidRootPart.Anchored = true
	copy:PivotTo(where)
	copy.Parent = workspace
	local hide = RunService.PreRender:Connect(function() -- the camera scripts reset this, so it is set every frame
		for _, p in ipairs(character:GetDescendants()) do if p:IsA("BasePart") then p.LocalTransparencyModifier = 1 end end
	end)
	return copy, function()
		hide:Disconnect()
		for _, p in ipairs(character:GetDescendants()) do if p:IsA("BasePart") then p.LocalTransparencyModifier = 0 end end
		copy:Destroy()
	end
end

return Cutscene
