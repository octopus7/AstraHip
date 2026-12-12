#include "CoastStage.h"
#include "Astra/PosePanelGPT63Astra.h"
#include "CoastPose.h"
#include "Surface/CoastSpray.h"
#include "Volume/CoastFleshComponent.h"
#include "Camera/CameraComponent.h"
#include "ChaosFlesh/ChaosDeformableSolverComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Misc/PackageName.h"

namespace
{
    const FName Stances[] = { TEXT("Stand"), TEXT("Shift"), TEXT("Step"), TEXT("Squat") };
    const FName Bearings[] = { TEXT("Side"), TEXT("Front"), TEXT("Rear"), TEXT("Angle") };
    constexpr float Angles[] = { -90.f, 0.f, -180.f, 38.f };

    template<class T>
    T* CoastAsset(const FString& Part)
    {
        const FString AssetName = FPaths::GetCleanFilename(Part);
        return LoadObject<T>(nullptr, *(TEXT("/Game/Coast/") + Part + TEXT(".") + AssetName));
    }
}

ACoastStage::ACoastStage()
{
    PrimaryActorTick.bCanEverTick = true;
    PrimaryActorTick.TickGroup = TG_PrePhysics;
    SetRootComponent(CreateDefaultSubobject<USceneComponent>(TEXT("Stage")));
    Figure = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Figure"));
    Guide = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("PoseGuide"));
    Rabbit = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("RabbitHead"));
    for (auto* Part : {Figure.Get(),Guide.Get(),Rabbit.Get()})
    {
        Part->SetupAttachment(RootComponent);
        Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Part->SetGenerateOverlapEvents(false);
        Part->SetCanEverAffectNavigation(false);
        Part->bComponentUseFixedSkelBounds = true;
        Part->SetBoundsScale(1.28f);
    }
    Figure->VisibilityBasedAnimTickOption = EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
    Guide->bUseBoundsFromLeaderPoseComponent = false;
    Rabbit->bUseBoundsFromLeaderPoseComponent = false;
    Solver = CreateDefaultSubobject<UDeformableSolverComponent>(TEXT("FleshSolver"));
    Solver->SetupAttachment(RootComponent);
    Tissue = CreateDefaultSubobject<UCoastFleshComponent>(TEXT("PosteriorTissue"));
    Tissue->SetupAttachment(Figure);
    Lens = CreateDefaultSubobject<UCameraComponent>(TEXT("StudyCamera"));
    Lens->SetupAttachment(RootComponent);
    Lens->SetAspectRatio(16.f/9.f);
    Lens->SetConstraintAspectRatio(true);
    Lens->bOverrideAspectRatioAxisConstraint = true;
    Lens->SetAspectRatioAxisConstraint(AspectRatio_MaintainYFOV);
    Lens->SetFieldOfView(34.f);
    auto& Post = Lens->PostProcessSettings;
    Post.bOverride_AutoExposureMethod = true;
    Post.AutoExposureMethod = AEM_Manual;
    Post.bOverride_AutoExposureApplyPhysicalCameraExposure = true;
    Post.AutoExposureApplyPhysicalCameraExposure = false;
    Post.bOverride_AutoExposureBias = true;
    Post.AutoExposureBias = 0.f;
    Post.bOverride_BloomIntensity = true;
    Post.BloomIntensity = .13f;
    Post.bOverride_VignetteIntensity = true;
    Post.VignetteIntensity = .24f;
    Post.bOverride_MotionBlurAmount = true;
    Post.MotionBlurAmount = 0.f;

    Dune = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Sandbar"));
    Horizon = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Seascape"));
    for (auto* Surface : {Dune.Get(),Horizon.Get()})
    {
        Surface->SetupAttachment(RootComponent);
        Surface->SetCastShadow(false);
        Surface->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Surface->SetCanEverAffectNavigation(false);
    }
    Dune->SetRelativeScale3D(FVector(65,65,1));
    Horizon->SetRelativeScale3D(FVector(1000));
    Sun = CreateDefaultSubobject<UDirectionalLightComponent>(TEXT("Sun"));
    Sun->SetupAttachment(RootComponent);
    Sun->SetMobility(EComponentMobility::Movable);
    Sun->SetRelativeRotation(FRotator(-38.f,134.f,0));
    Sun->SetIntensity(3.35f);
    Sun->SetLightColor(FLinearColor(1.f,.94f,.865f));
    Sun->SetDynamicShadowDistanceMovableLight(1600.f);
    Sun->SetDynamicShadowCascades(3);
    Sun->SetLightSourceAngle(4.5f);
    Sun->SetShadowBias(.28f);
    Sun->SetSpecularScale(.76f);
    UDirectionalLightComponent* Bounce = CreateDefaultSubobject<UDirectionalLightComponent>(TEXT("SeaBounce"));
    Bounce->SetupAttachment(RootComponent);
    Bounce->SetMobility(EComponentMobility::Movable);
    Bounce->SetRelativeRotation(FRotator(-31.f,-37.f,0.f));
    Bounce->SetCastShadows(false);
    Bounce->SetLightColor(FLinearColor(.76f,.91f,1.f));
    Bounce->SetIntensity(.94f);
    Bounce->SetLightSourceAngle(14.f);
    Bounce->SetSpecularScale(.64f);
    Skylight = CreateDefaultSubobject<USkyLightComponent>(TEXT("OpenSky"));
    Skylight->SetupAttachment(RootComponent);
    Skylight->SetMobility(EComponentMobility::Movable);
    Skylight->SkyDistanceThreshold = 12000;
    Skylight->SetIntensity(.97f);
    Skylight->SetLowerHemisphereColor(FLinearColor(.36f,.29f,.22f));
}

