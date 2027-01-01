# Realistic pictures of objects in Blender

For "make a realistic X": a tool, radio, vehicle, prop, product. The result is a still picture that passes as a photo. For models that go into a game, the look is in `blender-models.md` and `hard-surface.md`, and section 8 here says what has to be baked.

How to work in Blender at all: `blender-workflow.md`. Edges, cuts, small parts: `hard-surface.md`.

Contents: 1 What gives it away, 2 Order, 3 The real thing first, 4 Materials, 5 Wear, 6 Floor, 7 Light and camera, 8 Into a game, 9 Time, 10 Check

## 1. What gives it away
By weight. The first five decide, and none of them is about more detail.

1. Parts that are missing, float, sit in the wrong place or have the wrong proportion.
2. **Wear on every edge.** Real objects are worn in a few places and whole everywhere else.
3. Noise that looks like noise: blotchy steel, a floor of stretched stripes.
4. Black without shape, white without detail.
5. Flat light from the front, or tinted shadows nobody wanted.
6. No contact with the floor.
7. Razor-sharp edges, the same gloss everywhere.
8. Wide lens, or so much blur that it looks like a toy.

## 2. Order
```python
import sys; sys.path.insert(0, "<skill>/scripts")
from render_kit import *
studio()                                        # Cycles, AgX, neutral surroundings
planks((2.4, 1.8))                              # or concrete((2.4, 1.8))
put(body, steel("blued"));  put([grip, knob], wood("walnut"))
wear(body, [((0.12, -0.03, 0.0), 0.03), ((-0.02, -0.03, 0.05), 0.035)])     # point on the object, radius
props = [body, grip, knob]
drop(props);  contacts(props)                   # on the floor, nothing floats
camera(props, "hero");  lights("dark_metal");  expose()
shot("preview.png");  check("preview.png")      # seconds. Repair, repeat
shot("edge.png", crop=(0.1, 0.1, 0.35, 0.35), final=True)                   # details at full size
shot("final.png", final=True)
```
Model in metres and in real size, apply scale. Bevels, grain and wear are given in millimetres and only fit then.

Finishes: `steel()` knows `blued`, `black`, `phosphate`, `painted`, `bare`, `stainless`, `cast`, `brass`, `copper`. `wood()` knows `oak`, `walnut`, `rosewood`, `pine`, `old`. `plain()` makes the rest. Lights: `hero`, `dark_metal`, `top`, `window`.

## 3. The real thing first
Every object that exists has a right and a wrong. This step is not optional: people know what it looks like, even if they cannot say what is off.

1. **Get a picture:** from the user, or a free one (Wikimedia Commons, museum collections, check the licence). A straight side view with a known length is worth more than ten pretty ones. A maker's photo is for looking only.
2. **Parts list.** Every part that can be seen, what it is connected to, how thick it is. Ten to twenty lines. Tick them off later.
3. **Table of shares.** Whole length = 1. For each big part: start, end, height. Tolerance 3%.
4. Rough bodies, then outline against the reference (`K.compare`, `blender-workflow.md`, section 8). No detail before the outline fits.
5. `contacts()`: every part touches its neighbour. A gap of 0.5 to 20 mm is always a mistake, an overlap can be right.

**No picture to be had?** Say so. Build a plausible general version from known dimensions, and name the parts you are unsure about instead of inventing them with confidence.

## 4. Materials
Colour in linear values. Metal shows its colour only in what it reflects.

| | Colour | Metal | Roughness | |
|---|---|---|---|---|
| Blued steel | 0.05, 0.055, 0.065 | 1 | 0.28-0.38 | thin film of oil: coat 0.3 |
| Phosphate finish | 0.04, 0.045, 0.04 | 0 | 0.55-0.75 | fine grain, no shine |
| Bare steel | 0.53, 0.51, 0.49 | 1 | 0.15-0.3 | stretched highlight along the way it was rubbed bare |
| Brass | 0.91, 0.78, 0.42 | 1 | 0.2-0.4 | darker and rougher in corners |
| Black plastic | 0.035 | 0 | 0.45-0.6 | shinier where hands were |
| Rubber | 0.023 | 0 | 0.7-0.9 | |
| Oiled walnut | 0.10, 0.045, 0.021 | 0 | 0.35-0.5 | grain along each part, rings at the ends |
| Leather | 0.06-0.15 brown | 0 | 0.45-0.65 | |

- **Nothing is darker than 0.02.** Black at 0 has no reflection and becomes a hole.
- **Vary the polish, not the colour.** Metal: roughness plus or minus 0.04 in patches of 5-15 cm, colour at most 3%. Everything stronger looks computed.
- Milled parts have crisp narrow bevels (0.3-0.5 mm), cast ones round edges (1-2 mm) and a slightly coarse skin, sheet metal shows its thickness. Two parts made in different ways must look different.
- Wood grain follows the length of each part. Two parts from one piece of texture running through both look like a sticker.

## 5. Wear
Write the story before the mask. For each place one sentence: who touched it, what did it hit?

