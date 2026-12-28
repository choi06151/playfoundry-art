# AI Game Art Studio

> [PlayFoundry](https://github.com/choi06151/playfoundry)를 이루는 11개 스튜디오 중 하나입니다. 전체를 한 번에 설치하는 방법과 사용법은 [그곳](https://github.com/choi06151/playfoundry)에서 시작하세요.

말이나 JSON으로 요청하면 게임에 바로 넣을 수 있는 3D 모델, 리그, 애니메이션, 도트 스프라이트, 복셀 세트를 만들고 검사까지 하는 로컬 스튜디오입니다. 유료 API 없이 동작합니다.

```bash
uv sync
uv run artstudio doctor                                   # 설치된 도구 확인
uv run artstudio generate --spec Specs/Grim_Reaper.json   # 3D + 애니메이션 + 4/8방향 도트
uv run artstudio request "회색 후드의 사신, 낫을 들고 8방향 도트"   # 자연어 (Claude CLI 필요)
```

결과는 `Output/Assets3D/<이름>/` 또는 `Output/Assets2D/<이름>/`에 생깁니다. 다시 만들면 이전 버전은 `Output/Versions/`로 옮겨집니다.

| 알고 싶은 것 | 문서 |
|---|---|
| 설치 | [Docs/Guides/Install.md](Docs/Guides/Install.md) |
| 사용법 | [Docs/Guides/UserManual.md](Docs/Guides/UserManual.md) |
| 새 에셋, 클립, 도구 추가 | [Docs/Guides/DeveloperManual.md](Docs/Guides/DeveloperManual.md) |
| 구조와 설계 이유 | [Docs/Architecture/Architecture.md](Docs/Architecture/Architecture.md) |
| Unity, Unreal | [Docs/Guides/UnityIntegration.md](Docs/Guides/UnityIntegration.md) |
| 다른 프로그램에서 호출 | [Docs/Integration/API.md](Docs/Integration/API.md), [STUDIO_MANIFEST.json](STUDIO_MANIFEST.json) |
| 무엇이 검증됐나, 한계 | [Docs/Reports/TestReport.md](Docs/Reports/TestReport.md), [Docs/Reports/KnownIssuesAndRoadmap.md](Docs/Reports/KnownIssuesAndRoadmap.md), [Docs/Reports/Environment.md](Docs/Reports/Environment.md) |
| 라이선스 | [Docs/Reports/OpenSourceAndLicenses.md](Docs/Reports/OpenSourceAndLicenses.md) |
| 문제 해결 | [Docs/Troubleshooting/Troubleshooting.md](Docs/Troubleshooting/Troubleshooting.md) |

에이전트는 `AGENTS.md`를 먼저 읽습니다. 역할은 `.claude/agents/`, 작업 방법은 `.claude/skills/`에 있습니다.

## 라이선스

[MIT](LICENSE). 자유롭게 쓰고 고치고 팔 수 있습니다. 함께 들어 있는 다른 사람의 폰트, 소리, 코드는 각자의 라이선스를 따릅니다.
