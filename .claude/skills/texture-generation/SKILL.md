---
name: texture-generation
description: 재질 색, 그라데이션, AO를 구워 베이스컬러, ORM, 발광, 메탈릭스무스니스 텍스처를 만든다. 텍스처 해상도 변경, 텍스처 누락, 색이 밋밋할 때 사용.
---

# Texture Generation

## 목적

외부 이미지 없이 엔진에 바로 쓰는 텍스처 한 벌을 만든다.

## 적용 조건

블루프린트나 단색 재질 모델. 이미 텍스처가 있는 모델은 건너뛴다.

## 필요한 입력

UV가 있는 모델, 해상도, 스타일 프로필의 `texture`.

## 필요한 도구

Blender Cycles 베이크, Pillow.

## 작업 절차

1. 명세 `texture_resolution`을 정한다. 무기 512, 캐릭터 1024가 기본이다.
2. 스타일 프로필에서 `ao`(0~1)와 `gradient`를 정한다. 만화풍은 AO를 낮춘다.
3. `artstudio generate`가 굽는다. 발광 재질이 있으면 `_emission.png`가 추가로 나온다.
4. 패키지 `Textures/`와 렌더를 열어 색이 의도와 같은지 본다.

## 품질 기준

베이스컬러에 조명 방향이 구워지지 않았다. ORM은 R=AO, G=거칠기, B=금속. Unity용 파일은 RGB=금속, A=매끄러움.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 구석이 새까맣다 | 부품이 겹쳐 AO가 과하다. `ao`를 0.3으로 낮춘다. |
| Unity에서 번들거림 | ORM을 그대로 넣었다. `_metallic_smoothness.png`를 쓴다. |
| 텍스처 단계가 오래 걸림 | AO 샘플 때문이다. 다른 Blender 작업과 겹치면 30초에서 90초까지 늘었다. |

## 관련 Script

`Scripts/materials/bake_textures.py`, `artstudio/pipeline.py`

## 사용 예제

```bash
uv run artstudio generate --spec Specs/Grim_Reaper.json   # 결과: Output/Assets3D/Grim_Reaper/Textures/
```
