---
name: asset-planning
description: 명세를 받아 어떤 단계와 에이전트가 필요한지, 무엇이 비어 있는지, 무엇을 병렬로 할 수 있는지 계획한다. 명세를 만든 직후, 또는 여러 에셋을 한꺼번에 만들 때 사용.
---

# Asset Planning

## 목적

만들기 전에 빠진 재료(블루프린트, 모션, 스타일)를 찾아 담당 에이전트에게 나눠 준다.

## 적용 조건

명세가 있고 생성 전일 때. 에셋이 여러 개라 순서와 병렬화를 정해야 할 때.

## 필요한 입력

검증된 명세 파일 하나 이상.

## 필요한 도구

`artstudio plan`, `artstudio assets`(이미 있는 에셋 확인).

## 작업 절차

1. `artstudio plan --spec <파일>`을 실행해 `stages`와 `gaps`를 읽는다.
2. `artstudio assets`와 `Templates/`에서 재사용할 수 있는 블루프린트나 모션을 찾는다.
3. gap마다 담당을 정한다: 모양은 artist-3d, 2D는 pixel-artist, 모션은 rigging-animator, 스타일은 art-director.
4. 서로 다른 파일을 쓰는 일만 병렬로 맡긴다. 파일 소유자를 한 명으로 못 박고 작업 지시에 적는다.
5. gap이 없어지면 `artstudio generate`를 실행한다. Blender는 한 번에 하나만 돌고 나머지는 줄을 선다.

## 품질 기준

모든 gap에 담당과 출력 파일이 있다. 같은 파일을 쓰는 에이전트가 둘이 아니다. `plan`이 빈 `gaps`를 돌려준다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 두 에이전트가 같은 임시 파일을 덮어씀 | 실제로 `/tmp/run.py`가 충돌했다. 임시 파일은 `Workspace/<작업이름>/`에만 둔다. |
| 작업 중인 블루프린트 때문에 테스트가 실패 | 테스트는 `Tests/data/`의 고정본을 쓴다. |
| 에이전트가 공유 코드를 고침 | 소유권 밖의 변경은 보고만 하게 하고 orchestrator가 반영한다. |

## 관련 Script

`artstudio/pipeline.py`, `artstudio/api.py`

## 사용 예제

```bash
uv run artstudio --json plan --spec Specs/Dread_Hound.json
```
