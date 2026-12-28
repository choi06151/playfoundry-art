# 설치

## 필수

| 도구 | 버전 | 용도 |
|---|---|---|
| [uv](https://docs.astral.sh/uv/) | 아무 버전 | Python과 패키지 관리. Python은 uv가 받습니다 |
| [Blender](https://www.blender.org/download/) | 5.0 이상 (5.2.3에서 확인) | 3D와 3D→도트. 직접 도트만 쓰면 없어도 됩니다 |

```bash
uv sync
uv run artstudio doctor
uv run pytest -q -m "not blender"      # 약 1분
```

`doctor`의 마지막 표가 이 PC에서 되는 일과 안 되는 일입니다. 필수가 아닌 도구는 없어도 나머지 기능이 그대로 동작합니다.

## 선택

| 도구 | 켜지는 기능 |
|---|---|
| Aseprite | 편집용 `.aseprite` 원본 |
| Unity 6000.x, Unreal 5.x | 엔진 안에서 자동 검증 |
| Claude CLI (로그인된 상태) | `request`, `review --auto`, `repair` |
| ComfyUI (8188 포트) | 레퍼런스 이미지. 실제 연결은 아직 시험하지 않았습니다 |
| Meshy 또는 Tripo 키 | AI 3D. **유료**이고 실제 호출은 시험하지 않았습니다 |

## 경로가 자동으로 안 잡힐 때

환경 변수나 `Config/studio.local.toml`(직접 만드는 개인 설정)로 지정합니다.

```toml
[tools]
blender = 'D:\Tools\Blender\blender.exe'
```

환경 변수 이름은 `ARTSTUDIO_BLENDER`, `ARTSTUDIO_UNITY`, `ARTSTUDIO_UNREAL`, `ARTSTUDIO_ASEPRITE`, `ARTSTUDIO_CLAUDE`입니다. 출력과 작업 폴더는 `ARTSTUDIO_OUTPUT`, `ARTSTUDIO_WORKSPACE`로 옮깁니다.

## API 키

키는 환경 변수로만 읽습니다(`MESHY_API_KEY`, `TRIPO_API_KEY`). 파일에 적지 마세요. 유료 호출은 세 조건이 모두 맞을 때만 나갑니다: 키가 있음, `limits.max_api_cost_usd`가 0보다 큼, 명령에 `--allow-paid`.

## Claude Code, MCP 클라이언트 연결

이 폴더에서 Claude Code를 열면 에이전트 9개와 스킬 43개, `.mcp.json`의 `artstudio` 서버가 잡힙니다. 다른 MCP 클라이언트에는 아래처럼 등록합니다.

```json
{"mcpServers": {"artstudio": {"command": "uv", "args": ["run", "--directory", "<이 폴더 경로>", "artstudio", "mcp"]}}}
```

## 업데이트

```bash
git pull && uv sync
uv run pytest -q
```

코드가 바뀐 단계만 캐시가 무효가 되고 나머지는 재사용됩니다. 제거하려면 폴더를 지우면 됩니다. 시스템 설정은 바꾸지 않습니다.

## 디스크

캐시와 엔진 시험 프로젝트가 쌓입니다. 여유가 2GB 아래면 `doctor`가 실패합니다. `uv run artstudio clean --max-gb 1`은 오래된 캐시만 지우고 `Output/`은 건드리지 않습니다.
