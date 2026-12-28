# 02. 픽셀 아트 도구 조사 (3D → 픽셀 스프라이트, 픽셀 아트 MCP, 결정적 후처리)

- 확인 날짜: **2026-12-24**
- 대상 환경: Windows 11, RTX 4060 Laptop 8GB, RAM 32GB, 여유 디스크 약 12GB, Blender 5.2.3, Unity 6000.3.22f1, Python 3.12
- 조사 방식: 저장소를 얕은 복제로 받아 읽기만 했다. **복제한 코드는 실행하지 않았고 아무것도 설치하지 않았다.**

근거 표기:

| 표기 | 뜻 |
|---|---|
| [소스] | 소스 코드를 직접 읽음 |
| [메타] | GitHub API / PyPI API 메타데이터 |
| [공식] | 공식 문서, 공식 README, 라이선스 원문 |
| [측정] | 저장소에 포함된 샘플 이미지를 직접 만든 스크립트로 측정하거나 눈으로 확인 |
| [추론] | 위 근거에서 끌어낸 판단. 이 PC에서 실험하지 않음 |
| 미검증 | 확인하지 못함 |

## 1. 결론

1. **핵심 파이프라인은 직접 만든다.** Blender headless 렌더 + NumPy/Pillow 후처리로 충분하다. Aseprite, LibreSprite, MCP는 필수 의존성으로 두지 않는다.
2. **puretty-sprites의 렌더 구조를 참고 기준으로 삼는다.** 고정 직교 카메라, 전 프레임 공통 프레이밍, 지면 행 정수 스냅, manifest가 그대로 쓸 만하다. MIT라 `sprite_render.py`와 `core/pixelize.py`는 저작권 고지를 유지하면 재사용할 수 있다.
3. **품질 알고리즘은 SpriteKiln에서 가져온다.** 파트 ID 다수결, 재질별 색 램프, 재질색 외곽선, 깜빡임(boil) 측정이 puretty보다 앞서 있다. 코드는 MIT다. 단, 입력이 자체 YAML/SDF 모델이라 GLB 메시 파이프라인을 통째로 대체하지는 못한다.
4. **SpriteForge 코드는 복사하지 않는다.** GPL-3.0이다.
5. **MCP는 선택 기능이다.** 수작업 보정이 필요해지면 `diivi/aseprite-mcp`를 붙인다. 요청받은 `willibrandon/pixel-mcp`는 2025-10-18 이후 커밋이 없고, `youmucz/aseprite-mcp`는 별 0개의 Python 이식판이라 둘 다 권하지 않는다.

## 2. puretty-sprites 소스 분석

저장소: `Lowkey333/puretty-sprites`, 커밋 `5057f810` (2026-10-18), v0.2.0, 별 6, 열린 이슈 0 [메타]. 저장소 생성과 마지막 커밋이 같은 날이라 장기 유지보수는 기대하기 어렵다 [추론].

실제 정체는 LibreSprite용 MCP 서버(aseprite-mcp 이식)에 ComfyUI, Krita, Blender 연동을 더한 묶음이다. 3D 부분은 `integrations/blender/sprite_render.py` 하나로 독립 실행된다 [소스].

### 2.1 단계별 동작 [소스]

