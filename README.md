# Tideline · UE 5.8

성인 하반신 모델의 포즈에 따라 후면 연조직이 얼마나 움직이고 감쇠하는지 확인하는 데모입니다. 기본 화면은 허리와 무릎 사이를 담은 측면입니다. **3/4**를 누르면 골반 앞면과 수영복의 옆선을 한 번에 볼 수 있습니다.

Beach 맵의 기본 인물은 제공된 두 GLB에서 제작한 [SK_Bikini](Content/Coast/Bikini/SK_Bikini.uasset)와 [SK_BikiniGuide](Content/Coast/Bikini/SK_BikiniGuide.uasset)입니다. **Full body**를 선택하고 **B**로 탈을 벗기면 [정면](Saved/Frames/AtlasFront.png)과 [다리 들기](Saved/Frames/AtlasStep.png)를 볼 수 있습니다. **H**로 [얼굴](Saved/Frames/AtlasFace.png)을 확대합니다. 아래의 기존 녹화 영상은 교체 전 모델로 촬영했습니다.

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
| H | 얼굴 확대와 전신 보기 전환. 기본 측면 확대에서 시작하면 사선으로 얼굴을 보여 줍니다. |
| B | 토끼 인형탈 착용·해제. 처음에는 착용 상태이며 전신과 얼굴 확대에서 보입니다. |
| Z / X 길게 누르기 | 후면 화면 기준 왼쪽 / 오른쪽을 패드로 누르기. 놓으면 복원됩니다. |
| 마우스 가운데 버튼 길게 누르기 | 후면에서 누를 지점 선택. 한 번에 한 지점만 활성화됩니다. |
| Skin wetness / Change over time | 젖음 강도 설정 / 영역의 주기적 변화. 변화가 켜지면 슬라이더 값은 상한입니다. |
| Sand / Mud / Foam / Water / Condensed milk / Yellow fruit juice | 숫자 1~6으로 모래, 진흙, 목욕 거품, 물, 연유, 노란 과일 주스 선택 |
| Spray 또는 F | 현재 구도에서 한 번 뿌리기 |
| 마우스 오른쪽 버튼 누른 채 드래그 | 피부와 수영복에서 원하는 위치에 연속 분사 |
| Clear 또는 C | 다른 설정을 유지하고 입자와 표면 잔여물 지우기 |
| Pulse | 짧게 무게중심을 내렸다가 복귀시켜 잔동작 관찰 |
| Pause 또는 Space | 시뮬레이션과 재질 시간 정지·재개. 정지 중에도 카메라 조작 가능 |
| Reset all | 자세와 연조직, 젖음, 분사 흔적 초기화. 가이드와 토끼탈을 켜고 카메라 구도 유지 |
| Reset view 또는 Home | 기본 측면 확대 구도로 복귀 |

## 누름과 복원

**Detail → Rear**를 고른 뒤 왼쪽 버튼으로 살짝 돌려 후면 사선 구도를 잡습니다. **Z** 또는 **X**를 1초 정도 누른 뒤 놓습니다. 마우스 가운데 버튼으로 수영복이나 피부 위 지점을 직접 누를 수도 있습니다. 앞쪽과 정중선, 변형이 제한된 가장자리는 입력을 받지 않습니다. **Space**로 누른 상태를 정지하고 카메라를 돌려 단면의 변화를 확인하세요. **Reset all**로 누름과 남은 진동을 지울 수 있습니다.

[Chaos Flesh 접촉 코드](Source/AstraHip/Volume/CoastFleshComponent.cpp)는 선택한 쪽의 자유 입자에만 패드 깊이와 거리에 따른 제약을 걸고, 누르는 동안에도 피부와 옷이 같은 사면체를 따라가게 합니다. 버튼을 놓으면 제약이 풀리며 기존 솔버가 복원과 감쇠를 계산합니다. 패드는 접촉 위치를 보여 주는 메시이며 실제 압력 센서나 강체 충돌을 사용하지 않습니다.

