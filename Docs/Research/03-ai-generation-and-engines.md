# 03. AI 생성 백엔드와 게임 엔진 자동화 조사

- 확인일: 2026-12-24
- 대상 PC: Windows 11, RTX 4060 Laptop 8GB VRAM, RAM 32GB, 디스크 여유 약 12GB, Blender 5.2.3, Unity 6000.3.22f1, UE 5.8, Python 3.12
- 대체 PC 가정: RX 9070 XT (gfx1201)
- 하지 않은 것: 모델 다운로드·설치, 회원가입, 유료 API 호출. 따라서 **모든 도구의 결과물 품질은 미검증**이고, API 응답도 실제 호출이 아닌 공식 스펙으로 확인했다.

근거 표기: **[소스]** 소스·LICENSE·README 직접 읽음 / **[메타]** GitHub·Hugging Face 메타데이터 / **[공식]** 공식 문서 / **[2차]** 검색 요약·제3자 / **[추정]** 위 근거로 계산하거나 판단 / **[미검증]**

## 1. 결론

1. **3D 생성은 클라우드 API 어댑터로 붙이고 기본값은 꺼 둔다.** 텍스처까지 만드는 최신 공개 모델은 8GB VRAM 또는 12GB 디스크에 걸린다.
2. **Meshy v2를 먼저, Tripo v3를 두 번째로 구현한다.** Meshy는 OpenAPI 스펙이 공개되어 스키마 테스트가 쉽고, 캐릭터 한 벌의 단가도 낮다. Tripo는 구독 없는 종량제라 사용량이 적을 때 대안이 된다.
3. **구버전 API로 만들면 안 된다.** Meshy v1은 2027-03-15에 중단되고, Tripo v2는 2026-10-31에 종료되었다.
4. **Hunyuan3D 2.0/2.1은 제외한다.** 라이선스가 한국을 허용 지역에서 빼며, 지역 밖에서는 결과물 사용도 금지한다.
5. **ComfyUI는 선택형 HTTP 백엔드로만 설계한다.** 8GB VRAM은 가능한 범위지만 디스크를 먼저 확보해야 한다.
6. **엔진 연동은 배치 실행이 기본이다.** Unity는 `-executeMethod`, Unreal은 `-run=pythonscript`를 쓰고 MCP는 대화형 보조로 둔다.

## 2. 상용 3D API: Meshy와 Tripo

### 2.1 비교

| 항목 | Meshy API v2 | Tripo API v3 |
|---|---|---|
| 기능 범위 | 텍스트·이미지·다중 이미지→3D, 리메시, UV, 리텍스처, 리깅, 애니메이션, 텍스트/영상→모션, 이미지 생성 [공식] | 텍스트·이미지·멀티뷰→3D, 텍스처, 변환, 분할, 리토폴로지, UV, 리깅, 리타깃, 이미지 생성 [공식] |
| 자동화 가능성 | 높음. 비동기 작업, 폴링, SSE, 웹훅 [공식] | 높음. 비동기 작업, 폴링, 일괄 조회 [공식] |
| MCP | 호스팅형 `https://mcp.meshy.ai/mcp`. 로컬 MCP 패키지는 2027-03-15 중단 [소스] | `tripo-mcp`는 2025-04-14 이후 push 없음, `Tripo-Studio-MCP`는 라이선스 표기 없음 [메타] |
| Python API | 이번 조사에서 공식 SDK 확인 안 함. REST 직접 호출 권장 | 공식 `tripo3d` 1.x, MIT, async [소스] |
| CLI | `meshy-cli` (npm), 작업 생성은 Pro 이상 [공식] | 공식 CLI 있음 [공식] |
| GPU 호환성 | 클라우드라 AMD/NVIDIA 무관 | 클라우드라 AMD/NVIDIA 무관 |
| 상업적 이용 | 유료: 소유권 보유, 비공개 가능. 무료: CC BY 4.0, 출처 표기 필요 [공식 도움말] | 유료: 입력·출력 권리 대체로 보유. **무료: Tripo가 모든 권리 보유** [공식 약관 5.2] |
| 유지보수 | 활발. v2 문서와 이전 안내 제공 [공식] | 활발. SDK push 2026-11-30 [메타] |
| 외부 API 의존성 | 전적으로 의존 | 전적으로 의존 |
| 비용 구조 | API는 Pro 이상. Pro 월 $20 [공식 도움말], 월 1,000크레딧 [2차] | 종량제, 1크레딧 = $0.01 [공식] |
| 엔진 호환성 | GLB/FBX/OBJ/USDZ/STL. 골격 `mixamo`, `unity_humanoid`, `ue5_mannequin` 등 [공식] | GLB/FBX 등. 골격 `mixamo`, `unity`, `unreal`, `vrm` 등 [공식] |
| 확장성 | 초당 20요청. 동시 작업 Pro 10 [공식] | 동시 작업 H 시리즈 10, P 시리즈 5, 이미지 1 [공식] |
| 결과 보관 | 완료 후 3일. 링크는 `expires_at`에 만료 [공식] | 기본 최소 7일. `files_expire_at` 확인 [공식] |
| 결과물 품질 | 미검증 | 미검증 |