| 단계 | 구현 |
|---|---|
| 카메라 | 직교(ORTHO). 캐릭터가 아니라 **카메라와 조명을 묶은 리그가 회전**하므로 모든 방향에서 화면 기준 조명이 같다. 기본 고도 30°, 1/2/4/8/16방향, S부터 시계 방향 |
| 프레이밍 | 렌더할 모든 프레임과 방향의 평가된 메시 정점을 모아 **공통 ortho_scale 하나**를 계산. 여백 기본 8%. 오브젝트당 최대 4000점, 동작당 최대 240프레임 표본 |
| 지면 정렬 | 지면 = 전체 정점의 최소 Z. `ground_row = round(size/2 + lift*size/ortho)`로 **지면선을 최종 픽셀 행에 정수 스냅**한 뒤 카메라 높이를 역산 |
| 렌더 | EEVEE, 투명 배경, 뷰 변환 Standard, 디더 0, 모션 블러/컴포지터/Freestyle 끔. 기본 4배 슈퍼샘플(필터 1.5, TAA 16). `supersample=1`이면 필터 0, 샘플 1로 AA 없음 |
| 셰이딩 | 원래 Base Color를 유지한 채 Diffuse → Shader to RGB → CONSTANT 램프(2~3단) → Emission으로 교체. `toon` / `flat` / `lit` |
| 팔레트 | 전 프레임 공용. k-means++ + Lloyd(RGB 공간, 시드 고정, 표본 6만) 또는 프리셋/HEX 목록. 매핑은 가중 RGB 거리(2:4:3) |
| 다운샘플 | **먼저 팔레트에 매핑하고, 그다음 블록 최빈색**을 고른다. 중간 혼합색이 생기지 않는다. 블록 불투명 비율 50% 이상이면 불투명 |
| 정리 | 알파 이진화, 4방향 이웃 중 같은 색이 하나도 없는 고립 픽셀을 이웃 최빈색으로 교체 |
| 외곽선 | 실루엣 바깥 1px, 4방향, **단색**. 내부 선 없음 |
| 시트/메타 | Aseprite 호환 JSON(json-array/hash), `frameTags`, 프레임별 duration, `pivot` 슬라이스. 별도 `manifest.json`에 pivot, `pixels_per_unit`, 방향각, fps 기록 |
| 씬 복원 | 재질, 렌더 설정, 액션, 가시성을 `finally`에서 되돌림 |

### 2.2 포함된 샘플 측정 [측정]

`examples/workflow/07_sprite/witch_3d_96_sheet.png` (488프레임, 96px, 8방향):

- 알파는 0과 255만, 불투명 색은 총 25색. 하드 알파와 공용 팔레트가 실제로 지켜진다.
- pivot은 전 프레임 (48, 86)으로 고정. 그런데 **실루엣 최하단 행은 Idle에서도 방향에 따라 86~89행으로 다르다.** 고도 30°에서는 카메라 쪽 발이 지면 원점보다 아래에 찍히기 때문이다 [추론].
- 따라서 **프레임마다 bbox 하단을 맞추는 정렬을 하면 방향 전환과 점프, 걷기에서 캐릭터가 튄다.** pivot은 bbox가 아니라 지면 원점의 투영점이어야 한다.
- 육안: 실루엣과 외곽선은 깨끗하다. 모자와 옷에는 텍스처가 만든 얼룩이 남고, 얼굴은 프레임마다 눈 모양이 달라진다. 프로토타입 품질로 판단한다.

### 2.3 라이선스와 재사용

- 루트 `LICENSE`는 MIT 본문에 파생 고지가 붙은 형태다 [공식]. GitHub가 `NOASSERTION`으로 표시하는 것은 이 추가 문구 때문으로 보인다 [추론].
- `libresprite-mcp/`는 `diivi/aseprite-mcp`(MIT) 파생이라 두 저작권 고지를 모두 유지해야 한다.
- **주의:** `core/ase.py`는 주석에서 LibreSprite의 `ase_format.cpp`를 따랐다고 밝히고, README는 `core/render.py`가 LibreSprite의 블렌드 수식을 이식했다고 적는다. LibreSprite는 GPL-2.0이다. MIT 표기와 별개로 파생 저작물 논란이 있을 수 있으니 **이 두 파일은 재사용하지 않는다** [추론, 법률 자문 아님].

## 3. 유사 프로젝트

| 프로젝트 | 별 / 마지막 푸시 [메타] | 라이선스 | 3D 입력 | 평가 |
|---|---|---|---|---|
| **LucasJRamos/spritekiln** (`17ae0ea`) | 227 / 2026-11-12 | 코드 MIT, 예제 CC0, 쇼케이스 애셋은 재사용 금지 | YAML로 쓴 SDF 모델. GLB 아님 | 알고리즘이 가장 앞섬. 순수 Python, Blender/GPU 불필요. MCP, Unity 패키지 제공 |
| **Lowkey333/puretty-sprites** (`5057f81`) | 6 / 2026-10-18 | MIT | GLB, FBX, OBJ, USD, .blend 등 | Blender 렌더 골격이 우리 구조와 가장 가까움 |
| **arqsbo3d/spriteforge** (`015b0fb`) | 2 / 2026-10-19 | GPL-3.0 | Blender가 여는 모델 | GUI 앱. 개념만 참고, 코드 복사 금지 |
| skulitom/Pixelbolt | 199 / 2026-12-24 | MIT | 확인한 범위에서 없음(JSON 레시피) | VFX, 코드 기반 스프라이트용 후보. 소스 미열람 |
| kirillhod/BlenderToSpritesBatchExporter | 0 / 2026-12-10 | GPL-3.0 | Blender 5.2+ 애드온 | 소스 미열람 |

