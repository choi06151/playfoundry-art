# Visual QA

Verdict: **WARNING**
Reviewed by: visual-qa agent

The v3 failure is fixed: the Run skirt shows only fold shading, and the Run scythe is clear of the hood and visible from E and NE. All requested features are present and the six clips read as their names. Remaining: Death collapses into a hump from S, the scythe is lost or edge-on in several directions, the side-view hood is still boxy, a soft dark streak crosses the back of the cloak.

| Criterion | Score (0-5) |
|---|---|
| silhouette | 4 |
| style_match | 4 |
| readability | 3 |
| animation | 4 |

- **warning** (rigging-animator) Death S frames 4-8: the body reads as a round dark hump. `Sprites/4Direction/Grim_Reaper_Death.png`
- **warning** (rigging-animator) Dash SE frames 3-8: the scythe all but disappears into a flat cape blob. `Sprites/8Direction/Grim_Reaper_Dash.png`
- **warning** (rigging-animator) NW row, Idle/Walk/Run/Dash: the scythe is edge-on and reads as a staff. `Sprites/8Direction/Grim_Reaper_Run.png`
- **warning** (rigging-animator) Attack S frame 7 hides the scythe; N frames 2-3 edge-on. `Sprites/8Direction/Grim_Reaper_Attack.png`
- **warning** (rigging-animator) Death W frames 6-8: the body covers most of the shaft. `Sprites/8Direction/Grim_Reaper_Death.png`
- **warning** (artist-3d) Side view: the hood is still a boxy tube with a flat front. `Preview/views/side.png`
- **warning** (artist-3d) A soft diagonal dark streak crosses the cloak (preview shadow or baked texture, unchecked). `Preview/views/back.png`
- **info** (rigging-animator) Attack f12: blade seems to sit on top of the head. `Preview/animation_sheet.png`

## Images

- `Preview/animation_sheet.png`
- `Preview/model_sheet.png`
- `Preview/sprites/4Direction/sprite_sheet.png`
- `Preview/sprites/8Direction/sprite_sheet.png`
- `Preview/views/back.png`
- `Preview/views/front.png`
- `Preview/views/rig.png`
- `Preview/views/side.png`
- `Preview/views/three_quarter.png`
- `Preview/views/wireframe.png`
- 78 GIFs under `Preview/`
