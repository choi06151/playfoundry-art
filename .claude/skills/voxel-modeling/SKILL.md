---
name: voxel-modeling
description: 복셀 나무, 바위, 풀, 지형 타일, 다리 같은 모듈식 환경 세트를 규칙으로 생성한다. "복셀 환경", "마인크래프트풍", 타일셋 요청에 사용.
---

# Voxel Modeling

## 목적

격자에 맞고 서로 이어지는 복셀 모듈과 변형을 한 번에 만든다.

## 적용 조건

`asset_type: environment`이고 `source.method: voxel`일 때.

## 필요한 입력

환경 블루프린트(팔레트, 모듈 목록, 장면 배치), `seed`.

## 필요한 도구

Blender, numpy.

## 작업 절차

1. `Templates/Environment/Voxel_Forest.json`을 복사해 팔레트와 모듈을 바꾼다.
2. 모듈마다 `generator`와 매개변수, 변형 수를 적는다. 타일은 가장자리 규격을 같게 둔다.
3. 명세의 `seed`를 고정한다. 같은 seed면 결과가 같다.
4. 생성 후 `Preview/scene/grid.png`와 `diorama.png`를 본다. 이어진 타일의 경계를 확인한다.
5. 특정 모듈만 이상하면 그 모듈의 매개변수만 고친다.

## 품질 기준

타일 가장자리가 이어진다. 변형의 윤곽이 서로 다르다. 모듈당 삼각형이 `Tests/test_voxel.py`의 한도 안이다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| LOD에서 복셀이 뭉개지고 타일 바닥이 휨 | 데시메이트는 복셀에 맞지 않는다. 환경의 기본 `lod_count`는 0이다. |
| 다른 seed에서 삼각형 한도 초과 | 바위 기둥이 특히 심하다. seed 7이 확인된 값이고, 바꾸면 테스트를 다시 돌린다. |
| 멀리서 실금이 보임 | 면을 합치며 생긴 T 접합이다. 재질의 텍스처를 Point 필터로 두고, 심하면 면 병합을 끈다. |

## 관련 Script

`Scripts/modeling/generate_voxel_environment.py`, `Templates/Environment/Voxel_Forest.json`, `Schemas/voxel_blueprint.schema.json`, `Tests/test_voxel.py`

## 사용 예제

```bash
uv run artstudio generate --spec Specs/Voxel_Forest.json
```
