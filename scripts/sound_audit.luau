--!nocheck
-- Reads all sounds of a Roblox place and measures the files themselves: which do not load, which are far too loud or quiet,
-- which start late, which repeat without variation or are heard across the whole map.
-- Run it in Studio, in Edit mode. It creates silent AudioPlayers to measure and removes them again.
--
-- To compare candidates from the Creator Store before using them, put their IDs here:
local IDS = {} -- { coin = { 123, 456 }, hit = 789 }
local MEASURE = true -- false only lists settings

local SoundService = game:GetService("SoundService")
local ContentProvider = game:GetService("ContentProvider")
local notes, facts = {}, {}
local function note(...) table.insert(notes, string.format(...)) end
local function fact(...) table.insert(facts, string.format(...)) end
local function read(it, name)
	local ok, value = pcall(function() return it[name] end)
	if ok then return value end
	return nil
end
local function text(id) return id and tostring(id) or "" end

-- What is there
local found = {} -- asset -> { names, count, volume, looped }
local old, new, groups, loose, far = 0, 0, 0, 0, {}
for _, service in ipairs({ workspace, SoundService, game:GetService("ReplicatedStorage"), game:GetService("StarterGui"), game:GetService("StarterPlayer"), game:GetService("StarterPack"), game:GetService("Lighting") }) do
	for _, d in ipairs(service:GetDescendants()) do
		local class = d.ClassName
		if class == "Sound" or class == "AudioPlayer" then
			local id = class == "Sound" and text(d.SoundId) or text(read(d, "Asset"))
			if class == "Sound" then
				old += 1
				if not d.SoundGroup then loose += 1 end
				local parent = d.Parent
				if parent and (parent:IsA("BasePart") or parent:IsA("Attachment")) and d.RollOffMaxDistance > 400 then table.insert(far, d.Name) end
			else
				new += 1
			end
			if id == "" then
				note("%s has no ID", d:GetFullName())
			else
				local f = found[id] or { names = {}, count = 0, loudest = 0, loop = false }
				found[id] = f
				f.count += 1
				f.names[d.Name] = true
				f.loudest = math.max(f.loudest, d.Volume)
				f.loop = f.loop or read(d, "Looped") or read(d, "Looping") or false
				if d.Volume > 2 then note("%s has Volume %.1f. Make the others quieter instead, or the file louder", d.Name, d.Volume) end
				if (read(d, "Playing") and f.loop and class == "Sound") then f.auto = true end
			end
		elseif class == "SoundGroup" then
			groups += 1
		end
	end
end
fact("%d Sound, %d AudioPlayer, %d SoundGroup", old, new, groups)
if old > 0 and new == 0 then note("everything runs on Sound, which Roblox now discourages. For new work use AudioPlayer and Wire, scripts/sound.luau does that") end
if old > 3 and loose / old > 0.5 then note("%d of %d Sounds have no SoundGroup: music and effects cannot be mixed or turned down separately", loose, old) end
if #far > 0 then note("%d sounds in the world are heard further than 400 studs (%s). 60-150 is normal, the default is 10000", #far, table.concat(far, ", ", 1, math.min(#far, 5))) end
if old + new == 0 and next(IDS) == nil then note("there is no sound in this place. Order: click, coin or main action, reward, steps, ambience, music") end
for name, ids in pairs(IDS) do
	for _, id in ipairs(type(ids) == "table" and ids or { ids }) do
		found[type(id) == "number" and "rbxassetid://" .. id or id] = { names = { [name] = true }, count = 1, loudest = 1, loop = false }
	end
end

