---
name: mesh-cleanup
description: 중복 정점, 뒤집힌 노멀, 비다양체 모서리, 떠 있는 정점을 정리한다. 외부 모델을 받았거나 MESH_* 오류가 났을 때 사용.
---

# Mesh Cleanup

## 목적

엔진과 리깅이 문제없이 받아들이는 메시로 만든다.

## 적용 조건

FBX, GLB, OBJ를 가져왔을 때. AI가 만든 메시. 기술 QA의 메시 오류.

## 필요한 입력

모델 파일(.blend .fbx .glb .obj .stl .ply).

## 필요한 도구

Blender.

## 작업 절차

1. `artstudio validate --input <파일>`로 무엇이 문제인지 먼저 본다.
2. `cleanup_mesh.py`를 실행한다. 여러 조각이면 `join`, 키를 맞추려면 `height`를 준다.
3. `MESH_NONMANIFOLD`가 남으면 `aggressive: true`로 3면 공유 모서리를 떼어 낸다.
4. 다시 검증하고 렌더를 본다. 숫자가 0이 되어도 구멍이 생겼을 수 있다.

## 품질 기준

`MESH_LOOSE`, `MESH_DEGENERATE`, `MESH_NONMANIFOLD`, `MESH_NORMALS`, `MESH_INVERTED`가 0. 겉모양이 그대로다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 얇은 부품이 사라짐 | `merge_distance`가 크다. 기본 0.00005m로 되돌린다. |
| 열린 면이 뒤집혀 보임 | 닫히지 않은 껍데기는 원래 방향을 유지한다. 망토 같은 천은 두께를 주거나 양면 재질을 쓴다. |
| 스케일 오류(`MESH_UNAPPLIED_SCALE`) | 정리 단계가 적용한다. 리깅된 파일이면 리깅 전 파일로 돌아간다. |

## 관련 Script

`Scripts/modeling/cleanup_mesh.py`, `Scripts/validation/validate_asset.py`

## 사용 예제

```python
from artstudio.adapters import blender
blender.run("modeling/cleanup_mesh.py", {"input": "Workspace/in.glb", "out": "Workspace/clean/model.blend", "name": "Model", "join": True, "height": 1.8, "aggressive": True})
```
