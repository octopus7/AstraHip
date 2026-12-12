// Model gpt-6.3-astra, reasoning effort max.
#include "PanelAuthor.h"

#include "Astra/PosePanelGPT63Astra.h"
#include "AssetRegistry/AssetRegistryModule.h"
#include "Blueprint/WidgetBlueprintGeneratedClass.h"
#include "Blueprint/WidgetTree.h"
#include "Brushes/SlateNoResource.h"
#include "Brushes/SlateRoundedBoxBrush.h"
#include "Components/ButtonSlot.h"
#include "Components/CanvasPanel.h"
#include "Components/CanvasPanelSlot.h"
#include "Components/Image.h"
#include "Components/ProgressBar.h"
#include "Components/Slider.h"
#include "Components/TextBlock.h"
#include "HAL/FileManager.h"
#include "Kismet2/KismetEditorUtilities.h"
#include "Misc/CommandLine.h"
#include "Misc/PackageName.h"
#include "Misc/Paths.h"
#include "Modules/ModuleManager.h"
#include "UObject/Package.h"
#include "UObject/SavePackage.h"
#include "WidgetBlueprint.h"

namespace PosePanelAuthoring
{
constexpr float InitialWetness = 0.68f;

FLinearColor Color(const TCHAR* Hex)
{
	return FLinearColor::FromSRGBColor(FColor::FromHex(Hex));
}

FButtonStyle ButtonStyle(FLinearColor Fill, FLinearColor Hover, FLinearColor Press,
	FLinearColor Ink, float Radius = 7.f, FLinearColor Outline = FLinearColor::Transparent)
{
	FButtonStyle Result;
	Result.SetNormal(FSlateRoundedBoxBrush(Fill, Radius, Outline, Outline.A > 0.f ? 1.f : 0.f))
		.SetHovered(FSlateRoundedBoxBrush(Hover, Radius))
		.SetPressed(FSlateRoundedBoxBrush(Press, Radius))
		.SetNormalForeground(FSlateColor(Ink))
		.SetHoveredForeground(FSlateColor(Ink))
		.SetPressedForeground(FSlateColor(Ink))
		.SetNormalPadding(FMargin(0.f))
		.SetPressedPadding(FMargin(0.f, 1.f, 0.f, -1.f));
	return Result;
}

UCanvasPanelSlot* Place(UCanvasPanel* Parent, UWidget* Child, float X, float Y, float Width, float Height)
{
	UCanvasPanelSlot* Slot = Parent->AddChildToCanvas(Child);
	Slot->SetPosition(FVector2D(X, Y));
	Slot->SetSize(FVector2D(Width, Height));
	return Slot;
}

// Only the editor commandlet authors the hierarchy. The runtime uses the compiled template.
void BuildLayout(UWidgetBlueprint* Blueprint)
{
	UWidgetTree* Tree = Blueprint->WidgetTree;
	const FLinearColor Ink = Color(TEXT("18393B"));
	const FLinearColor Teal = Color(TEXT("075F5D"));
	const FLinearColor Muted = Color(TEXT("4E6566"));
	const FLinearColor Divider = Color(TEXT("D9DFD9"));
	const FLinearColor Neutral = Color(TEXT("EEF0EA"));
	const FLinearColor Mint = Color(TEXT("D8ECE6"));
	const FLinearColor Paper = Color(TEXT("FFFEF8FC"));
	const FButtonStyle Choice = ButtonStyle(Neutral, Mint, Color(TEXT("BCDAD1")), Ink, 7.f, Divider);
	const FButtonStyle Selected = ButtonStyle(Teal, Color(TEXT("08736F")), Color(TEXT("064D4D")), FLinearColor::White);
	const FButtonStyle Accent = ButtonStyle(Mint, Color(TEXT("C4E4DC")), Color(TEXT("AED9CF")), Teal);
	const FButtonStyle Link = ButtonStyle(FLinearColor::Transparent, Neutral, Mint, Teal);

	auto Canvas = [Tree](FName Name)
	{
		UCanvasPanel* Result = Tree->ConstructWidget<UCanvasPanel>(UCanvasPanel::StaticClass(), Name);
		Result->SetVisibility(ESlateVisibility::SelfHitTestInvisible);
		return Result;
	};
	auto Image = [Tree](FName Name, const FSlateBrush& Brush)
	{
		UImage* Result = Tree->ConstructWidget<UImage>(UImage::StaticClass(), Name);
		Result->bIsVariable = false;
		Result->SetBrush(Brush);
		Result->SetVisibility(ESlateVisibility::HitTestInvisible);
		return Result;
	};
	auto Text = [Tree](FName Name, const TCHAR* Value, FSlateColor Tint, float Size, int32 Spacing = 0, bool bBold = true)
	{
		UTextBlock* Result = Tree->ConstructWidget<UTextBlock>(UTextBlock::StaticClass(), Name);
		FSlateFontInfo Font = Result->GetFont();
		Font.TypefaceFontName = bBold ? TEXT("Bold") : TEXT("Regular");
		Font.LetterSpacing = Spacing;
		Font.Size = Size;
		Result->SetFont(Font);
		Result->SetText(FText::FromString(Value));
		Result->SetColorAndOpacity(Tint);
		Result->SetVisibility(ESlateVisibility::HitTestInvisible);
		return Result;
	};
	auto Button = [Tree, &Text, &Choice, &Selected](FName Action, const TCHAR* Label, bool bSelected = false, float Size = 11.f)
	{
		const FString Key = Action.ToString();
		UPoseActionButtonGPT63Astra* Result = Tree->ConstructWidget<UPoseActionButtonGPT63Astra>(
			UPoseActionButtonGPT63Astra::StaticClass(), FName(*(Key + TEXT("Button"))));
		Result->Action = Action;
		Result->bSelected = bSelected;
		Result->SelectedStyle = Selected;
		Result->SetStyle(Choice);
		Result->SetCursor(EMouseCursor::Hand);
		if (Label)
		{
			UTextBlock* Caption = Text(FName(*(Key + TEXT("Caption"))), Label, FSlateColor::UseForeground(), Size);
			CastChecked<UButtonSlot>(Result->SetContent(Caption))->SetPadding(FMargin(0.f));
		}
		return Result;
	};

	UCanvasPanel* Screen = Cast<UCanvasPanel>(Tree->RootWidget);
	if (!Screen)
	{
		Screen = Canvas(TEXT("Screen"));
		Tree->RootWidget = Screen;
		UCanvasPanel* Panel = Canvas(TEXT("ControlPanel"));
		UCanvasPanelSlot* Dock = Place(Screen, Panel, -24.f, 0.f, 304.f, 578.f);
		Dock->SetAnchors(FAnchors(1.f, 0.5f));
		Dock->SetAlignment(FVector2D(1.f, 0.5f));

		Place(Panel, Image(TEXT("AmbientShadow"), FSlateRoundedBoxBrush(Color(TEXT("092D3610")), 22.f)), -4, 3, 312, 586)->SetZOrder(-3);
		Place(Panel, Image(TEXT("EdgeShadow"), FSlateRoundedBoxBrush(Color(TEXT("092D361B")), 20.f)), -1, 2, 306, 581)->SetZOrder(-2);
		Place(Panel, Image(TEXT("Paper"), FSlateRoundedBoxBrush(Paper, 19.f, FLinearColor::White, 1.f)), 0, 0, 304, 578)->SetZOrder(-1);

		auto Rule = [&](FName Name, float Y)
		{
			Place(Panel, Image(Name, FSlateRoundedBoxBrush(Divider, 0.f)), 20, Y, 264, 1);
		};
		auto Heading = [&](UCanvasPanel* Parent, FName Name, const TCHAR* Label, float Y)
		{
			Place(Parent, Text(Name, Label, FSlateColor(Muted), 10.f, 110), 0, Y, 160, 20);
		};

		// The mark stays sharp at every DPI and its three shapes remain editable.
		UCanvasPanel* Masthead = Canvas(TEXT("Masthead"));
		Place(Panel, Masthead, 20, 19, 264, 28);
		Place(Masthead, Image(TEXT("Sun"), FSlateRoundedBoxBrush(Color(TEXT("E88B55")), FVector4(10, 10, 0, 0))), 4, 2, 20, 10);
		Place(Masthead, Image(TEXT("Horizon"), FSlateRoundedBoxBrush(Teal, 1.5f)), 0, 15, 28, 3);
		Place(Masthead, Image(TEXT("Tide"), FSlateRoundedBoxBrush(Teal, 1.5f)), 5, 21, 18, 3);
		Place(Masthead, Text(TEXT("Title"), TEXT("TIDELINE"), FSlateColor(Ink), 16.f, 150), 39, 0, 143, 28);
		UTextBlock* State = Text(TEXT("PlaybackState"), TEXT("\u2022  LIVE"), FSlateColor(Color(TEXT("007468"))), 10.f, 82);
		State->bIsVariable = true;
		State->SetJustification(ETextJustify::Right);
		Place(Masthead, State, 180, 6, 84, 20);
		Rule(TEXT("HeaderRule"), 64);

		UCanvasPanel* Pose = Canvas(TEXT("PoseOptions"));
		Place(Panel, Pose, 20, 83, 264, 61);
		Heading(Pose, TEXT("PoseHeading"), TEXT("POSE"), 0);
		Place(Pose, Button(TEXT("Stand"), TEXT("Stand"), true), 0, 25, 60, 36);
		Place(Pose, Button(TEXT("Shift"), TEXT("Shift")), 68, 25, 60, 36);
		Place(Pose, Button(TEXT("Step"), TEXT("Step")), 136, 25, 60, 36);
		Place(Pose, Button(TEXT("Squat"), TEXT("Squat")), 204, 25, 60, 36);

		UCanvasPanel* Camera = Canvas(TEXT("CameraOptions"));
		Place(Panel, Camera, 20, 164, 264, 172);
		Heading(Camera, TEXT("CameraHeading"), TEXT("CAMERA"), 0);
		UPoseActionButtonGPT63Astra* Home = Button(TEXT("Home"), TEXT("Reset view"), false, 10.f);
		Home->SetStyle(Link);
		Home->SetToolTipText(FText::FromString(TEXT("Reset the camera (Home)")));
		Place(Camera, Home, 183, -6, 88, 28);
		Place(Camera, Button(TEXT("Front"), TEXT("Front")), 0, 25, 60, 36);
		Place(Camera, Button(TEXT("Side"), TEXT("Side"), true), 68, 25, 60, 36);
		Place(Camera, Button(TEXT("Rear"), TEXT("Rear")), 136, 25, 60, 36);
		Place(Camera, Button(TEXT("Angle"), TEXT("3/4")), 204, 25, 60, 36);
		Heading(Camera, TEXT("FramingHeading"), TEXT("FRAMING"), 81);
		UPoseActionButtonGPT63Astra* Guide = Button(TEXT("Guide"), TEXT("Guide on"), true, 10.f);
		Guide->SelectedStyle = Accent;
		Guide->SetToolTipText(FText::FromString(TEXT("Show or hide the full-body pose guide")));
		Guide->SetVisibility(ESlateVisibility::Collapsed);
		Place(Camera, Guide, 182, 76, 82, 26);
		Place(Camera, Button(TEXT("Detail"), TEXT("Detail"), true), 0, 106, 128, 36);
		Place(Camera, Button(TEXT("Full"), TEXT("Full body")), 136, 106, 128, 36);
		UTextBlock* Hint = Text(TEXT("OrbitHint"), TEXT("Drag to orbit     \u00b7     Scroll to zoom"), FSlateColor(Muted), 10.5f, 0, false);
		Hint->SetJustification(ETextJustify::Center);
		Place(Camera, Hint, 0, 153, 264, 21);
		Rule(TEXT("CameraRule"), 353);

		UCanvasPanel* Skin = Canvas(TEXT("WetnessOptions"));
		Place(Panel, Skin, 20, 372, 264, 84);
		Heading(Skin, TEXT("WetnessHeading"), TEXT("SKIN WETNESS"), 0);
		UTextBlock* Reading = Text(TEXT("MoistureAmount"), TEXT("68%"), FSlateColor(Teal), 13.f);
		Reading->bIsVariable = true;
		Reading->SetJustification(ETextJustify::Right);
		Place(Skin, Reading, 188, -4, 76, 24);

		// The slider's 18-unit thumb moves between the ends of the inset fill.
		UProgressBar* Fill = Tree->ConstructWidget<UProgressBar>(UProgressBar::StaticClass(), TEXT("MoistureFill"));
		FProgressBarStyle Track;
		Track.SetBackgroundImage(FSlateRoundedBoxBrush(Color(TEXT("DAE3DC")), 2.5f))
			.SetFillImage(FSlateRoundedBoxBrush(Color(TEXT("18847A")), 2.5f))
			.SetEnableFillAnimation(false);
		Fill->SetWidgetStyle(Track);
		Fill->SetFillColorAndOpacity(FLinearColor::White);
		Fill->SetBorderPadding(FVector2D::ZeroVector);
		Fill->SetPercent(InitialWetness);
		Fill->SetVisibility(ESlateVisibility::HitTestInvisible);
		Place(Skin, Fill, 9, 34, 246, 5);

		USlider* Slider = Tree->ConstructWidget<USlider>(USlider::StaticClass(), TEXT("MoistureSlider"));
		FSliderStyle SliderStyle;
		FSlateBrush Thumb = FSlateRoundedBoxBrush(Teal, 9.f, FLinearColor::White, 2.f);
		Thumb.SetImageSize(FVector2f(18.f, 18.f));
		FSlateBrush HoveredThumb = Thumb;
		HoveredThumb.TintColor = FSlateColor(Color(TEXT("099185")));
		SliderStyle.SetBarThickness(0.f)
			.SetNormalBarImage(FSlateNoResource()).SetHoveredBarImage(FSlateNoResource())
			.SetNormalThumbImage(Thumb).SetHoveredThumbImage(HoveredThumb);
		Slider->SetWidgetStyle(SliderStyle);
		Slider->SetIndentHandle(false);
		Slider->SetValue(InitialWetness);
		Slider->SetToolTipText(FText::FromString(TEXT("Sets the maximum wetness when it changes over time")));
		Slider->SetCursor(EMouseCursor::ResizeLeftRight);
		Place(Skin, Slider, 0, 22, 264, 29)->SetZOrder(1);

		Place(Skin, Text(TEXT("EvolutionCaption"), TEXT("Change over time"), FSlateColor(Ink), 11.5f, 0, false), 0, 61, 200, 22);
		UPoseActionButtonGPT63Astra* Evolve = Button(TEXT("Evolve"), nullptr, true);
		Evolve->SetStyle(ButtonStyle(Color(TEXT("869895")), Color(TEXT("708985")), Muted, Ink, 12.f));
		Evolve->SelectedStyle = ButtonStyle(Teal, Color(TEXT("08736F")), Color(TEXT("064D4D")), Ink, 12.f);
		Evolve->SetToolTipText(FText::FromString(TEXT("Let the wet area change over time")));
		FSlateBrush Knob = FSlateRoundedBoxBrush(FLinearColor::White, 9.f);
		Knob.SetImageSize(FVector2f(18.f, 18.f));
		UButtonSlot* KnobSlot = CastChecked<UButtonSlot>(Evolve->SetContent(Image(TEXT("SwitchThumb"), Knob)));
		KnobSlot->SetPadding(FMargin(3.f));
		KnobSlot->SetHorizontalAlignment(HAlign_Right);
		Place(Skin, Evolve, 220, 58, 44, 24);
		Rule(TEXT("SkinRule"), 475);

		UCanvasPanel* Motion = Canvas(TEXT("MotionOptions"));
		Place(Panel, Motion, 20, 494, 264, 62);
		Heading(Motion, TEXT("MotionHeading"), TEXT("MOTION"), 0);
		UPoseActionButtonGPT63Astra* Pulse = Button(TEXT("Pulse"), TEXT("Pulse"));
		Pulse->SetStyle(Accent);
		Pulse->SetToolTipText(FText::FromString(TEXT("Apply a brief movement")));
		Place(Motion, Pulse, 0, 25, 82, 37);
		UPoseActionButtonGPT63Astra* Pause = Button(TEXT("Pause"), TEXT("Pause"));
		Pause->SetToolTipText(FText::FromString(TEXT("Pause or resume (Space)")));
		Place(Motion, Pause, 90, 25, 84, 37);
		UPoseActionButtonGPT63Astra* Reset = Button(TEXT("Reset"), TEXT("Reset"));
		Reset->SetToolTipText(FText::FromString(TEXT("Restore the starting pose, wetness and time")));
		Place(Motion, Reset, 182, 25, 82, 37);
	}

	// Keep the material controls in a separate, designer-editable dock.
	UCanvasPanel* Spray = Tree->FindWidget<UCanvasPanel>(TEXT("SprayOptions"));
	if (!Spray)
	{
		Spray = Canvas(TEXT("SprayOptions"));
		UCanvasPanelSlot* SprayDock = Place(Screen, Spray, 24, -24, 226, 229);
		SprayDock->SetAnchors(FAnchors(0.f,1.f));
		SprayDock->SetAlignment(FVector2D(0.f,1.f));
		Place(Spray, Image(TEXT("SprayShadow"), FSlateRoundedBoxBrush(Color(TEXT("092D361B")), 20.f)), -1, 3, 228, 230)->SetZOrder(-2);
		Place(Spray, Image(TEXT("SprayPaper"), FSlateRoundedBoxBrush(Paper, 19.f, FLinearColor::White, 1.f)), 0, 0, 226, 229)->SetZOrder(-1);
		Place(Spray, Text(TEXT("SprayHeading"), TEXT("SURFACE"), FSlateColor(Muted), 10.f, 110), 16, 14, 120, 21);
		Place(Spray, Text(TEXT("SprayKeys"), TEXT("1 - 6"), FSlateColor(Teal), 10.f), 179, 14, 37, 21);
		Place(Spray, Button(TEXT("Sand"), TEXT("Sand")), 16, 42, 60, 34);
		Place(Spray, Button(TEXT("Mud"), TEXT("Mud")), 83, 42, 60, 34);
		Place(Spray, Button(TEXT("Foam"), TEXT("Foam")), 150, 42, 60, 34);
		Place(Spray, Button(TEXT("Water"), TEXT("Water")), 16, 83, 69, 34);
		Place(Spray, Button(TEXT("Milk"), TEXT("Condensed milk"), true, 10.f), 92, 83, 118, 34);
		Place(Spray, Image(TEXT("SprayRule"), FSlateRoundedBoxBrush(Divider, 0.f)), 16, 131, 194, 1);
		auto* Fire = Button(TEXT("Spray"), TEXT("Spray   F"));
		Fire->SetStyle(Accent);
		Place(Spray, Fire, 16, 145, 108, 36);
		Place(Spray, Button(TEXT("Rinse"), TEXT("Clear   C")), 131, 145, 79, 36);
		auto* Aim = Text(TEXT("AimHint"), TEXT("Hold right mouse to spray"), FSlateColor(Muted), 10.f, 0, false);
		Aim->SetJustification(ETextJustify::Center);
		Place(Spray, Aim, 13, 192, 200, 22);
	}

	// Insert a third row once, retaining the existing editable panel and bindings.
	if (!Tree->FindWidget(TEXT("JuiceButton")))
	{
		const FVector2D Row(0, 41);
		for (UWidget* Part : {static_cast<UWidget*>(Spray), Tree->FindWidget(TEXT("SprayPaper")), Tree->FindWidget(TEXT("SprayShadow"))})
		{
			if (UCanvasPanelSlot* Slot = Part ? Cast<UCanvasPanelSlot>(Part->Slot) : nullptr)
				Slot->SetSize(Slot->GetSize() + Row);
		}
		for (const TCHAR* Name : {TEXT("SprayRule"), TEXT("SprayButton"), TEXT("RinseButton"), TEXT("AimHint")})
		{
			if (UWidget* Part = Tree->FindWidget(Name))
				if (auto* Slot = Cast<UCanvasPanelSlot>(Part->Slot)) Slot->SetPosition(Slot->GetPosition() + Row);
		}
		if (auto* Keys = Tree->FindWidget<UTextBlock>(TEXT("SprayKeys"))) Keys->SetText(FText::FromString(TEXT("1 - 6")));
		auto* Juice = Button(TEXT("Juice"), TEXT("Yellow fruit juice"));
		Juice->SelectedStyle = ButtonStyle(Color(TEXT("FFDA54")), Color(TEXT("FFE57F")), Color(TEXT("F8C841")), Ink);
		Place(Spray, Juice, 16, 124, 194, 34);
	}

	Tree->ForEachWidget([Blueprint](UWidget* Child)
	{
		if (!Blueprint->WidgetVariableNameToGuidMap.Contains(Child->GetFName()))
		{
			Blueprint->OnVariableAdded(Child->GetFName());
		}
	});
}

bool CheckPanel(const UWidgetBlueprint* Blueprint)
{
	const UWidgetBlueprintGeneratedClass* Compiled = Blueprint
		? Cast<UWidgetBlueprintGeneratedClass>(Blueprint->GeneratedClass) : nullptr;
	UWidgetTree* Tree = Compiled ? Compiled->GetWidgetTreeArchetype() : nullptr;
	if (!Tree || !Tree->RootWidget || !Compiled->IsChildOf(UPosePanelGPT63Astra::StaticClass()) ||
		Blueprint->Status == BS_Error || !Tree->FindWidget<USlider>(TEXT("MoistureSlider")) ||
		!Tree->FindWidget<UProgressBar>(TEXT("MoistureFill")) ||
		!Tree->FindWidget<UTextBlock>(TEXT("MoistureAmount")) ||
		!Tree->FindWidget<UTextBlock>(TEXT("PlaybackState")))
	{
		UE_LOG(LogTemp, Error, TEXT("The compiled pose panel is missing its tree or a required binding."));
		return false;
	}

	TSet<FName> Actions;
	Tree->ForEachWidget([&Actions](UWidget* Child)
	{
		if (const UPoseActionButtonGPT63Astra* Button = Cast<UPoseActionButtonGPT63Astra>(Child))
		{
			Actions.Add(Button->Action);
		}
	});
	const FName Required[] = {
		TEXT("Stand"), TEXT("Shift"), TEXT("Step"), TEXT("Squat"), TEXT("Front"), TEXT("Side"), TEXT("Rear"), TEXT("Angle"),
		TEXT("Detail"), TEXT("Full"), TEXT("Guide"), TEXT("Evolve"), TEXT("Home"), TEXT("Pulse"), TEXT("Pause"), TEXT("Reset"),
		TEXT("Sand"), TEXT("Mud"), TEXT("Foam"), TEXT("Water"), TEXT("Milk"), TEXT("Juice"), TEXT("Spray"), TEXT("Rinse")
	};
	for (FName Action : Required)
	{
		if (!Actions.Contains(Action))
		{
			UE_LOG(LogTemp, Error, TEXT("The compiled pose panel is missing action %s."), *Action.ToString());
			return false;
		}
	}
	return true;
}
}

