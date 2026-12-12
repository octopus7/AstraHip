#include "Volume/CoastFleshComponent.h"

#include "Animation/MeshDeformer.h"
#include "Animation/Skeleton.h"
#include "AnimationRuntime.h"
#include "ChaosFlesh/ChaosDeformableSolverComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "GameFramework/Actor.h"
#include "GeometryCollection/Facades/CollectionVertexBoneWeightsFacade.h"
#include "Misc/App.h"
#include "OptimusDeformerInstance.h"
#include "Volume/CoastFleshCage.h"

DEFINE_LOG_CATEGORY_STATIC(LogCoastFlesh, Log, All);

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
		const float Distance = static_cast<float>(FVector::Distance(FVector(Positions[I]), Target));
		float& Maximum = Skin.IsKinematicVertex(I) ? MaxPinErrorCm : MaxDisplacementCm;
		Maximum = FMath::Max(Maximum, Distance);
	}
	Super::UpdateFromSimulation(SimulationBuffer);
	Body->MarkRenderDynamicDataDirty();
	bHasGPUConsumer = GetGPUBufferManager().HasRegisteredGPUBufferConsumer();
	++UpdateCount;
}
