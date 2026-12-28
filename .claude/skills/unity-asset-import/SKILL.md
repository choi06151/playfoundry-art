---
name: unity-asset-import
description: 패키지를 Unity로 가져오고 프리팹, 재질, LOD를 자동 설정한 뒤 엔진 안에서 검증한다. Unity에 에셋을 넣을 때 사용.
---

# Unity Asset Import

## 목적

끌어다 놓기만 하면 되는 프리팹을 만들고 제대로 들어왔는지 증명한다.

## 적용 조건

대상 엔진이 Unity일 때. 확인한 버전은 6000.3.22f1이다.

## 필요한 입력

`Metadata/import.json`이 있는 패키지 폴더.

## 필요한 도구

Unity, `Adapters/Unity/com.artstudio.importer`.

## 작업 절차

1. 먼저 `artstudio export --package <폴더> --engine unity`로 시험용 프로젝트에서 검증한다.
2. 사용자 프로젝트에는 Package Manager의 Install package from disk로 임포터를 설치한다. 직접 열거나 수정하지 않는다.
3. 메뉴 Art Studio > Import Package에서 패키지 폴더를 고른다.
4. `Assets/ArtStudio/<에셋>/Prefabs/`의 프리팹을 씬에 놓는다.
5. `Unity/unity_view.png`를 열어 겉모습을 확인한다. 통과는 데이터가 맞다는 뜻일 뿐이다.

## 품질 기준

엔진 보고서의 `ok: true`. 키가 매니페스트와 같다. 재질에 텍스처가 연결됐다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 모델이 뒤를 봄 | 임포터의 축 변환 옵션(`bakeAxisConversion`)이 켜져 있다. 이 FBX에는 꺼야 +Z를 본다. |
| 다시 가져오니 수정한 내용이 사라짐 | 생성 파일은 덮어쓴다. Prefab Variant를 만들어 고친다. |
| 라이선스 오류 | Unity Hub에 로그인한다. |

## 관련 Script

`artstudio/adapters/unity.py`, `Adapters/Unity/com.artstudio.importer/package.json`, `Docs/Guides/UnityIntegration.md`, `Schemas/import_manifest.schema.json`

## 사용 예제

```bash
uv run artstudio export --package Output/Assets3D/Grim_Reaper --engine unity
```
