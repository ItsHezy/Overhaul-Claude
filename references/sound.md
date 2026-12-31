# Sound

For effects, music and ambience in any engine. Claude cannot hear. That is why sound usually turns out badly: one beep from a sine wave, an invented asset ID, everything equally loud. The way out is to build from layers, measure every file, look at its picture, and be honest that a person has to listen at the end.

1. Working without ears · 2. Which sounds a game needs · 3. What makes a sound good · 4. Building with sound_kit.py · 5. Numbers per job · 6. Recordings and licences · 7. Mixing · 8. Timing, combos, rarity · 9. Music and ambience · 10. Roblox · 11. Other engines · 12. Before you call it done

## 1. Working without ears

1. **List the cues** from section 2 and mark which sound exists, which is built and which is searched for.
2. **Decide per cue: build or search.** Build what is abstract: clicks, coins, rewards, risers, magic, lasers, cartoon, loops of wind and rain. Search for what everybody knows from life: animals, voices, real doors, engines, crowds, weapons, orchestra.
3. **Pick one key** for the whole game. Coins, rewards and music then fit together without effort: `--key D` in both kits.
4. **Build:** `python scripts/sound_kit.py ui coins rewards --key D --out sounds`
5. **Measure:** `python scripts/sound_check.py sounds`. It prints only what is wrong and draws `sound_sheet.png`. Look at the picture once.
6. **Put it into the game** with the manager for the engine (section 10 and 11), never with loose play calls spread over scripts.
7. **Say what you do not know.** "Measured, not heard" is a normal sentence in the report. Ask the user to listen on phone speakers and name the two or three worst sounds, then fix those.

How to read the picture: time runs to the right, low tones at the bottom, high at the top, lines at 200, 1000 and 5000 Hz. A good hit is a bright vertical line at the very left (contact) that turns into a few horizontal lines or a falling curve (body) and gets darker from top to bottom (tail). One single horizontal line is a beep. An empty strip at the left is delay. A bright block that ends abruptly is cut off.

## 2. Which sounds a game needs

In this order. A game with the first eight done well sounds finished, one with sixty careless sounds does not.

| # | Cue | From the kit | Notes |
|---|---|---|---|
| 1 | Button pressed | `ui_click` | on every button, on press and not on release |
| 2 | The main action, done a thousand times | `hit`, `swing`, `pop`, `balloon_pump` ... | gets the most work and the most variations |
| 3 | Getting something | `coin`, `pickup`, `gem` | climbs in pitch when it happens in a row |
| 4 | Success | `reward`, `quest_done`, `star` | |
| 5 | Not possible | `ui_deny` | soft and low, it must not punish |
| 6 | Buying | `purchase` | clearly more than a click |
| 7 | Big moment | `level_up`, `unlock`, `pull_rare` to `pull_legendary` | music steps back |
| 8 | Steps, jumping, landing | `step_grass` ..., `jump`, `land` | quiet |
| 9 | Ambience of the place | `wind`, `forest`, `night`, `sea`, `cave` | two or three layers |
| 10 | Music | `music_kit.py` or licensed | quieter than you think |
| 11 | Windows open and close | `ui_open`, `ui_close`, `ui_toggle` | |
| 12 | Hover, typing, counting numbers | `ui_hover`, `ui_type`, `ui_count` | barely there, never on phones |

Everything with a visual effect gets a sound, and everything important with a sound gets something visible: many people play on mute.

## 3. What makes a sound good

Every sound in nature has parts that follow each other. Leave one out and it is a beep.

| Part | Length | What it does | Block |
|---|---|---|---|
| Contact | 0-10 ms | makes it feel immediate | `click` |
| Body | 20-300 ms | says what it is made of and how big it is | `ring`, `chime`, `band(noise)`, `voice` |
| Weight | 50-400 ms | force | `thump`, `drop` |
| Extra | anywhere | says it is special | `sparkle`, `grains`, `whoosh` |
| Tail | 100 ms - 3 s | puts it into a room | `room` |

| Sounds cheap because | Instead |
|---|---|
| one bare sine or square wave | contact, body and tail. A pitch that falls a little sounds struck, a steady one sounds like a device |
| it fades out evenly | things die away exponentially: fast at first, then slowly. High tones die first |
| the first sample is loud, or it is cut off | 1 ms fade in, 10-30 ms fade out, otherwise it clicks |
| 20-100 ms of silence at the start | cut it off. Files from the internet almost always have it |
| the same file every time | 3-6 variations, pitch ±0.5 semitones, volume ±1 dB, never the same one twice in a row. Notes keep their pitch |
| naive saw and square waves | `tone()`, it has no mirror tones. In other synths: band-limited waves or 4x oversampling |
| it hisses or hurts | the ear is most sensitive at 2-5 kHz. `bell_eq(x, 3200, -4)`, noise low-passed at 8-12 kHz |
| the bass is missing on phones | small speakers start at about 400 Hz. Distortion gives overtones, `thump()` adds a knock at 300-700 Hz |
| dry and glued to the ear | 5-15% room, the same room for everything that happens in one place |
| everything is equally loud | targets in section 5, applied by the kit |
| too many at once | cooldown and at most 4 voices per sound, section 7 |

