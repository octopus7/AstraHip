#include "Volume/CoastFleshComponent.h"

#include "Animation/MeshDeformer.h"
#include "Animation/Skeleton.h"
#include "AnimationRuntime.h"
#include "ChaosFlesh/ChaosDeformableSolverComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Materials/MaterialInterface.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/Actor.h"
#include "GeometryCollection/Facades/CollectionVertexBoneWeightsFacade.h"
#include "Misc/App.h"
#include "OptimusDeformerInstance.h"
#include "Volume/CoastFleshCage.h"

DEFINE_LOG_CATEGORY_STATIC(LogCoastFlesh, Log, All);

// One-sided contact with a padded indenter. Chaos owns the rest of the motion
// (including all unloading and recoil). Read only value data in the solver.
struct FCoastPressureRule
{
	struct FPoint
	{
		int32 Index;
		float Limit;
	};
	TArray<FPoint> Points;
	FVector3f Axis = FVector3f::ForwardVector;

	void Project(Chaos::Softs::FSolverParticles& Particles, float Dt) const
	{
		if (Points.IsEmpty() || Dt <= 0.f) return;
		const float Relax = 1.f - FMath::Exp(-210.f*Dt);
		for (const FPoint& Point : Points)
		{
			if (uint32(Point.Index)>=Particles.Size() || Particles.InvM(Point.Index)<=0.f) continue;
			auto& P = Particles.P(Point.Index);
			const float Gap = Point.Limit - FVector3f::DotProduct(FVector3f(P),Axis);
			if (Gap>0.f) P += Chaos::Softs::FSolverVec3(Axis)*(Relax*Gap);
		}
	}
};

UCoastFleshComponent::UCoastFleshComponent(const FObjectInitializer& ObjectInitializer)
	: Super(ObjectInitializer)
{
	SimulationSpace.SimSpace = ChaosDeformableSimSpace::ComponentXf;
	SetCollisionEnabled(ECollisionEnabled::NoCollision);
	SetGenerateOverlapEvents(false);
	SetCanEverAffectNavigation(false);
	// The inherited tick is only for drawing the procedural debugging mesh.
	PrimaryComponentTick.bCanEverTick = false;
	SetVisibility(false);
}

