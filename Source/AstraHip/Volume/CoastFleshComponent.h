#pragma once

#include "CoreMinimal.h"
#include "ChaosFlesh/FleshComponent.h"
#include "CoastFleshComponent.generated.h"

class USkeletalMeshComponent;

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

	int32 GetUpdateCount() const { return UpdateCount; }
	int32 GetBindingCount() const { return BindingCount; }
	int32 GetTetCount() const { return TetCount; }
	/** Largest current free-particle displacement relative to its animated skinning target. */
	float GetMaxDisplacementCm() const { return MaxDisplacementCm; }
	float GetMaxPinErrorCm() const { return MaxPinErrorCm; }
	bool HasGPUConsumer() const { return bHasGPUConsumer; }

	virtual void UpdateFromSimulation(const FDataMapValue* SimulationBuffer) override;

private:
	TWeakObjectPtr<USkeletalMeshComponent> AnimatedBody;
	TArray<FTransform> ReferencePose;
	int32 UpdateCount = 0;
	int32 BindingCount = 0;
	int32 TetCount = 0;
	float MaxDisplacementCm = 0.f;
	float MaxPinErrorCm = 0.f;
	bool bHasGPUConsumer = false;
};