| Place | Looks like |
|---|---|
| Hand | smoother and shinier, not chipped |
| Corner that hits the table | small chips down to the metal |
| Part that slides | fine polish in the direction of the slide |
| Around screws | rings and slips of the screwdriver |
| Corners inside | dust, old oil, rougher |

- **3-6 places, everything else whole.** Bare metal on about 0.3-2% of the visible object. A good used tool looks cared for.
- Place times edge times large noise, cut hard: this gives chips. Edge alone gives a white outline around everything.
- Around a chip the finish gets lighter and smoother first, then it breaks.
- Scratches go into the roughness, not into the colour.
- **Wood wears softly.** Where hands are, the varnish gets thinner over centimetres and frays along the grain. Light patches with a hard border look glued on. `wear()` on `wood()` does this.
- Edges catch light by their shape already. A painted light line on top of that is the mistake everybody makes.

`wear(object, zones, amount=...)` does this. Points are in the space of the object, so they follow it.

## 6. Floor
The floor covers half of the picture. A single plane with a stretched pattern ruins the best model.

- **Boards are bodies:** 11-15 cm wide, 0.9-2.2 m long, gaps of 2-4 mm, each with its own height, turn, tone and piece of grain. `planks()`.
- **Concrete:** cloudy at 30 cm, sand up close, few hairline cracks. `concrete()`.
- Or a real scan with a free licence (CC0): ambientCG or Poly Haven, 2K for 1.5 m. Try to load it once. No network, no loop: take the functions above and mention it.
- Calmer and less contrast than the object. A few crumbs near it (`crumbs()`), never under it. They give the size.

## 7. Light and camera
- **One side leads.** Key from the side and above, fill at a quarter to a third, a narrow light from behind for the edge. Large and close is soft.
- **Black metal is lit by what it mirrors.** Lamps alone do not help. A bright card as long as the object or longer, above and behind it, with a soft gradient: `lights("dark_metal")`.
- Neutral surroundings. Blue world and warm key give violet shadows.
- Lens 70-100 mm from far away, the object fills two thirds, f/8, focus on the nearest important part. Slightly from above, turned 25-40 degrees.
- Look `AgX - Base Contrast`. `Punchy` is for posters. First `expose()`, then change the direction and size of lamps, not their power.
- Cycles. The wear mask looks for edges from the inside of the object and is only tested there.
- **Object without a floor** (hovers in front of a studio background): `backdrop()` instead of `planks()`. Bright behind the object, dark at the borders, seen by the camera only. A real wall close behind it catches several blurred shadows, and the object looks stuck in nowhere.

## 8. Into a game
A picture may have two million triangles, a game object a few thousand. **Ask at the start which one it is**, or whether both are wanted: then keep parts separate, with parameters for the number of segments.

The way from one to the other is `game-ready.md`: light model, one set of UVs, baking part by part and four times bigger, comparing side by side. Light and exposure of the photo do not come along, floor and crumbs stay behind.

Even for a picture, smooth parts need no subdivision beyond what the camera sees. `contacts()` says when the whole gets heavy.

## 9. Time

| | 15 minutes | 30 | 60 |
|---|---|---|---|
| Reference, parts list, shares | 2 | 3 | 5 |
| Rough bodies, outline, contact | 4 | 7 | 12 |
| Second forms, bevels | 2 | 5 | 12 |
| Materials, wear | 3 | 6 | 12 |
| Floor, light, camera | 2 | 4 | 8 |
| Previews, details, final | 2 | 5 | 11 |

**No time limit, or "as good as possible"?** Then two or three rounds are not the end. After the first good picture go over the object once more with a fixed list, one crop at full size each: every metal, every wood, one worn and one whole edge, every border between two materials, the background, the shadow. Write down what is wrong, repair, next round. Finished is when a whole round finds nothing you could name, not when the first picture looks good. Usually that is round four to six. Save a copy before each round, in case a later one is worse.

Short on time? Leave out in this order: fingerprints, crumbs, scratches, tiny screws and labels. **Never** the reference, the contact, the exposure and a real floor. A simple model in good light beats a rich one with floating parts.

Start the final render only when a preview has passed. A 1080p picture takes from half a minute on a good graphics card to about ten minutes on a processor.

## 10. Check
`contacts()` finds floating parts, flat pieces without thickness, loose bits inside of a mesh, black splinters beside cuts and materials that paint every edge. `check()` measures black, burnt, tint of the shadows, size in the picture and share of bare metal. Then with your eyes, on crops at full size:

1. Next to the reference: every line of the parts list there, right place, right thickness?
2. A worn edge: chips, or a dotted line?
3. A border between two materials: gap, shadow, or do they melt together?
4. The line on the floor: contact and shadow all along?
5. A calm face of dark metal: gradient, or blotches?
6. The floor alone: could you say what it is made of?

Then name what is still weak. "Hyperrealistic" is what the user decides, not you.

![The usual mistakes on the left, the same model with the kit on the right](../assets/realistic-preview.jpg)
