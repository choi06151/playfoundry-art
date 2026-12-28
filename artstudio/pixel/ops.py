"""Deterministic pixel-art operations on RGBA uint8 arrays (H, W, 4). Alpha is always 0 or 255 on output."""
from __future__ import annotations
import numpy as np
from PIL import Image

_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566], [0.0883024619, 0.2817188376, 0.6299787005]])
_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099], [0.0259040371, 0.7827717662, -0.8086757660]])


def hex_rgb(h: str) -> np.ndarray:
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.uint8)


def rgb_hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(x) for x in c[:3])


def oklab(rgb) -> np.ndarray:
    c = np.asarray(rgb, float) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    return np.cbrt(c @ _M1.T) @ _M2.T


def from_oklab(lab) -> np.ndarray:
    c = (np.asarray(lab, float) @ np.linalg.inv(_M2).T) ** 3 @ np.linalg.inv(_M1).T
    c = np.clip(c, 0, 1)
    c = np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)
    return np.round(np.clip(c, 0, 1) * 255).astype(np.uint8)


def ramp(color: str, tones: int, contrast: float = 0.11, hue_shift: float = 0.018) -> list[np.ndarray]:
    """Dark to light ramp. Shadows drift to blue, highlights to yellow."""
    base = oklab(hex_rgb(color))
    steps = [0.0] if tones == 1 else np.linspace(-1, 0.85, tones)
    return [from_oklab(base + np.array([s * contrast, 0, s * hue_shift])) for s in steps]


def load(path) -> np.ndarray:
    return np.array(Image.open(path).convert("RGBA"))


def save(img: np.ndarray, path) -> None:
    from pathlib import Path
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(img, "RGBA").save(path)


def colors(imgs) -> np.ndarray:
    """Unique opaque RGB colours over one image or a list."""
    imgs = imgs if isinstance(imgs, (list, tuple)) else [imgs]
    px = [i[i[..., 3] > 0][:, :3] for i in imgs]
    px = np.concatenate(px) if px else np.zeros((0, 3), np.uint8)
    return np.unique(px, axis=0)


def extract_palette(imgs, limit: int, seed: int = 0) -> np.ndarray:
    """Seeded k-means in OKLab over all frames together, so every frame shares one palette."""
    px = np.concatenate([i[i[..., 3] >= 128][:, :3] for i in imgs])
    uniq, counts = np.unique(px, axis=0, return_counts=True)
    if len(uniq) <= limit:
        return uniq
    lab, w = oklab(uniq), np.sqrt(counts.astype(float))
    rng = np.random.default_rng(seed)
    centres = [lab[int(np.argmax(w))]]
    for _ in range(limit - 1):
        d = np.min([((lab - c) ** 2).sum(1) for c in centres], axis=0) * w
        centres.append(lab[rng.choice(len(lab), p=d / d.sum())] if d.sum() > 0 else lab[0])
    centres = np.array(centres)
    for _ in range(40):
        near = ((lab[:, None] - centres[None]) ** 2).sum(2).argmin(1)
        new = np.array([np.average(lab[near == k], axis=0, weights=w[near == k]) if (near == k).any() else centres[k] for k in range(limit)])
        if np.allclose(new, centres, atol=1e-5):
            break
        centres = new
    return np.unique(from_oklab(centres), axis=0)


def apply_palette(img: np.ndarray, palette: np.ndarray) -> np.ndarray:
    out = remove_antialiasing(img)
    mask = out[..., 3] > 0
    uniq, inv = np.unique(out[mask][:, :3], axis=0, return_inverse=True)
    if len(uniq):
        near = ((oklab(uniq)[:, None] - oklab(palette)[None]) ** 2).sum(2).argmin(1)
        out[mask, :3] = palette[near][inv.reshape(-1)]
    return out


def remove_antialiasing(img: np.ndarray, threshold: int = 128) -> np.ndarray:
    """Hard alpha edge; transparent pixels become fully zero."""
    out = img.copy()
    solid = out[..., 3] >= threshold
    out[solid, 3] = 255
    out[~solid] = 0
    return out


