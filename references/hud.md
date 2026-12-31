# HUD and game UI

Work like a senior game UI artist. Flat grey frames, default buttons, mixed fonts and clip-art icons are failures, even if every button works.

**Contents:** 1 Pick the style · 2 Plan · 3 Layout · 4 Build rules · 5 Motion and states · 6 Stud HUD · 7 Pixel HUD · 8 3D HUD · 9 Check

## 1. Pick the style

The HUD follows the world. Look at the game first, then use exactly one of these for the whole interface, including pop-ups, billboards and shop.

| The game looks | HUD style |
|---|---|
| Studded plastic | Stud HUD (section 6) |
| Pixel-art textures or voxels | Pixel HUD (section 7) |
| Smooth, stylized 3D models | 3D HUD (section 8) |

If the user names a style, that wins. Sections 2-5 and 9 apply to all three.

`assets/hud-preview.png` shows all three looks (top: stud, middle: pixel, bottom: 3D). It is a mock-up made outside Roblox. Use it as the minimum level of finish, not as a layout or a set of colours to copy.

## 2. Plan before building

- List everything the player might need and rank it. Always visible: money, the main action, one goal or timer, 4-6 menu buttons. Everything else appears only when it matters, or lives in a menu.
- Write a small style sheet and reuse it everywhere: 1 heading font, 1 text font, 3-4 text sizes, 1 outline width, 1 corner shape, 5-7 colours.
- Colours keep one meaning: green = buy or OK, red = close or alert, gold = premium or rare, grey = locked. Never rely on colour alone; add an icon or a word.
- Build one button, one panel and one counter first. Get those three to look finished, then build the rest from them.

## 3. Layout

- Keep the middle of the screen free. The HUD is read out of the corner of the eye, so group it at the edges.
- A layout that works for most Roblox games: menu buttons in two columns on the left at mid height, money above or below them, event or timer at the top centre, hotbar or main action at the bottom centre, temporary boosts on the right at mid height.
- On phones the bottom left and bottom right corners belong to the thumbstick and jump button. Keep buttons and important info out of them.
- `ScreenInsets = CoreUISafeInsets` for anything the player taps, so notches and Roblox's top bar never cover it. Use `None` only for full-screen backgrounds and vignettes.
- Tap targets are at least 44 px on the real phone screen, with at least 8 px between them.
- Pick layouts and button prompts from `UserInputService.PreferredInput`, not from `TouchEnabled`. Menus must also work with a gamepad.

## 4. Build rules

- **One scaling method.** Stud and 3D HUD: design in pixels for 1280x720 and put one `UIScale` in each top-level group, `scale = clamp(min(width / 1280, height / 720), 0.7, 1.6)`. At 0.7 a 64 px button is still 45 px on a phone. Size these groups in pixels: a frame that fills the screen with `Scale` would shrink away from the edges. Pixel HUD has its own rule in section 7.
- Anchor each group to its own screen edge with `AnchorPoint`, so phones and ultrawide screens both work. At scale 0.7 check that groups do not collide; hide or fold the least important one if they do.
- `UIScale` also scales outlines and corners. Keep `UIStroke` on `FixedSize` under a `UIScale`: `ScaledSize` on text is known to come out wrong there.
- Use layouts (`UIListLayout`, `UIGridLayout`, `UIPadding`) instead of hand-placed rows. Square things get a `UIAspectRatioConstraint`.
- Text: never below 12 px on the phone screen. Give every label room for longer numbers. Shorten big numbers (12.5K, 3.4M). Text on top of the 3D world always gets an outline or a backing.
- White text with a dark outline belongs on coloured buttons and over the world. On light panels use plain dark text without an outline; outlined white text there looks smeared.
- An icon's main colour differs clearly from its button. A blue paw on a blue button disappears.
- Native `UIStroke`, `UIGradient`, `UICorner` and `UIShadow` before image files. Several border strokes on one object are allowed. Stay under about 300 strokes and 100 shadows on screen.
- `UIShadow`, stacked strokes and radial gradients arrived in 2025 and 2026, so your training data may not know them. Check the current docs before writing a workaround.
- Never invent asset IDs. Use the project's own images, or draw and render new ones, and confirm that each one loads.
- Set `ResetOnSpawn = false` for the main HUD. The client only shows values; the server decides money, prices and rewards.
- Prices are clear before the tap, close buttons are easy to find, and countdowns are real.

