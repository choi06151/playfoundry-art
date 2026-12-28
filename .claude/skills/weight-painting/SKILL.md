---
name: weight-painting
description: 스킨 가중치를 부품 단위로 지정하고 극단 자세에서 변형을 검사한다. 관절이 찌그러지거나 옷이 몸을 뚫고 나올 때 사용.
---

# Weight Painting

## 목적

붓질 없이 데이터로 가중치를 정하고 변형 결과를 숫자와 그림으로 확인한다.

## 적용 조건

리깅 직후. `RIG_UNWEIGHTED`, `RIG_INFLUENCES` 오류. 비주얼 QA에서 관통이 지적됐을 때.

## 필요한 입력

리깅된 .blend, 문제가 보이는 클립과 프레임.

## 필요한 도구

Blender, `test_deformation.py`.

## 작업 절차

1. `test_deformation.py`로 팔꿈치, 무릎, 어깨, 척추를 한계까지 접어 부피 손실과 뒤집힌 면을 잰다.
2. 문제 부품을 찾는다. 기술 QA의 메시지에 부품 이름이 나온다.
3. 블루프린트에서 그 부품의 `bones`를 고친다. 영향을 주면 안 되는 뼈를 빼는 것이 대부분의 답이다.
4. 관절이 납작해지면 고리를 늘린다. 옷이 뚫리면 옷과 몸의 간격을 넓힌다.
5. 다시 만들고 같은 자세를 비교한다.

## 품질 기준

가중치 합이 1, 정점당 뼈 4개 이하, 가중치 없는 정점 0. 팔꿈치 120도에서 부피 손실이 눈에 띄지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 망토가 다리를 따라 찢어짐 | 망토 부품에 다리 뼈가 들어 있다. `Cloak1~3`과 `Chest`만 남긴다. |
| 소매가 머리 옆으로 솟음 | 어깨를 과하게 올린 자세다. 가중치가 아니라 해당 키의 어깨 값을 낮춘다. |
| 외부 모델에서 자동 가중치 실패 | Blender의 뼈 열 계산이 열린 메시에서 실패한다. 거리 기반 방식으로 자동 전환되지만 mesh-cleanup을 먼저 하면 결과가 좋다. |

## 관련 Script

`Scripts/validation/test_deformation.py`, `Scripts/rigging/auto_rig.py`

## 사용 예제

```python
from artstudio.adapters import blender
r = blender.run("validation/test_deformation.py", {"input": "Output/Assets3D/Grim_Reaper/Source/Grim_Reaper.blend", "out_dir": "Workspace/deform"})
print(r["verdict"], [i["message"] for i in r["issues"]])
```