-- The files. Loudness here is plain RMS of the loudest 0.4 s, good enough to compare them with each other
local results = {}
if MEASURE then
	local folder = Instance.new("Folder")
	folder.Name = "SoundAuditTemp"
	folder.Parent = SoundService
	local players = {}
	for id in pairs(found) do
		local p = Instance.new("AudioPlayer")
		p.Volume = 0
		pcall(function() p.Asset = id end)
		p.Parent = folder
		players[id] = p
	end
	pcall(function() ContentProvider:PreloadAsync(folder:GetChildren()) end)
	local limit = os.clock() + 12
	for id, p in pairs(players) do
		while not p.IsReady and os.clock() < limit do task.wait(0.1) end
		local f = found[id]
		local names = {}
		for n in pairs(f.names) do table.insert(names, n) end
		table.sort(names)
		local name = table.concat(names, "/")
		if not p.IsReady then
			note("%s (%s) does not load: wrong, deleted or not shared with this game", name, id)
		else
			local long = p.TimeLength
			local part = math.min(long, 8)
			local ok, wave = pcall(function() return p:GetWaveformAsync(NumberRange.new(0, part), 4000) end)
			if ok and type(wave) == "table" and #wave > 100 then
				local n, peak = #wave, 0
				for _, v in ipairs(wave) do peak = math.max(peak, math.abs(v)) end
				local start = 1
				while start < n and math.abs(wave[start]) < peak * 0.05 do start += 1 end
				local window = math.clamp(math.floor(0.4 / part * n), 1, n)
				local sum, best = 0, 0
				for i = 1, n do
					sum += wave[i] ^ 2
					if i > window then sum -= wave[i - window] ^ 2 end
					best = math.max(best, sum)
				end
				-- a file shorter than 0.4 s counts as if silence followed, like the ear does
				local rms = math.sqrt(best / math.max(window, 0.4 / part * n))
				local db = 20 * math.log10(math.max(rms, 1e-6))
				table.insert(results, { name = name, id = id, db = db, played = db + 20 * math.log10(math.max(f.loudest, 1e-3)), peak = peak, long = long, head = (start - 1) / n * part, loop = f.loop })
			else
				fact("%s: %.2f s, the waveform could not be read", name, long)
			end
		end
	end
	folder:Destroy()
	table.sort(results, function(a, b) return a.played > b.played end)
	local middle = {}
	for _, r in ipairs(results) do if r.long < 6 then table.insert(middle, r.played) end end
	table.sort(middle)
	local median = middle[math.ceil(#middle / 2)]
	for _, r in ipairs(results) do
		fact("%-22s %6.2f s  file %5.1f dB  as set %5.1f dB  starts after %3.0f ms  %s", r.name, r.long, r.db, r.played, r.head * 1000, r.id)
		if r.head > 0.03 and r.long < 6 then note("%s starts %.0f ms late. Set PlaybackRegion to NumberRange.new(%.3f, %.3f)", r.name, r.head * 1000, r.head, r.long) end
		if r.peak < 0.05 then note("%s is nearly silent (peak %.2f)", r.name, r.peak) end
		if median and #middle >= 4 and r.long < 6 and math.abs(r.played - median) > 9 then
			note("%s is %.0f dB %s than most others. That is fine for an explosion, wrong for a click. Volume %.2f would bring it to the middle", r.name, math.abs(r.played - median), r.played > median and "louder" or "quieter", 10 ^ ((median - r.db) / 20))
		end
		if r.loop and r.long < 8 then note("%s loops after only %.1f s, the ear notices that quickly. 20-60 s for ambience", r.name, r.long) end
	end
end

-- Repeated sounds without variation
local base = {}
for _, f in pairs(found) do
	for name in pairs(f.names) do
		local key = string.lower((string.gsub(name, "[%s_%-]*%d+$", "")))
		base[key] = (base[key] or 0) + 1
	end
end
for _, often in ipairs({ "step", "coin", "hit", "punch", "swing", "shot", "shoot", "pickup" }) do
	local kinds, seen = 0, nil
	for key, n in pairs(base) do
		if string.find(key, often, 1, true) then kinds += n seen = key end
	end
	if kinds == 1 then note("'%s' has only one version and plays all the time. 3-6 versions, and PlaybackSpeed 0.96-1.04 at random", seen) end
end

print("== SOUND AUDIT ==")
for _, f in ipairs(facts) do print("  " .. f) end
if #notes == 0 then print("nothing stands out. Now listen: on phone speakers, quietly, for ten minutes") else
	print(#notes .. " things to look at:")
	for i, n in ipairs(notes) do if i <= 30 then print("- " .. n) end end
end
