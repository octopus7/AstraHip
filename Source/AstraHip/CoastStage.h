#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "Motion/CoastEars.h"
#include "CoastStage.generated.h"

class UCameraComponent;
class UCoastFleshComponent;
class UCoastSpray;
class UDeformableSolverComponent;
class UDirectionalLightComponent;
class USkyLightComponent;
class UPosePanelGPT63Astra;
class UMaterialInstanceDynamic;
class USkeletalMeshComponent;
class UStaticMeshComponent;

UCLASS()
class ASTRAHIP_API ACoastStage : public AActor
{
    GENERATED_BODY()
public:
    ACoastStage();
    UFUNCTION(BlueprintCallable, CallInEditor, Category="Coast")
    bool Assemble();
    virtual void BeginPlay() override;
    virtual void EndPlay(const EEndPlayReason::Type Reason) override;
    virtual void Tick(float DeltaSeconds) override;

    void Action(FName Name);
    void SetMoisture(float Value);
    float GetMoisture() const { return Moisture; }
    bool IsSelected(FName Name) const;
    void Orbit(float Dx, float Dy);
    void Zoom(float Steps);
    float Coverage() const;
    bool PressAt(const FVector& Origin, const FVector& Ray);
    bool PressSide(int32 Sign);
    void ReleasePad();
    float Elapsed() const { return Time; }
    bool IsReady() const { return bRunning; }
    double EarBend(int32 Index) const { return Ears.Deflection(Index); }

    UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<USkeletalMeshComponent> Figure;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<USkeletalMeshComponent> Guide;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<USkeletalMeshComponent> Rabbit;
    UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<UCameraComponent> Lens;
    UPROPERTY(VisibleAnywhere) TObjectPtr<UDeformableSolverComponent> Solver;
    UPROPERTY(VisibleAnywhere) TObjectPtr<UCoastFleshComponent> Tissue;
    UPROPERTY(Transient) TObjectPtr<UCoastSpray> Spray;
    UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Dune;
    UPROPERTY(VisibleAnywhere) TObjectPtr<UStaticMeshComponent> Horizon;
    UPROPERTY(VisibleAnywhere) TObjectPtr<UDirectionalLightComponent> Sun;
    UPROPERTY(VisibleAnywhere) TObjectPtr<USkyLightComponent> Skylight;
    UPROPERTY(Transient) TObjectPtr<UPosePanelGPT63Astra> Panel;

private:
    void ApplyMotion(float DeltaSeconds);
    void ApplyView();
    void ApplySurface();
    void RefreshPose();
    void HeadUpdated();
    FCoastEars Ears;
    FDelegateHandle HeadHandle;
    float EarDt = 0.f;
    UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> Skin;
    UPROPERTY(Transient) TObjectPtr<UMaterialInstanceDynamic> Panorama;
    FName Pose = TEXT("Stand");
    FName Direction = TEXT("Side");
    FVector3f Blend = FVector3f::ZeroVector;
    FVector3f FromBlend = FVector3f::ZeroVector;
    float Phase = 1.f;
    float Time = 0.f;
    float PulseAge = 1.f;
    float Moisture = .68f;
    float Azimuth = -90.f;
    float Elevation = 0.f;
    float Magnification = 1.f;
    bool bFull = false;
    bool bGuide = true;
    bool bMask = true;
    bool bPortrait = false;
    bool bEvolve = true;
    bool bPaused = false;
    bool bRunning = false;
};
