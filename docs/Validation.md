# 골반 앞면과 포즈 검증

2026년 12월 12일, Windows에서 Blender 5.2와 UE 5.8.4 에디터 모듈로 확인했습니다. 오른쪽 패널이 보이는 이미지는 모두 저장된 Beach 맵을 D3D12 SM6로 렌더한 1440×810 게임 화면입니다.

## Beach 기본 인물

[전신](../Saved/Frames/AtlasFront.png) · [다리 들기](../Saved/Frames/AtlasStep.png) · [얼굴](../Saved/Frames/AtlasFace.png) · [네 자세와 네 방향](../Saved/Bikini/Rig/Poses.png)

| 검사 | 결과 |
| --- | --- |
| [메시 정리](../Tools/BikiniBake.py) | 종아리에서 뒤집힌 면을 교정하고, 상의 아래에서 마주 보는 두 경계선을 따라 삼각형 36개를 연결했습니다. 발가락 양쪽은 인접 면을 나누고, 상의 앞밴드의 빈 부분은 반대편과 같은 방향으로 두 면을 추가했습니다. 접힌 리본의 잘못 합쳐진 정점은 위치를 유지한 채 분리했습니다. |
| UV와 베이크 | 정점 25,507개와 삼각형 50,229개입니다. UV0 섬 1,623개가 아틀라스의 62.4%를 사용합니다. 삼각형 겹침과 면적 0인 UV 면이 없습니다. 4K 텍스처는 [베이크 기록](../Saved/Bikini/Bake/BakeReport.json)과 [Blender 파일](../Saved/Bikini/Rig/BikiniRig.blend)에서 확인할 수 있습니다. |
| [리깅](../Saved/Bikini/Rig/Validation.json) | SK_Bikini 8,799면과 SK_BikiniGuide 41,430면의 17개 본이 기존 기준 자세와 일치합니다. FBX를 다시 불러온 뒤 네 기본 자세에서 분리선 정점 80개가 정확히 겹쳤습니다. 11개 스키닝 자세에서 피부와 수영복, 어깨 주변, 얼굴과 토끼탈 사이의 교차는 0건입니다. |
| UE 렌더 버퍼 | LOD 0의 실제 인덱스에서 위치가 같은 정점을 합쳐 검사했습니다. 높이 142cm 아래 피부의 모든 엣지에 방향이 반대인 면이 하나씩 있으며 UV 심과 메시 경계의 노멀 불일치는 0건입니다. UV 두 채널 모두 32비트입니다. |

눈과 입의 원래 개구부, 리본과 헤어의 겹치는 장식 면은 피부 폐곡면 검사에서 제외했습니다. 원본 하이폴이 가리는 손과 원단 접촉부의 피부색은 주변에서 보간했습니다. 이 검사는 11개 자세의 본 변형을 대상으로 하며 연조직이 변형되는 모든 순간의 충돌을 보장하지 않습니다. 아래 기존 Blender 조형 자료와 MP4 영상은 교체 전 기록입니다.

## 교체 전 모델의 참고 이미지와 실제 메시

[![기본 자세의 솔리드 렌더](../Art/Studies/Solid_Model.png)](../Art/Studies/Solid_Model.png)

정면, 사선, 측면, 후면 순서입니다. [사선 확대](../Art/Studies/Solid_Model_Detail.png)에서 골반 앞쪽의 돌출과 허벅지 접힘을 확인할 수 있습니다. 모두 저장한 Blender 메시에서 렌더링했습니다.

키 170cm, 이미지상 1cm당 8.25픽셀로 가정했습니다. 앞·뒤 윤곽을 평균해 좌우 폭을 정하고 측면에서 앞뒤 깊이와 무릎 위치를 잡았습니다. 정면과 후면의 노멀 및 뎁스 기울기를 좌우 대칭으로 맞춰 허리, 허벅지, 무릎의 국소 굴곡을 조정했습니다. 수영복은 두께와 테두리가 있는 별도 표면입니다.

