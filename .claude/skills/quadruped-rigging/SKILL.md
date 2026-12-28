---
name: quadruped-rigging
description: 늑대, 말, 사냥개 같은 네발 생물에 뼈대와 네 다리 IK를 붙인다. 네발 동물이나 몬스터 리깅에 사용.
---

# Quadruped Rigging

## 목적

앞다리와 뒷다리의 관절 방향이 다른 네발 뼈대를 만들고 걸음새를 적용할 수 있게 한다.

## 적용 조건

다리 네 개로 걷는 생물. 꼬리와 턱이 있을 수 있다.

## 필요한 입력

네발 블루프린트, 어깨높이.

## 필요한 도구

Blender, `Templates/Rigs/quadruped.json`.

## 작업 절차

1. `Dread_Hound` 블루프린트의 `rig_overrides`를 복사해 다리 길이와 몸길이를 맞춘다.
2. 앞다리는 어깨뼈, 위팔, 아래팔, 발, 발가락. 뒷다리는 허벅지, 정강이, 발, 발가락.
3. 부품마다 `bones`를 적는다. 갈기는 `Neck`과 `Chest`, 갈비뼈는 `Spine`처럼 나눈다.
4. 생성한 뒤 `Walk`로 발 미끄러짐과 바닥 관통을 본다.

## 품질 기준

발 미끄러짐 경고(`ANIM_FOOT_SLIDE`)가 없다. 꼬리와 턱이 따로 움직인다. 기술 QA 경고 0.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 꼬리가 뒤로 갈 때 휘어짐 | 스프링 뼈의 끝 길이가 고정되지 않아서였다. `pose_engine`에서 길이를 유지하도록 고쳤다. |
| 스프링 뼈에 적은 회전이 무시됨 | 같은 곳의 결함이었다. 지금은 적은 회전 위에 흔들림이 더해진다. |
| Unity Humanoid가 안 됨 | 네발은 Generic이 맞다. `import.json`의 `humanoid`가 false다. |

## 관련 Script

`Templates/Rigs/quadruped.json`, `Templates/Creatures/Dread_Hound.json`, `Scripts/rigging/auto_rig.py`

## 사용 예제

```bash
uv run artstudio generate --spec Specs/Dread_Hound.json
```
