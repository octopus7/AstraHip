using UnrealBuildTool;
public class AstraHipEditor : ModuleRules
{
    public AstraHipEditor(ReadOnlyTargetRules Target) : base(Target)
    {
        PCHUsage = PCHUsageMode.UseExplicitOrSharedPCHs;
        PrivateDependencyModuleNames.AddRange(new [] {
            "Core", "CoreUObject", "Engine", "AstraHip", "UMG", "UMGEditor", "UnrealEd", "Kismet",
            "AssetRegistry", "Slate", "SlateCore", "InputCore", "KismetCompiler", "BlueprintGraph"
        });
    }
}
