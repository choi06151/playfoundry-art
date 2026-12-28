---
name: procedural-modeling
description: 블루프린트 JSON으로 무기, 소품, 캐릭터, 생물의 3D 메시를 만든다. "검 만들어줘", "캐릭터 모델링", 기존 모델의 모양 수정에 사용.
---

# Procedural Modeling

## 목적

모양을 데이터로 적어, 다시 만들고 고치고 비교할 수 있게 한다.

## 적용 조건

스튜디오에서 새로 만드는 모든 3D 에셋. 사진처럼 사실적인 유기체에는 맞지 않는다.

## 필요한 입력

명세, 레퍼런스, 전체 높이(m).

## 필요한 도구

Blender, `Templates/`의 비슷한 블루프린트.

## 작업 절차

1. 가장 비슷한 블루프린트를 복사한다. 무기는 `Stylized_Sword`, 사람은 `Grim_Reaper`, 네발은 `Dread_Hound`.
2. `materials`에 색과 거칠기를 적는다. 이 재질 이름이 도트 변환의 색 묶음이 된다.
3. 큰 덩어리부터 `parts`에 넣는다: `loft`(고리를 이은 몸통, 팔, 망토), `ellipsoid`, `box`(모따기, 테이퍼), `blade`(칼날).
4. 좌우 대칭은 `mirror: true`. 캐릭터는 부품마다 그 부품을 움직일 `bones`를 적는다.
5. 좌표는 m, Z가 위, 앞은 -Y, 에셋의 왼쪽이 +X. 발바닥은 z=0.
6. 빌드하고 정면, 측면, 뒷면, 3/4 렌더를 직접 본다. 최소 두 번 고친다.

## 품질 기준

검은 실루엣만으로 무엇인지 안다. 떠 있는 부품이 없다. 예산 안이다. 기술 QA의 메시 오류가 0이다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 부품 사이에 3면 공유 모서리가 생김 | 서로 다른 부품을 용접해서다. 정리 단계는 같은 부품 안에서만 합친다. |
| 휘어진 loft가 중간에서 비틀림 | 진행 방향이 수직에 가까워지는 지점이다. 고리를 더 넣거나 부품을 나눈다. |
| 칼의 홈이 튀어나온 막대로 보임 | 비주얼 QA가 지적했다. 얇은 띠를 얹지 말고 단면에 홈을 넣는다. |

## 관련 Script

`Scripts/modeling/build_blueprint.py`, `Scripts/lib/shapes.py`, `Templates/Weapons/Stylized_Sword.json`

## 사용 예제

```bash
uv run artstudio generate --spec Specs/Stylized_Sword.json
```
