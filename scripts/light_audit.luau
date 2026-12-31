--!nocheck
-- Reads light, sky, image effects and materials of a Roblox place and reports what weakens the picture.
-- Run it in Studio, in Edit mode. It changes nothing.

local STYLE = "smooth" -- smooth, stud or pixel
local ROOT = workspace -- or one model or folder

local Lighting = game:GetService("Lighting")
local notes, facts = {}, {}
local function note(...) table.insert(notes, string.format(...)) end
local function fact(...) table.insert(facts, string.format(...)) end
local function read(it, name) -- properties differ between Studio versions
	local ok, value = pcall(function() return it[name] end)
	if ok then return value end
	return nil
end
local function bright(c) return c.R * 0.3 + c.G * 0.59 + c.B * 0.11 end
local function round(n) return math.floor(n * 100 + 0.5) / 100 end

-- Light of the whole place
local style = read(Lighting, "LightingStyle")
local soft = style and style.Name == "Soft"
local quality = read(Lighting, "PrioritizeLightingQuality")
fact("LightingStyle %s, PrioritizeLightingQuality %s, ClockTime %s", style and style.Name or "?", tostring(quality), tostring(round(Lighting.ClockTime)))
fact("Brightness %s, exposure %s, environment diffuse %s, specular %s", tostring(round(Lighting.Brightness)), tostring(round(Lighting.ExposureCompensation)),
	tostring(round(Lighting.EnvironmentDiffuseScale)), tostring(round(Lighting.EnvironmentSpecularScale)))
if not Lighting.GlobalShadows then note("GlobalShadows is off, nothing touches the ground") end
if bright(Lighting.OutdoorAmbient) < 0.12 and Lighting.EnvironmentDiffuseScale < 0.3 then note("shadows outside are almost black. Lift OutdoorAmbient with a cool colour or EnvironmentDiffuseScale to 0.5-1") end
if bright(Lighting.OutdoorAmbient) > 0.75 then note("OutdoorAmbient is very bright, light and shadow hardly differ") end
do
	local c = Lighting.OutdoorAmbient
	local high, low = math.max(c.R, c.G, c.B), math.min(c.R, c.G, c.B)
	if high > 0.15 and high - low < 0.02 and Lighting.EnvironmentDiffuseScale < 0.3 then note("shadows are plain grey. A slight blue or violet in OutdoorAmbient makes them look like daylight") end
end
if math.abs(Lighting.ExposureCompensation) > 1 then note("ExposureCompensation of %s hides wrong light, set Brightness and materials first", tostring(round(Lighting.ExposureCompensation))) end
if Lighting.ClockTime > 11.4 and Lighting.ClockTime < 12.6 and math.abs(Lighting.GeographicLatitude) < 25 then note("sun straight above: tops bright, sides dull. 9-10 or 14-16 o'clock gives every shape a light and a dark side") end
if quality == false and not soft then note("PrioritizeLightingQuality is off: weaker devices lose shadows and good shading before view distance. On if the light carries the look") end

-- Image effects
local count, atmosphere, sky = {}, nil, nil
for _, place in ipairs({ Lighting, workspace.CurrentCamera }) do
	for _, e in ipairs(place and place:GetChildren() or {}) do
		if e:IsA("PostEffect") and e.Enabled then
			count[e.ClassName] = (count[e.ClassName] or 0) + 1
			if e:IsA("BloomEffect") then
				fact("Bloom: intensity %s, size %s, threshold %s", tostring(round(e.Intensity)), tostring(round(e.Size)), tostring(round(e.Threshold)))
				if e.Threshold < 0.95 and e.Intensity > 0.4 then note("bloom starts at %s: bright walls and the sky glow too. Threshold 1-2, so only lamps, magic and highlights glow", tostring(round(e.Threshold))) end
				if e.Intensity > 1.2 then note("bloom intensity %s puts a veil over the picture", tostring(round(e.Intensity))) end
			elseif e:IsA("ColorCorrectionEffect") then
				fact("ColorCorrection: contrast %s, saturation %s, brightness %s", tostring(round(e.Contrast)), tostring(round(e.Saturation)), tostring(round(e.Brightness)))
				if math.abs(e.Contrast) > 0.3 then note("contrast of %s crushes light and dark", tostring(round(e.Contrast))) end
				if e.Saturation > 0.35 then note("saturation of %s: strong colours merge into one. Put colour into the materials, 0.05-0.2 here", tostring(round(e.Saturation))) end
				if math.abs(e.Brightness) > 0.1 then note("brightness by ColorCorrection greys out the picture, use exposure or light instead") end
			elseif e:IsA("DepthOfFieldEffect") and e.FarIntensity > 0.3 then
				note("DepthOfField blurs the distance all the time. Players need it sharp, keep it for menus and scenes")
			elseif e:IsA("BlurEffect") and e.Size > 0 then
				note("a BlurEffect is on, the whole picture is soft")
			elseif e:IsA("SunRaysEffect") and e.Intensity > 0.25 then
				note("sun rays of %s are too strong, 0.02-0.1 is enough", tostring(round(e.Intensity)))
			end
		elseif e:IsA("Atmosphere") then atmosphere = e
		elseif e:IsA("Sky") then sky = e end
	end
