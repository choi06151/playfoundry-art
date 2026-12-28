"""Render evenly spaced frames of every clip for GIFs and strips.

blender -b --factory-startup --python Scripts/animation/render_animation_preview.py -- --input a.blend --out_dir Preview/anim --frames 10 --size 256
"""
import math, sys
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[1] / p) for p in ("lib", "rendering")]
import bpy
import numpy as np
from mathutils import Euler, Vector
import bl_common as bc
from render_views import aim, shoot, stage


def main():
    args = bc.script_args(["input", "out_dir"], {"frames": 10, "size": 256, "azimuth": 35, "elevation": 14, "clips": None})
    bc.open_blend(args["input"])
    arm, objs = bc.armature(), bc.meshes(0)
    arm.data.pose_position = "POSE"
    acts = [a for a in bc.clips() if not args["clips"] or a["as_clip"] in args["clips"]]
    rig, cam = stage(args["size"]); bpy.context.scene.eevee.taa_render_samples = 4
    turn = Euler((0, 0, math.radians(args["azimuth"]))).to_matrix() @ Euler((math.pi / 2 - math.radians(args["elevation"]), 0, 0)).to_matrix()
    axes = np.array(turn)[:, :3]                            # columns: screen right, screen up, towards the camera
    plan = []
    for a in acts:
        bc.assign_action(arm, a)
        n = min(args["frames"], int(a.frame_end) + (0 if a["as_loop"] else 1))
        end = a.frame_end * (1 - 1 / n) if a["as_loop"] else a.frame_end
        times, lo, hi = [round(x) for x in np.linspace(0, end, n)], np.full(3, 1e9), np.full(3, -1e9)
        for f in times:
            bpy.context.scene.frame_set(f)
            dg = bpy.context.evaluated_depsgraph_get()
            for o in objs:
                e = o.evaluated_get(dg); co = np.empty(len(e.data.vertices) * 3); e.data.vertices.foreach_get("co", co); m = np.array(e.matrix_world)
                q = (co.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]) @ axes
                lo, hi = np.minimum(lo, q.min(0)), np.maximum(hi, q.max(0))
        plan.append((a, times, Vector(axes @ ((lo + hi) / 2)), float(max(hi - lo)) / 2, float(max((hi - lo)[:2]))))
    out = {}
    for a, times, centre, radius, width in plan:            # each clip fills its own frame
        bc.assign_action(arm, a)
        aim(rig, cam, centre, radius, args["azimuth"], args["elevation"]); cam.data.ortho_scale = width * 1.06
        folder = Path(args["out_dir"]) / a["as_clip"]; folder.mkdir(parents=True, exist_ok=True)
        files = []
        for i, f in enumerate(times):
            bpy.context.scene.frame_set(f)
            files.append(shoot(folder / f"{i:03d}.png"))
        out[a["as_clip"]] = {"files": files, "fps": len(times) / (a.frame_end / bpy.context.scene.render.fps), "frames": times}
    bc.finish(args, clips=out)


if __name__ == "__main__":
    main()
