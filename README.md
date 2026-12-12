# Tideline · UE 5.8

성인 하반신 모델의 포즈에 따라 후면 연조직이 얼마나 움직이고 감쇠하는지 확인하는 데모입니다. 기본 화면은 허리와 무릎 사이를 담은 측면입니다. **3/4**를 누르면 골반 앞면과 수영복의 옆선을 한 번에 볼 수 있습니다.

## 실행

- [OpenEditor.cmd](OpenEditor.cmd)로 언리얼 에디터에서 [Beach 맵](Content/Coast/Beach.umap)을 엽니다. 플레이 버튼으로 시뮬레이션을 시작합니다.
- [StartDemo.cmd](StartDemo.cmd)로 같은 맵을 1600×900 게임 창에서 실행합니다. 두 실행 파일 모두 설치된 UE 5.8을 사용합니다.
- 실행 환경은 Windows, DirectX 12, SM6입니다. 기본 설치 경로가 다르면 환경 변수 `UE58_ROOT`를 `Engine` 폴더의 상위 폴더로 지정합니다. 최초 C++ 빌드에는 Visual Studio 2022의 C++ 도구와 Windows SDK가 필요합니다.

## 조작

| 조작 | 효과 |
| --- | --- |
| Stand / Shift / Step / Squat | 기본 자세, 한쪽으로 체중 싣기, 한쪽 다리 들기, 양쪽 무릎 굽히기 |
| Front / Side / Rear / 3/4 | 정면, 측면, 후면, 정면 사선 |
| 화면을 왼쪽 버튼으로 드래그 / 휠 | 수평·수직으로 카메라 회전 / 줌 |
| Detail / Full body | 하반신 확대 / 전신 동세 보기 |
| Guide | 전신 보기에서만 머리, 상체, 팔과 손, 종아리와 발을 포함하는 보조 메시 표시 전환 |
| Skin wetness / Change over time | 젖음 강도 설정 / 영역의 주기적 변화. 변화가 켜지면 슬라이더 값은 상한입니다. |
| 1 / 2 / 3 / 4 / 5 | 숫자 1~5로 모래, 진흙, 목욕 거품, 물, 연유 선택 |
| F | 현재 구도에서 한 번 뿌리기 |
| 마우스 오른쪽 버튼 누른 채 드래그 | 피부와 수영복에서 원하는 위치에 연속 분사 |
| C | 다른 설정을 유지하고 입자와 표면 잔여물 지우기 |
| Pulse | 짧게 무게중심을 내렸다가 복귀시켜 잔동작 관찰 |
| Pause 또는 Space | 시뮬레이션과 재질 시간 정지·재개. 정지 중에도 카메라 조작 가능 |
| Reset all | 자세와 연조직, 젖음 초기화. 카메라 구도 유지 |
| Reset view 또는 Home | 기본 측면 확대 구도로 복귀 |

## 물방울과 빛

**Detail → 3/4**에서 휠을 위로 다섯 칸 돌립니다. **Change over time**을 끄고 **Skin wetness**를 85%로 맞춘 뒤 **Pause** 상태에서 화면을 돌리면 피부에 맺힌 방울의 반사광이 움직입니다. [확대 화면](Saved/Frames/Drops.png)에서 방울 표면의 흰 반사점과 그 반대편 피부에 모인 따뜻한 빛을 비교할 수 있습니다.

[물방울 셰이더](Art/Shaders/WaterOptics.hlsl)는 방울의 높이와 물의 굴절률(1.333)을 사용해 피부색과 모공, 원단 무늬를 읽는 위치를 옮깁니다. 태양 방향으로부터 굴절된 빛이 닿는 자리를 구하고 집광 범위를 근사합니다. 피부와 원단은 원래 조명을 유지합니다. 반사광은 해변 파노라마와 태양을 사용합니다. 물방울마다 주변 물체의 그림자나 다중 굴절을 추적하지는 않습니다.

`M_Skin`, `M_Swim`, `M_Trim`의 `WaterFocus` 기본값은 1입니다. 0으로 설정하면 굴절과 반사를 유지한 채 집광만 끌 수 있습니다. `.\Tools\Author.ps1 -WaterOnly`로 이 세 재질과 공중 물줄기용 `M_WaterJet`만 다시 저장할 수 있습니다.

## 앞면 확인하기

**Detail → 3/4**를 누르고 마우스 휠을 위로 다섯 칸 돌립니다. 골반 앞면을 중심으로 확대됩니다. 이 상태에서 Stand, Step, Squat를 눌러 같은 방향에서 비교합니다. [검증 기록과 렌더](docs/Validation.md)를 참고하세요.

## 수정할 파일

