#include "Motion/CoastEars.h"

#include "AnimationRuntime.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"

void FCoastEars::Initialize(USkeletalMeshComponent& Body)
{
    const auto& Ref = Body.GetSkeletalMeshAsset()->GetRefSkeleton();
    RestHead = FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, Ref.FindBoneIndex(TEXT("head")));
}

void FCoastEars::Reset(USkeletalMeshComponent& Mask)
{
    for (FEar& Ear : Ears) Ear = FEar();
    PreviousDt = 0.;
    Publish(Mask);
}

void FCoastEars::FBend::Step(FVector2D Torque, double Omega, double Damping, double Dt)
{
    Rate += Dt * (Torque - (Omega*Omega)*Angle - (2.*Damping*Omega)*Rate);
    Angle += Dt*Rate;
    // The sewn hinge has a finite range. Retain tangential velocity at a stop.
    const double Limit = .26;
    if (Angle.SizeSquared() > Limit*Limit)
    {
        const FVector2D Axis = Angle.GetSafeNormal();
        Angle = Limit*Axis;
        Rate -= Axis*FMath::Max(0., Rate | Axis);
    }
}

void FCoastEars::Advance(const USkeletalMeshComponent& Body, USkeletalMeshComponent& Mask, float Dt)
{
    if (Dt < 1.e-5f) return;
    const FTransform Head = Body.GetSocketTransform(TEXT("head"), RTS_World);
    const FQuat Rotation = Head.GetRotation()*RestHead.GetRotation().Inverse();
    const int32 Steps = FMath::Max(1,FMath::CeilToInt(Dt*180.f));
    const double H = Dt/Steps;
    for (int32 I=0; I<2; ++I)
    {
        FEar& Ear = Ears[I];
        // Blender Y is mirrored in UE. Sample the moving centre of mass,
        // including rotational acceleration, without reading the bent mesh.
        const FVector Centre = I ? FVector(2.8,-10.2,183.) : FVector(-.35,9.45,186.);
        const FVector Now = Head.TransformPosition(RestHead.InverseTransformPosition(Centre));
        const FVector Travel = Now-Ear.Center;
        Ear.Center = Now;
        if (!PreviousDt || Travel.SizeSquared()>25.*25.)
        {
            Ear.Velocity = FVector::ZeroVector;
            Ear.Stem = Ear.Tip = FBend();
            continue;
        }
        const FVector Velocity = Travel/Dt;
        const FVector Inertia = Rotation.UnrotateVector(Ear.Velocity-Velocity)*(2./(Dt+PreviousDt));
        Ear.Velocity = Velocity;
        // Torque about the two lateral axes. The forward curl converts
        // downward acceleration into a nod. The shaped rest pose includes sag.
        const FVector Lever = I ? FVector(3.7,-3.,9.) : FVector(.6,2.5,12.);
        const FVector Angular = (Lever ^ Inertia)/Lever.SizeSquared();
        const FVector2D Drive(Angular.Y,Angular.X);
        const double Omega = I ? 9.8 : 11.6;
        for (int32 K=0; K<Steps; ++K)
        {
            const FVector2D InitialRate = Ear.Stem.Rate;
            Ear.Stem.Step(Drive,Omega,I ? .33 : .28,H);
            const FVector2D BaseAcceleration = (Ear.Stem.Rate-InitialRate)/H;
            Ear.Tip.Step(.7*Drive-.85*BaseAcceleration,I ? 13.8 : 16.5,.36,H);
        }
    }
    PreviousDt = Dt;
    Publish(Mask);
}

double FCoastEars::Deflection(int32 Ear) const
{
    return Ears[Ear].Stem.Angle.Size()+Ears[Ear].Tip.Angle.Size();
}

void FCoastEars::Publish(USkeletalMeshComponent& Mask) const
{
    static const FName Keys[] = {
        TEXT("Tall0PitchP"),TEXT("Tall0PitchN"),TEXT("Tall0RollP"),TEXT("Tall0RollN"),
        TEXT("Tall1PitchP"),TEXT("Tall1PitchN"),TEXT("Tall1RollP"),TEXT("Tall1RollN"),
        TEXT("Flop0PitchP"),TEXT("Flop0PitchN"),TEXT("Flop0RollP"),TEXT("Flop0RollN"),
        TEXT("Flop1PitchP"),TEXT("Flop1PitchN"),TEXT("Flop1RollP"),TEXT("Flop1RollN")
    };
    int32 K=0;
    for (const FEar& Ear : Ears)
    {
        for (const FBend* Joint : {&Ear.Stem,&Ear.Tip})
        {
            // FBX reflects Y, reversing a rotation about X.
            for (double A : {Joint->Angle.X, -Joint->Angle.Y})
            {
                const float Alpha = float(A/.26);
                Mask.SetMorphTarget(Keys[K++], FMath::Max(0.f,Alpha));
                Mask.SetMorphTarget(Keys[K++], FMath::Max(0.f,-Alpha));
            }
        }
    }
    Mask.UpdateFollowerComponent();
}
