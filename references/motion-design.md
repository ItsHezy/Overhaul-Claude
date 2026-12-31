# Motion design

Moving layouts: interface transitions, title cards, logo stings, headlines, counters, trailers and short clips. Work like a motion designer: every movement tells the eye where to look next. Everything fading in at the same time, everything bouncing, or movement that says nothing are failures.

Characters, objects, reveals of prizes: `animation.md`. Camera scenes: `cutscenes.md`. The look of the interface: `hud.md`.

Contents: 1 Before you animate, 2 Time and curves, 3 Order, 4 Recipes, 5 Type that moves, 6 Logo stings and trailers, 7 Music, 8 Tools per engine, 9 Safety and comfort, 10 Check

## 1. Before you animate
- **What should people understand?** Where something came from, what changed, what comes next. If the answer is "nothing", leave it still.
- Design the still picture at the end first. Movement only leads into a good layout, it never replaces one.
- One idea per scene. Write it as a line: "The box opens, the coin jumps out, the number lands."
- Settle a small vocabulary for the game: one way things enter, one way they leave, one for "yes", one for "no", one for "reward". Use it everywhere.

## 2. Time and curves

| What | Time | Curve |
|---|---|---|
| Press, toggle, hover | 0.05-0.12 s | out |
| Small thing appears, tooltip | 0.15-0.2 | out, or spring `snap` |
| Panel, window | 0.25-0.35 in, 0.15-0.2 out | strong out, or spring `move` |
| Whole screen | 0.35-0.5 | in and out, or spring `calm` |
| Reward, badge | 0.3-0.45 | spring `pop` |
| Title on the screen long enough to read | at least 0.3 s per word plus 0.5 s | |

- **Enter fast and brake, leave slowly and speed up, travel across the screen with both.** Leaving takes about two thirds of the time of entering.
- Linear only for things that run evenly: loading bars, turning rays, scrolling patterns, colour.
- Bigger things and longer ways take longer, but not in proportion: twice the way, 1.3 times the time.
- **Springs instead of fixed curves** for everything the player can interrupt. A spring keeps its speed when the goal changes, a tween jumps. `scripts/motion.luau` (Roblox) and `scripts/spring.mjs` (web, and numbers for all others) have the same six:

| Name | Stiffness, damping | Goes past the goal | Still after | For |
|---|---|---|---|---|
| `snap` | 1400, 0.9 | no | 0.15 s | buttons, toggles |
| `move` | 700, 0.9 | no | 0.22 s | panels, tabs |
| `calm` | 300, 0.9 | no | 0.33 s | whole screens |
| `pop` | 800, 0.6 | 9% | 0.35 s | rewards, badges |
| `bounce` | 380, 0.5 | 16% | 0.62 s | one hero moment |
| `fade` | 1600, 1 | no | 0.21 s | colour, transparency |

- Colour and transparency never overshoot.
- Overshoot is a spice: rewards and playful games yes, settings, prices and warnings no.

## 3. Order
1. **One thing leads.** It starts alone, the others follow after 0.03-0.08 s, smallest and least important last.
2. **Lists and grids arrive in a wave** from where the player looked or tapped: 0.02-0.05 s apart, all together under 0.3 s, no matter how many.
3. **Overlap.** The next movement starts when the last one is two thirds done. One after the other feels slow, all at once feels like nothing.
4. **Parts are not glued together:** the card lands, its icon settles 0.05 s later, its badge 0.1 s later.
5. **Same direction for the same meaning.** Next comes from the right, back from the left. A window grows out of its button and returns there.
6. The way out is the reverse in short, without the wave.
7. Then **rest**. Between two big moments at least one second without movement.

## 4. Recipes

| Moment | Beats |
|---|---|
| **Open a window** | Background darkens 0.15 s. Panel from 92% and 12 px lower with `move`. Content in a wave from 0.08 s on. Close: 0.15 s, all together |
| **Buy** | Button pressed 0.05 s, price flies to the counter 0.25 s, counter runs down 0.4 s, the item jumps with `pop`, short tick |
| **Cannot afford** | Button shakes sideways 3 times in 0.25 s, 6 px, getting smaller. The price turns red. No sound of punishment |
| **Counter goes up** | Coins fly on curves with 0.03 s between them, the number runs 0.5-0.8 s and brakes strongly at the end, punches to 118% when it arrives |
| **Level up** | 0.1 s silence, flash behind the badge, badge slams from 190% to 100% in 0.12 s, ring, letters in a wave, rays turn slowly, everything gone after 1.5-2 s |
| **Progress bar** | Fills fast, a paler copy behind follows 0.2 s later, bright edge at the front. Full: it flashes once |
| **New thing in the menu** | One nudge every 4-6 s, 3 times at most, then only the dot |
| **Change of screens** | A shape in the main colour covers the picture in 0.25 s, holds 0.1 s for loading, leaves in the same direction in 0.25 s |
| **Idle on a title screen** | Slow drift of layers (2-6 px, 6-10 s), a light sweep over the logo every 5-8 s |

