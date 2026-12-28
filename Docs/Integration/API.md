# API

세 가지 방법이 같은 함수(`artstudio/api.py`)를 부릅니다. 입력과 출력은 모두 JSON으로 표현됩니다. 기계가 읽을 요약은 [`STUDIO_MANIFEST.json`](../../STUDIO_MANIFEST.json)입니다.

| 일 | Python | CLI (`--json`은 명령 앞에) | MCP 도구 |
|---|---|---|---|
| 환경 확인 | `doctor()` | `doctor` | `doctor` |
| 명세 검증, 단계 보기 | `plan(spec)` | `plan --spec f.json` | `plan_asset` |
| 끝까지 만들기 | `generate(spec)` | `generate --spec f.json` | 없음 (아래 사용) |
| 작업으로 시작 | `submit(spec)` | `generate --detach` | `generate_asset` |
| 상태 | `status(id)` | `status <id>` | `job_status` |
| 취소, 재개, 재시도 | `cancel` `resume` `retry` | 같은 이름 | `cancel_job` `resume_job` `retry_job` |
| 검수 기록 | `review(id, verdict, by)` | `review <id> --verdict-file f --by 누구` | `review_asset` |
| 완성된 목록 | `list_assets()` | `assets` | `list_assets` |
| 검사 | `validate(path)` | `validate --input` | `validate_asset` |
| 리깅, 애니메이션 | `rig` `animate` | `rig` `animate` | `rig_model` `animate_model` |
| 도트 변환 | `pixelize(path, out, ...)` | `pixelize` | `pixelize_model` |
| 내보내기 | `export(path, out)` | `export --input --out` | `export_model` |
| 엔진 검증 | `verify_engine(pkg, engine)` | `export --package --engine` | `verify_in_engine` |
| 규격, 매니페스트 | `schemas()` `manifest()` | 같은 이름 | 같은 이름 |

## 전형적인 순서

```python
from artstudio import api

spec = {"asset_name": "Ember_Knight", "asset_type": "pixel_character", "pipeline": "2D"}
if gaps := api.plan(spec)["gaps"]:
    raise SystemExit(gaps)
job = api.submit(spec)["job_id"]          # 바로 돌아옴
state = api.status(job)                   # state, stages, issues, repairs, cost, package
```

폴링 간격은 2~5초면 충분합니다. 끝난 상태는 `Completed`, `Needs Review`, `Failed`, `Cancelled`입니다. `Needs Review`이면서 `package`가 있으면 파일은 완성됐고 겉모습 검수만 남은 것입니다.

## 작업 상태

`Pending → Planning → Generating ⇄ Validating ⇄ Repairing → Completed | Needs Review | Failed | Cancelled`

작업은 별도 프로세스에서 돌고 상태는 `Workspace/Jobs/<id>/job.json`에 있습니다. 요청한 프로그램이 꺼져도 계속됩니다. 취소는 단계 사이와 Blender 실행 중에 확인하므로 보통 1초 안에 멈춥니다. Python의 `resume(id)`와 `retry(id)`는 끝날 때까지 기다리므로, 바로 돌아오려면 `detach=True`를 넘기세요. MCP는 항상 바로 돌아옵니다.

## 오류

Python은 예외를 던집니다. 명세 오류는 `SpecError`(ValueError), 작업이 없으면 `FileNotFoundError`입니다. **생성 중의 실패는 예외가 아니라 `state`와 `error`로 돌아옵니다.** MCP는 `isError: true`와 메시지를, CLI는 종료 코드(0~4)와 stderr를 씁니다.

## 이벤트

`Config/studio.toml`의 `[integration] event_hook = "모듈:함수"`를 지정하면 작업 이벤트가 생길 때마다 dict 하나로 불립니다. 자세한 내용은 [AdapterGuide.md](AdapterGuide.md)에 있습니다.

## 호환성

`STUDIO_MANIFEST.json`의 `api_version`이 같으면 필드가 사라지거나 뜻이 바뀌지 않습니다. 새 필드는 추가될 수 있으니 모르는 필드는 무시하세요.
