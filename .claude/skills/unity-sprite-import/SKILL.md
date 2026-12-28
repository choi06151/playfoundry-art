---
name: unity-sprite-import
description: 도트 스프라이트를 Unity에 선명하게 가져오고 방향별 클립과 컨트롤러를 만든다. 2D 스프라이트 임포트, 도트가 흐릿할 때 사용.
---

# Unity Sprite Import

## 목적

픽셀이 번지지 않고 발 위치가 맞는 방향 스프라이트를 만든다.

## 적용 조건

패키지에 `Sprites/`가 있을 때.

## 필요한 입력

`sprites.json`과 시트, 게임의 PPU.

## 필요한 도구

Unity, 임포터.

## 작업 절차

1. 명세 `pixels_per_unit`을 게임과 같게 정한다. 기본 32.
2. 임포터가 Point 필터, 무압축, 밉맵 없음, 칸별 자르기, 피벗, Sprite Atlas를 설정한다.
3. 프리팹 `<에셋>_<세트>`를 씬에 놓는다. 4방향과 8방향이 따로 있다.
4. `MoveX`, `MoveY`에 바라보는 방향을 넣는다. S는 (0, -1), W는 (-1, 0). 멈춰도 마지막 값을 유지한다.
5. 카메라에는 Pixel Perfect Camera를 붙인다.

## 품질 기준

검증의 `sprite_directions`, `sprite_textures`, `atlas`가 통과. 확대해도 경계가 선명하다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 흐릿함 | 카메라 배율이 정수가 아니다. PPU와 Pixel Perfect Camera의 기준 해상도를 맞춘다. |
| 멈추면 방향이 풀림 | (0, 0)에는 방향이 없다. 마지막 방향을 남긴다. |
| 아틀라스가 비어 있음 | Project Settings에서 Sprite Atlas V2를 켠다. |

## 관련 Script

`Adapters/Unity/com.artstudio.importer/Editor/SpriteBuilder.cs`, `Adapters/Unity/com.artstudio.importer/Editor/SpriteVerifier.cs`, `Schemas/sprites.schema.json`

## 사용 예제

```bash
uv run artstudio export --package Output/Assets2D/Ember_Knight --engine unity
```