### 3.1 SpriteKiln에서 확인한 알고리즘 [소스]

- **ID 다수결 다운샘플:** 3×3 레이 샘플에서 파트 ID를 투표한다. 9개 중 4개(약 44%) 이상 맞으면 픽셀을 채운다. 법선, 그림자, AO는 **이긴 파트의 샘플만** 평균한다.
- **얇은 부위 보호:** 파트별 `min_cover`와 `priority`로 무기, 안테나가 사라지지 않게 한다.
- **재질별 램프:** 색을 사후 양자화하지 않고 명도값을 재질 램프의 인덱스로 바꾼다. 팔레트 밖의 색이 원천적으로 생기지 않는다. 램프는 어두운 쪽을 청보라, 밝은 쪽을 노랑으로 색상 이동한다.
- **selout:** 바깥 외곽선은 맞닿은 재질의 가장 어두운 색을 쓴다. 계단 모서리의 중복 L자 픽셀을 제거한다.
- **내부 선:** 앞 파트가 뒤 파트를 가리는 깊이 불연속에서 **뒤쪽 픽셀**에 선을 긋는다. 법선 꺾임(기본 50°)으로 주름선도 만든다.
- **디더:** 켤 때는 Bayer 패턴의 원점을 파트에 고정해 무늬가 기어다니지 않게 한다.
- **pivot:** 월드 원점을 카메라로 투영한 값. 전 프레임 공통.
- **QA:** `boil` = A→B→A로 한 프레임만 바뀌는 내부 픽셀 비율, 그리고 연속 실루엣 IoU. 제작자가 주석에 적은 자체 수치는 idle 2~5%, run 8~14%다.
- **Unity:** 문서에 6000.3에서 임포트, 타이밍, 이벤트, 미러링, 소켓을 시험했고 URP 2D 노멀맵 조명은 시험하지 않았다고 적혀 있다 [공식].

## 4. 픽셀 아트 MCP

| 항목 | willibrandon/pixel-mcp | youmucz/aseprite-mcp | **diivi/aseprite-mcp** | puretty libresprite-mcp |
|---|---|---|---|---|
| 별 / 열린 이슈+PR [메타] | 169 / 17 | 0 / 0 | **1267 / 2** | 6 / 0 |
| 마지막 푸시 [메타] | 2025-10-18 | 2026-04-13 | **2026-12-21** | 2026-10-18 |
| 라이선스 [공식] | MIT | MIT (저작권자 표기가 willibrandon) | MIT | MIT, 2.3절 주의 |
| 언어 | Go | Python | Python 3.13+ | Python 3.11+ |
| 도구 수 (등록 코드 집계) [소스] | 50 | 53 | **145** (README와 일치) | 143 |
| Aseprite 실행 파일 | **필수**. 설정 파일에 절대 경로, 자동 탐색 없음 | **필수**. 설정 또는 `ASEPRITE_PATH` | **필수**. PATH 또는 `ASEPRITE_PATH` | 불필요. .ase를 직접 읽고 씀. LibreSprite도 선택 |
| 특징 | 양자화, 디더링, 자동 셰이딩, 시트 | 위 기능 + 이미지 픽셀화 | 타일맵, 슬라이스, 품질 검사, 미리보기, Lua 직접 실행 | Blender/ComfyUI/Krita 연동 |
| 판정 | 비추천. indexed 색 오류와 좌표 오류 수정 PR이 병합되지 않은 채 열려 있음 | 비추천. 사용 실적 없음 | **선택 사항으로 추천** | 참고용 |

살펴볼 다른 후보(메타데이터만 확인, 소스 미열람): `with-pebbly/aseprite-ai-artist`(909, MIT, 2026-12-13, 열린 Aseprite 창에 직접 그림), `asugan/aseprite-mcp-rust`(66, MIT), `MalloyTheDev/aseprite-mcp`(50, MIT), `Snehil-Shah/LibreSprite-MCP`(53, GPL-2.0).

우리 구조에서는 Claude Code 서브에이전트가 Python CLI를 직접 부르므로, 결정적 변환을 위해 MCP를 거칠 이유가 없다 [추론].

## 5. 편집기와 이미지 처리 라이브러리

### 5.1 Aseprite

