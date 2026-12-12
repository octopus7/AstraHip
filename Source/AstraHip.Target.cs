using UnrealBuildTool;

public class AstraHipTarget : TargetRules
{
    public AstraHipTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Game;
        DefaultBuildSettings = BuildSettingsVersion.V7;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
        ExtraModuleNames.Add("AstraHip");
    }
}
