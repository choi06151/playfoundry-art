---
name: palette-management
description: 색 수를 제한하고 모든 프레임과 방향이 같은 팔레트를 쓰게 한다. 색이 많다, 프레임마다 색이 다르다, 팔레트를 바꾸고 싶다는 요청에 사용.
---

# Palette Management

## 목적

한 에셋 전체가 정해진 색만 쓰게 한다.

## 적용 조건

모든 도트 에셋. 진영 색처럼 색만 다른 변형을 만들 때.

## 필요한 입력

색 한도, 재질 목록, 스타일 프로필.

## 필요한 도구

`artstudio/pixel/ops.py`, `artstudio/pixel/idpass.py`.

## 작업 절차

1. 외곽선 1색을 빼고 남은 색을 재질에 나눈다. 넓은 재질부터 2톤, 3톤을 받는다.
2. 색은 OKLab에서 만든다. 어두운 톤은 차갑게, 밝은 톤은 따뜻하게 조금 돌린다.
3. 정확한 색이 필요하면 재질에 `ramp`를 적는다. 재질끼리 색을 공유하면 칸이 절약된다.
4. 결과의 `palette`는 `sprites.json`에 기록되고 Aseprite 파일은 인덱스 모드로 저장된다.
5. 색 변형은 블루프린트를 복사해 재질 색만 바꾼다.

## 품질 기준

모든 프레임의 색이 `sprites.json`의 `palette`에 있다. 한도 이하. 이웃 톤의 밝기 차가 눈에 보인다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `SPRITE_PALETTE` | 자동 보정이 재질당 톤을 줄인다. 그래도 넘으면 재질을 합친다. |
| `SPRITE_STRAY_COLOR` | 밖에서 편집하며 색이 섞였다. `ops.apply_palette`로 되돌린다. |
| 무채색이 물들어 보임 | `hue_shift`를 0.012 안팎으로 줄인다. |

## 관련 Script

`artstudio/pixel/ops.py`, `artstudio/pixel/idpass.py`, `StyleProfiles/default_3tone.json`

## 사용 예제

```python
from artstudio.pixel import ops
img = ops.load("edited.png")
print(len(ops.colors(img)))
ops.save(ops.apply_palette(img, ops.extract_palette([img], 12)), "fixed.png")
```