- 최신 v1.3.18.7 (2026-12-15), 활발함 [메타].
- 가격: 공식 FAQ 기준 1.x 실행 파일 최소 USD 19.99 [공식]. 원화와 Steam 지역가는 미검증.
- **소스 빌드:** EULA 2(g)는 "자신의 개인적 목적 또는 기여 제안을 위해서만" 컴파일과 수정을 허용한다. 2(b)는 사본의 제3자 배포를 금지한다 [공식].
- FAQ는 소스를 컴파일해 상업 게임용 애셋을 만들어도 된다고 하고, 컴파일본 재배포는 금지한다. 회사는 개발자마다 라이선스가 필요하다 [공식].
- 결론: 만든 그림의 상업적 이용은 문제없다. **프레임워크에 Aseprite 바이너리를 넣어 배포하면 안 된다.** 사용자가 직접 설치한 경로를 설정으로 받는다.
- CLI: `-b`, `--script`, `--script-param`, `--sheet`, `--data`, `--format`, `--sheet-type`, `--palette`, `--color-mode`, `--dithering-algorithm`, `--list-tags`, `--list-slices`, `--trim` [공식].
- 스크립트: Lua. 배치 모드에서는 `app.isUIAvailable`이 false [공식].

### 5.2 LibreSprite

- v1.3 (2026-10-02), 별 9073, 마지막 커밋 2026-12-23, GPL-2.0 [메타]. Aseprite의 마지막 GPLv2 커밋에서 갈라짐 [공식].
- CLI: `-b/--batch`, `--script`, `--set key=value`, `--sheet`, `--data`, `--format`, `--sheet-type`, `--list-tags`, `--trim`, `--crop` 등 [소스]. `--list-slices`는 없다 [소스].
- 스크립트는 Lua가 아니라 JavaScript다. puretty README는 1.3 배치 모드가 `NewLayer`, `NewFrame` 같은 명령을 거부한다고 적는다 [2차 자료, 직접 시험 안 함].
- 외부 프로그램으로 호출하는 것과 코드를 섞는 것은 다르다. GPL 코드를 우리 코드로 복사하지 않는다.

### 5.3 라이브러리

| 항목 | Pillow 13.0.0 | NumPy 2.5.5 | OpenCV headless 5.1.0.95 | ImageMagick 7.1.2-38 |
|---|---|---|---|---|
| 라이선스 | MIT-CMU | BSD-3-Clause 외 | Apache-2.0, 휠에 LGPL-2.1 FFmpeg 포함 | ImageMagick License, 상업 이용 가능 |
| Windows cp312 휠 | 7.3MB | 12.6MB | 47.8MB | 별도 설치 프로그램, 용량 미확인 |
| 맡길 일 | PNG 입출력, 인덱스 저장, 정수배 NEAREST 확대 | **ID 투표, 팔레트 매핑, 외곽선, 측정** | 큰 영상의 연결 성분, 형태학 | 일괄 변환 |
| 판정 | **필수** | **필수** | 보류 | 불필요 |

근거: 버전과 휠 크기는 PyPI [메타], 라이선스는 원문과 README [공식].

결정적 처리의 함정:

- `Image.quantize()`는 팔레트를 줄 때 **디더 기본값이 Floyd–Steinberg**다. 팔레트 매핑은 RGB/L 모드만 받는다. RGBA는 기본이 Fast Octree다 [소스]. 프레임마다 따로 부르면 팔레트가 달라지므로 쓰지 말고 NumPy로 매핑한다.
- ImageMagick도 디더링이 기본으로 켜져 있어 `+dither`가 필요하다 [공식]. `-remap`, `-sample`, `-scale`의 세부 동작은 미검증.
- 같은 시드여도 NumPy 버전이 바뀌면 k-means 결과가 달라질 수 있다 [추론]. **추출한 팔레트는 파일로 고정**하고 이후 실행은 그 파일만 읽는다.

## 6. 종합 비교표

