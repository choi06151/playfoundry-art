"""Spec, jobs, pipeline control flow, sprite QA, agents and MCP. No Blender needed."""
import json, os, re, subprocess, sys, threading, time
from pathlib import Path
import jsonschema, numpy as np, pytest
from artstudio import agents, api, cli, config, jobs, mcp_server, package, pipeline, spec as specs
from artstudio.adapters.blender import ToolError
from artstudio.pixel import ops
from artstudio.qa import sprite

KNIGHT = config.ROOT / "Tests/data/pixel_knight_spec.json"   # a frozen copy, so editing the real asset cannot break these tests


# ---------------------------------------------------------------- spec
def test_defaults_are_filled_and_recorded():
    s = specs.resolve({"asset_name": "Grim_Reaper", "asset_type": "character", "pipeline": "3D"})
    assert s["model"]["polygon_budget"] == 10000 and s["source"]["blueprint"].endswith("Grim_Reaper.json")
    assert {"model", "source.blueprint"} <= {d["field"] for d in s["decisions"]}


@pytest.mark.parametrize("bad", [{"asset_name": "grim reaper", "asset_type": "character", "pipeline": "3D"}, {"asset_name": "A", "asset_type": "x", "pipeline": "3D"},
                                 {"asset_name": "A", "asset_type": "weapon", "pipeline": "3D", "typo": 1}, {"asset_name": "No_Such", "asset_type": "weapon", "pipeline": "3D"},
                                 {"asset_name": "Stylized_Sword", "asset_type": "weapon", "pipeline": "3D", "animations": ["Idle"]}])
def test_bad_specs_are_refused(bad):
    with pytest.raises(specs.SpecError):
        specs.resolve(bad)


def test_every_shipped_spec_resolves_without_gaps():
    for f in sorted((config.ROOT / "Specs").glob("*.json")):
        assert api.plan(f)["gaps"] == [], f.name


# ---------------------------------------------------------------- jobs
def test_lock_is_exclusive_and_reclaims_dead_owners(tmp_path):
    target = tmp_path / "a.blend"
    with jobs.lock(target):
        with pytest.raises(TimeoutError):
            with jobs.lock(target, timeout=0.2):
                pass
    dead = subprocess.Popen([sys.executable, "-c", ""]); dead.wait()
    Path(f"{target}.lock").write_text(str(dead.pid))
    with jobs.lock(target, timeout=2):
        pass
    assert not Path(f"{target}.lock").exists()


def test_lock_survives_many_waiting_processes(tmp_path):
    code = "import sys; from pathlib import Path; from artstudio.jobs import lock\nfor _ in range(25):\n    with lock(Path(sys.argv[1])):\n        f = Path(sys.argv[2]); f.write_text(str(int(f.read_text()) + 1))"
    counter = tmp_path / "n"; counter.write_text("0")
    ps = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path / "x"), str(counter)], stderr=subprocess.PIPE, text=True) for _ in range(4)]
    assert not [e for p in ps if (e := p.communicate(timeout=60)[1])]
    assert counter.read_text() == "100"


def fake(monkeypatch, stages):
    monkeypatch.setattr(pipeline, "build_plan", lambda spec: stages)
    monkeypatch.setattr(pipeline, "preflight", lambda spec: [])
    monkeypatch.setattr(package, "assemble", lambda runner: {"path": "x", "version": 1, "asset_id": "x", "qa": {"visual": "PASS", "technical": "PASS"}})
    monkeypatch.setattr(pipeline.time, "sleep", lambda s: None)


def test_failure_then_resume_reuses_finished_stages(studio, monkeypatch):
    calls = []
    def a(ctx, out, p): calls.append("a"); return {}
    def b(ctx, out, p):
        calls.append("b")
        if calls.count("b") <= 2: raise ToolError("tool crashed")
        return {}
    fake(monkeypatch, [pipeline.Stage("a", "x", a), pipeline.Stage("b", "x", b, ("a",))])
    r = api.generate(KNIGHT)
    assert r["state"] == "Failed" and "tool crashed" in r["error"] and calls == ["a", "b", "b"]       # one retry, then an honest failure
    r = api.resume(r["job_id"])
    assert r["state"] == "Completed" and calls == ["a", "b", "b", "b"] and r["stages"]["a"]["cached"]


