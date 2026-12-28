---
name: asset-specification
description: 자연어 요청을 Schemas/asset_spec.schema.json에 맞는 에셋 명세 JSON으로 바꾼다. "사신 만들어줘", "이런 캐릭터가 필요해"처럼 새 에셋 요청을 받았을 때 가장 먼저 사용.
---

# Asset Specification

## 목적

모호한 요청을 모든 단계가 공유하는 하나의 JSON 명세로 확정한다. 명세가 유일한 진실이며 이후 단계는 대화를 다시 읽지 않는다.

## 적용 조건

새 에셋 요청, 기존 에셋의 규격 변경(해상도, 방향 수, 폴리곤 예산). 품질 재작업에는 쓰지 않는다. 그때는 명세가 아니라 블루프린트를 고친다.

## 필요한 입력

사용자 요청 원문, 레퍼런스 이미지 경로(있으면), 대상 엔진과 플랫폼(모르면 기본값).

## 필요한 도구

`artstudio plan`. 헤드리스로 돌릴 때는 `artstudio request --spec-only`.

## 작업 절차

1. 요청에서 명시된 것만 뽑는다: 대상, 유형, 스타일, 애니메이션, 2D/3D, 방향 수, 해상도.
2. `asset_type`과 `pipeline`을 정한다. 도트만 필요하면 `2D`, 3D만 필요하면 `3D`, 둘 다거나 다방향 스프라이트면 `3D+2D`.
3. `asset_name`을 정한다(스킬 asset-naming-convention).
4. 말하지 않은 항목은 비워 둔다. 스튜디오가 기본값을 채우고 `decisions`에 이유를 남긴다.
5. `description`에는 눈으로 확인할 수 있는 특징을 쓴다. visual-qa가 이 문장을 기준으로 판정한다.
6. `Specs/<이름>.json`으로 저장하고 `artstudio plan`으로 검증한다. `gaps`가 있으면 담당 에이전트에게 넘긴다.

## 품질 기준

`artstudio plan`이 오류 없이 끝난다. `description`의 모든 명사가 렌더 이미지에서 확인 가능하다. 선택을 바꾸면 전혀 다른 에셋이 되는 경우에만 사용자에게 묻는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| `asset_name: ... does not match` | 공백, 한글, 소문자 시작을 쓰지 않는다. `Grim_Reaper` 형식으로 고친다. |
| `source.blueprint is missing` | 오류가 아니라 할 일이다. artist-3d(3D) 또는 pixel-artist(2D)가 블루프린트를 먼저 만든다. |
| `animations need a rig` | 정적 에셋이면 `animations`를 빼고, 움직여야 하면 `rig.type`을 넣는다. |
| 기사의 "scarf"가 망토로 만들어져 비주얼 QA에서 지적됨 | 설명에 크기와 모양을 적는다. 예: "목에서 시작하는 좁은 스카프 두 갈래". |

## 관련 Script

`artstudio/spec.py`, `Schemas/asset_spec.schema.json`, `Specs/Grim_Reaper.json`

## 사용 예제

```bash
uv run artstudio plan --spec Specs/Grim_Reaper.json
uv run artstudio request "회색 후드의 얼굴 없는 사신, 낫을 들고 8방향 도트도 필요" --spec-only
```
