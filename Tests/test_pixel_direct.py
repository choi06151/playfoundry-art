"""Pipeline A: 2D rig renderer, Ember Knight, clean_image and the Aseprite adapter."""
import copy, json
import numpy as np
import pytest
from artstudio import config
from artstudio.adapters import aseprite
from artstudio.pixel import direct, ops

KNIGHT = config.TEMPLATES / "PixelCharacters" / "Ember_Knight.json"
PROFILE = json.loads((config.ROOT / "StyleProfiles" / "default_3tone.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def knight():
    return direct.load_blueprint(KNIGHT)


@pytest.fixture(scope="module")
def result(knight):
    return direct.render(knight, PROFILE, 12)


def rows(img):
    return np.nonzero((img[..., 3] > 0).any(1))[0]


def test_shape_of_result(result):
    meta = result["meta"]
    assert meta["size"] == [64, 64] and meta["directions"] == ["E"]
    assert {c["clip"]: c["count"] for c in meta["clips"]} == {"Idle": 8, "Walk": 8, "Attack": 8}
    assert set(result["frames"]) == {(c["clip"], "E", i) for c in meta["clips"] for i in range(c["count"])}
    assert all(0 <= e["t"] <= 1 for c in meta["clips"] for e in c["events"])


def test_deterministic(knight, result):
    again = direct.render(copy.deepcopy(knight), PROFILE, 12, ["Walk"])
    assert len(again["frames"]) == 8
    assert all(np.array_equal(f, result["frames"][k]) for k, f in again["frames"].items())


def test_palette_and_alpha(result):
    assert len(result["palette"]) <= 12
    assert len(ops.colors(list(result["frames"].values()))) == len(result["palette"])
    for f in result["frames"].values():
        assert f.dtype == np.uint8 and f.shape == (64, 64, 4) and set(np.unique(f[..., 3])) <= {0, 255}


@pytest.mark.parametrize("limit", [6, 8])
def test_smaller_palette(knight, limit):
    assert len(direct.render(knight, PROFILE, limit, ["Idle"])["palette"]) <= limit


def test_palette_too_small(knight):
    with pytest.raises(direct.BlueprintError, match="cannot fit"):
        direct.render(knight, PROFILE, 3, ["Idle"])


def test_feet_stay_on_pivot_row(result):
    """The outline sits one row under the sole, the sole on the pivot row."""
    sole = 64 - 1 - int(result["meta"]["pivot_px"][1])
    for clip in ("Idle", "Walk"):
        assert {int(rows(f)[-1]) for (c, _, _), f in result["frames"].items() if c == clip} == {sole + 1}


def test_planted_foot_moves_at_constant_speed(knight):
    clip = knight["clips"]["Walk"]
    x = [direct.solve_pose(knight, clip, f)["foot_r"][0][0] for f in range(5)]
    assert np.allclose(np.diff(x), -3)


def test_nothing_floats_or_is_cut_off(result):
    for (clip, _, i), f in result["frames"].items():
        solid = f[..., 3] > 0
        assert not (solid[0].any() or solid[-1].any() or solid[:, 0].any() or solid[:, -1].any()), (clip, i)
        assert ops.components(solid)[1] == 1, (clip, i)


def test_character_height(result):
    h = [rows(f)[-1] - rows(f)[0] + 1 for (c, _, _), f in result["frames"].items() if c == "Idle"]
    assert 40 <= min(h) and max(h) <= 48


def test_sword_length_is_constant(knight):
    blade = next(p for p in knight["parts"] if p.get("id") == "blade")
    canvas = direct.Canvas(knight, {n: len(m["ramp"]) for n, m in knight["materials"].items()})
    lengths = []
    for clip in knight["clips"].values():
        for f in range(clip["frames"]):
            ys, xs = np.nonzero(canvas.strip(blade, direct.solve_pose(knight, clip, f))[0])
            pts = np.stack([xs, ys], 1)
            lengths.append(np.sqrt(((pts[:, None] - pts[None]) ** 2).sum(-1)).max())
    assert max(lengths) - min(lengths) <= 1.5


def test_mirror(knight, result):
    bp = copy.deepcopy(knight); bp["directions"] = ["E", "W"]
    r = direct.render(bp, PROFILE, 12, ["Idle"])
    assert r["meta"]["directions"] == ["E", "W"]
    assert np.array_equal(r["frames"]["Idle", "W", 3], result["frames"]["Idle", "E", 3][:, ::-1])
    bp["pivot"] = [30, 4]
    with pytest.raises(direct.BlueprintError, match="middle"):
        direct.render(bp, PROFILE, 12, ["Idle"])


def test_every_shape_draws():
    bp = {"schema": "artstudio/pixel_blueprint@1", "name": "Shapes", "size": [48, 32], "pivot": [24, 4],
          "materials": {"a": {"color": "#a05030"}, "b": {"color": "#3070a0"}},
          "bones": {"p": {"at": [-14, 10]}, "e": {"at": [0, 10], "angle": 20}, "c": {"at": [12, 4]}, "d": {"at": [18, 16]}},
          "parts": [{"shape": "polygon", "bone": "p", "points": [[-5, -5], [5, -5], [0, 6]], "material": "a"},
                    {"shape": "ellipse", "bone": "e", "r": [5, 7], "material": "b"},
                    {"shape": "capsule", "bone": "c", "to": "d", "r": [3, 2], "material": "a"}],
          "clips": {"Static": {"frames": 1, "fps": 1, "loop": False}}}
    r = direct.render(bp, PROFILE, 12)
    assert ops.components(r["frames"]["Static", "E", 0][..., 3] > 0)[1] == 3
    assert len(r["palette"]) == 7                           # outline and two full 3-tone ramps


def test_monotone_does_not_overshoot():
    keys = [[0, 0], [2, 0], [3, 5], [6, 5]]
    v = [direct.monotone(keys, t) for t in np.linspace(0, 6, 61)]
    assert min(v) >= 0 and max(v) <= 5 + 1e-9 and np.all(np.diff(v) >= -1e-9)
    assert direct.monotone([[0, 1], [4, 3]], 8, 8) == pytest.approx(1)


@pytest.mark.parametrize("change, message", [
    (lambda b: b.pop("bones"), "bones"),
    (lambda b: b["bones"]["head"].update(parent="neck"), "neck"),
    (lambda b: b["bones"]["pelvis"].update(parent="torso"), "loop"),
    (lambda b: b["stamps"]["fist"]["rows"].append("??"), "\\?"),
    (lambda b: b["clips"]["Idle"]["keys"].update({"tail.x": [[0, 0]]}), "tail"),
    (lambda b: b["clips"]["Idle"].update(speed=2), "speed"),
])
def test_bad_blueprints_are_rejected(knight, change, message):
    bp = copy.deepcopy(knight); change(bp)
    with pytest.raises(direct.BlueprintError, match=message):
        direct.validate(bp)


def test_unreachable_limb_is_reported(knight):
    bp = copy.deepcopy(knight); bp["clips"]["Idle"]["keys"]["foot_r.x"] = [[0, -30]]
    with pytest.raises(direct.BlueprintError, match="reaches"):
        direct.render(bp, PROFILE, 12, ["Idle"])


def test_clean_image():
    rng = np.random.default_rng(1)
    yy, xx = np.mgrid[0:300, 0:260]
    img = np.full((300, 260, 3), 235.0)
    body = ((xx - 90) / 50) ** 2 + ((yy - 150) / 100) ** 2 < 1
    img[body] = (200, 60, 50)
    img[body & (xx > 100)] = (120, 30, 50)
    img[((xx - 80) / 12) ** 2 + ((yy - 100) / 12) ** 2 < 1] = 235      # background-coloured detail must survive
    img[5:8, 200:203] = 0                                              # dust
    img = np.clip(img + rng.normal(0, 3, img.shape), 0, 255).astype(np.uint8)
    out = direct.clean_image(img, (48, 48), 8, PROFILE)
    assert out.shape == (48, 48, 4) and set(np.unique(out[..., 3])) == {0, 255}
    assert len(ops.colors(out)) <= 8
    solid = out[..., 3] > 0
    ys, xs = np.nonzero(solid)
    assert ops.components(solid)[1] == 1 and ys.max() == 46 and ys.min() == 1
    assert abs((xs.min() + xs.max()) / 2 - 23.5) <= 0.5
    assert (out[solid][:, :3] > 215).all(1).any()
    assert np.array_equal(out, direct.clean_image(img, (48, 48), 8, PROFILE))
    with pytest.raises(ValueError, match="nothing left"):
        direct.clean_image(np.full((20, 20, 3), 90, np.uint8), (16, 16), 8, PROFILE)


@pytest.mark.skipif(not config.find_tool("aseprite"), reason="Aseprite is not installed")
def test_aseprite_roundtrip(result, tmp_path):
    out = tmp_path / "한글 폴더 with space" / "불꽃 기사.aseprite"
    r = aseprite.export(result["frames"], result["palette"], result["meta"], out)
    assert r["verified"] and out.stat().st_size > 1000 and r["frames"] == 24 and r["tags"] == ["Idle", "Walk", "Attack"]


def test_aseprite_missing_is_skipped(result, monkeypatch, tmp_path):
    monkeypatch.setattr(config, "find_tool", lambda name: None)
    assert "Aseprite" in aseprite.export(result["frames"], result["palette"], result["meta"], tmp_path / "a.aseprite")["skipped"]
