---
name: low-poly-modeling
description: 폴리곤 예산 안에서 실루엣을 지키는 로우폴리 모델을 설계한다. 모바일, 다수 배치, "로우폴리" 요청에 사용.
---

# Low Poly Modeling

## 목적

삼각형을 실루엣과 관절에만 쓴다.

## 적용 조건

`model.polygon_budget`이 작을 때(캐릭터 10000, 모바일 5000, 무기 2000 이하).

## 필요한 입력

명세의 예산과 플랫폼, 화면에서 보이는 크기.

## 필요한 도구

Blender, `artstudio validate`.

## 작업 절차

1. 예산을 나눈다. 캐릭터는 머리와 상체 40%, 팔다리 35%, 장비 25%에서 시작한다.
2. loft의 `segments`를 6~8로 시작하고 실루엣이 각져 보이는 곳만 늘린다.
3. 팔꿈치와 무릎에는 고리를 3개 둔다. 나머지 구간은 양 끝만 둔다.
4. 작은 장식은 모델링하지 말고 재질 색이나 `shade`로 표현한다.
5. `artstudio validate --input <파일> --budget <수>`로 확인한다.

## 품질 기준

예산 이하. 와이어프레임에서 넓은 평면에 불필요한 선이 없다. 게임 거리에서 각진 티가 안 난다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `MESH_OVER_BUDGET` | 자동 보정이 데시메이트한다. 결과가 거칠면 `segments`를 줄이는 쪽이 낫다. |
| 관절이 접힐 때 납작해짐 | 고리가 부족하다. 접히는 안쪽에 하나 더 넣는다. |
| LOD가 줄지 않음(`LOD_ORDER`) | 원본이 이미 최소다. `lod_count`를 줄인다. |

## 관련 Script

`Scripts/modeling/generate_lod.py`, `Scripts/validation/validate_asset.py`

## 사용 예제

```bash
uv run artstudio validate --input Output/Assets3D/Stylized_Sword/Source/Stylized_Sword.blend --budget 1500
```
