---
name: asset-quality-assurance
description: 완성된 모델이나 패키지를 기술 QA와 비주얼 QA로 판정하고 재작업으로 연결한다. 에셋을 완료라고 말하기 전에 반드시 사용.
---

# Asset Quality Assurance

## 목적

스크립트로 잡히는 결함과 눈으로만 보이는 결함을 모두 걸러 낸다. 실패를 성공으로 적지 않는다.

## 적용 조건

생성이 끝났을 때, 수정한 뒤, 외부 모델을 받았을 때.

## 필요한 입력

작업 ID, 모델 파일, 또는 패키지 폴더.

## 필요한 도구

`artstudio validate`, `artstudio review`, `artstudio repair`, visual-qa 에이전트.

## 작업 절차

1. `artstudio status <작업>`으로 기술 판정과 남은 문제를 읽는다. 자동 보정은 이미 적용된 상태다.
2. 오류가 남았으면 `owner`에게 넘기고 `artstudio resume <작업>`으로 다시 만든다.
3. 기술 QA가 통과하면 visual-qa에게 `Preview/`의 시트를 열어 보게 한다. 만든 에이전트가 자기 결과를 판정하지 않는다.
4. 판정 JSON을 `artstudio review <작업> --verdict-file <파일> --by "visual-qa agent"`로 기록한다. `--approve`는 사람만 쓴다.
5. FAIL이면 문제를 담당에게 보내고 처음부터 반복한다. 최대 횟수는 `Config/studio.toml`의 `max_repair_attempts`.
6. 재검수에서는 이전 지적이 해결됐는지 항목별로 확인한 뒤 전체를 새로 본다.

## 품질 기준

기술 오류 0개, 비주얼 PASS 또는 이유를 적은 WARNING. 한도를 넘으면 `Needs Review`로 남긴다. QA 기준값을 낮춰 통과시키지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 기술 QA는 통과했는데 죽은 자세에서 몸이 망토를 뚫음 | 메시 검사로는 안 보인다. 8방향 시트를 직접 봐야 잡힌다. |
| SPRITE_OUTLINE이 베기 이펙트를 오류로 봄 | 검사가 틀린 경우다. 숫자로 증명한 뒤 검사에 필요한 정보(`fx_colors`)를 넘기도록 고쳤다. |
| 같은 오류가 반복됨 | 작업이 `the last repair changed nothing`으로 멈춘다. 매개변수가 아니라 원본 데이터를 고친다. |

## 관련 Script

`Scripts/validation/validate_asset.py`, `artstudio/qa/sprite.py`, `artstudio/agents.py`, `Schemas/visual_verdict.schema.json`

## 사용 예제

```bash
uv run artstudio validate --input Output/Assets3D/Grim_Reaper
uv run artstudio review 20261224-143051-Grim_Reaper-348d --auto
uv run artstudio repair 20261224-143051-Grim_Reaper-348d
```