bool ACoastStage::Assemble()
{
    // Use matched cuts. A leader and follower from different bodies leave open rings.
    const bool bAtlas = FPackageName::DoesPackageExist(TEXT("/Game/Coast/Bikini/SK_Bikini"))
        && FPackageName::DoesPackageExist(TEXT("/Game/Coast/Bikini/SK_BikiniGuide"));
    USkeletalMesh* Main = CoastAsset<USkeletalMesh>(bAtlas ? TEXT("Bikini/SK_Bikini") : TEXT("Figure/SK_Figure"));
    USkeletalMesh* Follower = CoastAsset<USkeletalMesh>(bAtlas ? TEXT("Bikini/SK_BikiniGuide") : TEXT("Figure/SK_Guide"));
    USkeletalMesh* Mask = CoastAsset<USkeletalMesh>(TEXT("Figure/SK_Rabbit"));
    if (!Main || !Follower || !Mask || !Main->GetSkeleton() || Main->GetSkeleton()!=Follower->GetSkeleton()
        || Mask->GetSkeleton()!=Main->GetSkeleton())
        return false;
    Figure->SetSkeletalMesh(Main);
    Figure->SetAnimInstanceClass(UCoastPose::StaticClass());
    Guide->SetSkeletalMesh(Follower);
    Rabbit->SetSkeletalMesh(Mask);
    // Both pairs have their own authored materials on the asset. Clear stale level overrides.
    for (USkeletalMeshComponent* Part : {Figure.Get(), Guide.Get()})
    {
        Part->EmptyOverrideMaterials();
        for (const FName Slot : {FName(TEXT("Skin")), FName(TEXT("Swim"))})
            if (Part->GetMaterialIndex(Slot)==INDEX_NONE || !Part->GetMaterial(Part->GetMaterialIndex(Slot))) return false;
    }
    Dune->SetStaticMesh(LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Plane.Plane")));
    Horizon->SetStaticMesh(LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Sphere.Sphere")));
    Dune->SetMaterial(0,CoastAsset<UMaterialInterface>(TEXT("Materials/M_Shore")));
    Horizon->SetMaterial(0,CoastAsset<UMaterialInterface>(TEXT("Materials/M_Horizon")));
    ApplyView();
    return Dune->GetStaticMesh() && Horizon->GetStaticMesh() && Dune->GetMaterial(0) && Horizon->GetMaterial(0);
}

void ACoastStage::BeginPlay()
{
    Super::BeginPlay();
    if ((!Figure->GetSkeletalMeshAsset() || !Guide->GetSkeletalMeshAsset() || !Rabbit->GetSkeletalMeshAsset()) && !Assemble())
    {
        UE_LOG(LogTemp, Error, TEXT("Coast assets missing. Run Tools/Author.ps1."));
        return;
    }
    Figure->AddTickPrerequisiteActor(this);
    Guide->SetLeaderPoseComponent(Figure,true,false);
    Rabbit->SetLeaderPoseComponent(Figure,true,false);
    Skin = Figure->CreateDynamicMaterialInstance(Figure->GetMaterialIndex(TEXT("Skin")));
    // Discard the old single-slot guide override on previously saved stages.
    Guide->EmptyOverrideMaterials();
    if (Skin) Guide->SetMaterialByName(TEXT("Skin"),Skin);
    Panorama = Horizon->CreateDynamicMaterialInstance(0);
    ApplyView();
    ApplySurface();
    RefreshPose();
    Ears.Initialize(*Figure);
    HeadHandle = Figure->RegisterOnBoneTransformsFinalizedDelegate(
        FOnBoneTransformsFinalizedMultiCast::FDelegate::CreateUObject(this,&ACoastStage::HeadUpdated));
    bRunning = Tissue->Initialize(Figure);
    Spray = NewObject<UCoastSpray>(this,TEXT("SurfaceSpray"),RF_Transient);
    Spray->RegisterComponent();
    Spray->Initialize(this,Skin);
    Skylight->RecaptureSky();
    if (APlayerController* PC = GetWorld()->GetFirstPlayerController())
    {
        PC->SetViewTarget(this);
        UClass* PanelClass = LoadClass<UPosePanelGPT63Astra>(nullptr,
            TEXT("/Game/Coast/UI/WBP_PosePanel_GPT63Astra.WBP_PosePanel_GPT63Astra_C"));
        if (PanelClass && PC->IsLocalController())
        {
            Panel = CreateWidget<UPosePanelGPT63Astra>(PC, PanelClass);
            if (Panel)
            {
                Panel->AddToViewport();
                Panel->Connect(this);
            }
        }
    }
}

void ACoastStage::EndPlay(const EEndPlayReason::Type Reason)
{
    if (HeadHandle.IsValid()) Figure->UnregisterOnBoneTransformsFinalizedDelegate(HeadHandle);
    Super::EndPlay(Reason);
}

void ACoastStage::HeadUpdated()
{
    // Pose evaluation can finalize twice in a frame. Consume the timestep once.
    if (bPaused || EarDt<=0.f) return;
    const float Dt = EarDt;
    EarDt = 0.f;
    Ears.Advance(*Figure,*Rabbit,Dt);
    if (bPortrait) ApplyView();
}

void ACoastStage::Tick(float DeltaSeconds)
{
    Super::Tick(DeltaSeconds);
    if (Spray) Spray->SyncLighting();
    if (bPaused) return;
    const float Dt = FMath::Clamp(DeltaSeconds, 0.f, 1.f/15.f);
    Time += Dt;
    EarDt = Dt;
    Tissue->AdvancePress(Dt);
    ApplyMotion(Dt);
    ApplyView();
    ApplySurface();
    if (Spray) Spray->Advance(Dt);
}

bool ACoastStage::PressAt(const FVector& Origin,const FVector& Ray)
{
    FVector Rest;
    return bRunning && !bPaused && Spray &&
        Spray->PickBody(Figure->GetComponentTransform().InverseTransformPosition(Origin),
                        Figure->GetComponentTransform().InverseTransformVectorNoScale(Ray),Rest)
        && Tissue->StartPress(Rest);
}

bool ACoastStage::PressSide(int32 Sign)
{
    const FVector Hip=Figure->GetSocketLocation(TEXT("pelvis"));
    const FVector Ray=Figure->GetComponentTransform().TransformVectorNoScale(Tissue->InwardDirection());
    const FVector Offset=Figure->GetComponentTransform().TransformVectorNoScale(FVector(0.,Sign*9.2,-5.8));
    return PressAt(Hip+Offset-45.*Ray,Ray);
}

void ACoastStage::ReleasePad()
{
    Tissue->ReleasePress();
}

void ACoastStage::ApplyMotion(float Dt)
{
    Phase = FMath::Min(1.f,Phase+Dt/.68f);
    const float Alpha = Phase*Phase*Phase*(10.f+Phase*(-15.f+6.f*Phase));
    const FVector3f Target(Pose==Stances[1] ? 1.f:0.f, Pose==Stances[2] ? 1.f:0.f, Pose==Stances[3] ? 1.f:0.f);
    Blend = FMath::Lerp(FromBlend,Target,Alpha);
    PulseAge = FMath::Min(1.f,PulseAge+Dt);
    if (auto* Anim = Cast<UCoastPose>(Figure->GetAnimInstance()))
    {
        Anim->Blend = Blend;
        // A short downstroke returns to zero with zero velocity. The volume carries the follow-through.
        const float Wave = FMath::Sin(PI * FMath::Min(1.f,PulseAge/.30f));
        Anim->Impulse = -Wave*Wave;
    }
}

void ACoastStage::RefreshPose()
{
    ApplyMotion(0);
    Figure->TickAnimation(0.f,false);
    Figure->RefreshBoneTransforms();
}

float ACoastStage::Coverage() const
{
    return Moisture * (bEvolve ? .68f + .32f * FMath::Sin(.36f*Time+.38f) : 1.f);
}

void ACoastStage::SetMoisture(float Value)
{
    Moisture = FMath::Clamp(Value,0.f,1.f);
    ApplySurface();
}

void ACoastStage::ApplySurface()
{
    if (Skin)
    {
        Skin->SetScalarParameterValue(TEXT("Wetness"),Coverage());
        Skin->SetScalarParameterValue(TEXT("Flow"),Time);
    }
    if (Panorama) Panorama->SetScalarParameterValue(TEXT("Flow"),Time);
}

void ACoastStage::ApplyView()
{
    const float Squat = Blend.Z;
    const bool bWearing = bFull && bGuide && bMask;
    const float Base = bPortrait ? (bWearing ? 201.f:189.f) : bFull ? (bWearing ? 666.f:565.f) : (157.f-1.35f*FMath::Abs(Elevation)-6.f*Squat);
    const float Distance = Base * Magnification;
    // Keep the hip line in view as the frame narrows from thigh study to garment fit.
    const float Close = bFull ? 0.f : FMath::Clamp((1.f-Magnification)/.36f, 0.f, 1.f);
    FVector Centre(-(5.0+2.3*Close)*Squat+(1.5-3.1*Close)*Blend.Y-1.8*Close*Blend.X,
                         4.0*Blend.X+2.8*Blend.Y,
                         bFull ? (bWearing ? 99.f:85.f)-3.f*Squat : 78.f+12.2f*Close-6.f*Squat-1.5f*Blend.X-.65f*Blend.Y);
    if (bPortrait)
        Centre=Figure->GetSocketTransform(TEXT("head"),RTS_Component).GetLocation()+FVector(0.,0.,bMask?21.:10.);
    const FRotator Aim(-Elevation,Azimuth+180.f,0.f);
    const FVector Right = Aim.RotateVector(FVector::RightVector);
    const FVector Camera = Centre - Aim.Vector()*Distance + Right*(Distance*.071);
    Lens->SetRelativeLocationAndRotation(Camera,Aim);
    if (Guide->IsVisible() != (bFull && bGuide))
        Guide->SetVisibility(bFull && bGuide);
    if (Rabbit->IsVisible()!=bWearing) Rabbit->SetVisibility(bWearing);
}

void ACoastStage::Orbit(float Dx, float Dy)
{
    Azimuth = FRotator::NormalizeAxis(Azimuth-Dx*.24f);
    Elevation = FMath::Clamp(Elevation+Dy*.16f,bFull?-5.f:-9.f,bFull?15.f:9.f);
    Direction = NAME_None;
    ApplyView();
    if (Panel) Panel->Refresh();
}

void ACoastStage::Zoom(float Steps)
{
    Magnification = FMath::Clamp(Magnification * FMath::Pow(.91f,Steps), bPortrait ? .56f : bFull ? .955f:.64f, bFull?1.43f:1.035f);
    ApplyView();
}

bool ACoastStage::IsSelected(FName Name) const
{
    if (Name == TEXT("Full")) return bFull;
    if (Name == TEXT("Detail")) return !bFull;
    if (Name == TEXT("Guide")) return bGuide;
    if (Name == TEXT("Rabbit")) return bMask;
    if (Name == TEXT("Portrait")) return bPortrait;
    if (Name == TEXT("Evolve")) return bEvolve;
    if (Name == TEXT("Pause")) return bPaused;
    return Name==Pose || (!Direction.IsNone() && Name==Direction) || (Spray && Spray->IsSelected(Name));
}

void ACoastStage::Action(FName Name)
{
    if (Spray)
    {
        Spray->Select(Name);
        if (Name == TEXT("Spray") && !bPaused) Spray->Burst();
        if (Name == TEXT("Rinse") || Name == TEXT("Reset")) Spray->Clear();
    }
    for (const FName Choice : Stances)
    {
        if (Name == Choice && Name != Pose)
        {
            FromBlend = Blend;
            Phase = 0;
            Pose = Name;
        }
    }
    for (int32 I=0; I<UE_ARRAY_COUNT(Bearings); ++I)
    {
        if (Name == Bearings[I])
        {
            Direction = Name;
            Azimuth = Angles[I];
            Elevation = 0;
        }
    }
    if (Name == TEXT("Detail") || Name == TEXT("Full") || Name == TEXT("Home"))
    {
        bFull = Name == TEXT("Full");
        bPortrait = false;
        Magnification = 1.f;
        Elevation = 0;
        if (Name == TEXT("Home")) { Direction = Bearings[0]; Azimuth = Angles[0]; }
    }
    if (Name == TEXT("Rabbit")) bMask = !bMask;
    if (Name == TEXT("Portrait"))
    {
        // The initial detail shot is a profile. Reveal the face on the first
        // shortcut while respecting angles chosen in full-body mode.
        if (!bFull && Direction == Bearings[0])
        {
            Direction = Bearings[3];
            Azimuth = Angles[3];
        }
        bPortrait = !bPortrait;
        bFull = bGuide = true;
        Magnification = 1.f;
        Elevation = 0.f;
    }
    if (Name == TEXT("Guide"))
    {
        bGuide = !bGuide;
        if (!bGuide && bPortrait) { bPortrait=false; Magnification=1.f; }
    }
    if (Name == TEXT("Evolve")) bEvolve = !bEvolve;
    if (Name == TEXT("Pulse")) PulseAge = 0;
    if (Name == TEXT("Pause"))
    {
        bPaused = !bPaused;
        Solver->SetSimulationTicking(!bPaused);
    }
    if (Name == TEXT("Reset"))
    {
        bPaused = false;
        bEvolve = bGuide = bMask = true;
        Pose = Stances[0];
        Blend = FromBlend = FVector3f::ZeroVector;
        Time = 0;
        Phase = PulseAge = 1;
        Moisture = .68f;
        EarDt = 0.f;
        Ears.Reset(*Rabbit);
        Solver->SetSimulationTicking(true);
        RefreshPose();
        if (bRunning) Tissue->Restart();
    }
    ApplySurface();
    ApplyView();
    if (Panel) Panel->Refresh();
}
