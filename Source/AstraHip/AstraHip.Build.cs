using UnrealBuildTool;

public class AstraHip : ModuleRules
{
    public AstraHip(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PublicIncludePaths.Add(ModuleDirectory);
        PublicDependencyModuleNames.AddRange(new [] {
            "Core", "CoreUObject", "Engine", "InputCore", "UMG", "Slate", "SlateCore",
            "ChaosFleshEngine", "ChaosFlesh", "Chaos", "PhysicsCore", "ProceduralMeshComponent",
            "DataflowCore", "DataflowEngine", "DataflowSimulation", "ComputeFramework",
            "OptimusCore", "RenderCore", "RHI"
        });
        PrivateDefinitions.Add("CHAOS_INCLUDE_LEVEL_1=1");
    }
}