bool UCoastFleshComponent::Initialize(USkeletalMeshComponent* Body)
{
	USkeletalMesh* BodyMesh = Body ? Body->GetSkeletalMeshAsset() : nullptr;
	UDeformableSolverComponent* Solver = GetOwner() ? GetOwner()->FindComponentByClass<UDeformableSolverComponent>() : nullptr;
	if (!BodyMesh || !Solver || Body->GetOwner() != GetOwner())
	{
		UE_LOG(LogCoastFlesh, Error, TEXT("Flesh requires the body mesh and a solver on the same actor."));
		return false;
	}
	if (GetRestCollection())
	{
		return AnimatedBody.Get() == Body && GetPhysicsProxy() != nullptr;
	}

	TUniquePtr<FFleshCollection> Cages = CoastFlesh::BuildCages();
	if (!CoastFlesh::BindSkeleton(*Cages, *BodyMesh))
	{
		UE_LOG(LogCoastFlesh, Error, TEXT("Missing skeleton, pelvis or thigh bones in %s."), *BodyMesh->GetName());
		return false;
	}
	BindingCount = CoastFlesh::BindSurface(*Cages, *BodyMesh);
	if (!BindingCount)
	{
		UE_LOG(LogCoastFlesh, Error, TEXT("No posterior bindings on %s. Check LOD CPU access and reference-pose coordinates."), *BodyMesh->GetName());
		return false;
	}
	TetCount = Cages->Tetrahedron.Num();

	UMeshDeformer* Graph = LoadObject<UMeshDeformer>(nullptr, TEXT("/ChaosFlesh/Deformers/DG_FleshDeformer.DG_FleshDeformer"));
	if (!Graph)
	{
		UE_LOG(LogCoastFlesh, Error, TEXT("DG_FleshDeformer could not be loaded."));
		return false;
	}

	AnimatedBody = Body;
	// The visual contact pad is mounted in mesh space. It has no rigid-body
	// collision and never pushes on the guide, face or skeleton.
	auto* Sphere=LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Sphere.Sphere"));
	for (const TCHAR* SurfaceName : { TEXT("M_Ribbon"),TEXT("M_Gleam"),TEXT("M_Ribbon") })
	{
		const FString Path=FString::Printf(TEXT("/Game/Coast/Materials/%s.%s"),SurfaceName,SurfaceName);
		auto* Part=NewObject<UStaticMeshComponent>(GetOwner(),NAME_None,RF_Transient);
		Part->SetupAttachment(Body);
		Part->SetStaticMesh(Sphere);
		Part->SetMaterial(0,LoadObject<UMaterialInterface>(nullptr,*Path));
		Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Part->SetCanEverAffectNavigation(false);
		Part->SetVisibility(false);
		Part->RegisterComponent();
		Pad.Add(Part);
	}
	const FReferenceSkeleton& Ref = BodyMesh->GetRefSkeleton();
	ReferencePose.Reserve(Ref.GetNum());
	for (int32 I = 0; I < Ref.GetNum(); ++I)
	{
		ReferencePose.Add(FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, I));
	}

	UFleshAsset* Rest = NewObject<UFleshAsset>(this, NAME_None, RF_Transient);
	Rest->SkeletalMesh = BodyMesh;
	Rest->Skeleton = BodyMesh->GetSkeleton();
	Rest->TargetDeformationSkeleton = BodyMesh;
	Rest->SetFleshCollection(MoveTemp(Cages));
	SetRestCollection(Rest);

	// Use synchronous post-physics updates so reads, resets and pauses see the same pose.
	Solver->AddTickPrerequisiteComponent(Body);
	Solver->SolverTiming.bDoThreadedAdvance = false;
	Solver->SolverTiming.NumSubSteps = 3;
	Solver->SolverTiming.NumSolverIterations = 3;
	Solver->SolverCollisions.bUseFloor = false;
	Solver->ResetSimulationProxy();
	Solver->BuildSimulationProxy();
	EnableSimulation(Solver);
	if (!GetPhysicsProxy())
	{
		UE_LOG(LogCoastFlesh, Error, TEXT("Chaos Flesh did not create a simulation proxy."));
		return false;
	}

	// The graph resolves its provider at creation, after the target mesh has been assigned.
	Body->SetMeshDeformer(Graph);
	if (UOptimusDeformerInstance* Instance = Cast<UOptimusDeformerInstance>(Body->GetMeshDeformerInstance()))
	{
		Instance->SetFloatVariable(TEXT("Amount"), 1.);
		Instance->SetTransformVariable(TEXT("SimToRender"), FTransform::Identity);
	}
	else if (FApp::CanEverRender())
	{
		UE_LOG(LogCoastFlesh, Error, TEXT("DG_FleshDeformer is unavailable on the current render platform."));
		return false;
	}
	UE_LOG(LogCoastFlesh, Display, TEXT("%s: %d tetrahedra, %d affected LOD 0 vertices."), *BodyMesh->GetName(), TetCount, BindingCount);
	return true;
}

void UCoastFleshComponent::Restart()
{
	bHeld = false;
	Stroke = Compression = 0.f;
	Anchor=FVector::ZeroVector;
	UpdatePad();
	if (Pressure) Pressure->Points.Reset();
	Pressure.Reset();
	if (UDeformableSolverComponent* Solver = GetDeformableSolver())
	{
		// UE 5.8 ReadRestartData restores positions only. A fresh proxy also discards
		// velocities and the previous pose used for substep interpolation.
		Solver->ResetSimulationProxy();
		Solver->BuildSimulationProxy();
		// Upload the reference positions immediately, even if solver ticking is paused.
		Solver->WriteToSimulation(0.f, false);
		Solver->Simulate(0.f);
		Solver->ReadFromSimulation(0.f, false);
		UpdateCount = 0;
	}
}

