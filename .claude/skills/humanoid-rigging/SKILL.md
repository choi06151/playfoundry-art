---
name: humanoid-rigging
description: 사람형 모델에 Unity Humanoid 호환 뼈대와 스킨을 붙인다. "캐릭터 리깅", "휴머노이드 리그", 두 발 캐릭터에 사용.
---

# Humanoid Rigging

## 목적

자동으로 뼈대를 맞추고 Unity와 Unreal이 그대로 받아들이는 리그를 만든다.

## 적용 조건

두 팔과 두 다리가 있는 모델. T 포즈나 A 포즈여야 한다.

## 필요한 입력

블루프린트 모델, 또는 정리된 외부 모델(T/A 포즈).

## 필요한 도구

Blender. 사람이 직접 애니메이션을 다듬을 때는 Rigify 컨트롤 리그를 선택으로 쓴다.

## 작업 절차

1. 템플릿 비율을 키에 맞춘 뒤, 다른 관절만 블루프린트 `rig_overrides`에 위치를 적는다. 망토 같은 추가 뼈는 `extra_bones`에 넣는다.
2. 부품마다 `bones`를 적는다. 후드는 `Head`, 치마는 `Hips`와 다리처럼 움직일 뼈만 적는다.
3. `artstudio rig` 또는 `generate`로 리그를 만든다. 무기는 `RightWeapon` 뼈에 붙는다.
4. `validate`로 가중치 누락, 정규화, 영향 뼈 수(최대 4)를 확인한다.
5. 스킬 weight-painting으로 관절을 접어 본다.

## 품질 기준

루트 뼈 하나, 변형 뼈에 0 길이 없음, 가중치 없는 정점 0. Unity 검증에서 `isHuman=True`.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 팔이 몸통을 끌고 감 | 외부 모델은 팔이 몸에 붙어 있으면 자동 가중치가 섞인다. 팔을 벌린 포즈로 다시 받는다. |
| Unity에서 망토와 무기가 멈춰 있음 | Humanoid 클립은 추가 뼈를 조용히 버린다. 임포터가 마스크에 그 뼈를 넣어 해결한다. |
| GLB에서 Root가 사라짐 | 변형 뼈만 내보내서 생겼다. 컨트롤 뼈를 지우고 나머지를 모두 내보낸다. |

## 관련 Script

`Scripts/rigging/auto_rig.py`, `Templates/Rigs/humanoid.json`

## 사용 예제

```bash
uv run artstudio rig --input Workspace/body.glb --out Workspace/body_rigged.blend --type humanoid
```
