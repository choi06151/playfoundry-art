---
name: reference-generation
description: 레퍼런스 이미지를 준비한다. 사용자가 준 이미지를 등록하거나 로컬 ComfyUI로 만들고, 없으면 블루프린트 초안 렌더를 레퍼런스로 쓴다. 디자인이 정해지지 않은 에셋을 시작할 때 사용.
---

# Reference Generation

## 목적

모든 에이전트가 같은 그림을 보고 일하게 한다.

## 적용 조건

명세의 설명만으로 모양이 정해지지 않을 때. 사용자가 이미지를 주었다면 새로 만들지 말고 그 이미지를 쓴다.

## 필요한 입력

명세, 사용자 이미지 또는 프롬프트.

## 필요한 도구

이미지 열람. 선택: 로컬 ComfyUI(`http://127.0.0.1:8188`), API 형식 워크플로 JSON.

## 작업 절차

1. 사용자 이미지가 있으면 `Workspace/References/<에셋>/`에 복사하고 명세 `references`에 프로젝트 기준 경로를 적는다.
2. 이미지가 없고 ComfyUI가 켜져 있으면(`artstudio doctor`) `comfyui.generate`로 정면과 측면을 만든다.
3. ComfyUI가 없으면 블루프린트 초안을 만들어 `render_views.py`의 렌더를 기준 그림으로 삼는다.
4. 이미지마다 가져올 것(실루엣, 색, 무기 모양)과 무시할 것을 한 줄씩 적는다.
5. 생성하면 `Preview/reference_comparison.png`에 레퍼런스와 결과가 나란히 나온다.

## 품질 기준

레퍼런스의 출처와 사용 권한을 알고 있다. 정면과 측면의 비율이 서로 맞는다. 타인의 캐릭터를 복제하지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| ComfyUI 연결 실패 | 서버가 꺼져 있다. 설치는 용량이 크므로 사용자 승인 없이 하지 않는다. 초안 렌더로 진행한다. |
| AI 이미지의 앞뒤 디자인이 다름 | 이미지는 분위기만 참고하고, 구조는 블루프린트가 결정한다. |
| 모델 라이선스 불명 | 상업 이용 조건이 확인된 체크포인트만 쓴다. |

## 관련 Script

`artstudio/adapters/comfyui.py`, `Scripts/rendering/render_views.py`

## 사용 예제

```python
from pathlib import Path
from artstudio.adapters import comfyui
if comfyui.available():
    comfyui.generate(Path("Workspace/workflow_api.json"), Path("Workspace/References/Reaper"), prompt="gray hooded reaper, front view", seed=1)
```
