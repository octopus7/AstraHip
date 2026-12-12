#pragma once

#include "CoreMinimal.h"

class FFleshCollection;
class USkeletalMesh;

namespace CoastFlesh
{
    float SurfaceMask(const FVector3f& P);
    void Embed(const FVector3f& P, FIntVector4& Parents, FVector4f& Weights);
	/** Returns a single collection containing disjoint left and right tetrahedral meshes. */
	TUniquePtr<FFleshCollection> BuildCages();
	bool BindSkeleton(FFleshCollection& Collection, USkeletalMesh& SkeletalMesh);
	/** Returns the number of affected LOD 0 render vertices across all sections. */
	int32 BindSurface(FFleshCollection& Collection, USkeletalMesh& SkeletalMesh);
}
