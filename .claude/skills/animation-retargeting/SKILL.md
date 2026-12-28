---
name: animation-retargeting
description: Mixamo, Quaternius, Unreal 마네킹, BVH 모션을 우리 뼈대로 옮긴다. 외부 애니메이션을 쓰고 싶다는 요청에 사용.
---

# Animation Retargeting

## 목적

뼈 이름, 비율, 기본 자세가 다른 모션을 발 미끄러짐 없이 옮긴다.

## 적용 조건

템플릿에 없는 복잡한 동작이 필요할 때. 걷기나 베기는 템플릿으로 충분하다.

## 필요한 입력

모션 파일(.fbx .glb .bvh .blend), `auto_rig.py`로 리깅한 .blend.

## 필요한 도구

Blender. 모션 출처: Quaternius Universal Animation Library(CC0) 권장. Mixamo는 사용자가 직접 내려받은 파일만.

## 작업 절차

1. 모션의 라이선스를 확인하고 출처를 `Workspace/Motions/README.md`에 적는다.
2. `retarget_animation.py`를 실행한다. 이름 규칙은 `Templates/Rigs/retarget_maps.json`이 자동으로 찾는다.
3. 이름이 안 맞으면 매핑 JSON을 만들어 넘긴다. 필수 뼈가 빠지면 이름과 함께 실패한다.
4. 게임 이동을 코드로 하면 `in_place`를 켠다.
5. `validate --input`으로 발 미끄러짐과 관통을 보고, 미리보기를 렌더해 팔 각도를 눈으로 확인한다.

## 품질 기준

팔다리 방향이 원본과 몇 도 안에서 같다. 발 미끄러짐이 기준 이하. 클립이 기존 클립과 함께 내보내진다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 팔이 45도 틀어짐 | 원본은 A 포즈, 우리는 T 포즈다. 스크립트가 월드 회전 차이로 옮기므로 원본의 기본 자세가 파일에 있는지 확인한다. |
| 발이 떠다님 | 다리 길이가 다르다. 골반 이동은 다리 길이 비율로 줄어든다. 남은 차이는 `ground_fix`로 잡는다. |
| Mixamo 파일 재배포 | 원본 모션 파일을 저장소에 넣지 않는다. 게임에 포함된 결과물만 쓴다. 약관은 사용자가 확인한다. |

## 관련 Script

`Scripts/animation/retarget_animation.py`, `Templates/Rigs/retarget_maps.json`, `Docs/Research/01-blender-mcp-and-rigging.md`

## 사용 예제

```python
from artstudio.adapters import blender
blender.run("animation/retarget_animation.py", {"input": "Workspace/body_rigged.blend", "source": "Workspace/Motions/Sprint.fbx", "out": "Workspace/body_sprint.blend", "in_place": True})
```
