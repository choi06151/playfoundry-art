---
name: sprite-sheet-generation
description: 프레임을 클립별 시트와 sprites.json 메타데이터로 만든다. 시트 배치, FPS, 이벤트, 피벗이 필요하거나 엔진에 맞게 읽어야 할 때 사용.
---

# Sprite Sheet Generation

## 목적

엔진과 사람이 같은 규칙으로 읽는 시트를 만든다.

## 적용 조건

모든 스프라이트 에셋. 외부에서 만든 프레임을 우리 규격으로 묶을 때.

## 필요한 입력

같은 크기의 프레임, 클립 정보, 피벗.

## 필요한 도구

`artstudio/pixel/writer.py`.

## 작업 절차

1. 클립마다 시트 한 장. 가로가 시간, 세로가 방향이며 순서는 `S, SW, W, NW, N, NE, E, SE`.
2. 모든 칸의 크기와 피벗이 같다. 잘라 내지 않는다.
3. `sprites.json`에서 칸 위치, FPS, 반복, 이벤트, 프레임 시간을 읽는다. 파일 이름으로 추측하지 않는다.
4. 외부 프레임은 `(클립, 방향, 번호): RGBA 배열` 사전으로 만들어 `write_set`에 넘긴다.

## 품질 기준

`Schemas/sprites.schema.json`을 통과한다. 시트 크기 = 칸 크기 x 프레임 수와 방향 수.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 발이 떠 보임 | 피벗은 왼쪽 아래 기준이다. 위쪽 기준으로 읽으면 뒤집힌다. |
| `SPRITE_FRAME_MISSING` | 사전의 번호가 0부터 이어지지 않는다. |
| FPS가 이상함 | 반복 클립의 길이는 프레임 수 / FPS, 한 번짜리는 (프레임 수 - 1) / FPS다. |

## 관련 Script

`artstudio/pixel/writer.py`, `Schemas/sprites.schema.json`, `artstudio/qa/sprite.py`

## 사용 예제

```bash
uv run artstudio validate --input Output/Assets3D/Grim_Reaper/Sprites/8Direction/sprites.json
```
