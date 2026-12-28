---
name: pixel-art-fundamentals
description: 도트 그림을 처음부터 그리거나 AI 이미지, 그림을 진짜 도트로 정리한다. 2D 캐릭터, 아이템, 아이콘 도트 요청에 사용.
---

# Pixel Art Fundamentals

## 목적

단순 축소가 아니라 격자, 색, 덩어리가 의도된 도트를 만든다.

## 적용 조건

`pipeline: 2D`. 3D 모델이 있거나 방향이 네 개 이상이면 3d-to-pixel-art가 유리하다.

## 필요한 입력

명세(해상도, 색 수), 디자인 설명 또는 원본 그림.

## 필요한 도구

`artstudio/pixel/direct.py`. Aseprite는 있으면 편집용 원본을 추가로 만든다.

## 작업 절차

1. 비슷한 도트 블루프린트를 복사한다(`Templates/PixelCharacters/Ember_Knight.json`).
2. 큰 덩어리(머리, 몸통, 망토)부터 뼈에 붙인다. 64px 캐릭터는 키 44~50px, 머리 14px 안팎.
3. 얼굴, 문장, 손처럼 규칙으로 안 되는 곳만 `stamps`에 글자로 직접 찍는다.
4. 뼈는 정수 픽셀로 움직인다. 회전한 부품은 그때마다 다시 그려 계단이 깨지지 않게 한다.
5. 그림에서 시작하면 `source.method: image`로 배경 제거, 축소, 색 통일을 한다.
6. 3~6배로 키워 모든 프레임을 직접 본다.

## 품질 기준

반투명 픽셀 0, 외톨이 픽셀 없음, 색 수가 한도 이하, 실제 크기에서 무엇인지 안다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 뿌옇게 보임 | 일반 축소로 중간색이 생겼다. `downscale_vote`는 칸마다 가장 많은 색 하나를 고른다. |
| 팔과 몸이 한 덩어리 | 회색이 겹쳤다. 겹치는 부품에 `contour`로 어두운 경계선을 준다. |
| 이름과 모양이 다름(스카프가 망토로 보임) | 크기가 의미를 정한다. 폭을 줄이고 목에서 시작하게 했다. |

## 관련 Script

`artstudio/pixel/direct.py`, `artstudio/pixel/ops.py`, `Templates/PixelCharacters/Ember_Knight.json`, `Schemas/pixel_blueprint.schema.json`, `Tests/test_pixel_direct.py`

## 사용 예제

```bash
uv run artstudio generate --spec Specs/Ember_Knight.json
```