bool UCoastFleshComponent::StartPress(const FVector& RestPosition)
{
	if (RestPosition.ContainsNaN() || CoastFlesh::SurfaceMask(FVector3f(RestPosition))<.39f
		|| Targets.IsEmpty() || Stroke>0.f || bHeld) return false;
	Anchor=RestPosition;
	bHeld=true;
	UpdateContact();
	return true;
}

void UCoastFleshComponent::AdvancePress(float Dt)
{
	// Approach slowly, release the load quickly, then withdraw the pad.
	const float Rate=bHeld ? (Stroke<.25f ? 1.08f:2.0f) : (Stroke>.25f ? -6.15f:-1.36f);
	Stroke=FMath::Clamp(Stroke+Dt*Rate,0.f,1.f);
}

void UCoastFleshComponent::UpdatePad()
{
	const double Gap=9.*(1.-FMath::SmoothStep(0.f,.25f,Stroke));
	const double Loaded=FMath::SmoothStep(.25f,1.f,Stroke);
	const double Radius=2.65+.30*Loaded, Height=2.80-.70*Loaded;
	const double Fade=FMath::SmoothStep(0.f,.13f,Stroke);
	const FVector Scale[]={{Height,Radius,Radius},{.75,Radius*.77,Radius*.77},{.39,Radius*.57,Radius*.57}};
	const double Centres[]={Height-.13,1.74*Height,1.74*Height+.58};
	for (int32 I=0;I<Pad.Num();++I)
	{
		auto* Part=Pad[I].Get();
		Part->SetVisibility(Stroke>0.f);
		if (Stroke>0.f)
		{
			const double Distance=Gap+Height+(Centres[I]-Height)*Fade;
			Part->SetRelativeTransform(FTransform(Inward.Rotation(),Contact-Inward*Distance,Scale[I]*(Fade/50.)));
		}
	}
}

void UCoastFleshComponent::UpdateContact()
{
	// Reconstruct the same embedded point as the GPU deformer, including the
	// weight blended with the animated mesh. Offset the pad with the surface.
	FIntVector4 Parents;
	FVector4f W;
	CoastFlesh::Embed(FVector3f(Anchor),Parents,W);
	FVector Skinned=FVector::ZeroVector, Sim=FVector::ZeroVector;
	for (int32 K=0;K<4;++K)
	{
		Skinned+=FVector(Targets[Parents[K]])*W[K];
		Sim+=FVector(DynamicPoints[Parents[K]])*W[K];
	}
	const float Weight=CoastFlesh::SurfaceMask(FVector3f(Anchor));
	Contact=FMath::Lerp(Skinned,Sim,double(Weight));
	Compression=float((Contact-Skinned)|Inward);
	UpdatePad();
}

void UCoastFleshComponent::PreSolverUpdate()
{
	Super::PreSolverUpdate();
	if (Pressure) Pressure->Points.Reset();
	if (Stroke<=0.f || Targets.IsEmpty()) return;
	auto* Solver=GetDeformableSolver();
	auto* Proxy=GetPhysicsProxy() ? GetPhysicsProxy()->As<FFleshThreadingProxy>() : nullptr;
	if (!Solver || !Proxy || Solver->SolverTiming.bDoThreadedAdvance) return;
	auto Access=Solver->PhysicsThreadAccess();
	auto* Evolution=Access() ? Access.GetEvolution():nullptr;
	const auto Range=Proxy->GetSolverParticleRange();
	if (!Evolution || Range.Count!=Targets.Num()) return;
	if (!Pressure)
	{
		Pressure=MakeShared<FCoastPressureRule>();
		const int32 Slot=Evolution->AddPostCollisionConstraintRuleRange(1,true);
		Evolution->PostCollisionConstraintRules()[Slot]=[Rule=Pressure](Chaos::Softs::FSolverParticles& Particles, float Dt)
		{
			Rule->Project(Particles,Dt);
		};
	}
	const auto Rest=GetRestCollection()->GetFleshCollection();
	Pressure->Axis=FVector3f(Inward);
	const float Depth=4.4f*FMath::SmoothStep(.25f,1.f,Stroke);
	if (Depth<=0.f) return;
	for (int32 I=0; I<Range.Count; ++I)
	{
		const FVector3f& P=Rest->Vertex[I];
		if (P.Y*Anchor.Y<=0. || Evolution->Particles().InvM(Range.Start+I)<=0.f) continue;
		const FVector3f D=P-FVector3f(Anchor);
		const float Width=FMath::Square(D.Y/4.6f)+FMath::Square(D.Z/4.45f);
		// A soft pad loads a broad patch. Depth falls off toward the anchored face.
		const float Load=Depth*FMath::Exp(-.5f*Width)*FMath::SmoothStep(2.f,12.f,-P.X);
		if (Load<.06f) continue;
		Pressure->Points.Add({Range.Start+I,(Targets[I]|Pressure->Axis)+Load});
	}
}