[윤곽 비교](../Art/Studies/Comparison.json)에서 높이 41~112cm를 1cm 간격으로 측정했습니다. 72개 단면의 평균 절대 차이는 정면 전체 폭 0.16cm, 측면 두께 0.277cm입니다. 팔이 옆구리를 일부 가리고 있고 생성 이미지의 뎁스에는 실측 단위가 없으므로 투영 윤곽에만 해당하는 값입니다.

## 전신과 피부

[![전신 솔리드](../Art/Studies/Body_Clay.png)](../Art/Studies/Body_Clay.png)

[정면](../Saved/Frames/BodyFront.png) · [사선](../Saved/Frames/BodyAngle.png) · [후면](../Saved/Frames/BodyRear.png)

SK_Guide는 정점 180,294개, 삼각형 357,720개로 이루어진 하나의 스켈레탈 메시입니다. 헤어와 얼굴의 세부 형태는 참고 이미지의 윤곽을 보며 수작업으로 정한 곡면입니다. 팔과 손, 발과 발가락은 볼륨을 합치고 곡률에 따라 면 수를 줄였습니다. 기존 SK_Figure와 공용 스켈레톤, Figure.fbx의 SHA-256을 작업 전후 비교해 세 파일 모두 동일함을 확인했습니다. 허리와 종아리는 두 메시의 단면을 겹쳐 연결해서 비스듬한 빛에서 이음선이 보일 수 있습니다.

현재 모델을 같은 조명과 정면 카메라에서 [건조](../Saved/Frames/Dry.png)와 [젖음](../Saved/Frames/Wet.png)으로 비교했습니다. 오른쪽 허벅지 안쪽 표본 영역(화면 좌표 604~734, 395~619)에서 RGB를 2.2제곱한 후 가중 평균한 밝기가 0.339에서 0.301로 약 11% 낮아졌습니다. 이는 톤 매핑을 거친 특정 영역의 결과입니다. 땀은 피부에 고정한 UV1의 세로 방향을 따르므로 관절이 많이 기울어지면 실제 중력과 차이가 생깁니다.

### 물방울 확대 비교

젖음 85%에서 포즈와 시간을 고정하고 같은 카메라로 [집광 끔](../Saved/Frames/DropsUnfocused.png), [집광 켬](../Saved/Frames/Drops.png), [태양 방향 반전](../Saved/Frames/DropsReverse.png)을 저장합니다. 앞의 두 화면은 `WaterFocus`만 바뀝니다. [검증 스크립트](../Tools/Verify.ps1)는 4픽셀 간격으로 72,518곳을 비교해 녹색 채널이 15단계 넘게 밝아진 지점의 비율이 0.1~15%인지 확인합니다. 집광이 사라지거나 전체 노출이 바뀌는 경우를 구별하기 위한 검사입니다.

피부에 남은 물은 [굴절과 집광 셰이더](../Art/Shaders/WaterOptics.hlsl)가 처리합니다. [분사 중인 물](../Saved/Frames/WaterFlight.png)은 반투명 메시를 사용하며, [표면에 닿은 물](../Saved/Frames/Water.png)은 충돌점과 흐름 경로에 따라 렌즈의 반경과 높이가 달라집니다.

## 토끼 인형탈

[정면](../Saved/Frames/RabbitFront.png) · [사선](../Saved/Frames/RabbitAngle.png) · [후면](../Saved/Frames/RabbitRear.png) · [벗은 상태](../Saved/Frames/Unmasked.png)

[인형탈 FBX](../Art/Figure/Rabbit.fbx)에서 머리를 감싸는 원단의 삼각형 20,502개를 검사했습니다. 새 인물의 얼굴과 머리카락 정점에서 원단까지의 최소 거리는 약 11mm였습니다.

UE에서 SK_Rabbit이 SK_Bikini의 머리 본을 따라가는지, 가이드를 숨기거나 탈만 벗길 때 표시 상태가 바뀌는지 확인했습니다. 카메라는 전신에서 탈의 높이까지 포함하며, 얼굴 확대는 머리 위치를 따라갑니다.

