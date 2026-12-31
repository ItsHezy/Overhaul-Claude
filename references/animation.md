# Animation

Work like a senior game animator. Limbs that rotate at an even speed, a body that stands still while one arm moves, sliding feet and tweens without weight are failures, even if everything "plays".

Effects that go with a movement: `vfx.md`. Motion in menus: section 5 in `hud.md`.

Contents: 1 Choose the technique, 2 What makes movement look good, 3 Timing table, 4 Build character clips, 5 Walk, run, idle, 6 Attacks and hits, 7 Reveals and rare pulls, 8 Pets and creatures, 9 Objects, 10 Camera, 11 Into Roblox, 12 Check

## 1. Choose the technique

| Movement | Use |
|---|---|
| Player or humanoid NPC | Animation clip on the `Animator`: build it with `scripts/animation_tools.luau`, or by hand in the Animation Editor |
| Look at a target, hand on a handle, feet on stairs | `IKControl` on top of the clip |
| Many clips that blend (speed, direction, states) | Animation Graph, driven with `track:SetParameter()` |
| Pet, creature with own joints | Clip on an `AnimationController` rig, or a few lines of code for simple floating pets |
| Soft creature, cloth, long tail | Skinned mesh with bones, animated in Blender |
| Door, lid, coin, button, pickup | `TweenService` or a spring in code |
| Big moment with camera | A timeline in code that starts clips, effects, camera and sound (`scripts/vfx_kit.luau`) |

Studio's own animation generator is good for dances, emotes and complicated body movement, weak for hits, loops and exact timing. It may upload every attempt as a permanent asset, so ask first. Check its result like your own work: `A.check(A.fromSequence(sequence))`.

## 2. What makes movement look good
1. **Strong poses first.** Three to five key poses tell the whole story. Each one reads as a black silhouette, has a clear line through the body, and is not symmetrical.
2. **Wind-up, action, follow-through.** Every action starts with a small move in the opposite direction and ends by overshooting and settling.
3. **Contrast in speed.** Slow, very fast, hold. The fast part takes 2-5 frames. Hold strong poses for 0.05-0.15 s so the eye can read them.
4. **The hips lead.** Force starts in the feet and hips, then chest, shoulder, elbow, hand. Each follows 0.02-0.05 s after the one before. Head and loose parts arrive last.
5. **Weight.** The body sinks before it jumps, lands with bent knees and comes up slowly. The hips are always above or between the standing feet.
6. **Arcs.** Hands, feet and head travel on curves, never in straight lines.
7. **Offset the sides.** Left and right never do the same thing at the same time, except on purpose.
8. **Exaggerate.** Roblox characters are blocky and small on the screen. Poses need about one and a half times what looks right up close.
9. **Nothing is ever completely still.** A held pose keeps breathing and drifting slightly.
10. **Movement that passes a pose does not stop there.** Easing in and out at every key is what makes generated animation look robotic.

## 3. Timing table (seconds)

| Movement | Wind-up | Fast part | Recovery | Notes |
|---|---|---|---|---|
| Light player attack | 0.08-0.14 | 0.05-0.08 | 0.2-0.35 | Something must move in the first frame, or it feels like lag |
| Heavy player attack | 0.25-0.45 | 0.08-0.12 | 0.4-0.6 | Hold the raised pose for a moment |
| Enemy attack | 0.5-1.0 | 0.06-0.12 | 0.5-0.9 | The wind-up is the player's chance to react |
| Being hit | none | 0.05-0.07 | 0.3-0.5 | First frame is already the extreme |
| Jump | 0.06-0.1 | - | land 0.15-0.3 | Stretch on the way up, tuck at the top |
| Idle loop | - | - | 2.5-4 | Extra gesture every 8-15 s |
| Small pickup, button | 0-0.05 | 0.08-0.12 | 0.15-0.25 | One overshoot of 10-20% |
| Door, chest lid | 0.1-0.2 | 0.15-0.25 | 0.2-0.4 | The lid bounces once |

