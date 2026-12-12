#include "Surface/CoastSpray.h"
#include "CoastStage.h"
#include "Camera/CameraComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/Texture2D.h"
#include "LocalVertexFactory.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "PSOPrecache.h"
#include "ProceduralMeshComponent.h"
#include "Rendering/SkeletalMeshRenderData.h"
#include "Rendering/SkinWeightVertexBuffer.h"
#include "RHI.h"

namespace
{
    // Four successive pours can be present at once. Retain the original
    // single-material footprint budget without evicting other materials.
    constexpr int32 PerMedium = 56;
    constexpr int32 Capacity = 160;
    enum ESprayKind : int32 { Sand, Mud, Foam, ClearWater, Milk, Juice };
    const FName MediumNames[] = {TEXT("Sand"),TEXT("Mud"),TEXT("Foam"),TEXT("Water"),TEXT("Milk"),TEXT("Juice")};
    struct FTransport
    {
        float Interval, Radius, Spread, Duration, Life, Distance, Viscosity;
    };
    constexpr FTransport WaterFlow{.034f, 1.41f, 2.8f, .22f, 5.6f, 18.f, 1.14f};
    constexpr FTransport Media[] = {
        {.051f, 1.40f, 3.6f, .29f, 17.f, 1.25f, .46f},
        {.061f, 1.83f, 3.2f, .27f, 26.f, 4.6f, 4.5f},
        {.065f, 2.18f, 2.9f, .34f, 13.f, 3.8f, 5.0f},
        WaterFlow,
        {.046f, 1.08f, .42f, .265f, 28.f, 12.6f, 5.7f},
        WaterFlow
    };
    static_assert(UE_ARRAY_COUNT(Media)==UE_ARRAY_COUNT(MediumNames));
    constexpr bool IsClearLiquid(int32 Id) { return Id==ClearWater || Id==Juice; }

    // A small dynamic triangle batch for the airborne stream, granular spray
    // and secondary droplets. The attached layer is rendered on the skin itself.
    struct FFlightGeometry
    {
        TArray<FVector> Points, Normals;
        TArray<FVector2D> UV;
        TArray<int32> Faces;

        // Interpolate the ballistic centerline. Parallel transport the section
        // frame to keep the viscous jet smooth as its direction changes.
        void Stream(const TArray<FVector>& Line,double Radius,int32 Kind)
        {
            if (Line.Num()<2) return;
            const int32 Segments=Line.Num()-1, Sides=12, Steps=Segments*4;
            FVector T=FVector::UpVector,U,V;
            FVector Tangent=Line[1]-Line[0];
            Tangent.GetSafeNormal().FindBestAxisVectors(U,V);
            for (int32 I=0;I<=Steps;++I)
            {
                const int32 S=FMath::Min(I/4,Segments-1);
                const FVector A=Line[S], B=Line[S+1];
                const FVector TA=S>0 ? (B-Line[S-1])*.5 : B-A;
                const FVector TB=S+2<Line.Num() ? (Line[S+2]-A)*.5 : B-A;
                const double F=I*.25-S;
                const FVector P=FMath::CubicInterp(A,TA,B,TB,F);
                T=FMath::CubicInterpDerivative(A,TA,B,TB,F).GetSafeNormal(1.e-6,Tangent.GetSafeNormal());
                U=(U-T*(U|T)).GetSafeNormal();
                V=T^U;
                const double R=Radius*FMath::Lerp(.81,1.06,double(I)/Steps);
                const int32 Start=Points.Num();
                for (int32 J=0;J<Sides;++J)
                {
                    const double Angle=2.*PI*J/Sides;
                    const FVector N=FMath::Cos(Angle)*U+FMath::Sin(Angle)*V;
                    Points.Add(P+N*R);
                    Normals.Add(N);
                    UV.Emplace(double(Kind),double(I)/Steps);
                    if (I==Steps) continue;
                    int32 L=Start+J, Right=Start+(J+1)%Sides;
                    Faces.Append({L,L+Sides,Right,Right,L+Sides,Right+Sides});
                }
            }
            Bead(Line[0],T,Radius*.81,Radius,Kind);
            Bead(Line.Last(),T,Radius*1.06,Radius,Kind);
        }

