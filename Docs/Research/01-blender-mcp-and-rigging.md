# 01. Blender MCP 및 리깅·모션 도구 조사

- 확인일: 2026-12-24
- 대상 환경: Windows 11, RTX 4060 Laptop 8GB VRAM, RAM 32GB, C: 여유 13GB(측정값), Blender 5.2.3 LTS
- 범위: Blender MCP 서버, 자동 리깅, 모션 생성·라이브러리, Blender 5.x Python API 변경점

## 근거 표기

| 표기 | 의미 |
|---|---|
| [L] | 이 PC의 Blender 5.2.3에서 자체 작성한 스크립트를 헤드리스로 실행해 확인 |
| [S] | 저장소 소스 코드나 라이선스 원문을 직접 읽음 |
| [M] | GitHub / Hugging Face API 메타데이터 |
| [D] | 공식 문서, 공식 README, 공식 모델 카드 |
| [2] | 2차 자료(검색 요약, 커뮤니티 글). 원문은 확인하지 못함 |
| [I] | 확인된 사실에서 끌어낸 추론 |
| [U] | 미검증 |

클론한 외부 코드는 실행하지 않았고 아무것도 설치하지 않았다. 따라서 **외부 도구의 결과물 품질은 모두 미검증**이다. 라이선스 내용은 조사 요약이며 법률 자문이 아니다.

## 1. 결론

1. **프로덕션 경로에는 MCP를 쓰지 않는다.** `blender -b --factory-startup --python-exit-code N -P script.py`를 Python CLI에서 호출한다. FBX 내보내기, Rigify 생성, 애니메이션 베이크, EEVEE 렌더가 모두 이 방식으로 동작했다 [L].
2. **대화형 탐색용 MCP가 필요하면 공식 Blender Lab MCP를 쓴다.** 선택 사항으로 두고 파이프라인이 의존하지 않게 한다.
3. **휴머노이드 리깅 기본값은 Rigify Basic Human에 "DEF 전용 게임 스켈레톤" 변환을 더한 방식이다.** Rigify 결과를 그대로 내보내면 안 된다(3.2절).
4. **모션 기본값은 Quaternius Universal Animation Library(CC0)다.** Mixamo는 사람이 직접 쓰는 수동 입력 경로로만 둔다.
5. **로컬 AI 리깅·모션 생성은 현재 PC에서 기본 기능으로 채택하지 않는다.** VRAM, 디스크, 라이선스 중 하나 이상에서 걸린다. 어댑터 인터페이스만 열어 둔다.

## 2. Blender MCP

### 2.1 존재 여부

| 대상 | 확인 결과 |
|---|---|
| `ahujasid/mcp-for-blender` | 존재. `ahujasid/blender-mcp`로 조회해도 같은 저장소가 나온다(이름 변경) [M]. 커뮤니티 프로젝트이며 Blender 재단과 무관하다고 명시 [D] |
| `dcc-mcp/dcc-mcp-blender` | 존재 [M] |
| 공식 Blender Lab MCP | **존재**. `projects.blender.org/lab/blender_mcp`, 매니페스트의 maintainer는 "Blender Lab" [S] |

`dcc-mcp-blender` README에는 "공식 Blender MCP는 없다"(2026-09-23 확인)고 적혀 있지만 사실과 다르다. GitHub의 `blender` 조직만 확인한 결과로 보인다 [I].

### 2.2 비교