[측정 그래프를 넣은 영상](Saved/Films/PressureMeasured.mp4) · [원본 영상](Saved/Films/Pressure.mp4) · [프레임별 수치](Saved/PressFrames/Motion.csv)

## 토끼 인형탈

실행 후 **H**를 누르면 [인형탈의 얼굴과 털](Saved/Frames/RabbitAngle.png)을 볼 수 있습니다. 마우스 왼쪽 버튼으로 돌리고 휠로 확대하세요. **B**로 탈을 벗겨 같은 각도에서 원래 모델과 비교할 수 있습니다. **H**를 다시 누르면 귀 끝부터 발까지 보이는 전신 구도로 돌아갑니다.

[SK_Rabbit](Content/Coast/Figure/SK_Rabbit.uasset)은 기존 하체의 머리 본을 따라가는 별도 메시입니다. 충돌과 연조직 계산에는 참여하지 않습니다. 짧은 털의 윤곽은 메시로 만들고 [플러시 텍스처](Art/Surfaces/T_Plush.png)를 [천 재질](Art/Shaders/Plush.hlsl)의 색, 표면 노멀과 거칠기에 반영했습니다. [생성 프롬프트](Art/Surfaces/PlushPrompt.json)와 [Blender 미리보기](Art/Studies/Rabbit.png)도 보관했습니다.

**H**를 누르고 **Shift → Squat → Stand**로 바꾸면 [귀의 잔동작](Saved/Films/Ears.mp4)을 볼 수 있습니다. [귀 스프링](Source/AstraHip/Motion/CoastEars.cpp)은 머리의 가속도에 따라 뿌리와 끝의 휨을 따로 계산합니다. 접힌 귀는 더 천천히 반응합니다. 안감과 털도 같은 곡선을 따라 휘며 털 한 올마다 물리를 계산하지 않습니다.

인형탈 녹화는 `.\Tools\Record.ps1 -Study Ears`, 누름 녹화는 `.\Tools\Record.ps1 -Study Pressure`로 다시 실행합니다. 두 스크립트 모두 FFmpeg와 FFprobe가 필요합니다. 누름 영상의 그래프는 FFmpeg의 ass 필터와 맑은 고딕이 있는 환경에서 `python Tools/pressure_trace.py`를 실행해 만듭니다. 그래프는 누르기 전 위치를 0mm로 하며 음수는 놓았을 때 바깥쪽으로 튀어나온 거리입니다.

## 물방울과 빛

**Detail → 3/4**에서 휠을 위로 다섯 칸 돌립니다. **Change over time**을 끄고 **Skin wetness**를 85%로 맞춘 뒤 **Pause** 상태에서 화면을 돌리면 피부에 맺힌 방울의 반사광이 움직입니다. [확대 화면](Saved/Frames/Drops.png)에서 방울 표면의 흰 반사점과 그 반대편 피부에 모인 따뜻한 빛을 비교할 수 있습니다.

[물방울 셰이더](Art/Shaders/WaterOptics.hlsl)는 방울의 높이와 물의 굴절률(1.333)을 사용해 피부색과 모공, 원단 무늬를 읽는 위치를 옮깁니다. 태양 방향으로부터 굴절된 빛이 닿는 자리를 구하고 집광 범위를 근사합니다. 피부와 원단은 원래 조명을 유지합니다. 반사광은 해변 파노라마와 태양을 사용합니다. 물방울마다 주변 물체의 그림자나 다중 굴절을 추적하지는 않습니다.

`M_BikiniSkin`과 `M_BikiniSwim`의 `WaterFocus` 기본값은 1입니다. 0으로 설정하면 굴절과 반사를 유지한 채 집광만 끌 수 있습니다. `.\Tools\Author.ps1 -WaterOnly`로 새 인물과 기존 인물의 관련 재질, 공중 물줄기용 `M_WaterJet`을 다시 저장할 수 있습니다.

## 재료 비교와 녹화

