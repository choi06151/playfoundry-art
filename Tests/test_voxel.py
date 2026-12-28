"""Voxel environment kit: numpy-side checks without Blender, then one Blender run that is validated headlessly."""
import json, sys
from collections import Counter
from pathlib import Path
import jsonschema, numpy as np, pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "Scripts" / "modeling"))
import generate_voxel_environment as gv
from artstudio import config
from artstudio.adapters import blender

BLUEPRINT = ROOT / "Templates" / "Environment" / "Voxel_Forest.json"
LIMITS = {"tree": 2500, "rock": 400, "grass": 150, "tile": 600, "bush": 600, "flower": 250, "mushroom": 250, "fence": 200, "log": 400, "bridge": 500, "stairs": 500}


@pytest.fixture(scope="module")
def bp():
    return json.loads(BLUEPRINT.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def kit(bp):
    return gv.build_modules(bp)


def tiles(modules, shape):
    return {n: m["grid"] for n, m in modules.items() if m["generator"] == "tile" and m["params"].get("shape", "flat") == shape}


def border(grid, side):
    """Border slice [distance along the side, z]."""
    axis, at = gv.SIDES[side]
    return np.take(grid, at, axis)


def test_blueprint_matches_schema(bp):
    schema = json.loads((ROOT / "Schemas" / "voxel_blueprint.schema.json").read_text(encoding="utf-8"))
    jsonschema.Draft202012Validator(schema).validate(bp)


def test_seed_is_deterministic(bp, kit):
    again, _ = gv.build_modules(bp)
    other, _ = gv.build_modules(bp, seed=99)
    assert all(np.array_equal(kit[0][n]["grid"], again[n]["grid"]) and kit[0][n]["origin"] == again[n]["origin"] for n in kit[0])
    assert any(not np.array_equal(kit[0][n]["grid"], other[n]["grid"]) for n in kit[0])
    assert gv.compose(bp, kit[0], kit[1]) == gv.compose(bp, again, kit[1])


def test_tile_footprint_and_surface(bp, kit):
    for name, m in kit[0].items():
        if m["generator"] == "tile":
            assert m["grid"].shape[:2] == (20, 20), name
            assert (m["origin"][0], m["origin"][1]) == (10, 10), name
            if m["params"]["shape"] == "flat":
                assert (m["grid"][:, :, -1] > 0).all() and m["origin"][2] == m["grid"].shape[2], name


def test_tile_borders_match(kit):
    """Shape and colour of a border are the same on every tile with the same kind of side, whatever the quarter turn."""
    flat = [border(g, s) for s in "NESW" for n, g in tiles(kit[0], "flat").items() if "Rock" not in n]
    for shape in ("path", "water"):
        by = {True: [], False: list(flat)}
        for name, g in tiles(kit[0], shape).items():
            for s in "NESW":
                by[s in kit[0][name]["params"]["connect"]].append(border(g, s))
        for group in by.values():
            assert all(np.array_equal(group[0], b) and np.array_equal(b, b[::-1]) for b in group)
    edge, corner = kit[0]["Tile_Cliff_Edge_A"]["grid"], kit[0]["Tile_Cliff_Corner_A"]["grid"]
    assert np.array_equal(border(edge, "W"), border(edge, "E"))
    assert np.array_equal(border(edge, "W"), border(corner, "W"))
    assert np.array_equal(border(corner, "N")[::-1], border(edge, "W"))
    inner = kit[0]["Tile_Cliff_Inner_A"]["grid"]                  # its neighbours: an Edge to the east, a turned Edge to the south
    assert np.array_equal(border(inner, "E"), border(edge, "W"))
    assert np.array_equal(border(inner, "S")[::-1], border(edge, "W"))
    assert all(np.array_equal(border(inner, s), flat[0]) for s in "NW")
    slope = kit[0]["Tile_Slope_A"]["grid"]
    assert np.array_equal(border(slope, "W") > 0, border(slope, "E") > 0)


def test_inner_cliff_is_an_open_stepped_notch(kit):
    """The turf is cut back far enough to read as a cliff, and the rock steps down to the border inside the notch."""
    g = kit[0]["Tile_Cliff_Inner_A"]["grid"]
    assert (g[13:, :7, -1] == 0).all()
    heights = (g > 0).sum(2)[np.arange(19, 9, -1), np.arange(10)]  # from the open corner along the diagonal
    assert (np.diff(heights) >= 0).all() and len(set(heights)) >= 5


def test_sides_of_bushes_and_boulders_are_broken_up(kit):
    for name, m in kit[0].items():
        limit = {"Bush_Round": 9, "Rock_Boulder": 16}.get(m["module"])
        if limit:
            assert gv.largest_flat(m["grid"])[0] <= limit, name
    wall = np.ones((8, 3, 8), np.int16)
    assert gv.largest_flat(wall)[0] == 64


def test_meshes_are_clean_and_small(kit):
    for name, m in kit[0].items():
        verts, quads, keys = gv.mesh_grid(m["grid"])
        edges = Counter(tuple(sorted((q[i], q[(i + 1) % 4]))) for q in quads for i in range(4))
        assert max(edges.values()) <= 2, f"{name}: an edge has 3+ faces"
        v = np.array(verts, float)[np.array(quads)]
        cross = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
        volume = (v[:, 0] * cross).sum() / 3                      # quads are planar rectangles
        assert volume == pytest.approx((m["grid"] > 0).sum()), f"{name}: open or inverted surface"
        assert 2 * len(quads) <= LIMITS[m["generator"]], f"{name}: {2 * len(quads)} triangles"
        assert max(keys) < 32 * gv.TONES
        assert not gv.cavities(m["grid"]).any(), f"{name}: sealed air pocket"


def test_diagonal_contacts_are_filled():
    g = np.zeros((3, 3, 3), np.int16); g[0, 0, 0] = g[1, 1, 0] = g[2, 1, 1] = 1
    s = gv.fill_diagonals(g) > 0
    for a, b in ((0, 1), (0, 2), (1, 2)):
        n_a, n_b, n_ab = gv.shift(s, a, 1, False), gv.shift(s, b, 1, False), gv.shift(gv.shift(s, a, 1, False), b, 1, False)
        assert not ((s & n_ab & ~n_a & ~n_b) | (~s & ~n_ab & n_a & n_b))[:2, :2].any()


def test_quarter_turn_moves_origin():
    g = np.zeros((4, 2, 1), np.int16); g[3, 0, 0] = 1
    r, o = gv.turned(g, (3.5, 0.5, 0.0), 1)
    assert r.shape == (2, 4, 1) and r[int(o[0]), int(o[1]), 0] == 1


@pytest.mark.blender
@pytest.mark.skipif(not config.find_tool("blender"), reason="Blender is not installed")
def test_blender_build(tmp_path, bp, kit):
    out = tmp_path / "kit.blend"
    r = blender.run("modeling/generate_voxel_environment.py", {"blueprint": str(BLUEPRINT), "out": str(out), "textures": str(tmp_path), "name": "Voxel_Forest",
                                                               "scene_out": str(tmp_path / "scene.blend")})
    assert out.exists() and (tmp_path / "scene.blend").exists() and (tmp_path / "Voxel_Forest_basecolor.png").exists()
    assert set(r["modules"]) == set(kit[0]) and r["scene_objects"] > len(sum(bp["scene"]["tiles"], []))
    assert r["triangles"] == sum(2 * len(gv.mesh_grid(m["grid"])[1]) for m in kit[0].values())