## 5. Motion and states
- Rare pulls, prizes and other big moments: beats and times are in section 7 of `animation.md`. Transitions, waves of cards, moving headlines and counters: `motion-design.md`, with `scripts/motion.luau` for springs.

- Every button needs: normal, hover, pressed, disabled, and "can't afford". Tabs also need selected; menu buttons need a notification badge.
- Press is fast (0.05-0.08s), release bounces back (0.15-0.2s, `Back` `Out`). Windows open in 0.2-0.25s and close faster than they open.
- Rewards travel: coins fly to the counter, the counter punches up in size and counts to the new value in 0.3-0.5s.
- One idle animation at a time, on the thing the player should tap next. If everything wiggles, nothing stands out.
- Animate a child `UIScale`, position or rotation, not the size of objects inside a layout, or the neighbours jump.
- Respect `GuiService.ReducedMotionEnabled` (skip bounces and loops), `PreferredTextSize` (leave room for larger text, even if a pixel font then leaves its grid) and `PreferredTransparency` (multiply background transparency by it).
- A click sound and a different purchase sound do as much as the animation. `sound.md` has the list for interfaces, `Sound:buttons(playerGui)` from `scripts/sound.luau` connects all buttons at once.

## 6. Stud HUD

Feels like pressing thick studded toy bricks.

**Button, from back to front** (values for a 1280x720 design)
1. Outline: 3-4 px, a very dark tint of the button's own colour. Pure black looks cheap.
2. Lower lip: the same shape in a darker shade, showing 5-6 px below the face. This makes it a brick.
3. Face: vertical gradient in one hue, lighter at the top.
4. Studs: one `ImageLabel` with `ScaleType = Tile`, white or black studs, `ImageTransparency` about 0.8, fading out towards the text if it gets busy.
5. Highlight: a 2 px lighter line along the top inner edge.
6. Icon and label on top.

**Rules**
- One stud size for the whole interface, about 24 px per stud. Use pixel offsets in `TileSize`, never scale, or every button gets a different stud size.
- The face (without the lip) is a whole multiple of the stud size in both directions, for example 96x96 or 264x96 at 24 px, so no stud is cut.
- Square corners or a very small radius (up to 6 px).
- Studs on buttons, headers and large backgrounds. The area behind text lists, prices and small text stays plain.
- Pressed: the face moves down by the height of the lip and the lip disappears.
- Windows: studded coloured header, plain body, big icon that sticks out over one corner, square red close button.
- Fonts: one heavy rounded font for titles and numbers (`FredokaOne` or `LuckiestGuy`), `BuilderSans` for longer text. White text, 2-3 px dark outline, `LineJoinMode = Round`.
- Colours come from the map: reuse its wall and plot colours, 2-3 shades each.

## 7. Pixel HUD

Feels like the interface was drawn by the same artist on the same grid as the world.

**One UI pixel**
- Everything sits on one grid. One art pixel = a whole number of screen pixels: `UI_PIXEL = max(2, round(min(width / 480, height / 270)))`. That gives 2 on phones, 3 at 720p, 4 at 1080p.
- Put it in one module with a helper `px(n) = n * UI_PIXEL`, and set every size, position, padding and border through it. Rebuild when the viewport size changes. Do not use a fractional `UIScale`; it breaks the grid.
- Centring can land on half pixels. Give groups even sizes and round positions to whole screen pixels.
- On a phone (`UI_PIXEL = 2`) a tap target needs at least 22 art pixels.

**Images**
- `ResampleMode = Pixelated` on every `ImageLabel` and `ImageButton`. Upload art at original size (16x16, 24x24, 32x32), never enlarged.
- Displayed size = art size x `UI_PIXEL`. An icon at 1.5x is ruined.
- Panels and buttons: one small 9-slice image, for example 16x16 with 5 px corners. `ScaleType = Slice`, `SliceCenter` around the middle, `SliceScale = UI_PIXEL`. The corners are drawn into the art as steps.
- No `UICorner`, no blur, no soft shadow, no smooth gradient, no rotation. They all leave the grid. A shadow is a hard darker shape 1-2 art pixels lower.

