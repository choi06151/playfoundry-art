"""Write a finished sprite set: sheets, atlas, sprites.json, GIFs and an enlarged preview."""
from __future__ import annotations
import json
from pathlib import Path
import jsonschema
from PIL import Image
from ..adapters import image
from ..config import ROOT
from . import ops


def write_set(result: dict, folder: Path, asset: str, ppu: int, directions: list[str] | None = None, source: str = "", preview: Path | None = None) -> dict:
    """result is what idpass.pixelize or direct.render returns."""
    folder = Path(folder); folder.mkdir(parents=True, exist_ok=True)
    frames, meta = result["frames"], result["meta"]
    W, H = meta["size"]; dirs = directions or meta["directions"]
    sheets, listing, atlas_in, all_rows = [], [], {}, []
    for c in meta["clips"]:
        clip, n = c["clip"], c["count"]
        rows = [[frames[(clip, d, i)] for i in range(n)] for d in dirs]
        file = f"{asset}_{clip}.png"
        ops.save(ops.sheet(rows), folder / file)
        fps = c.get("fps") or n / c["seconds"]
        hold = c.get("duration_ms") or [round(1000 / fps, 1)] * n
        sheets.append({"clip": clip, "image": file, "fps": round(fps, 3), "loop": c["loop"], "columns": n, "rows": dirs,
                       "events": [{"frame": min(n - 1, round(e["t"] * (n if c["loop"] else n - 1))), "name": e["name"]} for e in c.get("events", [])]})
        for r, d in enumerate(dirs):
            for i in range(n):
                name = f"{asset}_{clip}_{d}_{i:02d}"
                listing.append({"name": name, "clip": clip, "direction": d, "index": i, "rect": [i * W, r * H, W, H], "duration_ms": hold[i]})
                if i in c.get("fx_colors", {}):
                    listing[-1]["fx_colors"] = sorted(c["fx_colors"][i])
                atlas_in[name] = rows[r][i]
            if preview:
                image.gif([Image.fromarray(f) for f in rows[r]], Path(preview) / f"{clip}_{d}.gif", fps, scale=max(1, 192 // H), durations=hold)
        all_rows += rows
    atlas, rects = ops.pack_atlas(atlas_in)
    ops.save(atlas, folder / f"{asset}_atlas.png")
    data = {"schema": "artstudio/sprites@1", "asset": asset, "size": [W, H], "pixels_per_unit": ppu,
            "pivot": [meta["pivot_px"][0] / W, meta["pivot_px"][1] / H], "pivot_px": list(meta["pivot_px"]), "filter": "point", "directions": dirs,
            "palette": result["palette"], "sheets": sheets, "frames": listing, "atlas": {"image": f"{asset}_atlas.png", "frames": rects}, "source": source}
    if "pixels_per_metre" in meta:
        data["pixels_per_metre"] = round(meta["pixels_per_metre"], 4)
    jsonschema.validate(data, json.loads((ROOT / "Schemas" / "sprites.schema.json").read_text(encoding="utf-8")))
    (folder / "sprites.json").write_text(json.dumps(data, indent=1), encoding="utf-8")
    if preview:
        big = Image.fromarray(ops.sheet(all_rows)); k = 3 if big.width * 3 <= 1800 else 2
        back = Image.new("RGBA", big.size, (96, 104, 96, 255)); back.alpha_composite(big)
        back.resize((big.width * k, big.height * k), Image.NEAREST).convert("RGB").save(Path(preview) / "sprite_sheet.png")
    return {"metadata": str(folder / "sprites.json"), "frames": len(listing), "sheets": len(sheets), "atlas_size": list(atlas.shape[1::-1]), "colors": len(result["palette"])}
