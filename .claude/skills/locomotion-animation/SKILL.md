---
name: locomotion-animation
description: 걷기와 달리기 클립을 걸음새 매개변수로 만들고 발 미끄러짐을 없앤다. Walk, Run, 네발 걸음에 사용.
---

# Locomotion Animation

## 목적

발이 바닥에 붙어 있고 이동 속도와 맞는 반복 클립을 만든다.

## 적용 조건

이동 클립을 새로 만들거나 속도와 보폭을 바꿀 때.

## 필요한 입력

리그 종류, 원하는 속도(m/s), 분위기.

## 필요한 도구

`generate_animation.py`의 `gait`.

## 작업 절차

1. `Templates/Animations/<프리셋>/Walk.json`을 복사한다.
2. `stride`(다리 길이 대비 보폭), `duty`(발이 붙어 있는 비율), `lift`, `phase`(다리별 순서)를 정한다. 걷기 duty 0.6, 달리기 0.35 안팎.
3. 네발은 걷기를 네 박자(`phase` 0, 0.25, 0.5, 0.75), 달리기를 갤럽으로 둔다.
4. `waves`로 골반과 어깨를 반대로 비튼다.
5. 생성 후 클립의 `speed`가 `import.json`에 기록된다. 게임의 이동 속도를 이 값에 맞춘다.

## 품질 기준

접지한 발의 미끄러짐이 0.12m/s와 이동 속도의 12% 중 큰 값 이하. 첫 프레임과 마지막 프레임이 이어진다. 발이 서로 뚫지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 발이 바닥에 파고듦 | 발끝을 들고 뒤꿈치로 딛는 회전 때문이다. 발가락은 평평하게 유지하고 뒤꿈치를 축으로 돈다. |
| 종종걸음으로 보임 | 접지 순간의 두 발 간격이 좁다. `stride`를 키운다. 기사에서 지적된 문제다. |
| Unity에서 미끄러짐 | 이동 속도가 클립의 `speed`와 다르다. 블렌드 트리 기준값은 임포터가 이 값으로 계산한다. |

## 관련 Script

`Scripts/animation/generate_animation.py`, `Templates/Animations/humanoid/Walk.json`, `Templates/Animations/quadruped/Run.json`

## 사용 예제

```bash
uv run artstudio animate --input Workspace/body_rigged.blend --out Workspace/body_anim.blend --clips Walk,Run
```