def test_programming_errors_are_not_retried(studio, monkeypatch):
    calls = []
    def a(ctx, out, p): calls.append(1); raise KeyError("bug")
    fake(monkeypatch, [pipeline.Stage("a", "x", a)])
    assert api.generate(KNIGHT)["state"] == "Failed" and len(calls) == 1


def test_cancel_stops_before_the_next_stage(studio, monkeypatch):
    def a(ctx, out, p): api.cancel(ctx.job.id); return {}
    ran = []
    fake(monkeypatch, [pipeline.Stage("a", "x", a), pipeline.Stage("b", "x", lambda c, o, p: ran.append(1) or {}, ("a",))])
    r = api.generate(KNIGHT)
    assert r["state"] == "Cancelled" and not ran
    assert api.resume(r["job_id"])["state"] == "Completed" and ran


def gate(verdict_for):
    """A model stage whose QA verdict depends on the repair parameters."""
    issue = lambda n: {"code": "MESH_OVER_BUDGET", "severity": "error", "area": "mesh", "owner": "artist-3d", "message": "too many", "data": {"budget": 10, "triangles": n}}
    count = []
    def check(ctx, out, p):
        count.append(1); bad = verdict_for(ctx.results["lod"], len(count))
        return {"verdict": "FAIL" if bad else "PASS", "issues": [issue(bad)] if bad else [], "metrics": {}}
    return [pipeline.Stage("lod", "artist-3d", lambda c, o, p: p), pipeline.Stage("validate", "technical-qa", check, ("lod",))], count


def test_repair_changes_parameters_and_passes(studio, monkeypatch):
    stages, count = gate(lambda lod, n: 0 if lod.get("budget") else 99)
    fake(monkeypatch, stages)
    r = api.generate(KNIGHT)
    assert r["state"] == "Completed" and [x["code"] for x in r["repairs"]] == ["MESH_OVER_BUDGET"] and len(count) == 2


def test_useless_repair_ends_in_needs_review(studio, monkeypatch):
    stages, count = gate(lambda lod, n: 99)
    fake(monkeypatch, stages)
    r = api.generate(KNIGHT)
    assert r["state"] == "Needs Review" and "changed nothing" in r["error"] and len(count) == 2 and not r["package"]


def test_repair_rounds_are_bounded(studio, monkeypatch):
    fake(monkeypatch, gate(lambda lod, n: 99 + n)[0])
    def endless(issues, overrides, spec):
        overrides["lod"] = {"n": overrides.get("lod", {}).get("n", 0) + 1}
        return [{"code": "X", "agent": "artist-3d", "stage": "lod", "action": "again"}]
    monkeypatch.setattr(pipeline, "repair_rules", endless)
    r = api.generate(KNIGHT)
    assert r["state"] == "Needs Review" and "limit" in r["error"] and len(r["repairs"]) == config.settings()["limits"]["max_repair_attempts"]


def test_event_hook_receives_events_and_cannot_break_a_job(studio, monkeypatch):
    seen, real = [], config.settings()
    module = type(sys)("fake_core"); module.good = seen.append; module.bad = lambda e: 1 / 0
    monkeypatch.setitem(sys.modules, "fake_core", module)
    for hook in ("fake_core:good", "fake_core:bad", "missing_module:x"):
        monkeypatch.setattr(config, "settings", lambda h=hook: {**real, "integration": {"event_hook": h}})
        jobs.Job.create(specs.load(KNIGHT))
    assert seen and seen[0]["message"] == "created" and "ZeroDivisionError" in (config.LOGS / "integration_errors.log").read_text(encoding="utf-8")


