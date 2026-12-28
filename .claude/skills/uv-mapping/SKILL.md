---
name: uv-mapping
description: UV를 자동으로 펴고 겹침과 활용률을 검사한다. 텍스처를 굽기 전, UV_* 문제가 났을 때 사용.
---

# Uv Mapping

## 목적

겹치지 않고 여백이 충분한 UV를 만든다.

## 적용 조건

새 모델의 텍스처 단계. `UV_OVERLAP`, `UV_MISSING`, `UV_OUT_OF_RANGE`가 났을 때.

## 필요한 입력

정리된 메시, 텍스처 해상도.

## 필요한 도구

Blender Smart UV Project.

## 작업 절차

1. 일반 에셋은 텍스처 단계가 알아서 편다. 따로 할 일이 없다.
2. 겹침이 나오면 `uv_angle`을 60에서 45, 30으로 줄이고 `margin_px`를 6으로 올린다. 자동 보정도 같은 순서다.
3. 복셀은 팔레트 텍스처의 같은 칸을 여러 면이 쓰므로 겹침이 정상이다. `uv_overlap_ok`로 검증한다.
4. 외부 모델의 UV를 지키려면 `unwrap: false`.

## 품질 기준

겹침 0.5% 이하. 사용 면적 30% 이상. 0~1 범위 안.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `UV_LOW_COVERAGE` 정보 | 가늘고 긴 부품이 많을 때 나온다. 해상도가 모자라 보일 때만 고친다. |
| 경계에 줄이 보임 | 밉맵에서 옆 섬의 색이 번진다. `margin_px`를 해상도 1024 기준 6 이상으로. |
| `UV_ZERO_AREA` | 넓이 없는 면이다. mesh-cleanup을 먼저 한다. |

## 관련 Script

`Scripts/materials/bake_textures.py`, `Scripts/validation/validate_asset.py`

## 사용 예제

```python
from artstudio.adapters import blender
blender.run("materials/bake_textures.py", {"input": "Workspace/clean/model.blend", "out": "Workspace/tex/model.blend", "textures": "Workspace/tex/Textures", "name": "Model", "size": 1024, "uv_angle": 45, "margin_px": 6})
```
