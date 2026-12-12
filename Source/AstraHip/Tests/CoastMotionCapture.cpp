#if WITH_DEV_AUTOMATION_TESTS
#include "CoastStage.h"
#include "Volume/CoastFleshComponent.h"
#include "Camera/CameraComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "EngineUtils.h"
#include "Misc/AutomationTest.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "ShaderCompiler.h"
#include "UnrealClient.h"

namespace
{
    class FCoastMovie : public IAutomationLatentCommand
    {
        FAutomationTestBase& Test;
        TWeakObjectPtr<ACoastStage> Scene;
        const bool bEars;
        const bool bPreview = FParse::Param(FCommandLine::Get(),TEXT("CoastPreview"));
        const int32 Count;
        const FString Folder;
        int32 Frame=-60;
        float Peak[3]={}, Residual[3]={}, PinError=0.f, Baseline=0.f;
        FString Samples=TEXT("frame,stroke,depth_cm,tall_rad,fold_rad\n");
        double Started=FPlatformTime::Seconds();
    public:
        FCoastMovie(FAutomationTestBase& In,bool bHead):Test(In),bEars(bHead),Count(bHead?150:270),
            Folder(FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir()/(bPreview?TEXT("Preview"):TEXT(""))/(bHead?TEXT("EarFrames"):TEXT("PressFrames"))))
        {}

        virtual bool Update() override
        {
            if (FPlatformTime::Seconds()-Started>400.) { Test.AddError(TEXT("Capture took too long")); return true; }
            UWorld* World=GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
            if (!World || FScreenshotRequest::IsScreenshotRequested()) return false;
            if (!Scene.IsValid())
            {
                for (TActorIterator<ACoastStage> It(World);It;++It) { Scene=*It; break; }
                if (!Scene.IsValid() || !Scene->IsReady()) return false;
                Scene->Action(TEXT("Reset")); Scene->Action(TEXT("Evolve")); Scene->SetMoisture(.18f);
                Scene->Action(TEXT("Home"));
                if (bEars) Scene->Action(TEXT("Portrait"));
                else
                {
                    Scene->Action(TEXT("Rear"));
                    Scene->Orbit(284.f,12.f);
                    Scene->Zoom(2.7f);
                }
            }
            ACoastStage* S=Scene.Get();
            auto* Tissue=S->Tissue.Get();
            if (Frame<0)
            {
                if ((!GShaderCompilingManager || !GShaderCompilingManager->IsCompiling()) &&
                    !S->Rabbit->IsPSOPrecaching() && Tissue->HasGPUConsumer()) ++Frame;
                return false;
            }
            // The screenshot requested by the preceding command was rendered
            // after its simulation tick. Log that state before changing inputs.
            if (Frame>0)
            {
                Samples+=FString::Printf(TEXT("%d,%.4f,%.5f,%.6f,%.6f\n"),Frame-1,Tissue->PressAmount(),Tissue->CompressionCm()-Baseline,S->EarBend(0),S->EarBend(1));
            }
            if (Frame==Count)
            {
                Test.TestTrue(TEXT("Saved simulation samples"),FFileHelper::SaveStringToFile(Samples,*(Folder/TEXT("Motion.csv"))));
                if (!bEars)
                {
                    for (int32 I=0; I<3; ++I)
                    {
                        Test.AddInfo(FString::Printf(TEXT("Press %d peak %.3f cm residual %.3f cm, pin error %.5f"),I,Peak[I],Residual[I],PinError));
                        Test.TestTrue(TEXT("Local deformation"),Peak[I]>1.f && Peak[I]<4.2f);
                        Test.TestTrue(TEXT("Surface recovered"),FMath::Abs(Residual[I])<.35f);
                    }
                    Test.TestTrue(TEXT("Anchors fixed"),PinError<.01f);
                    Test.TestFalse(TEXT("Front does not accept pressure"),S->PressAt(S->GetActorTransform().TransformPosition(FVector(75.,8.,88.)),
                        S->GetActorTransform().TransformVectorNoScale(FVector(-1.,0.,0.))));
                    S->Action(TEXT("Reset"));
                    Test.TestEqual(TEXT("Reset clears contact"),Tissue->PressAmount(),0.f);
                }
                return true;
            }
            const int32 Index=Frame/90, Local=Frame%90;
            if (bEars)
            {
                if (Frame==10) S->Action(TEXT("Shift"));
                if (Frame==46) S->Action(TEXT("Squat"));
                if (Frame==91) S->Action(TEXT("Stand"));
            }
            else
            {
                if (Frame==90) { S->Action(TEXT("Rear")); S->Orbit(-208.f,12.f); }
                if (Frame==180) { S->Action(TEXT("Rear")); S->Orbit(356.f,4.f); S->Zoom(1.5f); }
                if (Local==14)
                {
                    const bool Hit=S->PressSide(Index==1?-1:1);
                    Test.TestTrue(TEXT("Pad landed on simulated surface"),Hit);
                    Baseline=Tissue->CompressionCm();
                }
                if (Local==(Index==2 ? 41 : 54)) S->ReleasePad();
                if (Frame>=110 && Frame<152) S->Orbit(-2.8f,0.f);
                if (Local>=16 && Local<=55) Peak[Index]=FMath::Max(Peak[Index],Tissue->CompressionCm()-Baseline);
                if (Local==89) Residual[Index]=Tissue->CompressionCm()-Baseline;
                PinError=FMath::Max(PinError,Tissue->GetMaxPinErrorCm());
                if (!FMath::IsFinite(Tissue->GetMaxDisplacementCm()) || Tissue->GetMaxDisplacementCm()>15.f)
                {
                    Test.AddError(TEXT("Unstable pressure response")); return true;
                }
            }
            if (!bPreview || Local==8 || Local==21 || Local==34 || Local==56 || Local==67 || Local==84)
            {
                const FString File=FString::Printf(TEXT("Frame_%04d.png"),Frame);
                FScreenshotRequest::RequestScreenshot(Folder/File,false,false);
            }
            ++Frame;
            return false;
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCoastRecordPress, "Capture.Tideline.Pressure",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FCoastRecordPress::RunTest(const FString& Parameters)
{
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<FCoastMovie>(*this,false));
    return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCoastRecordEars, "Capture.Tideline.Ears",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FCoastRecordEars::RunTest(const FString& Parameters)
{
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<FCoastMovie>(*this,true));
    return true;
}
#endif