## 4. Build character clips
`scripts/animation_tools.luau` turns poses in plain words into a finished clip for R15 and R6. Load it once per Studio session, then send only short calls. All pose names and signs are at the top of the file.

```lua
local A = shared.OverhaulAnim
local clip = { name = "Wave", length = 1.2, only = "upper", poses = {
	{ t = 0,    RArm = { swing = 5, out = 8, bend = 20 }, LArm = { swing = 5, out = 8, bend = 20 }, chest = {}, head = {} },
	{ t = 0.25, ease = "out", RArm = { swing = 150, out = 30, bend = 55, wrist = 15 }, LArm = { swing = -6, out = 14, bend = 32 },
		chest = { tilt = -5 }, head = { tilt = 8 } },
	{ t = 0.5,  RArm = { swing = 150, out = 55, bend = 25, wrist = -20 } },
	{ t = 0.75, RArm = { swing = 150, out = 30, bend = 55, wrist = 15 } },
	{ t = 1.2,  ease = "inout", RArm = { swing = 5, out = 8, bend = 20 }, LArm = { swing = 5, out = 8, bend = 20 }, chest = {}, head = {} },
} }
return A.check(clip) .. "\n" .. A.preview(clip)
```

1. Write the key poses with their times. Start from the nearest preset (`idle`, `punch`, `slash`, `hit`, `cheer`, `present`) or from `A.gait`, and change it. Never ship a preset unchanged.
2. Feet that touch the ground get `RFoot`/`LFoot` positions instead of leg angles. The knees and the height of the body follow by themselves. A foot that moves to a new place is lifted on the way.
3. `A.preview(clip)` puts a film strip into the sky, from the front and from the side. Take the screenshot, then **look at every figure**: Is the pose clear? Where is the weight? Do the white dots of the hands form curves? Remove it with `A.clear()`.
4. `A.check(clip)` finds sliding feet, feet in the floor, missing wind-up, even speed, joints that never move, a hit mark at the wrong time and jumps in a loop.
5. Fix, preview again, then `A.build(clip)`. Keep the pose table: later changes go into the table, not into the finished keys.

Marks such as `Hit`, `StepLeft` or `Land` become animation events. Effects, sound and damage hang on these, never on a guessed delay.

## 5. Walk, run, idle
`A.gait{ speed = 16, kind = "run" }` builds a cycle in which the feet move exactly as fast as the ground. Give it the real speed of the character. Change the character with the options, not with random poses:

| Character | Options |
|---|---|
| Heavy, big | `bounce = 2.5, sway = 2.5, stride = 0.9, lean = 8, arms = 1.4` |
| Sneaking | `kind = "walk", crouch = 0.35, lean = 22, arms = 0.5` |
| Cheerful | `bounce = 1.8, lift = 1.6, arms = 1.5, lean = 0` |
| Tired | `kind = "walk", stride = 0.7, lift = 0.6, arms = 0.4, lean = 16` |
| Ninja sprint | `lean = 32, arms = 0`, then hold both arms back with an `only = "upper"` clip |

- When the speed changes in the game, scale the playback: `track:AdjustSpeed(realSpeed / clipSpeed)`. Between about 0.7 and 1.4 this looks fine. Outside that, switch to another clip.
- Contact, down, passing, up: the body is lowest just after the foot lands and highest when the legs pass each other. In a run both feet leave the ground.
- Hips and chest turn against each other, arms swing opposite to the legs, the head stays calm and looks ahead.
- Idle: weight on one leg, breathing in the chest, arms follow late. Barely noticeable, but never frozen. Personality comes from the pose.

## 6. Attacks and hits
A hit feels strong because of the reaction, not because of the swing.