What the measured difference looks like: about 280 professional interface and impact sounds (Kenney, CC0) almost all reach full level within 1 ms. Clicks have died away after 5-50 ms and lie at 1.5-6 kHz. Recorded steps are darker than one expects, 120-350 Hz. Even professional punches lose 7-11 dB on a phone speaker and wooden steps 20 dB, which is why the kit moves part of the weight upwards.

**Meaning is direction.** Rising is yes, open, more. Falling is no, closed, lost. Confirm is two rising notes a fourth or fifth apart, deny two falling low ones. High and short is light and small, low and long is heavy and big. Bright and wooden is friendly, dark and metallic is dangerous.

**Style.** Stud and cartoon worlds: plastic, marimba, pops, short, dry, cheerful. 3D pixel style: soft square and triangle waves with a clean attack, few overtones, small room. Smooth stylized: wood, glass, bells and air, a little more room. Realistic: recordings, synthesis only for bass and extra layers. Keep one family per game: a wooden click next to a science fiction beep is what sounds like a collection from the internet.

## 4. Building with sound_kit.py

`--list` shows all 79 sounds in eleven packs: ui, coins, rewards, fight, break, moves, world, magic, creatures, cartoon, ambience. `--n 6` makes more variations, `--seed 4` other versions of everything. WAV for editing, OGG for the game, and `sounds.json` tells the managers and the checker what is what.

For everything else write a recipe in its own file and run it with `python scripts/sound_kit.py my_sounds.py --out sounds`:

```python
from sound_kit import *

@sound("soda_shake", "world", n=5)           # name, job from section 5, variations
def soda_shake(s):
    slosh = grains(s, 0.22, 14, lambda k: (bubble(s, s.between(300, 1100), s.between(0.03, 0.07)), s.between(0.2, 0.8)))
    can = ring(s, 640 * s.wobble(1), "metal", 0.12)
    return room(layers(                       # start in seconds, volume, sound
        (0.00, 0.6, click(s, 3, 1200, 6000)),
        (0.00, 0.4, can),
        (0.02, 1.0, slosh),
        (0.01, 0.8, whoosh(s, 0.2, 400, 1600, 500))), 0.25, 0.06)
```

- `s.note(step, octave)` gives notes of the game's key, `s.wobble(semitones)` chance for things without a key, `s.i` the number of the variation.
- `ring(s, freq, material, seconds)`: wood, marimba, stone, plastic, glass, coin, metal, bell. Small things ring high: a coin 1500-2500 Hz, a crate 200-400, a gate 80-150.
- `sweep(x, glide(a, b, seconds), q, kind)` moves a filter, that is what brings noise to life: fire, lasers, whooshes.
- `voice(s, pitch, "ao", size)` for pets and monsters: size 0.6 is a kitten, 1.3 a troll. Two short syllables with rising pitch sound happy.
- Finishing happens by itself: trims, fades, sets loudness, holds the peaks and takes bass away until the sound survives a phone.

If a sound is flat, change layers before numbers: swap the material, add a second hit 40-70 ms later, let the pitch fall faster, double the contact. If you have one sound the user likes, compare: `python scripts/sound_check.py mine.wav --ref liked.ogg` says what is longer, brighter or slower.

## 5. Numbers per job

What the kit aims at and the checker accepts. Loudness is LUFS of the loudest 0.4 s, for loops the average. Starting points from measuring, not a standard; move a whole group together, never one sound alone.

| Job | Loudness | Peak | Length | For |
|---|---|---|---|---|
| `hover` | -30 | -8 dB | under 0.3 s | hover, typing, counters |
| `step` | -27 | -6 | under 0.6 s | steps, landing |
| `ui` | -22 | -3 | under 0.6 s | clicks, confirm, windows |
| `whoosh` | -22 | -2 | under 1.5 s | swings, dashes, jumps |
| `coin` | -20 | -2 | under 1.2 s | coins, gems, pickups |
| `world` | -20 | -2 | under 4 s | doors, breaking, water |
| `voice` | -19 | -2 | under 4 s | creatures |
| `riser` | -17 | -1 | under 6 s | build-up |
| `hit` | -16 | -1 | under 2.5 s | punches, shots, clashes |
| `reward` | -15 | -1 | under 6 s | level up, quest, purchase |
| `sting` | -13 | -1 | under 7 s | rare pulls, victory |
| `boom` | -12 | -1 | under 6 s | explosions |
| `bed` | -30 | -6 | 20-60 s | ambience |
| `machine` | -26 | -4 | 4 s and more | engines, humming |
| `music` | -23 | -2 | on the bar | music |

