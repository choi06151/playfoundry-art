---
name: lod-generation
description: 거리별 저폴리 단계(LOD)를 만들고 엔진에서 확인한다. 3D 에셋을 게임에 많이 배치하거나 LOD_* 오류가 났을 때 사용.
---

# Lod Generation

## 목적

멀리 있는 에셋의 비용을 단계마다 절반으로 줄인다.

## 적용 조건

캐릭터와 생물은 2단계, 무기와 소품은 1단계가 기본. 복셀은 만들지 않는다.

## 필요한 입력

완성된 LOD0, 단계 수.

## 필요한 도구

Blender 데시메이트. 스킨 가중치와 UV가 유지된다.

## 작업 절차

1. 명세 `model.lod_count`를 정한다.
2. 생성하면 `<이름>_LOD1`, `_LOD2`가 같은 FBX와 GLB에 들어간다.
3. `QA/technical_report.json`의 `metrics.validate.lods`에서 단계별 삼각형을 확인한다.
4. Unity 검증에서 `lod_group`이 단계 수와 삼각형 수를 다시 확인한다.

## 품질 기준

단계마다 삼각형이 줄어든다. LOD1을 LOD0 옆에 두고 게임 거리에서 봐도 실루엣이 같다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 내보낸 삼각형이 2개 모자람 | 데시메이트가 넓이 없는 면을 남겨서다. 지금은 LOD마다 정리한다. |
| 복셀 LOD가 뭉개짐 | `lod_count: 0`. |
| LOD2에서 손이 사라짐 | `ratio`를 0.6으로 올리거나 단계 수를 줄인다. |

## 관련 Script

`Scripts/modeling/generate_lod.py`

## 사용 예제

```python
from artstudio.adapters import blender
print(blender.run("modeling/generate_lod.py", {"input": "Workspace/a.blend", "out": "Workspace/a_lod.blend", "lod_count": 2, "ratio": 0.5}))
```