### 2.2 비용 예시

Meshy는 Pro 1,000크레딧/$20을 기준으로 1크레딧 = $0.02로 환산했다 [추정]. 크레딧 수와 Tripo 가격은 공식 가격표 값이다.

| 작업 | Meshy | Tripo |
|---|---|---|
| 이미지→3D, 텍스처 포함 | 30크레딧(`latest`), 15크레딧(`meshy-t2.5`) | H3.1 $0.30, H3.5 $0.40, P1 $0.50, P2 $1.10 |
| 자동 리깅 | 5크레딧 | $0.25 |
| 리깅 가능 여부 검사 | 1크레딧 | 무료 |
| 라이브러리 애니메이션 1개 | 3크레딧 | $0.10 |
| 캐릭터 + 리깅 + 애니메이션 3개 | 29크레딧, 약 $0.58 | H3.1 기준 $0.85, P1 기준 $1.05 [추정] |

- Meshy Pro의 월 크레딧은 이월되지 않는다. 사용량이 적으면 실제 단가는 위보다 높아진다.
- Meshy 요금 페이지는 403으로 직접 읽지 못했다. Pro 크레딧 수는 결제 전에 다시 확인해야 한다.
- Tripo는 실패·취소 작업에 과금하지 않는다 [공식]. Meshy 문서도 실패한 생성은 과금하지 않는다고 설명한다 [공식].
- Tripo의 최소 충전액과 무료 크레딧은 확인하지 못했다. API 충전 사용자가 약관의 "Paid User"에 해당하는지도 결제 전에 확인하는 편이 안전하다.

### 2.3 Meshy v2 어댑터 계약

근거: 공식 `openapi.json` [공식]. 실호출은 미검증.

- 기본 URL: `https://api.meshy.ai/openapi/v2`
- 인증: `Authorization: Bearer msy_...`
- 생성 응답: `202`와 작업 객체. `Location`, `Retry-After` 헤더 포함. 작업 ID는 `id`를 읽는다.

| 메서드와 경로 | 주요 요청 필드 |
|---|---|
| `POST /text-to-3d` | `prompt`(최대 800자), `ai_model`, `should_texture`, `texture_model`, `enable_pbr`, `texture_resolution`, `topology`, `target_polycount`, `pose_mode`, `target_formats`, `auto_size`, `origin_at` |
| `POST /image-to-3d` | `image_url`(공개 URL 또는 data URI) 또는 `input_task_id`. 나머지는 위와 유사 |
| `POST /rigging` | `input_task_id` 또는 `model_url`(GLB), `animation_type`, `height_meters`, `skeleton_template`, `include_fingers` |
| `POST /animations` | `rig_task_id`(필수), `action_id` 또는 `action_ids`(2~10개) 또는 `motion_task_id`, `post_process` |
| `GET /animations/library` | 쿼리 `search`, `category`, `sub_category`, `action_ids` |
| `GET /tasks/{id}` | 모든 작업의 공통 조회 |
| `GET /tasks/{id}/stream`, `DELETE /tasks/{id}` | SSE 스트림, 삭제 |
| `GET /balance` | 응답 `balance`, `monthly_credits`, `permanent_credits`, `monthly_resets_at` |

작업 객체:

