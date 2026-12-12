#include "Volume/CoastFleshCage.h"

#include "Animation/Skeleton.h"
#include "AnimationRuntime.h"
#include "ChaosFlesh/FleshCollection.h"
#include "ChaosFlesh/FleshCollectionEngineUtility.h"
#include "Engine/SkeletalMesh.h"
#include "GeometryCollection/Facades/CollectionTetrahedralBindingsFacade.h"
#include "GeometryCollection/Facades/CollectionTransformSourceFacade.h"
#include "GeometryCollection/Facades/CollectionVertexBoneWeightsFacade.h"
#include "Rendering/SkeletalMeshRenderData.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"
#endif

namespace CoastFlesh
{
namespace
{
	// Component-space centimetres. The two grids have separate particles even at the medial edge.
	constexpr int32 NX = 4, NY = 5, NZ = 6;
	constexpr int32 SideSize = NX * NY * NZ;
	constexpr float Step = 5.f;
	const FVector3f Origin(-17.f, .5f, 75.f);
	constexpr int32 Stride[] = {1, NX, NX * NY};
	constexpr int32 Diagonal = Stride[0] + Stride[1] + Stride[2];

	// Six tetrahedra sharing a cube diagonal. Adjacent permutations alternate winding.
	constexpr int32 Axes[][3] = {
		{0, 1, 2}, {0, 2, 1}, {2, 0, 1}, {2, 1, 0}, {1, 2, 0}, {1, 0, 2}
	};

	int32 Node(int32 Side, int32 X, int32 Y, int32 Z)
	{
		return Side * SideSize + X + NX * (Y + NY * Z);
	}

	FIntVector4 CellTet(int32 Base, int32 Order)
	{
		const int32 A = Base + Stride[Axes[Order][0]];
		return FIntVector4(Base, A, A + Stride[Axes[Order][1]], Base + Diagonal);
	}

	float SurfaceMask(const FVector3f& P)
	{
		const float Y = FMath::Abs(P.Y);
		return .78f * FMath::SmoothStep(4.f, 11.f, -P.X) * (1.f - FMath::SmoothStep(16.f, 17.f, -P.X))
			* FMath::SmoothStep(1.5f, 5.5f, Y) * (1.f - FMath::SmoothStep(14.f, 19.5f, Y))
			* FMath::SmoothStep(76.f, 84.f, P.Z) * (1.f - FMath::SmoothStep(92.f, 100.f, P.Z));
	}

