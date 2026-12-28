---
name: multi-directional-rendering
description: 같은 배율과 피벗으로 2, 4, 8방향 스프라이트를 렌더한다. 탑다운, 쿼터뷰, 아이소메트릭 게임의 방향 스프라이트 요청에 사용.
---

# Multi Directional Rendering

## 목적

방향이 바뀌어도 크기, 발 위치, 광원이 튀지 않게 한다.

## 적용 조건

화면에서 캐릭터가 여러 방향을 보는 게임.

## 필요한 입력

모델, 방향 수, 시점(`side` 0도, `quarter` 30도, `isometric` 35.26도, `topdown` 60도).

## 필요한 도구

Blender.

## 작업 절차

1. 게임 카메라에 맞는 `view`를 고른다.
2. `directions`에 `[4, 8]`처럼 여러 세트를 적으면 한 번 렌더로 모두 나온다. 작은 수가 큰 수를 나누어떨어뜨려야 한다.
3. 모든 프레임과 방향의 윤곽을 먼저 재서 하나의 배율과 피벗을 정한다.
4. 에셋을 방향 수만큼 복제해 한 장에 렌더하므로 빠르다.
5. 비대칭 캐릭터는 좌우 반전으로 대신하지 않는다. 무기를 든 손이 바뀐다.

## 품질 기준

방향 이름이 화면에서 보는 쪽과 같다(`W`는 화면 왼쪽). 발의 접지점이 피벗에 있다. Idle 키가 방향마다 비슷하다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| E와 W가 바뀜 | 카메라 기준과 캐릭터 기준을 혼동했다. 이름은 화면 기준이다. |
| `every count must divide the largest one` | `[4, 6]`은 안 된다. `[4, 8]`이나 `[3, 6]`으로 쓴다. |
| 돌진 때 칸 밖으로 나감 | 이동을 `root`에 적어야 렌더러가 빼 준다. |

## 관련 Script

`Scripts/pixel/render_multidirectional.py`, `artstudio/pipeline.py`

## 사용 예제

```bash
uv run artstudio pixelize --input Output/Assets3D/Dread_Hound/Source/Dread_Hound.blend --out Workspace/hound_iso --directions 8 --view isometric --size 96
```