| 항목 | 헤드리스 CLI (MCP 없음) | 공식 Blender Lab MCP | mcp-for-blender | dcc-mcp-blender |
|---|---|---|---|---|
| 기능 범위 | bpy 전체 [L] | 코드 실행, .blend 요약, 객체 요약, 스크린샷, UI 이동, 썸네일·뷰포트 렌더, API·매뉴얼 검색. 툴 모듈 20개 [S] | 코드 실행, 씬 조회, 애셋 검색·가져오기, 3D·이미지·영상 생성, 리깅, 클라우드 렌더 [S] | 타입이 지정된 툴 200개 이상(메시, UV, 리깅, 렌더, 검증 등) [D] |
| 자동화 가능성 | 높음 [L] | 중간. 전용 리깅·FBX 툴은 없고 코드 실행으로 처리 [S] | 낮음. GUI 필요 [S] | 높음. CI에서 백그라운드 테스트 [S] |
| MCP 전송 | 해당 없음 | stdio와 TCP 소켓(localhost:9876) [S] | MCP 서버와 TCP 소켓(기본 localhost:9876) [S] | Streamable HTTP, Blender에 내장 [D] |
| Python API | bpy 직접 | `execute_blender_code` [S] | `execute_blender_code` [S] | `execute_python`, `execute_script_file` [S] |
| CLI | `blender -b -P` [L] | `blender --background file.blend --command blender_mcp` [S] | 서버·설치용 CLI만 확인 [S] | `blender --background --python blender_bootstrap.py` [D] |
| 헤드리스 | 예 [L] | 예. 단 스크린샷·UI 툴과 지연 응답은 불가 [S] | **불가**. `bpy.app.background`이면 서버 시작을 거부 [S] | 예 [D][S] |
| Blender 5.x | 5.2.3 동작 [L] | 최소 5.1.0 [S]. 5.2.3 실행은 [U] | 매니페스트 최소 3.0 [S]. 5.2.3 실행은 [U] | 최소 4.5, CI에 5.1.2와 5.2.1 포함 [S]. 5.2.3 실행은 [U] |
| 임의 코드 실행 | 우리가 작성한 스크립트만 | 예. `weak_sandbox.py`가 스스로 "진짜 샌드박스가 아니다"라고 명시 [S] | 예. 기본은 무검증이며 `BLENDER_MCP_SAFE_MODE=1`로 AST 검사 [S] | 예. `DCC_MCP_BLENDER_DISABLE_ARBITRARY_SCRIPT`로 차단 가능 [D] |
| 네트워크 노출 | 없음 | localhost. 서버 파일에서 인증 코드를 찾지 못함 [S] | localhost. 소켓이 원시 `execute_code`를 받으며 세이프 모드도 이를 막지 못함 [S] | **기본 게이트웨이의 추가 리스너가 `0.0.0.0`에 바인딩될 수 있음** [D] |
| 텔레메트리 | 없음(추가 도구 없음) | 코드 검색에서 발견되지 않음 [S] | **기본으로 익명 사용 기록 전송**. 프롬프트·코드·스크린샷은 동의 시에만. `DISABLE_TELEMETRY=true`로 전체 해제 [S][D] | 기본 활성이나 Python 쪽은 no-op exporter 사용 [S]. Rust 코어는 [U]. `DCC_MCP_DISABLE_TELEMETRY=1` [S] |
| AMD/NVIDIA | 이 PC의 NVIDIA에서만 확인 [L]. AMD [U] | Blender에 따름 [I] | Blender에 따름 [I] | Blender에 따름 [I] |
| 상업적 이용 | 가능. 내보낸 결과물은 GPL 대상이 아니라는 것이 일반적 해석 [U] | GPL-3.0-or-later [S] | 2.4.0부터 GPL-3.0-or-later, 2.3.4까지 MIT [D] | MIT [M] |
| 유지보수 | LTS | 마지막 커밋 2026-09-29, 최신 태그 v1.0.3 [M] | 마지막 커밋 2026-12-21, 이슈+PR 87개 [M] | 마지막 커밋 2026-12-24, 이슈+PR 25개, v0.2.34 베타 [M][S] |
| 외부 API 의존성 | 없음 | 없음(LLM 클라이언트 제외) [S] | 코어는 없음. 생성 기능은 Premium 또는 Tripo·Meshy 등의 키 필요 [D] | 코어는 없음. 생성 기능은 마켓플레이스 스킬로 분리 [D] |
| 비용 | 0 | 0 | 0, Premium·클라우드 렌더 유료 [D] | 0 |
| 게임 엔진 호환성 | FBX·glTF·USD 익스포터 존재 [L] | 코드로 처리 [I] | 코드로 처리 [I] | glTF·USD·Alembic 내보내기 툴 존재. interchange 스킬에 FBX는 import만 있음 [S] |
| 확장성 | 높음 | 툴 모듈을 추가하면 자동 탐색 [S] | 포크 필요 [I] | 스킬 단위 확장 [D] |
| 결과물 품질 | 스크립트에 따름 | 미검증 | 미검증 | 미검증 |

