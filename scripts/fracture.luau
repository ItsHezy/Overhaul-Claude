--!strict
--[[
Breaks things in Roblox. ModuleScript, used from LocalScripts: the server decides that something breaks and tells everybody with a RemoteEvent,
every player's computer lets the pieces fly by itself. That is smooth, costs no network and never blocks a path.

	local Break = require(script.Parent.Break)
	Break.shatter(crate, ReplicatedStorage.CrateBroken, {
		hit = position,                  -- where it was struck
		force = direction * 45,          -- studs per second for the pieces at the hit
		on = function(spot) ... end,     -- dust, flash, sound, shake: same frame
	})
	local wall = Break.shatter(wallPart, ReplicatedStorage.WallBroken, { hit = p, force = f, share = 0.35 })
	wall.more(0.35, p2, f2)              -- the next hit breaks out more
	Break.restore(crate)                 -- shows the whole object again

Pieces: a Model or Folder of MeshParts from scripts/fracture.py, imported at the same size as the whole object. They are fitted by their middle.
Without prepared pieces: Break.prepare(part, count) cuts with GeometryService:FragmentAsync. State December 2026: Studio beta, so test before you rely on it.

The whole object is only hidden for the player who runs this. Collision and hit points of the real one are the server's job.
For pieces that do not push players: a collision group called "Debris" in Studio (Model, Collision Groups) that does not collide with characters.
]]

local PhysicsService = game:GetService("PhysicsService")
local RunService = game:GetService("RunService")
local GeometryService = game:GetService("GeometryService")

export type Options = {
	hit: Vector3?,
	force: Vector3?,
	spread: number?, -- speed away from the hit, 22
	up: number?, -- extra speed upwards, 12
	spin: number?, -- turns, 9
	reach: number?, -- how far the force carries, half the size
	share: number?, -- part of the pieces that comes loose, 1
	life: number?, -- seconds until they fade, 4
	on: ((Vector3) -> ())?,
}
type Set = { model: Model, parts: { BasePart }, home: { CFrame }, loose: { [BasePart]: boolean }, ends: number, resting: boolean, template: Instance, whole: Instance }

local Break = {}
Break.limit = 60 -- moving pieces at the same time. 30 for phones
Break.small = 0.4 -- pieces below this size in studs are left out when it gets tight

local pools: { [Instance]: { Set } } = {}
local alive: { Set } = {}
local folder: Folder? = nil
local loop: RBXScriptConnection? = nil
local FADE = 0.5

local function show(target: Instance, visible: boolean)
	local list = target:GetDescendants()
	table.insert(list, target)
	for _, d in list do
		if d:IsA("BasePart") or d:IsA("Decal") then
			(d :: any).LocalTransparencyModifier = if visible then 0 else 1
		end
	end
end

local function boxOf(target: Instance): (CFrame, Vector3)
	if target:IsA("BasePart") then
		return target.CFrame, target.Size
	elseif target:IsA("Model") then
		return target:GetBoundingBox()
	end
	-- a folder: middle of all parts, no turn
	local low, high = Vector3.one * math.huge, -Vector3.one * math.huge
	for _, d in target:GetDescendants() do
		if d:IsA("BasePart") then
			local half = d.Size / 2
			local c = d.CFrame
			local reach = Vector3.new(
				math.abs(c.RightVector.X) * half.X + math.abs(c.UpVector.X) * half.Y + math.abs(c.LookVector.X) * half.Z,
				math.abs(c.RightVector.Y) * half.X + math.abs(c.UpVector.Y) * half.Y + math.abs(c.LookVector.Y) * half.Z,
				math.abs(c.RightVector.Z) * half.X + math.abs(c.UpVector.Z) * half.Y + math.abs(c.LookVector.Z) * half.Z)
			low, high = low:Min(c.Position - reach), high:Max(c.Position + reach)
		end
	end
	return CFrame.new((low + high) / 2), high - low
end

local function take(template: Instance): Set
	local pool = pools[template] or {}
	pools[template] = pool
	local ready = table.remove(pool)
	if ready then
		return ready
	end
	local model = Instance.new("Model")
	model.Name = template.Name
	local middle = boxOf(template)
	local parts: { BasePart }, home: { CFrame } = {}, {}
	local group = PhysicsService:IsCollisionGroupRegistered("Debris")
	for _, d in template:GetDescendants() do
		if d:IsA("BasePart") then
			local p = d:Clone()
			p.CanQuery, p.CanTouch, p.Massless = false, false, false
			p.CastShadow = p.Size.Magnitude > 2
			if group then
				p.CollisionGroup = "Debris"
			end
			p.Parent = model
			table.insert(parts, p)
			table.insert(home, middle:ToObjectSpace(d.CFrame))
		end
	end
	return { model = model, parts = parts, home = home, loose = {}, ends = 0, resting = false, template = template, whole = template }
end

local function put(set: Set)
	set.model.Parent = nil
	for _, p in set.parts do
		p.Anchored = true
		p.LocalTransparencyModifier = 0
	end
	table.clear(set.loose)
	local i = table.find(alive, set)
	if i then
		table.remove(alive, i)
	end
	table.insert(pools[set.template], set)
end

local function moving(): number
	local n = 0
	for _, set in alive do
		if not set.resting then
			for _ in set.loose do
				n += 1
			end
		end
	end
	return n
end

