# 사용 설명서

## 1. 만들기

**말로 요청하기.** 오케스트레이터가 명세를 쓰고, 없는 블루프린트를 담당 에이전트에게 맡기고, 결과를 검사합니다. Claude CLI 로그인이 필요하고 호출마다 비용 상한(`limits.max_agent_cost_usd`)이 걸립니다.

```bash
uv run artstudio request "이끼 낀 돌 받침대 위에 떠 있는 푸른 수정"
uv run artstudio request "..." --spec-only      # 명세만 만들고 멈춤
```

Claude Code를 이 폴더에서 열고 평소처럼 부탁해도 같은 에이전트와 스킬을 씁니다.

**명세로 만들기.** 에이전트 없이 동작합니다. 명세는 짧아도 됩니다. 빠진 값은 기본값으로 채우고 `decisions`에 남깁니다.

```json
{"asset_name": "Grim_Reaper", "asset_type": "character", "pipeline": "3D+2D",
 "description": "A faceless reaper in a gray hood and cloak, carrying a scythe",
 "animations": ["Idle", "Walk", "Attack"], "pixel_art": {"directions": [4, 8]}}
```

```bash
uv run artstudio plan --spec Specs/Grim_Reaper.json       # 단계와 빠진 재료
uv run artstudio generate --spec Specs/A.json Specs/B.json
```

| 원하는 것 | `asset_type` | `pipeline` |
|---|---|---|
| 3D 캐릭터, 생물, 무기, 소품 | character, creature, weapon, prop | 3D |
| 위와 같고 도트 스프라이트까지 | 같음 | 3D+2D |
| 직접 그린 도트 캐릭터 | pixel_character | 2D |
| 복셀 환경 세트 | environment | 3D |

모든 항목은 [InputOutputSchemas.md](../Integration/InputOutputSchemas.md)에 있습니다.

## 2. 진행 상황과 중단

```bash
uv run artstudio generate --spec Specs/Grim_Reaper.json --detach   # 작업 ID만 받고 돌아옴
uv run artstudio jobs
uv run artstudio status <작업>
uv run artstudio cancel <작업>
uv run artstudio resume <작업>     # 끝난 단계는 다시 하지 않음
uv run artstudio retry <작업>      # 자동 보정을 버리고 원래 값으로 다시
```

PC가 꺼져도 `resume`으로 이어집니다.

## 3. 검수

기술 검사는 자동입니다. 고칠 수 있는 문제는 최대 3번까지 스스로 고칩니다. 겉모습은 누군가 봐야 하므로, 그 전까지 상태는 **Needs Review**입니다.

```bash
uv run artstudio review <작업> --approve "좋음"
uv run artstudio review <작업> --reject "낫이 너무 작음"
uv run artstudio review <작업> --auto      # visual-qa 에이전트가 이미지를 보고 판정
uv run artstudio repair <작업>             # 문제를 담당 에이전트에게 맡기고 다시 만듦
```

`Config/studio.toml`의 `visual_qa = "auto"`로 바꾸면 만들 때마다 자동으로 판정합니다.

## 4. 결과물

```
Output/Assets3D/Grim_Reaper/
  Source/      .blend 원본, 블루프린트
  Models/      FBX, GLB (모든 클립과 LOD 포함)
  Textures/    basecolor, orm, metallic_smoothness, emission
  Animations/  클립별 폴더: 뼈대만 든 FBX, 정보, 미리보기
  Sprites/     4Direction, 8Direction: 시트, 아틀라스, sprites.json
  Preview/     모델 시트, 애니메이션 GIF, 스프라이트 시트
  Unity/       엔진 검증 결과 (export --engine unity 를 실행했을 때)
  QA/          technical_report.json, visual_report.md
  Metadata/    asset_record.json(ID, 버전, 체크섬), import.json(엔진용)
```

## 5. 이미 있는 모델 쓰기

```bash
uv run artstudio rig      --input body.glb --out rigged.blend --type humanoid
uv run artstudio animate  --input rigged.blend --out anim.blend --clips Idle,Walk,Attack
uv run artstudio pixelize --input anim.blend --out sprites --size 64 --directions 8
uv run artstudio validate --input anim.blend --budget 10000
uv run artstudio export   --input anim.blend --out exported
```

모델은 T 포즈로, 발바닥이 바닥에, 앞이 -Y(Blender 기준)를 보게 둡니다. FBX와 GLB의 일반적인 방향이면 그대로 됩니다.

## 6. 수정하기

- **모양:** `Templates/Characters/<이름>.json`의 부품을 고치고 다시 `generate`.
- **동작:** `Templates/Animations/<프리셋>/<클립>.json`.
- **화풍:** `StyleProfiles/*.json`에서 톤 수, 대비, 외곽선 색.
- **크기, 방향, 색 수:** 명세.

바뀐 단계부터만 다시 만듭니다. `Output/` 안의 파일을 직접 고치면 다음 생성 때 그 버전이 `Output/Versions/`로 옮겨지므로, 원본 데이터를 고치는 편이 낫습니다.

## 종료 코드

| 코드 | 뜻 |
|---|---|
| 0 | 완료 |
| 1 | 실패 또는 취소 |
| 2 | 입력 오류 |
| 3 | 패키지는 나왔고 겉모습 검수가 남음 |
| 4 | 기술 검사 실패로 패키지를 만들지 않음 |