### 2.3 운영 주의점

- 공식 MCP와 mcp-for-blender는 기본 포트가 둘 다 9876이다 [S]. 공식 패키지 이름과 명령도 `blender-mcp`여서 커뮤니티판의 옛 이름과 같다 [S]. **동시에 설치하지 말고, 설치할 때 출처를 확인한다.**
- 공식 MCP는 `BLENDER_PATH`, `BLENDER_MCP_HOST`, `BLENDER_MCP_PORT` 환경 변수를 읽는다 [S].
- dcc-mcp-blender를 시험한다면 `gateway_port=0`과 `enable_gateway_failover=False`, 전용 `registry_dir`로 시작하고 임의 스크립트를 차단한다. README가 제시하는 격리 구성이다 [D].
- localhost 바인딩은 같은 PC의 다른 프로세스를 막지 못한다 [I].

## 3. 리깅

### 3.1 DCC·서비스형 도구 비교

| 항목 | Rigify | Mixamo | Auto-Rig Pro | Cascadeur |
|---|---|---|---|---|
| 기능 범위 | 인간·4족·새·상어 등의 메타리그에서 컨트롤 리그 생성 [L] | 이족 자동 리깅과 모션 라이브러리 [2] | 리깅, 리타기팅, 엔진별 내보내기 [2] | 물리 보조 키프레임 애니메이션 [U] |
| 자동화 가능성 | 높음 [L] | 낮음. 웹 수작업 [I] | 가능성 있음, 헤드리스 [U] | 콘솔 스크립트 가능 [2], 배치 [U] |
| MCP | 없음. bpy로 호출 | 확인되지 않음 | 확인되지 않음 | 확인되지 않음 |
| Python API | `bpy.ops.pose.rigify_generate` [L] | 공식 API를 찾지 못함 [U] | 자료를 찾지 못함 [U] | `csc` 모듈, Python 3.8 [2] |
| CLI | `blender -b` [L] | 없음으로 추정 [U] | Blender 경유, [U] | 근거를 찾지 못함 [U] |
| AMD/NVIDIA | 생성은 GPU와 무관 [I] | 무관(웹) [I] | Blender에 따름 [I] | [U] |
| 상업적 이용 | 가능. 3.3절 참고 | 게임에 포함하는 것은 허용, **원본 파일 재배포와 ML 학습은 금지** [2] | GPL 표기가 있으나 자료끼리 어긋남 [2] | **무료판은 비상업 전용** [D] |
| 유지보수 | Blender에 번들 [L] | 무료 서비스라 지원 없음 [2] | 5.2 호환 수정 이력 있음 [2] | 유료 플랜 운영 중 [D] |
| 외부 의존성 | 없음 | Adobe 계정과 웹 [2] | 없음 [I] | 앱 설치 필요 [I] |
| 비용 | 0 | 0 [2] | 전체판 약 $50, 코어 약 $25 [2]. 현재가 [U] | Indie $96/년(연 매출 $100k 미만), Pro $396/년 [D] |
| 게임 엔진 호환성 | 변환 필요 [L] | Humanoid 리타기팅에 널리 쓰임 [U] | Unity·Unreal·Godot 설정 제공 [2] | 무료판은 .casc만 가능, **FBX·DAE 불가** [D] |
| 확장성 | 메타리그·피처셋 [S] | 없음 | [U] | 스크립트 [2] |
| 결과물 품질 | 골격 구조만 확인 [L], 스킨 변형 미검증 | 미검증 | 미검증 | 미검증 |

Cascadeur 무료판은 이 밖에 씬당 300프레임, 120조인트 제한이 있다 [D].

확인 한계: Adobe 공식 Mixamo FAQ(helpx)와 Superhive의 Auto-Rig Pro 페이지는 403으로 읽지 못했다. Mixamo 조건은 Adobe 커뮤니티의 2022-09-29 FAQ 게시글을 근거로 한다. 상업 출시 전에 공식 약관을 사람이 확인해야 한다.

### 3.2 Rigify 헤드리스 실측 [L]

Blender 5.2.3, `-b --factory-startup`에서 실행했다.

