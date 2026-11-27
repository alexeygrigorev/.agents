"""Crystallize (Voronoi mosaic) rectangular regions of an image, like Paint.NET's
Effects > Distort > Crystallize. Each region is split into random polygon cells and
every cell is filled with its average color.

Usage:
  uv run --with pillow --with numpy python -I crystallize.py IN OUT --box x0,y0,x1,y1 [--box ...]
      [--cell 3] [--seed 42] [--preview PREVIEW.png]

Boxes are in pixels of the original image (x0,y0 = top-left, x1,y1 = bottom-right).
Transparent images are flattened onto white first.
"""
import argparse
import numpy as np
from PIL import Image


def crystallize(reg, cell, rng):
    h, w, _ = reg.shape
    gy, gx = (h + cell - 1) // cell, (w + cell - 1) // cell
    seeds = np.stack(np.meshgrid(np.arange(gy), np.arange(gx), indexing="ij"), -1).astype(np.float32)
    seeds = (seeds + rng.random(seeds.shape)) * cell  # one jittered seed per grid cell
    yy, xx = np.mgrid[0:h, 0:w]
    cy, cx = yy // cell, xx // cell
    best = np.full((h, w), np.inf)
    lab = np.zeros((h, w), np.int64)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            ny, nx = np.clip(cy + dy, 0, gy - 1), np.clip(cx + dx, 0, gx - 1)
            s = seeds[ny, nx]
            d = (yy - s[..., 0]) ** 2 + (xx - s[..., 1]) ** 2
            m = d < best
            best[m] = d[m]
            lab[m] = (ny * gx + nx)[m]
    out = np.empty_like(reg)
    cnt = np.bincount(lab.ravel(), minlength=gy * gx)
    for c in range(3):
        sums = np.bincount(lab.ravel(), reg[..., c].ravel(), minlength=gy * gx)
        out[..., c] = (sums / np.maximum(cnt, 1))[lab]
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("input")
    p.add_argument("output")
    p.add_argument("--box", action="append", required=True, help="x0,y0,x1,y1")
    p.add_argument("--cell", type=int, default=3)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--preview", help="save a crop around all boxes for checking")
    a = p.parse_args()

    img = Image.open(a.input)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        bg.alpha_composite(img)
        img = bg
    im = np.array(img.convert("RGB")).astype(np.float32)
    H, W, _ = im.shape
    rng = np.random.default_rng(a.seed)
    boxes = []
    for b in a.box:
        x0, y0, x1, y1 = (int(v) for v in b.split(","))
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
        if x1 <= x0 or y1 <= y0:
            raise SystemExit(f"empty box {b}")
        im[y0:y1, x0:x1] = crystallize(im[y0:y1, x0:x1], a.cell, rng)
        boxes.append((x0, y0, x1, y1))
    out = Image.fromarray(im.clip(0, 255).astype(np.uint8))
    out.save(a.output)
    if a.preview:
        m = 40
        px0 = max(0, min(b[0] for b in boxes) - m)
        py0 = max(0, min(b[1] for b in boxes) - m)
        px1 = min(W, max(b[2] for b in boxes) + m)
        py1 = min(H, max(b[3] for b in boxes) + m)
        out.crop((px0, py0, px1, py1)).save(a.preview)
    print(f"blurred {len(boxes)} region(s) in {a.output} ({W}x{H}, cell {a.cell})")


if __name__ == "__main__":
    main()
