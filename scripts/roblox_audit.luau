--!nocheck
-- Roblox visual audit. Read-only: it never changes the place.
-- Run it in the Studio Command Bar or with any tool that executes Luau in Edit mode.
-- Every finding is a question: fix it, or say why it is on purpose.

local ROOTS = { workspace }       -- add effect templates, e.g. game.ReplicatedStorage.Effects
local STYLE = "stud"              -- "stud", "pixel" or "smooth"
local BIG_FACE = 64               -- studs^2 from which a plain surface counts as big
local MAX_EXAMPLES = 6
local MAX_COLOURS = 60
local MEASURE = 40                -- different textured models whose pixels per stud get measured, 0 = off
local PIXELS_PER_STUD = nil       -- your density, e.g. 8. nil = the most common one counts as right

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
local function tally(map, key) map[key] = (map[key] or 0) + 1 end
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
local function isStretched(mesh)
	local low, high = math.huge, 0
	for _, axis in ipairs({ "X", "Y", "Z" }) do
		if mesh.MeshSize[axis] > 0.01 then
			local ratio = mesh.Size[axis] / mesh.MeshSize[axis]
			low, high = math.min(low, ratio), math.max(high, ratio)
		end
	end
	return low > 0 and high / low > 1.05
end

local all = {}
for _, root in ipairs(ROOTS) do
	for _, d in ipairs(root:GetDescendants()) do table.insert(all, d) end
end

-- Surfaces -----------------------------------------------------------------
say(("== SURFACES (%s style) =="):format(STYLE))
local tile = {}
for _, v in ipairs(game:GetService("MaterialService"):GetDescendants()) do
	if v:IsA("MaterialVariant") then
		tile[v.Name] = v.StudsPerTile
		if STYLE == "stud" and v.MaterialPattern == Enum.MaterialPattern.Organic then
			say("- variant " .. v.Name .. " uses Organic, which breaks a stud grid")
		end
	end
end

local DEFAULT_GREY = "a3a2a5"
local used, colours, tiling, parts, sharp = {}, {}, {}, 0, 0
local plain, stretched, grey, loose = bucket(), bucket(), bucket(), bucket()
local blurry, textureId, variantUse = bucket(), bucket(), bucket()
local copies, heavyHull = {}, {} -- size of the original mesh -> its IDs. Same size, other ID: imported again instead of copied

for _, d in ipairs(all) do
	if d:IsA("Decal") or d:IsA("SurfaceAppearance") then -- a Texture is also a Decal
		if d:IsA("Texture") then tally(tiling, ("%.3g x %.3g studs per tile"):format(d.StudsPerTileU, d.StudsPerTileV)) end
		if read(d, "ResampleMode") == Enum.ResamplerMode.Pixelated then sharp += 1 else add(blurry, d) end
	elseif d:IsA("BasePart") and not d:IsA("Terrain") and d.Transparency < 1 then
		parts += 1
		local isMesh = d:IsA("MeshPart")
		local ownTexture = isMesh and (read(d, "TextureID") or "") ~= ""
		local dressed = ownTexture or d:FindFirstChildWhichIsA("Decal") or d:FindFirstChildWhichIsA("SurfaceAppearance")
		local variant = d.MaterialVariant
		if ownTexture then add(textureId, d) end
		if variant ~= "" then
			add(variantUse, d)
			tally(used, ("%s (StudsPerTile %s)"):format(variant, tostring(tile[variant] or "?")))
			if isMesh and isStretched(d) then add(stretched, d) end
		end
		if isMesh and (read(d, "MeshId") or "") ~= "" then
			local m = d.MeshSize
			local key = ("%.3f %.3f %.3f"):format(m.X, m.Y, m.Z)
			local c = copies[key] or { ids = {}, kinds = 0, parts = 0, name = d.Name }
			copies[key] = c
			c.parts += 1
			if not c.ids[d.MeshId] then c.ids[d.MeshId] = true c.kinds += 1 end
			if read(d, "CollisionFidelity") == Enum.CollisionFidelity.PreciseConvexDecomposition and read(d, "CanCollide") then
				tally(heavyHull, d.Name)
			end
		end
		if not dressed then
			local hex = d.Color:ToHex()
			tally(colours, "#" .. hex)
			if isMesh and hex == DEFAULT_GREY then add(grey, d) end
			local special = d.Material == Enum.Material.Neon or d.Material == Enum.Material.Glass
				or d.Material == Enum.Material.ForceField
			local s = d.Size
			if variant == "" and not special and math.max(s.X * s.Y, s.Y * s.Z, s.X * s.Z) >= BIG_FACE then add(plain, d) end
		end
		if not d.Anchored and #d:GetJoints() == 0 then add(loose, d) end
	end