# ---------------------------------------------------------------- the 2D route end to end, versions and review
def test_pixel_asset_package_versions_and_review(studio):
    r = api.generate(KNIGHT)
    assert r["state"] == "Needs Review" and r["package"]["qa"] == {"technical": "PASS", "visual": "PENDING", "visual_by": None, "warnings": r["package"]["qa"]["warnings"]}
    root = Path(r["package"]["path"])
    jsonschema.validate(json.loads((root / "Metadata/asset_record.json").read_text(encoding="utf-8")), package.schema("asset_record"))
    assert api.validate(root)["verdict"] == "PASS"
    again = api.generate(KNIGHT)
    assert again["package"].get("unchanged") and again["package"]["version"] == 1 and all(s["cached"] for s in again["stages"].values())
    bad = {"verdict": "FAIL", "summary": "legs", "scores": {"silhouette": 1, "style_match": 1, "readability": 1, "animation": 1}, "issues": []}
    assert api.review(r["job_id"], bad)["state"] == "Needs Review"
    assert api.review(r["job_id"], {**bad, "verdict": "PASS"})["state"] == "Completed"
    s = json.loads(KNIGHT.read_text(encoding="utf-8")); s["pixel_art"]["palette_limit"] = 10
    new = api.generate(s)
    assert new["package"]["version"] == 2 and new["package"]["asset_id"] == r["package"]["asset_id"] and (config.OUTPUT / "Versions/Ember_Knight/v1").exists()
    api.review(r["job_id"], bad)                             # a verdict on the old job must not touch the new version
    assert api.list_assets()[0]["qa"]["visual"] == "PENDING"
    assert json.loads((config.OUTPUT / "Versions/Ember_Knight/v1/Metadata/asset_record.json").read_text(encoding="utf-8"))["qa"]["visual"] == "FAIL"
    (Path(new["package"]["path"]) / "README.md").write_text("edited", encoding="utf-8")
    assert api.validate(new["package"]["path"])["changed_files"] == ["README.md"]


def test_foreign_folder_is_never_overwritten(studio):
    mine = config.OUTPUT / "Assets2D/Ember_Knight"; mine.mkdir(parents=True); (mine / "note.txt").write_text("user file")
    r = api.generate(KNIGHT)
    assert r["state"] == "Failed" and "was not made by this studio" in r["error"] and (mine / "note.txt").read_text() == "user file"


# ---------------------------------------------------------------- sprite QA finds injected defects
@pytest.fixture
def sprites(studio):
    return Path(api.generate(KNIGHT)["package"]["path"]) / "Sprites/1Direction/sprites.json"


def edit(sprites, clip, fn):
    f = sprites.parent / f"Ember_Knight_{clip}.png"; img = ops.load(f).copy(); fn(img); ops.save(img, f)
    return {i["code"] for i in sprite.check(sprites, 12)["issues"]}


def test_sprite_defects_are_reported(sprites):
    assert sprite.check(sprites, 12)["verdict"] == "PASS"
    def soft(a): a[30, 30] = (200, 10, 10, 128)
    assert {"SPRITE_SOFT_ALPHA", "SPRITE_ATLAS"} <= edit(sprites, "Idle", soft)
    def stray(a): a[30, 30] = (1, 255, 1, 255)
    assert {"SPRITE_STRAY_COLOR", "SPRITE_PALETTE"} <= edit(sprites, "Idle", stray)
    def border(a): a[10:14, 0] = a[30, 30]
    assert "SPRITE_CLIPPED" in edit(sprites, "Idle", border)
    def blank(a): a[:, 64:128] = 0
    assert "SPRITE_BLANK" in edit(sprites, "Walk", blank)


def test_missing_outline_is_reported_outside_effect_frames(sprites):
    line = ops.hex_rgb(sprite.check(sprites, 12)["metrics"]["outline"]["color"])
    fire = ops.hex_rgb(next(f for f in json.loads(sprites.read_text())["frames"] if "fx_colors" in f)["fx_colors"][0])
    def recolor(a): a[(a[..., :3] == line).all(-1) & (a[..., 3] > 0), :3] = fire
    assert "SPRITE_OUTLINE" in edit(sprites, "Idle", recolor)