1. **Wind-up:** hips and chest turn away, the weapon goes back, the eyes stay on the target.
2. **Strike:** hips first, the arm last. Step or lean into it. The fastest moment lies just before the contact.
3. **Contact (mark `Hit`):** freeze attacker and victim for 0.04-0.06 s on light hits and 0.08-0.14 s on heavy ones (`Kit.stop`). In the same frame: flash, impact effect, sound, short shake, the victim's reaction.
4. **Follow-through:** the arm swings past the target and pulls the body along.
5. **Recovery:** back to guard. Let the next input or movement cancel it early, or combat feels sticky.

- The victim snaps into the extreme pose, away from the force, head last. Add 1-3 studs of knockback, strongest in the first moment.
- Combos alternate sides and height. The last hit is slower, bigger and has the longest freeze.
- A miss gets no freeze and no impact effect, only the swing.
- The slash effect starts when the weapon starts to move fast, not at the contact, and follows the path of the blade.
- Attacks for moving characters: `only = "upper"`, priority `Action`, so the legs keep running.

## 7. Reveals and rare pulls
For eggs, crates, wheels, catches and upgrades. The result is decided on the server first. The animation only tells it.

| Beat | What happens | Common | Rare | Epic | Legendary |
|---|---|---|---|---|---|
| Focus | World dims, camera frames the object, other UI leaves | 0.1 | 0.2 | 0.3 | 0.4 |
| Build-up | Shakes, each harder than the last. Light leaks out and climbs through the rarity colours | 0.4 | 0.8 | 1.3 | 2.0 |
| Silence | Everything stops, sound cuts, light pulls into one point | - | 0.1 | 0.2 | 0.35 |
| Burst | Flash covers the swap for 2-4 frames, ring, rays, camera kick | 0.2 | 0.3 | 0.4 | 0.5 |
| Hero | The prize pops up too big (115%), settles, turns slowly, light from behind | 0.5 | 0.8 | 1.2 | 1.8 |
| Label | Name slams in, then rarity, then numbers, 0.1-0.15 apart | 0.3 | 0.3 | 0.4 | 0.6 |

- **Contrast sells rarity.** Common is short and quiet, so legendary can be loud. Do not add only more particles: change the length, the silence, the light, the camera and the sound (`sound.md`, section 8, has one for each level).
- The colour tells the rarity a moment before the shape does. This is the most exciting second, so give it time.
- The silence before the burst does more than any extra effect.
- The prize is the hero: nothing covers it after the first 0.3 s, background dark and calm, one light from behind in the rarity colour.
- Tap to skip, always. A second tap goes straight to the result. Opening ten at once shows a fast row and stops only for the rare ones.
- Rare pulls may be seen by others: a beam or a short sound near the player, at most 2 s.
- The character joins in: `present` to hold the prize up, `cheer` for a win, matched to the burst.
- No fake near misses, and never show a higher rarity than the player gets. If Robux are involved, directly or through a bought currency, Roblox requires the odds before the purchase and a `PolicyService` check. Tell the user if either is missing.

## 8. Pets and creatures
- One movement idea per creature: hopper, waddler, floater, slitherer, flapper. It fits the body shape.
- **Hop:** squash 0.08 s, stretch in the air, squash on landing, short rest. Sideways growth balances the height, so the volume stays the same. Ears and tail follow 0.05-0.1 s late.
- **Float:** two slow waves with different lengths (for example 1.7 s and 2.9 s) for height and tilt, so it never looks like a loop.
- **Four legs:** diagonal pairs when trotting, front and back pairs when galloping, the spine bends along.
- Pets follow with a delay and a small spring, turn before they move, and look at the player when they stop. In a group, give each a different start time.
- **Growing up:** the stages are separate finished models, never one model that a script makes bigger, because its texture would get coarse or blurry (`pixel-3d-style.md`, `textures.md` section 2). Shake 0.3 s, swell to 110-115%, flash or poof over the swap, the next stage pops out at 110% and settles. Bigger stages move slower and heavier: step time grows with the square root of the size, so 4 times as tall means twice as slow.
- Custom rigs: `joints = { Tail = { 0, 25, 0 } }` in the pose table. With bones, animate in Blender (section 11).