end

say(("- visible parts: %d"):format(parts))
if STYLE ~= "pixel" then
	say("- material variants in use (different StudsPerTile = different stud sizes):")
	if ranked(used, 12) == 0 then say("    none") end
	report("stud meshes stretched on one axis", stretched)
end
report("big plain surfaces without studs or texture", plain)
report("default grey meshes (colour lost on import?)", grey)
report("not anchored and not attached, will fall in the playtest", loose)
do
	local twins = {}
	for _, c in pairs(copies) do
		if c.kinds >= 3 then twins[("%s: %d parts, %d different MeshIds"):format(c.name, c.parts, c.kinds)] = c.kinds end
	end
	if next(twins) then
		say("- meshes of exactly the same size with different IDs. Probably imported again and again, so they are not drawn together. Import once, then duplicate:")
		ranked(twins, 8)
	end
	local precise = 0
	for _, n in pairs(heavyHull) do precise += n end
	if precise > 20 then
		say(("- %d meshes with PreciseConvexDecomposition, the most expensive collision. Box or Hull for props, most used:"):format(precise))
		ranked(heavyHull, 5)
	end
end
say("- colours of untextured parts, most used first:")
local n = ranked(colours, 12)
say(("- different colours: %d%s"):format(n, n > MAX_COLOURS and "  <- palette is drifting" or ""))

if STYLE == "pixel" then
	say("== PIXEL TEXTURES ==")
	say(("- sharp textures: %d"):format(sharp))
	report("not set to Pixelated", blurry)
	report("uses MeshPart.TextureID (no Pixelated setting there)", textureId)
	report("uses MaterialVariant (no Pixelated setting there)", variantUse)
	say("- tile sizes in use (tile pixels / studs = pixels per stud, should be one value):")
	if ranked(tiling, 8) == 0 then say("    none") end
end

-- Textures -----------------------------------------------------------------
say("== TEXTURES ==")
local MAPS = { "ColorMap", "NormalMap", "RoughnessMap", "MetalnessMap", "EmissiveMaskContent" }
local function map(inst, prop)
	local value = read(inst, prop)
	if typeof(value) == "Content" then value = value.Uri end
	return (value ~= nil and value ~= "") and tostring(value) or nil
end
local images, imageCount, onlyColour, matVariants, overlays, seeThrough, doubleSided, repeats, lookalikes =
	{}, 0, bucket(), bucket(), 0, bucket(), bucket(), bucket(), {}
local function count(inst)
	for _, prop in ipairs(MAPS) do
		local id = map(inst, prop)
		if id then
			if not images[id] then imageCount += 1 end
			images[id] = (images[id] or 0) + 1
		end
	end
