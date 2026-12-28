# 입출력 규격

원본은 `Schemas/*.schema.json`(JSON Schema 2020-12)입니다. `artstudio schemas`가 전부 출력합니다. 이 문서와 다르면 스키마가 맞습니다.

| 스키마 | 방향 | 파일 |
|---|---|---|
| `asset_spec` | 입력 | `Specs/*.json`, 패키지의 `asset_spec.json` |
| `pixel_blueprint`, `voxel_blueprint` | 입력 | `Templates/PixelCharacters`, `Templates/Environment` |
| `asset_record` | 출력 | `Metadata/asset_record.json` |
| `import_manifest` | 출력 | `Metadata/import.json` |
| `sprites` | 출력 | `Sprites/<세트>/sprites.json` |
| `qa_report` | 출력 | `QA/technical_report.json` |
| `visual_verdict` | 입력과 출력 | `QA/visual_verdict.json` |

## 명세 (`asset_spec`)

필수는 `asset_name`, `asset_type`, `pipeline` 셋입니다.

| 필드 | 값 | 기본값 |
|---|---|---|
| `asset_name` | `Pascal_Snake` ASCII | 필수 |
| `asset_type` | character, creature, weapon, prop, environment, pixel_character | 필수 |
| `pipeline` | 3D, 2D, 3D+2D | 필수 |
| `description` | 눈으로 확인할 수 있는 특징. 검수 기준이 됩니다 | 빈 문자열 |
| `style_profile` | `StyleProfiles/`의 파일 이름 | default_3tone |
| `source.method` | blueprint, voxel, import, ai3d, pixel_blueprint, image | 종류에 따라 |
| `source.blueprint` / `source.input` | 프로젝트 기준 경로 | 이름이 같은 템플릿 |
| `model.polygon_budget` | LOD0 삼각형 수 | 캐릭터 10000, 생물 8000, 무기 2000 (모바일은 절반 안팎) |
| `model.texture_resolution`, `lod_count`, `height` | 픽셀, LOD0 이후 단계 수, m | 1024 / 2 / 블루프린트 값 |
| `rig.type` | none, humanoid, quadruped, floating, mechanical, simple | 종류에 따라 |
| `animations` | 클립 이름 목록 | 종류에 따라 |
| `animation.preset`, `fps`, `root_motion` | 템플릿 폴더, 30, 이동을 담을 클립 | |
| `pixel_art.resolution`, `directions`, `view` | [64, 64], 8 또는 [4, 8], quarter | |
| `pixel_art.palette_limit`, `outline_width`, `frames_per_clip`, `pixels_per_unit` | 12, 1, 8, 32 | |
| `export_formats` | FBX, GLB, PNG, ASEPRITE | 종류에 따라 |

채워진 기본값은 `decisions`에 이유와 함께 기록됩니다.

## 결과 기록 (`asset_record`)

| 필드 | 뜻 |
|---|---|
| `asset_id` | UUID. 버전이 올라가도 같습니다 |
| `version`, `created`, `job_id` | 버전 번호, UTC 시각, 만든 작업 |
| `studio`, `tools` | 만든 프로그램과 Blender 버전 |
| `spec`, `spec_hash` | 모든 생성 설정과 입력 해시. 같으면 다시 만들지 않습니다 |
| `files[]` | 패키지 기준 상대 경로, SHA-256, 크기 |
| `qa` | technical, visual 판정, 판정한 주체, 경고 |
| `state`, `cost`, `seconds`, `license` | 상태, 비용, 걸린 시간, 출처에 따른 권리 |

## 문제 하나의 형식

```json
{"code": "ANIM_GROUND_PENETRATION", "severity": "error", "area": "animation", "owner": "rigging-animator",
 "message": "Death: the mesh goes 19.0 cm below the ground (part 'skirt', frame 38)", "data": {"clip": "Death", "frame": 38}}
```

`error`는 막고, `warning`은 판단이 필요하고, `info`는 참고입니다. `code`는 바뀌지 않으므로 프로그램에서 이 값으로 분기하세요.

## 좌표와 단위

- Blender 원본은 m, Z가 위, 앞이 -Y. FBX는 Unity에서 +Z가 앞이 됩니다.
- `import.json`의 이벤트 시간은 초, `height`는 무기를 포함한 LOD0의 높이(m)입니다.
- `sprites.json`의 칸 좌표는 왼쪽 위 기준, `pivot`은 왼쪽 아래 기준 0~1입니다.
