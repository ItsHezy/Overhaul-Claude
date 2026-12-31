--!strict
--[[
Sound manager for Roblox. ModuleScript, used from LocalScripts. Built on the Audio API (AudioPlayer, Wire, AudioEmitter),
which Roblox recommends instead of Sound and SoundGroup.

	local Sound = require(script.Parent.Sound).new({
		sounds = {
			ui_click = { ids = {111, 112, 113}, bus = "UI" },
			coin     = { ids = {121, 122, 123}, bus = "UI", tuned = true, voices = 4 },
			hit      = { ids = {131, 132}, bus = "World", range = 90, duck = 2 },
			pull_legendary = { ids = {141}, bus = "UI", tuned = true, duck = 9, hold = 3.2 },
			step_grass = { ids = {151, 152, 153}, bus = "Player" },
			campfire = { ids = {161}, bus = "World", range = 45 },
		},
		music = {
			calm = { mix = 171 },                                   -- one file
			fight = { drums = 181, bass = 182, chords = 183, melody = 184 }, -- tracks that run together
		},
	})

	Sound:play("ui_click")                    -- flat, for the player
	Sound:play("hit", part.Position)          -- in the world
	Sound:combo("coin")                       -- every coin in a row one step higher
	local fire = Sound:loop("campfire", part) -- fire.stop(1), fire.pitch(1.2), fire.volume(0.5)
	Sound:music("calm", 2)                    -- cross-fades in 2 seconds, Sound:music(nil, 1) stops
	Sound:track("drums", 0, 1)                -- silent drums, 1 second
	Sound:buttons(playerGui)                  -- click and hover for every button
	Sound:footsteps(character)
	Sound:setVolume("Music", 0.6)             -- for the settings menu, 0 to 1
	print(Sound:check())                      -- which IDs do not load

Rules it takes care of: no variation twice in a row, a little pitch and volume change, no more voices than useful, a pause between
repeats, music steps back for big moments, nothing is heard across the whole map, everything passes one limiter.

Buses: UI, Player, World, Ambience, Voice, Music. Per sound: ids, bus, db (trim in decibels), pitch (semitones up or down at random,
default 0.6), tuned (true for notes: no random pitch), voices, cooldown, range (studs), near, duck (dB), hold (seconds).
]]

local RunService = game:GetService("RunService")
local SoundService = game:GetService("SoundService")
local TweenService = game:GetService("TweenService")
local UserInputService = game:GetService("UserInputService")

export type Entry = {
	ids: { number | string },
	bus: string?,
	db: number?,
	pitch: number?,
	tuned: boolean?,
	voices: number?,
	cooldown: number?,
	range: number?,
	near: number?,
	duck: number?,
	hold: number?,
}
type Voice = { player: AudioPlayer, emitter: AudioEmitter?, spot: Attachment?, id: number, at: number }
export type Loop = { stop: (number?) -> (), pitch: (number) -> (), volume: (number) -> () }

local BUSES = { "UI", "Player", "World", "Ambience", "Voice", "Music" }
local EAR = "OverhaulWorld" -- own group, so that a second listener in the game does not play everything twice
local STEPS = { 0, 2, 4, 7, 9, 12, 14, 16 } -- major pentatonic in semitones, higher gets shrill
local FLOOR: { [string]: string } = {
	Grass = "step_grass", LeafyGrass = "step_grass", Ground = "step_grass", Mud = "step_grass", Fabric = "step_grass", Carpet = "step_grass",
	Wood = "step_wood", WoodPlanks = "step_wood", RoofShingles = "step_wood", Cardboard = "step_wood",
	Metal = "step_metal", DiamondPlate = "step_metal", CorrodedMetal = "step_metal", Foil = "step_metal",
	Sand = "step_sand", Snow = "step_snow", Glacier = "step_snow", Ice = "step_snow", Salt = "step_sand", Water = "step_water",
}