FBX 왕복 검사에서 귀에 16개 모프 타깃을 추가한 뒤에도 17개 본의 기준 변환과 얼굴 정점이 유지됐습니다. UE가 기존 FBX 바인드 포즈에 변형기가 모두 들어 있지 않다는 경고를 냈고, 이어서 유효한 포즈를 찾아 16개 타깃을 불러왔습니다. **Stand → Squat** 중 뿌리와 끝의 각도 크기를 더한 최댓값은 선 귀 0.108rad, 접힌 귀 0.224rad였습니다. 일시정지 중 값이 유지됐고 재개 2초 후 양쪽 모두 0.001rad 아래로 줄었습니다. [귀 움직임](../Saved/Films/Ears.mp4)

## 패드 누름

[누름 녹화 검사](../Source/AstraHip/Tests/CoastMotionCapture.cpp)는 기본 자세에서 양쪽 사선과 측면을 차례로 보여 줍니다. 입력한 위치가 앞면이면 누르기를 거부하며, 고정 입자의 이동 오차와 해제 후 복원을 검사합니다. 접촉점이 들어간 거리는 정지 위치를 기준으로 하며 머티리얼 표면에 해당하는 사면체 보간값과 스키닝 가중치에서 추정합니다. 실제 인체의 물성 측정값은 아닙니다.

30fps로 촬영한 세 구간 모두 최대 눌림은 26.7mm였습니다. 놓은 뒤 처음 바깥쪽으로 튀어나온 거리는 약 2.8mm였고, 각 구간 마지막 프레임에서 남은 오차는 0.01mm 미만이었습니다. 고정 입자 오차는 소수점 다섯 자리에서 0.00000cm였습니다. 그래프는 촬영한 PNG와 같은 프레임의 접촉점 변위를 [후처리 스크립트](../Tools/pressure_trace.py)에서 합성합니다.

[측정 영상](../Saved/Films/PressureMeasured.mp4) · [UE 원본](../Saved/Films/Pressure.mp4) · [측정 기록](../Saved/PressFrames/Motion.csv)

## 같은 각도에서 본 앞면

| 기본 자세 | 다리 들기 | 무릎 굽히기 |
| --- | --- | --- |
| [![Stand](../Saved/Frames/Fit.png)](../Saved/Frames/Fit.png) | [![Step](../Saved/Frames/FitStep.png)](../Saved/Frames/FitStep.png) | [![Squat](../Saved/Frames/FitSquat.png)](../Saved/Frames/FitSquat.png) |

### 교체 전 조형의 단면 기록

모델 중앙의 지지면을 양쪽 골반으로 부드럽게 이었습니다. 고관절을 회전해도 중앙이 당겨지지 않도록 앞쪽 중앙에서 검사한 정점 1,713개에는 골반 본 웨이트를 1로 지정했습니다.

- [Blender 검사](../Art/Figure/Validation.json)에서 높이 85~93cm 사이의 피부 9개 단면, 수영복 9개 단면을 확인했습니다. 양옆 4cm까지 앞면이 이어지고 가운데가 부드럽게 나오는지 검사합니다. 높이 86cm에서 피부와 원단 중앙이 좌우 4cm 지점보다 각각 약 4.0mm, 3.9mm 앞으로 나옵니다.
- Blender에서 고관절과 무릎을 네 가지 각도 조합으로 검사했습니다. 각 자세에서 앞쪽 55개 측정선 모두 원단이 피부보다 앞에 있었고 피부와 원단 사이의 교차, 피부 자체 교차, 원단 자체 교차는 각각 0건이었습니다. 이 검사는 본 변형을 대상으로 합니다.
- [FBX 재검사](../Art/Figure/RoundTrip.json)에서 두 메시의 17개 본과 기준 변환이 일치했습니다. 두 메시의 면적이 0인 UV 삼각형 수와 골반·허벅지 연결부의 타일 좌표 오차는 모두 0이었습니다.

## UE 자동 검사

[검사 코드](../Source/AstraHip/Tests/CoastRuntime.cpp)에서 저장된 위젯의 클릭과 슬라이더 이벤트를 호출합니다. [결과 보고서](../Saved/Tests/Coast/index.json)에서 두 테스트 모두 통과했습니다.