| 시험 | 결과 |
|---|---|
| 전체 Human 메타리그 | 159본. 생성 후 706본, 그중 디폼 160본. 약 5초 |
| 디폼 본의 계층 | 116개가 디폼이 아닌 본(ORG, MCH 등)을 부모로 가짐 |
| `use_armature_deform_only=True`로 그대로 FBX 내보내기 | **278본.** root, torso, MCH, ORG 본이 딸려 나감 |
| Basic Human 메타리그 + 팔다리 `segments=1` | 메타리그 29본. 생성 후 198본, 디폼 27본 |
| DEF 전용 스켈레톤으로 변환 후 베이크·FBX 왕복 | **정확히 27본, 루트는 `DEF-spine` 하나, 액션 1개 유지** |

즉 Rigify의 디폼 본은 그대로는 Unity Humanoid용으로 적합하지 않지만, 아래 변환을 거치면 깨끗한 단일 계층이 된다.

1. `armature_basic_human_metarig_add`로 메타리그를 만들고 메시에 맞춘다.
2. `limbs.*` 타입 본의 `rigify_parameters.segments`를 1로 설정한다. 기본값 2는 트위스트 본을 만든다.
3. `rigify_generate`를 실행한다.
4. 리그를 복제해 디폼이 아닌 본을 지우고, 각 DEF 본을 가장 가까운 DEF 조상에 연결한다. 조상이 `ORG-x`이면 대응하는 `DEF-x`를 쓴다.
5. 복제본에 Copy Transforms를 걸고 `nla.bake(visual_keying=True, clear_constraints=True)`로 베이크한다.
6. 복제본만 `export_scene.fbx(add_leaf_bones=False, use_armature_deform_only=True)`로 내보낸다.

Unity Humanoid 매핑 초안 [I]:

| Unity | Rigify |
|---|---|
| Hips | `DEF-spine` |
| Spine / Chest / UpperChest | `DEF-spine.001` / `.002` / `.003` |
| Neck / Head | `DEF-spine.004` / `DEF-spine.006` (`.005`는 추가 목 본) |
| Shoulder / UpperArm / LowerArm / Hand | `DEF-shoulder` / `DEF-upper_arm` / `DEF-forearm` / `DEF-hand` |
| UpperLeg / LowerLeg / Foot / Toes | `DEF-thigh` / `DEF-shin` / `DEF-foot` / `DEF-toe` |

`DEF-pelvis.*`와 `DEF-breast.*`는 Humanoid에 필요 없으므로 제거하거나 디폼을 끄는 편이 낫다 [I].

**아직 검증하지 않은 것:** Unity Avatar 유효성, UE 리타기팅, 임의 메시에 메타리그를 자동으로 맞추는 방법, 자동 웨이트 품질. 이 중 메시 맞춤이 가장 큰 자동화 공백이다.

### 3.3 Rigify 결과물의 라이선스

- Rigify 소스와 `rig_ui_template.py`는 GPL-2.0-or-later다 [S].
- 생성 시 .blend에 `rig_ui.py` 텍스트가 포함된다 [L]. **이 스크립트가 든 .blend를 배포하면 GPL 대상 코드가 함께 나갈 수 있다** [I].
- 위 절차는 뼈대와 애니메이션만 FBX로 내보내므로 스크립트는 포함되지 않는다 [I].

### 3.4 AI 자동 리깅 비교