## 5. Type that moves
- Read first, move second. A word stands still for most of its time.
- By letter for one to three words, by word for a line, by line for a paragraph. Longer text never by letter.
- Letters 0.03-0.04 s apart, coming from 40-60% of their own height behind an invisible edge or with a little size, `pop` for playful, `move` for serious.
- Important word: bigger, other colour, hits 0.1 s later than the rest, with a shake of the picture of 2-4 px.
- Letter spacing that slowly opens by 2-4% makes a quiet title feel big.
- Typewriter only for terminals and letters, 30-40 characters per second, tap shows everything.

## 6. Logo stings and trailers
**Logo sting, 1.5-3 s:** something small arrives (dot, spark, line) 0.3 s, builds the shape with one clear trick that fits the game 0.6 s, the logo locks in with a hit, one ring or flash, name in a wave 0.3 s, a last small detail settles, holds still for at least 0.8 s. The final frame is exactly the real logo.

**Trailer or clip, 15-30 s:**

| Time | What |
|---|---|
| 0-2 s | The strongest moment of the game. No logo, no slow start |
| 2-6 s | What you do, in one picture: hand, goal, result |
| 6-20 s | Three things that surprise, each stronger than the last. Shots 1.5-3 s, getting shorter |
| last 4 s | Name, one sentence, where to play. Hold still |

- Cut in the middle of a movement, and let the next shot move in the same direction.
- Text on screen: 3-5 words, in the middle third, away from the edges where apps put their buttons.
- Vertical video (9:16): the subject fills half of the height, not a cropped wide picture.
- Everything shown must really be in the game.

## 7. Music
`one beat = 60 / BPM seconds` (120 BPM: 0.5 s, four beats: 2 s). Set times in beats, then speed and music stay together when one of them changes: `M.timeline({ { 0, open }, { 3, slam }, { 4, label } }, { bpm = 120 })`.

- Big hits on the first beat of a bar, small ones on the others, not on every beat.
- The picture may arrive one or two frames before the sound, never after it.
- Before the biggest hit half a beat of nothing.
- No music yet? `scripts/music_kit.py` writes a loop at the tempo you need (`--bpm 120`), see `sound.md`, section 9.

## 8. Tools per engine

| Engine | Take | Good to know |
|---|---|---|
| Roblox | `scripts/motion.luau`: springs, waves, counters, letters, timeline. `TweenService` for simple one-way movement | Hover and pressed states can run through styles with transitions (since July 2026), without code. `UIGradient` has more types now, several `UIStroke` per object, particles in the interface with `ParticleEmitter2D`. No Lottie or Rive: use a flipbook. Animate `UIScale`, `Position`, `Rotation`, never the size inside a layout |
| Unreal | Widget animations in UMG, CommonUI for transitions between screens | Movement through the render transform, not through padding |
| Unity | UI Toolkit transitions in USS, or the tween library the project already has | Animated and still elements on different canvases |
| Godot | `create_tween()` with `TRANS_BACK` or `TRANS_SPRING`, `set_parallel`, `tween_interval` | Pivot in the middle: `pivot_offset = size / 2` |
| Web | CSS transitions with `linear()` curves from `spring.mjs`, Web Animations, GSAP or Motion if the project has them. Rive or Lottie for drawn animation | Only `transform` and `opacity`. View transitions for changes between pages |

## 9. Safety and comfort
- **Less motion:** if the player asked for it (`GuiService.ReducedMotionEnabled`, `prefers-reduced-motion`, setting in the game), travel, bounce, zoom and shake become a short fade. `motion.luau` and `spring.mjs` do the springs by themselves.
- Never more than three flashes per second, no large flickering, no flashing red.
- Nothing moves next to text that people are reading. Loops that run longer than 5 s can be stopped or stop by themselves.
- Movement never blocks: every sequence can be skipped with a tap, and buttons work from the first frame on.

## 10. Check
1. Record at 60 frames per second and go through it frame by frame. Does the most important thing move first? Do two things end in the same frame by accident?
2. Watch at quarter speed: no jump, no element that appears for one frame in the wrong place.
3. Watch without sound, then listen without picture. Both still make sense.
4. Show it once and ask what happened. If the answer misses the point, there is too much movement.
5. Tap wildly during every transition. Nothing hangs, nothing doubles.
6. Watch it ten times in a row. What annoys you now annoys players on the second day: make it shorter.