end
for name, n in pairs(count) do if n > 1 then note("%d active %s at once, they add up or only one counts", n, name) end end
if atmosphere then
	fact("Atmosphere: density %s, haze %s, glare %s", tostring(round(atmosphere.Density)), tostring(round(atmosphere.Haze)), tostring(round(atmosphere.Glare)))
	if atmosphere.Glare > 0 and atmosphere.Haze <= 0 then note("Atmosphere.Glare is %s but does nothing: it needs Haze above 0", tostring(round(atmosphere.Glare))) end
	if (atmosphere.Haze <= 0 or atmosphere.Glare <= 0) and bright(atmosphere.Decay) < 0.95 and atmosphere.Decay ~= atmosphere.Color and atmosphere.Haze + atmosphere.Glare > 0 then
		note("Atmosphere.Decay has a colour but does nothing: it needs Haze and Glare above 0")
	end
	if Lighting.FogEnd < 10000 then note("FogEnd is set, but an Atmosphere is there, so the old fog has no effect. Density and StartDistance do that now") end
	if atmosphere.Density > 0.45 then note("atmosphere density %s swallows the background", tostring(round(atmosphere.Density))) end
else
	note("no Atmosphere: far things are as strong as close ones. Density 0.2-0.35, colour of the horizon")
end
if not sky then note("no Sky object, so the standard sky shows. The sky also colours shadows and reflections, choose one that fits the game") end

-- Lamps and materials
local lamps, shadowed, strong, neon, metal, glossy, glass, parts = {}, 0, 0, 0, 0, 0, 0, 0
for _, d in ipairs(ROOT:GetDescendants()) do
	if d:IsA("Light") and d.Enabled then
		local at = d.Parent and (d.Parent:IsA("BasePart") and d.Parent.Position or d.Parent:IsA("Attachment") and d.Parent.WorldPosition)
		if at then table.insert(lamps, { at = at, range = d.Range }) end
		if d.Shadows then shadowed += 1 end
		if d.Brightness > 8 then strong += 1 end
	elseif d:IsA("BasePart") then
		parts += 1
		if d.Material == Enum.Material.Neon and d.Size.X * d.Size.Y * d.Size.Z > 400 then neon += 1 end
		if d.Material == Enum.Material.Glass then glass += 1 end
		if (d.Material == Enum.Material.Metal or d.Material == Enum.Material.DiamondPlate or d.Material == Enum.Material.Foil) then metal += 1 end
		if d.Reflectance > 0.3 then glossy += 1 end
	elseif d:IsA("SurfaceAppearance") and (read(d, "MetalnessMap") or "") ~= "" then
		metal += 1
	end
end
fact("%d lamps, %d with shadows, %d metal surfaces", #lamps, shadowed, metal)
if metal > 0 and Lighting.EnvironmentSpecularScale < 0.3 then note("metal has nothing to mirror. EnvironmentSpecularScale to 0.6-1") end
if shadowed > 12 then note("%d lamps cast shadows. Keep them for a few important ones, weak devices drop them anyway", shadowed) end
if strong > 0 then note("%d lamps are brighter than 8, they burn out what is close to them", strong) end
if neon > 0 then note("%d big Neon parts: flat glowing areas without any form. Small tubes and lamps only", neon) end
if glossy > 0 then note("%d parts with Reflectance above 0.3, an old look. Use metalness and roughness", glossy) end
if glass > 60 then note("%d Glass parts, each layer is drawn again and hides effects behind it", glass) end
local crowded = 0
for i, a in ipairs(lamps) do
	local near = 0
	for j, b in ipairs(lamps) do if i ~= j and (a.at - b.at).Magnitude < (a.range + b.range) * 0.5 then near += 1 end end
	if near >= 6 then crowded += 1 end
	if i > 400 then break end
end
if crowded > 0 then note("%d lamps overlap with six or more others. Fewer, larger ones look calmer and run faster", crowded) end
if STYLE == "stud" and not soft and Lighting.EnvironmentSpecularScale > 0.8 then note("stud style: strong reflections on every stud make noise, EnvironmentSpecularScale about 0.3-0.6") end

local out = { "== LIGHT AND PICTURE (" .. STYLE .. " style) ==" }
for _, f in ipairs(facts) do table.insert(out, "  " .. f) end
for _, n in ipairs(#notes > 0 and notes or { "ok" }) do table.insert(out, "- " .. n) end
table.insert(out, "Look at it at quality level 1, 8 and 21 (Studio Settings, Rendering, Editor Quality Level).")
return table.concat(out, "\n")
