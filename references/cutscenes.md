# Cutscenes

Work like a film director who knows that players want to play. A camera that floats through the world with the normal game lens, stops at every point and shows everything from the middle distance is a failure, even if it runs without errors.

Character movement and the beats of a rare pull: `animation.md`. Effects: `vfx.md`.

Contents: 1 Is it worth one, 2 Shot list, 3 Framing and lens, 4 Camera moves, 5 Cuts, 6 Staging, 7 Light and finish, 8 Text and sound, 9 Comfort, 10 Build it in Roblox, 11 Check

## 1. Is it worth one
Taking the camera away costs the player something. Do it when they get something back: a place, a threat, a prize, a goal. Everything else is told while they play.

| Kind | Length | What it has to do |
|---|---|---|
| First join, intro | 10-20 s | World, then goal, then the player's own character. Hand over exactly there |
| Area fly-through | 6-12 s | One curve past two or three landmarks, ends behind the player |
| Boss intro | 4-8 s | Place, first sign, face, name. The fight starts on the last frame |
| Boss death | 3-6 s | Freeze, slow collapse in a wide shot, silence, then the reward |
| Item or pet reveal | 2-4 s | Section 7 in `animation.md` |
| Ultimate attack | 1.5-3 s | One extreme angle, the strike, back. Only the attacker's camera changes, never that of other players |
| Round start | 3-6 s | Map, teams, go |
| Dialogue | 2-5 s per line | Player taps to continue |

Shorter is nearly always better. The second time, players see a short version or none.

## 2. Shot list
Write it before touching the camera. One line per shot: **what the viewer learns, size, angle, movement, seconds, sound.** A shot in which nothing new is learned is cut.

A pattern that works for most scenes: **where are we** (wide), **who is it about** (medium or full), **what do they see** (their view or over the shoulder), **how does it feel** (close), **what happens now** (wide or full, movement).

Start as late as possible and leave as early as possible. Hold the strongest picture a little longer than feels necessary.

## 3. Framing and lens
The game camera uses a very wide lens. Up close it bends faces and makes everything look small. A narrow lens from further away is the biggest single step towards film.

| Size | Visible | Lens, vertical degrees | Use |
|---|---|---|---|
| Vista | The place, figures tiny | 55-65 | Opening, scale |
| Wide | Figure and surroundings | 45-55 | Who stands where |
| Full | Head to feet | 35-40 | Entrances, action |
| Medium | Waist up | 25-30 | Talking, reacting |
| Close | Face and shoulders | 15-20 | Feelings, decisions |
| Insert | Hand, key, eye, button | 12-18 | The detail that matters |

- Eyes on the upper third. Little space above the head, more space in the direction of the gaze.
- Camera at eye level is neutral. From below makes strong, from above makes small. 10-20 degrees are enough.
- Look past something: a shoulder, a branch, a door frame in the dark foreground gives depth at once.
- The subject stands out from the background by brightness or colour. If it does not, move the camera, not the subject.
- Everything important stays in the middle 4:3 area. Phones, tablets and black bars cut off the rest.

## 4. Camera moves
Every move has a reason: something moves, somebody notices something, we get to see more or less. Without a reason the camera stands still.

| Move | Meaning | Good values |
|---|---|---|
| Push in | It becomes important | 10-25% closer over the whole shot |
| Pull out | Alone, over, the size of things | 20-50% further |
| Orbit | Hero moment, prize | 15-30 degrees |
| Rise | Reveal behind an obstacle | A third to a full picture height |
| Slide | Life in a calm shot | A quarter of the picture width |
| Vertigo (closer while the lens widens) | Shock | Once per game at most |
| Path | Showing a place | 15-40 studs per second, one curve |

- **Between two cuts a move is already running when the shot starts and still running when it ends.** A visible start and stop belongs only to the first and last shot.
- One speed along the whole curve. A camera that brakes at every point gives away the tween.
- Give the camera a place to look, separate from the path. Turn slowly: less than one picture height per second.
- One move per shot. Never push, orbit and zoom at once.
- Mix moving and still shots. After two moves a still picture is strong.
- Slight handheld movement (0.1-0.3 degrees) for tension only.

## 5. Cuts
- **Change clearly.** Same subject in the next shot: turn at least 30 degrees or jump two sizes. Less looks like a mistake.
- **Stay on one side.** Two characters face each other: draw a line through both and keep the camera on one side. Otherwise they seem to swap places.
- **Cut in the movement.** During the turn, the step, the swing, not before or after it.
- Keep the direction: who leaves to the right enters from the left.
- The eye should not have to search: put the new point of interest about where the last one was.
- Lengths: action 0.8-2 s, reaction 1-1.5 s, normal 2-4 s, opening 3-6 s. Vary them. Shorter towards the climax, then one long shot.
- A plain cut is the standard. Dip to black means time or place changes. A white flash once per scene, on the climax. No wipes, no zoom transitions.

