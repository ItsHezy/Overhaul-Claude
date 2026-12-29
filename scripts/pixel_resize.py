"""Makes the texture for a bigger version of a pixel-art model, so its pixels stay as small as everywhere else.

    python pixel_resize.py Cat_Color.png --scale 3        the model gets 3 times as big
    python pixel_resize.py Cat_Color.png --studs 18 --was 6   the same, from the old and the new height
    python pixel_resize.py Cat_Color.png --info           only says how big the drawing really is

Scaling a model scales its pixels. A pet at 3 times its size has pixels 3 times as big as the ground it stands on.
The cure: 3 times as many pixels in the texture. The UVs stay exactly as they are, only the image is swapped.

This script does the mechanical part: more pixels, stair steps smoothed out, only colours from the original, no blur.
It cannot invent detail. Afterwards somebody has to redraw it: eyes, edges, fur, shading. Use its result as the base layer.

An image that was only blown up (every pixel is a block of equal pixels) is brought back to its real size first.
Engines like image sides of 64, 128, 256, 512. Twice and 4 times keep that. After 3 times the drawing is put into the
top left corner of the next such size, and the script prints by how much the UVs have to shrink. --no-pad turns that off.
Needs numpy and Pillow. The original is never changed.
"""
import argparse
import math
import os
import sys

import numpy as np
from PIL import Image


def native(data):
    """Real size of a drawing that was enlarged with nearest neighbour, and by how much."""
    height, width = data.shape[:2]
    for k in range(min(height, width) // 4, 1, -1):
        if width % k or height % k:
            continue
        small = data[::k, ::k]
        if np.array_equal(np.repeat(np.repeat(small, k, 0), k, 1), data):
            return small, k
    return data, 1


def even_side(n):
    return n & (n - 1) == 0


def neighbours(a):
    pad = np.pad(a, 1, mode="edge")
    return {(y, x): pad[1 + y: pad.shape[0] - 1 + y, 1 + x: pad.shape[1] - 1 + x] for y in (-1, 0, 1) for x in (-1, 0, 1)}


def twice(a):
    """Scale2x: rounds stair steps, invents no colours."""
    n = neighbours(a)
    up, down, left, right, mid = n[-1, 0], n[1, 0], n[0, -1], n[0, 1], a
    calm = (up == down) | (left == right)
    out = np.repeat(np.repeat(a, 2, 0), 2, 1)
    out[0::2, 0::2] = np.where(~calm & (left == up), left, mid)
    out[0::2, 1::2] = np.where(~calm & (up == right), right, mid)
    out[1::2, 0::2] = np.where(~calm & (left == down), left, mid)
    out[1::2, 1::2] = np.where(~calm & (down == right), right, mid)
    return out


def thrice(a):
    """Scale3x, the same idea with nine pixels."""
    n = neighbours(a)
    A, B, C, D, E, F, G, H, I = (n[k] for k in ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 0), (0, 1), (1, -1), (1, 0), (1, 1)))
    go = (B != H) & (D != F)
    out = np.repeat(np.repeat(a, 3, 0), 3, 1)
    out[0::3, 0::3] = np.where(go & (D == B), D, E)
    out[0::3, 1::3] = np.where(go & (((D == B) & (E != C)) | ((B == F) & (E != A))), B, E)
    out[0::3, 2::3] = np.where(go & (B == F), F, E)
    out[1::3, 0::3] = np.where(go & (((D == B) & (E != G)) | ((D == H) & (E != A))), D, E)
    out[1::3, 2::3] = np.where(go & (((B == F) & (E != I)) | ((H == F) & (E != C))), F, E)
    out[2::3, 0::3] = np.where(go & (D == H), D, E)
    out[2::3, 1::3] = np.where(go & (((D == H) & (E != I)) | ((H == F) & (E != G))), H, E)
    out[2::3, 2::3] = np.where(go & (H == F), F, E)
    return out