- 공통: `id`, `type`, `status`, `progress`, `created_at`, `started_at`, `finished_at`, `expires_at`, `preceding_tasks`, `consumed_credits`, `task_error`, `input`, `output`
- `status`: `PENDING`, `IN_PROGRESS`, `SUCCEEDED`, `FAILED`, `CANCELED`
- 3D 출력: `output.model_urls.{glb,fbx,obj,mtl,usdz,stl,...}`, `output.thumbnail_url`, `output.texture_urls[]`(`base_color`, `metallic`, `roughness`, `normal`, `metallic_roughness`, `emission`), `output.face_count`
- 리깅 출력: `output.rigged_character_glb_url`, `output.rigged_character_fbx_url`, `output.basic_animations.{walking,running}_*`
- 애니메이션 출력: `output.animation_glb_url`, `output.animation_fbx_url`, `output.processed_*`
- `task_error`: `type`, `code`, `message`, `doc_url`. `timeout`, `service_unavailable`, `server_error`는 재시도하고 `invalid_input`은 입력을 고친다.

구현 주의:

- 텍스처를 만들 때 **`texture_model`이 필수**다. 값은 `meshy-7`, `meshy-n1`, `meshy-6-lite`이며 빠지면 400이다.
- 정의되지 않은 필드를 보내면 400 `parameter_unknown`이다.
- `target_formats` 기본값이 다르다. image-to-3d는 `["glb"]`, text-to-3d는 GLB·OBJ·FBX·STL·USDZ다.
- 리깅 입력은 최대 380,000삼각형이고 캐릭터가 +Z를 향해야 한다.
- 동시 작업 초과 429 `pending_task_limit_reached`에는 `Retry-After`가 없다.

### 2.4 Tripo v3 어댑터 계약

근거: 공식 문서 [공식]. 실호출은 미검증.

- 기본 URL: `https://openapi.tripo3d.ai/v3`
- 인증: `Authorization: Bearer {api_key}`
- 성공 응답: `{"code":0,"data":{...}}`. 생성 시 `data.task_id`
- 오류 응답: `code`, `status`, `message`, `suggestion`, `request_id`

| 메서드와 경로 | 주요 요청 필드 |
|---|---|
| `POST /generation/text-to-model` | `prompt`(필수, 최대 1024자), `model`(필수), `negative_prompt`, `model_seed`, `face_limit`, `texture`, `pbr`, `texture_quality`, `geometry_quality`, `auto_size`, `quad`, `smart_low_poly` |
| `POST /generation/image-to-model` | `input`(필수: file_token, URL, task_id 중 하나), `model`(필수), `enable_image_autofix`, `texture_alignment`, `orientation`, 이하 유사 |
| `POST /files` | multipart `file` → `data.file_token` |
| `POST /animations/rig` | `input`(필수), `model`, `rig_type`, `spec`, `out_format`(`glb`/`fbx`) |
| `POST /animations/retarget` | `input`(필수, 리깅 작업의 task_id만), `animation` 또는 `animations`(최대 5개), `out_format`, `export_with_geometry`, `animate_in_place` |
| `GET /tasks/{task_id}` | 작업 조회 |
| `GET /account/balance` | 응답 `balance`, `frozen`, `currency`, `balance_amount`, `frozen_amount` |

그 밖에 `POST /animations/rig-check`, `POST /models/convert`, `POST /tasks/list`가 문서 목록에 있다. 이 세 개의 요청 필드는 읽지 않았다.

작업 객체(`data`):

- `task_id`, `type`, `status`, `progress`(생략 가능), `output`, `credits_consumed`, `cost_amount`, `currency`, `files_expired`, `files_expire_at`, `created_at`, `completed_at`, `error_code`, `error_message`
- `status`: `queued`, `running`, `success`, `failed`, `cancelled`. 과거 응답의 `banned`, `expired`도 종료로 처리하고, 모르는 값은 제한 시간을 두고 기다린다.
- 출력: `output.model_url`, `output.rendered_image_url`. 리깅과 리타깃도 `output.model_url`이다.

구현 주의:

- 생성 모델 ID: `v3.5-20261108`, `v3.1-20260211`, `v3.0-20250812`, `P1-20260311`, `P2-20260801`
- `v3.5`는 `quad`와 `smart_low_poly`를 받지 않는다(400/1004). 게임용 저폴리는 P 시리즈나 v3.1을 쓴다.
- `quad=true`는 H 시리즈에서 출력을 FBX로 강제한다.
- 리깅 기본 모델은 `v1.0-20240301`이다. 사람형에는 `v3.0-20260909`를 명시한다. 입력은 150MB, 100,000면 이하다.
- 리타깃 프리셋은 리깅 버전에 묶인다. `preset:idle`은 v3.0 사람형, `preset:biped:*`는 v1.0용이다.
- 후처리할 모델에는 `export_orientation`을 지정하지 않는다. 작업은 성공으로 표시되면서 방향이 틀어질 수 있다.
- 429는 두 종류다. `1007`은 요청 빈도, `2000`은 동시 작업 초과다.

## 3. 공개 3D 모델

디스크는 Hugging Face 저장소 파일 합계이며 Python/CUDA 환경은 제외했다. VRAM은 각 README의 값이다.

| 모델 | 기능 범위 | VRAM | 디스크 | OS / GPU | 라이선스와 상업적 이용 | 최근 push | 이 PC 판정 |
|---|---|---|---|---|---|---|---|
| TRELLIS | 이미지→3D, 텍스처 | 16GB 이상 | 3.3GB | Linux만 테스트, NVIDIA | 코드·모델 MIT, 일부 하위 모듈 별도 | 2026-10-27 | 불가 |
| TRELLIS.2 원본 | 이미지→3D, PBR | 24GB 이상 | 16.2GB | Linux만 테스트, NVIDIA | MIT. 단 nvdiffrast는 비상업 전용 | 2026-07-10 | 불가 |
| TRELLIS.2 (ComfyUI int8) | 위와 같음 | 미검증 | 약 8.5GB + ComfyUI | ComfyUI 지원 환경 | 재배포 카드 MIT, DINOv3 조건 미검증 | 2026-09에 메모리 개선 커밋 | 디스크 확보 후 실험 |
| Pixal3D (TencentARC) | 이미지→3D, PBR | 저VRAM 모드 있음, 12GB부터 [2차] | 46.0GB, ComfyUI int8 약 8.9GB | ComfyUI 통합 | MIT, 지역 제한 문구 없음 | 2026-09-01 | 보류 |
| Hunyuan3D-2.0 | 형상 + 텍스처 | 형상 6GB, 전체 16GB | 전체 74.9GB | Win/Linux/macOS | **한국·EU·영국 제외** | 2025-10-28 | **라이선스로 제외** |
| Hunyuan3D-2.1 | 형상 + PBR | 형상 10GB, 텍스처 21GB, 전체 29GB | 14.9GB | Win/Linux/macOS | **한국·EU·영국 제외** | 2026-12-23 | **라이선스로 제외** |
| Stable Fast 3D | 이미지→3D, 텍스처 | 약 6GB | 4.0GB | Windows 실험적, CUDA/MPS | 연매출 $1M 미만 무료, 상업 이용 시 등록 필요 | 2025-01-22 | 가능 후보 |
| SPAR3D | 이미지→3D, 텍스처 | 10.5GB, 저VRAM 약 7GB | 7.3GB | Windows 실험적, CUDA/MPS | Stability 커뮤니티 라이선스(본문은 SF3D 것만 읽음) | 2025-05-05 | 빠듯함 |
| TripoSR | 이미지→3D | 약 6GB | 1.7GB | OS 제한 미검증 | 코드·모델 MIT | 2026-06-04 | **가장 가벼운 후보** |
| TripoSG | 이미지→형상 | 8GB 이상 | 7.9GB | CUDA | MIT. 데모 배경 제거 RMBG-1.4는 비상업, FlashVDM은 별도 조건 | 2026-12-24 | 매우 빠듯함 |
| Step1X-3D | 형상 + 텍스처 | 27~29GB | 19.6GB | CUDA | Apache-2.0 | 2025-09-08 | 불가 |
| UniRig | 자동 리깅 | 8GB 이상 | 11.5GB(학습 데이터 포함) | CUDA | MIT | 2026-06-04 | 빠듯함 |

공통 항목:

| 항목 | 공개 모델 전반 |
|---|---|
| 자동화 가능성 / Python API / CLI | Python 추론 코드 기반. 래퍼 작성이 필요하다 |
| MCP | 확인 안 함 |
| AMD 호환성 | 원본 저장소는 대부분 CUDA 전제다. RX 9070 XT 동작은 미검증 |
| 외부 API 의존성 / 비용 | 실행 시 없음 / 무료 |
| 엔진 호환성 | GLB·OBJ 등 메시 출력 후 Blender 정리 단계가 필요하다 [추정] |
| 확장성 | 단일 GPU에서 순차 처리 [추정] |
| 결과물 품질 | 전부 미검증 |

### 3.1 Hunyuan3D 라이선스

2.0과 2.1의 LICENSE를 직접 읽었다 [소스].

- 서두: "DOES NOT APPLY IN THE EUROPEAN UNION, UNITED KINGDOM AND SOUTH KOREA"
- Territory 정의도 세 지역을 제외한다.
- 사용 제한 조항은 지역 밖에서 모델뿐 아니라 **Output의 사용·복제·수정·배포·표시**도 금지한다.
- 따라서 한국에서 만드는 파이프라인에는 넣지 않는다. 해외 서버에서 실행하는 우회도 결과물을 한국에서 쓰면 같은 조항에 걸릴 수 있다. 이 부분은 법률 자문이 아니다.
- 2.0/2.1 이후의 공개 가중치는 찾지 못했다. Omni와 Part의 라이선스 본문은 읽지 않았다.

### 3.2 TRELLIS.2의 숨은 제약

모델은 MIT지만 README가 명시한 의존성 nvdiffrast의 LICENSE 3.3은 연구·평가 목적의 비상업 사용만 허용한다 [소스]. 원본 파이프라인을 상업용으로 쓰려면 이 의존성을 별도로 해결해야 한다. ComfyUI 내장 구현이 nvdiffrast를 쓰는지는 확인하지 않았다.

## 4. ComfyUI

| 항목 | 내용 |
|---|---|
| 기능 범위 | 노드 기반 이미지·영상·3D 추론. Pixal3D/TRELLIS.2 공식 템플릿 있음 [공식] |
| 자동화 가능성 | 높음. 로컬 HTTP API [소스] |
| MCP | 확인 안 함 |
| Python API / CLI | HTTP로 워크플로 JSON 제출. 서버 실행 옵션은 CLI로 제공 [소스] |
| NVIDIA | 지원. 8GB도 가능. README는 최저 4GB VRAM + 8GB RAM 실행을 주장 [소스] |
| AMD (Windows) | ROCm으로 지원. AMD 포터블 빌드 제공, RX 9070 XT는 `device-gfx1201` [소스] |
| DirectML | **2026-11-11 지원 제거** [메타: 커밋 c5751c81] |
| 상업적 이용 | GPL-3.0. 별도 프로세스로 HTTP 호출하고 코드를 섞거나 함께 배포하지 않는 구성을 권장 [추정]. 모델 라이선스는 별개 |
| 유지보수 | 매우 활발. v0.50.0 (2026-12-23) [메타] |
| 외부 API / 비용 | 로컬 무료. `--offline`으로 유료 API 노드 차단 [소스] |
| 디스크 | 포터블 압축 파일 NVIDIA 1.97GB, AMD 1.59GB. 압축 해제 크기는 미검증 |
| 엔진 호환성 | PNG 등 결과 파일을 후처리해 전달 |
| 확장성 | 큐 기반. 커스텀 노드는 별도 라이선스·보안 검토 필요 |
| 결과물 품질 | 미검증 |

### 4.1 API

`server.py`에서 확인한 경로 [소스]:

- `POST /prompt`: 본문 `prompt`(API 형식 워크플로), 선택 `client_id`, `prompt_id`(소문자 UUID), `extra_data`, `front`, `number`
- `GET /history/{prompt_id}`: 완료 결과 조회
- `GET /view`: 결과 파일 받기
- `GET /ws`, `POST /upload/image`, `GET /system_stats`, `GET /object_info`, `GET /queue`, `POST /interrupt`, `POST /free`
- 신규: `GET /api/jobs/{job_id}`, `POST /api/jobs/{job_id}/cancel`

