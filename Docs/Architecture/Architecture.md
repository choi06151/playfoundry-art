# 구조

## 한눈에 보기

```
사람 / 다른 프로그램
   │  CLI · Python API · MCP          (셋 다 artstudio/api.py를 부른다)
   ▼
artstudio/        명세 검증 → 작업 → 단계 실행 → 검사 → 보정 → 패키지
   │                                   │
   ├─ adapters/   Blender, Aseprite, Unity, Unreal, ComfyUI, Meshy, Tripo
   ├─ pixel/      도트 처리 (numpy)
   ├─ qa/         스프라이트 검사
   └─ agents.py   Claude CLI로 역할별 에이전트 호출 (선택)
Scripts/          Blender 안에서 도는 스크립트
Templates/        모양, 리그, 동작 데이터
Schemas/          주고받는 JSON의 규격
.claude/          에이전트 9개, 스킬 43개
```

핵심 생각은 하나입니다. **에이전트는 데이터를 쓰고, 스크립트는 그 데이터를 에셋으로 만듭니다.** 에이전트가 Blender를 직접 만지지 않으므로 결과를 다시 만들고, 비교하고, 일부만 고칠 수 있습니다.

## 파이프라인

```
3D      model → texture → rig → animate → lod → validate → preview → export
3D→2D                                      └→ passes → sprites → validate_sprites
2D      sprites → validate_sprites
복셀    model → lod → validate → preview → export
```

각 단계의 출력 폴더 이름은 입력의 해시입니다(`Workspace/Cache/<단계>-<해시>`). 이 규칙 하나가 체크포인트, 재개, 캐시를 모두 맡습니다. 입력이 같으면 다시 하지 않고, 스크립트나 블루프린트가 바뀌면 그 단계부터 다시 합니다. 상태 파일과 실제 결과가 어긋날 일이 없습니다.

### 보정

검사가 실패하면 `repair_rules`가 문제 코드에 맞춰 해당 단계의 매개변수를 바꿉니다. 매개변수가 바뀌면 해시가 바뀌어 그 단계부터 다시 돕니다. 멈추는 조건은 셋입니다: 고칠 규칙이 없음, 고쳤는데 같은 문제가 남음, 3회 도달. 이때 상태는 Needs Review이고 패키지를 만들지 않습니다.

매개변수로 안 되는 문제는 `artstudio repair`가 담당 에이전트에게 원본 데이터 수정을 맡깁니다.

## 에이전트

| 에이전트 | 맡는 일 | 쓰는 것 |
|---|---|---|
| orchestrator | 명세, 위임, 취합 | `Specs/` |
| art-director | 화풍, 비율, 일관성 | `StyleProfiles/` |
| artist-3d | 모양, UV, 재질, LOD | `Templates/{Weapons,Characters,Creatures,Environment}` |
| rigging-animator | 뼈대, 가중치, 동작 | `Templates/{Rigs,Animations}` |
| pixel-artist | 도트, 팔레트, 시트 | `Templates/PixelCharacters` |
| technical-qa | 스크립트 검사 해석 | 없음 (읽기 전용) |
| visual-qa | 이미지를 보고 판정 | 없음 (Bash도 없음) |
| integration | 엔진 임포트와 검증 | `Adapters/` |
| research-tooling | 도구와 라이선스 조사 | `Docs/Research/`, `Scripts/` |

만든 에이전트가 자기 결과를 판정하지 않습니다. visual-qa는 읽기 도구만 가지며 기술 보고서가 아니라 이미지를 근거로 판정합니다. 실제로 사신은 기술 검사를 통과한 뒤 여기서 FAIL을 받았습니다.

## 3D → 도트

렌더 이미지를 줄이지 않습니다. Blender가 재질 번호, 밝기, 깊이를 6배 크기로 내보내면 칸마다 가장 많은 재질을 고르고, 밝기를 그 재질의 톤으로 바꾸고, 깊이 차이로 그림자 선을 넣은 뒤 외곽선을 두릅니다. 그래서 중간색이 생기지 않고 모든 프레임이 같은 팔레트를 씁니다. 모든 방향을 인스턴스로 늘어놓고 한 번에 렌더하므로 384프레임이 1분 안팎입니다.

## 동작 엔진

동작은 리그와 무관한 데이터입니다. 거리는 다리와 팔 길이 비율, 회전은 캐릭터 축 기준이라 같은 Walk가 키가 다른 캐릭터에 맞습니다. 발은 IK로 바닥에 고정하고, 천과 꼬리는 스프링으로 계산하고, 끝에 모두 FK 키로 굽습니다. 엔진에는 IK가 필요 없습니다.

## 동시 실행

- Blender는 설치당 한 번에 하나만 돕니다(`Workspace/blender_slot.lock`). VRAM 8GB에서 겹치면 불안정합니다.
- 작업마다 폴더가 따로 있고, 단계 출력은 임시 폴더에 만든 뒤 이름을 바꿔 완성합니다. 중간에 꺼져도 반쯤 된 결과가 남지 않습니다.
- 패키지를 바꿀 때는 에셋 단위로 잠급니다.

## 선택과 이유

| 선택 | 이유 |
|---|---|
| Blender MCP 대신 헤드리스 CLI | 재현 가능하고 창이 필요 없습니다. 커뮤니티 MCP는 헤드리스를 거부하거나 기본 설정이 외부에 열립니다 |
| Rigify를 기본 리그로 쓰지 않음 | 뼈가 수백 개라 엔진용으로 다시 줄여야 합니다. 사람이 다듬을 때의 컨트롤 리그로만 씁니다 |
| AI 3D를 기본에서 뺌 | 유료이거나 VRAM이 모자라거나 한국에서 라이선스가 없습니다. 어댑터는 있습니다 |
| MCP 서버를 직접 구현 | 표준 입출력 JSON-RPC 약 100줄이면 충분하고 의존성이 늘지 않습니다 |
| 데이터베이스 없음 | 작업 수가 적고, 파일이면 사람이 열어 볼 수 있습니다 |
