#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "CoastSpray.generated.h"

class UMaterialInstanceDynamic;
class UProceduralMeshComponent;
class UTexture2D;
class ACoastStage;

// Cosmetic material transport. No collision bodies, impulses or solver writes.
UCLASS()
class UCoastSpray : public UActorComponent
{
    GENERATED_BODY()
public:
    void Initialize(ACoastStage* OwnerStage, UMaterialInstanceDynamic* SharedSkin);
    void SyncLighting();
    void Advance(float Dt);
    void Select(FName Name);
    bool IsSelected(FName Name) const;
    void Burst();
    void SetAim(bool Held, const FVector& Origin, const FVector& Direction);
    bool PickBody(const FVector& Origin, const FVector& Direction, FVector& OutRest);
    void Clear();
    int32 Deposits() const { return Marks.Num(); }
    int32 Deposits(FName Medium) const;
    int32 InFlight() const { return Jets.Num(); }
    float Clock() const { return Seconds; }
    int32 TotalHits() const { return Hits; }

private:
    struct FJet
    {
        FVector Source, Velocity, Target, SurfaceNormal, Rest, Fall;
        float Time, Duration, Radius, Seed;
        int32 Kind;
        bool bHit;
    };
    struct FMark
    {
        FVector Rest, Fall;
        float Radius, Birth, Seed;
        int32 Kind;
    };
    struct FParticle
    {
        FVector P, V;
        float Age, Lifetime, Radius;
        int32 Kind;
    };
    struct FTarget
    {
        TArray<uint32> Indices;
        TArray<FVector3f> Vertices;
        TArray<FMatrix44f> Pose;
    };
    FTarget Cache[2];
    bool Cast(FVector Origin,FVector Ray,FJet& Jet,bool bBodyOnly=false);
    void Emit();
    void Deposit(const FJet& Jet);
    void Upload();
    void DrawJets();
    UPROPERTY(Transient) TObjectPtr<ACoastStage> Stage;
    UPROPERTY(Transient) TObjectPtr<UTexture2D> Atlas;
    UPROPERTY(Transient) TObjectPtr<UProceduralMeshComponent> Flight;
    UPROPERTY(Transient) TObjectPtr<UProceduralMeshComponent> WaterFlight;
    UPROPERTY(Transient) TArray<TObjectPtr<UMaterialInstanceDynamic>> Coated;
    FVector LightDirection = FVector::ZeroVector;
    FLinearColor LightEnergy = FLinearColor::Black;
    TArray<FJet> Jets;
    TArray<FParticle> Particles;
    TArray<FMark> Marks;
    FRandomStream Random{11405};
    FVector AimOrigin, AimDirection;
    float Seconds=0.f, Remaining=0.f, Next=0.f;
    int32 Kind=4, Hits=0;
    bool bHeld=false;
};
