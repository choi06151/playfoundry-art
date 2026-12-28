# Unity 연동

애셋 패키지(`Metadata/import.json`이 있는 폴더)를 Unity로 가져오고, 엔진 안에서 제대로 들어왔는지 확인하는 방법입니다.

## 1. 내 프로젝트에 가져오기

1. Unity에서 **Window > Package Manager > + > Install package from disk...** 를 열고 `Adapters/Unity/com.artstudio.importer/package.json`을 고릅니다.
2. 메뉴 **Art Studio > Import Package...** 에서 패키지 폴더를 고릅니다. 예: `Output/Assets3D/Grim_Reaper`
3. 결과는 `Assets/ArtStudio/<애셋>/`에 생기고, 점검 결과는 Console에 나옵니다.

패키지를 다시 만들었다면 **Art Studio > Reimport**를 누릅니다. 선택한 애셋만, 선택이 없으면 전부 다시 가져옵니다.

| 폴더 | 내용 |
|---|---|
| `Prefabs/` | 씬에 바로 놓는 프리팹. 스프라이트는 `<애셋>_<세트>.prefab` |
| `Animations/` | 3D AnimatorController |
| `Materials/` | URP가 켜져 있으면 URP Lit, 아니면 Standard. HDRP는 지원하지 않습니다 |
| `Models/`, `Textures/` | 원본과 임포트 설정 |
| `Sprites/<세트>/` | 시트, 아틀라스, 방향별 클립, 컨트롤러 |

**주의:** 다시 가져오면 생성된 파일을 덮어씁니다. GUID는 유지되어 씬의 참조는 끊기지 않지만, 직접 고친 내용은 사라집니다. 고치려면 Prefab Variant나 Animator Override Controller를 따로 만드세요. 새 패키지에서 빠진 파일은 자동으로 지우지 않습니다.

## 2. 코드에서 쓰기

| 파라미터 | 종류 | 동작 |
|---|---|---|
| `Speed` | float, m/s | Idle ↔ Walk ↔ Run. 전환 기준은 `import.json`의 클립 속도에서 계산합니다. 속도가 없으면 Walk 1, Run 2로 봅니다 |
| `Attack`, `Dash`, `Hit` 등 | trigger | 한 번 재생하고 Idle로 돌아갑니다. `Hit`은 다른 동작도 끊습니다 |
| `Death` | trigger | 어느 상태에서나 시작하고 돌아오지 않습니다. 되살릴 때는 `animator.Rebind()` |
| 그 밖의 반복 클립 | bool | 켜져 있는 동안 재생합니다 |
| `MoveX`, `MoveY` | float | 스프라이트의 방향. S(카메라 쪽)는 (0, -1), W는 (-1, 0) |

캐릭터가 멈춰도 `MoveX`/`MoveY`에는 마지막 방향을 남겨 두세요. (0, 0)에는 방향이 없습니다.

```csharp
animator.SetFloat("Speed", velocity.magnitude);
if (velocity.sqrMagnitude > 0.01f) { var d = velocity.normalized; animator.SetFloat("MoveX", d.x); animator.SetFloat("MoveY", d.y); }
animator.SetTrigger("Attack");
```

### 애니메이션 이벤트

발소리나 타격 시점은 클립 안에 AnimationEvent로 들어갑니다. 받을 함수가 없어도 오류가 나지 않도록 `DontRequireReceiver`로 넣었습니다. 별도 데이터 파일 대신 이 방식을 쓴 이유는 런타임 코드 없이 동작하고 블렌딩 중에도 시점이 맞기 때문입니다. 받으려면 Animator와 같은 오브젝트에 함수 하나만 둡니다.

```csharp
void OnArtStudioEvent(string name) { if (name == "hit") DealDamage(); }
```

## 3. 자동 검증

```
uv run artstudio export --package Output/Assets3D/Grim_Reaper --engine unity
```

`Workspace/UnityTest`에 만든 시험용 프로젝트만 엽니다. 사용자 프로젝트와 열려 있는 에디터는 건드리지 않으며, 이 도구가 만들지 않은 폴더는 거부합니다. 한 번에 7~30초 걸립니다.

Python에서는 옵션을 더 쓸 수 있습니다.

```python
from artstudio.adapters import unity
unity.verify("Output/Assets3D/Grim_Reaper")                        # GPU 없이 점검
unity.verify("Output/Assets3D/Grim_Reaper", preview="shot.png")    # Unity가 그린 확인용 이미지도 저장
unity.verify("Output/Assets3D/Grim_Reaper", urp=True)              # URP 프로젝트. 약 1.5GB가 더 필요
```

| 점검 | 확인하는 것 |
|---|---|
| `avatar`, `facing`, `height` | Avatar 유효성, Humanoid 여부, +Z를 보는지, 실제 높이 |
| `clips`, `clip_motion` | 이름, 길이, 반복, 이벤트. 뼈가 실제로 움직이는지, 루트 모션 속도 |
| `controller`, `sprite_controller` | Animator를 실제로 돌려 각 상태에 도달하고 돌아오는지 |
| `materials`, `lod_group`, `prefab` | 텍스처 연결, 색 공간, LOD 단계와 삼각형 수 |
| `sprites`, `sprite_textures`, `sprite_clips`, `sprite_directions`, `atlas` | 자르기 위치, 피벗, PPU, Point 필터, 무압축, 방향, 아틀라스 |

Humanoid가 아닌 모델은 정면을 잴 수 없으므로 `preview` 이미지로 확인합니다. 통과했다는 것은 데이터가 맞다는 뜻이고, 보기 좋은지는 사람이 봐야 합니다.

## 4. 문제 해결

| 증상 | 조치 |
|---|---|
| `Unity has no usable licence` | Unity Hub에 로그인하고 라이선스를 활성화합니다 |
| `open in another Unity editor` | `Workspace/UnityTest`를 연 에디터 창을 닫습니다 |
| `take '...' is not in the FBX` | `import.json`의 `take`와 FBX의 테이크 이름을 맞춥니다. 오류에 실제 이름이 나옵니다 |
| 아틀라스가 패킹되지 않음 | Project Settings > Editor > Sprite Packer를 **Sprite Atlas V2 - Enabled**로 바꿉니다 |
| 원인을 모르겠음 | `Workspace/UnityTest/ArtStudio/<애셋>.log`를 봅니다 |

검증한 버전은 Unity 6000.3.22f1입니다. 패키지는 2022.3 이상을 대상으로 작성했지만 2022.3에서는 실행해 보지 않았습니다.

## 5. Unreal

`--engine unreal`은 `Workspace/UnrealTest`에서 같은 `import.json`을 읽습니다. 메시, 텍스처, 머티리얼, 애니메이션을 가져와 점검하며 UE 5.8.4에서 실행해 확인했습니다. 아직 하지 않는 것은 다음과 같습니다.

- 스프라이트, Animation Blueprint, 이벤트, 반복 설정
- 스켈레탈 메시의 LOD는 FBX의 것을 쓰지 않고 Unreal이 다시 만듭니다
- 정면 방향과 화면 모습은 점검하지 않습니다