Everything together should come out at about -18 LUFS on phones and -24 on a TV, with peaks under -1 dB.

`sound_check.py` also takes files from anywhere: `--job coin` if the name says nothing, `--table` for all numbers, `--fix` writes copies that are trimmed, faded and at the right loudness. Do that with every file from a library.

## 6. Recordings and licences

| Source | Terms |
|---|---|
| Roblox Creator Store, category Audio | more than 100,000 professional effects and tracks, free inside Roblox, only there |
| Kenney.nl | CC0, use as you like, great for interfaces and impacts |
| Freesound.org | per file: CC0 is free, CC BY needs the name in the credits, CC BY-NC is not for games that earn money |
| Sonniss GameAudioGDC | royalty-free for games, huge, realistic |
| BBC Sound Effects | not for commercial use, leave it |
| Generators such as ElevenLabs or Stable Audio | read the terms of the plan first, free plans often exclude commercial use |

Never use sounds from other games, films or YouTube rips. Write down source and licence in a `CREDITS.md` as soon as a file comes in.

Search with three words: thing, material, action, such as "wood crate break" and not "cool sound". Prefer short, dry files, room can be added. Best results come from combining: a recorded crack for reality, the kit's `thump` for weight, `sparkle` for value.

## 7. Mixing

Sort everything into buses: UI, Player, World, Ambience, Voice, Music, all into one master with a limiter at -1 dB. Each bus gets a slider in the settings, at least music and effects. Square the slider value, otherwise nothing happens in the upper half and everything at the bottom.

- **One thing leads.** On a big moment the music steps back 6-10 dB within 50 ms and returns over 0.6 s. For ordinary hits 2-3 dB or nothing.
- **At most 4 voices per sound** and about 24-32 altogether on phones. The oldest makes room.
- **Cooldown** of 30-60 ms for the same sound. Ten coins in one frame are one louder coin, not ten.
- **Distance:** full volume up to 5-10 m, silent at 60-150 studs or 20-50 m. Never across the whole map.
- **Yourself first:** the player's own hits and steps 3-6 dB louder than those of others.
- **Space in the spectrum:** music that is busy at 1-4 kHz hides clicks and voices. Choose softer music before making effects louder.
- **Fatigue:** what plays more than once per second must be quiet, short and dull. What plays once an hour may be loud and long.

## 8. Timing, combos, rarity

Sound sits on the frame of contact, not on the start of the animation. If one has to be off, late by up to 40 ms goes unnoticed, early does not. A whoosh starts 50-100 ms before the hit. Fire sounds from animation events, not from a guessed wait. In a cutscene the sound of the next shot begins before the cut, see `cutscenes.md`, section 8.

**Combos:** each coin in a row goes one step up the pentatonic scale: 0, 2, 4, 7, 9, 12, 14, 16 semitones, then stays there. After 1.2 s without a coin it starts again. The managers do this with `combo()`.

**Rarity** is heard before it is seen. What grows from common to legendary: the build-up (0, 0.45, 0.95, 1.7 s), the silence before the hit (0 to 0.26 s, this makes it big), the number of notes (2 to 5), the length of the tail and the bass. Only the highest level gets a second wave that answers half a second later. Match the moment to the animation from `animation.md`: riser with the shaking, silence with the stop, hit with the flash.

```
python scripts/sound_kit.py pull_common pull_rare pull_epic pull_legendary --key D --out sounds
```

## 9. Music and ambience

`python scripts/music_kit.py cozy tycoon --key D --out sounds` writes loops of 8, 16 or 32 bars that end exactly on the bar, with the tails wrapped around, plus separate tracks for drums, bass, chords and melody. Moods: cozy, tycoon, menu, adventure, action, boss, mystery, night. It follows rules (chords of one key, close voicings, AABA melody, chord notes on strong beats). It is decent background, not a theme people hum. For the main theme take a licensed track or a composer and say so.

- Tempo: calm 66-90, building and collecting 95-115, adventure 110-125, action 130-155.
- **Layer instead of switching:** start all tracks together, keep drums and melody silent, bring them in when something happens. Changes sound planned, because they are in time.
- Give the ear a break: 2-3 minutes of music, then 30-60 s of only ambience.
- Loops are WAV or OGG. MP3 adds silence at the ends, so the loop stutters.
- Files that were not built as a loop: `close_loop(x)` from the kit.

Ambience is a quiet bed plus single events: wind or room as a loop, a bird, a creak or a distant machine every 3-15 s at random from random directions. Change it with the place: 3-8 s of cross-fade between forest and cave. In caves and halls the effects get more room too.