- [Figure.blend](Art/Figure/Figure.blend)와 [모델 생성 코드](Tools/Figure.py)에 참고 이미지에 맞춘 하체와 스키닝이 있습니다. 골반 앞면 중앙은 골반 본에 고정하고, 허벅지와 연결되는 바깥쪽으로 갈수록 다리 웨이트가 늘어납니다. [솔리드 네 방향](Art/Studies/Solid_Model.png), [사선 확대](Art/Studies/Solid_Model_Detail.png)와 [단면 및 교차 검사](Art/Figure/Validation.json)를 함께 보세요.
- [전신 솔리드 렌더](Art/Studies/Body_Clay.png)와 [얼굴 상세](Art/Studies/Head_Clay.png)는 [전신 모델 생성 코드](Tools/Follower.py)로 만든 실제 메시입니다. 신체의 축은 기존 하체와 같고 머리카락, 눈, 입술, 상의와 테두리는 독립된 머터리얼 슬롯을 가집니다.
- [CoastPose.cpp](Source/AstraHip/CoastPose.cpp)는 발목을 기준으로 무릎과 골반을 배치합니다. [CoastStage.cpp](Source/AstraHip/CoastStage.cpp)는 포즈 전환, 카메라, 조명, 재질 시간과 전신 가이드 표시를 제어합니다. 별도 SK_Guide는 Leader Pose로 본 변환만 따라가며 충돌과 물리 계산에 참여하지 않습니다.
- [CoastFleshCage.cpp](Source/AstraHip/Volume/CoastFleshCage.cpp)에서 양쪽 후면에 사면체를 만들고 [CoastFleshComponent.cpp](Source/AstraHip/Volume/CoastFleshComponent.cpp)에서 Chaos Flesh와 GPU 디포머를 연결합니다. 피부와 수영복은 같은 변형장을 공유합니다. 원단에 독립적인 천 시뮬레이션은 적용하지 않았습니다.
- [원본 텍스처](Art/Surfaces)와 [생성 프롬프트](Art/Surfaces/Prompts.json), [재질 코드](Art/Shaders)를 함께 보관합니다. [새 피부 텍스처 생성 기록](Art/Surfaces/ProjectionPrompts.json)에 따라 생성한 T_Dermis는 sRGB 색으로, T_MicroHeight는 선형 높이로 사용합니다. 스키닝 전 좌표로 세 방향에서 투영합니다. 땀은 피부 UV를 따라 움직이는 두 크기의 물방울과 수막을 노멀, 색, 거칠기, 반사와 산란에 반영한 셰이더 효과입니다. M_Skin의 WetDarkening과 PoreStrength로 젖은 층의 흡광과 모공 강도를 조절할 수 있습니다. 바다와 구름은 파노라마입니다.
- [WBP_PosePanel_GPT63Astra](Content/Coast/UI/WBP_PosePanel_GPT63Astra.uasset)의 디자이너에서 위젯 배치를 수정할 수 있습니다. [런타임 위젯](Source/AstraHip/Astra/PosePanelGPT63Astra.cpp)은 저장된 컨트롤의 이벤트와 상태를 연결합니다.

## 다시 빌드하거나 검증하기

일반 실행은 위의 두 실행 파일로 충분합니다. 아래 명령은 프로젝트 루트의 PowerShell에서 사용합니다. 에셋을 다시 만들 때는 에디터의 해당 프로젝트를 닫고 수정한 원본을 먼저 보존하세요.

```powershell
.\Tools\Build.ps1
.\Tools\Author.ps1
.\Tools\Verify.ps1
```

`Author.ps1`은 재질과 해변 맵을 다시 저장하고 원본이 변경된 메시와 텍스처를 가져옵니다. 기존 위젯 트리는 보존합니다. `-MaterialsOnly`로 재질만 교체하거나 `-RebuildPosePanel`로 위젯 배치까지 초기화할 수 있습니다. 검증 보고서는 `Saved/Tests/Coast/index.json`, 실제 게임 화면은 `Saved/Frames`, 로그는 `Saved/Logs`에 생성됩니다.

모델의 절차적 원본을 바꿀 때만 아래 두 명령을 먼저 실행합니다. 첫 명령은 Blender 파일과 FBX, 미리보기를 다시 생성합니다. 두 번째 명령은 내보낸 두 FBX의 본과 좌표, UV를 검사합니다.

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
& $blender -b --factory-startup --python-exit-code 2 --python .\Tools\Figure.py -- --preview
& $blender -b --factory-startup --python-exit-code 2 --python .\Tools\FigureInspect.py
```

아래 명령으로 솔리드 렌더를 갱신한 뒤 메시와 공유 스켈레톤만 UE에 반영할 수 있습니다. 기존 재질로 메시만 교체할 때는 `-MeshesOnly`를 씁니다. 보조 모델과 피부만 다시 만들려면 Figure.py에 `--follower-only`를, SolidStudy.py에 `--full`을 전달한 뒤 `Author.ps1 -FollowerOnly`를 실행합니다. `Verify.ps1 -Offline`은 1/30초 간격으로 시뮬레이션하며 그래픽 메모리가 부족할 때 테스트가 시작되도록 대기 기준과 그림자 해상도를 낮춥니다.

```powershell
& $blender -b .\Art\Figure\Figure.blend --python-exit-code 2 --python .\Tools\SolidStudy.py
.\Tools\Author.ps1 -MeshesOnly
.\Tools\Verify.ps1
```

모델을 생성할 때는 [저장된 기울기 데이터](Art/Figure/ReferenceSlopes.npz)를 읽으므로 원본 PNG가 없어도 됩니다. 원본을 다시 측정할 때는 NumPy와 Pillow가 있는 Python으로 `python Tools/MeasureFigure.py solid.png depth.png normal.png`를 실행합니다. 이 스크립트는 제공된 2720×1530 이미지의 배치에 맞춰져 있습니다. 같은 명령 끝에 `--compare`를 붙이면 기울기 데이터는 그대로 두고 솔리드 렌더와 뎁스 이미지의 [윤곽 차이](Art/Studies/Comparison.json)를 계산합니다.