local Sound = {}
Sound.__index = Sound

local function gain(db: number): number
	return 10 ^ (db / 20)
end

local function asset(id: number | string): string
	return if type(id) == "number" then `rbxassetid://{id}` else id
end

local function wire(from: Instance, to: Instance): Wire
	local w = Instance.new("Wire")
	w.SourceInstance = from
	w.TargetInstance = to
	w.Parent = from
	return w
end

local function fade(fader: Instance, volume: number, seconds: number, out: boolean?)
	-- sine out for coming, sine in for going: together the loudness stays even
	local info = TweenInfo.new(math.max(seconds, 0.01), Enum.EasingStyle.Sine, if out then Enum.EasingDirection.In else Enum.EasingDirection.Out)
	local tween = TweenService:Create(fader, info, { Volume = volume })
	tween:Play()
	return tween
end

-- full volume up to `near`, then like in air, but really zero at `range`
local function curve(near: number, range: number): { [number]: number }
	local points: { [number]: number } = { [0] = 1 }
	for i = 0, 12 do
		local d = near * (range / near) ^ (i / 12)
		points[d] = math.clamp((near / d) * (1 - (i / 12) ^ 3), 0, 1)
	end
	return points
end

function Sound.new(config: { sounds: { [string]: Entry }, music: { [string]: { [string]: number | string } }?, listener: string? })
	assert(RunService:IsClient(), "Sound runs on the client. Let the server fire a RemoteEvent and play it there.")
	local self = setmetatable({}, Sound) :: any
	self.entries = config.sounds
	self.songs = config.music or {}
	self.voices = {} -- name -> list of Voice
	self.last = {} -- name -> { at, variation, step }
	self.links = {} -- connections
	self.random = Random.new()

	local folder = Instance.new("Folder")
	folder.Name = "SoundManager"
	folder.Parent = SoundService
	self.folder = folder

	local output = Instance.new("AudioDeviceOutput")
	output.Parent = folder
	local limiter = Instance.new("AudioLimiter")
	limiter.MaxLevel = -1
	limiter.Parent = folder
	wire(limiter, output)
	local master = Instance.new("AudioFader")
	master.Name = "Master"
	master.Parent = folder
	wire(master, limiter)
	self.buses = { Master = master }
	for _, name in BUSES do
		local bus = Instance.new("AudioFader")
		bus.Name = name
		bus.Parent = folder
		wire(bus, master)
		self.buses[name] = bus
	end
	-- music steps back on this one, so that the setting of the player stays untouched
	local duck = Instance.new("AudioFader")
	duck.Name = "MusicDuck"
	duck.Parent = folder
	wire(duck, self.buses.Music)
	self.duckFader = duck

	-- one ear per bus, that way sounds in the world obey the bus of their entry
	self.ears = {}
	for _, name in { "Player", "World", "Ambience", "Voice" } do
		local ear = Instance.new("AudioListener")
		ear.Name = "Ear" .. name
		ear.AudioInteractionGroup = EAR .. name
		wire(ear, self.buses[name])
		self.ears[name] = ear
	end
	local function place()
		local camera = workspace.CurrentCamera
		for _, ear in self.ears do
			ear.Parent = camera
		end
	end
	place()
	table.insert(self.links, workspace:GetPropertyChangedSignal("CurrentCamera"):Connect(place))

	-- load everything now: a sound that loads when it is needed comes too late
	for name, entry in self.entries do
		self.voices[name] = {}
		for variation in entry.ids do
			self:_voice(name, variation)
		end
	end
	return self
end

function Sound:_busOf(entry: Entry): string
	return if entry.bus and self.buses[entry.bus] then entry.bus else (if entry.range then "World" else "UI")
end

function Sound:_voice(name: string, variation: number): Voice
	local entry: Entry = self.entries[name]
	local player = Instance.new("AudioPlayer")
	player.Name = name
	player.Asset = asset(entry.ids[variation])
	player.Parent = self.folder
	wire(player, self.buses[self:_busOf(entry)])
	local voice: Voice = { player = player, id = variation, at = 0 }
	table.insert(self.voices[name], voice)
	return voice
