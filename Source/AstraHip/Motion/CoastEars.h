#pragma once

#include "CoreMinimal.h"

class USkeletalMeshComponent;

// Two angular springs per ear, in the reference axes of the hood. The second
// bend is downstream along the seam, including on the turned-down ear.
class FCoastEars
{
public:
    void Initialize(USkeletalMeshComponent& Body);
    void Reset(USkeletalMeshComponent& Mask);
    void Advance(const USkeletalMeshComponent& Body, USkeletalMeshComponent& Mask, float Dt);
    double Deflection(int32 Ear) const;

private:
    struct FBend
    {
        FVector2D Angle = FVector2D::ZeroVector;
        FVector2D Rate = FVector2D::ZeroVector;
        void Step(FVector2D Torque, double Omega, double Damping, double Dt);
    };
    struct FEar
    {
        FBend Stem, Tip;
        FVector Center = FVector::ZeroVector;
        FVector Velocity = FVector::ZeroVector;
    };
    FEar Ears[2];
    FTransform RestHead = FTransform::Identity;
    double PreviousDt = 0.;
    void Publish(USkeletalMeshComponent& Mask) const;
};