# ---------------------------------------------------------------- headless agents through a stand-in CLI
@pytest.fixture
def fake_claude(tmp_path, monkeypatch):
    def install(reply):
        script = tmp_path / "claude.py"
        script.write_text(f"import json,sys\nopen({str(tmp_path / 'call.json')!r},'w').write(json.dumps({{'argv':sys.argv[1:],'prompt':sys.stdin.read()}}))\nprint({json.dumps(reply)!r})")
        exe = tmp_path / ("claude.cmd" if os.name == "nt" else "claude")
        exe.write_text(f'@"{sys.executable}" "{script}" %*' if os.name == "nt" else f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"'); exe.chmod(0o755)
        monkeypatch.setenv("ARTSTUDIO_CLAUDE", str(exe))
        return lambda: json.loads((tmp_path / "call.json").read_text())
    return install


def test_agent_verdict_and_cost_are_recorded(studio, fake_claude):
    r = api.generate(KNIGHT)
    v = {"verdict": "WARNING", "summary": "short legs", "scores": {"silhouette": 4, "style_match": 4, "readability": 4, "animation": 3}, "issues": []}
    call = fake_claude({"is_error": False, "structured_output": v, "total_cost_usd": 0.05, "duration_ms": 1000, "usage": {"input_tokens": 10, "output_tokens": 5}})
    out = agents.visual_review(r["job_id"])
    argv = call()["argv"]
    assert out["state"] == "Completed" and out["cost"]["agent_usd"] == 0.05 and out["cost"]["output_tokens"] == 5
    assert argv[argv.index("--agent") + 1] == "visual-qa" and "--max-budget-usd" in argv and argv[argv.index("--tools") + 1] == "Read,Glob,Grep"


def test_agent_errors_do_not_become_verdicts(studio, fake_claude):
    r = api.generate(KNIGHT)
    fake_claude({"is_error": True, "subtype": "error_max_budget_usd", "result": ""})
    with pytest.raises(agents.AgentError):
        agents.visual_review(r["job_id"])
    assert api.status(r["job_id"])["package"]["qa"]["visual"] == "PENDING"


def test_request_reports_its_cost(studio, fake_claude):
    fake_claude({"is_error": False, "structured_output": {"spec_path": "", "job_ids": ["ghost"], "summary": "", "unverified": []}, "total_cost_usd": 1.5, "usage": {"output_tokens": 7}})
    r = agents.request("a sword")
    assert r["cost"]["agent_usd"] == 1.5 and r["ok"] is False and r["claimed_but_missing"] == ["ghost"]


def test_paid_generation_needs_every_lock(studio, monkeypatch):
    from artstudio.adapters import ai3d
    monkeypatch.setenv("MESHY_API_KEY", "x")
    with pytest.raises(Exception, match="(?i)paid|cost|allow"):
        ai3d.generate("meshy", specs.load(config.ROOT / "Specs/Stylized_Sword.json"), studio, False)
    with pytest.raises(Exception, match="(?i)cost|max_api"):
        ai3d.generate("meshy", specs.load(config.ROOT / "Specs/Stylized_Sword.json"), studio, True)


# ---------------------------------------------------------------- interfaces
def test_mcp_tools_match_their_functions():
    import inspect
    for name, (fn, _, props, required, _) in mcp_server.TOOLS.items():
        sig = inspect.signature(fn).parameters
        assert set(props) <= set(sig), name
        assert {k for k, p in sig.items() if p.default is p.empty and p.kind is not p.VAR_KEYWORD} == set(required), name


def test_mcp_protocol():
    ask = lambda method, **params: mcp_server.handle({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})
    assert ask("initialize", protocolVersion="2024-11-05")["result"]["protocolVersion"] == "2024-11-05"
    assert mcp_server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert ask("nope")["error"]["code"] == -32601
    assert ask("tools/call", name="plan_asset", arguments={"spec": str(KNIGHT)})["result"]["structuredContent"]["gaps"] == []
    assert ask("tools/call", name="plan_asset", arguments={"wrong": 1})["result"]["isError"]


def test_agents_cannot_sign_as_the_user(studio, monkeypatch, tmp_path):
    job = api.generate(KNIGHT)["job_id"]
    v = tmp_path / "v.json"; v.write_text(json.dumps({"verdict": "PASS", "summary": "s", "scores": dict.fromkeys(("silhouette", "style_match", "readability", "animation"), 4), "issues": []}))
    assert cli.main(["review", job, "--verdict-file", str(v)]) == 2
    monkeypatch.setenv("ARTSTUDIO_AGENT_DEPTH", "1")
    assert cli.main(["review", job, "--approve", "fine"]) == 2 and api.status(job)["package"]["qa"]["visual"] == "PENDING"
    assert cli.main(["review", job, "--verdict-file", str(v), "--by", "visual-qa agent"]) == 0
    assert api.status(job)["package"]["qa"]["visual_by"] == "visual-qa agent"


def test_exit_codes(studio, monkeypatch, capsys):
    assert cli.main(["plan", "--spec", "missing.json"]) == 2
    assert cli.main(["generate", "--spec", str(KNIGHT)]) == 3
    monkeypatch.setattr(sprite, "check", lambda *a, **k: {"verdict": "FAIL", "issues": [{"code": "X", "severity": "error", "area": "sprite", "owner": "pixel-artist", "message": "m", "data": {}}], "metrics": {}})
    s = studio / "s.json"; s.write_text(json.dumps({**json.loads(KNIGHT.read_text(encoding="utf-8")), "seed": 9}), encoding="utf-8")
    monkeypatch.setattr(pipeline, "CACHE", lambda: studio / "OtherCache")
    assert cli.main(["generate", "--spec", str(s)]) == 4


def test_manifest_matches_the_code():
    m, commands = api.manifest(), next(a for a in cli.parser()._actions if a.dest == "cmd").choices
    from artstudio import __version__
    assert m["version"] == __version__ and set(m["interfaces"]["mcp"]["tools"]) == set(mcp_server.TOOLS)
    assert set(m["interfaces"]["cli"]["commands"]) == {c for c in commands if not c.startswith("_")}
    for name in m["schemas"].values():
        assert (config.ROOT / name).is_file(), name
    for c in m["capabilities"]:
        assert c["status"] in ("verified", "partial", "untested", "blocked"), c["id"]


def test_skills_have_every_section_and_real_references():
    need = ["목적", "적용 조건", "필요한 입력", "필요한 도구", "작업 절차", "품질 기준", "실패 사례", "관련 Script", "사용 예제"]
    files = sorted((config.ROOT / ".claude/skills").glob("*/SKILL.md"))
    assert len(files) >= 43
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert re.match(rf"---\nname: {f.parent.name}\ndescription: .+\n---\n", text), f.parent.name
        assert not [n for n in need if f"## {n}" not in text], f.parent.name
        for ref in re.findall(r"`((?:Scripts|artstudio|Schemas|Templates|StyleProfiles|Specs|Config|Adapters|Docs|Tests)/[\w./-]+)`", text):
            assert (config.ROOT / ref).exists(), f"{f.parent.name}: {ref}"


def test_no_machine_paths_or_secrets_in_shipped_files():
    bad = re.compile(r"[A-Z]:[\\/]Users[\\/](?!Public)\w+|sk-[A-Za-z0-9]{20,}|msy_[A-Za-z0-9]{10,}|tsk_[A-Za-z0-9]{10,}")
    for folder in ("artstudio", "Scripts", "Schemas", "Templates", "StyleProfiles", "Specs", "Config", "Adapters", ".claude/skills", ".claude/agents", "Docs"):
        for f in (config.ROOT / folder).rglob("*"):
            if f.is_file() and f.suffix in (".py", ".json", ".toml", ".md", ".cs"):
                assert not bad.search(f.read_text(encoding="utf-8", errors="replace")), f