**Drawing panels and buttons**
- Border: 1 art pixel in a very dark tint, then 1 pixel of light on the top and left inside edge, 1 pixel of shade on the bottom and right.
- Button: 2-3 pixel darker lip at the bottom. Pressed: content moves down by the lip and the lip is gone.
- Flat face with at most 2-3 shades. A small dither or pattern only on big headers, never behind text.
- Same palette as the world, same light direction. Icons: 1 px dark outline, 3-4 shades, readable at original size, all in the same frame size (16x16 or 24x24) with the same margin.

**Text**
- `Enum.Font.Arcade` (Press Start 2P) for titles, numbers and buttons. It is sharp only at multiples of 8: `TextSize = 8 * UI_PIXEL` for normal, `16 * UI_PIXEL` for titles. `TextScaled` stays off.
- Every letter is 8 art pixels wide, so work out the button from the word: 5 letters need 40 art pixels plus margin, so a 46-wide button. Keep labels to 1-2 words. Longer text uses a plain readable font such as `BuilderSans` on a calm panel.
- Outline: `UIStroke` with `Thickness = UI_PIXEL` and `LineJoinMode = Miter`, or a hard copy of the text 1 art pixel lower.

**Bars and motion**
- Bars fill in whole art pixels, or in segments. Add a lighter row at the top of the fill.
- Movement goes in whole art pixels. Animate with few drawn frames at 8-12 fps instead of smooth tweens. A pop is 2-3 steps: small, one step too big, right size, each at a whole-number scale or as its own frame.
- Sparkles, coins and hit effects are small pixel sprites on the same grid.

## 8. 3D HUD

Feels like glossy toys lying on the screen. The rendered icons carry the style; the frames stay simple.

**Icons rendered in Blender**
- Use Blender. Model each icon with the rules in `blender-models.md`, but exaggerate more: thicker, rounder, fewer details. It must be recognisable at 48 px.
- One shared scene for all icons, so they look like one set: same camera angle (slightly from above, turned 20-30 degrees), long lens or orthographic, key light from the top left, soft fill, rim light from behind. Check that faces pointing up do not burn out to plain white; lower the key light if they do.
- Transparent film, view transform Standard, render at 1024 and scale down to 256 px. Same margin in every image, about 8%.
- Give each icon a dark outline (a darker shell behind the model, or a 4-6 px outline added to the 256 px image), so it reads on any background.
- Fill the colour under fully transparent pixels with the neighbouring colour, or a dark or white fringe shows up around the icon. `scripts/texture_check.py --bleed` does that.
- Real game items (pets, tools) use a render of their own model, so the shop shows what the player gets.
- `ViewportFrame` only where the model must turn or change live, and only a few at once. Lists use rendered images.

**Buttons and panels** (values for a 1280x720 design)
1. Soft `UIShadow` below, short distance.
2. Dark outline 3 px in the button's own hue, corner radius 12-16 px.
3. Darker lip, 5-6 px.
4. Face with a two-step gradient: lighter upper half, slightly darker lower half.
5. Gloss: a light, mostly transparent shape over the top 40%, inset by 3-4 px, with its own rounded corners.
6. Icon that overlaps the frame by 10-20% at the top or side. This gives most of the depth.

- Highlights sit on the same side as in the icon renders.
- Panels are calmer than buttons: one plain rounded body, coloured header, no gloss on large areas.
- Fonts: `FredokaOne` or `LuckiestGuy` for titles and numbers, `BuilderSans` for text. White text with a 2-3 px outline in the button's dark hue.
- Hover grows to 1.05 and the icon tilts a few degrees. Press shrinks to 0.95 and moves down by the lip.

## 9. Check with your eyes

- Capture at 1920x1080, 1366x768 and a phone in landscape (about 844x390), over the brightest and the darkest part of the map.
- Squint or shrink the capture to a quarter: the main action and the money must still stand out.
- Look for: different outline widths, mixed fonts, cut or uneven studs, blurry or uneven pixels, icons in different styles, text touching edges, stretched images, groups that collide on the phone, buttons under the thumbs.
- Try the longest possible numbers and names, an empty list, a locked item and a button the player can't afford.
- Tap every button at phone size, including quickly several times.
- Run `scripts/hud_audit.luau`, best during a playtest with the device emulator on a phone. Set `STYLE = "pixel"` for the pixel HUD.
- Done when a screenshot with HUD looks like one game, not like a game with a template on top.
