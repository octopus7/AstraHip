#pragma once

#include "CoreMinimal.h"
#include "ChaosFlesh/FleshComponent.h"
#include "CoastFleshComponent.generated.h"

class USkeletalMeshComponent;
class UStaticMeshComponent;
struct FCoastPressureRule;

/** Drives two independent posterior volumes using the owner's dedicated Flesh solver. */
UCLASS()
class ASTRAHIP_API UCoastFleshComponent : public UFleshComponent
{
	GENERATED_BODY()

public:
	UCoastFleshComponent(const FObjectInitializer& ObjectInitializer);

	/** Call once after the body and solver have begun play. */
	bool Initialize(USkeletalMeshComponent* Body);
	/** Call after restoring the reference pose. Clears residual velocity, including while paused. */
	void Restart();
	// Rest coordinates keep the selected patch on the same side during a pose change.
	bool StartPress(const FVector& RestPosition);
	void ReleasePress() { bHeld = false; }
	void AdvancePress(float Dt);
	float CompressionCm() const { return Compression; }
	float PressAmount() const { return Stroke; }
	const FVector& ContactPoint() const { return Contact; }
	const FVector& InwardDirection() const { return Inward; }
	virtual void PreSolverUpdate() override;

	int32 GetUpdateCount() const { return UpdateCount; }
	int32 GetBindingCount() const { return BindingCount; }
	int32 GetTetCount() const { return TetCount; }
	/** Largest current free-particle displacement relative to its animated skinning target. */
	float GetMaxDisplacementCm() const { return MaxDisplacementCm; }
	float GetMaxPinErrorCm() const { return MaxPinErrorCm; }
	bool HasGPUConsumer() const { return bHasGPUConsumer; }

	virtual void UpdateFromSimulation(const FDataMapValue* SimulationBuffer) override;

private:
	void UpdateContact();
	void UpdatePad();
	UPROPERTY(Transient) TArray<TObjectPtr<UStaticMeshComponent>> Pad;
	TSharedPtr<FCoastPressureRule> Pressure;
	FVector Anchor = FVector::ZeroVector;
	FVector Contact = FVector::ZeroVector;
	FVector Inward = FVector::ForwardVector;
	float Stroke = 0.f, Compression = 0.f;
	bool bHeld = false;
	TArray<FVector3f> DynamicPoints;
	TArray<FVector3f> Targets;
	TWeakObjectPtr<USkeletalMeshComponent> AnimatedBody;
	TArray<FTransform> ReferencePose;
	int32 UpdateCount = 0;
	int32 BindingCount = 0;
	int32 TetCount = 0;
	float MaxDisplacementCm = 0.f;
	float MaxPinErrorCm = 0.f;
	bool bHasGPUConsumer = false;
};
