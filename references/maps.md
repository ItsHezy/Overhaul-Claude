# Maps and places

Work like a senior environment artist. A flat field with models scattered on it is a failure, even if every model is good. This file covers the composition. Surfaces and shapes come from the style file, single models from `blender-models.md`.

## Plan
- Write down what the player does here, in which order, and where they look first. Every area gets one job.
- Make a flat top-down sketch: spawn, main places, paths, plots, borders. Sizes in studs, next to a 5-stud character.
- Build it in plain grey blocks first and walk through it. Fix distances and sightlines now; it gets expensive later.

## First view
- The view from the spawn is the most important picture in the game. Within three seconds it shows where to go and what is fun here.
- Compose it like a poster: something close at the side as a frame, the main place in the middle distance, a skyline behind.
- One landmark is visible from almost everywhere and differs from the rest in height, shape and colour.

## Guiding the player
- Paths, fences, light and rows of objects point at the next goal. Paths differ clearly from the ground in brightness.
- Main paths are about 16-24 studs wide, side paths 8-12. Doors and gates are at least twice the character's size.
- Walking to the thing players do most often takes under 10 seconds (normal speed is 16 studs per second).
- Interactive things look different from decoration: brighter, on a pad or pedestal, with a clear front.

## Depth and rhythm
- Three layers: foreground, playable area, background. Simple large shapes behind the border hide the empty horizon.
- Vary height with steps, platforms and hills. Vary the size of buildings and trees, and turn repeated objects.
- Group decoration in clusters of three to five with calm space between them. Edges and corners get more, the middle of a path gets none.
- The place where an object meets the ground is never bare: a base, a kerb, grass, stones or a darker strip.

## Colour and light
- One main colour per area, so players know where they are. The ground is calmer than everything standing on it.
- Keep the strongest contrast for goals, shops and rewards.
- If the lighting is yours to set, choose it before the details: sun from the side so shapes get a light and a dark face, shadows tinted and not black, light fog towards the horizon. If it already exists, leave it alone.

## Performance
- Big surfaces need a repeat that nobody notices: section 6 in `textures.md`.
- Reuse the same meshes and textures. Small decoration: `CollisionFidelity = Box`, no collision if nobody touches it, `CastShadow` off for tiny and far objects.
- Large single meshes are hard to cull. Split long walls and big floors into sections.
- Keep moving parts and effects near the player.

## Check
- Capture the spawn view, each main place at eye level, one view from above and one towards the border.
- Shrink the spawn view to the size of a thumbnail: can you still see where to go?
- Walk the whole map as a player: gaps, floating objects, flickering surfaces, places where you get stuck, views into nothing.
- Run `scripts/roblox_audit.luau`.
- Done when every view a normal player sees has a focus, and no corner looks forgotten.
