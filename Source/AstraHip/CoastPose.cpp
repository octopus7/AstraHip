#include "CoastPose.h"

#include "Animation/AnimInstanceProxy.h"
#include "Animation/AnimNodeBase.h"
#include "AnimationRuntime.h"
#include "BoneContainer.h"
#include "BonePose.h"

namespace
{
    // Work in component space so imported bone rolls do not determine the bend plane.
    class FTideProxy final : public FAnimInstanceProxy
    {
        FVector3f Blend = FVector3f::ZeroVector;
        float Impulse = 0.f;
    public:
        explicit FTideProxy(UAnimInstance* Owner) : FAnimInstanceProxy(Owner) {}

        virtual void PreUpdate(UAnimInstance* Instance, float DeltaSeconds) override
        {
            FAnimInstanceProxy::PreUpdate(Instance, DeltaSeconds);
            const UCoastPose* Source = CastChecked<UCoastPose>(Instance);
            Blend = Source->Blend;
            Impulse = Source->Impulse;
        }

        virtual bool Evaluate(FPoseContext& Output) override
        {
            Output.ResetToRefPose();
            if (Blend.IsNearlyZero() && FMath::IsNearlyZero(Impulse))
                return true;

            const FBoneContainer& Bones = Output.Pose.GetBoneContainer();
            const FReferenceSkeleton& Ref = Bones.GetReferenceSkeleton();
            TArray<FTransform, TInlineAllocator<24>> Rest, World;
            Rest.SetNum(Ref.GetNum());
            for (int32 I=0; I<Ref.GetNum(); ++I)
            {
                const int32 P = Ref.GetParentIndex(I);
                Rest[I] = P < 0 ? Ref.GetRefBonePose()[I] : Ref.GetRefBonePose()[I] * Rest[P];
            }
            World = Rest;
            const auto Id = [&Ref](FName Bone) { return Ref.FindBoneIndex(Bone); };
            const int32 Pelvis = Id(TEXT("pelvis"));
            if (Pelvis < 0) return true;
            const double Shift = Blend.X, Step = Blend.Y, Squat = Blend.Z;
            const FVector Offset(-1.8*Shift - 1.6*Step - 7.5*Squat, 4.4*Shift + 3.2*Step + .45*Impulse,
                                 -1.6*Shift - .68*Step - 6.1*Squat + 1.3*Impulse);
            // A small counter-tilt above the pelvis balances the planted leg.
            const FQuat Tilt = FRotator(-2*Shift-6*Squat, 3*Step, -4*Shift-1.5*Step).Quaternion();
            World[Pelvis].AddToTranslation(Offset);
            World[Pelvis].SetRotation(Tilt * Rest[Pelvis].GetRotation());
            for (int32 I=0; I<Ref.GetNum(); ++I)
            {
                const int32 P = Ref.GetParentIndex(I);
                if (P < 0 || I == Pelvis) continue;
                World[I] = Ref.GetRefBonePose()[I] * World[P];
                const FName Name = Ref.GetBoneName(I);
                if (Name == TEXT("spine"))
                    World[I].SetRotation(FRotator(-13*Squat-3*Step, -4*Step, 3*Shift).Quaternion()*Rest[I].GetRotation());
                if (Name == TEXT("head"))
                    World[I].SetRotation(FRotator(-3*Squat, 0, 0).Quaternion()*Rest[I].GetRotation());
                if (Name == TEXT("upperarm_l") || Name == TEXT("upperarm_r"))
                {
                    const double Side = Name == TEXT("upperarm_l") ? 1. : -1.;
                    World[I].SetRotation(FRotator(30*Squat-10*Side*Step,0,0).Quaternion()*Rest[I].GetRotation());
                }
            }
            for (int32 Side=0; Side<2; ++Side)
            {
                const int32 H = Id(Side ? TEXT("thigh_r") : TEXT("thigh_l"));
                const int32 K = Id(Side ? TEXT("calf_r") : TEXT("calf_l"));
                const int32 A = Id(Side ? TEXT("foot_r") : TEXT("foot_l"));
                if (H < 0 || K < 0 || A < 0) continue;
                const FVector Thigh = Rest[K].GetLocation() - Rest[H].GetLocation();
                const FVector Shin = Rest[A].GetLocation() - Rest[K].GetLocation();
                const FVector Hip = World[H].GetLocation();
                const FVector Target = Rest[A].GetLocation() + (Side ? FVector::ZeroVector : FVector(10,-1.5,5.7)*Step);
                const FVector Axis = (Target - Hip).GetSafeNormal();
                const double D = FMath::Clamp((Target-Hip).Size(), FMath::Abs(Thigh.Size()-Shin.Size())+.001, Thigh.Size()+Shin.Size()-.00001);
                const double Along = (Thigh.SizeSquared()-Shin.SizeSquared()+D*D)/(2.*D);
                const double Across = FMath::Sqrt(FMath::Max(0.,Thigh.SizeSquared()-Along*Along));
                // Use the reference knee as pole at rest; keep the fold pointing forward while flexing.
                const FVector RestAxis = (Thigh+Shin).GetSafeNormal();
                const FVector Pole = FVector::VectorPlaneProject(Thigh,RestAxis).GetSafeNormal();
                const FVector Bend = FVector::VectorPlaneProject(Pole,Axis).GetSafeNormal();
                const FVector Knee = Hip + Axis*Along + Bend*Across;
                const FVector Foot = Hip + Axis*D;
                World[H].SetRotation(FQuat::FindBetweenNormals(Thigh.GetSafeNormal(),(Knee-Hip).GetSafeNormal())*Rest[H].GetRotation());
                World[K].SetLocation(Knee);
                World[K].SetRotation(FQuat::FindBetweenNormals(Shin.GetSafeNormal(),(Foot-Knee).GetSafeNormal())*Rest[K].GetRotation());
                World[A].SetLocation(Foot);
                World[A].SetRotation(FRotator(Side ? 0. : -7.*Step,0,0).Quaternion()*Rest[A].GetRotation());
            }
            for (FCompactPoseBoneIndex B : Output.Pose.ForEachBoneIndex())
            {
                const int32 I = Bones.MakeMeshPoseIndex(B).GetInt();
                const int32 P = Ref.GetParentIndex(I);
                Output.Pose[B] = P<0 ? World[I] : World[I].GetRelativeTransform(World[P]);
                Output.Pose[B].NormalizeRotation();
            }
            return true;
        }
    };
}

FAnimInstanceProxy* UCoastPose::CreateAnimInstanceProxy() { return new FTideProxy(this); }
void UCoastPose::DestroyAnimInstanceProxy(FAnimInstanceProxy* InProxy) { delete static_cast<FTideProxy*>(InProxy); }
