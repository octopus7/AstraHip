#if WITH_DEV_AUTOMATION_TESTS
#include "CoastStage.h"
#include "Surface/CoastSpray.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "EngineUtils.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "ShaderCompiler.h"
#include "UnrealClient.h"

namespace
{
    class FSprayMovie final : public IAutomationLatentCommand
    {
        FAutomationTestBase& Test;
        TWeakObjectPtr<ACoastStage> Stage;
        const bool bPreview=FParse::Param(FCommandLine::Get(),TEXT("CoastPreview"));
        const bool bSequence;
        const FString Folder;
        const FName Order[4]={TEXT("Mud"),TEXT("Milk"),TEXT("Juice"),TEXT("Water")};
        int32 Frame=-96, FirstHits=0;
        double Started=FPlatformTime::Seconds();

        void AimAt(double Side,double Height)
        {
            const auto Q=Stage->Lens->GetComponentQuat();
            const FVector Hip=Stage->Figure->GetSocketLocation(TEXT("pelvis"));
            const FVector P=Hip+Q.GetRightVector()*Side+Q.GetUpVector()*Height;
            const FVector O=Stage->Lens->GetComponentLocation();
            Stage->Spray->SetAim(true,O,(P-O).GetSafeNormal());
        }

        void FourPours()
        {
            auto* Spray=Stage->Spray.Get();
            const int32 Phase=Frame/90, Local=Frame%90;
            if (Local==0)
            {
                Stage->Action(Order[Phase]);
                Test.TestTrue(TEXT("Selected the next medium"),Spray->IsSelected(Order[Phase]));
            }
            const float Push=FMath::SmoothStep(27.f,289.f,float(Frame));
            Stage->Lens->ClearAdditiveOffset();
            Stage->Lens->AddAdditiveOffset(FTransform(FVector(0.,-15.+3.*Push,2.-2.75*Push)), -5.3f*Push);
            // Small camera moves between pours, with a single continuous clock.
            const float Pan=FMath::SmoothStep(59.f,89.f,float(Local))-FMath::SmoothStep(59.f,89.f,float(Local-1));
            if (Pan>0.f) Stage->Orbit((Phase<2 ? 41.f : -33.f)*Pan,(Phase==0 ? 14.f : -4.f)*Pan);
            if (Local>=10 && Local<56)
            {
                const double T=FMath::SmoothStep(10.,55.,double(Local));
                const double X0[]={-10.5,1.,-1.,-11.};
                const double X1[]={-4.,-6.,6.,5.};
                const double Z[]={-2.,-4.5,-3.,-6.};
                AimAt(FMath::Lerp(X0[Phase],X1[Phase],T),Z[Phase]+1.8*FMath::Sin(T*PI*1.6+Phase));
            }
            else Spray->SetAim(false,FVector::ZeroVector,FVector::ZeroVector);
            if (Local==34)
                Test.TestTrue(TEXT("Material is in flight and landing"),Spray->InFlight()>0 && Spray->Deposits(Order[Phase])>0);
            if (Local==84)
            {
                const int32 Hits=Spray->TotalHits()-FirstHits;
                FirstHits=Spray->TotalHits();
                Test.AddInfo(FString::Printf(TEXT("Pour %d %s: %d contacts, %d retained"),Phase+1,*Order[Phase].ToString(),Hits,Spray->Deposits()));
                Test.TestTrue(TEXT("Pour landed and stopped"),Hits>=16 && Spray->InFlight()==0);
                for (int32 I=0;I<=Phase;++I)
                    Test.TestTrue(TEXT("No reset or premature film eviction"),Spray->Deposits(Order[I])>=12);
            }
        }