## 6. Staging
- Give every actor a mark and something to do. Nobody stands with hanging arms: breathing, a look, a shifted weight (`animation.md`).
- Turn the figures slightly to the camera. Pure profile and pure front view look flat.
- Eyes lead: first the eyes, then the head, then the body, 0.1-0.2 s apart.
- Different heights and distances instead of a row.
- Reaction beats action: the face of the one who sees the monster is often stronger than the monster.
- Clear away what disturbs the picture: other players, signs, floating names, damage numbers.

## 7. Light and finish
The light of the whole game: `rendering.md`.
- Three lamps are enough: a warm main light from the side, a weak filling, a cool light from behind that draws an edge around the figure. The light from behind makes the biggest difference.
- Background blur on close and medium shots, gentle. The scene has to work without it, because weak devices leave it out.
- One mood per scene. Change light and colour only for this player and set it back afterwards.
- Black bars are fine for story, not for a two-second cut-in. They need no more than 13% of the height each, less on long phones, none upright.
- Stud and pixel style keep their look: pixel games without blur, figures in 12 steps per second, camera smooth.

## 8. Text and sound
- Line on screen: characters / 15 + 0.3 seconds, at least 1.5. At most two lines of about 40 characters. One thought per line.
- Name card: big, 2-3 s, appears after the face, never over it.
- Subtitles for everything that is spoken.
- Sound carries half the scene. Lower the music under speech, let the sound of the next shot start 0.3-0.8 s before the cut, put the hit of the music exactly on the reveal, and use silence before it. How to make or find the sounds: `sound.md`.

## 9. Comfort
- Skip is always possible, visible after about 0.6 s. Holding for 0.8 s the first time prevents accidents.
- Whatever the game needs (fight starts, door opens, reward) also happens when somebody skips.
- Less motion switched on: still pictures and dips instead of camera moves, no shake, no roll.
- No more than three flashes per second, no red flashing, horizon tilted by 15 degrees at most, lens changes below 15 degrees per second.
- The player cannot be hurt, pushed or robbed during the scene.

## 10. Build it in Roblox
`scripts/cutscene.luau` takes a shot list in the words of this file and works out distance, lens, position in the picture and movement. All fields are at the top of the file.

1. Load it once in Edit mode, fill in actors and shots. Players do not exist there: set `scene.standin` to a character model on the right spot.
2. `Cutscene.check(scene)` finds jump cuts, crossed lines, blocked cameras, wrong lenses, turns that are too fast and text nobody can read.
3. For every time in `Cutscene.moments(scene)`: `Cutscene.still(scene, t)`, screenshot, **look at it as a picture**. Then `Cutscene.restore()`. Side values for two people: positive for the one on the left, negative for the one on the right keeps the camera on one side.
4. In a playtest, `Cutscene.play(scene)` on the client. `{ speed = 0.3 }` shows the cuts slowly.

```lua
-- Server: decides, protects, and never waits forever for a client
local function start(player, id, length)
	local character = player.Character
	if not character then return end
	local shield = Instance.new("ForceField")
	shield.Visible = false
	shield.Parent = character
	player:SetAttribute("InCutscene", true) -- enemies and damage check this
	event:FireClient(player, id, workspace:GetServerTimeNow())
	task.delay(length + 2, function()
		shield:Destroy()
		if player.Parent then player:SetAttribute("InCutscene", nil) end
	end)
end
```

- **Everybody together:** send the start time and let each client play with `{ from = workspace:GetServerTimeNow() - started }`. Late arrivals join in the right place.
- **Far away places:** with streaming on, call `player:RequestStreamAroundAsync(position)` on the server about 2 s before the shot, wrapped in `pcall`. Keep actors loaded with `ModelStreamingMode.Persistent`.
- **Player as an actor:** `Cutscene.double(character, where)` puts a copy on the mark that only this client sees.
- **Turning heads:** `IKControl` with type `LookAt`. Never write `Motor6D.C0`, that stops working for R15 on 18 February 2027 (`animation.md`).
- **Effects:** start them from `calls` with `Kit.burst`, `Kit.shake` and `Kit.stop`. Not `zoom`, because the scene sets the lens itself.
- Rewards and progress are decided by the server, never by the message that a scene has ended.
- Remember on the server that a scene was seen. Keep a way to watch it again.
- Roblox has no built-in cutscene editor. If the project already uses Moon Animator or another tool, stay with it and use this file for the direction. Uploaded videos are a poor replacement: they cost, are limited, and never show the player's own character.
- The buttons and text of the script are plain on purpose. Match them to the HUD (`hud.md`).

## 11. Check
1. Look at the stills in a row without sound and text. Is the story clear? Could any picture be a thumbnail?
2. Cover each shot: what is lost without it? Nothing means cut it.
3. Watch it at normal speed: does the eye know where to look after every cut?
4. Play it, then skip at the start, in the middle and just before the end. Die, reset and leave during it. Camera, controls, interface and light must be back every time.
5. Phone upright and sideways, lowest graphics, less motion switched on, a tall and a tiny avatar.

If it feels cheap, it is usually one of three: lens too wide, shots too long, camera moves without a reason.
