# 오픈소스와 라이선스

확인일은 2026-12-24입니다. 조사 원문과 출처는 [Docs/Research](../Research/)에 있습니다. 법률 자문이 아니며, 출시 전에는 원문 약관을 다시 확인하세요.

## 이 스튜디오에 들어 있는 것

스튜디오 코드, 템플릿, 테스트 에셋은 모두 이 프로젝트에서 새로 만들었습니다. **외부 저장소의 코드나 외부 모델, 모션, 이미지는 복사해 넣지 않았습니다.** 생성물의 원료가 블루프린트와 스크립트뿐이므로 테스트 에셋에는 제3자 저작물이 섞이지 않았습니다. 이 저장소 자체의 라이선스는 아직 정하지 않았습니다. 외부에 배포하려면 먼저 정해야 합니다.

## 설치되는 Python 패키지

설치된 패키지의 메타데이터에서 읽은 값입니다.

| 패키지 | 버전 | 라이선스 | 용도 |
|---|---|---|---|
| numpy | 2.5.5 | BSD-3-Clause 외 (0BSD, MIT, Zlib, CC0) | 실행 |
| Pillow | 13.0.0 | MIT-CMU | 실행 |
| jsonschema | 4.26.0 | MIT | 실행 |
| attrs, referencing, rpds-py, jsonschema-specifications | uv.lock 참고 | MIT | jsonschema가 사용 |
| pytest, pluggy, iniconfig | 9.2.0 외 | MIT | 테스트만 |
| packaging / pygments / colorama | uv.lock 참고 | Apache-2.0 또는 BSD-2-Clause / BSD-2-Clause / BSD | 테스트만 |

## 따로 설치해 별도 프로세스로 부르는 프로그램

| 프로그램 | 라이선스 | 상업 게임에 결과물 사용 | 주의 |
|---|---|---|---|
| Blender | GPL | 가능. 만든 결과물은 GPL 대상이 아님 | `Scripts/`의 bpy 스크립트를 **배포**할 때는 GPL 호환 여부를 검토 |
| Rigify (Blender 포함) | GPL | 가능 | 생성한 컨트롤 리그 .blend에 GPL 스크립트 `rig_ui.py`가 들어감. FBX와 GLB에는 들어가지 않음 |
| Aseprite | 상용 EULA | 가능 | 프로그램 자체의 재배포 금지 |
| Unity, Unreal | 각 사 EULA | 약관의 매출 조건에 따름 | 요금제와 로열티는 사용자가 확인 |
| ComfyUI | GPL-3.0 | 서버와는 HTTP로만 통신 | **결과물의 권리는 사용한 모델의 라이선스가 정함** |
| Claude CLI | Anthropic 약관 | 약관에 따름 | 구독 또는 API 비용 |

## AI 3D 서비스 (꺼져 있음)

| 서비스 | 무료 등급의 결과물 | 상업 이용 |
|---|---|---|
| Meshy | CC BY 4.0 (출처 표시) | 유료 등급 약관 확인 |
| Tripo | 권리가 Tripo에 남음 | 유료 등급 필요 |

## 조사했지만 쓰지 않은 것

| 대상 | 이유 |
|---|---|
| Hunyuan3D, HY-Motion | 라이선스 적용 지역에서 **대한민국이 제외됨** |
| SpriteForge | GPL-3.0. 코드를 참고해 옮기지 않음 |
| puretty-sprites, SpriteKiln | MIT. 아이디어만 참고했고 코드는 쓰지 않음 |
| Blender MCP 서버들 | 헤드리스 실행이 더 안정적임. 대화형 작업에만 선택적으로 권장 |

## 외부 모션을 쓸 때

- **Quaternius Universal Animation Library**: CC0. 상업 이용 가능. 동봉하지 않았으니 직접 내려받아야 합니다.
- **Mixamo, Auto-Rig Pro**: 약관을 사람이 확인해야 합니다. 원본 파일의 재배포는 피하세요.