`/history` 응답과 `/view` 쿼리의 세부 필드는 이번에 읽지 않았다. 어댑터 작성 시 설치한 버전의 소스에 맞춘다.

### 4.2 체크포인트 후보

| 모델 | 필요 파일 | 라이선스 [메타] | 판단 |
|---|---|---|---|
| SDXL 1.0 + `nerijs/pixel-art-xl` | 6.94 + 0.17GB | openrail++ / creativeml-openrail-m | **픽셀 아트 1순위.** 사용 제한 조항 확인 필요 |
| FLUX.2 klein 4B | 7.75 + 인코더 fp4 3.85 + VAE 0.34 = 약 11.9GB | Apache-2.0 | 콘셉트 아트 후보. 디스크 확보 필요 |
| Z-Image Turbo | nvfp4 4.51 + 인코더 5.63GB + VAE | Apache-2.0 | 콘셉트 아트 후보 |
| SD 1.5 | 4.27GB | creativeml-openrail-m | 디스크가 부족할 때 차선 |
| FLUX.2 klein 9B | 18.16GB 이상 | 비상업 라이선스 | 제외 |

- 라이선스는 모델 카드 메타데이터로만 확인했고 본문은 읽지 않았다.
- 8GB에서의 속도와 품질은 모두 미검증이다.
- SDXL 조합만 해도 압축 파일 포함 약 9.1GB이고 압축 해제분이 더해진다. **여유 12GB에서는 설치하지 않는다.** 최소 30GB 확보를 권장한다 [추정].
- 생성 이미지는 실제 픽셀 격자에 맞지 않을 수 있다. 축소, 팔레트 양자화, 격자 정렬을 코드로 처리하는 단계가 필요하다 [추정].

## 5. RX 9070 XT를 쓰는 경우

| 경로 | 상태 | 판단 |
|---|---|---|
| ROCm + PyTorch (Windows) | AMD Windows 문서에 RX 9070 XT와 ROCm 7.2.1 기재 [공식]. ComfyUI는 ROCm 10.0 + PyTorch 2.13 설치법 제공 [소스] | **1순위** |
| DirectML | ComfyUI에서 제거됨 | 사용 안 함 |
| Vulkan | `stable-diffusion.cpp`(MIT, 2026-12-23 push)가 Windows Vulkan·ROCm 바이너리 배포. SDXL, FLUX.2 klein, Z-Image 지원 [소스·메타] | 이미지 생성 예비 경로 |
| 공개 3D 모델 | 원본은 대부분 CUDA 전제 | 미검증. 클라우드 API 우선 |

AMD의 Windows 문서는 전체 ROCm 스택이 아직 Windows에서 지원되지 않는다고 명시한다 [공식]. 어느 GPU인지는 실행 시 감지해 백엔드를 고르게 한다.

## 6. 엔진 자동화

