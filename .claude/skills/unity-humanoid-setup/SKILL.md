---
name: unity-humanoid-setup
description: Unity Humanoid 아바타를 만들고 망토, 무기 같은 추가 뼈가 움직이게 한다. Mecanim 공유 애니메이션이나 아바타 오류에 사용.
---

# Unity Humanoid Setup

## 목적

다른 휴머노이드 애니메이션과 공유할 수 있는 유효한 아바타를 만든다.

## 적용 조건

`rig.type: humanoid`. 네발과 기계는 Generic을 쓴다.

## 필요한 입력

패키지의 `import.json`(`human_bones` 포함).

## 필요한 도구

Unity, 임포터.

## 작업 절차

1. 임포터가 `human_bones`의 이름으로 뼈를 연결하고 T 포즈를 맞춘다. 자동 추측에 맡기지 않는다.
2. 클립 마스크에 `Cloak1~3`, `RightWeapon` 같은 추가 뼈를 넣는다.
3. 검증에서 `avatar`가 `isValid=True, isHuman=True`인지 본다.
4. 다른 캐릭터의 클립을 재생해 어깨와 손목을 확인한다.

## 품질 기준

유효한 아바타. `animated_extra_bones`에 망토와 무기가 있다. 정면이 +Z.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 망토와 낫이 굳어 있음 | Humanoid 클립은 마스크에 없는 추가 뼈를 조용히 버린다. 직접 만든 클립에도 마스크를 넣는다. |
| 팔이 비틀림 | 기본 자세가 T가 아니다. 블루프린트의 팔을 수평으로 둔다. |
| 손가락이 없음 | 우리 리그에는 손가락 뼈가 없다. Unity에서 필수가 아니라 아바타는 유효하다. |

## 관련 Script

`Adapters/Unity/com.artstudio.importer/Editor/ModelBuilder.cs`, `Adapters/Unity/com.artstudio.importer/Editor/ModelVerifier.cs`, `Templates/Rigs/humanoid.json`

## 사용 예제

```bash
uv run artstudio --json export --package Output/Assets3D/Grim_Reaper --engine unity
```