        void Bead(FVector Center,FVector Axis,double Width,double Height,int32 Kind)
        {
            const int32 First = Points.Num();
            Axis = Axis.GetSafeNormal(1.e-6,FVector::UpVector);
            FVector U,V;
            Axis.FindBestAxisVectors(U,V);
            if (((U ^ V)|Axis)<0.) V = -V;
            const int32 Sides = Width<.22 ? 5:10;
            const int32 Rings = Width<.22 ? 3:7;
            for (int32 I=0;I<=Rings;++I)
            {
                const double B = PI*(double(I)/Rings-.5)*.997;
                for (int32 J=0;J<Sides;++J)
                {
                    const double A = 2.*PI*J/Sides;
                    FVector Radial = FMath::Cos(A)*U+FMath::Sin(A)*V;
                    Points.Add(Center+Height*FMath::Sin(B)*Axis+Width*FMath::Cos(B)*Radial);
                    Normals.Add((Width*FMath::Sin(B)*Axis+Height*FMath::Cos(B)*Radial).GetSafeNormal());
                    UV.Emplace(double(Kind),double(I)/Rings);
                    if (I==Rings) continue;
                    int32 L = First+I*Sides+J, R = First+I*Sides+(J+1)%Sides;
                    Faces.Append({L,L+Sides,R,R,L+Sides,R+Sides});
                }
            }
        }
    };
}

void UCoastSpray::Initialize(ACoastStage* InStage, UMaterialInstanceDynamic* SharedSkin)
{
    Stage=InStage;
    UMaterialInterface* Air = LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Coast/Materials/M_Spray.M_Spray"));
    UMaterialInterface* Water = LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/Coast/Materials/M_WaterJet.M_WaterJet"));
    if (!Air || !Water || !SharedSkin)
    {
        UE_LOG(LogTemp,Error,TEXT("Missing spray materials. Run Tools/Author.ps1 -SprayOnly."));
        return;
    }
    auto MakeFlight=[this](FName Name,UMaterialInterface* Surface)
    {
        auto* Part=NewObject<UProceduralMeshComponent>(Stage,Name,RF_Transient);
        Part->SetupAttachment(Stage->GetRootComponent());
        Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
        Part->SetCanEverAffectNavigation(false);
        Part->SetCastShadow(false);
        Part->SetMaterial(0,Surface);
        Part->RegisterComponent();
#if UE_WITH_PSO_PRECACHING
        // This procedural mesh has no sections at registration. Request its
        // local vertex factory passes now, before the first short burst.
        if (FApp::CanEverRender() && IsComponentPSOPrecachingEnabled())
        {
            FPSOPrecacheParams Params;
            Part->SetupPrecachePSOParams(Params);
            Surface->PrecachePSOs(&FLocalVertexFactory::StaticType,Params);
        }
#endif
        return Part;
    };
    Flight=MakeFlight(TEXT("AirborneSpray"),Air);
    WaterFlight=MakeFlight(TEXT("AirborneWater"),Water);
    Atlas = UTexture2D::CreateTransient(Capacity,3,PF_A32B32G32R32F);
    Atlas->SRGB=false;
    Atlas->Filter=TF_Nearest;
    Atlas->NeverStream=true;
    Atlas->UpdateResource();
    Coated.Add(SharedSkin);
    for (FName Slot : {FName(TEXT("Swim")),FName(TEXT("Trim"))})
    {
        const int32 Index = Stage->Figure->GetMaterialIndex(Slot);
        if (Index == INDEX_NONE) continue;
        auto* Dye = Stage->Figure->CreateDynamicMaterialInstance(Index);
        if (Dye)
        {
            Stage->Guide->SetMaterialByName(Slot,Dye);
            Coated.Add(Dye);
        }
    }
    for (UMaterialInstanceDynamic* Mat:Coated)
        Mat->SetTextureParameterValue(TEXT("ImpactBuffer"),Atlas);
    SyncLighting();
    Clear();
}

