---
name: blender-mcp-usage
description: 대화형 Blender MCP를 언제 어떻게 쓰는지와, 기본 경로인 헤드리스 실행을 정한다. 열려 있는 Blender 화면을 보며 작업해야 하거나 MCP 설치를 요청받았을 때 사용.
---

# Blender Mcp Usage

## 목적

재현 가능한 작업은 헤드리스로, 화면을 보며 탐색하는 작업만 MCP로 하게 한다.

## 적용 조건

사용자가 열어 둔 Blender 장면을 살펴보거나 함께 고칠 때. 파이프라인 생성에는 쓰지 않는다.

## 필요한 입력

실행 중인 Blender(5.1 이상)와 설치된 MCP 애드온. 없어도 스튜디오의 모든 기능은 동작한다.

## 필요한 도구

기본은 `artstudio.adapters.blender`. 선택은 공식 Blender Lab MCP(`projects.blender.org/lab/blender_mcp`).

## 작업 절차

1. 먼저 `Scripts/`에 할 수 있는 스크립트가 있는지 찾는다. 있으면 MCP를 쓰지 않는다.
2. MCP가 꼭 필요하면 사용자에게 설치 승인을 받는다. 임의 코드를 실행하는 서버라는 점을 알린다.
3. 사용자 파일을 직접 고치지 않는다. 사본을 `Workspace/<작업>/`에 저장하고 그 파일을 연다.
4. MCP로 알아낸 절차는 `Scripts/`의 스크립트로 옮긴다. 옮기지 않은 결과는 완료로 치지 않는다.

## 품질 기준

최종 결과가 헤드리스 명령 하나로 다시 만들어진다. 서버가 `localhost`에만 열려 있다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `mcp-for-blender`가 헤드리스에서 시작을 거부 | 원래 그렇게 설계됐다. 사용 기록 전송도 기본으로 켜져 있어 이 스튜디오는 쓰지 않는다. |
| `dcc-mcp-blender`가 외부에 노출됨 | 기본 게이트웨이가 `0.0.0.0`에 열릴 수 있다. 쓰지 않는다. |
| MCP에서 고친 내용이 다음 생성 때 사라짐 | 블루프린트에 반영하지 않았기 때문이다. |

## 관련 Script

`artstudio/adapters/blender.py`, `Docs/Research/01-blender-mcp-and-rigging.md`

## 사용 예제

```bash
uv run artstudio doctor   # Blender 경로 확인. MCP 없이 이것만 있으면 된다
```
