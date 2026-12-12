#if WITH_DEV_AUTOMATION_TESTS
#include "CoastStage.h"
#include "Surface/CoastSpray.h"
#include "Astra/PosePanelGPT63Astra.h"
#include "Volume/CoastFleshComponent.h"
#include "Engine/GameViewportClient.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/Engine.h"
#include "EngineUtils.h"
#include "Blueprint/WidgetTree.h"
#include "Camera/CameraComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/Slider.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "MaterialShared.h"
#include "ShaderCompiler.h"
#include "UnrealClient.h"
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include "DynamicRHI.h"

namespace CoastCheck
{
    class FWalkthrough final : public IAutomationLatentCommand
    {
        FAutomationTestBase& Test;
        TWeakObjectPtr<ACoastStage> Stage;
        int32 Phase = 0, TickCount = 0, AtPause = 0;
        float Start = 0, Peak = 0, Low = 1000, AtRest = 0, Moisture = 0, Frozen = 0;
        double Began = FPlatformTime::Seconds();
        FVector Ankle, Hip, Knee, PausedCamera;
        FRotator OriginalSun;
        float OriginalFOV = 0;
        TMap<FName,UPoseActionButtonGPT63Astra*> Actions;
        USlider* Slider = nullptr;

        void Press(FName Id)
        {
            if (UPoseActionButtonGPT63Astra** Button = Actions.Find(Id))
                (*Button)->OnClicked.Broadcast();
            else Test.AddError(TEXT("Missing saved button ") + Id.ToString());
        }

        void Shot(const TCHAR* File, bool bShowUI=true)
        {
            FScreenshotRequest::RequestScreenshot(FPaths::ConvertRelativePathToFull(
                FPaths::ProjectSavedDir()/TEXT("Frames")/(FString(File)+TEXT(".png"))),bShowUI,false);
        }

        bool Assets(ACoastStage* Scene)
        {
            if (!Test.TestTrue(TEXT("Solver initialized"),Scene->IsReady())
                || !Test.TestNotNull(TEXT("Panel was constructed"),Scene->Panel.Get())) return false;
            Scene->Panel->WidgetTree->ForEachWidget([this](UWidget* W)
            {
                if (auto* Button = Cast<UPoseActionButtonGPT63Astra>(W))
                {
                    Test.TestTrue(TEXT("Control is bound"),Button->OnClicked.IsBound());
                    Actions.Add(Button->Action,Button);
                }
                if (auto* Control = Cast<USlider>(W)) Slider = Control;
            });
            if (!Test.TestNotNull(TEXT("Moisture control"), Slider)
                || !Test.TestEqual(TEXT("All actions compiled"),Actions.Num(),16)) return false;
            USkeletalMeshComponent* A = Scene->Figure;
            USkeletalMeshComponent* B = Scene->Guide;
            USkeletalMesh* Mesh = A->GetSkeletalMeshAsset();
            USkeletalMesh* Proxy = B->GetSkeletalMeshAsset();
            if (!Mesh || !Proxy) { Test.AddError(TEXT("Incomplete rig")); return false; }
            Test.TestTrue(TEXT("Independent mesh and shared skeleton"),Mesh!=Proxy && Mesh->GetSkeleton()==Proxy->GetSkeleton());
            Test.TestTrue(TEXT("Guide has no simulation"),B->LeaderPoseComponent.Get()==A &&
                B->GetCollisionEnabled()==ECollisionEnabled::NoCollision && !B->GetMeshDeformerInstance() && !Proxy->GetPhysicsAsset());
            const auto& Ref=Mesh->GetRefSkeleton();
            const auto& Follower=Proxy->GetRefSkeleton();
            Test.TestEqual(TEXT("All reference bones imported"),Ref.GetNum(),17);
            if (!Test.TestEqual(TEXT("Guide bone count"),Ref.GetNum(),Follower.GetNum())) return false;
            for (int32 I=0;I<Ref.GetNum();++I)
            {
                Test.TestTrue(TEXT("Guide rest pose"),Ref.GetBoneName(I)==Follower.GetBoneName(I)
                    && Ref.GetParentIndex(I)==Follower.GetParentIndex(I)
                    && Ref.GetRefBonePose()[I].Equals(Follower.GetRefBonePose()[I],.001f));
            }
            Test.TestTrue(TEXT("One skin instance drives both meshes"),B->GetMaterialIndex(TEXT("Skin"))!=INDEX_NONE &&
                B->GetMaterial(B->GetMaterialIndex(TEXT("Skin")))==A->GetMaterial(A->GetMaterialIndex(TEXT("Skin"))));
            for (const TCHAR* Label : {TEXT("Skin"),TEXT("Swim"),TEXT("Trim"),TEXT("Hair"),TEXT("Lips"),TEXT("White"),TEXT("Iris"),TEXT("Dark")})
                Test.TestTrue(FString(TEXT("Follower material "))+Label,B->GetMaterialIndex(Label)!=INDEX_NONE);
            for (const TCHAR* Label : {TEXT("Skin"),TEXT("Swim"),TEXT("Trim"),TEXT("Hair"),TEXT("Lips"),TEXT("White"),TEXT("Iris"),TEXT("Dark"),TEXT("Horizon"),TEXT("Shore"),TEXT("Spray"),TEXT("WaterJet")})
            {
                FString Path = FString::Printf(TEXT("/Game/Coast/Materials/M_%s.M_%s"),Label,Label);
                UMaterial* Asset = LoadObject<UMaterial>(nullptr,*Path);
                if (!Test.TestNotNull(Path,Asset)) return false;
                FMaterialResource* Resource = Asset->GetMaterialResource(GMaxRHIShaderPlatform);
                if (!Test.TestNotNull(Path+TEXT(" rendering resource"),Resource)) return false;
                Resource->FinishCompilation();
                for (const FString& Msg : Resource->GetCompileErrors()) Test.AddError(Msg);
                Test.TestNotNull(Path+TEXT(" compiled"),Resource->GetGameThreadShaderMap());
            }
            return true;
        }

