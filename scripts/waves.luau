--!nocheck
-- Rolling water waves (Gerstner) for Roblox: a surface that really moves, and the height of the water at any place.
-- Put it into a ModuleScript in ReplicatedStorage. The same settings give the same waves on every client and on the server,
-- because the clock is workspace:GetServerTimeNow(). Terrain water cannot do this: its waves are only paint.
--
--   local Waves = require(...)
--   local sea = Waves.new({ length = 60, height = 4, choppy = 0.6, wind = 20, level = 10 })
--   client: local water = Waves.surface(sea, { size = 400, cells = 48, parent = workspace })   -- water:destroy() at the end
--   both:   local y = sea:height(x, z)
--   client: Waves.float(sea, boatModel, { length = 14, width = 6, sink = 1 })                   -- decoration without physics
--
-- length = crest to crest of the biggest wave in studs, height = trough to crest, choppy 0-1, wind in degrees (0 = +X, 90 = +Z).

local RunService = game:GetService("RunService")
local AssetService = game:GetService("AssetService")

local Waves = {}
Waves.__index = Waves

local SHRINK = { 1, 0.77, 0.52, 0.35, 0.23, 0.15, 0.1, 0.065 }
local TURN = { 8, -26, 31, -52, 44, -9, 68, -75 }
local GRAVITY = 27 -- 9.81 m/s2 at 36 cm per stud. This is about the look, not workspace.Gravity

