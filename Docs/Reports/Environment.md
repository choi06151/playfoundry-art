# 환경 보고서

2026-12-24에 이 PC에서 `uv run artstudio doctor`로 확인했습니다. 다른 PC에서는 같은 명령을 실행하면 현재 값이 나옵니다.

| 항목 | 값 | 상태 |
|---|---|---|
| OS | Windows 11 Pro | 시험함. macOS와 Linux는 시험하지 않음 |
| GPU | RTX 4060 Laptop, 8GB | 렌더에 충분. 로컬 AI 3D 모델에는 부족 |
| Python | 3.14.8 (uv) | 사용 중 |
| Blender | 5.2 | 사용 중 |
| Unity | 6000.3.22f1 | 엔진 검증에 사용 |
| Unreal | 5.8 | 엔진 검증에 사용 |
| Aseprite | 설치됨 | `.aseprite` 저장에 사용 |
| Claude CLI | 설치됨 | 무인 에이전트 호출에 사용 |
| ComfyUI | 없음 | 레퍼런스 생성 불가 |
| Meshy, Tripo 키 | 없음 | AI 3D 불가 |
| C: 남은 공간 | **약 5GB** | **부족. 20GB 이상 권장** |

구축하면서 새로 설치한 프로그램은 없습니다. Python 패키지는 프로젝트의 `.venv`에만 들어갔고, 시스템 전역 설정과 레지스트리는 바꾸지 않았습니다. 유료 API도 부르지 않았습니다.