void UCoastSpray::SyncLighting()
{
    // The opaque surface shader runs before deferred lighting. Supply the
    // actual key light for the refracted footprint and air/water reflection.
    const auto* Sun=Stage->Sun.Get();
    const FVector Direction=-Sun->GetForwardVector();
    const FLinearColor Energy=Sun->GetLightColor()*(Sun->IsVisible() ? Sun->Intensity : 0.f);
    if (Direction.Equals(LightDirection) && Energy.Equals(LightEnergy)) return;
    LightDirection=Direction;
    LightEnergy=Energy;
    for (UMaterialInstanceDynamic* Mat:Coated)
    {
        Mat->SetVectorParameterValue(TEXT("WaterSunDirection"),FLinearColor(Direction.X,Direction.Y,Direction.Z));
        Mat->SetVectorParameterValue(TEXT("WaterSunEnergy"),Energy);
    }
}

void UCoastSpray::Select(FName Name)
{
    for (int32 I=0;I<UE_ARRAY_COUNT(Media);++I)
        if (Name==MediumNames[I]) Kind=I;
}

bool UCoastSpray::IsSelected(FName Name) const
{
    return MediumNames[Kind]==Name;
}

int32 UCoastSpray::Deposits(FName Medium) const
{
    int32 Count=0;
    for (const FMark& M:Marks) Count+=MediumNames[M.Kind]==Medium;
    return Count;
}

void UCoastSpray::Burst()
{
    Remaining=.95f;
    Next=0.f;
}

void UCoastSpray::SetAim(bool Held,const FVector& Origin,const FVector& Direction)
{
    if (Held && !bHeld) Next=0.f;
    bHeld=Held;
    if (bHeld)
    {
        AimOrigin=Stage->GetActorTransform().InverseTransformPosition(Origin);
        AimDirection=Stage->GetActorTransform().InverseTransformVectorNoScale(Direction).GetSafeNormal();
    }
}

void UCoastSpray::Clear()
{
    Marks.Reset();
    Jets.Reset();
    Particles.Reset();
    Seconds=Remaining=Next=0.f;
    Hits=0;
    bHeld=false;
    Random.Reset();
    if (Flight) Flight->ClearAllMeshSections();
    if (WaterFlight) WaterFlight->ClearAllMeshSections();
    for (UMaterialInstanceDynamic* Mat:Coated) Mat->SetScalarParameterValue(TEXT("ImpactCount"),0.f);
}

bool UCoastSpray::PickBody(const FVector& Origin,const FVector& Direction,FVector& OutRest)
{
    FJet Pick{};
    if (!Cast(Origin,Direction.GetSafeNormal(),Pick,true)) return false;
    OutRest=Pick.Rest;
    return true;
}