void UCoastFleshComponent::UpdateFromSimulation(const FDataMapValue* SimulationBuffer)
{
	USkeletalMeshComponent* Body = AnimatedBody.Get();
	if (!Body || !GetRestCollection() || !SimulationBuffer || !*SimulationBuffer)
	{
		return;
	}
	const FFleshThreadingProxy::FFleshOutputBuffer* Output = (*SimulationBuffer)->As<FFleshThreadingProxy::FFleshOutputBuffer>();
	const TSharedPtr<const FFleshCollection> Rest = GetRestCollection()->GetFleshCollection();
	const TArray<FTransform>& Pose = Body->GetComponentSpaceTransforms();
	if (!Output || Pose.Num() != ReferencePose.Num())
	{
		return;
	}
	const TManagedArray<FVector3f>& Positions = Output->Dynamic.GetAttribute<FVector3f>(TEXT("Vertex"), FGeometryCollection::VerticesGroup);
	if (Positions.Num() != Rest->Vertex.Num())
	{
		return;
	}

	// Compare each point with the same weighted bone transforms used by the solver.
	// The mesh's transforms follow the collection's identity geometry transform.
	const int32 Start = Rest->Transform.Num() - ReferencePose.Num();
	const GeometryCollection::Facades::FVertexBoneWeightsFacade Skin(*Rest);
	const auto& Bones = Skin.GetBoneIndices();
	const auto& Weights = Skin.GetBoneWeights();
	Targets.SetNumUninitialized(Positions.Num());
	DynamicPoints.SetNumUninitialized(Positions.Num());
	const int32 Pelvis = Body->GetBoneIndex(TEXT("pelvis"));
	Inward = Pose[Pelvis].TransformVectorNoScale(ReferencePose[Pelvis].InverseTransformVectorNoScale(FVector::ForwardVector));
	MaxDisplacementCm = MaxPinErrorCm = 0.f;
	for (int32 I = 0; I < Positions.Num(); ++I)
	{
		if (Positions[I].ContainsNaN())
		{
			UE_LOG(LogCoastFlesh, Error, TEXT("Invalid Flesh particle %d. Holding the last valid surface until reset."), I);
			GetDeformableSolver()->SetSimulationTicking(false);
			return;
		}
		FVector Target = FVector::ZeroVector;
		for (int32 J = 0; J < Bones[I].Num(); ++J)
		{
			const int32 Bone = Bones[I][J] - Start;
			const FVector Local = ReferencePose[Bone].InverseTransformPosition(FVector(Rest->Vertex[I]));
			Target += Pose[Bone].TransformPosition(Local) * Weights[I][J];
		}
		Targets[I]=FVector3f(Target);
		DynamicPoints[I]=Positions[I];
		const float Distance = static_cast<float>(FVector::Distance(FVector(Positions[I]), Target));
		float& Maximum = Skin.IsKinematicVertex(I) ? MaxPinErrorCm : MaxDisplacementCm;
		Maximum = FMath::Max(Maximum, Distance);
	}
	if (!Anchor.IsZero()) UpdateContact();
	Super::UpdateFromSimulation(SimulationBuffer);
	Body->MarkRenderDynamicDataDirty();
	bHasGPUConsumer = GetGPUBufferManager().HasRegisteredGPUBufferConsumer();
	++UpdateCount;
}
