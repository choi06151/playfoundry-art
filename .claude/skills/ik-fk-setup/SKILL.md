---
name: ik-fk-setup
description: 손으로 애니메이션을 다듬기 위한 IK/FK 컨트롤을 쓰거나 Rigify 컨트롤 리그를 붙인다. "직접 포즈를 고치고 싶다", "컨트롤 리그" 요청에 사용.
---

# Ik Fk Setup

## 목적

자동 생성된 클립을 사람이 고칠 수 있게 하되, 내보내는 뼈대는 그대로 둔다.

## 적용 조건

사람이 Blender에서 직접 고칠 때. 자동 생성 클립에는 필요 없다. 그쪽은 스크립트가 IK를 풀어 FK로 굽는다.

## 필요한 입력

리깅된 .blend의 사본.

## 필요한 도구

Blender. 선택: 번들된 Rigify 애드온.

## 작업 절차

1. 패키지의 `Source/<이름>.blend`를 다른 이름으로 복사한다.
2. 뼈대 오브젝트의 `ik_fk` 속성을 1로 하면 `CTRL_` 뼈(손, 발)와 `POLE_` 뼈(팔꿈치, 무릎)로 움직인다. 0이면 구운 클립이 재생된다.
3. 손가락과 척추까지 세밀한 컨트롤이 필요하면 `rigify_control_rig.py`로 별도 파일을 만든다.
4. 고친 동작은 같은 스크립트의 `mode: bake`로 우리 뼈대에 굽고 `export_asset.py`로 내보낸다.

## 품질 기준

내보낸 FBX에 `CTRL_`, `POLE_` 뼈가 없다. 굽기 전후의 손발 위치가 같다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 클립이 재생되지 않음 | `ik_fk`가 1로 남아 있다. 0으로 되돌린다. |
| 무릎이 반대로 꺾임 | `POLE_` 뼈가 다리 뒤에 있다. 앞(-Y)으로 옮긴다. |
| Rigify 리그를 그대로 내보내 뼈가 수백 개 | 컨트롤 리그는 작업용이다. 반드시 우리 뼈대로 굽는다. |

## 관련 Script

`Scripts/rigging/auto_rig.py`, `Scripts/rigging/rigify_control_rig.py`

## 사용 예제

```python
from artstudio.adapters import blender
blender.run("rigging/rigify_control_rig.py", {"input": "Output/Assets3D/Grim_Reaper/Source/Grim_Reaper.blend", "out": "Workspace/reaper_control.blend"})
```
