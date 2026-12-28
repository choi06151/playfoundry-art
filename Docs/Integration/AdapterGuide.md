# 어댑터 안내

## 1. 스튜디오를 다른 시스템에 붙이기

상황에 맞는 하나만 고르면 됩니다.

| 상대 | 방법 |
|---|---|
| AI 에이전트 | MCP: `uv run --directory <경로> artstudio mcp` |
| 다른 언어의 프로그램, 다른 스튜디오 | CLI: `uv run --directory <경로> artstudio --json <명령>` |
| 같은 Python 환경 | `from artstudio import api` |
| 결과 파일만 필요한 쪽 | `Output/*/<이름>/Metadata/asset_record.json`을 읽기 |

CLI나 MCP를 권합니다. 프로세스가 나뉘어 있어 서로의 패키지 버전에 영향을 주지 않습니다.

## 2. 공통 Studio Core가 생길 때

핵심 코드는 바꾸지 않습니다. 두 곳만 씁니다.

- **들어오는 쪽:** Core가 `STUDIO_MANIFEST.json`을 읽고 CLI나 MCP를 부릅니다.
- **나가는 쪽:** `event_hook`에 함수 하나를 연결합니다.

```toml
# Config/studio.local.toml
[integration]
event_hook = "studio_core_adapter:on_event"
```

```python
# studio_core_adapter.py: 이 저장소가 아니라 Core 쪽에 둡니다
def on_event(event: dict) -> None:
    if event["kind"] == "state":              # time, job, kind, message, ...
        core.publish("art-studio", event["job"], event["message"])
```

함수가 실패해도 작업은 멈추지 않고 `Logs/integration_errors.log`에 남습니다. 함수는 작업 프로세스 안에서 불리므로 빨리 끝나야 합니다. 이 스튜디오는 다른 스튜디오에 특정 규격을 요구하지 않습니다.

## 3. 새 도구 어댑터 만들기

`artstudio/adapters/<도구>.py`에 만듭니다. 상속할 클래스는 없고 약속만 지키면 됩니다.

1. 도구는 `config.find_tool("이름")`으로 찾습니다. 경로를 코드에 적지 않습니다.
2. 없으면 무엇을 설치하거나 설정할지 적은 `ToolError`를 냅니다.
3. 외부 프로그램은 별도 프로세스로, 제한 시간을 두고, 오래 걸리면 `cancelled()`를 확인하며 실행합니다.
4. 결과는 파일과 dict로 돌려줍니다. 되읽어서 확인할 수 있으면 확인합니다.
5. 돈이 드는 호출은 `ai3d.generate`처럼 키, 예산, `--allow-paid`를 모두 확인합니다.
6. `doctor`에 표시하고 `STUDIO_MANIFEST.json`의 `dependencies.optional`에 적습니다.

실제 예는 `aseprite.py`(변환 뒤 되읽어 픽셀 비교)와 `unity.py`(엔진이 쓴 보고서로 판정)입니다.

## 4. 새 게임 엔진

엔진 쪽 코드는 `Metadata/import.json` 하나만 읽으면 됩니다. 파일 이름으로 추측하지 마세요. `verify(package_dir) -> {"ok": bool, "checks": [{"name", "ok", "detail"}]}`를 갖춘 어댑터를 만들고 `api.verify_engine`의 목록에 이름을 넣습니다.
