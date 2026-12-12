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
#include "Rendering/SkeletalMeshRenderData.h"
#include "ShaderCompiler.h"
#include "UnrealClient.h"
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include "Misc/CommandLine.h"
#include "DynamicRHI.h"

namespace CoastCheck
{
    class FWalkthrough final : public IAutomationLatentCommand
    {
        FAutomationTestBase& Test;
        TWeakObjectPtr<ACoastStage> Stage;
        int32 Phase = 0, TickCount = 0, AtPause = 0;
        float Start = 0, Peak = 0, Low = 1000, AtRest = 0, Moisture = 0, Frozen = 0;
        double PeakTall=0., PeakFlop=0., FrozenEar=0.;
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

        // The FBX importer can remove tiny faces and split render vertices at
        // every UV seam. Test actual runtime indices after joining by position.
        bool SkinContinuity(USkeletalMeshComponent* Leader, USkeletalMeshComponent* Guide)
        {
            TMap<FVector3f,uint32> Points;
            TMap<uint64,FIntPoint> Edges;
            TArray<FVector3f> Normals;
            int32 Shared=0, Sharp=0;
            for (USkeletalMeshComponent* Part : {Leader,Guide})
            {
                const auto& Lod=Part->GetSkeletalMeshAsset()->GetResourceForRendering()->LODRenderData[0];
                const auto& Positions=Lod.StaticVertexBuffers.PositionVertexBuffer;
                const auto& Basis=Lod.StaticVertexBuffers.StaticMeshVertexBuffer;
                if (!Test.TestTrue(TEXT("CPU surface data available"),Positions.GetVertexData() && Basis.GetTangentData())) return false;
                TArray<uint32> Indices;
                Lod.MultiSizeIndexContainer.GetIndexBuffer(Indices);
                TSet<uint32> Boundary;
                const uint32 Previous=Points.Num();
                for (const FSkelMeshRenderSection& Section : Lod.RenderSections)
                {
                    if (Section.MaterialIndex!=Part->GetMaterialIndex(TEXT("Skin"))) continue;
                    const uint32 End=Section.BaseIndex+3*Section.NumTriangles;
                    for (uint32 I=Section.BaseIndex; I<End; I+=3)
                    {
                        uint32 Corner[3];
                        for (uint32 J=0; J<3; ++J)
                        {
                            const uint32 Index=Indices[I+J];
                            const FVector3f P=Positions.VertexPosition(Index);
                            const FVector3f N(Basis.VertexTangentZ(Index));
                            uint32 Id=Points.FindOrAdd(P,Normals.Num());
                            if (Id==uint32(Normals.Num())) Normals.Add(N);
                            else if (P.Z<142.f && !Normals[Id].Equals(N,.001f)) ++Sharp;
                            if (Id<Previous) Boundary.Add(Id);
                            Corner[J]=Id;
                        }
                        for (uint32 J=0; J<3; ++J)
                        {
                            // Eye and mouth rims on the head are intentionally open.
                            if (Positions.VertexPosition(Indices[I+J]).Z>=142.f ||
                                Positions.VertexPosition(Indices[I+(J+1)%3]).Z>=142.f) continue;
                            const uint32 A=Corner[J], B=Corner[(J+1)%3];
                            const uint64 Edge=(uint64(FMath::Min(A,B))<<32)|FMath::Max(A,B);
                            FIntPoint& Uses=Edges.FindOrAdd(Edge,FIntPoint::ZeroValue);
                            ++Uses[A<B ? 0 : 1];
                        }
                    }
                }
                Shared+=Boundary.Num();
            }
            int32 Open=0;
            for (const auto& Pair : Edges) Open+=Pair.Value!=FIntPoint(1,1);
            Test.AddInfo(FString::Printf(TEXT("Skin: %d matched vertices, %d unpaired edges, %d normal discrepancies"),Shared,Open,Sharp));
            Test.TestEqual(TEXT("Waist and calf seams"),Shared,80);
            Test.TestEqual(TEXT("Every body edge has an opposite edge"),Open,0);
            Test.TestEqual(TEXT("Smooth skin across UV and mesh seams"),Sharp,0);
            return true;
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
                || !Test.TestEqual(TEXT("All actions compiled"),Actions.Num(),24)) return false;
            USkeletalMeshComponent* A = Scene->Figure;
            USkeletalMeshComponent* B = Scene->Guide;
            USkeletalMesh* Mesh = A->GetSkeletalMeshAsset();
            USkeletalMesh* Proxy = B->GetSkeletalMeshAsset();
            if (!Mesh || !Proxy) { Test.AddError(TEXT("Incomplete rig")); return false; }
            Test.TestEqual(TEXT("Beach leader"),Mesh->GetName(),FString(TEXT("SK_Bikini")));
            Test.TestEqual(TEXT("Beach follower"),Proxy->GetName(),FString(TEXT("SK_BikiniGuide")));
            for (USkeletalMesh* Part : {Mesh,Proxy})
            {
                const auto* Data=Part->GetResourceForRendering();
                if (!Test.TestTrue(TEXT("Atlas and moving film UVs"),Data && Data->LODRenderData.Num()
                    && Data->LODRenderData[0].GetNumTexCoords()==2
                    && Data->LODRenderData[0].StaticVertexBuffers.StaticMeshVertexBuffer.GetUseFullPrecisionUVs())) return false;
            }
            if (!SkinContinuity(A,B)) return false;
            Test.TestTrue(TEXT("Independent mesh and shared skeleton"),Mesh!=Proxy && Mesh->GetSkeleton()==Proxy->GetSkeleton());
            auto* Mask=Scene->Rabbit.Get();
            auto* Hood=Mask ? Mask->GetSkeletalMeshAsset():nullptr;
            if (!Test.TestTrue(TEXT("Separate head with shared skeleton"),Hood && Hood!=Mesh && Hood!=Proxy &&
                Hood->GetSkeleton()==Mesh->GetSkeleton() && Mask->LeaderPoseComponent.Get()==A &&
                Mask->GetCollisionEnabled()==ECollisionEnabled::NoCollision && !Hood->GetPhysicsAsset() &&
                !Mask->GetMeshDeformerInstance() && !Mask->IsVisible())) return false;
            Test.TestTrue(TEXT("Guide has no simulation"),B->LeaderPoseComponent.Get()==A &&
                B->GetCollisionEnabled()==ECollisionEnabled::NoCollision && !B->GetMeshDeformerInstance() && !Proxy->GetPhysicsAsset());
            const auto& Ref=Mesh->GetRefSkeleton();
            const auto& Follower=Proxy->GetRefSkeleton();
            Test.TestEqual(TEXT("All reference bones imported"),Ref.GetNum(),17);
            if (!Test.TestEqual(TEXT("Guide bone count"),Ref.GetNum(),Follower.GetNum())) return false;
            const auto& Bunny=Hood->GetRefSkeleton();
            Test.TestEqual(TEXT("Ear bend targets"),Hood->GetMorphTargets().Num(),16);
            if (!Test.TestEqual(TEXT("Rabbit bone count"),Ref.GetNum(),Bunny.GetNum())) return false;
            for (int32 I=0;I<Ref.GetNum();++I)
            {
                Test.TestTrue(TEXT("Mask rest pose"),Ref.GetBoneName(I)==Bunny.GetBoneName(I)
                    && Ref.GetParentIndex(I)==Bunny.GetParentIndex(I)
                    && Ref.GetRefBonePose()[I].Equals(Bunny.GetRefBonePose()[I],.001f));
                Test.TestTrue(TEXT("Guide rest pose"),Ref.GetBoneName(I)==Follower.GetBoneName(I)
                    && Ref.GetParentIndex(I)==Follower.GetParentIndex(I)
                    && Ref.GetRefBonePose()[I].Equals(Follower.GetRefBonePose()[I],.001f));
            }
            Test.TestTrue(TEXT("One skin instance drives both meshes"),B->GetMaterialIndex(TEXT("Skin"))!=INDEX_NONE &&
                B->GetMaterial(B->GetMaterialIndex(TEXT("Skin")))==A->GetMaterial(A->GetMaterialIndex(TEXT("Skin"))));
            for (const TCHAR* Label : {TEXT("Skin"),TEXT("Swim"),TEXT("Hair"),TEXT("Eyes"),TEXT("Mouth")})
            {
                const int32 Index = B->GetMaterialIndex(Label);
                UMaterialInterface* Mat = Index != INDEX_NONE ? B->GetMaterial(Index) : nullptr;
                Test.TestTrue(FString(TEXT("Follower material "))+Label,Mat && Mat->GetMaterial() &&
                    Mat->GetMaterial()->GetName()==FString(TEXT("M_Bikini"))+Label);
                if (A->GetMaterialIndex(Label)!=INDEX_NONE)
                    Test.TestTrue(FString(TEXT("Shared atlas material "))+Label,Mat==A->GetMaterial(A->GetMaterialIndex(Label)));
            }
            for (const TCHAR* Label : {TEXT("Plush"),TEXT("Blush"),TEXT("Cocoa"),TEXT("Glass"),TEXT("Gleam"),TEXT("Berry"),TEXT("Ribbon")})
                Test.TestTrue(FString(TEXT("Mascot material "))+Label,Mask->GetMaterialIndex(Label)!=INDEX_NONE);
            for (const TCHAR* Label : {TEXT("BikiniSkin"),TEXT("BikiniSwim"),TEXT("BikiniHair"),TEXT("BikiniEyes"),TEXT("BikiniMouth"),TEXT("Horizon"),TEXT("Shore"),TEXT("Spray"),TEXT("WaterJet"),
                 TEXT("Plush"),TEXT("Blush"),TEXT("Cocoa"),TEXT("Glass"),TEXT("Gleam"),TEXT("Berry"),TEXT("Ribbon")})
            {
                const TCHAR* Folder = FString(Label).StartsWith(TEXT("Bikini")) ? TEXT("Bikini") : TEXT("Materials");
                FString Path = FString::Printf(TEXT("/Game/Coast/%s/M_%s.M_%s"),Folder,Label,Label);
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
            // The first full-body view can request additional cloth/skin permutations.
            const bool bFirstFull = Phase==4;
            if (((Phase==0 || bFirstFull) && GShaderCompilingManager && GShaderCompilingManager->IsCompiling())
                || (bFirstFull && (S->Rabbit->IsPSOPrecaching() || S->Guide->IsPSOPrecaching())))
            {
                TickCount=0;
                return false;
            }
            if (FScreenshotRequest::IsScreenshotRequested()) return false;
            if (Phase==59 || Phase==61)
            {
                PeakTall=FMath::Max(PeakTall,S->EarBend(0));
                PeakFlop=FMath::Max(PeakFlop,S->EarBend(1));
            }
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
                if (Age<1.15f || TickCount<45) return false;
                Test.TestTrue(TEXT("Leg lifts on Step"),Bone(TEXT("calf_l")).X>Knee.X+8.);
                Test.TestTrue(TEXT("Separate guide visible"),S->Guide->IsVisible() && S->Guide->WasRecentlyRendered(1.f));
                Test.TestTrue(TEXT("Follower in sync"),S->Guide->GetSocketTransform(TEXT("foot_l")).Equals(S->Figure->GetSocketTransform(TEXT("foot_l")),.001f));
                Shot(TEXT("Stride")); break;
            case 5:
                Press(TEXT("Guide")); Test.TestFalse(TEXT("Guide hides"),S->Guide->IsVisible());
                Test.TestFalse(TEXT("Rabbit follows visibility"),S->Rabbit->IsVisible());
                Press(TEXT("Guide")); Press(TEXT("Squat")); Press(TEXT("Angle")); break;
            case 6:
                if (Age<1.3f || TickCount<24) return false;
                Test.TestTrue(TEXT("Squat lowers pelvis"),Bone(TEXT("pelvis")).Z<Hip.Z-5);
                Test.TestTrue(TEXT("Support ankle planted in squat"),Bone(TEXT("foot_r")).Equals(Ankle,.1));
                Test.TestTrue(TEXT("Head follows spine"),S->Guide->GetSocketTransform(TEXT("head")).Equals(S->Figure->GetSocketTransform(TEXT("head")),.001f));
                Test.TestTrue(TEXT("Rabbit follows head"),S->Rabbit->IsVisible() && S->Rabbit->WasRecentlyRendered(1.f)
                    && S->Rabbit->GetSocketTransform(TEXT("head")).Equals(S->Figure->GetSocketTransform(TEXT("head")),.001f));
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
            case 30: case 33: case 36: case 39: case 42:
            {
                const FName IDs[] = {TEXT("Sand"),TEXT("Mud"),TEXT("Foam"),TEXT("Water"),TEXT("Milk")};
                FName Selected=IDs[(Phase-30)/3];
                Press(TEXT("Rinse")); Press(Selected);
                Test.TestTrue(TEXT("Spray tool selection and rinse"),S->IsSelected(Selected) && S->Spray && S->Spray->Deposits()==0);
                Press(TEXT("Spray"));
                break;
            }
            case 31: case 34: case 37: case 40: case 43:
                if (Age<.61f || TickCount<11) return false;
                Test.TestTrue(TEXT("Airborne and deposited material"),S->Spray->InFlight()>0 && S->Spray->Deposits()>0);
                if (Phase==40) Shot(TEXT("WaterFlight"));
                break;
            case 32: case 35: case 38: case 41: case 44:
            {
                if (Age<1.42f || TickCount<24) return false;
                const TCHAR* Frames[] = {TEXT("Sand"),TEXT("Mud"),TEXT("Foam"),TEXT("Water"),TEXT("Milk")};
                const TCHAR* Label=Frames[(Phase-32)/3];
                Test.TestTrue(TEXT("Finish burst on the model"),S->Spray->InFlight()==0 && S->Spray->Deposits()>=6);
                Test.AddInfo(FString::Printf(TEXT("%s hits %d"), Label,S->Spray->TotalHits()));
                Shot(Label); break;
            }
            case 45:
                Press(TEXT("Pause")); Frozen=S->Spray->Clock(); break;
            case 46:
                if (TickCount<8) return false;
                Test.TestEqual(TEXT("Coating clock frozen"),S->Spray->Clock(),Frozen);
                Press(TEXT("Pause")); Press(TEXT("Step")); break;
            case 47:
                if (Age<1.2f || TickCount<24) return false;
                Test.TestTrue(TEXT("Film survives change of pose"),S->Spray->Deposits()>=6);
                Shot(TEXT("MilkStep")); break;
            case 48:
                Press(TEXT("Reset"));
                Test.TestEqual(TEXT("Reset removes coatings"),S->Spray->Deposits(),0);
                Press(TEXT("Full")); Press(TEXT("Front")); Press(TEXT("Water"));
                break;
            case 49:
                if (TickCount<18) return false;
                S->Spray->SetAim(true,FVector(150.,0.,125.),FVector(-1.,0.,0.));
                break;
            case 50:
                if (Age<.84f || TickCount<15) return false;
                S->Spray->SetAim(false,FVector::ZeroVector,FVector::ZeroVector);
                Test.TestTrue(TEXT("Pointer spray reaches follower's top"),S->Spray->TotalHits()>=4);
                Press(TEXT("Rinse"));
                S->Action(TEXT("Portrait")); break;
            case 51:
                if (TickCount<24) return false;
                Shot(TEXT("RabbitFront")); break;
            case 52:
                Press(TEXT("Angle")); break;
            case 53:
                if (TickCount<24) return false;
                Shot(TEXT("RabbitAngle")); break;
            case 54:
                Press(TEXT("Rear")); break;
            case 55:
                if (TickCount<24) return false;
                Shot(TEXT("RabbitRear")); break;
            case 56:
                S->Action(TEXT("Rabbit"));
                Test.TestFalse(TEXT("Independent mask toggle"),S->Rabbit->IsVisible());
                Press(TEXT("Full")); Press(TEXT("Front")); break;
            case 57:
                if (TickCount<24) return false;
                Shot(TEXT("Unmasked")); break;
            case 58:
                S->Action(TEXT("Rabbit"));
                Test.TestTrue(TEXT("Mask restored"),S->Rabbit->IsVisible());
                Press(TEXT("Home"));
                S->Action(TEXT("Portrait"));
                Test.TestTrue(TEXT("Portrait shortcut shows the face"),S->IsSelected(TEXT("Portrait"))
                    && S->IsSelected(TEXT("Angle")) && S->Rabbit->IsVisible());
                S->Action(TEXT("Portrait"));
                Test.TestTrue(TEXT("Portrait returns to full body"),!S->IsSelected(TEXT("Portrait")) && S->IsSelected(TEXT("Full")));
                S->Action(TEXT("Portrait")); Press(TEXT("Squat"));
                break;
            case 59:
                if (Age<.24f) return false;
                Press(TEXT("Pause"));
                FrozenEar=S->EarBend(1);
                Shot(TEXT("EarBend"));
                break;
            case 60:
                if (Age<.25f) return false;
                Test.TestEqual(TEXT("Ear motion pauses"),S->EarBend(1),FrozenEar);
                Press(TEXT("Pause"));
                break;
            case 61:
                if (Age<2.f) return false;
                Test.AddInfo(FString::Printf(TEXT("Ear peaks %.4f %.4f rad, settled %.4f %.4f"),PeakTall,PeakFlop,S->EarBend(0),S->EarBend(1)));
                Test.TestTrue(TEXT("Independent spring bends"),PeakTall>.025 && PeakFlop>.025 && FMath::Abs(PeakTall-PeakFlop)>.002);
                Test.TestTrue(TEXT("Both bends settle"),S->EarBend(0)<.013 && S->EarBend(1)<.013);
                Press(TEXT("Pulse"));
                break;
            case 62:
                if (Age<.16f) return false;
                Press(TEXT("Reset"));
                Test.TestEqual(TEXT("Reset clears ear motion"),S->EarBend(0)+S->EarBend(1),0.);
                break;
            case 63:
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
            case 64:
                if (TickCount<24) return false;
                Shot(TEXT("DropsUnfocused"),false); break;
            case 65:
                CastChecked<UMaterialInstanceDynamic>(S->Figure->GetMaterial(S->Figure->GetMaterialIndex(TEXT("Skin"))))
                    ->SetScalarParameterValue(TEXT("WaterFocus"),1.f);
                break;
            case 66:
                if (TickCount<24) return false;
                Shot(TEXT("Drops"),false); break;
            case 67:
                S->Sun->SetRelativeRotation(FRotator(OriginalSun.Pitch,-OriginalSun.Yaw,OriginalSun.Roll));
                break;
            case 68:
                if (TickCount<24) return false;
                Shot(TEXT("DropsReverse"),false); break;
            case 69:
                S->Sun->SetRelativeRotation(OriginalSun);
                S->Lens->SetFieldOfView(OriginalFOV);
                Press(TEXT("Pause")); Press(TEXT("Home")); break;
            case 70:
                Press(TEXT("Reset")); Press(TEXT("Angle")); Press(TEXT("Juice"));
                Test.TestTrue(TEXT("Fruit juice is independent of plain water"),S->IsSelected(TEXT("Juice")) && !S->IsSelected(TEXT("Water")));
                Press(TEXT("Spray")); break;
            case 71:
                if (Age<.61f || TickCount<11) return false;
                Test.TestTrue(TEXT("Juice stream and film"),S->Spray->InFlight()>0 && S->Spray->Deposits()>0);
                Shot(TEXT("JuiceFlight")); break;
            case 72:
                if (Age<1.42f || TickCount<24) return false;
                Press(TEXT("Water"));
                Test.TestTrue(TEXT("Changing material keeps the juice film"),S->IsSelected(TEXT("Water")) &&
                    S->Spray->Deposits()>=6 && S->Spray->InFlight()==0);
                Shot(TEXT("JuiceFilm")); break;
            case 73:
                Press(TEXT("Rinse"));
                Test.TestEqual(TEXT("Clear removes juice"),S->Spray->Deposits(),0); break;
            case 74:
                Press(TEXT("Reset")); Press(TEXT("Full")); Press(TEXT("Front"));
                if (S->IsSelected(TEXT("Rabbit"))) S->Action(TEXT("Rabbit"));
                break;
            case 75:
                if (TickCount<24) return false;
                Shot(TEXT("AtlasFront"),false); break;
            case 76:
                Press(TEXT("Angle")); Press(TEXT("Step")); break;
            case 77:
                if (Age<1.f || TickCount<24) return false;
                Shot(TEXT("AtlasStep"),false); break;
            case 78:
                Press(TEXT("Stand")); S->Action(TEXT("Portrait")); break;
            case 79:
                if (Age<1.f || TickCount<24) return false;
                Shot(TEXT("AtlasFace"),false); break;
            default: return true;
            }
            Start=Now;
            TickCount=0;
            ++Phase;
            return false;
        }
    };

    // One engine frame per PNG, with a fixed simulation timestep supplied by Record.ps1.
    class FRecordMilk final : public IAutomationLatentCommand
    {
        FAutomationTestBase& Test;
        TWeakObjectPtr<ACoastStage> Stage;
        int32 Frame=-45;
    public:
        explicit FRecordMilk(FAutomationTestBase& In):Test(In) {}
        virtual bool Update() override
        {
            UWorld* World = GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
            if (!World || FScreenshotRequest::IsScreenshotRequested()) return false;
            if (!Stage.IsValid())
            {
                for (TActorIterator<ACoastStage> It(World);It;++It) { Stage=*It; break; }
                if (!Stage.IsValid() || !Stage->IsReady() || !Stage->Spray) return false;
                Stage->Action(TEXT("Reset")); Stage->Action(TEXT("Angle")); Stage->Action(TEXT("Detail"));
                Stage->Action(TEXT("Milk")); Stage->Action(TEXT("Evolve")); Stage->SetMoisture(.23f);
                Stage->Panel->Refresh();
            }
            if (Frame<0)
            {
                if (!GShaderCompilingManager || !GShaderCompilingManager->IsCompiling()) ++Frame;
                return false;
            }
            if (Frame==270)
            {
                Test.TestTrue(TEXT("Recorded real surface contacts"),Stage->Spray->TotalHits()>=15);
                Test.AddInfo(FString::Printf(TEXT("Milk capture: %d frames, %d hits, %.3f s"),Frame,Stage->Spray->TotalHits(),Stage->Spray->Clock()));
                return true;
            }
            if (Frame==24) Stage->Action(TEXT("Spray"));
            if (Frame>=84 && Frame<146) Stage->Orbit(1.38f,.19f);
            if (Frame==155) Stage->Action(TEXT("Step"));
            if (Frame==213) Stage->Action(TEXT("Stand"));
            FString File = FString::Printf(TEXT("Milk_%04d.png"),Frame++);
            FScreenshotRequest::RequestScreenshot(FPaths::ConvertRelativePathToFull(
                FPaths::ProjectSavedDir()/TEXT("MilkFrames")/File),true,false);
            return false;
        }
    };
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FRecordCoastStudy,"Capture.Tideline.CondensedMilk",
    EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)
bool FRecordCoastStudy::RunTest(const FString& Parameters)
{
    FAutomationTestFramework::Get().EnqueueLatentCommand(MakeShared<CoastCheck::FRecordMilk>(*this));
    return true;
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