function Waves.new(settings)
	settings = settings or {}
	local length, height = settings.length or 60, settings.height or 3
	local count = math.clamp(settings.count or 6, 1, #SHRINK)
	local loop = settings.loop or 120 -- after this time everything repeats, so the clock never gets imprecise
	local self = setmetatable({ level = settings.level or 0, loop = loop, waves = {} }, Waves)
	local share, slope = 0, 0
	for i = 1, count do share += SHRINK[i] ^ 1.1 end
	for i = 1, count do
		local k = 2 * math.pi / (length * SHRINK[i])
		local turns = math.max(1, math.round(math.sqrt(GRAVITY * k) * (settings.speed or 1) * loop / (2 * math.pi)))
		local angle = math.rad((settings.wind or 0) + TURN[i] * (settings.spread or 1))
		local a = height * 0.72 * SHRINK[i] ^ 1.1 / share
		slope += k * a
		self.waves[i] = { x = math.cos(angle), z = math.sin(angle), k = k, w = turns * 2 * math.pi / loop, a = a, phase = ((i - 1) * 2.399) % (2 * math.pi) }
	end
	local q = math.min((settings.choppy or 0.6) * 1.3 / slope, 1.8)
	for _, w in self.waves do w.q = q * w.a end
	return self
end

function Waves:now()
	return workspace:GetServerTimeNow() % self.loop
end

-- Where the point that rests at x, z is now. Second result: normal, third: how squeezed the surface is (below 0.4 = foam)
function Waves:at(x, z, t)
	t = t or self:now()
	local px, py, pz, xx, xz, zz, yx, yz = x, 0, z, 1, 0, 1, 0, 0
	for _, w in self.waves do
		local angle = w.k * (w.x * x + w.z * z) - w.w * t + w.phase
		local s, c = math.sin(angle), math.cos(angle)
		px += w.q * w.x * c
		pz += w.q * w.z * c
		py += w.a * s
		local squeeze, tilt = w.q * w.k * s, w.a * w.k * c
		xx -= squeeze * w.x * w.x
		zz -= squeeze * w.z * w.z
		xz -= squeeze * w.x * w.z
		yx += tilt * w.x
		yz += tilt * w.z
	end
	return Vector3.new(px, py + self.level, pz), Vector3.new(yz * xz - zz * yx, zz * xx - xz * xz, yx * xz - xx * yz).Unit, xx * zz - xz * xz
end

-- World height of the water above a fixed place. The surface also moves sideways, so it looks for the point that lands here
function Waves:height(x, z, t)
	t = t or self:now()
	local sx, sz = x, z
	for _ = 1, 4 do
		local p = self:at(sx, sz, t)
		sx -= p.X - x
		sz -= p.Z - z
	end
	return (self:at(sx, sz, t)).Y
end

-- Visible water that follows the camera. Client only. Needs the Mesh and Image APIs to be allowed in the experience.
-- With coat = a Model or a MeshPart template you can hand over your own look, otherwise a simple blue glass-like part is used.
function Waves.surface(self, options)
	options = options or {}
	local size, cells = options.size or 400, math.clamp(options.cells or 48, 8, 96)
	local rate = 1 / (options.fps or 30)
	local middle = options.centre or Vector3.new(0, self.level, 0)
	local mesh = AssetService:CreateEditableMesh()
	assert(mesh, "no memory left for an editable mesh")
	local step, half = size / cells, size / 2
	local ids, rest, normals = {}, {}, {}
	for i = 0, cells do
		for j = 0, cells do
			local x, z = i * step - half, j * step - half
			local index = #ids + 1
			ids[index] = mesh:AddVertex(Vector3.new(x, 0, z))
			normals[index] = mesh:AddNormal(Vector3.yAxis)
			rest[index] = Vector2.new(x, z)
		end
	end
	local function face(a, b, c)
		local id = mesh:AddTriangle(ids[a], ids[b], ids[c])
		mesh:SetFaceNormals(id, { normals[a], normals[b], normals[c] })
	end
	for i = 0, cells - 1 do
		for j = 0, cells - 1 do
			local a = i * (cells + 1) + j + 1
			local b, c, d = a + 1, a + cells + 1, a + cells + 2
			face(a, b, c)
			face(b, d, c)
		end
	end
	local part = AssetService:CreateMeshPartAsync(Content.fromObject(mesh), { CollisionFidelity = Enum.CollisionFidelity.Box })
	part.Name = "Waves"
	part.Anchored, part.CanCollide, part.CanQuery, part.CanTouch, part.CastShadow = true, false, false, false, false
	part.Color = options.colour or Color3.fromRGB(38, 134, 150)
	part.Material = options.material or Enum.Material.SmoothPlastic
	part.Reflectance = options.reflectance or 0.12
	part.Transparency = options.transparency or 0.15
	part.CFrame = CFrame.new(middle)
	part.Parent = options.parent or workspace

	local wait = 0
	local link = RunService.PreRender:Connect(function(dt)
		wait += dt
		if wait < rate then return end
		wait = wait % rate
		local camera = workspace.CurrentCamera
		if not options.centre and camera then -- moves in whole cells, or the shape of the waves would swim
			local p = camera.CFrame.Position
			middle = Vector3.new(math.round(p.X / step) * step, self.level, math.round(p.Z / step) * step)
			part.CFrame = CFrame.new(middle)
		end
		local t = self:now()
		for i, id in ids do
			local r = rest[i]
			local p, n = self:at(middle.X + r.X, middle.Z + r.Y, t)
			local edge = 1 - math.clamp((math.max(math.abs(r.X), math.abs(r.Y)) / half - 0.8) / 0.2, 0, 1) -- flat at the rim
			mesh:SetPosition(id, Vector3.new(r.X, 0, r.Y):Lerp(p - middle, edge))
			mesh:SetNormal(normals[i], Vector3.yAxis:Lerp(n, edge).Unit)
		end
	end)
	return {
		part = part,
		mesh = mesh,
		destroy = function()
			link:Disconnect()
			part:Destroy()
			mesh:Destroy()
		end,
	}
end

-- Lets an anchored model ride on the waves: four points of its body find the water, height and tilt follow softly.
function Waves.float(self, model, options)
	options = options or {}
	local long, wide = (options.length or 10) / 2, (options.width or 5) / 2
	local soft = options.soft or 4 -- higher = follows faster. Big ships 1.5, small boats 5
	local pose = model:GetPivot()
	local _, turn = pose:ToOrientation()
	local x, z = pose.X, pose.Z
	local y, pitch, roll = nil, 0, 0
	return RunService.PreRender:Connect(function(dt)
		local flat = CFrame.new(x, 0, z) * CFrame.Angles(0, turn, 0)
		local function water(side, ahead)
			local p = flat * Vector3.new(side, 0, ahead)
			return self:height(p.X, p.Z)
		end
		local front, back, left, right = water(0, -long), water(0, long), water(-wide, 0), water(wide, 0)
		local goal = (front + back + left + right) / 4 - (options.sink or 0)
		local k = 1 - math.exp(-soft * dt)
		y = y and y + (goal - y) * k or goal
		pitch += (math.atan2(front - back, 2 * long) - pitch) * k
		roll += (math.atan2(right - left, 2 * wide) - roll) * k
		model:PivotTo(CFrame.new(x, y, z) * CFrame.Angles(0, turn, 0) * CFrame.Angles(pitch, 0, roll))
	end)
end

-- Run once in Edit mode: Waves.check(sea). Tells whether the settings make sense
function Waves.check(self)
	local random, low, high, tight = Random.new(1), math.huge, -math.huge, math.huge
	for _ = 1, 6000 do
		local p, _, squeezed = self:at(random:NextNumber(-3000, 3000), random:NextNumber(-3000, 3000), random:NextNumber(0, self.loop))
		low, high, tight = math.min(low, p.Y - self.level), math.max(high, p.Y - self.level), math.min(tight, squeezed)
	end
	local first = self.waves[1]
	local text = ("waves: from %.1f to %.1f studs, a crest every %.1f s at %.0f studs per second, tightest place %.2f"):format(low, high, 2 * math.pi / first.w, first.w / first.k, tight)
	if tight < 0 then text ..= "\n  the surface folds over itself: lower choppy" end
	if (high - low) / (2 * math.pi / first.k) > 0.2 then text ..= "\n  too high for its length, this looks like jelly: longer waves or less height" end
	print(text)
	return text
end

return Waves