end
for _, d in ipairs(all) do
	if d:IsA("SurfaceAppearance") then
		count(d)
		local mesh = d.Parent
		if map(d, "ColorMap") and not map(d, "RoughnessMap") and not map(d, "NormalMap") then add(onlyColour, d) end
		if d.AlphaMode == Enum.AlphaMode.Transparency then
			add(seeThrough, d)
			if mesh and mesh:IsA("MeshPart") and mesh.DoubleSided then add(doubleSided, mesh) end
		end
		if mesh and mesh:IsA("MeshPart") and map(d, "ColorMap") then
			local id = mesh.MeshId
			lookalikes[id] = lookalikes[id] or { mesh = mesh, maps = {}, n = 0 }
			if not lookalikes[id].maps[map(d, "ColorMap")] then
				lookalikes[id].maps[map(d, "ColorMap")] = true
				lookalikes[id].n += 1
			end
		end
	elseif d:IsA("Decal") then -- also Texture
		count(d)
		if d.Transparency < 1 then overlays += 1 end
		local host = d.Parent
		if d:IsA("Texture") and STYLE ~= "stud" and host and host:IsA("BasePart") then
			local s, f = host.Size, d.Face
			local wide = (f == Enum.NormalId.Left or f == Enum.NormalId.Right) and s.Z or s.X
			if wide / math.max(d.StudsPerTileU, 0.01) > 16 then add(repeats, d) end
		end
	elseif d:IsA("MeshPart") then
		local id = map(d, "TextureID")
		if id then
			if not images[id] then imageCount += 1 end
			images[id] = (images[id] or 0) + 1
		end
	end
	if d:IsA("BasePart") and d.MaterialVariant ~= "" and STYLE ~= "stud" and tile[d.MaterialVariant] then
		local s = d.Size
		if math.max(s.X, s.Y, s.Z) / math.max(tile[d.MaterialVariant], 0.01) > 16 then add(repeats, d) end
	end
end
for _, v in ipairs(game:GetService("MaterialService"):GetDescendants()) do
	if v:IsA("MaterialVariant") then
		count(v)
		if map(v, "ColorMap") and not map(v, "NormalMap") and not map(v, "RoughnessMap") then add(matVariants, v) end
	end
end
local recolours = bucket()
for _, info in pairs(lookalikes) do
	if info.n >= 3 then add(recolours, info.mesh) end
end
say(("- different images: %d, decals and textures on surfaces: %d"):format(imageCount, overlays))
if overlays > 300 then say("    each decal or texture costs an extra draw call, a MaterialVariant does not") end
report("same mesh with 3 or more colour textures (one texture plus Color tint may do)", recolours)
report("pattern repeats more than 16 times along one side", repeats)
report("see-through textures (expensive when they overlap)", seeThrough)
report("see-through and DoubleSided (twice the cost)", doubleSided)
if STYLE == "smooth" then
	report("only a colour map, no roughness or normal map", onlyColour)
	report("material variants with only a colour map", matVariants)
end

-- Sizes --------------------------------------------------------------------
-- A texture has a fixed number of pixels. Scale the model and the pixels grow with it.
say("== SIZES ==")
local AssetService = game:GetService("AssetService")
local LIMIT = STYLE == "pixel" and 1.15 or 2 -- how much coarser than the rest is too much
local function colourMap(mesh)
	local surface = mesh:FindFirstChildWhichIsA("SurfaceAppearance")
	return surface and map(surface, "ColorMap") or map(mesh, "TextureID")
end
local function growth(mesh) -- size now compared to the size at import
	local product, n = 1, 0
	for _, axis in ipairs({ "X", "Y", "Z" }) do
		if mesh.MeshSize[axis] > 0.01 then product *= mesh.Size[axis] / mesh.MeshSize[axis]; n += 1 end
	end
	return n > 0 and product ^ (1 / n) or 1
end

local scaledModels, stretchedTexture = bucket(), bucket()
local kinds, kindList = {}, {}
for _, d in ipairs(all) do
	if d:IsA("Model") then
		local ok, factor = pcall(function() return d:GetScale() end)
		if ok and math.abs(factor - 1) > 0.02 then add(scaledModels, d) end
	elseif d:IsA("MeshPart") and d.Transparency < 1 then
		local image = colourMap(d)
		if image then
			if isStretched(d) then add(stretchedTexture, d) end
			local key = d.MeshId .. "|" .. image
			local kind = kinds[key]
			if not kind then
				kind = { image = image, all = {} }
				kinds[key] = kind
				table.insert(kindList, kind)
			end
			table.insert(kind.all, { mesh = d, growth = growth(d) })
		end
	end
end

