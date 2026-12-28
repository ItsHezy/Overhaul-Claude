--!nocheck
-- Builds, previews and checks character animations for Roblox (R15, R6 and custom rigs).
-- Load once per Studio session, in Edit mode. After that only send short calls:
--     local A = shared.OverhaulAnim
--     local clip = A.presets.punch()                  -- or your own table, or A.gait{ speed = 16, kind = "run" }
--     print(A.check(clip))                            -- text report
--     print(A.preview(clip))                          -- film strip in the sky, prints the camera for a screenshot
--     A.clear()                                       -- removes the film strip
--     A.build(clip)                                   -- KeyframeSequence in ServerStorage.OverhaulAnimations
-- The strip is never saved with the place. build() only replaces sequences it made itself.
--
-- CLIP  { name, length, loop, priority, drag, only, fps, stepped, speed, marks = { Hit = 0.2 }, poses = { ... } }
--   drag    how much arms and head trail behind the body, 0 to 2 (default 1 for loops, 0.6 otherwise)
--   only    "upper": leave the legs to the running animation
--   stepped true with fps = 12: jumps from pose to pose, for pixel style
--   speed   studs per second the character travels, only to check for sliding feet
-- POSE  { t = seconds, ease = ..., hips = {}, chest = {}, head = {}, RArm = {}, LArm = {}, RLeg = {}, LLeg = {}, ... }
--   A body part you do not mention keeps moving between the poses that do. Inside a part, everything left out is 0.
--   Angles in degrees. Positive is always forward, right, up or outward:
--   hips, chest   lean (forward), turn (to its right), tilt (to its right); hips also x (right), y (up), z (forward) in studs
--   head          nod (down), turn, tilt
--   RArm, LArm    swing (0 hangs, 90 straight ahead, 180 up), out (away from the body), bend (elbow 0-150),
--                 twist (forearm towards the belly), wrist (hand up)
--   RLeg, LLeg    swing, out, bend (knee), foot (toes up)
--   RFoot, LFoot  instead of a leg: x (right), y (height), z (forward) in studs from the standing pose, pitch (toes up).
--                 The knee follows, and the body sinks when the legs get too short. Use it whenever a foot is on the ground.
--   joints        { PartName = { x, y, z } } raw degrees, for custom rigs such as pets
--   ease          how the movement arrives at this pose: flow (default, passes through without stopping), inout, in, out,
--                 snap (very fast, then settles), over (overshoots), hold (waits, then jumps), linear

local A = {}
local rad, deg, sin, cos, sqrt, abs, max, min = math.rad, math.deg, math.sin, math.cos, math.sqrt, math.abs, math.max, math.min
local function clamp(v, lo, hi) return max(lo, min(hi, v)) end
local X, Y = Vector3.new(1, 0, 0), Vector3.new(0, 1, 0)
local function LOWER(part) return string.find(part, "Leg") or string.find(part, "Foot") or part == "LowerTorso" end

-- Rigs ---------------------------------------------------------------------
-- rig = { kind, ground, size = { part = Vector3 }, joints = { { part, parent, c0, c1 }, parents first } }
function A.readRig(model)
	local found, size = {}, {}
	local function add(part, parent, c0, c1)
		if part and parent and part:IsA("BasePart") and parent:IsA("BasePart") then
			found[part.Name] = { part = part.Name, parent = parent.Name, c0 = c0, c1 = c1 }
			size[part.Name], size[parent.Name] = part.Size, parent.Size
		end
	end
	for _, d in ipairs(model:GetDescendants()) do
		if d:IsA("Motor6D") then
			add(d.Part1, d.Part0, d.C0, d.C1)
		elseif d.ClassName == "AnimationConstraint" and d.Attachment0 and d.Attachment1 then
			add(d.Attachment1.Parent, d.Attachment0.Parent, d.Attachment0.CFrame, d.Attachment1.CFrame)
		end
	end
	local rig = { model = model, size = size, joints = {} }
	local placed = {}
	for name in pairs(size) do if not found[name] then rig.root = rig.root or name placed[name] = true end end
	local left = true
	while left do
		left = false
		local names = {}
		for name in pairs(found) do table.insert(names, name) end
		table.sort(names)
		for _, name in ipairs(names) do
			if placed[found[name].parent] and not placed[name] then
				table.insert(rig.joints, found[name])
				placed[name], left = true, true
			end
		end
	end
	return A.finishRig(rig)
end

function A.finishRig(rig)
	rig.by = {}
	for _, j in ipairs(rig.joints) do rig.by[j.part] = j end
	rig.kind = rig.by.LeftUpperArm and "R15" or rig.by["Left Arm"] and "R6" or "custom"
	rig.ground = 0
	local rest = A.pose(rig, {})
	for name, cf in pairs(rest) do
		local s = rig.size[name] / 2
		for _, x in ipairs({ -1, 1 }) do for _, y in ipairs({ -1, 1 }) do for _, z in ipairs({ -1, 1 }) do
			rig.ground = min(rig.ground, (cf * Vector3.new(s.X * x, s.Y * y, s.Z * z)).Y)
		end end end
	end
	rig.rest = rest
	if rig.kind == "R15" then
		for _, side in ipairs({ "Right", "Left" }) do
			local hip, knee, ankle = rig.by[side .. "UpperLeg"], rig.by[side .. "LowerLeg"], rig.by[side .. "Foot"]
			rig[side] = {
				upper = hip.c1.Position.Y - knee.c0.Position.Y, lower = knee.c1.Position.Y - ankle.c0.Position.Y,
				foot = rig.size[side .. "Foot"].Z / 2, sole = ankle.c1.Position.Y + rig.size[side .. "Foot"].Y / 2,
				ankle = rest[side .. "Foot"] * ankle.c1.Position,
			}
		end
	end
	return rig
end

-- Part positions from joint movements (given in body axes), root part at the origin.
function A.pose(rig, moves)
	local at = { [rig.root] = CFrame.new() }
	for _, j in ipairs(rig.joints) do
		local q = j.c0.Rotation
		local local_ = moves[j.part] and q:Inverse() * moves[j.part] * q or CFrame.new()
		at[j.part] = at[j.parent] * j.c0 * local_ * j.c1:Inverse()
	end
	return at
end

local standard = {}
function A.rig(which)
	if type(which) == "table" then return which end
	if which and which ~= "R15" and which ~= "R6" then return A.readRig(which) end
	which = which or "R15"
	if not standard[which] then
		local model = game:GetService("Players"):CreateHumanoidModelFromDescription(
			Instance.new("HumanoidDescription"), Enum.HumanoidRigType[which])
		standard[which] = A.readRig(model)
	end
	return standard[which]