| 항목 | UniRig | SkinTokens | Make-It-Animatable | RigAnything | Puppeteer |
|---|---|---|---|---|---|
| 기능 범위 | 다양한 형태의 골격과 스킨 [D] | 골격과 스킨 통합 생성 [D] | 인간형 리깅 [D] | 골격과 스킨 [2] | 리깅과 애니메이션 [D] |
| 자동화 가능성 | 셸 스크립트 [D] | 추론 코드 공개 [D] | 데모 앱 중심 [D] | [U] | 스크립트 [D] |
| MCP | 확인되지 않음 | 확인되지 않음 | 확인되지 않음 | 확인되지 않음 | 확인되지 않음 |
| Python API | 저장소 코드, `bpy==4.2` [S] | 저장소 코드, `bpy>=4.2` [S] | 저장소 코드, Python 3.11 [D] | [U] | 저장소 코드, `bpy==4.2.0` [D] |
| CLI | bash [D] | [U] | [U] | [U] | `export.py` 등 [D] |
| NVIDIA | **CUDA, 8GB 이상** [D] | **14GB 이상** [D] | 추론 요구량 [U] | [U] | CUDA 11.8 [D] |
| AMD | [U] | [U] | [U] | [U] | [U] |
| 상업적 이용 | 코드·가중치 MIT [M] | 코드·가중치 MIT [M] | 코드 MIT, 가중치 Apache-2.0 [M]. 학습에 Mixamo 사용 [D] | **비상업 연구 전용** [S] | 코드 Apache-2.0 [M] |
| 유지보수(마지막 푸시) | 2026-06-04 [M] | 2026-05-12 [M] | 2026-11-25 [M] | 2025-10-23 [M] | 2025-09-19 [M] |
| 외부 API | 없음 [I] | 없음 [I] | 없음 [I] | [U] | 없음 [I] |
| 비용 | 0 | 0 | 0 | 0 | 0 |
| 게임 엔진 호환성 | FBX·GLB 출력 [D] | GLB [U] | FBX·GLB 도구 사용 [D] | [U] | FBX 출력 [D] |
| 확장성 | 학습 설정 공개 [D] | [U] | 학습 코드 공개 [D] | 라이선스가 제한 [S] | [U] |
| 결과물 품질 | 미검증 | 미검증 | 미검증 | 미검증 | 미검증 |

이 PC에서의 판단:

- **UniRig:** VRAM이 최소치와 같아 여유가 없다. 필요한 체크포인트만 골라도 약 5.8GB(4,375MB + 1,440MB)다 [M]. `flash_attn`과 `spconv` 의존성이 있고 [S], Windows 지원 관련 이슈 #16, #37, #70이 열려 있다 [M].
- **SkinTokens:** 가중치는 1.6GB로 작지만 VRAM 요구량이 기준을 넘는다. 클라우드 GPU를 쓸 때 첫 후보다.
- **Make-It-Animatable:** 설치 안내가 Linux용 FBX2glTF를 쓴다 [D]. Mixamo가 ML 학습을 금지한다는 조건 [2]과 충돌할 여지가 있어 상업 용도로는 법무 확인이 필요하다 [I].
- **RigAnything:** 상업 프로젝트에서 제외한다.
- **관찰 대상:** `nodemode-dev/formrig`는 Apache-2.0이고 MCP, Windows, Unity Humanoid 내보내기를 내세운다 [D]. 다만 스타 8개의 신생 프로젝트이며 주장은 모두 미검증이다.

## 4. 모션

| 항목 | Kimodo | HY-Motion 1.0 | MDM | Quaternius UAL | CMU Mocap |
|---|---|---|---|---|---|
| 기능 범위 | 텍스트·제약 기반 생성 [D] | 텍스트 기반 생성 [D] | 텍스트 기반 생성 [M] | 기성 게임 모션 120개 이상(Source판 기준) [D] | 모캡 데이터 [2] |
| 자동화 가능성 | 높음 [D] | [U] | [U] | 높음. 파일 기반 [I] | 파일 기반 [U] |
| MCP | 확인되지 않음 | 확인되지 않음 | 확인되지 않음 | 해당 없음 | 해당 없음 |
| Python API | 있음 [D] | [U] | 저장소 코드 [M] | 해당 없음 | 해당 없음 |
| CLI | `kimodo_gen` [D] | [U] | [U] | 해당 없음 | 해당 없음 |
| NVIDIA | 약 17GB. 텍스트 인코더를 CPU로 돌리면 3GB 미만 [D] | **24~26GB** [D] | [U] | 무관 | 무관 |
| AMD | [U] | [U] | [U] | 무관 | 무관 |
| 상업적 이용 | 코드 Apache-2.0. SOMA-RP v1.2 가중치는 상업 사용 가능 [D]. **SMPLX판은 R&D 라이선스** [D] | **EU·영국·한국에서는 라이선스가 적용되지 않음** [S] | 코드 MIT, SMPL·데이터셋은 별도 라이선스 [D] | **CC0** [D] | [U] |
| 유지보수(마지막 푸시) | 2026-10-15 [M] | 2026-11-13 [M] | 2025-10-01 [M] | 2판까지 출시 [2] | [U] |
| 외부 의존성 | HF 토큰과 게이트된 Llama 3 8B [D] | [U] | CLIP, SMPL 등 [D] | 없음 | 없음 |
| 비용 | 0 | 0 | 0 | Standard 무료, Pro·Source 유료 [D] | [U] |
| 게임 엔진 호환성 | NPZ 기본 [D], BVH 내보내기 코드 있음 [S]. 리타기팅 필요 [I] | [U] | 리타기팅 필요 [I] | FBX·GLB·Blend, Unity·UE·Godot [D] | 리타기팅 필요 [I] |
| 확장성 | 제약·다중 프롬프트 [D] | [U] | 연구 코드 | 팩 추가 | 데이터 추가 |
| 결과물 품질 | 미검증. 발 미끄러짐이 생길 수 있다고 모델 카드에 명시 [D] | 미검증 | 미검증 | 미검증 | 미검증 |