bool UCoastSpray::Cast(FVector Origin,FVector Ray,FJet& Jet,bool bBodyOnly)
{
    double Best=1400.;
    bool Found=false;
    // Read the current CPU-skinned surface only on emission. Use the shared bone
    // pose, never run a second animation, Chaos simulation or GPU readback.
    TArray<FMatrix44f> Matrices;
    Stage->Figure->GetCurrentRefToLocalMatrices(Matrices,0);
    if (!Matrices.Num()) return false;
    for (int32 K=0;K<(bBodyOnly?1:2);++K)
    {
        USkeletalMeshComponent* Mesh = K ? Stage->Guide.Get():Stage->Figure.Get();
        if (!Mesh->IsVisible()) continue;
        auto* Render = Mesh->GetSkeletalMeshAsset()->GetResourceForRendering();
        if (!Render || Render->LODRenderData.IsEmpty()) continue;
        const auto& LOD = Render->LODRenderData[0];
        const auto& Rest = LOD.StaticVertexBuffers.PositionVertexBuffer;
        if (!Rest.GetAllowCPUAccess() || !Rest.GetVertexData()) continue;
        auto& C = Cache[K];
        if (C.Indices.IsEmpty()) LOD.MultiSizeIndexContainer.GetIndexBuffer(C.Indices);
        if (C.Pose.Num()!=Matrices.Num() ||
            FMemory::Memcmp(C.Pose.GetData(),Matrices.GetData(),Matrices.Num()*sizeof(FMatrix44f)))
        {
            C.Pose=Matrices;
            USkinnedMeshComponent::ComputeSkinnedPositions(Mesh,C.Vertices,C.Pose,LOD,*LOD.GetSkinWeightVertexBuffer());
        }
        for (const FSkelMeshRenderSection& Section:LOD.RenderSections)
        {
            auto* Mat = Mesh->GetMaterial(Section.MaterialIndex);
            if (!Coated.ContainsByPredicate([Mat](const auto& M){return M.Get()==Mat;})) continue;
            const uint32 End=Section.BaseIndex+Section.NumTriangles*3;
            if (End>uint32(C.Indices.Num())) continue;
            for (uint32 J=Section.BaseIndex;J<End;J+=3)
            {
                const uint32 A=C.Indices[J],B=C.Indices[J+1],D=C.Indices[J+2];
                FVector P(C.Vertices[A]), Q(C.Vertices[B]), R(C.Vertices[D]);
                // Most triangles fall above or below the pick ray.
                double Z = Origin.Z+((P-Origin)|Ray)*Ray.Z;
                if (FMath::Abs(Z-P.Z)>4. && FMath::Abs(Z-Q.Z)>4. && FMath::Abs(Z-R.Z)>4.) continue;
                const FVector E=Q-P, F=R-P, H=Ray^F;
                const double Det=E|H;
                if (FMath::Abs(Det)<1.e-9) continue;
                const FVector S=Origin-P;
                const double U=(S|H)/Det;
                if (U<0. || U>1.) continue;
                const FVector T=S^E;
                const double V=(Ray|T)/Det;
                if (V<0. || U+V>1.) continue;
                const double Distance=(F|T)/Det;
                if (Distance<0. || Distance>=Best) continue;
                Best=Distance;
                Found=true;
                Jet.Target=Origin+Distance*Ray;
                const FVector RA(Rest.VertexPosition(A)),RB(Rest.VertexPosition(B)),RD(Rest.VertexPosition(D));
                Jet.Rest=RA+(RB-RA)*U+(RD-RA)*V;
                const FVector N=(E^F).GetSafeNormal();
                Jet.SurfaceNormal=(N|Ray)>0. ? -N:N;
                const FVector Tangent=E.GetSafeNormal(), RefT=(RB-RA).GetSafeNormal();
                const FVector RefN=((RB-RA)^(RD-RA)).GetSafeNormal();
                Jet.Fall=-(Tangent.Z*RefT+(N^Tangent).Z*(RefN^RefT));
            }
        }
    }
    return Found;
}

void UCoastSpray::Emit()
{
    const auto& M=Media[Kind];
    auto* Camera=Stage->Lens.Get();
    const FVector Right=Camera->GetRelativeRotation().RotateVector(FVector::RightVector);
    const FVector Up=Camera->GetRelativeRotation().RotateVector(FVector::UpVector);
    FVector Origin=Camera->GetRelativeLocation();
    const FVector Hip=Stage->Figure->GetSocketTransform(TEXT("pelvis"),RTS_Component).GetLocation();
    const float Sweep=FMath::Clamp(1.f-Remaining/.95f,0.f,1.f);
    // A button sweeps the visible side from left to right. The pointer takes
    // precedence so a held spray can be moved independently of this preset.
    FVector Target=Hip+Right*FMath::Lerp(-11.2f,-2.1f,Sweep)+Up*(-4.7f+2.2f*FMath::Sin(5.6f*Sweep));
    if (bHeld)
    {
        Origin=AimOrigin;
        Target=Origin+AimDirection*((Hip-Origin)|AimDirection);
    }
    // A continuous liquid column moves with the nozzle. The individual
    // impacts still shed independent droplets across the surface.
    const float Spread=bHeld && IsClearLiquid(Kind) ? M.Spread*.48f : M.Spread;
    Target+=Spread*(Right*Random.FRandRange(-1.f,1.f)+Up*Random.FRandRange(-1.f,1.f));
    const FVector Ray=(Target-Origin).GetSafeNormal();
    FJet J{};
    J.Kind=Kind;
    J.Seed=Random.FRand();
    J.Radius=M.Radius*Random.FRandRange(.71f,1.23f);
    J.Duration=M.Duration*(1.f+.044f*J.Seed);
    J.bHit=Cast(Origin,Ray,J);
    if (!J.bHit) J.Target=Target+Ray*48.;
    // Keep the nozzle on the camera side of the silhouette when sweeping
    // across a curved surface. A grazing arc would enter the mesh too soon.
    if (bHeld)
        J.Source=Hip-Right*28.+Up*7.-Camera->GetRelativeRotation().Vector()*72.;
    else
        J.Source=Hip+Right*(Kind==Juice ? -49. : -30.)+Up*(Kind==Juice ? 10. : 22.)-Ray*32.;
    J.Velocity=(J.Target-J.Source)/J.Duration+FVector(0,0,490.*J.Duration);
    Jets.Add(J);
}