def _shift(mask, dy, dx):
    out = np.zeros_like(mask)
    h, w = mask.shape[:2]
    out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = mask[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
    return out


CROSS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def outline(img: np.ndarray, color, width: int = 1) -> np.ndarray:
    """Outer outline, 4-neighbour, so diagonals stay one pixel wide."""
    out = img.copy()
    for _ in range(width):
        solid = out[..., 3] > 0
        ring = np.any([_shift(solid, *d) for d in CROSS], axis=0) & ~solid
        out[ring] = [*color[:3], 255]
    return out


def components(mask: np.ndarray, diagonal: bool = True) -> tuple[np.ndarray, int]:
    lab, n = np.zeros(mask.shape, int), 0
    near = CROSS + (((1, 1), (1, -1), (-1, 1), (-1, -1)) if diagonal else ())
    for y, x in zip(*np.nonzero(mask)):
        if lab[y, x]:
            continue
        n += 1; stack = [(y, x)]; lab[y, x] = n
        while stack:
            a, b = stack.pop()
            for dy, dx in near:
                c, d = a + dy, b + dx
                if 0 <= c < mask.shape[0] and 0 <= d < mask.shape[1] and mask[c, d] and not lab[c, d]:
                    lab[c, d] = n; stack.append((c, d))
    return lab, n


def remove_orphans(img: np.ndarray, min_size: int = 3) -> np.ndarray:
    """Drop floating specks and recolour single odd pixels surrounded by one colour."""
    out = img.copy()
    lab, n = components(out[..., 3] > 0)
    for k in range(1, n + 1):
        if (lab == k).sum() < min_size:
            out[lab == k] = 0
    h, w = out.shape[:2]
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            if out[y, x, 3]:
                n4 = [tuple(out[y + dy, x + dx]) for dy, dx in CROSS]
                if n4[0][3] and len(set(n4)) == 1 and n4[0] != tuple(out[y, x]):
                    out[y, x] = n4[0]
    return out


def align(frames: list[np.ndarray], anchor: str = "feet") -> list[np.ndarray]:
    """For frames drawn or generated separately: put the lowest solid row and the centre of mass at a shared pivot.

    Never use this on 3D renders or rigged sprites. They already share a pivot, and aligning by bounds would remove real motion.
    """
    boxes = []
    for f in frames:
        ys, xs = np.nonzero(f[..., 3])
        boxes.append((ys.max(), round(xs.mean()), ys.mean()) if len(ys) else None)
    good = [b for b in boxes if b]
    row, col = max(b[0] for b in good), round(float(np.median([b[1] for b in good])))
    out = []
    for f, b in zip(frames, boxes):
        if not b:
            out.append(f); continue
        dy, dx = (row - b[0]) if anchor == "feet" else 0, col - b[1]
        out.append(np.dstack([_shift(f[..., c], dy, dx) for c in range(4)]))
    return out


def downscale_vote(img: np.ndarray, size: tuple[int, int], palette: np.ndarray, coverage: float = 0.5) -> np.ndarray:
    """Shrink by majority palette vote per cell. No blended colours can appear."""
    W, H = size
    img = apply_palette(img, palette)
    h, w = img.shape[:2]
    out = np.zeros((H, W, 4), np.uint8)
    key = (img[..., :3].astype(int) @ [65536, 256, 1]) + 1
    key[img[..., 3] == 0] = 0
    ye, xe = np.linspace(0, h, H + 1).round().astype(int), np.linspace(0, w, W + 1).round().astype(int)
    for y in range(H):
        for x in range(W):
            cell = key[ye[y]:max(ye[y + 1], ye[y] + 1), xe[x]:max(xe[x + 1], xe[x] + 1)].ravel()
            solid = cell[cell > 0]
            if len(solid) >= coverage * len(cell):
                v, c = np.unique(solid, return_counts=True); k = int(v[c.argmax()]) - 1
                out[y, x] = [k >> 16, k >> 8 & 255, k & 255, 255]
    return out


def sheet(rows: list[list[np.ndarray]]) -> np.ndarray:
    h, w = rows[0][0].shape[:2]
    out = np.zeros((h * len(rows), w * max(map(len, rows)), 4), np.uint8)
    for r, row in enumerate(rows):
        for c, f in enumerate(row):
            out[r * h:(r + 1) * h, c * w:(c + 1) * w] = f
    return out


def pack_atlas(sprites: dict[str, np.ndarray], padding: int = 1, max_size: int = 4096) -> tuple[np.ndarray, dict]:
    """Trim, de-duplicate and shelf-pack. Returns the atlas and {name: {rect, trim, source_size}} with a top-left origin."""
    items, seen = {}, {}
    for name, img in sprites.items():
        ys, xs = np.nonzero(img[..., 3])
        y0, y1, x0, x1 = (ys.min(), ys.max() + 1, xs.min(), xs.max() + 1) if len(ys) else (0, 1, 0, 1)
        crop = img[y0:y1, x0:x1]
        key = (crop.shape, crop.tobytes())
        items[name] = {"key": key, "trim": [int(x0), int(y0)], "source_size": [img.shape[1], img.shape[0]]}
        seen.setdefault(key, {"img": crop})
    order = sorted(seen.values(), key=lambda s: (-s["img"].shape[0], -s["img"].shape[1]))
    area = sum((s["img"].shape[0] + padding) * (s["img"].shape[1] + padding) for s in order)
    width = 32
    while width * width < area * 1.05 or width < max(s["img"].shape[1] + 2 * padding for s in order):
        width *= 2
    while True:
        x = y = padding; shelf = 0
        for s in order:
            h, w = s["img"].shape[:2]
            if x + w + padding > width:
                x, y, shelf = padding, y + shelf + padding, 0
            s["pos"] = (x, y); x += w + padding; shelf = max(shelf, h)
        height = 32
        while height < y + shelf + padding:
            height *= 2
        if height <= width or width >= max_size:
            break
        width *= 2
    if height > max_size:
        raise ValueError(f"atlas needs {width}x{height}, over the {max_size} limit")
    out = np.zeros((height, width, 4), np.uint8)
    for s in order:
        h, w = s["img"].shape[:2]; px, py = s["pos"]; out[py:py + h, px:px + w] = s["img"]
    meta = {}
    for name, it in items.items():
        s = seen[it["key"]]; h, w = s["img"].shape[:2]
        meta[name] = {"rect": [int(s["pos"][0]), int(s["pos"][1]), w, h], "trim": it["trim"], "source_size": it["source_size"]}
    return out, meta
