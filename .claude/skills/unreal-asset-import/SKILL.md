---
name: unreal-asset-import
description: 패키지를 Unreal Engine 5로 가져와 메시, 재질, 애니메이션을 검증한다. Unreal에 에셋을 넣거나 언리얼 지원 범위를 물을 때 사용.
---

# Unreal Asset Import

## 목적

같은 패키지를 바꾸지 않고 Unreal에서도 쓸 수 있는지 확인한다.

## 적용 조건

대상 엔진이 Unreal일 때. 확인한 버전은 5.8이다. 스프라이트는 아직 지원하지 않는다.

## 필요한 입력

패키지 폴더.

## 필요한 도구

UnrealEditor-Cmd, `Adapters/Unreal/`.

## 작업 절차

1. `artstudio export --package <폴더> --engine unreal`로 시험용 프로젝트에서 검증한다.
2. 사용자 프로젝트에는 `Models/<이름>.fbx`와 `Textures/`를 직접 가져온다. FBX 한 파일에 모든 클립이 있다.
3. ORM 텍스처는 sRGB를 끄고 R=AO, G=Roughness, B=Metallic으로 연결한다.
4. Animation Blueprint와 이벤트 노티파이는 직접 만든다. 시점은 `import.json`의 `events`(초)에 있다.

## 품질 기준

보고서의 `ok: true`. 키(cm)와 클립 길이가 맞다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 정면이 다름 | Unreal은 +X가 앞이다. 액터에서 메시를 Z축으로 -90도 돌린다. 자동 검사는 방향을 확인하지 않는다. |
| 스켈레탈 LOD가 우리 것과 다름 | 지금은 Unreal이 다시 만든다. 직접 만든 LOD가 필요하면 파일별로 가져온다. |
| 스프라이트가 없음 | Paper2D 임포트는 구현하지 않았다. 시트와 `sprites.json`을 직접 쓴다. |

## 관련 Script

`artstudio/adapters/unreal.py`, `Docs/Guides/UnityIntegration.md`

## 사용 예제

```bash
uv run artstudio export --package Output/Assets3D/Stylized_Sword --engine unreal
```