**Yellow fruit juice** 또는 **6**으로 맑은 노란 과일 주스를 고릅니다. **F**로 한 번 뿌리거나 마우스 오른쪽 버튼을 누른 채 드래그합니다. 주스는 물의 분사 간격, 중력, 튀는 속도와 표면 흐름 설정을 공유합니다. 막이 얇아지면 아래 무늬가 더 뚜렷이 보이며, 두꺼운 방울에서는 파란빛을 더 많이 흡수해 노란색이 진해집니다. 재료를 바꿔도 이미 뿌린 주스는 원래 색을 유지합니다.

[노란 과일 주스 영상](Saved/Films/YellowFruitJuice.mp4)은 `.\Tools\Record.ps1 -Study YellowFruitJuice`로 다시 녹화할 수 있습니다. 조작 패널을 숨기고 두 번 분사하는 과정을 9초간 촬영합니다.

[네 재료 연속 영상](Saved/Films/FourPours_KO.mp4)은 진흙, 연유, 노란 과일 주스, 물을 3초씩 같은 장면에서 보여 줍니다. 중간에 초기화하지 않습니다. 마지막 물은 진흙과 연유 위에 투명한 층을 만들며, 흙을 녹이거나 씻어 내는 과정은 계산하지 않습니다.

```powershell
.\Tools\Record.ps1 -Study FourPours
python .\Tools\pour_labels.py
```

첫 명령은 [12초짜리 원본](Saved/Films/FourPours.mp4)을 저장합니다. 두 번째 명령은 같은 원본 프레임에 한글 재료명과 순서를 넣어 별도의 영상으로 인코딩합니다. 맑은 고딕과 FFmpeg의 ass 필터가 필요합니다.

왼쪽 아래 패널에서 **Condensed milk**를 선택하고 **Spray**를 누릅니다. **Step**으로 다리를 들어 올리거나 화면을 돌리면 연유가 표면에 붙어 있는 모습을 확인할 수 있습니다. **Clear**로 지운 뒤 같은 위치에 **Water**를 뿌려 비교합니다. **Pause**는 물리, 분사, 흐름을 함께 멈춥니다.

[분사 코드](Source/AstraHip/Surface/CoastSpray.cpp)는 포즈가 적용된 LOD 0의 피부와 수영복 삼각형에 광선을 쏘고, 충돌 위치와 표면을 따른 중력 방향을 기준 자세의 좌표로 변환합니다. 비행 중에는 중력 가속도와 비행 시간으로 경로를 계산합니다. [접촉 셰이더](Art/Shaders/Impact.hlsl)는 재료당 최대 56개, 전체 최대 160개 자국의 경과 시간, 반경, 흐름 길이와 감쇠를 사용해 색과 노멀, 거칠기, 반사를 조절합니다. 물은 얇고 빨리 흐르며, 연유는 천천히 늘어나다 끝에 두꺼운 방울이 맺힙니다. 모래는 입자, 진흙은 뭉침, 거품은 기포의 차이를 표현합니다.

비행 목표는 발사 순간의 스키닝된 표면으로 정합니다. 빠르게 움직이는 중에는 착지 위치와 약간의 차이가 날 수 있습니다. 표면 흐름은 처음 닿은 방향에 기반한 근사입니다. 액체의 전체 부피, 서로 다른 물질 사이의 혼합, 바닥의 잔류물은 계산하지 않습니다. 분사로 인한 힘은 Chaos Flesh에 전달하지 않습니다.

[녹화 스크립트](Tools/Record.ps1)를 실행하면 현재 UE 프로젝트의 Beach 맵에서 270프레임을 순서대로 캡처하고 FFmpeg로 [9초짜리 1080p 영상](Saved/Films/CondensedMilk.mp4)을 만듭니다. FFmpeg와 FFprobe가 PATH에 있어야 하며, PNG는 Saved/MilkFrames에 남습니다.

## 앞면 확인하기

**Detail → 3/4**를 누르고 마우스 휠을 위로 다섯 칸 돌립니다. 골반 앞면을 중심으로 확대됩니다. 이 상태에서 Stand, Step, Squat를 눌러 같은 방향에서 비교합니다. [검증 기록과 렌더](docs/Validation.md)를 참고하세요.

