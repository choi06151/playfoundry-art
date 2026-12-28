---
name: combat-animation
description: 공격, 돌진, 피격, 사망 클립과 무기 궤적, 타격 이벤트를 만든다. Attack, Dash, Hit, Death 요청에 사용.
---

# Combat Animation

## 목적

언제 맞는지 분명하고 무기 궤적이 읽히는 전투 클립을 만든다.

## 적용 조건

전투 클립을 새로 만들거나 무기 종류가 바뀔 때. 긴 무기는 `humanoid_polearm`, 한 손 무기와 맨손은 `humanoid`.

## 필요한 입력

리그, 무기 길이, 타격 시점.

## 필요한 도구

`keys`, `weapon` 채널, `events`.

## 작업 절차

1. 비슷한 클립을 복사한다. 시간을 준비 40%, 타격 15%, 여운 45%로 나눈다.
2. 무기는 `dir`(자루 방향)과 `edge`(날 방향)로 적는다. 손목 회전을 직접 적지 않는다.
3. 양손 구간은 `grip: 1`. 왼손이 자루를 따라간다.
4. `events`에 `swing`, `hit`을 넣는다. 엔진에서 `OnArtStudioEvent(string)`으로 전달된다.
5. `Death`는 반복하지 않고 마지막 자세가 시체로 남는다. 무기까지 바닥에 놓이게 한다.
6. 8방향 스프라이트로 뽑아 날이 보이지 않는 방향이 있는지 본다.

## 품질 기준

`hit` 프레임에서 무기가 가장 앞에 있다. 몸이 옷을 뚫지 않는다. Death 마지막 프레임이 어느 방향에서도 깨지지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| Death 자세에서 벨트가 망토를 뚫음 | 사신 v1이 이 때문에 FAIL을 받았다. 마지막 키의 망토 뼈를 몸 위로 올리거나 간격을 준다. |
| 낫이 공중에 떠 있음 | 무기가 손에 고정된 채 몸만 누웠다. 마지막 키에서 `dir`을 바닥과 평행하게, 손을 바닥 높이로 내린다. |
| `ANIM_GROUND_PENETRATION` | 자동 보정이 클립 전체를 들어 올린다. 10cm 넘게 들렸다면 키를 고친다. |

## 관련 Script

`Templates/Animations/humanoid_polearm/Attack.json`, `Templates/Animations/humanoid_polearm/Death.json`, `Scripts/animation/pose_engine.py`

## 사용 예제

```bash
uv run artstudio animate --input Workspace/reaper_rig.blend --out Workspace/reaper_anim.blend --clips Attack,Dash,Hit,Death --preset humanoid_polearm --root-motion Dash
```