void UCoastSpray::Deposit(const FJet& J)
{
    ++Hits;
    if (Deposits(MediumNames[J.Kind])>=PerMedium)
        Marks.RemoveAt(Marks.IndexOfByPredicate([&J](const FMark& M){return J.Kind==M.Kind;}),1,EAllowShrinking::No);
    else if (Marks.Num()>=Capacity) Marks.RemoveAt(0,1,EAllowShrinking::No);
    Marks.Add({J.Rest,J.Fall,J.Radius,Seconds,J.Seed,J.Kind});
    const int Count = J.Kind==Sand ? 18:IsClearLiquid(J.Kind) ? 9:J.Kind==Milk ? 2:5;
    for (int32 I=0;I<Count;++I)
    {
        const float Speed=Random.FRandRange(12.f, IsClearLiquid(J.Kind) ? 102.f:J.Kind==Sand ? 77.f:39.f);
        FVector Direction=Random.VRand();
        if ((Direction|J.SurfaceNormal)<0) Direction*=-1.;
        FVector Velocity=(Direction+.24*J.SurfaceNormal)*Speed;
        Particles.Add({J.Target+.09*J.SurfaceNormal,Velocity,0.f,.31f+Random.FRand()*.31f,
                       float(Random.FRandRange(.045f,J.Kind==Foam ? .42f:.18f)),J.Kind});
    }
}

void UCoastSpray::Upload()
{
    // Rows contain rest-space contact/radius, tangent/downhill length and
    // material/age/seed/decay. Each update owns its staging memory.
    auto* Data = new FVector4f[Capacity*3]();
    int32 NewerJuice=0;
    for (int32 I=Marks.Num()-1;I>=0;--I)
    {
        const auto& A=Marks[I];
        const auto& M=Media[A.Kind];
        const float Age=Seconds-A.Birth;
        const float Flow=1.f-FMath::Exp(-Age/M.Viscosity);
        Data[I]=FVector4f(FVector3f(A.Rest),A.Radius*(.61f+.39f*(1.f-FMath::Exp(-Age*12.f))));
        const float Mobility=A.Kind==Milk ? .15f+1.15f*FMath::Pow(A.Seed,2.6f) : .59f+.71f*A.Seed;
        Data[I+Capacity]=FVector4f(FVector3f(A.Fall),M.Distance*Flow*Mobility);
        float Fade=1.f-FMath::SmoothStep(.57f,1.f,Age/M.Life);
        if (A.Kind==Juice) Fade*=1.f-FMath::SmoothStep(float(PerMedium-15),float(PerMedium),float(NewerJuice++));
        Data[I+2*Capacity]=FVector4f(float(A.Kind),Age,A.Seed,Fade);
    }
    auto* Region=new FUpdateTextureRegion2D(0,0,0,0,Capacity,3);
    Atlas->UpdateTextureRegions(0,1,Region,Capacity*sizeof(FVector4f),sizeof(FVector4f),
        reinterpret_cast<uint8*>(Data),[](uint8* P,const FUpdateTextureRegion2D* R)
        {
            delete[] reinterpret_cast<FVector4f*>(P);
            delete R;
        });
    for (UMaterialInstanceDynamic* Mat:Coated) Mat->SetScalarParameterValue(TEXT("ImpactCount"),float(Marks.Num()));
}