## 기본 인물 수정

[편집용 Blender 파일](Saved/Bikini/Rig/BikiniRig.blend)에는 절단 전 메시, 심, 17개 본과 4K 베이크 세 장이 들어 있습니다. 피부와 옷의 뒷부분은 같은 변형장을 사용하고, 상체·팔·종아리·발은 별도 메시에서 Leader Pose로 본 변환만 따릅니다. 분리선 80개 정점은 각 위치에서 같은 본에 고정했습니다.

- UV0에는 [베이크 코드](Tools/BikiniBakeProject.py)로 전사한 베이스 컬러, 탄젠트 노멀, 거칠기와 금속성이 들어갑니다. 원본 GLB에 별도 AO가 없어 ORM의 R은 1로 둡니다. Blender의 +Y 노멀은 UE 텍스처에서 녹색 채널을 반전합니다.
- UV1은 땀의 이동 방향을 정합니다. [AtlasFlow](Art/Shaders/AtlasFlow.hlsl)가 물방울 기울기를 UV0의 탄젠트 좌표로 변환합니다. [피부 셰이더](Art/Shaders/BikiniSkin.hlsl)는 스키닝 전 위치에서 [생성한 피부결](Art/Surfaces/BikiniPrompts.json)을 세 방향으로 투영합니다. `DermisStrength`, `PoreStrength`, `WetDarkening`으로 색 변화, 모공, 젖은 층의 어두움을 조절합니다.
- 손과 수영복이 닿아 원본에서 가려진 피부는 인접 피부색으로 보간했습니다. 눈과 입의 열린 경계, 리본과 머리카락에서 서로 겹치는 면은 유지했습니다. [검사 결과](docs/Validation.md)를 참고하세요.

기본 실행에는 Content의 UE 에셋만 필요합니다. 동일한 GLB 쌍에서 다시 만들 때는 Python 3.12, NumPy 2.2.2, SciPy 1.15.1, OpenCV 4.11, xatlas 0.0.9, Blender 5.2를 사용합니다. 두 GLB가 다른 위치에 있으면 `--input`의 폴더를 변경합니다.

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
python Tools/BikiniBake.py all --input "$HOME\Downloads"
& $blender -b --factory-startup --python-exit-code 1 -P Tools/BikiniRig.py
& $blender -b --factory-startup --python-exit-code 1 -P Tools/BikiniRig.py -- --pack
& $blender -b --factory-startup --python-exit-code 1 -P Tools/BikiniRigInspect.py -- --preview
.\Tools\Build.ps1
.\Tools\Author.ps1 -BikiniOnly
.\Tools\Verify.ps1 -Offline
```

UV 작업을 먼저 끝내려면 `all` 대신 `prepare`, `pack`을 차례로 실행하세요. 이후 `project`와 첫 리깅 명령은 병렬 실행할 수 있습니다. 둘 다 끝나면 `--pack`으로 텍스처를 내장합니다. 원본 GLB는 외부에 두고 중간 결과는 `Saved/Bikini` 아래에 저장합니다. 피부결 PNG가 없을 때는 기존 `T_BikiniDermis` 에셋을 재사용합니다. `-Preview`로 모션을 검증하면 `Saved/Preview`에 저장되어 이전 녹화 프레임이 유지됩니다.

## 교체 전 모델과 공통 시스템

- [Figure.blend](Art/Figure/Figure.blend)와 [모델 생성 코드](Tools/Figure.py)에 참고 이미지에 맞춘 하체와 스키닝이 있습니다. 골반 앞면 중앙은 골반 본에 고정하고, 허벅지와 연결되는 바깥쪽으로 갈수록 다리 웨이트가 늘어납니다. [솔리드 네 방향](Art/Studies/Solid_Model.png), [사선 확대](Art/Studies/Solid_Model_Detail.png)와 [단면 및 교차 검사](Art/Figure/Validation.json)를 함께 보세요.
- [전신 솔리드 렌더](Art/Studies/Body_Clay.png)와 [얼굴 상세](Art/Studies/Head_Clay.png)는 [전신 모델 생성 코드](Tools/Follower.py)로 만든 실제 메시입니다. 신체의 축은 기존 하체와 같고 머리카락, 눈, 입술, 상의와 테두리는 독립된 머터리얼 슬롯을 가집니다.
- [CoastPose.cpp](Source/AstraHip/CoastPose.cpp)는 발목을 기준으로 무릎과 골반을 배치합니다. [CoastStage.cpp](Source/AstraHip/CoastStage.cpp)는 포즈 전환, 카메라, 조명, 재질 시간과 전신 가이드 표시를 제어합니다. 두 모델 모두 별도 가이드는 Leader Pose로 본 변환만 따라가며 연조직 계산에 참여하지 않습니다.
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

`Author.ps1`은 재질과 해변 맵을 다시 저장하고 원본이 변경된 메시와 텍스처를 가져옵니다. 기존 위젯 트리는 보존합니다. `-SprayOnly`는 분사 재질을 저장하고 기존 포즈 위젯에 재료 패널이 없으면 추가합니다. `-MaterialsOnly`로 재질만 교체하거나 `-RebuildPosePanel`로 위젯 배치까지 초기화할 수 있습니다. 검증 보고서는 `Saved/Tests/Coast/index.json`, 실제 게임 화면은 `Saved/Frames`, 로그는 `Saved/Logs`에 생성됩니다.

모델의 절차적 원본을 바꿀 때만 아래 두 명령을 먼저 실행합니다. 첫 명령은 Blender 파일과 FBX, 미리보기를 다시 생성합니다. 두 번째 명령은 내보낸 두 FBX의 본과 좌표, UV를 검사합니다.

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.2\blender.exe'
& $blender -b --factory-startup --python-exit-code 2 --python .\Tools\Figure.py -- --preview
& $blender -b --factory-startup --python-exit-code 2 --python .\Tools\FigureInspect.py
```