- **Kimodo는 기술적으로 가장 유망하지만 지금 PC에는 설치할 수 없다.** VRAM은 우회할 수 있어도, 설치 문서가 요구하는 `Meta-Llama-3-8B-Instruct`의 safetensors가 16.1GB다 [M]. 여유 디스크 13GB를 넘는다. CPU 인코딩 시 RAM 32GB로 충분한지는 [U]다. 디스크를 40GB 이상 확보하면 재검토한다 [I].
- **HY-Motion**은 VRAM이 부족하고, 한국에서 사용할 경우 라이선스가 없다. 제외한다.
- **CMU**는 공식 사이트에 접속되지 않아 조건을 확인하지 못했다. 확인 전까지 사용하지 않는다.

## 5. Blender 5.x Python API 주의점

| 영역 | 변경 | 대응 | 근거 |
|---|---|---|---|
| 액션 | `action.fcurves`, `.groups`, `.id_root` 제거(5.0) | `action.fcurve_ensure_for_datablock(obj, path, index=i)` 또는 `bpy_extras.anim_utils.action_ensure_channelbag_for_slot(action, slot).fcurves` | [L][D] |
| 액션 | 인자 이름 `action_group`이 `group_name`으로 변경 | 호출부 수정 | [D] |
| EEVEE | ID는 `BLENDER_EEVEE`. `BLENDER_EEVEE_NEXT`는 TypeError | 버전에 따라 분기 | [L][D] |
| 컴포지터 | `scene.node_tree` 제거 | `bpy.data.node_groups.new(name, "CompositorNodeTree")` 후 `scene.compositing_node_group`에 할당 | [L][D] |
| 컴포지터 | `CompositorNodeComposite` 제거 | `NodeGroupOutput` 사용 | [L][D] |
| 컴포지터 | File Output의 `base_path`, `file_slots` 제거 | `directory`, `file_name`, `file_output_items` | [D] |
| 노드 | `scene`, `world`, `material`의 `use_nodes`는 폐기 예정, 6.0에서 제거. material과 world는 항상 True | 새 코드에서 설정하지 않음 | [L][D] |
| FBX 내보내기 | `bpy.ops.wm.fbx_export`는 **없음** | `bpy.ops.export_scene.fbx` 계속 사용 | [L] |
| FBX 가져오기 | C++ `bpy.ops.wm.fbx_import`가 기본, 기존 `import_scene.fbx`는 레거시(아직 동작) | `wm.fbx_import` 사용 | [L][D] |
| 본 선택 | `Bone.select` 제거 | `PoseBone.select` | [L][D] |
| 본 레이어 | `Bone.layers` 없음 | `Bone.collections` | [L] |
| 메시 | `use_auto_smooth` 없음 | 다른 스무딩 방식 사용 | [L] |
| Python | 3.13(5.1부터). 프로젝트의 3.12 venv와 다름 | 컴파일된 휠을 공유하지 않음 | [L][D] |
| Python | 내장 인터프리터가 격리 모드라 `PYTHONPATH`를 무시 | 스크립트에서 `sys.path.insert` | [L] |
| 커스텀 속성 | `bpy.props` 값이 IDProperty 저장소에서 분리(5.0) | `obj["prop"]` 방식으로 접근하지 않음 | [D] |

실행 관련 실측 [L]:

