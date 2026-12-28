---
name: retopology
description: 고밀도 메시를 게임용 밀도로 줄이거나 사각형 위주로 다시 짠다. AI 생성, 스캔, 스컬핑 모델을 리깅하기 전에 사용.
---

# Retopology

## 목적

표면을 지키면서 삼각형 수를 예산에 맞추고 얼마나 달라졌는지 측정한다.

## 적용 조건

외부 모델이 예산의 두 배를 넘거나 면이 불규칙할 때. 블루프린트 모델에는 필요 없다.

## 필요한 입력

리깅되지 않은 모델, 목표 삼각형 수.

## 필요한 도구

Blender(데시메이트, 복셀 리메시, QuadriFlow).

## 작업 절차

1. 텍스처가 있는 모델이면 `mode: decimate`를 쓴다. UV가 유지된다.
2. 텍스처가 없고 변형이 많은 캐릭터면 `mode: quad`를 쓴다. UV는 사라지고 텍스처 단계가 다시 편다.
3. `retopology.py`를 실행하고 `deviation_p99`를 본다. 전체 크기에 대한 비율이다.
4. 원본과 결과를 같은 각도로 렌더해 손, 얼굴, 무기 끝을 비교한다.
5. 통과하면 mesh-cleanup, uv-mapping, 리깅 순서로 넘어간다.

## 품질 기준

목표 이하의 삼각형. `verdict: PASS`(보이는 면의 99%가 크기의 2% 안에서 움직임). 특징이 남아 있다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `QuadriFlow failed` | 닫힌 다양체가 아니다. 격자 크기를 바꿔 다섯 번까지 시도한 결과다. `decimate`를 쓴다. |
| 얇은 칼날과 손가락이 사라짐 | 복셀 리메시의 한계다. 그 부품은 나눠서 `decimate`한다. |
| `retopology comes before rigging` | 이미 리깅된 파일이다. 리깅 전 파일로 한다. |

## 관련 Script

`Scripts/modeling/retopology.py`, `Tests/test_blender.py`

## 사용 예제

```python
from artstudio.adapters import blender
print(blender.run("modeling/retopology.py", {"input": "Workspace/dense.glb", "out": "Workspace/low.blend", "triangles": 6000, "mode": "quad"}))
```