| 기준 | puretty-sprites | SpriteKiln | SpriteForge | diivi/aseprite-mcp | pixel-mcp | youmucz | Aseprite | LibreSprite | Pillow+NumPy | OpenCV | ImageMagick |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 기능 범위 | 3D 렌더, 픽셀화, 시트 | SDF 모델링, 렌더, 시트, 엔진 연동 | 3D 렌더, 픽셀화, GUI | 편집 자동화 | 편집 자동화 | 편집 자동화 | 전문 편집기 | 편집기 | 저수준 처리 | 영상 처리 | 변환 |
| 자동화 가능성 | 높음 | 높음 | 중간(GUI 중심) | 높음 | 높음 | 높음 | 높음 | 중간 | **매우 높음** | 매우 높음 | 높음 |
| MCP | 있음 | 있음 | 확인 못함 | 자체 | 자체 | 자체 | 서드파티 | 서드파티 | 불필요 | 없음 | 미조사 |
| Python API | 있음 | 있음 | 내부 모듈 | MCP 경유 | 없음(Go) | MCP 경유 | 없음(Lua) | 없음(JS) | **있음** | 있음 | 미조사 |
| CLI | Blender 스크립트 | 있음 | 확인 못함 | 서버 실행만 | 서버 실행만 | 서버 실행만 | `-b` | `-b` | 직접 작성 | 직접 작성 | 있음 |
| AMD/NVIDIA GPU | 렌더는 Blender EEVEE에 따름. 벤더 전용 코드 없음 | GPU 불필요 | Blender에 따름 | GPU 불필요 | GPU 불필요 | GPU 불필요 | GPU 연산 불필요 | GPU 연산 불필요 | CPU | CPU로 충분 | CPU로 충분 |
| 상업적 이용 | 가능(MIT) | 코드 가능(MIT) | 가능하나 파생물 배포 시 GPL | 가능(MIT) | 가능(MIT) | 가능(MIT) | 산출물 가능, 바이너리 재배포 금지 | 산출물 가능, 코드 GPL | 가능 | 가능 | 가능 |
| 유지보수 | 하루짜리 이력 | 보통 | 초기(0.9) | **활발** | 약 14개월 정지 | 약 8개월 정지 | 활발 | 활발 | 활발 | 활발 | 활발 |
| 외부 API 의존 | 3D 경로는 없음 | 없음 | 없음 | 없음 | 없음 | 없음 | 없음 | 없음 | 없음 | 없음 | 없음 |
| 비용 | 무료 | 무료 | 무료 | 무료 + Aseprite | 무료 + Aseprite | 무료 + Aseprite | USD 19.99 | 무료 | 무료 | 무료 | 무료 |
| 게임 엔진 호환성 | PNG + Aseprite식 JSON | Unity, Godot, MonoGame | PNG 시트 | Aseprite 내보내기 | Aseprite 내보내기 | Aseprite 내보내기 | PNG+JSON | PNG+JSON | 직접 정의 | 직접 정의 | PNG |
| 확장성 | 높음 | 높음 | GPL 제약 | 높음(Lua) | 중간 | 중간 | 높음(Lua) | 제한적 | **매우 높음** | 높음 | 중간 |
| 결과물 품질 | 샘플 확인: 실루엣 양호, 내부 얼룩 | 미검증 | 미검증 | 미검증 | 미검증 | 미검증 | 작업자에 따름 | 작업자에 따름 | 구현에 따름 | 구현에 따름 | 미검증 |

GPU 행과 자동화 평가는 소스와 문서에서 끌어낸 판단이며, AMD 장비로 시험하지 않았다 [추론].

## 7. 채택할 3D → 픽셀 알고리즘

아래는 확인한 소스를 조합한 **설계 제안**이다. Blender 5.2.3에서 아직 시험하지 않았다.

### 7.1 렌더
1. 직교 카메라와 조명을 한 리그에 묶어 방향별로 회전한다. 뷰 변환 Standard, 투명 배경, 디더 0.
2. 최종 크기의 **정수 N배**로 렌더한다. 기본 N=4.
3. 두 장을 뽑는다.
   - **ID 패스:** 재질(또는 파트)마다 고유 단색 Emission. 필터 0, 샘플 1로 AA를 끈다.
   - **명암 패스:** 흰색 Diffuse를 Shader to RGB로 받은 연속 명도.
   - 내부 선을 쓸 때만 깊이와 법선을 추가한다.

### 7.2 다운샘플
1. N×N 블록에서 배경이 아닌 샘플 비율이 **50% 이상**이면 채운다. 얇은 파트만 `min_cover`로 예외를 둔다.
2. 색이 아니라 **ID를 다수결**한다.
3. 명도는 이긴 ID의 샘플만 평균한다.
4. 알파는 0 또는 255만 허용한다.
5. Lanczos, Bilinear 축소는 금지한다.

