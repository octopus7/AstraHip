#pragma once
#include "CoreMinimal.h"
#include "Animation/AnimInstance.h"
#include "CoastPose.generated.h"

UCLASS(Transient)
class ASTRAHIP_API UCoastPose : public UAnimInstance
{
    GENERATED_BODY()
public:
    FVector3f Blend = FVector3f::ZeroVector;
    float Impulse = 0;
    virtual FAnimInstanceProxy* CreateAnimInstanceProxy() override;
    virtual void DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) override;
};