## 10. Roblox

As of December 2026. Nothing can be synthesized at runtime, sounds are assets with an ID.

**Never invent an ID.** Real ones come from three places:

1. **Studio MCP, search:** `search_asset` with `assetType = "Audio"`, a short query and `audioMinDuration` / `audioMaxDuration` in seconds. Take three to five candidates per cue, put them into `IDS` at the top of `scripts/sound_audit.luau` and run it: it measures loudness, length and silence at the start with `AudioPlayer:GetWaveformAsync`, so you can choose without hearing.
2. **Studio MCP, upload of your own files:** `open_cloud_invoke` with `POST /assets/v1/assets`, `assetType` "Audio", display name, description and creator (`userId`, or `groupId` if a group owns the game), the file as `fileContent`. Then ask `GET /assets/v1/operations/{id}` until it is done. The folder has to be shared under Assistant Settings, MCP Permissions, Local file access. Uploading publishes something under the user's account: ask first and name the files.
3. **By hand:** the user uploads the OGG files in the Asset Manager and sends the IDs.

Files: mp3, ogg, wav or flac, under 20 MB, under 7 minutes, at most 48 kHz. 2000 uploads in 30 days with ID verification, 100 without. Every upload is moderated and private at first, so give the game permission, or it stays silent for everyone but you.

**Playing:** `scripts/sound.luau` is a ready manager on the Audio API. Its header shows the use. In short:

```lua
local Sound = require(ReplicatedStorage.Sound).new({ sounds = {
	ui_click = { ids = { 1, 2, 3 }, bus = "UI" },            -- the real IDs
	coin = { ids = { 4, 5, 6 }, bus = "UI", tuned = true },
	hit = { ids = { 7, 8, 9 }, bus = "World", range = 90 },
} })
Sound:buttons(player.PlayerGui)
coinEvent.OnClientEvent:Connect(function() Sound:combo("coin") end)
print(Sound:check()) -- names every ID that does not load
```

- The server decides, the client plays: a RemoteEvent with name and position. A sound started on the server arrives late.
- `Sound`, `SoundGroup` and `SoundEffect` still work but are discouraged. New: `AudioPlayer` → `Wire` → `AudioDeviceOutput` for flat sound, `AudioPlayer` → `Wire` → `AudioEmitter` in a part for sound in the world, which an `AudioListener` hears. The property is `Asset`, `AssetId` is deprecated, and so is `Sound.Pitch` (now `PlaybackSpeed`).
- Without a listener, emitters are silent. The manager brings its own, otherwise set `SoundService.DefaultListenerLocation`.
- Default range is 10,000 studs. Always set it.
- Same tempo for several players: `AudioPlayer:Play(SoundService:GetMixerTime() + 0.1)`.
- Own steps: an empty LocalScript named `RbxCharacterSounds` in StarterPlayerScripts replaces the built-in ones, then `Sound:footsteps(character)`.
- Walls that muffle and rooms that echo: `SoundService.AcousticSimulationEnabled`, only for emitters. Test on a weak phone before keeping it.
- Existing place: run `scripts/sound_audit.luau` in Studio first. It finds dead IDs, late starts, Volume above 2, missing groups and sounds that are far off the rest.

## 11. Other engines

| Engine | Use |
|---|---|
| Web, three.js | `scripts/sound.mjs`, reads `sounds.json`. One AudioContext, sound only after the first tap, `sound.listen(camera)` every frame |
| Godot 4.4 and later | `scripts/sound.gd` as autoload. By hand: AudioStreamRandomizer for variations, AudioStreamSynchronized for tracks, `max_polyphony`, buses |
| Unity | Audio Random Container for variations, AudioMixer with groups and snapshots, `PlayOneShot` for overlapping sounds, spatial blend 1 and max distance 30-50 in the world. Short sounds Decompress On Load, music Streaming |
| Unreal | MetaSounds with Random nodes, Sound Attenuation, Sound Concurrency (4, stop oldest), Submixes and Sound Classes, Quartz for sound on the beat |

Import WAV into Unity and Unreal, they compress by themselves. Import OGG into Godot and the web. In Godot set Loop on import or let `sound.gd` do it.

## 12. Before you call it done

- `sound_check.py` reports nothing, or you can say why a point is meant that way.
- Sheet looked at: every hit starts at the left edge, no single lines, no hard end.
- Every ID loads (`Sound:check()`), nothing invented.
- The most frequent sound has at least three variations and does not annoy in a loop of twenty.
- Big moments duck the music, rare is longer and deeper than common.
- Sliders for music and effects work, the game makes sense on mute.
- Licences written down.
- The user knows which sounds were only measured, and has been asked to listen on phone speakers.