## 9. Objects

| Object | Movement |
|---|---|
| Pickup, coin | Slow even spin plus gentle bobbing. When collected: up, faster spin, shrink into the player within 0.25 s |
| Button in the world | Down 0.06 s, up with overshoot 0.2 s |
| Door, gate | Slow start, fast middle, one small bounce at the end, dust and sound at the stop |
| Chest | Two short rattles, lid flies open in 0.15 s, bounces once, the box hops slightly |
| Spawn | Grows from 0 to 110% in 0.15 s, back to 100% in 0.12 s, dust at the bottom |
| Disappear | Swells to 108%, then shrinks to 0 in 0.12 s, small puff |
| Machine | Parts with different rhythms, one clear working stroke, steam or light at the peak |

- Use `Quint` or `Back` out for things that arrive, `Quad` in for things that leave. `Linear` only for endless spinning. `Elastic` rarely.
- Tween on the client. The server only changes the state.

## 10. Camera
- Shake: 0.1-0.2 for steps of heavy things, 0.3-0.5 for hits, 0.8-1.2 for explosions. It starts at full strength and is gone in 0.2-0.4 s. Weaker with distance.
- Push in by 4-8 degrees of field of view during a build-up, kick out by 6-10 at the burst, back within 0.3 s.
- Scenes with several shots: `cutscenes.md`. Never take the camera away during a fight, apart from a short cut-in for the attacker.
- Respect `GuiService.ReducedMotionEnabled`: no shake, no zoom, shorter reveals. The kit does this already.

## 11. Into Roblox
- **Joints are changing.** From 18 February 2027 every R15 avatar uses `AnimationConstraint` instead of `Motor6D`. Clips keep working. Code must not search for `Motor6D`, write `C0`/`C1` or move rig attachments. Find joints by class, put offsets into `Transform` before the simulation step, and use `IKControl` for looking and aiming. R6 and own rigs are not affected.
- Load each clip once with `Animator:LoadAnimation()` and keep the track. Priorities: `Idle`, `Movement`, `Action` to `Action4`; the higher one wins on the joints it uses.
- Fade in 0.05 s for attacks and hits, 0.1-0.2 s for everything else. Fading an attack in slowly eats its wind-up.
- The player's own client plays its clips and Roblox shows them to the others. NPC clips are played by the server. Effects run on every client.
- `Kit.on(track, { Hit = function() ... end })` connects marks. Damage is still checked on the server.
- A sequence must be uploaded once to work in the live game, under the same owner as the game. Uploads are permanent: ask the user first, or let them publish it from the Animation Editor. For testing in Studio, `KeyframeSequenceProvider:RegisterKeyframeSequence()` gives a temporary ID.
- From Blender: 30 fps, one action per clip, first and last frame of a loop identical, only bones that move the mesh, scale applied, no movement of the root unless wanted, Bake Animation on. Then `A.fromSequence` and check it like the others.

**Style:** stud games look best with snappy, toy-like movement: short moves, clear holds, no soft swaying. In pixel style, `stepped = true, fps = 12` gives the hand-drawn rhythm for characters and objects, while walking through the world stays smooth.

## 12. Check
1. `A.check` is clean or every finding has a reason.
2. Look at the film strip, then watch it in a playtest: at normal speed from the player camera, at 20% speed, and in a loop for 20 seconds.
3. Ask: Can you tell what it is with the sound off and the character in black? Does it feel heavy or light as intended? Does the player feel a delay? Do effects and sound sit exactly on the marks?
4. Test on a tall, a short and a wide avatar, and while running, jumping and turning.

If it still feels weak, do not add keys. Make the poses more extreme, the fast part shorter and the hold longer.