void UCoastSpray::DrawJets()
{
    // Keep opaque sprays and translucent water separate, even when the
    // selection changes while particles from an earlier burst are in flight.
    FFlightGeometry Opaque,Water;
    const FVector Gravity(0,0,-980.);
    TArray<FVector> Line;
    int32 Last=-1;
    auto Finish=[&]()
    {
        if (Line.IsEmpty()) return;
        FFlightGeometry& G=IsClearLiquid(Last) ? Water:Opaque;
        const double R=Last==Milk ? .409 : .335;
        // Smooth the centreline inside the poured stream. Neither the impact
        // position nor the moving end is filtered.
        if (IsClearLiquid(Last) && Line.Num()>2)
        {
            FVector Prev=Line[0];
            for (int32 I=1;I+1<Line.Num();++I)
            {
                const FVector Original=Line[I];
                Line[I]=.25*(Prev+2.*Original+Line[I+1]);
                Prev=Original;
            }
        }
        if (Line.Num()>1) G.Stream(Line,R,Last);
        else G.Bead(Line[0],FVector::UpVector,R,R*1.36,Last);
        Line.Reset();
    };
    for (const FJet& J:Jets)
    {
        FVector Position=J.Source+J.Velocity*J.Time+.5*Gravity*J.Time*J.Time;
        FVector V=J.Velocity+Gravity*J.Time;
        if (Last!=J.Kind || (!Line.IsEmpty() && FVector::DistSquared(Line.Last(),Position)>23.*23.)) Finish();
        if (J.Kind==Milk || IsClearLiquid(J.Kind))
        {
            if (Line.IsEmpty() && J.bHit && J.Time>J.Duration-Media[J.Kind].Interval-.018f && Hits>0)
                Line.Add(J.Target);
            Line.Add(Position);
        }
        else
        {
            const int32 N=J.Kind==Sand ? 22:J.Kind==Foam ? 12:5;
            FRandomStream Seed(int32(J.Seed*300000.f));
            for (int32 I=0;I<N;++I)
            {
                const float Radius=Seed.FRandRange(.32f,1.f)*(J.Kind==Sand ? .127f:J.Kind==Foam ? .527f:.49f);
                FVector Offset=Seed.VRand()*Seed.FRandRange(.17,1.6)*J.Radius*(J.Kind==Sand ? 1.35:.57);
                Opaque.Bead(Position+Offset,V,Radius,Radius*(J.Kind==Mud ? 2.28:1.),J.Kind);
            }
        }
        Last=J.Kind;
    }
    // The most recent sample has already travelled for a fraction of the
    // emission interval. Keep the continuous part connected to the nozzle.
    if (!Line.IsEmpty() && Last==Kind && (bHeld || Remaining>0.f) &&
        FVector::DistSquared(Line.Last(),Jets.Last().Source)>.05*.05)
        Line.Add(Jets.Last().Source);
    Finish();
    for (const auto& P:Particles)
        (IsClearLiquid(P.Kind) ? Water:Opaque).Bead(P.P,P.V,P.Radius*(1.-.62*P.Age/P.Lifetime),P.Radius*1.42,P.Kind);
    auto Submit=[](UProceduralMeshComponent* Part,const FFlightGeometry& G)
    {
        if (G.Points.Num())
            Part->CreateMeshSection(0,G.Points,G.Faces,G.Normals,G.UV,{}, {},false);
        else if (Part->GetNumSections()) Part->ClearAllMeshSections();
    };
    Submit(Flight,Opaque);
    Submit(WaterFlight,Water);
}

void UCoastSpray::Advance(float Dt)
{
    if (!Flight || !Atlas || !Stage) return;
    Seconds+=Dt;
    if (!bHeld && Remaining<=0.f && Jets.IsEmpty() && Marks.IsEmpty() && Particles.IsEmpty()) return;
    const bool bUpload=!Marks.IsEmpty();
    if (bHeld || Remaining>0.f)
    {
        Remaining=FMath::Max(0.f,Remaining-Dt);
        Next-=Dt;
        while (Next<=0.f)
        {
            Emit();
            Jets.Last().Time= -Next-Dt;
            Next+=Media[Kind].Interval;
        }
    }
    for (int32 I=Jets.Num()-1;I>=0;--I)
    {
        auto& J=Jets[I];
        J.Time+=Dt;
        if (J.Time<J.Duration) continue;
        if (J.bHit) Deposit(J);
        Jets.RemoveAt(I,1,EAllowShrinking::No);
    }
    for (int32 I=Particles.Num()-1;I>=0;--I)
    {
        auto& P=Particles[I];
        P.Age+=Dt;
        P.P+=Dt*P.V;
        P.V.Z-=980.*Dt*(P.Kind==Foam ? .18:1.);
        if (P.Age>P.Lifetime || P.P.Z<0.) Particles.RemoveAtSwap(I,1,EAllowShrinking::No);
    }
    Marks.RemoveAll([this](const FMark& A){return Seconds-A.Birth>=Media[A.Kind].Life;});
    if (bUpload || Marks.Num()) Upload();
    DrawJets();
}
