---
name: root-motion
description: 클립의 이동을 루트 뼈에 담을지, 제자리로 둘지 정하고 설정한다. 돌진 거리, 캐릭터가 미끄러지거나 제자리로 돌아오는 문제에 사용.
---

# Root Motion

## 목적

이동을 누가 책임지는지(코드 또는 클립) 분명하게 한다.

## 적용 조건

Dash, 구르기, 밀려나는 공격처럼 거리가 정해진 동작. 걷기와 달리기는 제자리 클립에 코드 이동이 기본이다.

## 필요한 입력

클립 이름, 원하는 이동 거리.

## 필요한 도구

명세 `animation.root_motion`, `--root-motion`.

## 작업 절차

1. 거리가 동작에 묶인 클립만 `animation.root_motion`에 넣는다. 기본은 Dash 하나다.
2. 클립 JSON의 `root` 키에 이동을 적는다. 앞은 -Y다.
3. 생성하면 `import.json`의 해당 클립에 `root_motion: true`가 들어간다.
4. Unity에서는 Animator의 Apply Root Motion을 켠다. 캐릭터 컨트롤러를 쓰면 `OnAnimatorMove`에서 `deltaPosition`을 넘긴다.

## 품질 기준

루트가 바닥 높이를 유지한다. Unity 검증의 `clip_motion`에 이동 속도가 측정된다. 스프라이트는 제자리로 그려진다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 돌진이 끝나면 원래 자리로 돌아옴 | 루트가 아니라 골반이 이동했다. 이동을 `root`에 적는다. |
| 걷기가 두 배로 빠름 | 코드 이동과 루트 모션이 겹쳤다. 하나만 쓴다. |
| 스프라이트가 칸 밖으로 나감 | 렌더러가 루트 이동을 빼 준다. 골반으로 이동하면 빠지지 않는다. |

## 관련 Script

`Scripts/animation/generate_animation.py`, `Scripts/pixel/render_multidirectional.py`, `Templates/Animations/humanoid_polearm/Dash.json`

## 사용 예제

```bash
uv run artstudio animate --input Workspace/reaper_rig.blend --out Workspace/dash.blend --clips Dash --preset humanoid_polearm --root-motion Dash
```