인형탈만 수정하려면 기존 Figure.blend를 읽는 [전용 생성 코드](Tools/Rabbit.py)를 실행한 뒤 UE에 적용합니다. 아래 명령은 원본 신체 파일을 그대로 유지합니다. 배경 셰이더만 바꿨을 때는 `Author.ps1 -HorizonOnly`를 사용합니다.

```powershell
& $blender -b --factory-startup --python-exit-code 2 --python .\Tools\Rabbit.py -- --preview
.\Tools\Author.ps1 -RabbitOnly
```

아래 명령으로 솔리드 렌더를 갱신한 뒤 메시와 공유 스켈레톤만 UE에 반영할 수 있습니다. 기존 재질로 메시만 교체할 때는 `-MeshesOnly`를 씁니다. 보조 모델과 피부만 다시 만들려면 Figure.py에 `--follower-only`를, SolidStudy.py에 `--full`을 전달한 뒤 `Author.ps1 -FollowerOnly`를 실행합니다. `Verify.ps1 -Offline`은 1/30초 간격으로 시뮬레이션하며 그래픽 메모리가 부족할 때 테스트가 시작되도록 대기 기준과 그림자 해상도를 낮춥니다.

```powershell
& $blender -b .\Art\Figure\Figure.blend --python-exit-code 2 --python .\Tools\SolidStudy.py
.\Tools\Author.ps1 -MeshesOnly
.\Tools\Verify.ps1
```

모델을 생성할 때는 [저장된 기울기 데이터](Art/Figure/ReferenceSlopes.npz)를 읽으므로 원본 PNG가 없어도 됩니다. 원본을 다시 측정할 때는 NumPy와 Pillow가 있는 Python으로 `python Tools/MeasureFigure.py solid.png depth.png normal.png`를 실행합니다. 이 스크립트는 제공된 2720×1530 이미지의 배치에 맞춰져 있습니다. 같은 명령 끝에 `--compare`를 붙이면 기울기 데이터는 그대로 두고 솔리드 렌더와 뎁스 이미지의 [윤곽 차이](Art/Studies/Comparison.json)를 계산합니다.
