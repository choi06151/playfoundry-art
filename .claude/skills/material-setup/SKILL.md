---
name: material-setup
description: 블루프린트의 재질을 정의하고 Blender, Unity, 도트 변환에서 같은 의미를 갖게 한다. 재질 색을 바꾸거나 금속, 발광 재질을 추가할 때 사용.
---

# Material Setup

## 목적

재질 하나가 3D 텍스처와 도트 팔레트를 동시에 결정하게 한다.

## 적용 조건

새 블루프린트, 색 변경, 도트에서 색이 모자라거나 섞일 때.

## 필요한 입력

재질 이름, 색(#rrggbb), 거칠기, 금속성, 발광.

## 필요한 도구

블루프린트 JSON.

## 작업 절차

1. `materials`에 이름과 `color`, `roughness`, `metallic`, `emission`을 적는다.
2. 재질 수를 팔레트에 맞춘다. 12색이면 외곽선 1색을 빼고 11색을 나눠 쓰므로 5~6개가 적당하다.
3. 작은 재질에는 `"tones": 1`을 주어 색을 아낀다. 발광 눈이 좋은 예다.
4. 도트에서 색을 직접 정하려면 어두운 색부터 `ramp`를 적는다.
5. 가는 부품(창대, 뼈)은 `"thin": true`로 표시해 축소할 때 사라지지 않게 한다.

## 품질 기준

재질 이름이 역할을 말한다(`cloth`, `blade`). 이웃 재질의 명도가 다르다. 빈 재질 슬롯이 없다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `N visible materials cannot fit` | 재질 수가 팔레트보다 많다. 비슷한 재질을 합치거나 `palette_limit`를 올린다. |
| 금속이 검게 보임 | 반사할 환경이 없어서다. `metallic`을 0.9 이하로 두고 색을 밝게 한다. |
| `MATERIAL_MISSING` | 외부 모델의 빈 슬롯이다. 재질을 지정하거나 슬롯을 지운다. |

## 관련 Script

`Scripts/modeling/build_blueprint.py`, `artstudio/pixel/idpass.py`

## 사용 예제

```json
{"materials": {"cloth": {"color": "#6b7082", "roughness": 0.95}, "blade": {"color": "#aab9cc", "metallic": 0.9, "roughness": 0.35, "thin": true}, "eyes": {"color": "#ffb13d", "emission": 3, "tones": 1}}}
```