	// The sorted fractional coordinates identify the containing tetrahedron directly.
	// Use the same continuous field on the skin, fabric and trim, including seam duplicates.
	void Embed(const FVector3f& P, FIntVector4& Parents, FVector4f& Weights)
	{
		const FVector3f Grid = (FVector3f(P.X, FMath::Abs(P.Y), P.Z) - Origin) / Step;
		const int32 X = FMath::Clamp(FMath::FloorToInt(Grid.X), 0, NX - 2);
		const int32 Y = FMath::Clamp(FMath::FloorToInt(Grid.Y), 0, NY - 2);
		const int32 Z = FMath::Clamp(FMath::FloorToInt(Grid.Z), 0, NZ - 2);
		const FVector3f F = Grid - FVector3f(X, Y, Z);
		for (int32 Order = 0; Order < static_cast<int32>(UE_ARRAY_COUNT(Axes)); ++Order)
		{
			const float A = F[Axes[Order][0]];
			const float B = F[Axes[Order][1]];
			const float C = F[Axes[Order][2]];
			if (A >= B && B >= C)
			{
				Parents = CellTet(Node(P.Y < 0.f, X, Y, Z), Order);
				Weights = FVector4f(1.f - A, A - B, B - C, C);
				return;
			}
		}
		checkNoEntry();
	}
}

TUniquePtr<FFleshCollection> BuildCages()
{
	TArray<FVector> Positions;
	TArray<FIntVector4> Tets;
	Positions.Reserve(2 * SideSize);
	Tets.Reserve(12 * (NX - 1) * (NY - 1) * (NZ - 1));
	for (int32 Side = 0; Side < 2; ++Side)
	{
		for (int32 Z = 0; Z < NZ; ++Z)
		for (int32 Y = 0; Y < NY; ++Y)
		for (int32 X = 0; X < NX; ++X)
		{
			FVector3f P = Origin + Step * FVector3f(X, Y, Z);
			if (Side == 1)
			{
				P.Y = -P.Y;
			}
			const int32 Base = Positions.Emplace(P);
			if (X == NX - 1 || Y == NY - 1 || Z == NZ - 1)
			{
				continue;
			}
			for (int32 Order = 0; Order < static_cast<int32>(UE_ARRAY_COUNT(Axes)); ++Order)
			{
				FIntVector4 Tet = CellTet(Base, Order);
				if (Order % 2 != Side)
				{
					Swap(Tet.Y, Tet.Z);
				}
				Tets.Add(Tet);
			}
		}
	}

	TUniquePtr<FFleshCollection> Collection(FFleshCollection::NewFleshCollection(Positions, Tets));
	// Unit density in the solver's centimetre grid. Each node receives 1/4 of each adjacent tet.
	constexpr float CornerMass = Step * Step * Step / (6.f * 4.f);
	for (int32 I = 0; I < Positions.Num(); ++I)
	{
		Collection->Mass[I] = CornerMass * Collection->IncidentElements[I].Num();
	}
	const FName Group = FGeometryCollection::VerticesGroup;
	Collection->AddAttribute<float>(TEXT("Stiffness"), Group).Fill(120000.f);
	Collection->AddAttribute<float>(TEXT("Damping"), Group).Fill(.14f);
	Collection->AddAttribute<float>(TEXT("Incompressibility"), Group).Fill(.38f);
	Collection->AddAttribute<float>(TEXT("Inflation"), Group).Fill(1.f);
	return Collection;
}

bool BindSkeleton(FFleshCollection& Collection, USkeletalMesh& SkeletalMesh)
{
	const USkeleton* Skeleton = SkeletalMesh.GetSkeleton();
	const FReferenceSkeleton& Ref = SkeletalMesh.GetRefSkeleton();
	const int32 Pelvis = Ref.FindBoneIndex(TEXT("pelvis"));
	const int32 Left = Ref.FindBoneIndex(TEXT("thigh_l"));
	const int32 Right = Ref.FindBoneIndex(TEXT("thigh_r"));
	if (!Skeleton || Pelvis == INDEX_NONE || Left == INDEX_NONE || Right == INDEX_NONE)
	{
		return false;
	}
	// FBX axis conversion can reverse Y. Match each cage to the actual thigh head.
	const double LeftY = FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, Left).GetTranslation().Y;
	const double RightY = FAnimationRuntime::GetComponentSpaceTransformRefPose(Ref, Right).GetTranslation().Y;
	if (LeftY * RightY >= 0.)
	{
		return false;
	}
	const int32 PositiveY = LeftY > 0. ? Left : Right;
	const int32 NegativeY = LeftY > 0. ? Right : Left;

	// Leave the geometry transform at identity. Flesh resolves the animation source by
	// skeleton name + GUID + mesh name, so the block follower cannot supply a second pose.
	const int32 Start = Collection.AddElements(Ref.GetNum(), FTransformCollection::TransformGroup);
	for (int32 I = 0; I < Ref.GetNum(); ++I)
	{
		const int32 Parent = Ref.GetParentIndex(I);
		Collection.Transform[Start + I] = FTransform3f(Ref.GetRefBonePose()[I]);
		Collection.BoneName[Start + I] = Ref.GetBoneName(I).ToString();
		Collection.Parent[Start + I] = Parent == INDEX_NONE ? INDEX_NONE : Start + Parent;
		if (Parent != INDEX_NONE)
		{
			Collection.Children[Start + Parent].Add(Start + I);
		}
	}
	GeometryCollection::Facades::FTransformSource Source(Collection);
	Source.AddTransformSource(Skeleton->GetName(), Skeleton->GetGuid().ToString(), {Start}, SkeletalMesh.GetName());

	GeometryCollection::Facades::FVertexBoneWeightsFacade Skin(Collection);
	for (int32 I = 0; I < Collection.Vertex.Num(); ++I)
	{
		const FVector3f& P = Collection.Vertex[I];
		// Match the back of the generated body and garment. Free particles retain weights
		// for diagnostics, but only the deep face and the perimeter are kinematic.
		const float Outside = FMath::SmoothStep(1.5f, 7.f, FMath::Abs(P.Y));
		const float ThighWeight = (1.f - FMath::SmoothStep(74.f, 92.f, P.Z))
			* (1.f - FMath::SmoothStep(73.f, 80.f, P.Z) * (1.f - Outside));
		Skin.AddBoneWeight(I, Start + Pelvis, 1.f - ThighWeight);
		Skin.AddBoneWeight(I, Start + (P.Y > 0.f ? PositiveY : NegativeY), ThighWeight);
		Skin.SetVertexKinematic(I, P.X >= Origin.X + Step * (NX - 1)
			|| FMath::Abs(P.Y) <= Origin.Y || FMath::Abs(P.Y) >= Origin.Y + Step * (NY - 1)
			|| P.Z <= Origin.Z || P.Z >= Origin.Z + Step * (NZ - 1));
	}
	return true;
}