local function watch()
	if loop then
		return
	end
	loop = RunService.Heartbeat:Connect(function()
		local now = os.clock()
		for i = #alive, 1, -1 do
			local set = alive[i]
			local left = set.ends - now
			if left <= 0 then
				put(set)
			elseif left < FADE then
				for p in set.loose do
					p.LocalTransparencyModifier = 1 - left / FADE
				end
			elseif not set.resting then
				-- pieces that lie still are nailed down, they cost nothing any more
				local quiet = true
				for p in set.loose do
					if p.AssemblyLinearVelocity.Magnitude > 0.6 or p.AssemblyAngularVelocity.Magnitude > 0.8 then
						quiet = false
						break
					end
				end
				if quiet and next(set.loose) then
					set.resting = true
					for p in set.loose do
						p.Anchored = true
					end
				end
			end
		end
		if #alive == 0 and loop then
			loop:Disconnect()
			loop = nil
		end
	end)
end

local function release(set: Set, size: Vector3, options: Options)
	local random = Random.new()
	local hit = options.hit or set.model:GetPivot().Position
	local force = options.force or Vector3.zero
	local reach = options.reach or size.Magnitude * 0.5
	local order: { BasePart } = {}
	for _, p in set.parts do
		if not set.loose[p] and p.LocalTransparencyModifier < 1 then -- pieces that vanished in an earlier hit stay away
			table.insert(order, p)
		end
	end
	table.sort(order, function(a, b)
		return (a.Position - hit).Magnitude < (b.Position - hit).Magnitude
	end)
	local free = Break.limit - moving()
	local count = math.clamp(math.ceil(#set.parts * (options.share or 1)), 0, #order)
	for i = 1, count do
		local p = order[i]
		if free <= 0 or (free < 12 and p.Size.Magnitude < Break.small) then
			p.LocalTransparencyModifier = 1 -- no room left: gone in the dust instead of flying
			p.Anchored = true
			set.loose[p] = nil
			continue
		end
		free -= 1
		local away = p.Position - hit
		local far = away.Magnitude
		away = if far > 0.01 then away / far else random:NextUnitVector()
		local power = 1 / (1 + (far / reach) ^ 2) * random:NextNumber(0.7, 1.25)
		p.Anchored = false
		p.CanCollide = true
		-- speed instead of impulse: heavy and light pieces of one object leave together, as in reality
		p.AssemblyLinearVelocity = (away * (options.spread or 22) + force + Vector3.yAxis * (options.up or 12)) * power
		p.AssemblyAngularVelocity = random:NextUnitVector() * (options.spin or 9) * power
		set.loose[p] = true
	end
	set.resting = false
end

-- hides the whole object and lets its pieces fly. The handle can break out more later
function Break.shatter(whole: Instance, pieces: Instance, options: Options?): { more: (number?, Vector3?, Vector3?) -> (), stop: () -> () }
	local o: Options = options or {}
	local at, size = boxOf(whole)
	if not folder then
		local f = Instance.new("Folder")
		f.Name = "Debris"
		f.Parent = workspace
		folder = f
	end
	while #alive > 0 and moving() > Break.limit * 0.7 do
		put(alive[1]) -- the oldest heap makes room
	end
	local set = take(pieces)
	set.whole = whole
	for i, p in set.parts do
		p.Anchored = true
		p.CanCollide = true
		p.LocalTransparencyModifier = 0
		p.CFrame = at * set.home[i]
	end
	set.model.Parent = folder
	show(whole, false)
	table.insert(alive, set)
	local whole_share = (o.share or 1) >= 1
	set.ends = os.clock() + (if whole_share then (o.life or 4) + FADE else math.huge)
	release(set, size, o)
	if o.on then
		o.on(o.hit or at.Position)
	end
	watch()
	local given = o.share or 1
	return {
		more = function(share: number?, hit: Vector3?, force: Vector3?)
			local s = share or 1
			given += s
			local next: Options = table.clone(o)
			next.share, next.hit, next.force = s, hit or o.hit, force or o.force
			release(set, size, next)
			if o.on then
				o.on(next.hit or at.Position)
			end
			if given >= 0.999 then
				set.ends = os.clock() + (o.life or 4) + FADE
			end
		end,
		stop = function()
			if table.find(alive, set) then
				put(set)
			end
		end,
	}
end

function Break.restore(whole: Instance)
	for i = #alive, 1, -1 do
		if alive[i].whole == whole then
			put(alive[i])
		end
	end
	show(whole, true)
end

-- cuts a part right in the game. Do it while loading, not at the moment of the hit, it takes a while. Returns nil if the engine cannot do it
function Break.prepare(part: BasePart, count: number?): Model?
	local volume = part.Size.X * part.Size.Y * part.Size.Z
	local spacing = (volume / (count or 14)) ^ (1 / 3)
	local ok, result = pcall(function()
		local service = GeometryService :: any
		local sites = service:GenerateFragmentSites(part, { SiteSpacing = math.max(spacing, part.Size.Magnitude * 0.06) })
		return service:FragmentAsync(part, sites)
	end)
	if not ok or type(result) ~= "table" or #result == 0 then
		warn(`[Break] {part.Name} could not be cut: {result}. Use pieces from scripts/fracture.py`)
		return nil
	end
	local model = Instance.new("Model")
	model.Name = part.Name .. "Broken"
	for _, entry in result do
		if entry.Instance then
			entry.Instance.Parent = model
		end
	end
	return model
end

return Break
