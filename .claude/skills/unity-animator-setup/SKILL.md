---
name: unity-animator-setup
description: 클립으로 AnimatorController를 자동으로 만들고 매개변수와 전환을 연결한다. Animator 설정, 전환, 애니메이션 이벤트 요청에 사용.
---

# Unity Animator Setup

## 목적

코드에서 값 세 개만 넣으면 움직이는 컨트롤러를 만든다.

## 적용 조건

클립이 있는 모든 에셋. 이미 쓰는 컨트롤러가 있으면 클립만 가져다 쓴다.

## 필요한 입력

`import.json`의 `clips`(속도, 반복, 이벤트).

## 필요한 도구

Unity, 임포터.

## 작업 절차

1. 임포터가 `Speed`(m/s)로 Idle, Walk, Run을 섞고 한 번짜리 클립은 트리거로 만든다.
2. `Speed`에 실제 이동 속도를 넣는다. 기준값은 클립 속도에서 계산되어 발이 미끄러지지 않는다.
3. 공격 판정은 `OnArtStudioEvent(string name)`을 구현해 `hit`을 받는다.
4. 상태를 추가하려면 컨트롤러를 복사하거나 Animator Override Controller를 쓴다.

## 품질 기준

검증의 `controller`가 모든 상태에 도달하고 Idle로 돌아온다. Death는 돌아오지 않는다.

## 실패 사례와 해결 방법

| 증상 | 원인과 해결 |
|---|---|
| 죽은 뒤 다시 움직이지 않음 | 의도한 동작이다. 되살릴 때 `animator.Rebind()`를 부른다. |
| 이벤트가 안 옴 | Animator와 같은 오브젝트에 스크립트가 있어야 한다. |
| 발이 미끄러짐 | `Speed`에 입력값(0~1)을 넣었다. m/s로 넣는다. |

## 관련 Script

`Adapters/Unity/com.artstudio.importer/Editor/ControllerBuilder.cs`, `Adapters/Unity/com.artstudio.importer/Editor/ControllerVerifier.cs`

## 사용 예제

```csharp
void Update() { animator.SetFloat("Speed", velocity.magnitude); if (attackPressed) animator.SetTrigger("Attack"); }
void OnArtStudioEvent(string name) { if (name == "hit") DealDamage(); }
```