int32 BindSurface(FFleshCollection& Collection, USkeletalMesh& SkeletalMesh)
{
	const FSkeletalMeshRenderData* Render = SkeletalMesh.GetResourceForRendering();
	if (!Render || Render->LODRenderData.Num() == 0)
	{
		return 0;
	}
	GeometryCollection::Facades::FTetrahedralBindings Binding(Collection);
	Binding.DefineSchema();
	const FString MeshId = ChaosFlesh::GetMeshId(&SkeletalMesh, false);
	const FName MeshName(*MeshId, MeshId.Len());
	int32 ActiveCount = 0;
	for (int32 LOD = 0; LOD < Render->LODRenderData.Num(); ++LOD)
	{
		const FPositionVertexBuffer& Buffer = Render->LODRenderData[LOD].StaticVertexBuffers.PositionVertexBuffer;
		if (!Buffer.GetVertexData() || !Buffer.GetAllowCPUAccess())
		{
			return 0;
		}
		const int32 Count = Buffer.GetNumVertices();
		TArray<FIntVector4> Parents;
		TArray<FVector4f> Weights;
		TArray<FVector3f> Offsets;
		TArray<float> Masks;
		Parents.Init(FIntVector4(0), Count);
		Weights.Init(FVector4f(1.f, 0.f, 0.f, 0.f), Count);
		Offsets.Init(FVector3f::ZeroVector, Count);
		Masks.SetNumUninitialized(Count);
		for (int32 I = 0; I < Count; ++I)
		{
			const FVector3f& P = Buffer.VertexPosition(I);
			Masks[I] = SurfaceMask(P);
			if (Masks[I] > 0.f)
			{
				Embed(P, Parents[I], Weights[I]);
				ActiveCount += LOD == 0;
			}
		}
		Binding.AddBindingsGroup(0, MeshName, LOD);
		Binding.SetBindingsData(Parents, Weights, Offsets, Masks);
	}
	return ActiveCount;
}

#if WITH_DEV_AUTOMATION_TESTS
IMPLEMENT_SIMPLE_AUTOMATION_TEST(FCoastFleshCageTest, "AstraHip.Flesh.Cages",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::ClientContext | EAutomationTestFlags::ProductFilter)

bool FCoastFleshCageTest::RunTest(const FString& Parameters)
{
	const TUniquePtr<FFleshCollection> Cages = BuildCages();
	TestEqual(TEXT("Tetrahedra"), Cages->Tetrahedron.Num(), 720);
	TestEqual(TEXT("Closed surface triangles"), Cages->Indices.Num(), 376);
	TestEqual(TEXT("Front stays skinned"), SurfaceMask(FVector3f(12, 8, 87)), 0.f);
	TestEqual(TEXT("Centre stays skinned"), SurfaceMask(FVector3f(-12, 0, 87)), 0.f);
	TestEqual(TEXT("Lower thigh stays skinned"), SurfaceMask(FVector3f(-9, 8, 70)), 0.f);
	const float Left = SurfaceMask(FVector3f(-14, 8, 87));
	TestTrue(TEXT("Symmetric posterior coverage"), Left > .7f && Left == SurfaceMask(FVector3f(-14, -8, 87)));

	const auto& V = Cages->Vertex;
	for (const FIntVector4& T : Cages->Tetrahedron)
	{
		const FVector3f A = V[T.X], B = V[T.Y], C = V[T.Z], D = V[T.W];
		const float Determinant = FVector3f::DotProduct(D - A, FVector3f::CrossProduct(B - A, C - A));
		if (Determinant <= 0.f || A.Y * B.Y <= 0.f || A.Y * C.Y <= 0.f || A.Y * D.Y <= 0.f)
		{
			AddError(TEXT("Inverted, collapsed or cross-midline tetrahedron."));
			return false;
		}
		// Non-uniform weights expose winding and axis-order errors that a centroid can hide.
		const FVector3f Probe = A * .1f + B * .2f + C * .3f + D * .4f;
		FIntVector4 Parents;
		FVector4f Weights;
		Embed(Probe, Parents, Weights);
		FVector3f Recovered = FVector3f::ZeroVector;
		for (int32 Corner = 0; Corner < 4; ++Corner)
		{
			Recovered += V[Parents[Corner]] * Weights[Corner];
		}
		if (!Recovered.Equals(Probe, 1.e-4f))
		{
			AddError(TEXT("Rest-space embedding changed a surface position."));
			return false;
		}
	}
	return true;
}
#endif
}