end

-- Curves -------------------------------------------------------------------
local EASE = {
	linear = function(u) return u end,
	inout = function(u) return u * u * (3 - 2 * u) end,
	["in"] = function(u) return u ^ 2.6 end,
	out = function(u) return 1 - (1 - u) ^ 2.6 end,
	snap = function(u) return 1 - (1 - u) ^ 5 end,
	over = function(u) local v = u - 1 return 1 + 2.9 * v ^ 3 + 1.9 * v ^ 2 end,
	hold = function(u) return u >= 1 and 1 or 0 end,
}

local function curve(keys, length, loop)
	table.sort(keys, function(a, b) return a.t < b.t end)
	if loop and #keys > 1 then
		if keys[1].t > 0.0001 or keys[#keys].t < length - 0.0001 then
			local first, last = keys[1], keys[#keys]
			table.insert(keys, { t = first.t + length, v = first.v, ease = first.ease })
			table.insert(keys, 1, { t = last.t - length, v = last.v, ease = last.ease })
		end
	end
	local n = #keys
	local slope = {}
	for i = 1, n do -- monotone tangents: no overshoot, no stop at every pose
		local a, b, c = keys[i - 1], keys[i], keys[i + 1]
		if loop and n > 2 then
			a = a or { t = keys[n - 1].t - length, v = keys[n - 1].v }
			c = c or { t = keys[2].t + length, v = keys[2].v, ease = keys[2].ease }
		end
		slope[i] = 0
		if a and c and (b.ease or "flow") == "flow" and (c.ease or "flow") == "flow" then
			local s1, s2 = (b.v - a.v) / max(b.t - a.t, 1e-4), (c.v - b.v) / max(c.t - b.t, 1e-4)
			if s1 * s2 > 0 then
				local w1, w2 = 2 * (c.t - b.t) + (b.t - a.t), (c.t - b.t) + 2 * (b.t - a.t)
				slope[i] = (w1 + w2) / (w1 / s1 + w2 / s2)
			end
		end
	end
	return function(t)
		if n == 1 or t <= keys[1].t then return keys[1].v end
		if t >= keys[n].t then return keys[n].v end
		local i = 1
		while keys[i + 1].t < t do i += 1 end
		local a, b = keys[i], keys[i + 1]
		local h = max(b.t - a.t, 1e-4)
		local u = (t - a.t) / h
		local ease = b.ease or "flow"
		if ease ~= "flow" then return a.v + (b.v - a.v) * (EASE[ease] or EASE.inout)(u) end
		local u2, u3 = u * u, u * u * u
		return (2 * u3 - 3 * u2 + 1) * a.v + (u3 - 2 * u2 + u) * h * slope[i] + (3 * u2 - 2 * u3) * b.v + (u3 - u2) * h * slope[i + 1]
	end
end

-- Later parts of a limb follow the body: seconds of delay at drag = 1.
local LAG = { hips = 0, chest = 0.025, head = 0.05, RArm = 0.035, LArm = 0.035 }
local LAG_FIELD = { bend = 0.07, wrist = 0.1 }

local function compile(clip)
	if clip._curves then return clip._curves end
	local keys, last, flat = {}, 0, {}
	for i, pose in ipairs(clip.poses) do
		last = max(last, pose.t)
		flat[i] = {}
		for group, fields in pairs(pose) do
			if type(fields) == "table" then
				keys[group], flat[i][group] = keys[group] or {}, {}
				for field, value in pairs(fields) do
					local raw = type(value) == "table"
					for k, number in ipairs(raw and value or { value }) do
						local id = raw and field .. "#" .. k or field
						keys[group][id] = keys[group][id] or {}
						flat[i][group][id] = number
					end
				end
			end
		end
	end
	clip.length = clip.length or last
	for i, pose in ipairs(clip.poses) do
		for group, given in pairs(flat[i]) do
			for id, list in pairs(keys[group]) do
				table.insert(list, { t = pose.t, v = given[id] or 0, ease = pose.ease })
			end
		end
	end
	local curves = {}
	for group, fields in pairs(keys) do
		curves[group] = {}
		for field, list in pairs(fields) do curves[group][field] = curve(list, clip.length, clip.loop) end
	end
	clip._curves = curves
	return curves
end

local function reader(clip, t)
	local curves = compile(clip)
	local drag = clip.drag or (clip.loop and 1 or 0.6)
	return function(group, field)
		local f = curves[group] and curves[group][field]
		if not f then return 0 end
		local lag = drag * (LAG_FIELD[field] or LAG[group] or 0)
		local when = t - lag
		if clip.loop then
			when = when % clip.length
		elseif lag > 0 then
			when = t - lag * clamp((clip.length - t) / (3 * lag), 0, 1) -- arrive on time at the end
		end
		return f(when)
	end
end

-- Solving ------------------------------------------------------------------
local function trunk(get, group, share)
	share = -rad(share or 1)
	return CFrame.Angles(0, share * get(group, "turn"), 0) * CFrame.Angles(share * get(group, "lean"), 0, 0)
		* CFrame.Angles(0, 0, share * get(group, "tilt"))
end
local function limb(get, group, side)
	return CFrame.Angles(rad(get(group, "swing")), 0, 0) * CFrame.Angles(0, 0, side * rad(get(group, "out")))
		* CFrame.Angles(0, side * rad(get(group, "twist")), 0)
end

-- Ankle position and foot rotation. The foot rolls over toes or heel, so it never dips into the floor.
local function footTarget(get, leg, group)
	local p = rad(get(group, "pitch"))
	local toe = p < 0 and 1 or -1 -- which end stays down
	local high = leg.sole * cos(p) + leg.foot * sin(abs(p))
	local slide = leg.foot * (1 - cos(p)) + leg.sole * sin(abs(p))
	local at = leg.ankle + Vector3.new(get(group, "x"), get(group, "y") + high - leg.sole, -get(group, "z") - toe * slide)
	return at, CFrame.Angles(p, 0, 0)
end

local SIDES = { { "Right", "RArm", "RLeg", "RFoot", 1 }, { "Left", "LArm", "LLeg", "LFoot", -1 } }

local function solveR15(rig, clip, get)
	local curves, moves = compile(clip), {}
	local hipsAt = Vector3.new(get("hips", "x"), get("hips", "y"), -get("hips", "z"))
	local turn = trunk(get, "hips")
	local root, sink = rig.by.LowerTorso, 0
	for _, s in ipairs(SIDES) do -- sink until both standing legs reach the ground
		if curves[s[4]] then
			local leg = rig[s[1]]
			local at = footTarget(get, leg, s[4])
			local pelvis = root.c0 * CFrame.new(hipsAt) * turn * root.c1:Inverse()
			local hip = pelvis * rig.by[s[1] .. "UpperLeg"].c0.Position
			local flat = Vector3.new(at.X - hip.X, 0, at.Z - hip.Z).Magnitude
			local reach = 0.992 * (leg.upper + leg.lower)
			local tall = sqrt(max(reach * reach - flat * flat, 0.04))
			local grounded = clamp(1 - get(s[4], "y") / 0.35, 0, 1)
			sink = max(sink, grounded * (hip.Y - at.Y - tall))
		end
	end
	moves.LowerTorso = CFrame.new(hipsAt - Y * sink) * turn
	moves.UpperTorso = trunk(get, "chest")
	moves.Head = CFrame.Angles(0, -rad(get("head", "turn")), 0) * CFrame.Angles(-rad(get("head", "nod")), 0, 0)
		* CFrame.Angles(0, 0, -rad(get("head", "tilt")))
	local pelvis = root.c0 * moves.LowerTorso * root.c1:Inverse()
	for _, s in ipairs(SIDES) do
		local name, arm, leg, foot, side = s[1], s[2], s[3], s[4], s[5]
		moves[name .. "UpperArm"] = limb(get, arm, side)
		moves[name .. "LowerArm"] = CFrame.Angles(rad(get(arm, "bend")), 0, 0)
		moves[name .. "Hand"] = CFrame.Angles(rad(get(arm, "wrist")), 0, 0)
		if curves[foot] then
			local L = rig[name]
			local at, flat = footTarget(get, L, foot)
			local hip = pelvis * rig.by[name .. "UpperLeg"].c0.Position
			local way = at - hip
			local d = clamp(way.Magnitude, abs(L.upper - L.lower) + 0.05, 0.998 * (L.upper + L.lower))
			local u = way.Unit
			local ahead = turn * Vector3.new(0, 0, -1) + X * (side * 0.12) -- knees point forward and slightly out
			local hinge = u:Cross(ahead).Unit
			local a = math.acos(clamp((L.upper ^ 2 + d * d - L.lower ^ 2) / (2 * L.upper * d), -1, 1))
			local k = math.pi - math.acos(clamp((L.upper ^ 2 + L.lower ^ 2 - d * d) / (2 * L.upper * L.lower), -1, 1))
			local up = -(CFrame.fromAxisAngle(hinge, a) * u)
			local thigh = CFrame.fromMatrix(Vector3.new(), hinge, up, hinge:Cross(up))
			local shin = thigh * CFrame.Angles(-k, 0, 0)
			moves[name .. "UpperLeg"] = pelvis.Rotation:Inverse() * thigh
			moves[name .. "LowerLeg"] = CFrame.Angles(-k, 0, 0)
			moves[name .. "Foot"] = shin:Inverse() * flat
		else
			moves[name .. "UpperLeg"] = limb(get, leg, side)
			moves[name .. "LowerLeg"] = CFrame.Angles(-rad(get(leg, "bend")), 0, 0)
			moves[name .. "Foot"] = CFrame.Angles(rad(get(leg, "foot")), 0, 0)
		end
	end
	return moves
end

-- R6 has no elbows, knees or waist: solve as R15, point each stiff limb at the hand or foot,
-- and lift or lower the body until the standing leg touches the floor.
local function aim(up, right)
	right = (right - up * right:Dot(up)).Unit
	return CFrame.fromMatrix(Vector3.new(), right, up, right:Cross(up))
end

local function solveR6(rig, clip, get)
	local like = A.rig("R15")
	local m = solveR15(like, clip, get)
	local at = A.pose(like, m)
	local waist = Vector3.new(0, -1, 0)
	-- one stiff block: the full chest turn would twist the legs around each other
	local body = CFrame.new(waist) * m.LowerTorso * trunk(get, "chest", 0.6) * CFrame.new(-waist)
	local out, half = { Head = m.Head }, rig.size["Right Leg"] / 2
	local legs = {}
	for _, s in ipairs(SIDES) do
		local first, second = m[s[1] .. "UpperArm"], m[s[1] .. "LowerArm"]
		local hand = first * (Vector3.new(0, -0.8, 0) + second * Vector3.new(0, -0.9, 0))
		out[s[1] .. " Arm"] = aim(-hand.Unit, first * X)
		local foot = s[1] .. "Foot"
		local sole = at[foot] * Vector3.new(0, -like.size[foot].Y / 2, 0)
		table.insert(legs, { name = s[1] .. " Leg", side = s[5], goal = sole + Y * (rig.ground - like.ground),
			held = clamp(1 - (sole.Y - like.ground) / 0.35, 0, 1) })
	end
	local lift = 0
	for _ = 1, 4 do
		local need = -math.huge
		for _, leg in ipairs(legs) do
			local hip = body * Vector3.new(leg.side * half.X, -1, 0) + Y * lift
			leg.up = (hip - leg.goal).Unit
			local lowest = hip.Y - 2 * half.Y * leg.up.Y - half.Z * sqrt(max(0, 1 - leg.up.Y ^ 2))
			local gap = rig.ground - lowest
			need = max(need, gap > 0 and gap or gap * leg.held)
		end
		lift += need
	end
	out.Torso = CFrame.new(Y * lift) * body
	for _, leg in ipairs(legs) do
		out[leg.name] = body.Rotation:Inverse() * aim(leg.up, m.LowerTorso.Rotation * X)
	end
	return out
end

local function solve(rig, clip, t)
	if clip._sequence then return clip._sequence(t) end
	local get = reader(clip, t)
	local moves = rig.kind == "R15" and solveR15(rig, clip, get) or rig.kind == "R6" and solveR6(rig, clip, get) or {}
	for name in pairs(compile(clip).joints and rig.by or {}) do
		local x, y, z = get("joints", name .. "#1"), get("joints", name .. "#2"), get("joints", name .. "#3")
		if x ~= 0 or y ~= 0 or z ~= 0 then
			moves[name] = (moves[name] or CFrame.new()) * CFrame.Angles(rad(x), rad(y), rad(z))
		end
	end
	return moves
end

function A.sample(clip, rig, t)
	compile(clip)
	if clip.stepped then t = math.floor(t * (clip.fps or 12) + 0.001) / (clip.fps or 12) end
	local moves = solve(rig, clip, t)
	return A.pose(rig, moves), moves
end

-- Walking and running ------------------------------------------------------
-- The feet move exactly as fast as the ground, so they cannot slide.
-- options: speed (studs/s), kind = "walk" or "run", stride (1), lift (1), bounce (1), lean, arms (1), sway (1), crouch, name
function A.gait(o)
	local run = o.kind == "run" or (o.kind == nil and o.speed >= 12)
	local stride, front, back, share = o.stride or 1, run and 0.7 or 0.8, run and 1.65 or 1.35, run and 0.32 or 0.6
	front, back = front * stride, back * stride
	local T = (front + back) / (o.speed * share)
	local clip = { name = o.name or (run and "Run" or "Walk"), loop = true, length = T, speed = o.speed,
		priority = "Movement", drag = o.drag or 0.6, poses = {} }
	local lift, bounce, arms, sway = o.lift or 1, o.bounce or 1, o.arms or 1, o.sway or 1
	local lean, crouch = o.lean or (run and 11 or 3), o.crouch or 0
	local function foot(p) -- p = 0 touches down, p = share leaves the ground
		p = p % 1
		if p < share then
			local u = p / share
			local roll = clamp((u - (run and 0.45 or 0.55)) / (run and 0.55 or 0.45), 0, 1)
			return { z = front - (front + back) * u, y = 0,
				pitch = (run and 0 or 16 * clamp(1 - u / 0.18, 0, 1)) - (run and 58 or 42) * roll ^ 1.6 }
		end
		local u = (p - share) / (1 - share)
		local go = u * u * (3 - 2 * u)
		go = run and go or 0.5 * go + 0.5 * u
		local up = run and (1.15 * sin(math.pi * u ^ 0.72)) or (0.32 * sin(math.pi * u ^ 0.8))
		return { z = -back + (front + back) * go, y = max(0, up * lift),
			pitch = run and -58 + 64 * u ^ 0.8 - 6 * u ^ 6 or -42 * (1 - u) ^ 1.5 + 16 * u ^ 2 }
	end
	local steps = 32
	for i = 0, steps - 1 do
		local p = i / steps
		local w = 2 * math.pi * p -- right foot touches down at p = 0
		local beat = 2 * w
		local down = share * math.pi -- body lowest while a foot carries it
		local bob = run and 0.17 * -cos(beat - 2 * down * 0.9) or 0.07 * -cos(beat - 0.9)
		table.insert(clip.poses, {
			t = p * T, ease = "linear",
			RFoot = foot(p), LFoot = foot(p + 0.5),
			hips = { y = bob * bounce - (run and 0.12 or 0.05) - crouch, x = sway * (run and 0.05 or 0.1) * sin(w + 0.4),
				lean = lean * 0.45, turn = -(run and 9 or 7) * cos(w), tilt = (run and 3 or 4) * sin(w + 0.4) * sway },
			chest = { lean = lean * 0.55, turn = (run and 20 or 13) * cos(w), tilt = -(run and 2 or 3) * sin(w + 0.4) * sway },
			head = { nod = -lean * 0.7, turn = -(run and 11 or 6) * cos(w) },
			RArm = { swing = (run and -4 - 46 * cos(w) or -22 * cos(w)) * arms, out = run and 9 or 5, twist = run and 14 or 4,
				bend = run and 88 - 22 * cos(w) or 16 - 12 * cos(w), wrist = -9 * cos(w) },
			LArm = { swing = (run and -4 + 46 * cos(w) or 22 * cos(w)) * arms, out = run and 9 or 5, twist = run and 14 or 4,
				bend = run and 88 + 22 * cos(w) or 16 + 12 * cos(w), wrist = 9 * cos(w) },
		})
	end
	clip.marks = { StepRight = 0, StepLeft = T / 2 }
	return clip
end

-- Existing sequences -------------------------------------------------------
-- Lets check() and preview() work on any KeyframeSequence, for example a generated one.
function A.fromSequence(sequence, rig)
	rig = A.rig(rig)
	local tracks, length, marks = {}, 0, {}
	for _, frame in ipairs(sequence:GetKeyframes()) do
		length = max(length, frame.Time)
		for _, d in ipairs(frame:GetDescendants()) do
			if d:IsA("Pose") and d.Weight > 0 and rig.by[d.Name] then
				tracks[d.Name] = tracks[d.Name] or {}
				table.insert(tracks[d.Name], { t = frame.Time, cf = d.CFrame, style = d.EasingStyle.Name, dir = d.EasingDirection.Name })
			elseif d:IsA("KeyframeMarker") then
				marks[d.Name] = frame.Time
			end
		end
	end
	for _, list in pairs(tracks) do table.sort(list, function(a, b) return a.t < b.t end) end
	local function at(t)
		local moves = {}
		for name, list in pairs(tracks) do
			local i = 1
			while list[i + 1] and list[i + 1].t <= t do i += 1 end
			local a, b = list[i], list[i + 1]
			local cf = a.cf
			if b and t > a.t and a.style ~= "Constant" then
				local u = (t - a.t) / max(b.t - a.t, 1e-4)
				if a.style == "Cubic" or a.style == "CubicV2" then
					u = a.dir == "In" and u ^ 3 or a.dir == "Out" and 1 - (1 - u) ^ 3 or u * u * (3 - 2 * u)
				end
				cf = a.cf:Lerp(b.cf, u)
			end
			local q = rig.by[name].c0.Rotation
			moves[name] = q * cf * q:Inverse()
		end
		return moves
	end
	return { name = sequence.Name, loop = sequence.Loop, length = length, marks = marks, poses = {}, _curves = {}, _sequence = at }
end

-- Check --------------------------------------------------------------------
local function angle(a, b)
	local _, turn = (a.Rotation:Inverse() * b.Rotation):ToAxisAngle()
	return deg(abs(turn))
end

function A.check(clip, rig)
	rig = A.rig(rig)
	compile(clip)
	local notes, rate = {}, 60
	local n = max(2, math.floor(clip.length * rate + 0.5))
	local dt = clip.length / n
	local frames = {}
	for i = 0, n do
		local parts, moves = A.sample(clip, rig, clip.loop and i == n and 0 or i * dt)
		frames[i] = { parts = parts, moves = moves }
	end
	local r15 = rig.kind == "R15"
	local hands = r15 and { "RightHand", "LeftHand" } or { "Right Arm", "Left Arm" }
	local feet = r15 and { "RightFoot", "LeftFoot" } or { "Right Leg", "Left Leg" }
	local function tip(i, part) return frames[i].parts[part] * Vector3.new(0, -rig.size[part].Y / 2, 0) end

	-- how much every joint moves, and jumps between two frames
	local still, jump, jumpAt, jumpPart, travel = {}, 0, 0, "", {}
	for _, j in ipairs(rig.joints) do
		local most = 0
		for i = 1, n do
			local a, b = frames[i - 1].moves[j.part] or CFrame.new(), frames[i].moves[j.part] or CFrame.new()
			local step = angle(a, b)
			if step > jump and not clip.stepped then jump, jumpAt, jumpPart = step, i * dt, j.part end
			local first = frames[0].moves[j.part] or CFrame.new()
			most = max(most, angle(first, b), (first.Position - b.Position).Magnitude * 40)
		end
		travel[j.part] = most
		if most < 1 and not string.find(j.part, "Hand") and not (clip.only == "upper" and LOWER(j.part)) then
			table.insert(still, j.part)
		end
	end
	if #still > 0 then table.insert(notes, "never move: " .. table.concat(still, ", ")) end
	if jump > (clip.loop and 45 or 80) then table.insert(notes, ("%s jumps %d degrees in 1/60 s at %.2f s"):format(jumpPart, jump, jumpAt)) end

	if rig.kind ~= "custom" then
		-- feet: under the floor, sliding
		local deepest, worst = 0, 0
		for _, part in ipairs(feet) do
			local s = rig.size[part] / 2
			local slip, held = 0, 0
			local function sole(i) -- lowest corner of the foot
				local low
				for _, x in ipairs({ -1, 1 }) do for _, z in ipairs({ -1, 1 }) do
					local p = frames[i].parts[part] * Vector3.new(s.X * x, -s.Y, s.Z * z)
					if not low or p.Y < low.Y then low = p end
				end end
				return low
			end
			for i = 0, n do deepest = min(deepest, sole(i).Y - rig.ground) end
			for i = 1, n do
				local a, b = sole(i - 1), sole(i)
				if a.Y - rig.ground < 0.06 and b.Y - rig.ground < 0.06 then
					local centre = frames[i].parts[part].Position - frames[i - 1].parts[part].Position
					local ground = Vector3.new(0, 0, (clip.speed or 0) * dt)
					local move = Vector3.new(b.X - a.X, 0, b.Z - a.Z) - ground
					if (Vector3.new(centre.X, 0, centre.Z) - ground).Magnitude < move.Magnitude then
						move = Vector3.new(centre.X, 0, centre.Z) - ground -- the foot rolls to its other end
					end
					slip, held = slip + move.Magnitude, held + dt
				end
			end
			if held > 0.05 then worst = max(worst, slip / held) end
		end
		if deepest < (r15 and -0.08 or -0.25) then table.insert(notes, ("a foot goes %.2f studs into the floor"):format(-deepest)) end
		if worst > 1.2 and r15 and not clip.stepped then table.insert(notes, ("feet slide about %.1f studs per second while they stand"):format(worst)) end

		-- hands: rhythm, reach, both the same, through the body
		local function speeds(part)
			local list, top, sum, when = {}, 0, 0, 0
			for i = 1, n do
				list[i] = (tip(i, part) - tip(i - 1, part)).Magnitude / dt
				sum += list[i]
				if list[i] > top then top, when = list[i], i * dt end
			end
			return top, sum / n, when
		end
		local topR, meanR, whenR = speeds(hands[1])
		local topL, meanL, whenL = speeds(hands[2])
		local lead, top, mean, when = hands[1], topR, meanR, whenR
		if topL > topR then lead, top, mean, when = hands[2], topL, meanL, whenL end
		if not clip.loop and top > 3 then
			table.insert(notes, ("info: %s is fastest at %.2f s with %.0f studs per second"):format(lead, when, top))
			if top < 2.2 * mean then table.insert(notes, "even speed all the way, needs slower and faster parts") end
			local far, farAt = 0, 0
			for i = 0, n do
				local d = -tip(i, lead).Z
				if d > far then far, farAt = d, i * dt end
			end
			local hit = clip.marks and (clip.marks.Hit or clip.marks.Impact)
			if hit then
				local back = 0
				for i = 0, math.floor(hit / dt) do back = max(back, (tip(0, lead) - tip(i, lead)).Z * -1) end
				if back < 0.25 then table.insert(notes, "no wind-up: the hand never moves back before the hit") end
				if abs(farAt - hit) > 0.08 and abs(when - hit) > 0.1 then
					table.insert(notes, ("mark Hit is at %.2f s, but the hand reaches furthest at %.2f s"):format(hit, farAt))
				end
				local bodyPart = r15 and "UpperTorso" or "Torso"
				if angle(frames[0].parts[bodyPart], frames[clamp(math.floor(hit / dt), 0, n)].parts[bodyPart]) < 10 then
					table.insert(notes, "only the arm hits, turn hips and chest into it")
				end
			end
		end
		local same = 0
		for i = 0, n do
			local a, b = tip(i, hands[1]), tip(i, hands[2])
			if (Vector3.new(-a.X, a.Y, a.Z) - b).Magnitude < 0.12 then same += 1 end
		end
		if same > 0.9 * n and travel[r15 and "RightUpperArm" or hands[1]] > 8 then table.insert(notes, "both arms do exactly the same, offset one of them") end
		local chest, inside = r15 and "UpperTorso" or "Torso", 0
		for i = 0, n do
			for _, part in ipairs(hands) do
				local p = frames[i].parts[chest]:Inverse() * tip(i, part)
				local s = rig.size[chest] / 2
				if abs(p.X) < s.X - 0.15 and abs(p.Y) < s.Y - 0.1 and abs(p.Z) < s.Z - 0.1 then inside += 1 end
			end
		end
		if inside > 1 then table.insert(notes, "a hand goes through the body") end
	end

	if clip.loop then
		local gap = 0
		for _, j in ipairs(rig.joints) do
			local m = function(i) return frames[i].moves[j.part] or CFrame.new() end
			if clip._sequence then
				local _, last = A.sample(clip, rig, clip.length)
				gap = max(gap, angle(m(0), last[j.part] or CFrame.new()))
			end
		end
		if gap > 3 then table.insert(notes, ("the loop jumps by %d degrees at the end"):format(gap)) end
	end

	local lines = { ("== %s, %s, %.2f s%s =="):format(clip.name or "clip", rig.kind, clip.length, clip.loop and ", loop" or "") }
	local problems = 0
	for _, note in ipairs(notes) do
		if not string.find(note, "^info") then problems += 1 end
		table.insert(lines, "- " .. note)
	end
	if problems == 0 then table.insert(lines, "- ok") end
	return table.concat(lines, "\n")
end

-- Film strip ---------------------------------------------------------------
-- Which moments to show: evenly spaced, plus every mark.
function A.moments(clip, count)
	compile(clip)
	local list = {}
	for i = 0, count - 1 do table.insert(list, clip.length * i / (clip.loop and count or count - 1)) end
	for _, t in pairs(clip.marks or {}) do
		local best = 1
		for i, other in ipairs(list) do if abs(other - t) < abs(list[best] - t) then best = i end end
		list[best] = t
	end
	table.sort(list)
	return list
end

function A.clear()
	local old = workspace:FindFirstChild("OverhaulPreview")
	if old then old:Destroy() end
end

-- Lower row from the side, upper row from the front. Right limbs orange, left limbs blue, white dots = path of the hands.
function A.preview(clip, rig, count, where)
	rig = A.rig(rig)
	count = count or 8
	A.clear()
	local folder = Instance.new("Folder")
	folder.Name, folder.Archivable = "OverhaulPreview", false -- never saved
	local origin = where or Vector3.new(0, 1500, 0)
	local gap, rows = 5.5, { { 0, math.rad(-90) }, { 8, math.rad(150) } }
	local function box(size, cf, colour, name)
		local p = Instance.new("Part")
		p.Anchored, p.CanCollide, p.CastShadow = true, false, false
		p.Size, p.CFrame, p.Color, p.Name = size, cf, colour, name
		p.Material, p.TopSurface, p.BottomSurface = Enum.Material.SmoothPlastic, Enum.SurfaceType.Smooth, Enum.SurfaceType.Smooth
		p.Parent = folder
		return p
	end
	local moments = A.moments(clip, count)
	for _, row in ipairs(rows) do
		for i, t in ipairs(moments) do
			local base = CFrame.new(origin + Vector3.new((i - (count + 1) / 2) * gap, row[1] - rig.ground, 0)) * CFrame.Angles(0, row[2], 0)
			for name, cf in pairs((A.sample(clip, rig, t))) do
				if name ~= rig.root or rig.kind == "custom" then
					local colour = string.find(name, "Right") and Color3.fromRGB(255, 150, 60)
						or string.find(name, "Left") and Color3.fromRGB(80, 160, 255) or Color3.fromRGB(225, 225, 225)
					box(rig.size[name], base * cf, colour, name)
				end
			end
			if rig.kind ~= "custom" then
				for _, part in ipairs(rig.kind == "R15" and { "RightHand", "LeftHand" } or { "Right Arm", "Left Arm" }) do
					for k = 1, 5 do
						local before = max(0, t - k / 30)
						local cf = A.sample(clip, rig, before)[part]
						box(Vector3.one * 0.14, base * cf * CFrame.new(0, -rig.size[part].Y / 2, 0), Color3.new(1, 1, 1), "path")
					end
				end
			end
			local floor = box(Vector3.new(gap - 0.3, 0.1, 5), CFrame.new(origin + Vector3.new((i - (count + 1) / 2) * gap, row[1] - 0.05, 0)),
				Color3.fromRGB(70, 75, 85), "floor")
			local sign = Instance.new("BillboardGui")
			sign.Size, sign.StudsOffsetWorldSpace, sign.AlwaysOnTop = UDim2.fromScale(4, 0.8), Vector3.new(0, 6.6, 0), true
			local text = Instance.new("TextLabel")
			text.Size, text.BackgroundTransparency, text.TextScaled = UDim2.fromScale(1, 1), 1, true
			text.TextColor3, text.Font = Color3.new(1, 1, 1), Enum.Font.GothamBold
			text.Text = ("%.2f s"):format(t)
			for name, at in pairs(clip.marks or {}) do if abs(at - t) < 0.001 then text.Text ..= " " .. name end end
			text.Parent, sign.Parent = sign, floor
		end
	end
	folder.Parent = workspace
	local look = origin + Vector3.new(0, 7.5, 0)
	local from = look + Vector3.new(0, 1, count * gap * 0.5 + 4)
	local times = {}
	for i, t in ipairs(moments) do times[i] = ("%.2f"):format(t) end
	return ("Take a screenshot with camera_position {%d, %d, %d} and look_at_position {%d, %d, %d}, then call A.clear(). Seconds from left to right: %s"):format(
		from.X, from.Y, from.Z, look.X, look.Y, look.Z, table.concat(times, ", "))
end

-- Build --------------------------------------------------------------------
-- where: another folder to put it in, or false to only return it.
function A.build(clip, rig, where)
	rig = A.rig(rig)
	compile(clip)
	local folder, name = where, clip.name or "Clip"
	if where == nil then
		local store = game:GetService("ServerStorage")
		folder = store:FindFirstChild("OverhaulAnimations") or Instance.new("Folder")
		folder.Name, folder.Parent = "OverhaulAnimations", store
	end
	local old = folder and folder:FindFirstChild(name)
	if old and not old:GetAttribute("Overhaul") then name ..= "_new" elseif old then old:Destroy() end
	local sequence = Instance.new("KeyframeSequence")
	sequence.Name, sequence.Loop = name, clip.loop == true
	sequence.Priority = Enum.AnimationPriority[clip.priority or (clip.loop and "Idle" or "Action")]
	sequence:SetAttribute("Overhaul", true)
	local rate = clip.fps or (clip.loop and 30 or 60) -- fast strikes need more keys
	local n = max(1, math.floor(clip.length * rate + 0.5))
	local frames = {}
	for i = 0, n do
		local t = clip.length * i / n
		local _, moves = A.sample(clip, rig, clip.loop and i == n and 0 or t)
		local frame = Instance.new("Keyframe")
		frame.Time = t
		local poses = {}
		local function pose(part)
			if poses[part] then return poses[part] end
			local p = Instance.new("Pose")
			p.Name, p.Weight = part, 0
			poses[part] = p
			local joint = rig.by[part]
			if joint then p.Parent = pose(joint.parent) else p.Parent = frame end
			return p
		end
		for _, j in ipairs(rig.joints) do
			if moves[j.part] and not (clip.only == "upper" and LOWER(j.part)) then
				local p, q = pose(j.part), j.c0.Rotation
				p.CFrame, p.Weight = q:Inverse() * moves[j.part] * q, 1
				p.EasingStyle = clip.stepped and Enum.PoseEasingStyle.Constant or Enum.PoseEasingStyle.Linear
			end
		end
		frame.Parent = sequence
		frames[i] = frame
	end
	for mark, t in pairs(clip.marks or {}) do
		local marker = Instance.new("KeyframeMarker")
		marker.Name = mark
		frames[clamp(math.floor(t / clip.length * n + 0.5), 0, n)]:AddMarker(marker)
	end
	if folder then sequence.Parent = folder end
	return sequence
end

-- Presets: starting points. Change timing, poses and attitude so they fit the character. ----------------
A.presets = {
	idle = function()
		return { name = "Idle", loop = true, length = 3.2, priority = "Idle", drag = 2, poses = {
			{ t = 0, hips = { y = -0.05, x = 0.05, tilt = 1.5 }, chest = { lean = 2, turn = -3, tilt = -1 }, head = { nod = 1, turn = 5 },
				RArm = { swing = 3, out = 7, bend = 14, twist = 8 }, LArm = { swing = 6, out = 9, bend = 18, twist = 10 },
				RFoot = { x = 0.06, z = -0.12 }, LFoot = { x = -0.1, z = 0.12 } },
			{ t = 1.5, hips = { y = -0.09, x = 0.07, tilt = 2 }, chest = { lean = -2, turn = -2, tilt = -1.5 }, head = { nod = 3, turn = 3 },
				RArm = { swing = -1, out = 10, bend = 19, twist = 8 }, LArm = { swing = 2, out = 13, bend = 24, twist = 10 } },
			{ t = 2.3, head = { nod = 0, turn = 9 } },
		} }
	end,
	punch = function()
		local guard = { RArm = { swing = 38, out = 12, bend = 115, twist = 22 }, LArm = { swing = 58, out = 6, bend = 108, twist = 22 } }
		return { name = "Punch", length = 0.64, priority = "Action", drag = 0.12, marks = { Hit = 0.2 }, poses = {
			{ t = 0, hips = { y = -0.12, turn = 8 }, chest = { lean = 6, turn = 10 }, head = { turn = -16, nod = 2 },
				RArm = guard.RArm, LArm = guard.LArm, RFoot = { x = 0.15, z = -0.6 }, LFoot = { x = -0.1, z = 0.5 } },
			{ t = 0.12, ease = "out", hips = { y = -0.22, z = -0.15, turn = 26 }, chest = { lean = -2, turn = 34, tilt = 6 }, head = { turn = -50, nod = 6 },
				RArm = { swing = -28, out = 24, bend = 132, twist = 5, wrist = 12 }, LArm = { swing = 72, bend = 84, twist = 26 },
				RFoot = { x = 0.15, z = -0.6 }, LFoot = { x = -0.11, y = 0.2, z = 0.66 } },
			{ t = 0.2, ease = "in", hips = { y = -0.24, z = 0.55, turn = -24, lean = 8 }, chest = { lean = 10, turn = -36, tilt = -4 }, head = { turn = 48, nod = -6 },
				RArm = { swing = 92, out = -10, bend = 4 }, LArm = { swing = 20, out = 20, bend = 128, twist = 10 },
				RFoot = { x = 0.15, z = -0.6, pitch = -34 }, LFoot = { x = -0.12, z = 0.95 } },
			{ t = 0.28, ease = "out", hips = { y = -0.27, z = 0.62, turn = -28, lean = 9 }, chest = { lean = 12, turn = -42, tilt = -5 }, head = { turn = 54, nod = -7 },
				RArm = { swing = 95, out = -15, bend = 8, wrist = -8 }, LArm = { swing = 14, out = 24, bend = 122, twist = 10 },
				RFoot = { x = 0.15, z = -0.6, pitch = -38 }, LFoot = { x = -0.12, z = 0.95 } },
			{ t = 0.46, RArm = { swing = 52, out = 8, bend = 92, twist = 16 }, RFoot = { x = 0.15, z = -0.6, pitch = -8 }, LFoot = { x = -0.11, y = 0.18, z = 0.7 } },
			{ t = 0.64, ease = "inout", hips = { y = -0.12, turn = 8 }, chest = { lean = 6, turn = 10 }, head = { turn = -16, nod = 2 },
				RArm = guard.RArm, LArm = guard.LArm, RFoot = { x = 0.15, z = -0.6 }, LFoot = { x = -0.1, z = 0.5 } },
		} }
	end,
	slash = function() -- from the right shoulder down to the left hip
		local ready = { RArm = { swing = 45, out = 10, bend = 60, twist = 10, wrist = 20 }, LArm = { swing = 25, out = 15, bend = 50, twist = 15 } }
		return { name = "Slash", length = 0.72, priority = "Action", drag = 0.12, marks = { Trail = 0.17, Hit = 0.24, TrailEnd = 0.32 }, poses = {
			{ t = 0, hips = { y = -0.1, turn = 5 }, chest = { lean = 4, turn = 8 }, head = { turn = -10 },
				RArm = ready.RArm, LArm = ready.LArm, RFoot = { x = 0.12, z = -0.45 }, LFoot = { x = -0.12, z = 0.4 } },
			{ t = 0.16, ease = "out", hips = { y = -0.16, z = -0.12, turn = 26, lean = -4 }, chest = { lean = -10, turn = 34, tilt = 8 }, head = { turn = -48, nod = 8 },
				RArm = { swing = 168, out = 34, bend = 72, wrist = 35 }, LArm = { swing = 68, out = 8, bend = 30, twist = 15 },
				RFoot = { x = 0.12, z = -0.45 }, LFoot = { x = -0.13, y = 0.22, z = 0.62 } },
			{ t = 0.24, ease = "in", hips = { y = -0.3, z = 0.5, turn = -16, lean = 10 }, chest = { lean = 18, turn = -26, tilt = -6 }, head = { turn = 34, nod = -8 },
				RArm = { swing = 78, out = -14, bend = 12, twist = 5, wrist = -10 }, LArm = { swing = -10, out = 28, bend = 62, twist = 10 },
				RFoot = { x = 0.12, z = -0.45, pitch = -30 }, LFoot = { x = -0.15, z = 0.95 } },
			{ t = 0.34, ease = "out", hips = { y = -0.36, z = 0.58, turn = -28, lean = 12 }, chest = { lean = 24, turn = -44, tilt = -8 }, head = { turn = 58, nod = -12 },
				RArm = { swing = 32, out = -34, bend = 26, twist = 20, wrist = -25 }, LArm = { swing = -34, out = 34, bend = 48, twist = 5 },
				RFoot = { x = 0.12, z = -0.45, pitch = -36 }, LFoot = { x = -0.15, z = 0.95 } },
			{ t = 0.54, RFoot = { x = 0.12, z = -0.45, pitch = -8 }, LFoot = { x = -0.13, y = 0.18, z = 0.65 } },
			{ t = 0.72, ease = "inout", hips = { y = -0.1, turn = 5 }, chest = { lean = 4, turn = 8 }, head = { turn = -10 },
				RArm = ready.RArm, LArm = ready.LArm, RFoot = { x = 0.12, z = -0.45 }, LFoot = { x = -0.12, z = 0.4 } },
		} }
	end,
	hit = function() -- being hit from the front
		local rest = { swing = 5, out = 8, bend = 20 }
		return { name = "HitReaction", length = 0.6, priority = "Action2", drag = 1.4, poses = {
			{ t = 0, hips = { y = -0.05 }, chest = {}, head = {}, RArm = rest, LArm = rest, RFoot = { x = 0.05 }, LFoot = { x = -0.05 } },
			{ t = 0.07, ease = "snap", hips = { y = -0.18, z = -0.4, lean = 10, turn = 10 }, chest = { lean = -26, turn = 18, tilt = 6 }, head = { nod = 26, turn = 14 },
				RArm = { swing = 52, out = 22, bend = 38, wrist = -20 }, LArm = { swing = 38, out = 36, bend = 26, wrist = -20 },
				RFoot = { x = 0.07, y = 0.25, z = -0.5 }, LFoot = { x = -0.05, pitch = 14 } },
			{ t = 0.14, RFoot = { x = 0.08, z = -0.8 }, LFoot = { x = -0.05, pitch = 10 } },
			{ t = 0.24, hips = { y = -0.24, z = -0.45, lean = 4, turn = 6 }, chest = { lean = 14, turn = 8, tilt = 3 }, head = { nod = 8, turn = 4 },
				RArm = { swing = 14, out = 16, bend = 52 }, LArm = { swing = 6, out = 22, bend = 46 },
				RFoot = { x = 0.08, z = -0.8 }, LFoot = { x = -0.05 } },
			{ t = 0.42, RFoot = { x = 0.07, y = 0.2, z = -0.4 }, LFoot = { x = -0.05 } },
			{ t = 0.6, ease = "inout", hips = { y = -0.05 }, chest = {}, head = {}, RArm = rest, LArm = rest, RFoot = { x = 0.05 }, LFoot = { x = -0.05 } },
		} }
	end,
	cheer = function() -- crouch, jump, land: for wins and rare pulls
		return { name = "Cheer", length = 1.3, priority = "Action", drag = 0.8, marks = { Jump = 0.34, Land = 0.78 }, poses = {
			{ t = 0, hips = { y = -0.05 }, chest = {}, head = {}, RArm = { swing = 5, out = 8, bend = 20 }, LArm = { swing = 5, out = 8, bend = 20 },
				RFoot = { x = 0.08 }, LFoot = { x = -0.08 } },
			{ t = 0.24, ease = "out", hips = { y = -0.75, z = -0.2, lean = 22 }, chest = { lean = 16, turn = 6 }, head = { nod = -10 },
				RArm = { swing = -42, out = 14, bend = 42 }, LArm = { swing = -34, out = 18, bend = 50 } },
			{ t = 0.34, ease = "in", hips = { y = 0.1, z = 0.05, lean = 0 }, chest = { lean = -8, turn = 0 }, head = { nod = -16 },
				RArm = { swing = 150, out = 16, bend = 24 }, LArm = { swing = 120, out = 22, bend = 60 },
				RFoot = { x = 0.08, y = 0, pitch = -45 }, LFoot = { x = -0.08, y = 0, pitch = -45 } },
			{ t = 0.54, ease = "out", hips = { y = 1.7, turn = -8, tilt = -4 }, chest = { lean = -14, turn = -10, tilt = -5 }, head = { nod = -20, turn = 10 },
				RArm = { swing = 176, out = 14, bend = 8 }, LArm = { swing = 142, out = 34, bend = 74 },
				RFoot = { x = 0.1, y = 1.95, z = -0.35, pitch = -40 }, LFoot = { x = -0.12, y = 2.5, z = 0.1, pitch = -20 } },
			{ t = 0.78, ease = "in", hips = { y = -0.15, turn = 0, tilt = 0 }, chest = { lean = 4, turn = 0, tilt = 0 }, head = { nod = -2, turn = 0 },
				RArm = { swing = 148, out = 20, bend = 26 }, LArm = { swing = 112, out = 34, bend = 62 },
				RFoot = { x = 0.12, y = 0, z = 0, pitch = 0 }, LFoot = { x = -0.12, y = 0, z = 0.1, pitch = 0 } },
			{ t = 0.88, ease = "out", hips = { y = -0.55, z = -0.1, lean = 12 }, chest = { lean = 14 }, head = { nod = 4 },
				RArm = { swing = 96, out = 22, bend = 64 }, LArm = { swing = 70, out = 28, bend = 70 } },
			{ t = 1.3, ease = "inout", hips = { y = -0.05, z = 0, lean = 0 }, chest = { lean = 0 }, head = { nod = 0 },
				RArm = { swing = 5, out = 8, bend = 20 }, LArm = { swing = 5, out = 8, bend = 20 },
				RFoot = { x = 0.08 }, LFoot = { x = -0.08, z = 0 } },
		} }
	end,
	present = function() -- lifts something precious above the head and holds it
		return { name = "Present", length = 1.6, priority = "Action", drag = 0.7, marks = { Up = 0.62 }, poses = {
			{ t = 0, hips = { y = -0.05 }, chest = {}, head = {}, RArm = { swing = 5, out = 8, bend = 20 }, LArm = { swing = 5, out = 8, bend = 20 },
				RFoot = { x = 0.08 }, LFoot = { x = -0.08 } },
			{ t = 0.34, ease = "inout", hips = { y = -0.6, lean = 18, z = -0.15 }, chest = { lean = 20, turn = 8 }, head = { nod = 24 },
				RArm = { swing = 42, out = -6, bend = 34, twist = 14 }, LArm = { swing = 38, out = -4, bend = 40, twist = 14 } },
			{ t = 0.62, ease = "over", hips = { y = 0, lean = -3, z = 0.05, x = 0.08 }, chest = { lean = -12, turn = -6, tilt = 3 }, head = { nod = -30, turn = 4 },
				RArm = { swing = 172, out = 4, bend = 14, twist = 0 }, LArm = { swing = 160, out = 2, bend = 26, twist = 0 },
				RFoot = { x = 0.12, z = -0.1 }, LFoot = { x = -0.14, z = 0.2, pitch = -12 } },
			{ t = 1.6, hips = { y = -0.04, lean = -2, x = 0.12 }, chest = { lean = -9, turn = -8, tilt = 4 }, head = { nod = -26, turn = 7 },
				RArm = { swing = 168, out = 6, bend = 18 }, LArm = { swing = 154, out = 4, bend = 32 } },
		} }
	end,
}

shared.OverhaulAnim = A
print("Animation tools ready: shared.OverhaulAnim")
return A
