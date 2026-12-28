---
name: art-style-analysis
description: 레퍼런스나 스타일 설명을 색, 명암 단계, 외곽선, 비율 같은 수치로 바꿔 StyleProfiles/*.json을 만든다. 새 게임의 화풍을 정하거나 여러 에셋의 톤을 맞출 때 사용.
---

# Art Style Analysis

## 목적

"어둡고 묵직하게" 같은 말을 모든 에셋에 똑같이 적용되는 수치로 바꾼다.

## 적용 조건

기존 프로필(`default_3tone`, `dark_fantasy`)로 표현되지 않는 화풍이 필요할 때.

## 필요한 입력

레퍼런스 이미지 또는 스타일 설명, 비교할 기존 에셋.

## 필요한 도구

Python(`artstudio.pixel.ops`의 `extract_palette`, `oklab`), 이미지 열람.

## 작업 절차

1. 레퍼런스를 직접 열어 보고 외곽선 두께, 명암 단계 수, 광원 방향, 채도, 머리와 몸의 비율을 적는다.
2. `ops.extract_palette`로 대표색을 뽑아 가장 어두운 색과 밝은 색의 차이를 잰다.
3. 가장 가까운 프로필을 복사해 `StyleProfiles/<이름>.json`을 만든다.
4. `contrast`(톤 간 밝기 차), `hue_shift`(그림자를 차갑게), `tones`, `outline_color`, `light_range`를 맞춘다.
5. 명세의 `style_profile`을 바꾸고 기존 에셋 하나를 다시 만들어 나란히 비교한다.

## 품질 기준

프로필만 바꿔도 화풍이 달라진다. 64px에서 재질이 서로 구분된다. 작가 이름을 흉내 내지 않고 수치로 설명한다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 그림자가 보라색으로 보임 | `hue_shift`가 크다. 회색 계열은 0.012 안팎으로 낮춘다. 사신의 망토에서 겪은 문제다. |
| 전체가 한 덩어리로 보임 | `contrast`를 올리거나 `light_range`를 좁힌다. |
| 색 수가 한도를 넘음 | 재질을 합치거나 `tones`를 줄인다. |

## 관련 Script

`StyleProfiles/default_3tone.json`, `StyleProfiles/dark_fantasy.json`, `artstudio/pixel/ops.py`

## 사용 예제

```bash
uv run artstudio pixelize --input Output/Assets3D/Grim_Reaper/Source/Grim_Reaper.blend --out Workspace/style_test --profile dark_fantasy --directions 4
```
