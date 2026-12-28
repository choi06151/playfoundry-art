---
name: pixel-shading
description: 도트의 명암 단계와 광원을 정하고 형태가 읽히게 조정한다. 밋밋하다, 너무 어둡다, 덩어리로 보인다는 지적에 사용.
---

# Pixel Shading

## 목적

2~4톤만으로 형태를 읽히게 한다.

## 적용 조건

3D 변환 결과나 직접 그린 도트의 명암을 조정할 때.

## 필요한 입력

스타일 프로필, 문제가 있는 시트.

## 필요한 도구

`StyleProfiles/*.json`.

## 작업 절차

1. 광원은 왼쪽 위로 고정한다. 방향이 돌아도 화면 기준 광원은 같다.
2. `light_range`의 두 값이 어두운 톤과 밝은 톤의 경계다. 너무 어두우면 둘 다 내린다.
3. `depth_line`은 앞뒤 부품 사이의 그림자 선이다. 팔이 몸에 묻히면 값을 낮춰 선을 늘린다.
4. 위아래 밝기 차이가 자동으로 섞인다. 발쪽이 어둡고 머리 쪽이 밝다.
5. 한 방향만 보지 말고 8방향 시트로 비교한다.

## 품질 기준

같은 재질 안에서 톤 경계가 형태를 따라간다. 줄무늬나 체크 디더링이 없다. 방향이 바뀌어도 광원이 튀지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 프레임마다 톤이 깜빡임 | 경계 근처의 면이 흔들린다. `light_range`를 조금 옮긴다. |
| 뒷모습이 단색 | 망토 면이 평평하다. 블루프린트에서 주름을 넣는다. |
| 부츠가 뭉개짐 | 가장 어두운 재질이 외곽선과 섞인다. 재질 색을 한 단계 밝게 한다. |

## 관련 Script

`artstudio/pixel/idpass.py`, `StyleProfiles/dark_fantasy.json`

## 사용 예제

```bash
uv run artstudio pixelize --input Output/Assets3D/Grim_Reaper/Source/Grim_Reaper.blend --out Workspace/shade_test --profile dark_fantasy --directions 8 --frames 1
```
