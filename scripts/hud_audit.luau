--!nocheck
-- Roblox HUD audit. Read-only: it never changes the place.
-- Best run during a playtest on the client, because sizes and script-made UI are real there.
-- In Edit mode it reads StarterGui instead. Set the Studio device emulator to a phone for touch checks.
-- Every finding is a question: fix it, or say why it is on purpose.

local MIN_TOUCH = 44              -- smallest comfortable tap target in pixels
local MIN_TEXT = 12               -- smallest readable text in pixels
local STYLE = "stud"              -- "stud", "pixel" or "smooth"
local MAX_EXAMPLES = 5

local out = {}
local function say(text) table.insert(out, text) end
local function bucket() return { count = 0, order = {}, seen = {} } end
local function add(b, inst, extra)
	b.count += 1
	local name = inst:GetFullName() .. (extra and ("  " .. extra) or "")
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
local function ranked(label, map, limit)
	local list = {}
	for key, n in pairs(map) do table.insert(list, { key, n }) end
	if #list == 0 then return end
	table.sort(list, function(a, b) return a[2] > b[2] end)
	local text = {}
	for i = 1, math.min(limit, #list) do table.insert(text, ("%s x%d"):format(list[i][1], list[i][2])) end
	say(("- %s (%d different): %s"):format(label, #list, table.concat(text, ", ")))
end

local player = game:GetService("Players").LocalPlayer
local ROOT = player and player:FindFirstChildOfClass("PlayerGui") or game:GetService("StarterGui")
local screen = workspace.CurrentCamera and workspace.CurrentCamera.ViewportSize or Vector2.zero
local onPhone = screen.X > 0 and math.min(screen.X, screen.Y) <= 500

local function shown(gui)
	local node = gui
	while node and node ~= ROOT do
		if node:IsA("LayerCollector") then return node:IsA("ScreenGui") and node.Enabled end
		if node:IsA("GuiObject") and not node.Visible then return false end
		if node:IsA("CanvasGroup") and node.GroupTransparency >= 0.99 then return false end
		node = node.Parent
	end
	return false
end
local function hasBacking(gui)
	local node = gui
	while node and node:IsA("GuiObject") do
		if node.BackgroundTransparency < 0.7 then return true end
		if (node:IsA("ImageLabel") or node:IsA("ImageButton")) and node.Image ~= "" and node.ImageTransparency < 0.7 then return true end
		node = node.Parent
	end
	return false
end

say(("== HUD (%s, %d x %d, %s style) =="):format(ROOT.Name, screen.X, screen.Y, STYLE))
if not onPhone then say("- screen is not phone sized: run again with a phone in the device emulator to check tapping") end
local small, tiny, clipped, bare, thumb, off, noInset, empty, blurry, uneven =
	bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket(), bucket()
local fonts, strokes, corners, tiles = {}, {}, {}, {}
local strokeCount, shadowCount, visible, buttons = 0, 0, 0, 0

for _, d in ipairs(ROOT:GetDescendants()) do
	local host = d.Parent
	if d:IsA("UIComponent") then
		if host and host:IsA("GuiObject") and shown(host) then
			if d:IsA("UIStroke") then
				strokeCount += 1
				local scaled = d.StrokeSizingMode == Enum.StrokeSizingMode.ScaledSize
				tally(strokes, ("%.3g%s"):format(d.Thickness, scaled and " scaled" or "px"))
			elseif d:IsA("UIShadow") then
				shadowCount += 1
			elseif d:IsA("UICorner") then
				tally(corners, tostring(d.CornerRadius))
			end
		end
	elseif d:IsA("GuiObject") and shown(d) then
		visible += 1
		local size, centre = d.AbsoluteSize, d.AbsolutePosition + d.AbsoluteSize / 2
		if d:IsA("GuiButton") then
			buttons += 1
			if math.min(size.X, size.Y) < MIN_TOUCH then add(small, d, ("%d x %d"):format(size.X, size.Y)) end
			if onPhone then
				local x, y = centre.X / screen.X, centre.Y / screen.Y
				if y > 0.55 and (x < 0.3 or x > 0.8) then add(thumb, d) end
			end
			local layer = d:FindFirstAncestorWhichIsA("ScreenGui")
			if layer and layer.ScreenInsets == Enum.ScreenInsets.None then add(noInset, d) end
		end
		local outside = centre.X < 0 or centre.Y < -60 or centre.X > screen.X or centre.Y > screen.Y
		if screen.X > 0 and outside and not d:FindFirstAncestorWhichIsA("ScrollingFrame") then add(off, d) end
		local isText = d:IsA("TextLabel") or d:IsA("TextButton") or d:IsA("TextBox")
		if isText and d.Text ~= "" and d.TextTransparency < 1 then
			tally(fonts, d.FontFace.Family:match("([^/]+)%.json$") or d.FontFace.Family)
			if d.TextBounds.Y > 0 and not d.TextFits then add(clipped, d) end
			local height = d.TextScaled and d.TextBounds.Y or d.TextSize
			if height > 0 and height < MIN_TEXT then add(tiny, d, ("%d px"):format(height)) end
			local outlined = d:FindFirstChildWhichIsA("UIStroke") or d:FindFirstChildWhichIsA("UIShadow")
				or d.TextStrokeTransparency < 0.7
			if not outlined and not hasBacking(d) then add(bare, d) end
			if STYLE == "pixel" and d.TextScaled then add(uneven, d) end
		end
		if d:IsA("ImageLabel") or d:IsA("ImageButton") then
			if d.Image ~= "" then
				if d.ScaleType == Enum.ScaleType.Tile then tally(tiles, tostring(d.TileSize)) end
				if STYLE == "pixel" and d.ResampleMode ~= Enum.ResamplerMode.Pixelated then add(blurry, d) end
			elseif d:IsA("ImageLabel") and d.BackgroundTransparency >= 1 then
				add(empty, d)
			end
		end
	end
end

say(("- visible objects: %d, buttons: %d, strokes: %d%s, shadows: %d%s"):format(visible, buttons,
	strokeCount, strokeCount > 300 and "  <- over 300" or "", shadowCount, shadowCount > 100 and "  <- over 100" or ""))
ranked("fonts", fonts, 6)
ranked("stroke sizes", strokes, 8)
ranked("corner radii", corners, 8)
ranked("tile sizes", tiles, 6)
report("buttons smaller than " .. MIN_TOUCH .. " px", small)
report("text smaller than " .. MIN_TEXT .. " px", tiny)
report("text that does not fit", clipped)
report("text straight on the world, no outline or shadow", bare)
report("buttons in the mobile thumb corners", thumb)
report("buttons in a ScreenGui without safe area", noInset)
report("visible but off screen", off)
report("image labels without an image", empty)
report("pixel style: image not set to Pixelated", blurry)
report("pixel style: TextScaled breaks the pixel size", uneven)

local text = table.concat(out, "\n")
print(text)
return text
