---
name: pixel-outline
description: 1px 외곽선을 고르게 넣고 끊긴 곳이나 이중선을 찾는다. 배경에 묻힌다, 외곽선이 지저분하다는 지적에 사용.
---

# Pixel Outline

## 목적

어떤 배경에서도 실루엣이 분리되게 한다.

## 적용 조건

모든 도트 에셋. 외곽선 없는 화풍이면 `outline_width: 0`.

## 필요한 입력

외곽선 두께, 색.

## 필요한 도구

`ops.outline`, `artstudio/qa/sprite.py`.

## 작업 절차

1. 명세 `outline_width`와 프로필 `outline_color`를 정한다. 순수한 검정보다 짙은 남색이 부드럽다.
2. 외곽선은 마지막에 바깥쪽으로 넣는다. 먼저 넣고 축소하면 끊긴다.
3. 칸 여백은 외곽선 두께보다 1px 크게 자동으로 잡힌다.
4. 베기 이펙트처럼 외곽선이 없는 요소는 `fx`에 적는다. QA가 그 색을 그 프레임에서만 허용한다.

## 품질 기준

가장자리의 98% 이상이 외곽선 색. 두께가 일정하다. 내부에 쓸데없는 검은 선이 없다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `SPRITE_OUTLINE` 3.7% | 기사 v1의 불꽃 궤적이 원인이었다. 기준을 낮추지 않고 `fx_colors`를 전달해 해결했다. |
| `SPRITE_CLIPPED` | 외곽선이 칸 끝에 닿았다. 자동 보정이 4%씩 줄인다. |
| 이중선 | 원본 그림에 이미 선이 있다. `clean_image`가 기존의 어두운 선을 재사용한다. |

## 관련 Script

`artstudio/pixel/ops.py`, `artstudio/qa/sprite.py`

## 사용 예제

```python
from artstudio.pixel import ops
ops.save(ops.outline(ops.load("in.png"), ops.hex_rgb("#14121c"), 1), "outlined.png")
```