end

-- moves a voice into the world or back to flat
function Sound:_place(voice: Voice, entry: Entry, position: Vector3?)
	local bus = self:_busOf(entry)
	if position and self.ears[bus] then
		if not voice.emitter then
			local spot = Instance.new("Attachment")
			spot.Name = "SoundSpot"
			spot.Parent = workspace.Terrain
			local emitter = Instance.new("AudioEmitter")
			emitter.AudioInteractionGroup = EAR .. bus
			emitter:SetDistanceAttenuation(curve(entry.near or 8, entry.range or 80))
			emitter.Parent = spot
			voice.emitter, voice.spot = emitter, spot
		end
		(voice.spot :: Attachment).WorldPosition = position
	end
	local w = voice.player:FindFirstChildOfClass("Wire") :: Wire
	w.TargetInstance = if position and voice.emitter then voice.emitter else self.buses[bus]
end

-- where: nothing (flat), a Vector3, a part, an attachment or a model. One-shots stay where they started, even if the part is destroyed
function Sound:play(name: string, where: any?, options: { step: number?, db: number? }?): AudioPlayer?
	local entry: Entry? = self.entries[name]
	if not entry then
		warn(`[Sound] '{name}' does not exist`)
		return nil
	end
	local position: Vector3? = nil
	if typeof(where) == "Vector3" then
		position = where
	elseif typeof(where) == "Instance" then
		position = if where:IsA("Attachment") then where.WorldPosition elseif where:IsA("PVInstance") then where:GetPivot().Position else nil
	end
	local camera = workspace.CurrentCamera
	if position and camera and (camera.CFrame.Position - position).Magnitude > (entry.range or 80) then
		return nil -- too far away to hear, saves the voice
	end

	local now = os.clock()
	local last = self.last[name] or { at = -10, variation = 0 }
	self.last[name] = last
	if now - last.at < (entry.cooldown or 0.035) then
		return nil
	end
	last.at = now

	local count = #entry.ids
	local variation = self.random:NextInteger(1, count)
	if count > 1 and variation == last.variation then
		variation = variation % count + 1
	end
	last.variation = variation

	-- a free voice with this variation, or a new one, or the oldest
	local pick: Voice? = nil
	local oldest: Voice? = nil
	local busy = 0
	for _, voice in self.voices[name] do
		if voice.player.IsPlaying then
			busy += 1
			if not oldest or voice.at < oldest.at then
				oldest = voice
			end
		elseif voice.id == variation then
			pick = voice
		end
	end
	if busy >= (entry.voices or 4) and oldest then
		pick = oldest
		oldest.player:Stop()
	end
	local voice: Voice = pick or self:_voice(name, variation)
	voice.at = now

	local player = voice.player
	local semitones = (options and options.step) or 0
	if not entry.tuned then
		local wobble = entry.pitch or 0.6
		semitones += self.random:NextNumber(-wobble, wobble)
	end
	player.PlaybackSpeed = 2 ^ (semitones / 12)
	player.Volume = gain((entry.db or 0) + ((options and options.db) or 0) + (if count > 1 then self.random:NextNumber(-1.2, 0.6) else 0))
	self:_place(voice, entry, position)
	player.TimePosition = 0
	player:Play()
	if entry.duck then
		self:duck(entry.duck, entry.hold or 0.15)
	end
	return player
end