텍스처가 복잡해 재질 ID로 나눌 수 없는 모델은 puretty 방식(팔레트 매핑 → 블록 최빈색)을 대체 경로로 쓴다.

### 7.3 팔레트
1. 재질당 4~6색 램프를 JSON으로 고정하고, 명도를 램프 인덱스로 바꾼다.
2. 램프가 없으면 전 방향, 전 동작의 표본에서 **OKLab k-means(시드 고정)**로 한 번만 뽑아 파일로 저장한다.
3. 매핑은 OKLab 최근접, 디더는 기본 끔.
4. 이후 고립 픽셀을 한 번 제거한다. 눈처럼 의도된 1px은 재질 단위로 제외한다.

### 7.4 외곽선
1. **저해상도에서** 실루엣 바깥 1px, 4방향으로 만든다. Freestyle이나 고해상도 선은 쓰지 않는다.
2. 색은 맞닿은 재질 램프의 가장 어두운 색(selout). 옵션으로 단색.
3. L자 모서리의 중복 픽셀을 제거한다.
4. 캔버스에 최소 1px 여백을 예약해 선이 잘리지 않게 한다.
5. 내부 선은 2단계 기능으로 미룬다.

### 7.5 pivot과 프레임 정렬
1. ortho_scale은 캐릭터의 모든 동작과 방향에서 한 번만 계산해 공유한다.
2. pivot = **지면 원점의 카메라 투영점**. 행을 정수 픽셀로 스냅한다.
3. **프레임별 bbox 자르기와 하단 정렬을 금지한다**(2.2절 측정).
4. Unity의 스프라이트 pivot은 좌하단 기준 정규화 좌표이므로 `y = 1 - ground_row / size`로 바꾼다. 임포트 후 실제 값 확인이 필요하다 [추론].
5. PPU는 `size / ortho_scale`을 metadata에 기록한다.

### 7.6 자동 검수
알파 값 집합, 팔레트 밖 색 수, 캔버스 가장자리 접촉, pivot 일치, boil 비율, 연속 실루엣 IoU를 JSON으로 남긴다. 임계값은 우리 애셋으로 보정한 뒤 정한다.

## 8. 남은 확인 사항

- Blender 5.2.3에서 ID 패스가 정말 AA 없이 나오는지.
- ID 다수결과 팔레트 최빈색의 육안 비교. 같은 모델, 64px과 96px.
- Unity 6000.3.22f1에서 pivot, PPU, Point 필터 임포트 결과.
- SpriteKiln 결과물 품질과 소요 시간. 설치가 필요해 이번에는 하지 않았다.

## 9. 출처 (모두 2026-12-24 확인)

- https://github.com/Lowkey333/puretty-sprites (`integrations/blender/sprite_render.py`, `libresprite-mcp/libresprite_mcp/core/pixelize.py`, `core/raster.py`, `tools/pipeline.py`, `tools/export.py`, `LICENSE`)
- https://github.com/LucasJRamos/spritekiln (`spritekiln/render.py`, `pixelize.py`, `palette.py`, `export.py`, `qa.py`, `docs/engines/unity.md`, `LICENSES/`)
- https://github.com/arqsbo3d/spriteforge (`pixelstyle.py`, `worker.py` 일부)
- https://github.com/skulitom/Pixelbolt
- https://github.com/kirillhod/BlenderToSpritesBatchExporter
- https://github.com/willibrandon/pixel-mcp
- https://github.com/youmucz/aseprite-mcp
- https://github.com/diivi/aseprite-mcp
- https://github.com/with-pebbly/aseprite-ai-artist
- https://github.com/asugan/aseprite-mcp-rust
- https://github.com/MalloyTheDev/aseprite-mcp
- https://github.com/Snehil-Shah/LibreSprite-MCP
- https://github.com/aseprite/aseprite/blob/main/EULA.txt
- https://www.aseprite.org/faq/
- https://www.aseprite.org/docs/cli/
- https://www.aseprite.org/api/app
- https://github.com/LibreSprite/LibreSprite (`README.md`, `SCRIPTING.md`, `src/app/app_options.cpp`)
- https://github.com/python-pillow/Pillow (`src/PIL/Image.py`), https://pypi.org/project/pillow/
- https://github.com/numpy/numpy, https://pypi.org/project/numpy/
- https://github.com/opencv/opencv-python, https://pypi.org/project/opencv-python-headless/
- https://github.com/ImageMagick/ImageMagick, https://imagemagick.org/command-line-options/