| 항목 | 결과 |
| --- | --- |
| AstraHip.Flesh.Cages | 사면체 720개의 방향과 공간 보간을 확인했습니다. 앞면과 정중선의 탄성 변형 가중치는 0입니다. |
| AstraHip.Play.RenderedStudy | 물줄기를 포함한 재질 16개, 버튼 24개와 슬라이더, 네 자세, 전신 가이드, 토끼탈, 카메라, 일시정지, 초기화와 물리 반응을 검사했습니다. |
| GPU 변형 | 최종 LOD 0에서 정점 979개가 후면 변형을 받습니다. |
| Pulse | 고정 간격 검사에서 무릎을 굽힌 자세의 자유 입자와 해당 입자의 본 기반 목표 위치 사이의 최대 거리가 3.79cm까지 증가한 후 3.37cm로 줄었습니다. 고정 입자의 오차는 소수점 네 자리에서 0.0000cm였습니다. 이 값은 내부 입자 기준이며 화면의 표면 이동량과 다릅니다. |

다른 구도도 [기본 측면](../Saved/Frames/Side.png), [정면 체중 이동](../Saved/Frames/Front.png), [사선](../Saved/Frames/Oblique.png), [후면](../Saved/Frames/Rear.png), [다리 들기 전신](../Saved/Frames/Stride.png), [무릎 굽히기 전신](../Saved/Frames/Squat.png), [젖음 0%](../Saved/Frames/Dry.png), [젖음 100%](../Saved/Frames/Wet.png)에서 비교할 수 있습니다.

## 분사와 녹화

[주스 분사](../Saved/Frames/JuiceFlight.png) 후 [Water를 선택한 화면](../Saved/Frames/JuiceFilm.png)에서 주스의 색이 남습니다. [단독 녹화](../Saved/Films/YellowFruitJuice.mp4)에서는 물과 같은 흐름 설정으로 두 차례 분사합니다.

[연속 녹화 검사](../Saved/Tests/CaptureFourPours/index.json)에서 90프레임씩 진흙, 연유, 노란 과일 주스, 물을 차례로 선택합니다. 장면을 초기화하지 않고 각 구간의 마지막 0.2초에 들어갈 때 누적 접촉 수와 재료별 잔류 상태를 검사합니다. 진흙과 연유의 색과 요철 위에 주스와 물의 투명한 막이 겹칩니다. 물이 오염물을 제거하는 기능은 포함하지 않습니다. [한글 재료명 포함](../Saved/Films/FourPours_KO.mp4) · [원본](../Saved/Films/FourPours.mp4)

한 번씩 분사했을 때 모델에 닿은 지점 수는 [모래](../Saved/Frames/Sand.png) 19개, [진흙](../Saved/Frames/Mud.png) 16개, [거품](../Saved/Frames/Foam.png) 15개, [물](../Saved/Frames/Water.png) 29개, [연유](../Saved/Frames/Milk.png) 22개였습니다. 버튼과 달리 직접 위치를 지정하는 경로는 전신 화면의 상의에 물을 뿌려 검사했습니다. [자세 변경 후의 연유](../Saved/Frames/MilkStep.png), 일시정지 중 표면 시간 고정, 초기화 후 자국 수 0을 확인했습니다.

[녹화 검사](../Saved/Tests/Capture/index.json)는 재생 시작 전 45프레임 동안 렌더를 안정시킵니다. [연유 영상](../Saved/Films/CondensedMilk.mp4)은 30fps 고정 간격으로 분사, 카메라 회전, 다리 들기, 기본 자세 복귀를 담습니다. 녹화와 자동 검증은 창을 띄우지 않는 UE 렌더링을 사용합니다.

[실행 방법](../README.md)에 따라 다시 검증하면 Saved 아래에 새 이미지와 보고서가 생성됩니다. 포즈와 입력은 엔진 내부 이벤트를 사용했습니다. 데스크톱에서 마우스와 키보드를 직접 조작하는 검사나 배포용 패키지 검사는 수행하지 않았습니다.
