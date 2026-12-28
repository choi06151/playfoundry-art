---
name: animation-loop-validation
description: 반복 클립의 이음새, 발 미끄러짐, 튀는 관절, 바닥 관통을 측정한다. 애니메이션을 내보내기 전, 끊김이 보일 때 사용.
---

# Animation Loop Validation

## 목적

눈으로 놓치기 쉬운 끊김을 숫자로 잡는다.

## 적용 조건

클립을 만들거나 옮긴 직후. 외부 모션을 받은 직후.

## 필요한 입력

애니메이션이 있는 .blend, 기대하는 클립 목록.

## 필요한 도구

`artstudio validate`.

## 작업 절차

1. `artstudio validate --input <파일>`로 `metrics.clips`의 클립별 수치를 본다.
2. `ANIM_LOOP_GAP`이 나오면 마지막 키를 첫 키와 같게 하거나 `gait`를 쓴다.
3. `ANIM_FOOT_SLIDE`는 `stride`와 `duty`를, `ANIM_POP`은 해당 프레임의 키 간격을 고친다.
4. `ANIM_GROUND_PENETRATION`은 메시지의 부품 이름을 본다. 발이면 키를, 천이면 스프링을 고친다.
5. 도트는 `SPRITE_LOOP`와 `SPRITE_FOOT_JITTER`가 따로 검사한다.

## 품질 기준

오류 0. 반복 클립의 마지막에서 첫 프레임으로 넘어가는 변화가 다른 구간보다 크지 않다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 한 바퀴마다 멈칫함 | 첫 프레임과 마지막 프레임이 같은 그림으로 두 번 나온다. 미리보기와 스프라이트는 마지막 프레임을 빼고 뽑는다. |
| 천이 매 바퀴 튐 | 스프링이 반복 상태에 도달하지 못했다. 생성기가 여러 바퀴 돌린 뒤 굽는다. `stiffness`를 높이면 빨리 안정된다. |
| 클립 누락(`ANIM_MISSING`) | 명세의 이름과 템플릿 파일 이름이 다르다. |

## 관련 Script

`Scripts/validation/validate_asset.py`, `artstudio/qa/sprite.py`

## 사용 예제

```python
from artstudio import api
r = api.validate("Output/Assets3D/Grim_Reaper/Source/Grim_Reaper.blend", clips=["Idle", "Walk", "Run"])
print(r["verdict"], r["metrics"])
```