bool AuthorPosePanel()
{
	FModuleManager::LoadModuleChecked<IModuleInterface>(TEXT("UMGEditor"));
	const FString Path = TEXT("/Game/Coast/UI/WBP_PosePanel_GPT63Astra");
	const FString Name = FPackageName::GetLongPackageAssetName(Path);
	const bool bExisting = FPackageName::DoesPackageExist(Path);
	UWidgetBlueprint* Blueprint = nullptr;
	if (bExisting)
	{
		Blueprint = LoadObject<UWidgetBlueprint>(nullptr, *(Path + TEXT(".") + Name));
		if (!Blueprint || Blueprint->ParentClass != UPosePanelGPT63Astra::StaticClass())
		{
			UE_LOG(LogTemp, Error, TEXT("Cannot use the existing widget at %s."), *Path);
			return false;
		}

		const bool bRebuild = FParse::Param(FCommandLine::Get(), TEXT("RebuildPosePanel"));
		const bool bAppend = !bRebuild && !Blueprint->WidgetTree->FindWidget(TEXT("JuiceButton"));
		if (bAppend && !Cast<UCanvasPanel>(Blueprint->WidgetTree->RootWidget))
		{
			UE_LOG(LogTemp, Error, TEXT("Cannot append the spray dock without an existing canvas."));
			return false;
		}
		if (!bAppend && !bRebuild)
		{
			return PosePanelAuthoring::CheckPanel(Blueprint);
		}
		Blueprint->GetOutermost()->FullyLoad();
		if (bRebuild)
		{
			UWidgetTree* Discarded = NewObject<UWidgetTree>(GetTransientPackage());
			for (UWidget* Child : Blueprint->GetAllSourceWidgets())
			{
				if (!Child->Rename(nullptr, Discarded, REN_DontCreateRedirectors | REN_DoNotDirty | REN_NonTransactional))
				{
					return false;
				}
			}
			Blueprint->WidgetTree->RootWidget = nullptr;
		}
	}
	else
	{
		Blueprint = Cast<UWidgetBlueprint>(FKismetEditorUtilities::CreateBlueprint(
			UPosePanelGPT63Astra::StaticClass(), CreatePackage(*Path), FName(*Name), BPTYPE_Normal,
			UWidgetBlueprint::StaticClass(), UWidgetBlueprintGeneratedClass::StaticClass(), TEXT("AuthorPosePanel")));
		if (!Blueprint || !Blueprint->WidgetTree)
		{
			UE_LOG(LogTemp, Error, TEXT("Failed to create the pose panel at %s."), *Path);
			return false;
		}
	}

	PosePanelAuthoring::BuildLayout(Blueprint);
	FKismetEditorUtilities::CompileBlueprint(Blueprint);
	if (!PosePanelAuthoring::CheckPanel(Blueprint))
	{
		return false;
	}
	if (!bExisting)
	{
		FAssetRegistryModule::AssetCreated(Blueprint);
	}
	Blueprint->MarkPackageDirty();
	const FString Filename = FPackageName::LongPackageNameToFilename(Path, FPackageName::GetAssetPackageExtension());
	IFileManager::Get().MakeDirectory(*FPaths::GetPath(Filename), true);
	FSavePackageArgs Args;
	Args.TopLevelFlags = RF_Public | RF_Standalone;
	const bool bSaved = UPackage::SavePackage(Blueprint->GetOutermost(), Blueprint, *Filename, Args);
	if (bSaved)
	{
		UE_LOG(LogTemp, Display, TEXT("Saved %s with its editable tree and 24 validated actions."), *Path);
	}
	return bSaved;
}
