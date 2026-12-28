--!nocheck
-- Roblox visual audit. Read-only: it never changes the place.
-- Run it in the Studio Command Bar or with any tool that executes Luau in Edit mode.
-- Every finding is a question: fix it, or say why it is on purpose.

local ROOT = workspace            -- narrow this, e.g. workspace.Map
local CHECK = { vfx = true, stud = true, pixel = false }
local BIG_FACE = 64               -- studs^2 from which a plain surface counts as big
local MAX_EXAMPLES = 6
local MAX_COLOURS = 60

local out = {}
local function say(text) table.insert(out, text) end
local function read(inst, prop)
	local ok, value = pcall(function() return inst[prop] end)
	if ok then return value end
	return nil
end

local function bucket() return { count = 0, order = {}, seen = {} } end
local function add(b, inst)
	b.count += 1
	local name = inst:GetFullName()
	if not b.seen[name] then table.insert(b.order, name) end
	b.seen[name] = (b.seen[name] or 0) + 1
end
local function report(label, b)
	if b.count == 0 then return end
	say(("- %s: %d"):format(label, b.count))
	for i = 1, math.min(MAX_EXAMPLES, #b.order) do
		local name = b.order[i]
		say(("    %s%s"):format(name, b.seen[name] > 1 and (" (x%d)"):format(b.seen[name]) or ""))
	end
	if #b.order > MAX_EXAMPLES then say(("    ... and %d more names"):format(#b.order - MAX_EXAMPLES)) end
end
local function ranked(map, limit)
	local list = {}
	for key, n in pairs(map) do table.insert(list, { key, n }) end
	table.sort(list, function(a, b) return a[2] > b[2] end)
	for i = 1, math.min(limit, #list) do say(("    %dx %s"):format(list[i][2], list[i][1])) end
	return #list
end
local function isFlat(sequence)
	local first = sequence.Keypoints[1].Value
	for _, k in ipairs(sequence.Keypoints) do
		if k.Value ~= first then return false end
	end
	return true
end

local all = ROOT:GetDescendants()

if CHECK.stud then
	say("== STUDS AND SURFACES ==")
	local tile = {}
	for _, v in ipairs(game:GetService("MaterialService"):GetDescendants()) do
		if v:IsA("MaterialVariant") then
			tile[v.Name] = v.StudsPerTile
			if v.MaterialPattern == Enum.MaterialPattern.Organic then
				say("- variant " .. v.Name .. " uses Organic, which breaks a stud grid")
			end
		end
	end
	local used, colours, parts = {}, {}, 0
	local plain, stretched = bucket(), bucket()
	for _, d in ipairs(all) do
		if d:IsA("BasePart") and not d:IsA("Terrain") and d.Transparency < 1 then
			parts += 1
			local hex = "#" .. d.Color:ToHex()
			colours[hex] = (colours[hex] or 0) + 1
			local variant = d.MaterialVariant
			if variant ~= "" then
				local key = ("%s (StudsPerTile %s)"):format(variant, tostring(tile[variant] or "?"))
				used[key] = (used[key] or 0) + 1
				if d:IsA("MeshPart") then
					local r = d.Size / d.MeshSize
					local low = math.min(r.X, r.Y, r.Z)
					if low > 0 and math.max(r.X, r.Y, r.Z) / low > 1.05 then add(stretched, d) end
				end
			else
				local s = d.Size
				local face = math.max(s.X * s.Y, s.Y * s.Z, s.X * s.Z)
				local special = d.Material == Enum.Material.Neon or d.Material == Enum.Material.Glass
					or d.Material == Enum.Material.ForceField
				local dressed = d:FindFirstChildWhichIsA("Decal") or d:FindFirstChildWhichIsA("SurfaceAppearance")
				local texture = d:IsA("MeshPart") and read(d, "TextureID") or ""
				if face >= BIG_FACE and not special and not dressed and texture == "" then add(plain, d) end
			end
		end
	end
	say(("- visible parts: %d"):format(parts))
	say("- material variants in use (different StudsPerTile = different stud sizes):")
	if ranked(used, 12) == 0 then say("    none") end
	report("big plain surfaces without studs or texture", plain)
	report("stud meshes stretched on one axis", stretched)
	say("- part colours, most used first:")
	local n = ranked(colours, 12)
	say(("- different colours: %d%s"):format(n, n > MAX_COLOURS and "  <- palette is drifting" or ""))
end

if CHECK.vfx then
	say("== EFFECTS ==")
	local total, beams, trails = 0, 0, 0
	local looping, noDrag, flatSize, hardFade, oneColour, stock, shape, fast =
		bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket()
	local flipbooks = 0
	for _, d in ipairs(all) do
		if d:IsA("Beam") then beams += 1 elseif d:IsA("Trail") then trails += 1 end
		if d:IsA("ParticleEmitter") then
			total += 1
			if d.Enabled then add(looping, d) end
			if d.Drag == 0 and d.Speed.Max > 0 then add(noDrag, d) end
			if isFlat(d.Size) then add(flatSize, d) end
			local fade = d.Transparency.Keypoints
			if fade[#fade].Value < 0.95 then add(hardFade, d) end
			if isFlat(d.Color) then add(oneColour, d) end
			if d.Texture == "" or string.find(d.Texture, "rbxasset://", 1, true) then add(stock, d) end
			if d.FlipbookLayout ~= Enum.ParticleFlipbookLayout.None then flipbooks += 1 end
			local round = d.Shape == Enum.ParticleEmitterShape.Sphere or d.Shape == Enum.ParticleEmitterShape.Cylinder
			if round and d.Parent and d.Parent:IsA("Attachment") then add(shape, d) end
			if d.Enabled and d.Rate > 100 then add(fast, d) end
		end
	end
	say(("- emitters: %d, with flipbook: %d, beams: %d, trails: %d"):format(total, flipbooks, beams, trails))
	report("always running (fine for ambience, wrong for events)", looping)
	report("moving without Drag", noDrag)
	report("size never changes", flatSize)
	report("particles pop out instead of fading", hardFade)
	report("one colour for the whole life", oneColour)
	report("stock or empty texture", stock)
	report("Sphere/Cylinder shape on an Attachment", shape)
	report("Rate above the mobile cap of 100", fast)
end

if CHECK.pixel then
	say("== PIXEL TEXTURES ==")
	local blurry, textureId, variant = bucket(), bucket(), bucket()
	local sharp = 0
	for _, d in ipairs(all) do
		if d:IsA("Decal") or d:IsA("SurfaceAppearance") then -- Texture is a Decal
			local mode = read(d, "ResampleMode")
			if mode == Enum.ResamplerMode.Pixelated then sharp += 1 else add(blurry, d) end
		elseif d:IsA("MeshPart") and (read(d, "TextureID") or "") ~= "" then
			add(textureId, d)
		end
		if d:IsA("BasePart") and not d:IsA("Terrain") and d.MaterialVariant ~= "" then add(variant, d) end
	end
	say(("- sharp textures: %d"):format(sharp))
	report("not set to Pixelated", blurry)
	report("uses MeshPart.TextureID (cannot be sharp)", textureId)
	report("uses MaterialVariant (cannot be sharp)", variant)
end

local text = table.concat(out, "\n")
print(text)
return text