| 항목 | Unity 배치 | Unity CLI / MCP | Unreal Python 커맨드렛 | Unreal MCP (5.8) |
|---|---|---|---|---|
| 기능 범위 | Editor의 정적 C# 메서드 실행 | 실행 중인 Editor 제어, 빌드, 테스트 | UI 없이 Python 스크립트 실행 | 에디터 도구를 MCP로 노출 |
| 자동화 | 높음, CI 적합 | 높음 | 높음. 레벨은 직접 로드 | 중간. 에디터 실행 중 사용이 기본 |
| MCP | 없음 | `unity mcp` | 없음 | 공식 플러그인 |
| Python API | 없음(C#) | 없음 | 내장 Python 3.11.8 | HTTP 클라이언트 |
| CLI | `-projectPath`, `-executeMethod`, `-logFile`, `-quit` | `unity command`, `unity eval` | `UnrealEditor-Cmd.exe <uproject> -run=pythonscript -script=...` | `-ModelContextProtocolStartServer`, `-ModelContextProtocolPort=N` |
| GPU | 특정 벤더 요구 확인 안 함 | 왼쪽과 같음 | 왼쪽과 같음 | 왼쪽과 같음 |
| 상업적 이용 / 비용 | Unity 약관 적용 | CLI 무료, Unity AI 구독 불필요 | Epic EULA 적용 | Epic EULA 적용 |
| 상태 | 정식 문서 | 공식 | Experimental | **Experimental** |
| 외부 API | 없음 | 로컬 연결 | 없음 | 로컬 연결 |
| 확장성 | C# 메서드 추가 | 패키지 기반 | 스크립트 추가 | 툴셋 추가 |
| 결과물 품질 | 해당 없음, 실행 미검증 | 미검증 | 미검증 | 미검증 |

근거는 모두 공식 문서이며, Unity·Epic 약관 본문은 읽지 않았다.

- **Unity 공식 MCP가 바뀌었다.** `com.unity.ai.assistant` 안의 MCP 서버는 사용 중단되었고 Unity CLI의 `unity mcp`가 대체한다. Unity 6.0 LTS 이상이 필요하므로 현재 6000.3에 맞다. 설정은 `unity pipeline install`, `unity mcp configure claude` 순서다.
- **커뮤니티 Unity MCP**: `CoplayDev/unity-mcp`(MIT, Unity 2021.3~6.x, Python 3.10+, v10.3.0), `IvanMurzak/Unity-MCP`(Apache-2.0, 2.2.0). 둘 다 2026-12-23 push로 활발하다. 공식 CLI로 부족할 때만 쓴다.
- **Unity 주의**: 비동기 작업 중 `-quit`은 멈춤을 일으킬 수 있다. 메서드에서 `EditorApplication.Exit(code)`로 종료 코드를 명시한다. `-batchmode` 항목 본문은 따로 읽지 않았다.
- **Unreal MCP**: Unreal MCP와 All Toolsets 플러그인이 필요하다. 5.8은 자동 시작이 꺼져 있고 기본 주소는 `http://127.0.0.1:8000/mcp`다. 콘솔에서 `ModelContextProtocol.StartServer`로 켜고 `ModelContextProtocol.GenerateClientConfig ClaudeCode`로 설정을 만든다. HTTP/SSE만 지원한다.
- **보안**: 5.9 문서는 이 서버에 인증이 없으므로 외부에 노출하지 말라고 경고한다. 5.8에도 같은 원칙을 적용한다.
- 최신 문서 URL은 5.9 내용(자동 시작 기본 켜짐)을 보여 준다. 5.8에서는 `application_version=5.8`을 붙여 확인한다.
- `chongdashu/unreal-mcp`는 라이선스 표기가 없고 2025-04-22 이후 push가 없어 제외한다.

## 7. 권장 구성

| 영역 | 기본 | 선택 | 제외 |
|---|---|---|---|
| 3D 생성 | 없음(절차적 Blender) | Meshy v2 → Tripo v3 | Hunyuan3D, Meshy v1, Tripo v2 |
| 로컬 3D | 없음 | TripoSR 실험 | TRELLIS 원본, Step1X-3D |
| 2D 생성 | 없음 | ComfyUI + SDXL + pixel-art-xl | FLUX.2 klein 9B, DirectML |
| Unity | `-executeMethod` | `unity mcp` | 구 AI Assistant 내장 MCP |
| Unreal | `-run=pythonscript` | 공식 Unreal MCP | `chongdashu/unreal-mcp` |

구현 원칙:

1. 공통 인터페이스는 `submit → poll → download → normalize`로 둔다. 업체별 상태값은 내부 상태로 변환한다.
2. API 키는 환경 변수로만 받고, 키가 없으면 해당 백엔드를 비활성화한다.
3. 유료 작업은 예상 비용 표시, 예산 상한, 명시적 승인 뒤에만 제출한다.
4. 성공 즉시 파일을 내려받는다. URL은 만료되므로 저장하지 않는다.
5. 애셋마다 업체, 모델 ID, 작업 ID, 요금제, 생성일, 입력 출처, 라이선스를 기록한다.
6. 생성 결과는 Blender에서 스케일, 축, 폴리곤 수, UV, 머티리얼을 검사한 뒤 엔진으로 보낸다.

사용자 결정이 필요한 항목: 유료 API 사용 여부와 업체, 월 예산, 디스크 확보, 실제 GPU 확인.

## 8. 확인하지 못한 것

- 모든 생성 결과의 품질과 실제 소요 시간
- 두 API의 실제 응답, Meshy 이용약관 본문(403), Tripo 최소 충전액
- ComfyUI에서 TRELLIS.2/Pixal3D의 8GB 동작
- RX 9070 XT에서의 공개 3D 모델 동작
- 이미지 체크포인트와 DINOv3의 라이선스 본문
- Unity·Unreal 명령의 이 PC 실행 결과

"최근 push"는 GitHub `pushed_at` 값이며 기본 브랜치의 마지막 커밋일과 다를 수 있다.

## 9. 출처 (확인일 2026-12-24)

**Meshy**
- https://docs.meshy.ai/llms.txt
- https://docs.meshy.ai/api/v2/openapi.json
- https://docs.meshy.ai/en/api/pricing
- https://docs.meshy.ai/en/api/rate-limits
- https://docs.meshy.ai/en/webapp/pricing
- https://help.meshy.ai/en/articles/16102098-can-i-use-meshy-assets-commercially
- https://help.meshy.ai/en/articles/12062933-which-meshy-plan-is-right-for-you-free-vs-pro-vs-premium-vs-ultra
- https://github.com/meshy-dev/meshy-mcp-server

**Tripo**
- https://developers.tripo3d.ai/en/docs/introduction.md
- https://developers.tripo3d.ai/en/docs/generation-text-to-model/standard.md
- https://developers.tripo3d.ai/en/docs/generation-image-to-model/standard.md
- https://developers.tripo3d.ai/en/docs/generation-image-to-model/p.md
- https://developers.tripo3d.ai/en/docs/task-query.md
- https://developers.tripo3d.ai/en/docs/files.md
- https://developers.tripo3d.ai/en/docs/animations-rig.md
- https://developers.tripo3d.ai/en/docs/animations-retarget.md
- https://developers.tripo3d.ai/en/docs/billing.md
- https://developers.tripo3d.ai/en/docs/rate-limits.md
- https://developers.tripo3d.ai/en/pricing.md
- https://developers.tripo3d.ai/en/terms
- https://github.com/Tripo-Developer/tripo-python-sdk

**공개 3D 모델**
- https://github.com/microsoft/TRELLIS
- https://github.com/microsoft/TRELLIS.2
- https://github.com/NVlabs/nvdiffrast/blob/main/LICENSE.txt
- https://github.com/TencentARC/Pixal3D
- https://studio.aifilms.ai/blog/pixal3d-image-to-3d-asset-generation (2차, 검색 요약으로만 확인)
- https://github.com/Tencent-Hunyuan/Hunyuan3D-2/blob/main/LICENSE
- https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1/blob/main/LICENSE
- https://github.com/Stability-AI/stable-fast-3d
- https://github.com/Stability-AI/stable-point-aware-3d
- https://github.com/VAST-AI-Research/TripoSR
- https://github.com/VAST-AI-Research/TripoSG
- https://github.com/VAST-AI-Research/UniRig
- https://github.com/stepfun-ai/Step1X-3D
- https://huggingface.co/Comfy-Org/TRELLIS.2
- https://huggingface.co/Comfy-Org/Pixal3D

**ComfyUI, 이미지 모델, AMD**
- https://github.com/Comfy-Org/ComfyUI
- https://github.com/Comfy-Org/ComfyUI/blob/master/docs/installation.md
- https://docs.comfy.org/tutorials/3d/pixal3d
- https://huggingface.co/stabilityai/stable-diffusion-xl-base-1.0
- https://huggingface.co/nerijs/pixel-art-xl
- https://huggingface.co/Comfy-Org/flux2-klein-4B
- https://huggingface.co/Comfy-Org/z_image_turbo
- https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/windows/windows_compatibility.html
- https://rocm.docs.amd.com/en/docs-10.0.0/compatibility/compatibility-matrix.html
- https://github.com/leejet/stable-diffusion.cpp

**엔진**
- https://docs.unity3d.com/6000.3/Documentation/Manual/EditorCommandLineArguments.html
- https://docs.unity.com/en-us/unity-cli/replace-mcp-server-unity-cli
- https://github.com/CoplayDev/unity-mcp
- https://github.com/IvanMurzak/Unity-MCP
- https://dev.epicgames.com/documentation/en-us/unreal-engine/unreal-mcp-in-unreal-editor?application_version=5.8
- https://dev.epicgames.com/documentation/en-us/unreal-engine/scripting-the-unreal-editor-using-python
