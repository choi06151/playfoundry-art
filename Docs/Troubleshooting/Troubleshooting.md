# 문제 해결

먼저 `uv run artstudio status <작업>`을 봅니다. 자세한 기록은 `Workspace/Jobs/<작업>/events.jsonl`, 실패한 Blender 로그는 `Workspace/Jobs/<작업>/failed/`에 있습니다.

| 증상 | 원인과 조치 |
|---|---|
| `Blender not found` | `doctor`로 확인하고 `ARTSTUDIO_BLENDER`를 지정합니다 |
| `source.blueprint is missing` | 블루프린트가 아직 없습니다. `request`로 맡기거나 `Templates/`에 직접 만듭니다 |
| 상태가 계속 Needs Review | 정상입니다. 겉모습 검수를 기록해야 Completed가 됩니다 |
| `the last repair changed nothing` | 자동 보정으로 안 되는 문제입니다. 메시지의 부품과 프레임을 보고 원본 데이터를 고친 뒤 `resume` |
| `locked by another process` | 다른 작업이 Blender나 패키지를 쓰는 중입니다. 죽은 프로세스의 잠금은 자동으로 풀립니다 |
| `exists but was not made by this studio` | 같은 이름의 사용자 폴더를 보호한 것입니다. 폴더를 옮기거나 에셋 이름을 바꿉니다 |
| Blender가 3221225725로 종료 | 시작 직후 드물게 겪었습니다. 원인은 확정하지 못했고 메모리 부족을 의심합니다. 자동으로 한 번 다시 시도합니다. 다른 프로그램을 닫고 `resume` |
| 디스크 부족 | `uv run artstudio clean --max-gb 1`. `Workspace/UnityTest`와 `UnrealTest`는 지워도 다음 검증 때 다시 만듭니다 |
| `agent ... returned no JSON` | Claude CLI 로그인 상태를 확인합니다. `claude -p "hi"`가 되어야 합니다 |
| `error_max_budget_usd` | `limits.max_agent_cost_usd`에 닿았습니다. 요청을 나누거나 상한을 올립니다 |
| 유료 생성이 거부됨 | 의도된 보호입니다. [Install.md](../Guides/Install.md#api-키)의 세 조건을 확인합니다 |
| 도트가 흐릿함 | 엔진의 필터 설정입니다. Point 필터, 무압축, 정수 배율로 표시합니다 |
| 캐릭터가 칸에서 작음 | 모든 클립이 한 배율을 씁니다. `pixel_art.resolution`을 키웁니다 |

Unity 관련 문제는 [UnityIntegration.md](../Guides/UnityIntegration.md#4-문제-해결)에 있습니다.