-- The same model with the same texture in very different sizes
local mixed = {}
for _, kind in ipairs(kindList) do
	table.sort(kind.all, function(a, b) return a.growth < b.growth end)
	local small, big = kind.all[1], kind.all[#kind.all]
	if big.growth / small.growth > LIMIT then
		table.insert(mixed, { big.growth / small.growth, small.mesh, big.mesh })
	end
end
table.sort(mixed, function(a, b) return a[1] > b[1] end)
if #mixed > 0 then
	say(("- same model and texture in different sizes: %d  <- the big ones need their own texture"):format(#mixed))
	for i = 1, math.min(MAX_EXAMPLES, #mixed) do
		say(("    %.1f times: %s and %s"):format(mixed[i][1], mixed[i][2]:GetFullName(), mixed[i][3]:GetFullName()))
	end
end
report("textured meshes stretched on one axis (pixels turn into rectangles)", stretchedTexture)
report("models scaled with ScaleTo (fine as an import fix, wrong for making things bigger)", scaledModels)

-- Real pixels per stud, from the UVs. Needs access to the asset, so meshes and images of other owners are skipped.
local function imageSize(id)
	local image = AssetService:CreateEditableImageAsync(Content.fromUri(id))
	local size = image.Size
	image:Destroy()
	return size
end
local function density(kind) -- pixels per stud at the size of the import
	local mesh = kind.all[1].mesh
	local size = imageSize(kind.image)
	local edit = AssetService:CreateEditableMeshAsync(Content.fromUri(mesh.MeshId))
	local ok, result = pcall(function()
		local faces, values = edit:GetFaces(), {}
		for i = 1, #faces, math.max(1, math.floor(#faces / 300)) do
			local corners, uvs = edit:GetFaceVertices(faces[i]), edit:GetFaceUVs(faces[i])
			local a, b, c = edit:GetPosition(corners[1]), edit:GetPosition(corners[2]), edit:GetPosition(corners[3])
			local p, q, r = edit:GetUV(uvs[1]), edit:GetUV(uvs[2]), edit:GetUV(uvs[3])
			local area = (b - a):Cross(c - a).Magnitude / 2
			local pixels = math.abs((q.X - p.X) * (r.Y - p.Y) - (q.Y - p.Y) * (r.X - p.X)) / 2 * size.X * size.Y
			if area > 1e-5 and pixels > 1e-3 then table.insert(values, { math.sqrt(pixels / area), area }) end
		end
		table.sort(values, function(x, y) return x[1] < y[1] end)
		local total, sum = 0, 0
		for _, v in ipairs(values) do total += v[2] end
		for _, v in ipairs(values) do
			sum += v[2]
			if sum >= total / 2 then return v[1] end
		end
		return nil
	end)
	edit:Destroy()
	return ok and result or nil
end

local tooCoarse = 0
if MEASURE > 0 and #kindList > 0 then
	table.sort(kindList, function(a, b) return #a.all > #b.all end)
	local found, skipped, groups, order = {}, 0, {}, {}
	for i = 1, math.min(MEASURE, #kindList) do
		local ok, value = pcall(density, kindList[i])
		if ok and value then
			for _, one in ipairs(kindList[i].all) do
				table.insert(found, { mesh = one.mesh, value = value / one.growth })
			end
		else
			skipped += 1
		end
	end
	for _, one in ipairs(found) do
		local key = math.round(math.log(one.value, 2) * 4) -- steps of about 19%
		if not groups[key] then groups[key] = { n = 0, sum = 0 }; table.insert(order, key) end
		groups[key].n += 1
		groups[key].sum += one.value
	end
	table.sort(order, function(a, b) return groups[a].n > groups[b].n end)
	if #found > 0 then
		say("- measured pixels per stud:")
		for i = 1, math.min(8, #order) do
			say(("    %dx about %.3g"):format(groups[order[i]].n, groups[order[i]].sum / groups[order[i]].n))
		end
		local right = PIXELS_PER_STUD or groups[order[1]].sum / groups[order[1]].n
		local coarse, fine = {}, bucket()
		for _, one in ipairs(found) do
			if right / one.value > LIMIT then table.insert(coarse, one) end
			if STYLE == "pixel" and one.value / right > LIMIT then add(fine, one.mesh) end
		end
		table.sort(coarse, function(a, b) return a.value < b.value end)
		tooCoarse = #coarse
		if #coarse > 0 then
			say(("- texture too coarse for the size, compared with %.3g pixels per stud: %d"):format(right, #coarse))
			for i = 1, math.min(MAX_EXAMPLES, #coarse) do
				say(("    pixels %.1f times too big: %s"):format(right / coarse[i].value, coarse[i].mesh:GetFullName()))
			end
		end
		report("pixels smaller than on the other models", fine)
	end
	if skipped > 0 then say(("- could not be measured (no access to the asset, Mesh and Image APIs turned off, or no usable UVs): %d"):format(skipped)) end
	if #kindList > MEASURE then say(("- only the %d most used of %d textured models were measured, raise MEASURE for more"):format(MEASURE, #kindList)) end
end

-- Pets are often scaled by a script during play, so they look fine in Edit mode
local scalers = bucket()
for _, name in ipairs({ "Workspace", "ReplicatedStorage", "ReplicatedFirst", "ServerScriptService", "ServerStorage", "StarterPlayer", "StarterGui", "StarterPack" }) do
	local ok, service = pcall(game.GetService, game, name)
	for _, d in ipairs(ok and service and service:GetDescendants() or {}) do
		if d:IsA("LuaSourceContainer") then
			local source = read(d, "Source")
			if type(source) == "string" and string.find(source, ":ScaleTo%s*%(") then add(scalers, d) end
		end
	end
end
report("scripts that scale models during play (textures get coarse, use a finished version per size)", scalers)
if scaledModels.count + stretchedTexture.count + scalers.count + #mixed + tooCoarse == 0 then say("- nothing scaled found in ROOTS") end

-- Effects ------------------------------------------------------------------
say("== EFFECTS ==")
local total, beams, trails, flipbooks = 0, 0, 0, 0
local looping, noDrag, flatSize, hardEnd, oneColour, stock, shape, fast, growing, spinning, blending =
	bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket()
for _, d in ipairs(all) do
	if d:IsA("Beam") then
		beams += 1
	elseif d:IsA("Trail") then
		trails += 1
	elseif d:IsA("ParticleEmitter") then
		total += 1
		local flipbook = d.FlipbookLayout ~= Enum.ParticleFlipbookLayout.None
		if flipbook then flipbooks += 1 end
		if d.Enabled then add(looping, d) end
		if d.Drag == 0 and d.Speed.Max > 0 then add(noDrag, d) end
		if d.Texture == "" or string.find(d.Texture, "rbxasset://", 1, true) then add(stock, d) end
		local round = d.Shape == Enum.ParticleEmitterShape.Sphere or d.Shape == Enum.ParticleEmitterShape.Cylinder
		if round and d.Parent and d.Parent:IsA("Attachment") then add(shape, d) end
		if d.Enabled and d.Rate > 100 then add(fast, d) end
		if STYLE == "pixel" then
			if not isFlat(d.Size) then add(growing, d) end
			if d.RotSpeed.Max ~= 0 or d.RotSpeed.Min ~= 0 then add(spinning, d) end
			if flipbook and read(d, "FlipbookBlendFrames") then add(blending, d) end
		else
			local fade, size = d.Transparency.Keypoints, d.Size.Keypoints
			if isFlat(d.Size) then add(flatSize, d) end
			if not flipbook and fade[#fade].Value < 0.95 and size[#size].Value > 0.05 then add(hardEnd, d) end
			if isFlat(d.Color) then add(oneColour, d) end
		end
	end
end
say(("- emitters: %d, with flipbook: %d, beams: %d, trails: %d"):format(total, flipbooks, beams, trails))
report("always running (fine for ambience, wrong for events)", looping)
report("moving without Drag", noDrag)
report("size never changes", flatSize)
report("particles vanish instead of fading or shrinking", hardEnd)
report("one colour for the whole life", oneColour)
report("pixel style: size changes, so the pixels grow", growing)
report("pixel style: rotation leaves the pixel grid", spinning)
report("pixel style: FlipbookBlendFrames blurs the frames into each other", blending)
report("stock or empty texture", stock)
report("Sphere/Cylinder shape on an Attachment", shape)
report("Rate above the mobile cap of 100", fast)

local text = table.concat(out, "\n")
print(text)
return text
