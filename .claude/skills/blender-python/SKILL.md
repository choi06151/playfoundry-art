---
name: blender-python
description: Scripts/ 아래에 Blender 5.x 헤드리스 스크립트를 새로 쓰거나 고친다. 기존 스크립트로 안 되는 3D 작업을 자동화할 때 사용.
---

# Blender Python

## 목적

매번 임시 코드를 쓰지 않고 인자와 JSON 결과가 있는 재사용 스크립트를 남긴다.

## 적용 조건

비슷한 기존 스크립트를 확장해도 안 될 때.

## 필요한 입력

입력 파일 형식, 출력 파일, 반환할 측정값.

## 필요한 도구

Blender 5.x, `Scripts/lib/bl_common.py`.

## 작업 절차

1. `Scripts/`에서 가장 가까운 스크립트를 찾아 확장할 수 있는지 먼저 본다.
2. 머리말에 한 줄 설명과 실행 명령을 적고 `bc.script_args(필수, 기본값)`으로 인자를 받는다.
3. 입력은 절대 덮어쓰지 않고 `out`에 저장한다. 결과는 `bc.finish(args, ...)`로 돌려준다.
4. `artstudio.adapters.blender.run("폴더/이름.py", {...})`으로 실행한다. 한 번에 하나씩 줄 서는 처리가 들어 있다.
5. `Tests/test_blender.py`에 `blender` 마커로 시험을 추가하고, 결함을 일부러 넣어 잡히는지 본다.

## 품질 기준

같은 입력에서 같은 결과가 나온다. 실패하면 0이 아닌 코드로 끝난다. 절대 경로가 코드에 없다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `Action has no attribute fcurves` | Blender 5에서 없어졌다. `bc.fcurves(action)`을 쓴다. |
| 클립이 적용되지 않음 | 슬롯이 비었다. `bc.assign_action(arm, action)`이 슬롯까지 지정한다. |
| 스크립트가 실패했는데 종료 코드 0 | `--python-exit-code`가 빠졌다. 어댑터는 항상 넣는다. |
| 시작 직후 3221225725로 종료 | 한 번 겪었고 원인은 확정하지 못했다. 어댑터가 간격을 두고 한 번 다시 시도한다. |

## 관련 Script

`Scripts/lib/bl_common.py`, `artstudio/adapters/blender.py`, `Tests/test_blender.py`

## 사용 예제

```python
from artstudio.adapters import blender
print(blender.run("validation/validate_asset.py", {"input": "Output/Assets3D/Stylized_Sword/Source/Stylized_Sword.blend"})["verdict"])
```
