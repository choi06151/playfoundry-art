---
name: asset-naming-convention
description: 에셋, 파일, 뼈, 클립, 재질의 이름 규칙. 새 에셋이나 클립의 이름을 정하거나 외부 모델의 이름을 정리할 때 사용.
---

# Asset Naming Convention

## 목적

엔진과 스크립트가 이름만으로 역할을 알 수 있게 한다.

## 적용 조건

새 에셋, 클립, 뼈, 재질을 만들 때. 외부 FBX를 들여올 때.

## 필요한 입력

에셋이 무엇인지, 어떤 역할의 이름인지.

## 필요한 도구

없음. 규칙 위반은 명세 검증과 기술 QA가 잡는다.

## 작업 절차

1. 에셋은 `Pascal_Snake` ASCII로 쓴다: `Grim_Reaper`, `Stylized_Sword`.
2. 클립은 한 단어 Pascal: `Idle`, `Walk`, `Run`, `Jump`, `Attack`, `Dash`, `Hit`, `Death`. 변형은 `Attack2`.
3. 뼈는 `Left`/`Right` 접두사를 쓰고 루트는 `Root`. 무기는 `RightWeapon`. `CTRL_`, `POLE_` 뼈는 내보내지 않는다.
4. LOD 메시는 `<이름>_LOD1`, 텍스처는 `<이름>_basecolor|orm|emission|metallic_smoothness.png`.
5. 스프라이트는 `<이름>_<클립>.png`, 프레임은 `<이름>_<클립>_<방향>_<두 자리>`.

## 품질 기준

이름에 공백, 한글, 점(`.001`)이 없다. 왼쪽 뼈마다 오른쪽 짝이 있다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `RIG_NAMING` 경고 | 뼈 이름에 `.001`이 붙었다. 이름을 바꾸고 다시 바인딩한다. |
| Unity에서 클립을 못 찾음 | FBX 테이크 이름은 `<에셋>_Rig/<클립>`이다. `Metadata/import.json`의 `take`를 쓴다. |
| 영어 원문과 다른 방향 이름 | 방향은 화면에서 바라보는 쪽이다. `S`가 카메라를 보고 `W`가 화면 왼쪽을 본다. |

## 관련 Script

`Schemas/asset_spec.schema.json`, `Scripts/validation/validate_asset.py`

## 사용 예제

```bash
uv run artstudio plan --spec Specs/Stylized_Sword.json   # 이름이 규칙에 어긋나면 종료 코드 2
```
