--!nocheck
-- Motion design for Roblox interfaces: springs that can change their goal mid-flight, stagger, counting numbers,
-- text that arrives letter by letter, and a timeline in seconds or beats. ModuleScript, client only.
--
--   local M = require(...)
--   M.spring(button.UIScale, { Scale = 1 }, "pop")                         -- keeps its speed when it is called again
--   M.stagger(cards, function(card) M.spring(card.UIScale, { Scale = 1 }, "pop") end)
--   M.count(coins, 1200, 5400, { format = M.short })                        -- 1.2K ... 5.4K, with a small punch on arrival
--   M.letters(title, { from = "below" })
--   local stop = M.timeline({ { 0, open }, { 0.35, sound }, { 0.9, reward } })
--   M.info("pop")                                                           -- how far it overshoots, how long it takes
--
-- With reduced motion switched on, everything still happens, but without bouncing, travelling and shaking.

local RunService = game:GetService("RunService")
local GuiService = game:GetService("GuiService")

local M = {}

-- stiffness = how fast, damping = 1 no overshoot, below 1 it swings past the goal
M.presets = {
	snap = { 1400, 0.9 },  -- buttons, toggles
	move = { 700, 0.9 },   -- panels, tabs
	calm = { 300, 0.9 },   -- whole screens
	pop = { 800, 0.6 },    -- rewards, badges, small things that may be playful
	bounce = { 380, 0.5 }, -- one hero moment, never a menu
	fade = { 1600, 1 },    -- colour and transparency. These never overshoot
}

function M.reduced()
	local ok, on = pcall(function() return GuiService.ReducedMotionEnabled end)
	return ok and on == true
end

local function preset(kind)
	local p = type(kind) == "table" and kind or M.presets[kind or "move"] or M.presets.move
	return p[1], M.reduced() and math.max(p[2], 1) or p[2]
end

function M.info(kind)
	local stiffness, damping = preset(kind)
	local w = math.sqrt(stiffness)
	local past = damping < 1 and math.exp(-damping * math.pi / math.sqrt(1 - damping ^ 2)) or 0
	local time = (damping < 1 and 4 / damping or 5.8) / w
	print(("spring %g / %g: %.0f%% past the goal, settled after %.2f s"):format(stiffness, damping, past * 100, time))
	return past, time
end

-- values as lists of numbers, so that one spring works for everything
local pack = {
	number = { function(v) return { v } end, function(t) return t[1] end },
	Vector2 = { function(v) return { v.X, v.Y } end, function(t) return Vector2.new(t[1], t[2]) end },
	Vector3 = { function(v) return { v.X, v.Y, v.Z } end, function(t) return Vector3.new(t[1], t[2], t[3]) end },
	UDim = { function(v) return { v.Scale, v.Offset } end, function(t) return UDim.new(t[1], t[2]) end },
	UDim2 = { function(v) return { v.X.Scale, v.X.Offset, v.Y.Scale, v.Y.Offset } end, function(t) return UDim2.new(t[1], t[2], t[3], t[4]) end },
	Color3 = { function(v) return { v.R, v.G, v.B } end, function(t)
		return Color3.new(math.clamp(t[1], 0, 1), math.clamp(t[2], 0, 1), math.clamp(t[3], 0, 1))
	end },
}

local active, link = {}, nil -- active[object][property] = spring

local function step(dt)
	dt = math.min(dt, 0.1)
	local anything = false
	for object, properties in active do
		for name, s in properties do
			local w, z = math.sqrt(s.stiffness), s.damping
			local moving = false
			for i, goal in s.goal do -- exact solution, so a slow frame can never make it explode
				local x, v = s.at[i] - goal, s.speed[i]
				local nx, nv
				if z < 0.999 then
					local wd = w * math.sqrt(1 - z * z)
					local e, c, q = math.exp(-z * w * dt), math.cos(wd * dt), math.sin(wd * dt)
					local b = (v + z * w * x) / wd
					nx = e * (x * c + b * q)
					nv = e * (wd * (b * c - x * q) - z * w * (x * c + b * q))
				else
					local e = math.exp(-w * dt)
					local b = v + w * x
					nx = e * (x + b * dt)
					nv = e * (b - w * (x + b * dt))
				end
				s.at[i], s.speed[i] = goal + nx, nv
				if math.abs(nx) > s.small[i] or math.abs(nv) > s.small[i] * 20 then moving = true end
			end
			if not moving then
				for i, goal in s.goal do s.at[i] = goal end
			end
			local ok = pcall(function() object[name] = s.unpack(s.at) end)
			if not moving or not ok then
				properties[name] = nil
				if s.done then task.spawn(s.done) end
			end
		end
		if next(properties) then anything = true else active[object] = nil end
	end
	if not anything and link then
		link:Disconnect()
		link = nil
	end
end

function M.spring(object, goals, kind, done)
	local stiffness, damping = preset(kind)
	active[object] = active[object] or {}
	for name, goal in goals do
		local way = pack[typeof(goal)]
		assert(way, "cannot animate " .. typeof(goal))
		local target, old = way[1](goal), active[object][name]
		local start = old and old.at or way[1](object[name])
		local speed, small = old and old.speed or {}, {}
		for i = 1, #target do
			speed[i] = speed[i] or 0
			small[i] = math.max(math.abs(target[i] - start[i]) * 0.001, 1e-4)
		end
		active[object][name] = { at = start, speed = speed, goal = target, small = small, stiffness = stiffness, damping = damping, unpack = way[2], done = done }
		done = nil -- only once, with the first property
	end
	link = link or RunService.PreRender:Connect(step)
