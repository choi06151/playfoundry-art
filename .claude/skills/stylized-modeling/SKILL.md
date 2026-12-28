---
name: stylized-modeling
description: 과장된 비율, 뚜렷한 실루엣, 단순한 면으로 스타일라이즈드 모델을 만든다. "스타일라이즈드", "카툰풍", "판타지" 요청에 사용.
---

# Stylized Modeling

## 목적

특징을 과장해 작은 화면에서도 캐릭터가 읽히게 한다.

## 적용 조건

명세 `art_style`이 stylized 계열이거나 결과를 64px 도트로 바꿀 때.

## 필요한 입력

명세, 스타일 프로필, 레퍼런스.

## 필요한 도구

스킬 procedural-modeling과 같다.

## 작업 절차

1. 한 문장으로 특징을 정한다. 사신은 "빈 후드와 큰 낫".
2. 특징을 실제보다 1.3~1.6배 키우고 나머지는 단순하게 둔다.
3. 크기를 대, 중, 소로 나눈다. 같은 크기의 장식을 늘어놓지 않는다.
4. 부품마다 `shade`로 위는 밝고 아래는 어둡게 준다. 조명이 없어도 형태가 읽힌다.
5. 재질의 밝기를 서로 다르게 잡는다. 이웃한 재질의 밝기가 같으면 도트에서 한 덩어리가 된다.
6. `pixelize`로 64px를 뽑아 특징이 남는지 본다.

## 품질 기준

특징이 64px에서 보인다. 앞, 옆, 뒤가 모두 다른 실루엣이다. 재질끼리 명도로 구분된다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 낫의 날이 옆에서 막대로 보임 | 날이 카메라와 평행하다. 모양이 아니라 들고 있는 자세에서 무기를 돌린다. |
| 칼날이 밋밋한 회색 | 날 끝에 더 밝은 면을 따로 둔다. 금속 부품의 명도 차이를 키운다. |
| 보석이 점으로 보임 | 두 배로 키우고 테두리를 두른다. |

## 관련 Script

`Templates/Characters/Grim_Reaper.json`, `Templates/Creatures/Dread_Hound.json`

## 사용 예제

```bash
uv run artstudio pixelize --input Output/Assets3D/Stylized_Sword/Source/Stylized_Sword.blend --out Workspace/readability --directions 4 --size 64
```