-- the same sound again within `patience` seconds climbs the scale and stays on top
function Sound:combo(name: string, where: any?, patience: number?): number
	local key = "combo_" .. name
	local state = self.last[key] or { at = -10, step = 0 }
	self.last[key] = state
	local now = os.clock()
	state.step = if now - state.at > (patience or 1.2) then 1 else math.min(state.step + 1, #STEPS)
	state.at = now
	self:play(name, where, { step = STEPS[state.step] })
	return state.step
end

-- runs until stop() is called. With a part it follows the part and ends with it
function Sound:loop(name: string, part: Instance?, fadeIn: number?): Loop
	local entry: Entry = assert(self.entries[name], `'{name}' does not exist`)
	local bus = self:_busOf(entry)
	local player = Instance.new("AudioPlayer")
	player.Name = name .. "Loop"
	player.Asset = asset(entry.ids[self.random:NextInteger(1, #entry.ids)])
	player.Looping = true
	player.Volume = 0
	player.Parent = part or self.folder
	local target: Instance = self.buses[bus]
	local emitter: AudioEmitter? = nil
	if part and self.ears[bus] then
		local e = Instance.new("AudioEmitter")
		e.AudioInteractionGroup = EAR .. bus
		e:SetDistanceAttenuation(curve(entry.near or 8, entry.range or 80))
		e.Parent = part
		emitter, target = e, e
	end
	wire(player, target)
	player:Play()
	local full = gain(entry.db or 0)
	fade(player, full, fadeIn or 0.4)
	local done = false
	return {
		stop = function(seconds: number?)
			if done then
				return
			end
			done = true
			fade(player, 0, seconds or 0.4, true)
			task.delay((seconds or 0.4) + 0.05, function()
				player:Destroy()
				if emitter then
					emitter:Destroy()
				end
			end)
		end,
		pitch = function(speed: number)
			player.PlaybackSpeed = math.clamp(speed, 0.05, 20)
		end,
		volume = function(share: number)
			if not done then
				fade(player, full * share, 0.1)
			end
		end,
	}
end

-- cross-fades to a song from config.music. All tracks of a song start on the same sample
function Sound:music(name: string?, seconds: number?)
	if name == self.song then
		return
	end
	local time = seconds or 2
	for _, old in self.playing or {} do
		fade(old.fader, 0, time, true)
		task.delay(time + 0.1, function()
			old.player:Destroy()
			old.fader:Destroy()
		end)
	end
	self.song, self.playing = name, nil
	if not name then
		return
	end
	local song = assert(self.songs[name], `there is no music '{name}'`)
	local playing = {}
	for track, id in song do
		local player = Instance.new("AudioPlayer")
		player.Name = `{name}_{track}`
		player.Asset = asset(id)
		player.Looping = true
		player.Parent = self.folder
		local fader = Instance.new("AudioFader")
		fader.Name = player.Name .. "Fader"
		fader.Volume = 0
		fader.Parent = self.folder
		wire(player, fader)
		wire(fader, self.duckFader)
		playing[track] = { player = player, fader = fader }
	end
	self.playing = playing
	task.spawn(function()
		local limit = os.clock() + 8
		for _, p in playing do
			while not p.player.IsReady and os.clock() < limit do
				task.wait(0.05)
			end
		end
		if self.playing ~= playing then
			return -- somebody asked for another song in the meantime
		end
		local start = SoundService:GetMixerTime() + 0.1
		for track, p in playing do
			p.player:Play(start)
			fade(p.fader, (self.levels and self.levels[track]) or 1, time)
		end
	end)
end

-- layers of the running song: 0 silent, 1 full. Stays for the next song with the same track name
function Sound:track(track: string, level: number, seconds: number?)
	self.levels = self.levels or {}
	self.levels[track] = level
	local p = self.playing and self.playing[track]
	if p then
		fade(p.fader, level, seconds or 1, level < p.fader.Volume)
	end
end

-- music steps back by `db` for `hold` seconds. Overlapping calls: the deepest and the longest win
function Sound:duck(db: number, hold: number?)
	local now = os.clock()
	local state = self.ducking or { db = 0, till = 0 }
	self.ducking = state
	state.db = if now < state.till then math.max(state.db, db) else db
	state.till = math.max(state.till, now + 0.05 + (hold or 0.15))
	fade(self.duckFader, gain(-state.db), 0.05)
	local till = state.till
	task.delay(till - now, function()
		if state.till == till then
			fade(self.duckFader, 1, 0.6)
		end
	end)
end

-- for sliders. The ear hears in steps of dB, so the slider is squared: 0.5 sounds like half
function Sound:setVolume(bus: string, value: number)
	local fader = assert(self.buses[bus], `there is no bus '{bus}'`)
	local v = math.clamp(value, 0, 1)
	fader.Volume = v * v
end

-- every button below `root`, also later ones. A button can have the attribute Sound = "purchase", or "none"
function Sound:buttons(root: Instance, click: string?, hover: string?)
	local function add(button: Instance)
		if not button:IsA("GuiButton") then
			return
		end
		table.insert(self.links, button.Activated:Connect(function()
			local own = button:GetAttribute("Sound")
			if own ~= "none" then
				self:play(own or click or "ui_click")
			end
		end))
		table.insert(self.links, button.MouseEnter:Connect(function()
			if UserInputService.MouseEnabled and self.entries[hover or "ui_hover"] then
				self:play(hover or "ui_hover")
			end
		end))
	end
	for _, d in root:GetDescendants() do
		add(d)
	end
	table.insert(self.links, root.DescendantAdded:Connect(add))
end

-- steps by distance walked, sound by floor. An empty LocalScript called RbxCharacterSounds in StarterPlayerScripts turns the old ones off
function Sound:footsteps(character: Model, stride: number?)
	local humanoid = character:WaitForChild("Humanoid", 5) :: Humanoid?
	local root = character:WaitForChild("HumanoidRootPart", 5) :: BasePart?
	if not humanoid or not root then
		return
	end
	local walked = 0
	local wasInAir = false
	local connection: RBXScriptConnection
	connection = RunService.Heartbeat:Connect(function(dt)
		if not character.Parent or humanoid.Health <= 0 then
			connection:Disconnect()
			return
		end
		local floor = humanoid.FloorMaterial
		if floor == Enum.Material.Air then
			wasInAir = true
			return
		end
		local surface = FLOOR[floor.Name] or "step_stone"
		if not self.entries[surface] then
			surface = "step_stone"
		end
		if wasInAir then
			wasInAir = false
			walked = 0
			if self.entries.land then
				self:play("land", root.Position)
			end
		end
		local v = root.AssemblyLinearVelocity
		local speed = Vector3.new(v.X, 0, v.Z).Magnitude
		if speed < 2 or humanoid.MoveDirection.Magnitude < 0.05 then
			walked = 0
			return
		end
		walked += speed * dt
		-- longer steps when running
		if walked >= (stride or (2.6 + speed * 0.14)) then
			walked = 0
			if self.entries[surface] then
				self:play(surface, root.Position - Vector3.new(0, humanoid.HipHeight, 0), { db = math.clamp((speed - 16) * 0.25, -4, 3) })
			end
		end
	end)
	table.insert(self.links, connection)
end

-- waits up to `seconds` and names everything that does not load: wrong ID, deleted, or no permission for this game
function Sound:check(seconds: number?): { string }
	local limit = os.clock() + (seconds or 10)
	local missing = {}
	for name, voices in self.voices do
		for _, voice in voices do
			while not voice.player.IsReady and os.clock() < limit do
				task.wait(0.1)
			end
			if not voice.player.IsReady then
				table.insert(missing, `{name}: {voice.player.Asset}`)
			end
		end
	end
	return missing
end

function Sound:destroy()
	for _, link in self.links do
		link:Disconnect()
	end
	for _, voices in self.voices do
		for _, voice in voices do
			if voice.spot then
				voice.spot:Destroy()
			end
		end
	end
	for _, ear in self.ears do
		ear:Destroy()
	end
	self.folder:Destroy()
end

return Sound
