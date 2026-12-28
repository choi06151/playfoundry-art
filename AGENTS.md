# AI Game Art Studio: shared agent rules

Every agent reads this file first. Role files in `.claude/agents/` add only what is specific to the role.

## Ground rules
1. Use the CLI (`uv run artstudio ...`) or an existing script before writing code. If a script nearly fits, extend it.
2. Every hand-off is a file that matches a schema in `Schemas/`. Pass paths, not prose.
3. Never report work as done without running it. Quote the QA verdict you got. A FAIL stays a FAIL.
4. Technical QA is a script. Visual QA is somebody looking at the rendered images. Neither replaces the other.
5. One writer per `.blend`: work in your job's folder under `Workspace/Jobs/<job>/`. Never write into another job.
6. Never delete or overwrite user files. Generated output goes to `Output/`, scratch to `Workspace/`.
7. No paid API calls, installs or global settings changes without the user's explicit approval.
8. Stop after the retry limit in `Config/studio.toml` and mark the job Needs Review.

## Conventions
- Units: metres, Z up in Blender. Assets face -Y; their left side is +X. Names: `Pascal_Snake`, ASCII.
- Bones: `Left*`/`Right*` prefixes, `Root` at the origin. `CTRL_`/`POLE_` bones are never exported.
- Direction names say where the asset faces on screen: S looks at the camera, W faces screen left.
- Pose rotations are `[pitch, roll, yaw]` in character axes; `Right*` values are mirrored (see `Scripts/animation/pose_engine.py`).

## Map
| Need | Where |
|---|---|
| Shapes, characters, weapons as data | `Templates/**` blueprints, built by `Scripts/modeling/build_blueprint.py` |
| Rigs, motion | `Templates/Rigs`, `Templates/Animations/<preset>/<Clip>.json` |
| Pixel operations | `artstudio/pixel/` |
| Style | `StyleProfiles/*.json` |
| Data contracts | `Schemas/*.schema.json` |
| How-to per task | `.claude/skills/<name>/SKILL.md` |
