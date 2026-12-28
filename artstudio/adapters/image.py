"""Contact sheets and GIFs for human and agent review."""
from __future__ import annotations
from pathlib import Path
from PIL import Image, ImageDraw


def contact_sheet(files: dict[str, str | Path], out: Path, columns: int = 3, cell: int = 384, resample=Image.LANCZOS) -> Path:
    items = list(files.items())
    rows = -(-len(items) // columns)
    sheet = Image.new("RGB", (columns * cell, rows * (cell + 18)), (28, 30, 36))
    draw = ImageDraw.Draw(sheet)
    for i, (label, path) in enumerate(items):
        img = Image.open(path).convert("RGBA")
        k = min(cell / img.width, cell / img.height)
        if resample == Image.NEAREST and k >= 1:
            k = int(k)
        img = img.resize((max(1, round(img.width * k)), max(1, round(img.height * k))), resample)
        x, y = (i % columns) * cell, (i // columns) * (cell + 18)
        sheet.paste(img, (x + (cell - img.width) // 2, y + 18 + (cell - img.height) // 2), img)
        draw.text((x + 6, y + 3), label, fill=(225, 228, 235))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


def gif(frames: list[Image.Image], out: Path, fps: float, scale: int = 1, background=(60, 64, 74), durations: list[float] | None = None) -> Path:
    prepared = []
    for f in frames:
        f = f.convert("RGBA").resize((f.width * scale, f.height * scale), Image.NEAREST)
        base = Image.new("RGBA", f.size, background + (255,)); base.alpha_composite(f)
        prepared.append(base.convert("RGB"))
    strip = Image.new("RGB", (prepared[0].width, sum(p.height for p in prepared[:12])))
    y = 0
    for p in prepared[:12]:
        strip.paste(p, (0, y)); y += p.height
    pal = strip.quantize(255, dither=Image.Dither.NONE)
    prepared = [p.quantize(palette=pal, dither=Image.Dither.NONE) for p in prepared]
    out.parent.mkdir(parents=True, exist_ok=True)
    prepared[0].save(out, save_all=True, append_images=prepared[1:], duration=[max(20, round(d)) for d in durations] if durations else max(20, round(1000 / fps)), loop=0, disposal=2, optimize=False)
    return out
