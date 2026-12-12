using UnrealBuildTool;

public class AstraHipEditorTarget : TargetRules
{
    public AstraHipEditorTarget(TargetInfo Target) : base(Target)
    {
        Type = TargetType.Editor;
        DefaultBuildSettings = BuildSettingsVersion.V7;
        IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
        ExtraModuleNames.Add("AstraHip");
        ExtraModuleNames.Add("AstraHipEditor");
    }
}
