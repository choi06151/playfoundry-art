# 기능 목록

다른 프로그램이 읽을 원본은 [`STUDIO_MANIFEST.json`](../../STUDIO_MANIFEST.json)의 `capabilities`입니다. 이 문서는 사람을 위한 설명입니다. `status`는 `verified`(실제 실행과 결과 확인), `partial`(일부 조건만 확인), `untested`(코드만 있음)입니다.

| ID | 하는 일 | 입력 → 출력 | 필요한 것 | 상태 |
|---|---|---|---|---|
| `asset3d.generate` | 모델, 텍스처, 리그, 애니메이션, LOD, FBX와 GLB | 에셋 명세 → 에셋 기록 | Blender | verified |
| `asset3d.import` | 외부 모델 정리, 리깅, 애니메이션, 도트 변환 | 모델 파일 → .blend, 스프라이트 | Blender | verified |
| `sprite.from3d` | 3D를 여러 방향 도트로 | 명세 → `sprites.json`과 시트 | Blender | verified |
| `sprite.direct` | 블루프린트에서 도트 캐릭터 | 명세 → `sprites.json`과 시트 | 없음 | verified |
| `voxel.environment` | 모듈식 복셀 환경 | 명세 → 에셋 기록 | Blender | verified |
| `qa.technical` | 메시, UV, 텍스처, 리그, 애니메이션, 스프라이트 검사 | 파일 → QA 보고서 | Blender | verified |
| `qa.visual` | 그림을 보고 판정 | 작업 ID → 판정 | 사람 또는 Claude CLI | verified |
| `request.natural_language` | 한 문장으로 끝까지 | 문장 → 작업 | Claude CLI | verified (소품 1건) |
| `engine.unity` | 시험용 Unity 프로젝트에서 검증 | 패키지 → 엔진 보고서 | Unity 6 | verified |
| `engine.unreal` | 시험용 Unreal 프로젝트에서 검증 | 패키지 → 엔진 보고서 | Unreal 5 | partial |
| `asset3d.ai` | Meshy, Tripo로 3D 생성 | 설명, 이미지 → 모델 | 유료 키 | untested |
| `reference.comfyui` | 레퍼런스 이미지 | 프롬프트 → PNG | ComfyUI | untested |

## 연동하는 쪽이 지킬 것

1. 시작할 때 `manifest`에서 `api_version`과 필요한 기능의 `status`를 확인합니다.
2. `doctor`의 `capabilities`로 **지금 이 PC에서** 되는지 확인합니다. 매니페스트는 코드의 능력, `doctor`는 환경의 상태입니다.
3. 결과는 경로가 아니라 `Metadata/asset_record.json`의 `qa`로 판단합니다. `technical`이 `FAIL`이면 패키지가 만들어지지 않습니다. `visual`이 `PENDING`이면 아직 아무도 그림을 보지 않은 것입니다.

## 일부러 하지 않는 것

- 다른 스튜디오의 인터페이스나 폴더 구조를 정하지 않습니다. 공통 Studio Core는 이벤트 훅과 매니페스트로 붙일 수 있습니다.
- 사용자의 Unity, Unreal 프로젝트를 스스로 열거나 고치지 않습니다.
- 유료 작업을 승인 없이 시작하지 않습니다.
