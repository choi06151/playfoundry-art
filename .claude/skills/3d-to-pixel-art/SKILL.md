---
name: 3d-to-pixel-art
description: 3D 모델과 애니메이션을 게임용 도트 스프라이트로 바꾼다. "3D를 도트로", "모델로 스프라이트 만들어줘" 요청에 사용.
---

# 3D To Pixel Art

## 목적

렌더를 줄이는 것이 아니라 재질과 빛 정보로 도트를 다시 그린다.

## 적용 조건

3D 에셋이 있고 여러 방향이나 많은 클립이 필요할 때.

## 필요한 입력

모델(.blend .fbx .glb), 칸 크기, 팔레트 한도, 스타일 프로필.

## 필요한 도구

Blender, `artstudio/pixel/idpass.py`.

## 작업 절차

1. Blender가 색이 아니라 재질 번호, 밝기, 깊이를 6배 크기로 렌더한다.
2. 칸마다 가장 많은 재질을 고른다. 가는 부품은 가중치를 받아 사라지지 않는다.
3. 밝기를 재질의 톤으로 바꾸고, 깊이 차이가 큰 곳에 그림자 선을 넣는다.
4. 외톨이 픽셀을 지우고 마지막에 외곽선을 두른다.
5. 외부 모델은 재질 번호가 없어 색 기반 방식으로 자동 전환된다. 품질은 조금 낮다.
6. QA와 시트를 확인한다.

## 품질 기준

색이 한도 이하이고 모든 방향에서 같은 색. 무기가 끊기지 않는다. 캐릭터가 칸의 절반 이상을 채운다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 낫자루가 끊김 | 재질을 `thin`으로 표시하거나 프로필의 `thin_coverage`를 낮춘다. |
| 캐릭터가 작음(`SPRITE_SMALL`) | 모든 클립이 한 배율을 쓴다. 긴 공격 때문에 작아진다. 칸을 96px로 키우거나 공격을 따로 뽑는다. |
| 외부 모델의 외곽선이 칸에 닿음 | `pixelize`가 여백을 넘기지 않던 결함이었고 고쳤다. 테스트가 지킨다. |

## 관련 Script

`Scripts/pixel/render_multidirectional.py`, `artstudio/pixel/idpass.py`, `Tests/test_blender.py`

## 사용 예제

```bash
uv run artstudio pixelize --input Workspace/body_anim.blend --out Workspace/body_sprites --size 64 --directions 8 --palette 12 --profile default_3tone
```