end

-- One after the other. The whole wave stays below limit seconds, no matter how many there are
function M.stagger(list, action, gap, limit)
	gap = math.min(gap or 0.04, (limit or 0.3) / math.max(#list, 1))
	for i, item in list do
		task.delay(M.reduced() and 0 or (i - 1) * gap, action, item, i)
	end
	return gap * #list
end

function M.short(n)
	local a = math.abs(n)
	for _, unit in { { 1e12, "T" }, { 1e9, "B" }, { 1e6, "M" }, { 1e3, "K" } } do
		if a >= unit[1] then
			local v = math.floor(n / unit[1] * 10) / 10
			return (("%.1f"):format(v):gsub("%.0$", "")) .. unit[2]
		end
	end
	return tostring(math.round(n))
end

-- Fast at first, slow at the end, because the last digits are the ones people read
function M.count(label, from, to, options)
	options = options or {}
	local time, format = options.time or 0.7, options.format or function(n) return tostring(math.round(n)) end
	label:SetAttribute("Counting", (label:GetAttribute("Counting") or 0) + 1)
	local mine = label:GetAttribute("Counting")
	local began, connection = os.clock(), nil
	connection = RunService.PreRender:Connect(function()
		if not label.Parent or label:GetAttribute("Counting") ~= mine then connection:Disconnect() return end -- a newer count took over
		local t = math.clamp((os.clock() - began) / time, 0, 1)
		label.Text = format(from + (to - from) * (1 - (1 - t) ^ 4))
		if t >= 1 then
			connection:Disconnect()
			local scale = label:FindFirstChildOfClass("UIScale")
			if scale and not M.reduced() then
				scale.Scale = 1.18
				M.spring(scale, { Scale = 1 }, "pop")
			end
			if options.done then options.done() end
		end
	end)
end

-- A headline that arrives letter by letter. Makes one label per letter in the same place and hides the original.
-- Returns a function that puts the original back
function M.letters(label, options)
	options = options or {}
	local text = label.ContentText ~= "" and label.ContentText or label.Text
	if M.reduced() then
		label.TextTransparency = 1
		M.spring(label, { TextTransparency = 0 }, "fade")
		return function() end
	end
	local holder = Instance.new("Frame")
	holder.Name, holder.BackgroundTransparency = "Letters", 1
	holder.AnchorPoint, holder.Position, holder.Size = label.AnchorPoint, label.Position, label.Size
	holder.Rotation, holder.ZIndex, holder.LayoutOrder = label.Rotation, label.ZIndex, label.LayoutOrder
	local row = Instance.new("UIListLayout")
	row.FillDirection, row.SortOrder = Enum.FillDirection.Horizontal, Enum.SortOrder.LayoutOrder
	row.VerticalAlignment = Enum.VerticalAlignment.Center
	row.HorizontalAlignment = label.TextXAlignment == Enum.TextXAlignment.Left and Enum.HorizontalAlignment.Left
		or label.TextXAlignment == Enum.TextXAlignment.Right and Enum.HorizontalAlignment.Right or Enum.HorizontalAlignment.Center
	row.Parent = holder
	local size = label.TextScaled and label.TextBounds.Y or label.TextSize
	local letters, index = {}, 0
	for first, last in utf8.graphemes(text) do
		index += 1
		local slot = Instance.new("Frame") -- the slot keeps the place, the letter inside moves
		slot.BackgroundTransparency, slot.LayoutOrder = 1, index
		slot.AutomaticSize, slot.Size = Enum.AutomaticSize.X, UDim2.fromScale(0, 1)
		local letter = label:Clone()
		for _, child in letter:GetChildren() do
			if not (child:IsA("UIStroke") or child:IsA("UIGradient")) then child:Destroy() end
		end
		letter.Text = string.sub(text, first, last)
		letter.AnchorPoint, letter.Position, letter.Size = Vector2.new(0, 0), UDim2.new(), UDim2.fromScale(0, 1)
		letter.AutomaticSize, letter.TextScaled, letter.TextSize = Enum.AutomaticSize.X, false, size
		letter.Rotation, letter.Visible, letter.TextTransparency = 0, true, 1
		local scale = Instance.new("UIScale")
		scale.Parent = letter
		letter.Parent = slot
		slot.Parent = holder
		table.insert(letters, { letter, scale })
	end
	holder.Parent = label.Parent
	label.Visible = false
	local from = options.from or "below"
	M.stagger(letters, function(pair)
		local letter, scale = pair[1], pair[2]
		letter.Position = from == "below" and UDim2.fromScale(0, 0.6) or from == "above" and UDim2.fromScale(0, -0.6) or UDim2.new()
		scale.Scale = from == "slam" and 1.9 or 0.7
		M.spring(letter, { Position = UDim2.new() }, options.kind or "pop")
		M.spring(scale, { Scale = 1 }, options.kind or "pop")
		M.spring(letter, { TextTransparency = label.TextTransparency }, "fade")
	end, options.gap or 0.035, options.limit or 0.6)
	return function()
		label.Visible = true
		holder:Destroy()
	end
end

-- { { time, action }, ... }. With bpm the times are beats, so big moments land on the music
function M.timeline(steps, options)
	options = options or {}
	local unit = options.bpm and 60 / options.bpm or 1
	local threads = {}
	for _, s in steps do
		table.insert(threads, task.delay(s[1] * unit / (options.speed or 1), s[2]))
	end
	return function()
		for _, thread in threads do pcall(task.cancel, thread) end
	end
end

return M
