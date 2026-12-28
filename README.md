# Overhaul-Claude

A skill for Claude that raises the quality of everything players see in a Roblox game.

| Part | What it covers |
|---|---|
| [VFX](references/vfx.md) | Timing, layers, textures and settings for particles, beams, trails and mesh effects |
| [Blender models](references/blender-models.md) | Shapes, bevels, textures, Roblox limits and export settings |
| [Maps and places](references/maps.md) | First view, landmarks, paths, depth, decoration and performance |
| [Stud style](references/stud-style.md) | The modern studded plastic look: one stud size, shared palette, clean tiling |
| [3D pixel style](references/pixel-3d-style.md) | Low-poly models with sharp pixel-art textures, or voxels |
| [HUD and menus](references/hud.md) | Layout, scaling, motion and three matching looks: stud HUD, pixel HUD and 3D HUD |

![The three HUD looks: stud, pixel and 3D](assets/hud-preview.png)

*Mock-up of the three HUD looks. Not a screenshot from a game.*

It also has three read-only check scripts:

- [`roblox_audit.luau`](scripts/roblox_audit.luau) finds mixed stud sizes, big plain surfaces, colours lost on import, too many colours, weak particle settings and blurry pixel textures in Studio.
- [`hud_audit.luau`](scripts/hud_audit.luau) finds buttons that are too small to tap, tiny or cut text, mixed fonts and outlines, and blurry pixel images in the interface.
- [`blender_check.py`](scripts/blender_check.py) finds holes, flipped normals, loose vertices, unapplied scale and uneven or stretched pixels in Blender.

## Install for Claude Code

Windows (PowerShell):

```powershell
git clone https://github.com/ItsHezy/Overhaul-Claude "$env:USERPROFILE\.claude\skills\overhaul"
```

macOS or Linux:

```bash
git clone https://github.com/ItsHezy/Overhaul-Claude ~/.claude/skills/overhaul
```

To update later, run `git pull` in that folder. Start a new session afterwards. Claude loads the skill by itself when you ask for effects, models, maps or anything else visual. To call it directly, type `/overhaul`.

## Use it with another AI

Paste the matching file from `references/` under your normal prompt. Use the stud file or the pixel file, not both. For menus, use the HUD file and name the style you want.

## Good to know

The numbers (particle counts, bevel sizes, triangle targets, colours) are starting values. Your game and your references come first. Roblox changes often, so trust Studio when something here does not match.