    public:
        explicit FWalkthrough(FAutomationTestBase& In) : Test(In) {}
        virtual bool Update() override
        {
            if (FPlatformTime::Seconds()-Began > 360.)
            {
                Test.AddError(FString::Printf(TEXT("Timed out at step %d"),Phase));
                return true;
            }
            auto* Viewport = GEngine ? GEngine->GameViewport.Get() : nullptr;
            if (!Viewport || !Viewport->GetWorld()) return false;
            UWorld* World=Viewport->GetWorld();
            if (!Stage.IsValid())
            {
                int32 Count=0;
                for (TActorIterator<ACoastStage> It(World);It;++It) { Stage=*It; ++Count; }
                if (!Stage.IsValid() || !Stage->HasActorBegunPlay()) return false;
                Test.TestEqual(TEXT("One stage"), Count, 1);
                if (!Assets(Stage.Get())) return true;
            }
            ACoastStage* S=Stage.Get();
            UCoastFleshComponent* Tissue=S->Tissue;
            const float Now=World->GetTimeSeconds();
            const float Age=Now-Start;
            ++TickCount;
            if (Phase==0 && GShaderCompilingManager && GShaderCompilingManager->IsCompiling())
            {
                TickCount=0;
                return false;
            }
            if (FScreenshotRequest::IsScreenshotRequested()) return false;
            if (Phase==9)
            {
                Low=FMath::Min(Low,Tissue->GetMaxDisplacementCm());
                Peak=FMath::Max(Peak,Tissue->GetMaxDisplacementCm());
            }
            const auto Bone=[S](FName Id){return S->Figure->GetSocketLocation(Id);};
            if (!FMath::IsFinite(Tissue->GetMaxDisplacementCm()) || Tissue->GetMaxDisplacementCm()>20.f)
            {
                Test.AddError(TEXT("Diverging or invalid volume output")); return true;
            }
            switch(Phase)
            {
            case 0:
                if (TickCount < 45 || Now<1.f) return false;
                if (!Tissue->HasGPUConsumer() && TickCount<140) return false;
                Test.TestTrue(TEXT("Real volume updates"),Tissue->GetUpdateCount()>10 && Tissue->GetBindingCount()>500);
                Test.TestTrue(TEXT("Skin deformer running"),S->Figure->WasRecentlyRendered(1.f) && S->Figure->GetMeshDeformerInstance() && Tissue->HasGPUConsumer());
                Test.TestTrue(TEXT("Cropped side view"),S->IsSelected(TEXT("Detail")) && !S->Guide->IsVisible());
                Hip=Bone(TEXT("pelvis")); Knee=Bone(TEXT("calf_l")); Ankle=Bone(TEXT("foot_r")); Moisture=S->Coverage();
                Test.AddInfo(FString::Printf(TEXT("Tets %d, surface bindings %d, GPU %d, updates %d, rest %.3f cm, pin error %.4f cm"),
                    Tissue->GetTetCount(),Tissue->GetBindingCount(),Tissue->HasGPUConsumer(),Tissue->GetUpdateCount(),Tissue->GetMaxDisplacementCm(),Tissue->GetMaxPinErrorCm()));
                Shot(TEXT("Side")); break;
            case 1:
                Press(TEXT("Front")); Press(TEXT("Shift")); break;
            case 2:
                if (Age<1.2f || TickCount<23) return false;
                Test.TestTrue(TEXT("Real weight transfer"),FMath::Abs(Bone(TEXT("pelvis")).Y-Hip.Y)>3);
                Test.TestTrue(TEXT("Support stays planted"),Bone(TEXT("foot_r")).Equals(Ankle,.1));
                Test.TestTrue(TEXT("Evolving wetness changes coverage"),FMath::Abs(Moisture-S->Coverage())>.0001f);
                Shot(TEXT("Front")); break;
            case 3:
                Press(TEXT("Full")); Press(TEXT("Step")); Press(TEXT("Side")); break;
            case 4:
                if (Age<1.15f || TickCount<20) return false;
                Test.TestTrue(TEXT("Leg lifts on Step"),Bone(TEXT("calf_l")).X>Knee.X+8.);
                Test.TestTrue(TEXT("Separate guide visible"),S->Guide->IsVisible() && S->Guide->WasRecentlyRendered(1.f));
                Test.TestTrue(TEXT("Follower in sync"),S->Guide->GetSocketTransform(TEXT("foot_l")).Equals(S->Figure->GetSocketTransform(TEXT("foot_l")),.001f));
                Shot(TEXT("Stride")); break;
            case 5:
                Press(TEXT("Guide")); Test.TestFalse(TEXT("Guide hides"),S->Guide->IsVisible());
                Press(TEXT("Guide")); Press(TEXT("Squat")); Press(TEXT("Angle")); break;
            case 6:
                if (Age<1.3f || TickCount<24) return false;
                Test.TestTrue(TEXT("Squat lowers pelvis"),Bone(TEXT("pelvis")).Z<Hip.Z-5);
                Test.TestTrue(TEXT("Support ankle planted in squat"),Bone(TEXT("foot_r")).Equals(Ankle,.1));
                Test.TestTrue(TEXT("Head follows spine"),S->Guide->GetSocketTransform(TEXT("head")).Equals(S->Figure->GetSocketTransform(TEXT("head")),.001f));
                Shot(TEXT("Squat")); break;
            case 7:
                Press(TEXT("Pause")); Frozen=S->Elapsed(); AtPause=Tissue->GetUpdateCount();
                PausedCamera=S->Lens->GetComponentLocation(); S->Orbit(-80.f,42.f); S->Zoom(-1); break;
            case 8:
                if (Age<.4f) return false;
                Test.TestEqual(TEXT("Frozen material time"),S->Elapsed(),Frozen);
                Test.TestEqual(TEXT("Frozen solver"),Tissue->GetUpdateCount(),AtPause);
                Test.TestTrue(TEXT("Camera works during pause"),!S->Lens->GetComponentLocation().Equals(PausedCamera,1.));
                Press(TEXT("Pause")); Press(TEXT("Pulse")); break;
            case 9:
                if (Age<1.6f || TickCount<22) return false;
                AtRest=Tissue->GetMaxDisplacementCm();
                Test.AddInfo(FString::Printf(TEXT("Pulse %.4f to %.4f cm, final %.4f, pin error %.4f"),Low,Peak,AtRest,Tissue->GetMaxPinErrorCm()));
                Test.TestTrue(TEXT("Pulse produces damped physical response"),Peak-Low>.005f && AtRest<Peak-.001f);
                Press(TEXT("Reset"));
                Test.TestEqual(TEXT("Fresh solver"),Tissue->GetUpdateCount(),0);
                Test.TestTrue(TEXT("Reset preserves mode"),S->IsSelected(TEXT("Full")));
                Press(TEXT("Home")); Press(TEXT("Front")); Press(TEXT("Evolve"));
                Slider->OnValueChanged.Broadcast(0.f); break;
            case 10:
                if (Age<1.2f || TickCount<26) return false;
                Test.TestTrue(TEXT("Reset followed by new outputs"),Tissue->GetUpdateCount()>5 && Bone(TEXT("pelvis")).Equals(Hip,.05));
                Test.TestEqual(TEXT("Dry slider"),S->Coverage(),0.f);
                Shot(TEXT("Dry")); break;
            case 11:
                Slider->OnValueChanged.Broadcast(1.f); break;
            case 12:
                if (TickCount<14) return false;
                Test.TestEqual(TEXT("Wet slider"),S->Coverage(),1.f);
                Shot(TEXT("Wet")); break;
            case 13:
                Press(TEXT("Reset")); Press(TEXT("Angle")); break;
            case 14:
                if (Age<1.f || TickCount<25) return false;
                Test.TestTrue(TEXT("Second reset with GPU bindings"),Tissue->HasGPUConsumer() && Tissue->GetUpdateCount()>4);
                Shot(TEXT("Oblique")); break;
            case 15:
                S->Zoom(5); break;
            case 16:
                if (TickCount<20) return false;
                Test.TestTrue(TEXT("Zoom holds pelvis in frame"), FMath::Abs(S->Lens->GetComponentLocation().Z-Hip.Z)<6.f);
                Shot(TEXT("Fit")); break;
            case 17:
                Press(TEXT("Step")); break;
            case 18:
                if (Age<1.1f || TickCount<25) return false;
                Test.TestTrue(TEXT("Animated pin alignment"),Tissue->GetMaxPinErrorCm()<.05f);
                Shot(TEXT("FitStep")); break;
            case 19:
                Press(TEXT("Squat")); break;
            case 20:
                if (Age<1.1f || TickCount<25) return false;
                Shot(TEXT("FitSquat")); break;
            case 21:
                Press(TEXT("Stand")); Press(TEXT("Home")); Press(TEXT("Rear")); break;
            case 22:
                if (Age<1.2f || TickCount<28) return false;
                Shot(TEXT("Rear")); break;
            case 23:
                Press(TEXT("Full")); Press(TEXT("Front")); break;
            case 24:
                if (TickCount<20) return false;
                Shot(TEXT("BodyFront")); break;
            case 25:
                Press(TEXT("Rear")); break;
            case 26:
                if (TickCount<20) return false;
                Shot(TEXT("BodyRear")); break;
            case 27:
                Press(TEXT("Angle")); break;
            case 28:
                if (TickCount<20) return false;
                Shot(TEXT("BodyAngle")); break;
            case 29:
                Press(TEXT("Reset")); Press(TEXT("Detail")); Press(TEXT("Angle")); Press(TEXT("Evolve"));
                Slider->OnValueChanged.Broadcast(.26f);
                break;
            case 30:
                S->Action(TEXT("Rinse")); S->Action(TEXT("Water"));
                Test.TestTrue(TEXT("Spray tool selection and rinse"),S->IsSelected(TEXT("Water")) && S->Spray && S->Spray->Deposits()==0);
                S->Action(TEXT("Spray"));
                break;
            case 31:
                if (Age<.61f || TickCount<11) return false;
                Test.TestTrue(TEXT("Airborne and deposited material"),S->Spray->InFlight()>0 && S->Spray->Deposits()>0);
                Shot(TEXT("WaterFlight"));
                break;
            case 32:
                if (Age<1.42f || TickCount<24) return false;
                Test.TestTrue(TEXT("Finish burst on the model"),S->Spray->InFlight()==0 && S->Spray->Deposits()>=6);
                Shot(TEXT("Water")); break;
            case 33:
            {
                // Freeze a patch of skin so only the caustic contribution changes.
                Press(TEXT("Reset")); Press(TEXT("Detail")); Press(TEXT("Angle")); Press(TEXT("Evolve"));
                Slider->OnValueChanged.Broadcast(.85f);
                Press(TEXT("Pause"));
                OriginalFOV=S->Lens->FieldOfView;
                OriginalSun=S->Sun->GetRelativeRotation();
                S->Lens->SetRelativeLocation(FVector(56.,39.,101.7));
                S->Lens->SetFieldOfView(16.f);
                auto* Mat=Cast<UMaterialInstanceDynamic>(S->Figure->GetMaterial(S->Figure->GetMaterialIndex(TEXT("Skin"))));
                if (!Test.TestNotNull(TEXT("Dynamic skin for optical comparison"),Mat)) return true;
                Mat->SetScalarParameterValue(TEXT("WaterFocus"),0.f);
                break;
            }
            case 34:
                if (TickCount<24) return false;
                Shot(TEXT("DropsUnfocused"),false); break;
            case 35:
                CastChecked<UMaterialInstanceDynamic>(S->Figure->GetMaterial(S->Figure->GetMaterialIndex(TEXT("Skin"))))
                    ->SetScalarParameterValue(TEXT("WaterFocus"),1.f);
                break;
            case 36:
                if (TickCount<24) return false;
                Shot(TEXT("Drops"),false); break;
            case 37:
                S->Sun->SetRelativeRotation(FRotator(OriginalSun.Pitch,-OriginalSun.Yaw,OriginalSun.Roll));
                break;
            case 38:
                if (TickCount<24) return false;
                Shot(TEXT("DropsReverse"),false); break;
            case 39:
                S->Sun->SetRelativeRotation(OriginalSun);
                S->Lens->SetFieldOfView(OriginalFOV);
                Press(TEXT("Pause")); Press(TEXT("Home")); break;
            default: return true;
            }
            Start=Now;
            TickCount=0;
            ++Phase;
            return false;
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCoastRuntimeCheck, "AstraHip.Play.RenderedStudy",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FCoastRuntimeCheck::RunTest(const FString& Parameters)
{
    if (!GDynamicRHI || RHIGetInterfaceType()==ERHIInterfaceType::Null)
    {
        AddError(TEXT("RenderedStudy needs a rendering RHI")); return false;
    }
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<CoastCheck::FWalkthrough>(*this));
    return true;
}
#endif
