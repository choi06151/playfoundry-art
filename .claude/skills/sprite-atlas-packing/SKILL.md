---
name: sprite-atlas-packing
description: 여러 프레임을 여백을 잘라 한 장의 아틀라스로 묶고 원래 위치를 복원할 수 있게 한다. 텍스처 메모리나 드로우콜을 줄일 때 사용.
---

# Sprite Atlas Packing

## 목적

빈 공간을 줄이되 원래 칸과 픽셀 단위로 같게 복원된다.

## 적용 조건

프레임이 많은 에셋. 시트와 아틀라스는 항상 함께 나온다.

## 필요한 입력

이름이 붙은 프레임.

## 필요한 도구

`ops.pack_atlas`.

## 작업 절차

1. 투명 여백을 잘라 내고 `trim`(잘린 양)과 `source_size`(원래 크기)를 기록한다.
2. 같은 그림은 한 번만 넣는다. 프레임 사이에 1px을 띄운다.
3. `sprites.json`의 `atlas.frames`에서 위치를 읽는다.
4. QA가 시트와 아틀라스를 픽셀 단위로 비교한다.
5. Unity에서는 둘 중 하나만 쓴다. 임포터는 Sprite Atlas로 묶는다.

## 품질 기준

최대 4096px. `SPRITE_ATLAS` 오류 없음. 확대해도 옆 프레임이 새어 나오지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 캐릭터가 프레임마다 흔들림 | `trim`을 무시하고 그렸다. 원래 칸 위치에 더해서 그린다. |
| 한 장에 안 들어감 | 방향 세트를 나눈다. 4방향과 8방향은 이미 따로 나온다. |
| 시트를 고쳤는데 아틀라스가 그대로 | 시트를 직접 고치지 말고 다시 생성한다. |

## 관련 Script

`artstudio/pixel/ops.py`, `artstudio/pixel/writer.py`, `artstudio/qa/sprite.py`

## 사용 예제

```python
from artstudio.pixel import ops
atlas, rects = ops.pack_atlas({"a": ops.load("a.png"), "b": ops.load("b.png")})
ops.save(atlas, "atlas.png"); print(rects["a"])
```
