---
name: creature-rigging
description: 떠다니는 유령, 기계, 문이나 상자처럼 사람도 네발도 아닌 대상의 리그를 고르고 만든다. 비인간형 몬스터나 움직이는 소품에 사용.
---

# Creature Rigging

## 목적

대상의 움직임에 맞는 가장 단순한 뼈대를 고른다.

## 적용 조건

`humanoid`와 `quadruped`가 맞지 않을 때.

## 필요한 입력

대상이 어떻게 움직이는지에 대한 설명, 모델.

## 필요한 도구

Blender, `Templates/Rigs/`.

## 작업 절차

1. 다리 없이 떠다니면 `floating`, 축으로 도는 부품이면 `mechanical`, 한 덩어리면 `simple`을 고른다.
2. 맞는 것이 없으면 가장 가까운 템플릿을 복사해 `Templates/Rigs/<종류>.json`을 만든다.
3. `bones`에 이름, 부모, 머리와 꼬리 위치를 적고 `mirror`로 반대쪽을 만든다.
4. 다리가 있으면 `limbs`에 IK 사슬과 무릎 방향(`pole`)을 적는다.
5. 흔들릴 뼈(꼬리, 촉수, 천)에는 `secondary`(stiffness, damping, gain, gravity)를 적어 2차 동작을 맡긴다.
6. 새 종류를 만들었다면 명세 스키마의 `rig.type` 목록에도 추가한다.

## 품질 기준

뼈 수가 필요한 만큼만 있다. 루트 하나. Idle만으로도 살아 있어 보인다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 기계 부품이 휘어짐 | 한 부품에 뼈를 둘 이상 적었다. 단단한 부품은 `bones`를 하나만 적는다. |
| 모션 템플릿이 없다는 gap | `Templates/Animations/<종류>/`에 필요한 클립을 만든다. `floating`은 네 개, `mechanical`은 두 개만 있다. |

## 관련 Script

`Templates/Rigs/floating.json`, `Templates/Rigs/mechanical.json`, `Templates/Rigs/simple.json`, `Scripts/rigging/auto_rig.py`

## 사용 예제

```bash
uv run artstudio rig --input Workspace/ghost.blend --out Workspace/ghost_rigged.blend --type floating
```
