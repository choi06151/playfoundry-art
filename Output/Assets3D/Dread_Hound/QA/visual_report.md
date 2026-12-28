# Visual QA

Verdict: **WARNING**
Reviewed by: visual-qa agent

v2 is a clear improvement: the shoulder/rib tangle is gone, S sprites show two horns and orange eyes, Death in E and NE no longer reads as a crouch, Attack shows an open jaw from the front. Still noticeable: the final Death pose holds stiff legs in the air, and the N Attack strike frames turn the head into a cone hat. Judged from sampled frames, not playback.

| Criterion | Score (0-5) |
|---|---|
| silhouette | 4 |
| style_match | 4 |
| readability | 4 |
| animation | 4 |

- **warning** (rigging-animator) Death f27-f48: legs stay stiff and the upper pair hangs in the air; W and SW sprites show paws sticking up like a toppled toy. `Preview/animation_sheet.png`
- **warning** (rigging-animator) Attack N frames 4-5: raised head and swept horns merge into a flat triangle, like a cone hat. `Sprites/8Direction/Dread_Hound_Attack.png`
- **info** (rigging-animator) Attack S: the lunge is still weak from the front. `Sprites/8Direction/Dread_Hound_Attack.png`
- **info** (rigging-animator) Death E frames 5-8: dark low-contrast mass with an upright horn; reads as lying prone. Acceptable. `Sprites/8Direction/Dread_Hound_Death.png`
- **info** (rigging-animator) Death f27-f48: eyes and tongue stay lit on the corpse. `Preview/animation_sheet.png`
- **info** (artist-3d) Three-quarter rest view: the glowing tongue is cut into orange blocks by the teeth. `Preview/views/three_quarter.png`
- **info** (artist-3d) Back view: rib ends stand out beside the hips like small prongs. `Preview/views/back.png`
- **info** (pixel-artist) Walk SPRITE_FOOT_JITTER comes from paws stepping toward the camera; unlikely to be noticed. `Sprites/8Direction/Dread_Hound_Walk.png`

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
