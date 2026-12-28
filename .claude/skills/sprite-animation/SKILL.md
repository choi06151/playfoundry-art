---
name: sprite-animation
description: 도트 캐릭터의 프레임 애니메이션을 만들고 떨림과 정체성 변화를 막는다. 2D Idle, Walk, Attack 제작과 수정에 사용.
---

# Sprite Animation

## 목적

적은 프레임으로 동작을 읽히게 하고 프레임끼리 같은 캐릭터로 보이게 한다.

## 적용 조건

직접 도트(`2D`)의 클립. 3D에서 뽑는 스프라이트는 3D 클립을 고친다.

## 필요한 입력

도트 블루프린트, 클립 이름, 프레임 수.

## 필요한 도구

`artstudio/pixel/direct.py`.

## 작업 절차

1. 뼈 각도와 위치를 `[프레임, 값]`으로 적는다. 발은 `ik` 목표로 바닥에 고정한다.
2. Idle은 1px 호흡과 장식의 흔들림, Walk는 접지와 통과 자세를 분명히, Attack은 준비 3, 타격 1, 여운 4프레임.
3. 접지한 발은 프레임마다 같은 픽셀 수로 뒤로 간다. 기사는 3px이다.
4. 타격 프레임은 오래 보여 준다. `duration_ms`로 프레임별 시간을 정한다.
5. 프레임을 확대해 전부 보고, 겹치는 다리와 팔을 구분한다.

## 품질 기준

발 높이가 흔들리지 않는다. 반복이 이어진다. 상체도 걸음에 맞춰 움직인다. 프레임 사이에 부품이 사라지지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 걷기가 종종걸음 | 접지 순간의 두 발 간격을 12px까지 넓혔다. |
| 상체가 미끄러지듯 보임 | 팔과 칼의 각도가 고정됐다. 걸음과 반대로 1~2px 움직인다. |
| 천이 한 프레임 만에 상자처럼 바뀜 | 중간 모양의 프레임을 넣고 끝을 가늘게 한다. |
| `SPRITE_FOOT_JITTER` | 제자리 클립의 최저점이 변한다. 골반이 아니라 발을 기준으로 맞춘다. |

## 관련 Script

`artstudio/pixel/direct.py`, `Schemas/pixel_blueprint.schema.json`, `artstudio/qa/sprite.py`

## 사용 예제

```bash
uv run artstudio generate --spec Specs/Ember_Knight.json   # GIF: Preview/sprites/1Direction/Walk_E.gif
```
