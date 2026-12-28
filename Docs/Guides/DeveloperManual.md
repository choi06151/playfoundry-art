# 개발자 설명서

## 규칙

`AGENTS.md`의 규칙과 좌표계를 따릅니다. 핵심은 세 가지입니다. 데이터로 되는 일은 코드로 하지 않습니다. 스크립트는 입력을 덮어쓰지 않고 JSON을 돌려줍니다. 검사 기준을 낮춰 통과시키지 않습니다.

## 새 에셋

1. 비슷한 블루프린트를 복사합니다: `Templates/Weapons`, `Characters`, `Creatures`, `PixelCharacters`, `Environment`.
2. `Specs/<이름>.json`을 만듭니다. 이름이 같으면 블루프린트를 자동으로 찾습니다.
3. `artstudio generate` 후 `Preview/`를 봅니다.

부품 종류와 매개변수는 `Scripts/lib/shapes.py`에 있습니다. 캐릭터 블루프린트는 부품마다 그 부품을 움직일 `bones`를 적습니다. 이것이 스킨 가중치를 결정합니다.

## 새 클립

`Templates/Animations/<프리셋>/<클립>.json`을 만듭니다. 두 방식이 있습니다.

- `gait`: 보폭, 접지 비율, 다리 순서로 걷기와 달리기를 만듭니다. 발이 미끄러지지 않습니다.
- `keys`: 시간별 자세. 회전은 캐릭터 기준 `[pitch, roll, yaw]`이고 오른쪽 뼈는 자동으로 대칭입니다. 무기는 `weapon.dir`과 `edge`로 방향만 적습니다.

프리셋 폴더에 클립이 없으면 `rig.type` 폴더에서 찾습니다.

## 새 리그 종류

`Templates/Rigs/<종류>.json`을 만들고 `Schemas/asset_spec.schema.json`의 `rig.type`에 추가합니다. 흔들릴 뼈에는 `secondary`를 적습니다.

## 새 파이프라인 단계

`artstudio/pipeline.py`에 `s_<이름>(ctx, out, params) -> dict`를 쓰고 `build_plan`에 넣습니다. `code`에 결과를 바꾸는 파일을 적어야 캐시가 올바르게 무효가 됩니다. 결과는 반드시 `out` 폴더에만 씁니다.

검사를 추가했다면 문제에 `code, severity, area, owner, message, data`를 채우고, 매개변수로 고칠 수 있으면 `repair_rules`에 규칙을 넣습니다.

## 새 도구 어댑터

[AdapterGuide.md](../Integration/AdapterGuide.md)를 보세요.

## 테스트

```bash
uv run pytest -q -m "not blender"           # 명세, 작업, 보정, 도트, MCP
uv run pytest -q Tests/test_blender.py      # 결함 주입, 외부 모델, 리토폴로지
uv run pytest -q                            # 전부. Unity가 있으면 실제 임포트까지
```

| 파일 | 지키는 것 |
|---|---|
| `test_core.py` | 재개, 재시도, 취소, 보정 한도, 버전, 사용자 폴더 보호, 헤드리스 에이전트 처리, 스킬 형식 |
| `test_blender.py` | 넣은 결함이 잡히고 고쳐지는지, 다른 도구의 모델이 전체 과정을 통과하는지 |
| `test_pixel_direct.py` | 도트 렌더러와 Aseprite 왕복 |
| `test_voxel.py` | 타일 이음새, 삼각형 한도, 같은 seed의 재현성 |
| `test_rigging_extras.py` | 리타게팅 각도, Rigify 왕복, 변형 검사 |
| `test_engine_unity.py` | 매니페스트, 실제 Unity 임포트 |

테스트는 임시 작업 폴더를 씁니다. 진행 중인 에셋 대신 `Tests/data/`의 고정본을 쓰세요.

## 에이전트와 스킬

- 에이전트: `.claude/agents/*.md`. 역할, 입력, 출력, 방법만 적습니다. 공통 규칙은 `AGENTS.md`에만 둡니다.
- 스킬: `.claude/skills/<이름>/SKILL.md`. 테스트가 필수 항목과 언급한 파일의 존재를 검사합니다.
- 헤드리스 호출: `artstudio/agents.py`의 `call()`. 도구 목록, 비용 상한, JSON Schema가 항상 붙습니다. 에이전트의 말은 작업 파일로 다시 확인합니다.