def enlarge(a, width, height):
    """Rounds upwards in steps of 2 and 3, then picks the most common colour for every target pixel."""
    goal = max(width / a.shape[1], height / a.shape[0])
    step = 1
    while step < goal - 1e-6:
        if goal / step > 2 and goal / step <= 3:
            a, step = thrice(a), step * 3
        else:
            a, step = twice(a), step * 2
    if a.shape == (height, width):
        return a
    tall, wide = a.shape
    out = np.empty((height, width), a.dtype)
    rows = [(int(math.floor(y * tall / height + 1e-9)), max(int(math.ceil((y + 1) * tall / height - 1e-9)), 1)) for y in range(height)]
    cols = [(int(math.floor(x * wide / width + 1e-9)), max(int(math.ceil((x + 1) * wide / width - 1e-9)), 1)) for x in range(width)]
    for y, (y0, y1) in enumerate(rows):
        for x, (x0, x1) in enumerate(cols):
            block = a[y0:y1, x0:x1]
            middle = block[block.shape[0] // 2, block.shape[1] // 2]
            values, amounts = np.unique(block, return_counts=True)
            most = values[amounts == amounts.max()]
            out[y, x] = middle if middle in most else most[0]
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("image")
    cli.add_argument("--scale", type=float, help="how many times bigger the model gets")
    cli.add_argument("--studs", type=float, help="new height of the model")
    cli.add_argument("--was", type=float, help="old height of the model")
    cli.add_argument("--out", default="")
    cli.add_argument("--info", action="store_true")
    cli.add_argument("--no-pad", action="store_true", help="keep sides such as 192, only for engines that show them unchanged")
    args = cli.parse_args()
    if args.studs and args.was:
        args.scale = args.studs / args.was
    data = np.asarray(Image.open(args.image).convert("RGBA")).copy()
    data[data[..., 3] == 0] = 0  # colour under empty pixels does not count
    small, k = native(data)
    height, width = small.shape[:2]
    palette, index = np.unique(small.reshape(-1, 4), axis=0, return_inverse=True)
    index = index.reshape(height, width).astype(np.int32)
    print("== PIXEL RESIZE ==")
    print(f"- drawing: {width}x{height}, {len(palette)} colours" + (f". The file was only blown up {k} times ({data.shape[1]}x{data.shape[0]})" if k > 1 else ""))
    if len(palette) > 256:
        print("- more than 256 colours: this is not clean pixel art. Bigger versions need a new texture, not this script")
    if args.info:
        return
    if not args.scale:
        sys.exit("Say how much bigger the model gets: --scale 3, or --was 6 --studs 18")
    if args.scale < 1:
        sys.exit("For a smaller version draw a simpler texture. Shrinking pixel art destroys it")
    new_width, new_height = round(width * args.scale), round(height * args.scale)
    if abs(width * args.scale - new_width) > 0.01 or abs(height * args.scale - new_height) > 0.01:
        print(f"- {args.scale:g} times {width}x{height} are no whole pixels, {new_width}x{new_height} used. Scale the model by exactly {new_width / width:.4f}")
    if args.scale % 1:
        print("- not a whole number: UV islands only stay on the pixel grid if their edges still land on whole pixels. 2 or 4 is safer")
    if max(new_width, new_height) > 1024 or args.scale > 4:
        print("- that is a lot of new pixels. Above 4 times, build the big version as its own model: small repeating patterns "
              "for the body, an own texture only for the face, and real geometry for what used to be a few pixels")
    result = palette[enlarge(index, new_width, new_height)]
    stem, _ = os.path.splitext(args.image)
    target = args.out or f"{stem}_x{args.scale:g}.png"
    sheet_width, sheet_height = new_width, new_height
    if not args.no_pad:
        sheet_width, sheet_height = (n if even_side(n) else 1 << n.bit_length() for n in (new_width, new_height))
    result = np.pad(result, ((0, sheet_height - new_height), (0, sheet_width - new_width), (0, 0)))
    Image.fromarray(result.astype(np.uint8), "RGBA").save(target)
    if (sheet_width, sheet_height) == (new_width, new_height):
        print(f"- {target}: {new_width}x{new_height}, UVs stay as they are")
    else:
        u, v = new_width / sheet_width, new_height / sheet_height
        print(f"- {target}: {sheet_width}x{sheet_height}, the drawing fills {new_width}x{new_height} in the top left corner")
        print(f"- shrink the UVs of the big version towards the top left: u = u * {u:g}, v = 1 - (1 - v) * {v:g} (Blender, 0 is at the bottom)")
    print("- now redraw it: eyes and face first, then edges, then fine clusters of fur, cracks or light. Keep the palette")


if __name__ == "__main__":
    main()