    public:
        FSprayMovie(FAutomationTestBase& In,bool Sequence):Test(In),bSequence(Sequence),
            Folder(FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()/(bPreview?TEXT("Preview"):TEXT(""))/(Sequence?TEXT("PourFrames"):TEXT("JuiceFrames"))))
        {}
        virtual bool Update() override
        {
            if (FPlatformTime::Seconds()-Started>600.) { Test.AddError(TEXT("Spray capture timeout")); return true; }
            UWorld* World=GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
            if (!World || FScreenshotRequest::IsScreenshotRequested()) return false;
            if (!Stage.IsValid())
            {
                for (TActorIterator<ACoastStage> It(World);It;++It) { Stage=*It; break; }
                if (!Stage.IsValid() || !Stage->IsReady() || !Stage->Spray) return false;
                Stage->Action(TEXT("Reset")); Stage->Action(TEXT("Home")); Stage->Action(TEXT("Angle"));
                Stage->Action(TEXT("Juice")); Stage->Action(TEXT("Evolve")); Stage->SetMoisture(.12f);
                Stage->Orbit(-111.f,14.f); Stage->Zoom(1.9f);
                Test.TestTrue(TEXT("Yellow fruit juice selected"),Stage->IsSelected(TEXT("Juice")));
            }
            auto* Spray=Stage->Spray.Get();
            auto* Lens=Stage->Lens.Get();
            if (bSequence && Frame==360)
            {
                Test.TestTrue(TEXT("Four pours share a single timeline"),FMath::IsNearlyEqual(Spray->Clock(),13.f,.15f));
                Lens->ClearAdditiveOffset();
                return true;
            }
            if (!bSequence && Frame==270)
            {
                Test.TestTrue(TEXT("Both sweeps landed"),FirstHits>=30 && Spray->TotalHits()-FirstHits>=30);
                Test.TestTrue(TEXT("Stream stopped and tracks remain"),Spray->InFlight()==0 && Spray->Deposits()>0);
                Test.AddInfo(FString::Printf(TEXT("Juice capture: %d frames, %d + %d surface contacts"),
                    Frame,FirstHits,Spray->TotalHits()-FirstHits));
                Lens->ClearAdditiveOffset();
                return true;
            }
            // Leave space on the left for the stream. Move only the render
            // lens so the pointer ray and ballistic nozzle remain independent.
            auto Ease=[](float T){ return FMath::SmoothStep(0.f,1.f,T); };
            const float Push=Ease((Frame-68.f)/64.f), Drift=Ease((Frame-189.f)/80.f);
            const float Arc=Ease((Frame-73.f)/58.f)-Ease((Frame-74.f)/58.f);
            if (!bSequence || Frame<0)
            {
                if (Arc>0.f) Stage->Orbit(102.f*Arc,18.f*Arc);
                if (Frame>=189) Stage->Orbit(-86.f*(Drift-Ease((Frame-190.f)/80.f)),0.f);
                Lens->ClearAdditiveOffset();
                Lens->AddAdditiveOffset(FTransform(FVector(0.,-15.+2.*Push+3.*Drift,2.-4.*Drift)), -6.8f*Push-1.2f*Drift);
            }
            if (Frame<0)
            {
                if ((GShaderCompilingManager && GShaderCompilingManager->IsCompiling()) ||
                    Stage->Figure->IsPSOPrecaching()) return false;
                // Warm up actual translucent mesh sections and clear all
                // contact data (including the random stream) before filming.
                if (Frame==-96) Spray->Burst();
                if (Frame==-66 && bSequence) { Stage->Action(TEXT("Mud")); Spray->Burst(); }
                if (Frame==-30) Spray->Clear();
                ++Frame;
                return false;
            }
            if (bSequence) FourPours();
            else JuicePours();
            const int32 Sample=Frame%90;
            if (!bPreview || Sample==8 || Sample==21 || Sample==34 || Sample==56 || Sample==67 || Sample==84)
                FScreenshotRequest::RequestScreenshot(Folder/FString::Printf(TEXT("%s_%04d.png"),bSequence?TEXT("Pour"):TEXT("Juice"),Frame),false,false);
            ++Frame;
            return false;
        }
    private:
        void JuicePours()
        {
            auto* Spray=Stage->Spray.Get();
            if (Frame==110) FirstHits=Spray->TotalHits();
            const bool Second=Frame>=130;
            const int32 Local=Frame-(Second ? 130 : 12);
            const bool Active=Local>=0 && Local<(Second ? 51 : 54);
            if (Active)
            {
                const float T=FMath::SmoothStep(0.f,Second ? 50.f:53.f,float(Local));
                const double Side=Second ? FMath::Lerp(-2.,-11.,double(T)) : FMath::Lerp(-10.,1.,double(T));
                const double Height=(Second?-6.:-3.)+2.*FMath::Sin(T*PI*1.65);
                AimAt(Side,Height);
            }
            else Spray->SetAim(false,FVector::ZeroVector,FVector::ZeroVector);
            if (Frame==42 || Frame==157)
                Test.TestTrue(TEXT("Splash and trailing film visible together"),Spray->InFlight()>0 && Spray->Deposits()>0);
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRecordJuice, "Capture.Tideline.YellowFruitJuice",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRecordJuice::RunTest(const FString& Parameters)
{
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<FSprayMovie>(*this,false));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRecordFourPours, "Capture.Tideline.FourPours",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRecordFourPours::RunTest(const FString& Parameters)
{
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<FSprayMovie>(*this,true));
    return true;
}
#endif