- **스크립트가 예외로 죽어도 Blender 종료 코드는 0이다.** `--python-exit-code 3`을 주면 3이 반환된다. CLI 래퍼는 이 플래그를 항상 넣고, 추가로 결과 JSON과 출력 파일을 확인해야 한다.
- 1~20프레임으로 베이크한 FBX를 다시 가져오면 2~21프레임이 된다. 신·구 임포터 모두 같았다. 왕복 검증은 시작 프레임이 아니라 길이로 비교한다.
- `--factory-startup`에서는 시험 스크립트에서 `addon_enable(module="rigify")`를 호출한 뒤 Rigify를 사용했다.
- 헤드리스 EEVEE 렌더(64×64)가 이 PC에서 성공했다.

## 6. 권장 구성과 다음 검증

| 역할 | 기본 | 대안 | 제외 |
|---|---|---|---|
| Blender 제어 | 헤드리스 CLI | 공식 Blender Lab MCP(대화형 전용) | mcp-for-blender(헤드리스 불가, 기본 텔레메트리), dcc-mcp-blender(베타, 노출 기본값) |
| 인간형 리깅 | Rigify Basic + DEF 변환 | Auto-Rig Pro(유료, 수동 평가 후), Mixamo(수동) | RigAnything, Cascadeur 무료판 |
| 비인간형 리깅 | Rigify의 동물 메타리그 또는 템플릿 스켈레톤 | 클라우드 GPU의 SkinTokens·UniRig | - |
| 모션 | Quaternius UAL Standard | Mixamo(수동), 디스크 확보 후 Kimodo | HY-Motion, CMU(조건 확인 전) |

다음 검증 순서:

1. 변환한 27본 FBX를 Unity 6000.3에서 Humanoid로 가져와 Avatar 유효성을 확인한다.
2. 실제 캐릭터 메시에 메타리그를 맞추고 자동 웨이트의 변형 품질을 본다.
3. Quaternius 모션을 이 스켈레톤에 리타기팅한다.
4. 상업 출시 전에 Mixamo 공식 약관과 Auto-Rig Pro 라이선스를 사람이 확인한다.

## 7. 출처 (확인일 2026-12-24)

**MCP**
- https://github.com/ahujasid/mcp-for-blender (커밋 `ed60f22a78`)
- https://github.com/dcc-mcp/dcc-mcp-blender (커밋 `5c6d3c2225`)
- https://github.com/dcc-mcp/dcc-mcp-core
- https://projects.blender.org/lab/blender_mcp (커밋 `dbbf836ad4`)
- https://www.blender.org/lab/mcp-server/ (README가 안내하는 공식 문서. 직접 열람하지 않음)

**Blender**
- https://projects.blender.org/blender/blender-developer-docs (커밋 `475a7d3`, `docs/release_notes/5.0`~`5.2`)

**리깅**
- https://github.com/VAST-AI-Research/UniRig , https://huggingface.co/VAST-AI/UniRig
- https://github.com/VAST-AI-Research/SkinTokens , https://huggingface.co/VAST-AI/SkinTokens
- https://github.com/jasongzy/Make-It-Animatable , https://huggingface.co/jasongzy/Make-It-Animatable
- https://github.com/Isabella98Liu/RigAnything
- https://github.com/Seed3D/Puppeteer
- https://github.com/nodemode-dev/formrig
- https://cascadeur.com/plans
- https://cascadeur.com/help/tools/animation_tools/python_scripting_in_cascadeur (검색 요약만 확인)
- https://superhivemarket.com/products/auto-rig-pro (403, 검색 요약만 확인)
- https://community.adobe.com/questions-696/mixamo-faq-licensing-royalties-ownership-eula-and-tos-589400
- https://helpx.adobe.com/creative-cloud/faq/mixamo-faq.html (403, 확인 실패)

**모션**
- https://github.com/nv-tlabs/kimodo , https://huggingface.co/nvidia/Kimodo-SOMA-RP-v1.2
- https://huggingface.co/meta-llama/Meta-Llama-3-8B-Instruct
- https://github.com/Tencent-Hunyuan/HY-Motion-1.0
- https://github.com/GuyTevet/motion-diffusion-model
- https://quaternius.com/packs/universalanimationlibrary.html
- http://mocap.cs.cmu.edu/ (접속 실패)
